# -*- coding: utf-8 -*-
"""
단일 교수 데이터 1건만 테스트하는 스크립트
- publications를 줄바꿈(\n) 기준으로 분리
- (YYYY) Title. Journal ... 형태를 우선 파싱
- OpenAlex만 조회(빠르고 키 불필요)
- CSV/JSON 동시 출력
"""

import re
import csv
import json
import html
import time
import urllib.parse as up
import requests

# ====== 설정 ======
CONTACT_EMAIL = "imowlholic@gmail.com"   # Crossref/OpenAlex 예절용 (OpenAlex mailto에 사용)
OPENALEX_BASE = "https://api.openalex.org"

# ====== 입력 데이터(질문에 주신 JSON 1건 그대로 붙여넣음) ======
prof = {
    "professor_name": "권재영",
    "e-mail": "jykwon@skku.edu",
    "university": "Sungkyunkwan University",
    "department": "Biological Sciences",
    "summary": None,
    "homepage_url": "https://sites.google.com/view/neurogenetics-skku/home",
    "google_scholar_url": None,
    "image_url": "https://cscience.skku.edu/_attach/professor/OnsWHRVgYvVrhncUXlkg.jpg",
    "education_text": "(박사) 2000 ~ 2003 연세대학교 생물학과",
    "before_summary": [
        {
            "type": "research_area",
            "source_url": "https://cscience.skku.edu/cscience/intro/faculty_bio.do?mode=view&perId=LZStrOwOQpgFgZgrgrAJgJwAkCWBqEBZAzgFgHMB3AawC0BlAQQF5ag &",
            "lang": "en",
            "content": "All animals are born with a set of instincts, or innate behaviors, and our main questions are how complex behaviors are organized in the nervous system and how they are programmed during development. For this, the chemosensory system would be one of the most excellent models. Smell and taste are known to be important for sensing predators, selecting mates as well as finding food. We would like to trace the neuronal pathways that mediate a complex instinctive behavior such as feeding, from sensory input through to motor output. We are using the fruit fly as a model system to study chemosensation.",
            "content_length": 602,
            "removed_sections": None,
            "fetched_at": "2025-11-05T07:17:44.654630Z"
        },
        {
            "type": "publications",
            "source_url": "https://cscience.skku.edu/cscience/intro/faculty_bio.do?mode=view&perId=LZStrOwOQpgFgZgrgrAJgJwAkCWBqEBZAzgFgHMB3AawC0BlAQQF5ag &",
            "lang": "en",
            "content": "(2025) Food hardness preference reveals multisensory contributions of fly larval gustatory organs in behaviour and physiology. PLOS BIOLOGY. 23, 1\n(2025) An evolutionarily conserved cation channel tunes the sensitivity of gustatory neurons to ephaptic inhibition in Drosophila.. PROCEEDINGS OF THE NATIONAL ACADEMY OF SCIENCES OF THE UNITED STATES OF AMERICA. 122, 3\n(2024) Drosophila HCN mediates gustatory homeostasis by preserving sensillar transepithelial potential in sweet environments. ELIFE. 13,\n(2024) Molecular and cellular basis of sodium sensing in Drosophila labellum. ISCIENCE. 27, 7\n(2024) Molecular and cellular organization of odorant binding protein genes in Drosophila. HELIYON. 10, 9\n(2023) Nanoporous MoS<sub>2</sub> Field-Effect Transistor Based Artificial Olfaction: Achieving Enhanced Volatile Organic Compound Detection Inspired by the <i>Drosophila</i> Olfactory System. ACS NANO. 17, 21\n(2021) Taste sensing and sugar detection mechanisms in Drosophila larval primary taste center. ELIFE. 10, e67844\n(2021) Spatiotemporal organization of enteroendocrine peptide expression in Drosophila. JOURNAL OF NEUROGENETICS. 35, 4\n(2021) Identification and characterization of GAL4 drivers that mark distinct cell types and regions in the Drosophila adult gut. JOURNAL OF NEUROGENETICS. 35, 1\n(2020) Cellular Basis of Bitter-Driven Aversive Behaviors in Drosophila Larva. ENEURO. 7, 2\n(2018) Drosophila Gr64e mediates fatty acid sensing via the phospholipase C pathway. PLOS GENETICS. 14, 2\n(2017) Heterogeneity in the Drosophila gustatory receptor complexes that detect aversive compounds. NATURE COMMUNICATIONS. 8,\n(2017) Ionotropic Receptor 76b Is Required for Gustatory Aversion to Excessive Na+ in Drosophila. MOLECULES AND CELLS. 40, 10\n(2017) Deciphering the Genes for Taste Receptors for Fructose in Drosophila. MOLECULES AND CELLS. 40, 10\n(2017) Involvement of a Gr2a-Expressing Drosophila Pharyngeal Gustatory Receptor Neuron in Regulation of Aversion to High-Salt Foods. MOLECULES AND CELLS. 40, 5\n(2017) Field-Effect Transistor Biosensor Platform Fused with Drosophila Odorant-Binding Proteins for Instant Ethanol Detection. ACS APPLIED MATERIALS INTERFACES. 9, 16\n(2016) A microfluidics-based method for measuring neuronal activity in Drosophila chemosensory neurons. NATURE PROTOCOLS. 11, 12\n(2016) Nucleophile sensitivity of Drosophila TRPA1 underlies light-induced feeding deterrence. ELIFE. 5, 1\n(2016) Mechanosensory neurons control sweet sensing in Drosophila. NATURE COMMUNICATIONS. 7,\n(2016) Pyrazolodiazepine derivatives with agonist activity toward Drosophila RYamide receptor. BIOORGANIC & MEDICINAL CHEMISTRY LETTERS. 26, 20",
            "content_length": 2665,
            "removed_sections": None,
            "fetched_at": "2025-11-05T07:17:44.655985Z"
        }
    ],
    "extraction_meta": {
        "scholar_confidence": "none",
        "detail_url": "https://cscience.skku.edu/cscience/intro/faculty_bio.do?mode=view&perId=LZStrOwOQpgFgZgrgrAJgJwAkCWBqEBZAzgFgHMB3AawC0BlAQQF5ag &",
        "lab_home_url": "https://sites.google.com/view/neurogenetics-skku/home",
        "built_at": "2025-11-05T07:17:45.619339Z"
    }
}

# ====== 유틸 ======
def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", " ", t)  # 태그 제거
    t = re.sub(r"\s+", " ", t).strip()
    return t

def scholar_search_url(title, year=None):
    q = title if not year else f"{title} {year}"
    return f"https://scholar.google.com/scholar?q={up.quote(q)}"

def invert_openalex_abstract(inv):
    """OpenAlex abstract_inverted_index를 사람 읽는 문자열로 복원"""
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
    # OpenAlex는 키 없어도 됨. mailto를 달면 예의상/속도 도움
    params = {
        "filter": f"title.search:{title}",
        "mailto": CONTACT_EMAIL
    }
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
        cands.append({
            "title": it.get("display_name"),
            "year": it.get("publication_year"),
            "abstract": invert_openalex_abstract(it.get("abstract_inverted_index")),
            "citation_count": it.get("cited_by_count"),
            "doi": (it.get("doi") or "").replace("https://doi.org/", "").strip(),
            "raw": it
        })
    return cands

def pick_best(title, year, candidates):
    """아주 단순: 제목 정규화 일치 우선, 그 다음 연도 근접, 그 외 첫 후보"""
    t0 = norm_title(title).lower()
    # 1) 제목 완전 일치(대소문자/공백 무시)
    for c in candidates:
        if norm_title(c.get("title","")).lower() == t0:
            return c
    # 2) 연도 근접(±1)
    if year:
        near = [c for c in candidates if c.get("year") and abs(int(c["year"]) - int(year)) <= 1]
        if near:
            return near[0]
    # 3) 그냥 첫 번째
    return candidates[0] if candidates else None

def clean_pub_text(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = html.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)  # 태그 제거 (MoS<sub>2</sub> -> MoS 2)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()

def split_publications_lines(pub_text: str):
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

# ====== 실행 ======
def main():
    pname = prof.get("professor_name")
    univ = prof.get("university")
    dept = prof.get("department")

    pubs_item = next((x for x in prof.get("before_summary", []) if x.get("type")=="publications"), None)
    if not pubs_item:
        print("no publications content")
        return

    lines = split_publications_lines(pubs_item.get("content", ""))

    rows = []
    for idx, ln in enumerate(lines, 1):
        year, title = extract_year_title(ln)
        if not title:
            continue

        # OpenAlex 검색 (키 불필요)
        try:
            cands = openalex_search_by_title(title, year)
        except Exception as e:
            print(f"[warn] OpenAlex error on '{title[:60]}': {e}")
            cands = []

        meta = pick_best(title, year, cands) if cands else None

        if meta:
            out_title = meta.get("title") or title
            out_year = meta.get("year") or year
            abstract = meta.get("abstract")
            cited = meta.get("citation_count")
        else:
            out_title = title
            out_year = year
            abstract = None
            cited = None

        rows.append({
            "professor_name": pname,
            "university": univ,
            "department": dept,
            "title": out_title,
            "publication_year": out_year,
            "abstract": abstract,
            "google_scholar_url": scholar_search_url(out_title, out_year),
            "citation_count": cited
        })

        if idx % 5 == 0:
            print(f"[progress] {idx} lines processed...")

        time.sleep(0.05)  # 예의상 살짝 쉬기

    # CSV 저장
    fieldnames = ["professor_name","university","department","title",
                  "publication_year","abstract","google_scholar_url","citation_count"]
    with open("papers_single.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # JSON 저장
    with open("papers_single.json", "w", encoding="utf-8") as jf:
        json.dump(rows, jf, ensure_ascii=False, indent=2)

    print(f"\n[done] {len(rows)} rows saved -> papers_single.csv, papers_single.json")
    # 미리보기
    for r in rows[:3]:
        print(" -", r["title"][:100], "| year:", r["publication_year"], "| cited:", r["citation_count"])

if __name__ == "__main__":
    main()
