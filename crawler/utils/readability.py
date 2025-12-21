# crawler/utils/readability.py
# 크롤링된 HTML문서에서 주요 텍스트(본문) 추출 역할
from bs4 import BeautifulSoup
from typing import List, Tuple

#CSS 선택자 리스트
PREFER_MAIN_SELECTORS = ["main", "article", "#content", ".content", ".faculty-info-box"]
REMOVE_SELECTORS = ["nav", "footer", "header", "aside", ".sidebar", ".gnb", ".lnb", ".menu", ".breadcrumbs"]

def extract_main(html: str, prefer_selectors: List[str] = None) -> Tuple[str, List[str]]:
    soup = BeautifulSoup(html, "html.parser") #HTML 문자열을 BS객체로 변환
    removed = []

    # REMOVE_SELECTORS 리스트에 해당하는 모든 태그를 삭제
    for sel in REMOVE_SELECTORS:
        for tag in soup.select(sel):
            tag.decompose() #HTML트리에서 완전히 제거
            removed.append(sel) #제거된 선택자 리스트에 기록

    # 만일 외부에서 prefer_selectors가 주어지면 그걸 사용하고 아니면 기본값
    prefer = prefer_selectors or PREFER_MAIN_SELECTORS
    node = None
    # 본문일 가능성이 높은 HTML 블록 찾기
    for sel in prefer:
        cand = soup.select_one(sel)
        #첫번째로 텍스트가 존재하는 영역 발견시 그것을 node로 채택
        if cand and cand.get_text(strip=True):
            node = cand
            break
    # 아무것도 못 찾았다면, 전체 <body>를 본문으로 간주 혹은 soup전체 사용.
    if node is None:
        node = soup.body or soup

    # script/style 제거
    for bad in node.select("script, style, noscript"):
        bad.decompose()

    # a/img/table 등은 텍스트로
    # 모든 텍스트를 하나로 합침
    # HTML 태그는 모두 사라지고 본문 텍스트만 남음.
    text = node.get_text("\n", strip=True)
    return text, list(set(removed))
