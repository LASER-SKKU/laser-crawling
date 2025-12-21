# -*- coding: utf-8 -*-
import sys, os, json, re, html, urllib.parse as up, requests

OPENALEX_BASE = "https://api.openalex.org"
CONTACT_EMAIL = "imowlholic@gmail.com"  # 예절/성능용 mailto

def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def openalex_search_by_title_year(title: str, year):
    params = {"filter": f"title.search:{title}", "mailto": CONTACT_EMAIL}
    if year:
        params["filter"] += f",publication_year:{year}"
    url = f"{OPENALEX_BASE}/works"
    try:
        r = requests.get(url, params=params, timeout=25)
        if r.status_code != 200:
            return []
        data = r.json()
    except Exception:
        return []
    results = data.get("results", []) or []
    out = []
    for it in results:
        doi = (it.get("doi") or "").replace("https://doi.org/", "").strip()
        primary = (it.get("primary_location") or {})
        best_oa = (it.get("best_oa_location") or {})
        landing_page_url = primary.get("landing_page_url")
        oa_url = best_oa.get("url") or best_oa.get("landing_page_url")
        doi_url = f"https://doi.org/{doi}" if doi else None
        out.append({
            "title": it.get("display_name"),
            "year": it.get("publication_year"),
            "landing_page_url": landing_page_url,
            "oa_url": oa_url,
            "doi_url": doi_url,
        })
    return out

def pick_best_candidate(title: str, year, cands):
    t0 = norm_title(title).lower()
    # 1) 제목 완전일치
    for c in cands:
        if norm_title(c.get("title","")).lower() == t0:
            return c
    # 2) 연도 근접
    if year:
        near = [c for c in cands if c.get("year") and abs(int(c["year"]) - int(year)) <= 1]
        if near:
            return near[0]
    # 3) 첫 번째
    return cands[0] if cands else None

def pick_paper_url(meta: dict, fallback: str) -> str:
    for k in ("landing_page_url", "oa_url", "doi_url"):
        v = meta.get(k)
        if v:
            return v
    return fallback

def scholar_search_url(title, year=None):
    q = title if not year else f"{title} {year}"
    return f"https://scholar.google.com/scholar?q={up.quote(q)}"

def load_any(path: str):
    ext = os.path.splitext(path.lower())[1]
    if ext == ".jsonl":
        with open(path, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()], "jsonl"
    else:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data = [data]
            return data, "json"

def save_any(items, path: str, kind: str):
    if kind == "jsonl":
        with open(path, "w", encoding="utf-8") as f:
            for obj in items:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    else:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)

def main():
    if len(sys.argv) < 3:
        print("Usage: python augment_paper_url.py <input.json|jsonl> <output.json|jsonl>")
        sys.exit(1)

    in_path, out_path = sys.argv[1], sys.argv[2]
    items, kind = load_any(in_path)
    out_items = []

    for i, rec in enumerate(items, 1):
        title = rec.get("title")
        year = rec.get("publication_year")
        # 기존 google_scholar_url이 있으면 백업, 없으면 생성
        scholar_url = rec.get("google_scholar_url") or scholar_search_url(title or "", year)

        paper_url = scholar_url  # 기본값은 스칼라 검색 URL
        if title:
            cands = openalex_search_by_title_year(title, year)
            best = pick_best_candidate(title, year, cands)
            if best:
                paper_url = pick_paper_url(best, scholar_url)

        # 기존 구조 유지 + paper_url 추가
        rec["paper_url"] = paper_url
        out_items.append(rec)

        if i % 50 == 0:
            print(f"[progress] processed {i}")

    save_any(out_items, out_path, kind)
    print(f"[done] {len(out_items)} items -> {out_path}")

if __name__ == "__main__":
    main()
