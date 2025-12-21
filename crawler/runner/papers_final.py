# -*- coding: utf-8 -*-
"""
배치 스크립트:
- 같은 디렉토리의 test_labs_combined.jsonl (한 줄=한 교수 JSON) 전체 처리
- publications는 줄바꿈(\n) 기준 한 줄=한 논문으로 파싱 (HTML 태그/엔티티 정리 포함)
- OpenAlex만 사용(빠름, API키 불필요). 필요 시 USE_ONLY_OPENALEX=False로 확장 가능
- 진행 로그, 체크포인트 저장, 간단 캐시 포함
- 출력: papers.csv, papers.json (+ 옵션: papers_stream.jsonl)

추가 기능:
1) abstract 수집 성공률 향상
   - OpenAlex에서 못 가져오면 논문 페이지 HTML에서 abstract 추출 시도
2) DOI 수집 및 DOI 기반 paper_url 설정
3) abstract 미수집 시 paper_url 접근하여 abstract 추가 추출
4) abstract/DOI 수집 상태를 터미널에 실시간 로그로 출력
5) 옵션에 따라 jsonl로도 실시간 스트리밍 저장
6) abstract/DOI 성공률(% )을 실시간으로 통계 출력
"""

import os
import re
import csv
import json
import html
import time
import urllib.parse as up
import requests
from bs4 import BeautifulSoup  # pip install beautifulsoup4

# ===== 설정 =====
INPUT_PATH = "../../data/json/final_labs.jsonl"  # 입력 JSONL 파일 경로
OUTPUT_CSV = "../../data/papers.csv"
OUTPUT_JSON = "../../data/json/papers.json"
OUTPUT_JSONL = "../../data/json/papers_stream.jsonl"   # 실시간 jsonl 출력. 사용 안 하려면 None으로

CONTACT_EMAIL = "imowlholic@gmail.com"   # OpenAlex mailto → 실제 이메일로 교체 권장
OPENALEX_BASE = "https://api.openalex.org"

USE_ONLY_OPENALEX = True       # 다른 소스까지 쓸 거면 False로 확장
VERBOSE = True                 # 진행상황 로그 출력
CHECKPOINT_EVERY = 200         # N행마다 CSV/JSON 중간 저장

# 선택적 제한(검증용): None이면 제한 없음
MAX_PROFS = None               # 예: 50 → 상위 50명 교수만
MAX_PAPERS_PER_PROF = None     # 예: 10 → 교수당 10편만 (아직 미사용)

# 일반 웹 요청 헤더 (논문 페이지 HTML 추출용)
HTML_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LASER-paper-bot/0.1; +mailto:%s)" % CONTACT_EMAIL
}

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
    1) DOI URL(https://doi.org/...)
    2) 퍼블리셔 랜딩(landing_page_url)
    3) OA URL(best_oa_location.url)
    4) 백업: 구글 스칼라 검색 URL
    """
    doi_url = meta.get("doi_url")
    landing_page_url = meta.get("landing_page_url")
    oa_url = meta.get("oa_url")

    if doi_url:
        return doi_url
    if landing_page_url:
        return landing_page_url
    if oa_url:
        return oa_url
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

def openalex_search_by_title_once(title, year=None):
    """OpenAlex 한 번 호출."""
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
            "doi": doi or None,
            "landing_page_url": landing_page_url,
            "oa_url": oa_url,
            "doi_url": doi_url,
            "raw": it
        })
    return cands

def openalex_search_by_title(title, year=None):
    """
    abstract 수집률 향상을 위해:
    1) 제목 + 연도로 시도
    2) 실패 시 연도 없이 제목만으로 재시도
    """
    cands = openalex_search_by_title_once(title, year)
    if cands:
        return cands
    cands = openalex_search_by_title_once(title, None)
    return cands

def pick_best(title, year, candidates):
    """
    1) 제목 정규화 완전일치(대소문자/공백 무시)
    2) 연도 근접(±1년)
    3) 첫 후보
    """
    if not candidates:
        return None
    t0 = norm_title(title).lower()
    for c in candidates:
        if norm_title(c.get("title", "")).lower() == t0:
            return c
    if year:
        try:
            y_int = int(year)
            near = [c for c in candidates if c.get("year") and abs(int(c["year"]) - y_int) <= 1]
            if near:
                return near[0]
        except ValueError:
            pass
    return candidates[0]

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
    if not pub_text:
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

def extract_year_title2(line: str):
    """
    publications 한 줄에서 (year, title) 추출.
    - 앞에 붙는 번호(1), 1., 1) 등은 모두 제거
    - 대표 패턴:
      0) Author... (2008). Title. Journal...
      1) (2008) Title. Journal...
      2) 2008 Title. Journal...
      3) 기타: 첫 마침표 전을 title로 보고, 본문 어딘가의 연도를 year로 사용
    """
    if not line:
        return None, None

    # 공백·줄바꿈 정리
    line = re.sub(r"\s+", " ", line).strip()

    # ① 앞에 붙는 번호(1), 1., 1), 1 ) 등 제거
    #    예: "1) ", "1. ", "12) ", "3.  " 등
    line = re.sub(r"^\s*\d+\s*[\)\.\-]\s*", "", line)

    # ===== 패턴 0: "Author... (2008). Title. Journal..." =====
    #  예시:
    #   "So Yong Kim, Tae Jin Kim, Ki-Young Lee (2008). A novel function ... FEBS letters. ..."
    m = re.match(
        r"""
        ^(.+?)                      # 저자/앞부분 (non-greedy)
        \(\s*((?:19|20)\d{2})\s*\)  # (연도)
        \.\s*                       # "). " 구분
        (.+?)                       # 제목 부분
        \.\s+.+$                    # 그 뒤 저널/권수 등
        """,
        line,
        re.VERBOSE,
    )
    if m:
        year = m.group(2)
        title = m.group(3).strip()
        return year, title

    # ===== 패턴 1: "(2008) Title. Journal..." / "2008 Title. Journal..." =====
    m = re.match(r"^\(?((?:19|20)\d{2})\)?\s*[)\.]?\s*(.+?)\.\s+.+$", line)
    if m:
        year = m.group(1)
        title = m.group(2).strip()
        return year, title

    # ===== 패턴 2: "(2008) Title" / "2008 Title" (저널 정보가 아예 없거나 안 붙은 경우) =====
    m = re.match(r"^\(?((?:19|20)\d{2})\)?\s*[)\.]?\s*(.+?)\s*$", line)
    if m:
        year = m.group(1)
        title = m.group(2).strip()
        return year, title

    # ===== 패턴 3: 그 외 잡다한 경우 → fallback =====
    #  - 본문 어딘가에서 연도 하나 찾아보고
    #  - 첫 마침표 전까지를 제목 후보로 사용
    year = None
    ym = re.search(r"\b(19|20)\d{2}\b", line)
    if ym:
        year = ym.group(0)

    # 제목 후보: 첫 마침표 전
    pm = re.search(r"\.\s+", line)
    if pm:
        title = line[:pm.start()].strip()
    else:
        title = line.strip()

    # 혹시 제목 앞에 "(2008)" 같은 게 다시 붙어 있으면 제거
    title = re.sub(r"^\(?\d{4}\)?\s*[)\.]?\s*", "", title).strip()

    return year, (title or None)


# 메모리 캐시(같은 쿼리 중복 방지)
CACHE = {}
def cache_key(title, year):
    return f"{norm_title(title).lower()}|{year or ''}"

def resolve_paper(title, year=None):
    k = cache_key(title, year)
    if k in CACHE:
        return CACHE[k]

    try:
        cands = openalex_search_by_title(title, year)
    except Exception:
        cands = []
    meta = pick_best(title, year, cands) if cands else None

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
        "professor_name",
        "university",
        "department",
        "title",
        "publication_year",
        "abstract",
        "google_scholar_url",
        "paper_url",
        "citation_count",
        "doi",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(rows, jf, ensure_ascii=False, indent=2)

# ===== HTML 기반 abstract/DOI 추출 유틸 =====

def fetch_html(url: str, timeout: int = 20) -> str | None:
    """논문 페이지 HTML을 가져온다. PDF 등은 Content-Type 검사로 제외."""
    try:
        resp = requests.get(url, headers=HTML_HEADERS, timeout=timeout, allow_redirects=True)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    ct = resp.headers.get("Content-Type", "").lower()
    if "html" not in ct:
        return None
    return resp.text

def extract_abstract_from_html(html_text: str) -> str | None:
    """퍼블리셔 공통 패턴을 이용해 abstract 텍스트 추출 시도."""
    try:
        soup = BeautifulSoup(html_text, "html.parser")
    except Exception:
        return None

    # 1) meta 태그
    meta_names = [
        "dc.description",
        "dc.Description",
        "citation_abstract",
        "description",
        "prism.teaser",
    ]
    for m in soup.find_all("meta"):
        name = (m.get("name") or m.get("property") or "").lower()
        if name in [n.lower() for n in meta_names]:
            content = m.get("content") or ""
            content = re.sub(r"\s+", " ", content).strip()
            if len(content) > 40:
                return content

    # 2) class/id에 abstract 포함
    candidates = []
    selectors = [
        "section.abstract",
        "div.abstract",
        "div#abstract",
        "div.article__abstract",
        "div#Abs1-content",
        "div.NLM_abstract",
        "section#abstract",
        "div#abstracts",
        "p.abstract",
        "p#abstract",
    ]
    for sel in selectors:
        for el in soup.select(sel):
            txt = " ".join(el.stripped_strings)
            txt = re.sub(r"\s+", " ", txt).strip()
            if len(txt) > 40:
                candidates.append(txt)

    for el in soup.find_all(["div", "section", "p"]):
        attrs = " ".join([
            " ".join(el.get("class", [])),
            el.get("id") or ""
        ]).lower()
        if "abstract" in attrs:
            txt = " ".join(el.stripped_strings)
            txt = re.sub(r"\s+", " ", txt).strip()
            if len(txt) > 40:
                candidates.append(txt)

    if not candidates:
        return None

    best = max(candidates, key=len)
    if len(best) > 5000:
        best = best[:5000]
    return best or None

def extract_doi_from_html(html_text: str) -> str | None:
    """HTML에서 DOI 추출 시도."""
    try:
        soup = BeautifulSoup(html_text, "html.parser")
    except Exception:
        soup = None

    if soup is not None:
        for m in soup.find_all("meta"):
            name = (m.get("name") or m.get("property") or "").lower()
            if "doi" in name:
                content = (m.get("content") or "").strip()
                m2 = re.search(r"10\.\d{4,9}/[^\s\"'<>\)]+", content)
                if m2:
                    return m2.group(0)

    m = re.search(r"10\.\d{4,9}/[^\s\"'<>\)]+", html_text)
    if m:
        return m.group(0)
    return None

# ===== 메인 루프 =====

def main():
    prof_list = load_jsonl(INPUT_PATH)
    if MAX_PROFS:
        prof_list = prof_list[:MAX_PROFS]

    rows = []
    total_lines = 0

    # 통계용 카운터
    stat_interval = 50  # 몇 편마다 통계 찍을지
    c_total = 0
    c_abs_total = 0
    c_abs_from_openalex = 0
    c_abs_from_html = 0
    c_doi = 0
    c_no_abstract = 0

    # jsonl 실시간 기록용
    jsonl_f = None
    if OUTPUT_JSONL:
        jsonl_f = open(OUTPUT_JSONL, "w", encoding="utf-8")

    try:
        for pi, prof in enumerate(prof_list, 1):
            pname = prof.get("professor_name")
            univ = prof.get("university")
            dept = prof.get("department")

            pubs_item = next((x for x in prof.get("before_summary", []) if x.get("type") == "publications"), None)
            if not pubs_item:
                continue

            pub_content = pubs_item.get("content")
            lines = split_publications_lines(pub_content)
            if not lines:
                if VERBOSE:
                    print(f"[skip] no publications content for {pname}")
                continue

            for ln in lines:
                # 만약 department가 Medicine인 경우, extract_year_title2 사용
                if dept and "medicine" in dept.lower():
                    year, title = extract_year_title2(ln)
                else:
                  year, title = extract_year_title(ln)
                if not title:
                    continue

                meta = resolve_paper(title, year)

                # --- 메타 → row 기본값 ---
                abstract_source = None  # "openalex", "html", None

                if meta:
                    out_title = meta.get("title") or title
                    out_year = meta.get("year") or year
                    abstract = meta.get("abstract")
                    cited = meta.get("citation_count")
                    doi = meta.get("doi")
                    scholar_url = scholar_search_url(out_title, out_year)
                    paper_url = pick_paper_url(meta, scholar_url)

                    if abstract:
                        abstract_source = "openalex"
                else:
                    out_title = title
                    out_year = year
                    abstract = None
                    cited = None
                    doi = None
                    scholar_url = scholar_search_url(out_title, out_year)
                    paper_url = scholar_url

                # --- HTML fallback ---
                need_abstract = not abstract or len(str(abstract).strip()) < 10
                if need_abstract and paper_url and "scholar.google." not in paper_url:
                    html_text = fetch_html(paper_url)
                    if html_text:
                        abs_html = extract_abstract_from_html(html_text)
                        if abs_html:
                            abstract = abs_html
                            abstract_source = "html"
                        doi_html = extract_doi_from_html(html_text)
                        if doi_html and not doi:
                            doi = doi_html
                            paper_url = f"https://doi.org/{doi_html}"

                # DOI가 있는데 paper_url이 아직도 스칼라면 교체
                if doi and ("scholar.google." in str(paper_url) or not paper_url):
                    paper_url = f"https://doi.org/{doi}"

                row = {
                    "professor_name": pname,
                    "university": univ,
                    "department": dept,
                    "title": out_title,
                    "publication_year": out_year,
                    "abstract": abstract,
                    "google_scholar_url": scholar_url,
                    "paper_url": paper_url,
                    "citation_count": cited,
                    "doi": doi,
                }
                rows.append(row)

                # ===== 통계 업데이트 =====
                c_total += 1
                has_abs = bool(abstract and str(abstract).strip())
                has_doi = bool(doi)

                if has_abs:
                    c_abs_total += 1
                    if abstract_source == "openalex":
                        c_abs_from_openalex += 1
                    elif abstract_source == "html":
                        c_abs_from_html += 1
                else:
                    c_no_abstract += 1

                if has_doi:
                    c_doi += 1

                # ----- 논문별 로그 -----
                if VERBOSE:
                    if has_abs and has_doi:
                        status = "abstract+doi"
                    elif has_abs:
                        status = "abstract_only"
                    elif has_doi:
                        status = "doi_only"
                    else:
                        status = "no_abstract"

                    short_title = (out_title or "")[:70]
                    print(f"[paper] {status:13} | {out_year} | {short_title}")

                # ----- jsonl 실시간 기록 -----
                if jsonl_f is not None:
                    json.dump(row, jsonl_f, ensure_ascii=False)
                    jsonl_f.write("\n")
                    jsonl_f.flush()

                total_lines += 1

                # ----- 진행률 + 성공률 통계 출력 -----
                if VERBOSE and c_total % stat_interval == 0:
                    abs_rate = (c_abs_total / c_total) * 100 if c_total else 0.0
                    html_rate = (c_abs_from_html / c_total) * 100 if c_total else 0.0
                    doi_rate = (c_doi / c_total) * 100 if c_total else 0.0
                    print(
                        f"[stats] papers={c_total} | "
                        f"abstract={c_abs_total} ({abs_rate:.1f}%) "
                        f"[openalex={c_abs_from_openalex}, html={c_abs_from_html} ({html_rate:.1f}%)] | "
                        f"doi={c_doi} ({doi_rate:.1f}%) | no_abs={c_no_abstract}"
                    )

                # 체크포인트 저장
                if total_lines % CHECKPOINT_EVERY == 0:
                    save_outputs(rows, OUTPUT_CSV, OUTPUT_JSON)
                    if VERBOSE:
                        print(f"[checkpoint] saved {len(rows)} rows -> {OUTPUT_CSV}, {OUTPUT_JSON}")

                time.sleep(0.03)  # 예의상 딜레이

    finally:
        if jsonl_f is not None:
            jsonl_f.close()

    # ===== 최종 요약 통계 =====
    abs_rate = (c_abs_total / c_total) * 100 if c_total else 0.0
    html_rate = (c_abs_from_html / c_total) * 100 if c_total else 0.0
    doi_rate = (c_doi / c_total) * 100 if c_total else 0.0

    save_outputs(rows, OUTPUT_CSV, OUTPUT_JSON)
    print(f"[done] total rows={len(rows)} -> {OUTPUT_CSV}, {OUTPUT_JSON}")
    if OUTPUT_JSONL:
        print(f"[done] jsonl stream -> {OUTPUT_JSONL}")

    print(
        f"[summary] papers={c_total} | "
        f"abstract={c_abs_total} ({abs_rate:.1f}%) "
        f"[openalex={c_abs_from_openalex}, html={c_abs_from_html} ({html_rate:.1f}%)] | "
        f"doi={c_doi} ({doi_rate:.1f}%) | no_abs={c_no_abstract}"
    )

if __name__ == "__main__":
    main()
