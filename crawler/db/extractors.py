# crawler/modules/extractors.py
import re
from typing import Optional, Tuple
from bs4 import BeautifulSoup
from crawler.configs.selectors import get_lab_name_patterns, get_scholar_substrings
from crawler.db.external_scholar import search_scholar_via_gpt
from crawler.db.request_scholar import find_scholar_url
# from crawler.utils.text import normalize_space

# def _extract_text_candidates(html: Optional[str]):
#     if not html: return []
#     soup = BeautifulSoup(html, "html.parser")
#     texts = []
#     for sel in ["h1", "h2", "title"]:
#         el = soup.select_one(sel)
#         if el:
#             texts.append(el.get_text(" ", strip=True))
#     # meta og titles
#     for meta in soup.select('meta[property="og:title"], meta[name="og:title"], meta[property="og:site_name"]'):
#         c = meta.get("content")
#         if c: texts.append(c)
#     # 전체 텍스트의 첫 줄 큰 타이틀 유사 부분(옵션)
#     return [normalize_space(t) for t in texts if t and normalize_space(t)]

# def extract_lab_name(professor_name: str, detail_html: Optional[str], lab_home_html: Optional[str]) -> Tuple[str, str]:
#     patterns = [re.compile(p) for p in get_lab_name_patterns()]
#     # 1) lab home
#     for t in _extract_text_candidates(lab_home_html):
#         for pat in patterns:
#             m = pat.search(t)
#             if m:
#                 name = normalize_space(m.group(0))
#                 return name, "lab_home_title"
#     # 2) detail
#     for t in _extract_text_candidates(detail_html):
#         for pat in patterns:
#             m = pat.search(t)
#             if m:
#                 name = normalize_space(m.group(0))
#                 return name, "detail_title"
#     # 3) fallback
#     return f"{professor_name} Lab", "fallback_prof_name"

def extract_scholar(professor_name: str, department: str, university: str,
                    detail_html: Optional[str], lab_home_html: Optional[str]) -> Tuple[Optional[str], str]:
    subs = get_scholar_substrings()

    def _find_in(html: Optional[str]) -> Optional[str]:
        if not html: return None
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            if any(sub in href for sub in subs):
                return href
        return None

    # 1) 직접 링크 탐색
    url = _find_in(detail_html) or _find_in(lab_home_html)
    if url:
        return url, "direct"

    # # 2) GPT로 Scholar URL
    # gpt_url = search_scholar_via_gpt(professor_name, university, department)
    # if gpt_url:
    #     return gpt_url, "gpt_search"
    
    qurl = find_scholar_url(professor_name, university, department)
    if qurl:
        return qurl, "request"

    return None, "none"
