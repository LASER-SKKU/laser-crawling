# save as enrich_publications_strict_abstract.py
import json, re, time, datetime, html, requests, sys
from typing import List, Dict, Any, Optional

TEST_INPUT = "test_labs_combined.jsonl"
OUTPUT_JSONL = "enriched_publications_selected.jsonl"

TARGET_PROFESSORS = {
    "김요한", "김준성", "김희권", "남범석", "박솔뫼", "박진영", "송승욱", "이주원", "이주현",
}

def user_agent() -> dict:
    return {"User-Agent": "SKKU-labs-metadata-bot/1.0 (mailto:YOUR_EMAIL@example.com)"}

def clean_jats(jats_html: str) -> str:
    if not jats_html:
        return ""
    txt = re.sub(r"<[^>]+>", " ", jats_html)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()

def openalex_uninvert_abstract(inv: Dict[str, List[int]]) -> str:
    if not inv:
        return ""
    pos_map = {}
    for word, poss in inv.items():
        for p in poss:
            pos_map[p] = word
    words = [pos_map[i] for i in range(max(pos_map.keys()) + 1)]
    return " ".join(words)

def build_scholar_url(title: str, year: Optional[int]) -> str:
    q = requests.utils.quote(f"{title} {year}" if year else title, safe="")
    return f"https://scholar.google.com/scholar?q={q}"

# (2025) Title. JOURNAL. 23, 1
PUB_LINE_RE = re.compile(
    r"^\s*\((\d{4})\)\s*(.+?)\.\s*([A-Z0-9&\-\s\.\(\)]+?)\.\s*(.+)?$",
    re.IGNORECASE
)

def parse_publications_block(block: str) -> List[Dict[str, Any]]:
    res = []
    if not block:
        return res
    for raw in block.splitlines():
        raw = raw.strip()
        if not raw or not raw.startswith("("):
            continue
        m = PUB_LINE_RE.match(raw)
        if not m:
            ym = re.match(r"^\((\d{4})\)\s*(.*)$", raw)
            if not ym:
                continue
            year = int(ym.group(1))
            rest = ym.group(2)
            parts = [p.strip() for p in rest.split(".") if p.strip()]
            if not parts:
                continue
            title = parts[0]
            journal = parts[1] if len(parts) >= 2 else ""
            res.append({"year": year, "title": title, "journal": journal, "raw": raw})
            continue
        year = int(m.group(1))
        title = m.group(2).strip()
        journal = m.group(3).strip(" .")
        res.append({"year": year, "title": title, "journal": journal, "raw": raw})
    return res

def crossref_lookup(title: str, year: Optional[int]) -> Optional[Dict[str, Any]]:
    try:
        params = {
            "query.title": title,
            "rows": 5,
            "select": "DOI,title,author,container-title,issued,abstract,is-referenced-by-count",
            "sort": "score"
        }
        if year:
            params["filter"] = f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"
        r = requests.get("https://api.crossref.org/works", params=params, headers=user_agent(), timeout=15)
        r.raise_for_status()
        items = r.json().get("message", {}).get("items", [])
        if not items:
            return None
        it = items[0]
        doi = it.get("DOI")
        abstract = clean_jats(it.get("abstract") or "")
        cont = it.get("container-title") or []
        journal = cont[0] if cont else ""
        issued = it.get("issued", {})
        y = None
        if "date-parts" in issued and issued["date-parts"]:
            y = issued["date-parts"][0][0] if issued["date-parts"][0] else None
        authors = []
        for a in it.get("author", []) or []:
            name = " ".join([x for x in [a.get("given"), a.get("family")] if x])
            authors.append(name.strip())
        cites = it.get("is-referenced-by-count")
        return {
            "doi": doi,
            "abstract": abstract or None,
            "venue": journal or None,
            "year": y or year,
            "authors": authors or None,
            "citation_count": cites if isinstance(cites, int) else None,
            "source_api": "crossref",
        }
    except Exception:
        return None

def openalex_lookup(title: str) -> Optional[Dict[str, Any]]:
    try:
        params = {"search": title, "per-page": 5}
        r = requests.get("https://api.openalex.org/works", params=params, headers=user_agent(), timeout=15)
        r.raise_for_status()
        results = r.json().get("results", [])
        if not results:
            return None
        w = results[0]
        doi = (w.get("doi") or "").replace("https://doi.org/", "") or None
        inv = w.get("abstract_inverted_index")
        abstract = openalex_uninvert_abstract(inv) if inv else None
        venue = w.get("host_venue", {}).get("display_name")
        year = w.get("publication_year") or w.get("from_year")
        citation_count = w.get("cited_by_count")
        authors = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
        return {
            "doi": doi,
            "abstract": abstract,
            "venue": venue,
            "year": year,
            "authors": authors or None,
            "citation_count": citation_count if isinstance(citation_count, int) else None,
            "source_api": "openalex",
        }
    except Exception:
        return None

def load_test_records(path: str):
    recs = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return recs

def publications_block_of(record: Dict[str, Any]) -> Optional[str]:
    for item in record.get("before_summary", []) or []:
        if item.get("type") == "publications":
            return item.get("content")
    return None

def enrich_one_pub(prof: Dict[str, Any], pub_line: Dict[str, Any]) -> Dict[str, Any]:
    title = pub_line.get("title", "").strip()
    year = pub_line.get("year")
    journal_guess = pub_line.get("journal") or None

    meta = crossref_lookup(title, year)
    if not meta or not (meta.get("abstract") or "").strip():
        alt = openalex_lookup(title)
        if alt:
            if not meta:
                meta = alt
            else:
                # 보강: 메타에 abstract 없으면 alt의 abstract 채움 등
                for k in ["abstract", "venue", "doi", "year", "authors", "citation_count", "source_api"]:
                    if not meta.get(k) and alt.get(k):
                        meta[k] = alt[k]

    # 최종 abstract 텍스트
    abstract = (meta.get("abstract") if meta else None)
    if isinstance(abstract, str):
        abstract = abstract.strip() or None

    return {
        "professor_name": prof.get("professor_name"),
        "university": prof.get("university"),
        "department": prof.get("department"),
        "title": title,
        "publication_year": (meta.get("year") if meta else year),
        "journal": (meta.get("venue") or journal_guess or ""),
        "abstract": abstract,  # ← 성공 판단은 이 값의 유무로
        "google_scholar_url": build_scholar_url(title, year),
        "citation_count": (meta.get("citation_count") if meta else None),
        "doi": (meta.get("doi") if meta else None),
        "arxiv_id": None,
        "pubmed_id": None,
        "venue": meta.get("venue") if meta else journal_guess,
        "authors": (meta.get("authors") if meta else None),
        "source_api": (meta.get("source_api") if meta else None),
        "retrieved_at": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }

def main():
    records = load_test_records(TEST_INPUT)
    selected = [r for r in records if r.get("professor_name") in TARGET_PROFESSORS]

    total_pubs = success_count = fail_count = 0

    with open(OUTPUT_JSONL, "w", encoding="utf-8") as out:
        for prof in selected:
            block = publications_block_of(prof)
            if not block:
                continue
            pubs = parse_publications_block(block)
            for pub in pubs:
                total_pubs += 1
                try:
                    enriched = enrich_one_pub(prof, pub)
                    # === 성공 기준: abstract가 비어있지 않을 때만 ===
                    if isinstance(enriched.get("abstract"), str) and enriched["abstract"].strip():
                        success_count += 1
                        status = "SUCCESS"
                    else:
                        fail_count += 1
                        status = "FAIL(no_abstract)"
                    out.write(json.dumps(enriched, ensure_ascii=False) + "\n")

                    # 5개마다 진행 로그 + 현재 성공률
                    if total_pubs % 5 == 0:
                        print(f"[{success_count}/{total_pubs}] Success rate: {success_count/total_pubs:.2%}")

                    time.sleep(0.3)
                except Exception as e:
                    fail_count += 1
                    print(f"[ERROR] {prof.get('professor_name')} - {pub.get('title')} → {e}")
                    out.write(json.dumps({
                        "error": str(e),
                        "professor_name": prof.get("professor_name"),
                        "department": prof.get("department"),
                        "raw_pub_line": pub.get("raw"),
                        "retrieved_at": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"
                    }, ensure_ascii=False) + "\n")

    print("\n=== Completed ===")
    print(f"Total processed: {total_pubs}")
    print(f"Success (has abstract): {success_count}")
    print(f"Failed (no abstract or error): {fail_count}")
    print(f"Success rate: {(success_count/total_pubs)*100:.2f}%")

if __name__ == "__main__":
    main()
