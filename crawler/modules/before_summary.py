# crawler/modules/before_summary.py
from typing import Dict, Any, List, Optional
from datetime import datetime
from bs4 import BeautifulSoup

from crawler.utils.readability import extract_main
from crawler.utils.text import normalize_space, detect_lang, truncate_by_paragraph
from crawler.configs.selectors import get_field_rule
import re

def _pick_scope(soup: BeautifulSoup) -> BeautifulSoup:
    """상세 페이지 공통 스코프 제한."""
    for sel in ["div.faculty-view-box.researchInterest_view_box"]: #"div.faculty-view-box.jorunalArticle_view_box"]:
        cand = soup.select_one(sel)
        if cand:
            return cand
    return soup

def _pick_scope2(soup: BeautifulSoup) -> BeautifulSoup:
    """상세 페이지 공통 스코프 제한."""
    for sel in ["div.faculty-view-box.jorunalArticle_view_box"]:
        cand = soup.select_one(sel)
        if cand:
            return cand
    return None

def _pick_scope3(soup: BeautifulSoup) -> BeautifulSoup:
    """상세 페이지 공통 스코프 제한."""
    for sel in ['a.btn_tab[data-target="prof_tab03"]']:
        cand = soup.select_one(sel)
        if cand:
            return cand
    return None

def _collect_field_text(scope: BeautifulSoup, field_name: str) -> Optional[str]:
    """
    FIELD_RULES[field_name]를 따라 텍스트를 수집/정제한다.
    - selectors: CSS 선택자 목록
    - collect_mode: "concat_all" 지원
    - join_with: 결합 구분자
    - min_chars: 최소 길이 필터
    - postprocess: ["normalize_space"]만 반영 (필요 시 확장 가능)
    """
    try:
        rule = get_field_rule(field_name)
    except KeyError:
        return None

    selectors = rule.get("selectors", [])
    collect_mode = rule.get("collect_mode", "concat_all")
    join_with = rule.get("join_with", "\n")
    min_chars = int(rule.get("min_chars", 0))
    postprocess = rule.get("postprocess", [])

    chunks: List[str] = []

    for sel in selectors:
        # 여러 셀렉터가 같은 필드를 가리키는 경우를 고려해 select() 사용
        for el in scope.select(sel):
            txt = normalize_space(el.get_text(" ", strip=True))
            if len(txt) >= min_chars:
                chunks.append(txt)

    if not chunks:
        return None

    if collect_mode == "concat_all":
        out = join_with.join(chunks)
    else:
        # 필요 시 다른 모드 확장 가능
        out = join_with.join(chunks)

    # 간단 postprocess 적용
    if "normalize_space" in postprocess:
        out = normalize_space(out)

    return out or None

# 교수 상세페이지의 url과 html 원문과 연구실 홈페이지의 url, html 원문
def make_before_summary_blocks(detail_url: str, detail_html: str,
                               lab_home_url: Optional[str], lab_home_html: Optional[str]) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []

    # detail
    # more page의 HTML에서 본문 추출
    # text, removed = extract_main(detail_html, prefer_selectors=[".faculty-info-box", "main", "article"])
    # text = normalize_space(text).replace("\n ", "\n")
    # lang = detect_lang(text)
    # blocks.append({
    #     "type": "faculty_detail",
    #     "source_url": detail_url,
    #     "lang": lang,
    #     "content": truncate_by_paragraph(text, 12000),
    #     "content_length": len(text),
    #     "removed_sections": removed,
    #     "fetched_at": datetime.utcnow().isoformat() + "Z"
    # })

    soup = BeautifulSoup(detail_html, "html.parser")
    scope = _pick_scope(soup)

    # 연구 주제
    scope = soup.select_one("div.faculty-view-box.researchInterest_view_box") or soup
    ra_text = _collect_field_text(scope, "research_area")
    if ra_text:
        blocks.append({
            "type": "research_area",
            "source_url": detail_url,
            "lang": detect_lang(ra_text),
            "content": truncate_by_paragraph(ra_text, 12000),
            "content_length": len(ra_text),
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    scope = _pick_scope2(soup)

    if not scope:
    # 스코프(div.faculty-view-box.jorunalArticle_view_box)가 없을 때
    # 구조는 유지하되 content=None으로 기록
        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": None,
            "content": None,               # 핵심 포인트
            "content_length": 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })
    else:
        pub_text = _collect_field_text(scope, "publications")
        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": detect_lang(pub_text) if pub_text else None,
            "content": truncate_by_paragraph(pub_text, 12000) if pub_text else None,
            "content_length": len(pub_text) if pub_text else 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    # lab home
    # if lab_home_url and lab_home_html:
    #     text2, removed2 = extract_main(lab_home_html, prefer_selectors=["main", "article", "#content", ".content"])
    #     text2 = normalize_space(text2).replace("\n ", "\n")
    #     lang2 = detect_lang(text2)
    #     blocks.append({
    #         "type": "lab_home",
    #         "source_url": lab_home_url,
    #         "lang": lang2,
    #         "content": truncate_by_paragraph(text2, 12000),
    #         "content_length": len(text2),
    #         "removed_sections": removed2,
    #         "fetched_at": datetime.utcnow().isoformat() + "Z"
    #     })

    return blocks

def make_before_summary_blocks2(
    detail_url: str,
    detail_html: str,
    lab_home_url: Optional[str],
    lab_home_html: Optional[str],
) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []

    soup = BeautifulSoup(detail_html, "html.parser")

    # =======================
    # 1) 연구 주제 (research_area)
    #    div#prof_tab03.prof_tab > div.prof_detail.prof_detail3 > h3.tt_s > ul
    # =======================
    # h3.tt_s 안의 ul 선택 (li들은 get_text에서 같이 처리)
    ra_ul = soup.select_one(
        "#prof_tab03.prof_tab div.prof_detail.prof_detail3 ul"
    )

    if ra_ul is None:
        ra_text: Optional[str] = None
    else:
        # li 여러 개가 있다면 줄바꿈으로 구분되도록 추출
        ra_text = ra_ul.get_text(separator="\n", strip=True)

    if ra_text:
        blocks.append({
            "type": "research_area",
            "source_url": detail_url,
            "lang": detect_lang(ra_text),
            "content": truncate_by_paragraph(ra_text, 12000),
            "content_length": len(ra_text),
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })
    else:
        blocks.append({
            "type": "research_area",
            "source_url": detail_url,
            "lang": None,
            "content": None,
            "content_length": 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    # =======================
    # 2) publications (기존 방식 유지)
    #    #prof_tab02 div.prof_detail.prof_detail4 ul
    # =======================
    scope = _pick_scope3(soup)

    # tab_content = soup.select_one("#prof_tab02 div.prof_detail.prof_detail4 ul")
    # if tab_content is None:
    #     blocks.append({
    #         "type": "publications",
    #         "source_url": detail_url,
    #         "lang": None,
    #         "content": None,
    #         "content_length": 0,
    #         "removed_sections": None,
    #         "fetched_at": datetime.utcnow().isoformat() + "Z",
    #     })
    # else:
    #     pub_text = tab_content.get_text(separator="\n", strip=True)
    #     blocks.append({
    #         "type": "publications",
    #         "source_url": detail_url,
    #         "lang": detect_lang(pub_text) if pub_text else None,
    #         "content": truncate_by_paragraph(pub_text, 12000) if pub_text else None,
    #         "content_length": len(pub_text) if pub_text else 0,
    #         "removed_sections": None,
    #         "fetched_at": datetime.utcnow().isoformat() + "Z",
    #     })

    tab_content = soup.select_one("#prof_tab02 div.prof_detail.prof_detail4 ul")
    if tab_content is None:
        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": None,
            "content": None,
            "content_length": 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })
    else:
        # li들을 개별적으로 수집
        items = []
        for li in tab_content.select("li"):
            # li 내부 텍스트를 가져오되, 내부 개행 제거
            raw = li.get_text(" ", strip=True)   # separator=" " 로 내부 줄바꿈을 공백으로 대체
            cleaned = re.sub(r"\s+", " ", raw).strip()  # 공백/개행 연속 제거
            if cleaned:
                items.append(cleaned)

        # li 사이를 \n 으로 연결 (각 논문 1줄)
        pub_text = "\n".join(items)

        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": detect_lang(pub_text) if pub_text else None,
            "content": truncate_by_paragraph(pub_text, 12000) if pub_text else None,
            "content_length": len(pub_text) if pub_text else 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    return blocks

def make_before_summary_blocks3(
    detail_url: str,
    detail_html: str,
    lab_home_url: Optional[str],
    lab_home_html: Optional[str],
) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []

    soup = BeautifulSoup(detail_html, "html.parser")

    # ==========================
    # 1) ul.ul-type01 전체 수집
    # ==========================
    uls = soup.select("ul.ul-type01")

    # --------------------------------
    # 1️⃣ 연구 주제 (uls[1] 기준)
    # --------------------------------
    ra_text: Optional[str] = None

    if len(uls) >= 2:
        ra_ul = uls[1]  # 두 번째 ul.ul-type01

        ra_items: List[str] = []
        for li in ra_ul.select("li"):
            # li 안의 텍스트를 한 줄로 정리
            txt = li.get_text(" ", strip=True)
            txt = normalize_space(txt)
            if txt:
                ra_items.append(txt)

        # 연구 주제는 첫 번째 li만 사용 (필요하면 "\n".join(ra_items)로 변경 가능)
        if ra_items:
            ra_text = ra_items[0]

    # 연구 주제 block
    if ra_text:
        blocks.append({
            "type": "research_area",
            "source_url": detail_url,
            "lang": detect_lang(ra_text),
            "content": truncate_by_paragraph(ra_text, 12000),
            "content_length": len(ra_text),
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })
    else:
        blocks.append({
            "type": "research_area",
            "source_url": detail_url,
            "lang": None,
            "content": None,
            "content_length": 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    # --------------------------------
    # 2️⃣ publications (uls[2] 기준, <br> 처리)
    # --------------------------------
    pub_text: Optional[str] = None

    if len(uls) >= 3:
        pub_ul = uls[2]  # 세 번째 ul.ul-type01

        # 보통 구조: pub_ul 안에 li 하나, 그 안에 <br>로 논문 구분
        li = pub_ul.select_one("li")
        if li:
            # 🔹 <br>를 "\n"으로 치환
            for br in li.select("br"):
                br.replace_with("\n")

            raw = li.get_text(separator="\n", strip=True)

            # 연속 개행/공백 정리
            lines = [normalize_space(x) for x in raw.splitlines() if x.strip()]
            if lines:
                pub_text = "\n".join(lines)

    # publications block
    if pub_text:
        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": detect_lang(pub_text),
            "content": truncate_by_paragraph(pub_text, 12000),
            "content_length": len(pub_text),
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })
    else:
        blocks.append({
            "type": "publications",
            "source_url": detail_url,
            "lang": None,
            "content": None,
            "content_length": 0,
            "removed_sections": None,
            "fetched_at": datetime.utcnow().isoformat() + "Z",
        })

    return blocks