# -*- coding: utf-8 -*-
"""
배치 스크립트:
- 같은 디렉토리의 test_labs_combined.jsonl (한 줄=한 교수 JSON) 전체 처리
- publications는 줄바꿈(\n) 기준 한 줄=한 논문으로 파싱 (HTML 태그/엔티티 정리 포함)
- OpenAlex만 사용(빠름, API키 불필요). 필요 시 USE_ONLY_OPENALEX=False로 확장 가능
- 진행 로그, 체크포인트 저장, 간단 캐시 포함
- 출력: papers.csv, papers.json
"""

import os
import re
import csv
import json
import html
import time
import urllib.parse as up
import requests

# ===== 설정 =====
INPUT_PATH = "test_labs_combined.jsonl"
OUTPUT_CSV = "papers.csv"
OUTPUT_JSON = "papers.json"

CONTACT_EMAIL = "you@example.com"   # OpenAlex mailto(예절/속도 도움)
OPENALEX_BASE = "https://api.openalex.org"

USE_ONLY_OPENALEX = True       # 1차 패스 빠르게: True (필요하면 False로 바꿔 Crossref 등 추가 구현)
VERBOSE = True                 # 진행상황 로그 출력
CHECKPOINT_EVERY = 200         # N행마다 CSV/JSON 중간 저장

# 선택적 제한(검증용): None이면 제한 없음
MAX_PROFS = None               # 예: 50 → 상위 50명 교수만
MAX_PAPERS_PER_PROF = None     # 예: 10 → 교수당 10편만

# ===== 유틸 =====
def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", " ", t)      # 태그 제거
    t = re.sub(r"\s+", " ", t).strip()
    return t

def scholar_search_url(title, year=None):
    q = title if not year else f"{title} {year}"
    return f"https://scholar.google.com/scholar?q={up.quote(q)}"

def pick_paper_url(meta: dict, fallback_scholar_url: str) -> str:
    """
    우선순위:
    1) 퍼블리셔 랜딩(landing_page_url)
    2) OA URL(best_oa_location.url)
    3) DOI URL(https://doi.org/...)
    4) 백업: 구글 스칼라 검색 URL
    """
    for k in ("landing_page_url", "oa_url", "doi_url"):
        v = meta.get(k)
        if v:
            return v
    return fallback_scholar_url


def invert_openalex_abstract(inv):
    """OpenAlex abstract_inverted_index → 사람이 읽는 문자열"""
    if not inv:
        return None
    maxpos = max(max(poss) for poss in inv.values())
    arr = [""] * (maxpos + 1)
    for word, poss in inv.items():
        for p in poss:
            arr[p] = word
    text = " ".join(arr).strip()
    return text or None

def openalex_search_by_title(title, year=None):
    # OpenAlex는 키 없이 사용 가능. mailto는 예절/성능에 도움
    params = {"filter": f"title.search:{title}", "mailto": CONTACT_EMAIL}
    if year:
        params["filter"] += f",publication_year:{year}"
    url = f"{OPENALEX_BASE}/works"
    r = requests.get(url, params=params, timeout=30)
    if r.status_code != 200:
        return []
    data = r.json()
    results = data.get("results", []) or []
    cands = []
    for it in results:
        doi = (it.get("doi") or "").replace("https://doi.org/", "").strip()
        # 퍼블리셔/오픈액세스 링크 후보
        primary = (it.get("primary_location") or {})
        best_oa = (it.get("best_oa_location") or {})
        landing_page_url = primary.get("landing_page_url")
        oa_url = best_oa.get("url") or best_oa.get("landing_page_url")
        doi_url = f"https://doi.org/{doi}" if doi else None

        cands.append({
            "title": it.get("display_name"),
            "year": it.get("publication_year"),
            "abstract": invert_openalex_abstract(it.get("abstract_inverted_index")),
            "citation_count": it.get("cited_by_count"),
            "doi": doi,
            "landing_page_url": landing_page_url,
            "oa_url": oa_url,
            "doi_url": doi_url,
            "raw": it
        })
    return cands


def pick_best(title, year, candidates):
    """
    단순 선택 정책:
    1) 제목 정규화 완전일치(대소문자/공백 무시)
    2) 연도 근접(±1년)
    3) 첫 후보
    """
    t0 = norm_title(title).lower()
    for c in candidates:
        if norm_title(c.get("title","")).lower() == t0:
            return c
    if year:
        near = [c for c in candidates if c.get("year") and abs(int(c["year"]) - int(year)) <= 1]
        if near:
            return near[0]
    return candidates[0] if candidates else None

def clean_pub_text(s: str) -> str:
    if not s:
        return ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)    # <br> → 줄바꿈
    s = html.unescape(s)                     # 엔티티 해제
    s = re.sub(r"<[^>]+>", " ", s)           # 태그 제거
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()

def split_publications_lines(pub_text: str):
    if not pub_text:  # None 또는 ""면
        return []
    clean = clean_pub_text(pub_text)
    return [ln.strip() for ln in clean.split("\n") if ln.strip()]

def extract_year_title(line: str):
    # 1) (2025) Title. Journal ...
    m = re.match(r"^\(?((?:19|20)\d{2})\)?\s*[)\.]?\s*(.+?)\.\s+.+$", line)
    if m:
        return m.group(1), m.group(2).strip()
    # 2) (2024) Title
    m = re.match(r"^\(?((?:19|20)\d{2})\)?\s*[)\.]?\s*(.+?)\s*$", line)
    if m:
        return m.group(1), m.group(2).strip()
    # 3) fallback: 연도 아무 곳
    y = None
    ym = re.search(r"\b(19|20)\d{2}\b", line)
    if ym:
        y = ym.group(0)
    # 타이틀은 첫 마침표 전 또는 전체
    pm = re.search(r"\.\s+", line)
    if pm:
        title = line[:pm.start()].strip()
    else:
        title = line.strip()
    title = re.sub(r"^\(?\d{4}\)?\s*[)\.]?\s*", "", title).strip()
    return y, title or None

# 메모리 캐시(같은 쿼리 중복 방지)
CACHE = {}
def cache_key(title, year):
    return f"{norm_title(title).lower()}|{year or ''}"

def resolve_paper(title, year=None):
    k = cache_key(title, year)
    if k in CACHE:
        return CACHE[k]

    # 1) OpenAlex
    try:
        cands = openalex_search_by_title(title, year)
    except Exception:
        cands = []
    meta = pick_best(title, year, cands) if cands else None

    # (확장용) OpenAlex 실패 시 다른 소스 폴백
    if not meta and not USE_ONLY_OPENALEX:
        # TODO: Crossref / Semantic Scholar / PubMed 등 추가 가능
        pass

    CACHE[k] = meta
    return meta

def load_jsonl(path: str):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Input not found: {path}")
    profs = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            profs.append(json.loads(line))
    return profs

def save_outputs(rows, csv_path=OUTPUT_CSV, json_path=OUTPUT_JSON):
    fieldnames = [
        "professor_name","university","department","title",
        "publication_year","abstract","google_scholar_url","paper_url","citation_count"
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(rows, jf, ensure_ascii=False, indent=2)


def main():
    prof_list = load_jsonl(INPUT_PATH)
    if MAX_PROFS:
        prof_list = prof_list[:MAX_PROFS]

    rows = []
    total_lines = 0

    for pi, prof in enumerate(prof_list, 1):
        pname = prof.get("professor_name")
        univ = prof.get("university")
        dept = prof.get("department")

        pubs_item = next((x for x in prof.get("before_summary", []) if x.get("type")=="publications"), None)
        if not pubs_item:
            continue

        pub_content = pubs_item.get("content")
        lines = split_publications_lines(pub_content)
        if not lines:
            # 필요하면 진행 로그 남기고 스킵
            if VERBOSE:
                print(f"[skip] no publications content for {pname}")
            continue

        for ln in lines:
            year, title = extract_year_title(ln)
            if not title:
                continue

            meta = resolve_paper(title, year)

            if meta:
                out_title = meta.get("title") or title
                out_year = meta.get("year") or year
                abstract = meta.get("abstract")
                cited = meta.get("citation_count")
                scholar_url = scholar_search_url(out_title, out_year)
                paper_url = pick_paper_url(meta, scholar_url)
            else:
                out_title = title
                out_year = year
                abstract = None
                cited = None
                scholar_url = scholar_search_url(out_title, out_year)
                paper_url = scholar_url

            rows.append({
                "professor_name": pname,
                "university": univ,
                "department": dept,
                "title": out_title,
                "publication_year": out_year,
                "abstract": abstract,
                "google_scholar_url": scholar_search_url(out_title, out_year),
                "paper_url": paper_url, 
                "citation_count": cited
            })

            total_lines += 1
            # 진행 로그
            if VERBOSE and total_lines % 25 == 0:
                print(f"[progress] rows={total_lines} last_title={out_title[:60]}")

            # 체크포인트 저장
            if total_lines % CHECKPOINT_EVERY == 0:
                save_outputs(rows, OUTPUT_CSV, OUTPUT_JSON)
                if VERBOSE:
                    print(f"[checkpoint] saved {len(rows)} rows -> {OUTPUT_CSV}, {OUTPUT_JSON}")

            # 예의상 짧은 대기 (OpenAlex polite)
            time.sleep(0.03)

    # 최종 저장
    save_outputs(rows, OUTPUT_CSV, OUTPUT_JSON)
    print(f"[done] total rows={len(rows)} -> {OUTPUT_CSV}, {OUTPUT_JSON}")

if __name__ == "__main__":
    main()
