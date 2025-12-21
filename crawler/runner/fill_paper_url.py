# -*- coding: utf-8 -*-
import sys, os, json, re, html, time, urllib.parse as up
from typing import List, Tuple, Dict, Any, Optional

import requests

OPENALEX_BASE = "https://api.openalex.org"
CONTACT_EMAIL = "imowlholic@gmail.com"  # 예절/성능용 mailto (본인 메일로 바꾸세요)
SLEEP_SEC = 0.03                   # 예의상 짧은 대기

# ---------- 유틸 ----------
def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def scholar_search_url(title: Optional[str], year: Optional[int] = None) -> str:
    q = (title or "").strip()
    if year:
        q = f"{q} {year}"
    return f"https://scholar.google.com/scholar?q={up.quote(q)}"

def is_jsonl(path: str) -> bool:
    return path.lower().endswith(".jsonl")

def load_any(path: str) -> Tuple[List[Dict[str, Any]], str]:
    if is_jsonl(path):
        with open(path, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()], "jsonl"
    else:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data = [data]
            return data, "json"

def save_any(items: List[Dict[str, Any]], path: str, kind: str) -> None:
    if kind == "jsonl":
        with open(path, "w", encoding="utf-8") as f:
            for obj in items:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    else:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)

# ---------- OpenAlex 헬퍼 ----------
def openalex_get_by_doi(doi: str) -> Optional[Dict[str, Any]]:
    if not doi:
        return None
    # 두 형태 모두 시도 (환경에 따라 어느 쪽이 더 잘 맞음)
    urls = [
        f"{OPENALEX_BASE}/works/doi:{doi}",
        f"{OPENALEX_BASE}/works/https://doi.org/{doi}",
    ]
    for url in urls:
        try:
            r = requests.get(url, params={"mailto": CONTACT_EMAIL}, timeout=20)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
    return None

def openalex_search_by_title_year(title: str, year: Optional[int]) -> List[Dict[str, Any]]:
    params = {"filter": f"title.search:{title}", "mailto": CONTACT_EMAIL}
    if year:
        params["filter"] += f",publication_year:{year}"
    try:
        r = requests.get(f"{OPENALEX_BASE}/works", params=params, timeout=25)
        if r.status_code != 200:
            return []
        data = r.json()
        return data.get("results", []) or []
    except Exception:
        return []

def pick_best_candidate(title: str, year: Optional[int], cands: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    t0 = norm_title(title).lower()
    for c in cands:
        if norm_title(c.get("display_name", "")).lower() == t0:
            return c
    if year:
        near = [c for c in cands if c.get("publication_year") and abs(int(c["publication_year"]) - int(year)) <= 1]
        if near:
            return near[0]
    return cands[0] if cands else None

def extract_urls_from_openalex(work: Dict[str, Any]) -> Dict[str, Optional[str]]:
    primary = (work.get("primary_location") or {})
    best_oa = (work.get("best_oa_location") or {})
    doi_str = (work.get("doi") or "").replace("https://doi.org/", "").strip()
    return {
        "landing_page_url": primary.get("landing_page_url"),
        "oa_url": best_oa.get("url") or best_oa.get("landing_page_url"),
        "doi_url": f"https://doi.org/{doi_str}" if doi_str else None,
    }

def choose_paper_url(cands: Dict[str, Optional[str]], fallback: str) -> str:
    for k in ("landing_page_url", "oa_url", "doi_url"):
        v = cands.get(k)
        if v:
            return v
    return fallback

# ---------- 메인 로직 ----------
def compute_paper_url(rec: Dict[str, Any]) -> str:
    """레코드 하나에 대해 paper_url을 계산 (기존 있으면 그대로 반환)."""
    # 0) 이미 있으면 그대로
    existing = rec.get("paper_url")
    if isinstance(existing, str) and existing.strip():
        return existing

    title = rec.get("title")
    year = rec.get("publication_year")
    scholar_url = rec.get("google_scholar_url") or scholar_search_url(title, year)

    # 1) DOI 최우선
    doi = (rec.get("doi") or "").strip()
    if doi:
        # 우선 OpenAlex에서 퍼블리셔/OA/DOI 링크 후보 추출
        work = openalex_get_by_doi(doi)
        if work:
            urls = extract_urls_from_openalex(work)
            url = choose_paper_url(urls, fallback=f"https://doi.org/{doi}")
            return url
        # OpenAlex 실패 시 DOI 직접 링크
        return f"https://doi.org/{doi}"

    # 2) arXiv / PubMed
    arxiv_id = (rec.get("arxiv_id") or "").strip()
    if arxiv_id:
        return f"https://arxiv.org/abs/{arxiv_id}"
    pubmed_id = rec.get("pubmed_id")
    if pubmed_id:
        return f"https://pubmed.ncbi.nlm.nih.gov/{pubmed_id}/"

    # 3) OpenAlex 제목+연도 검색
    if title:
        works = openalex_search_by_title_year(title, year)
        best = pick_best_candidate(title, year, works)
        if best:
            urls = extract_urls_from_openalex(best)
            return choose_paper_url(urls, fallback=scholar_url)

    # 4) 최종 폴백: 구글 스칼라 검색
    return scholar_url

def main():
    if len(sys.argv) < 3:
        print("Usage: python fill_paper_url.py <input.json|jsonl> <output.json|jsonl>")
        sys.exit(1)

    in_path, out_path = sys.argv[1], sys.argv[2]
    items, kind = load_any(in_path)

    out_items = []
    filled, skipped = 0, 0

    for i, rec in enumerate(items, 1):
        try:
            url = compute_paper_url(rec)
            if not rec.get("paper_url"):
                rec["paper_url"] = url
                filled += 1
            else:
                skipped += 1
        except Exception as e:
            # 실패 시에도 구조 유지: paper_url이 없으면 scholar로라도 기본 채움
            rec["paper_url"] = rec.get("paper_url") or scholar_search_url(rec.get("title"), rec.get("publication_year"))
        out_items.append(rec)

        if i % 50 == 0:
            print(f"[progress] {i} processed (filled:{filled}, kept:{skipped})")
        time.sleep(SLEEP_SEC)

    save_any(out_items, out_path, kind)
    print(f"[done] total={len(out_items)} filled={filled} kept_existing={skipped} -> {out_path}")

if __name__ == "__main__":
    main()
