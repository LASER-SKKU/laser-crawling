# crawler/modules/lab_detail.py
import re
from typing import Dict, Any, Optional, Tuple, List
from bs4 import BeautifulSoup
from crawler.configs.selectors import get_detail_scope_selectors, get_detail_scope_selectors2, get_field_rule, get_field_rule2, get_field_rule3
from crawler.utils.web import fetch, fetch2, join_url
from crawler.utils.text import looks_like_email, normalize_space, regex_sub_all, normalize_korean_name

def _pick_first_text(soup: BeautifulSoup, selectors, regex_sub=None) -> Optional[str]:
    for sel in selectors: #주어진 선택자 리스트(selectors)를 순회
        el = soup.select_one(sel) # HTML에서 해당 요소 찾음
        if el:
            text = normalize_space(el.get_text(" ", strip=True)) #태그 내부 텍스트만 추출하고 공백 정리
            if text and regex_sub:
                text = regex_sub_all(text, regex_sub)
            if text:
                return text
    return None

# HTML 요소의 특정 selector에 attr가 존재하면 그 값을 추출
def _pick_first_attr(soup: BeautifulSoup, selectors, attr: str) -> Optional[str]:
    for sel in selectors:
        el = soup.select_one(sel)
        if el and el.has_attr(attr):
            return el[attr]
    return None

def parse_detail(detail_url: str, base_url: str) -> Tuple[str, Optional[str], str]:
    html = fetch(detail_url)
    soup = BeautifulSoup(html, "html.parser")

    # 스코프 제한
    scope = None
    for sel in get_detail_scope_selectors():
        cand = soup.select_one(sel)
        if cand:
            scope = cand
            break
    if scope is None:
        scope = soup

    # professor_name
    rule = get_field_rule("professor_name")
    prof = _pick_first_text(scope, rule["selectors"], rule.get("regex_sub"))
    if not prof and "fallback" in rule and rule["fallback"].get("from") == "scope_text":
        prof = rule["fallback"]["regex_pick_first"][0] if rule["fallback"].get("regex_pick_first") else None
        # 간소화: 실제로는 정규식 검색을 적용해도 됨
        prof = prof or "Unknown"

    # homepage_url
    hr = get_field_rule("homepage_url")
    homepage_href = _pick_first_attr(scope, hr["selectors"], hr.get("attr", "href"))
    homepage_url = None
    if homepage_href:
        homepage_url = join_url(base_url, homepage_href)

        if looks_like_email(homepage_url):
            homepage_url = None  # 이메일인 경우 홈페이지 URL로 간주하지 않음
    else:
        homepage_url = None
        
    img = get_field_rule("images")
    image_href = _pick_first_attr(scope, img["selectors"], img.get("attr", "href"))
    image_url = None
    if image_href:
        image_url = join_url(base_url, image_href)

    er = get_field_rule("emails")

    # 1️⃣ HTML 내부의 <a> 태그에서 href 추출 (예: mailto:gildong@skku.edu)
    email_href = _pick_first_attr(scope, er["selectors"], er.get("attr", "href"))
    email = None

    if email_href:
        # "mailto:" 제거 및 공백 정리
        email = email_href.replace("mailto:", "").strip()

    # 2️⃣ 만약 <a>태그에 이메일이 없으면 fallback 규칙 적용 (정규식 스캔)
    if not email and "fallback" in er and er["fallback"].get("from") == "scope_text":
        import re
        match = re.search(er["fallback"]["regex"], scope.get_text())
        if match:
            email = match.group(0)
    major_text = extract_major0(scope)

    # 스코프 변경
    scope = soup
    education = get_field_rule("education")
    education_text = _pick_first_text(scope, education["selectors"])

    

    return prof or "Unknown", homepage_url, email, html, image_url, education_text, major_text

# Pharmacy 전용 교수 이름 파싱
def parse_professor_name_h2(url: str) -> Optional[str]:
    html = fetch(url)
    soup = BeautifulSoup(html, "html.parser")

    # 모든 h2 태그 가져오기
    h2_tags = soup.select("h2")

    # h2[1]이 교수 이름 영역 (페이지 구조에 기반)
    if len(h2_tags) <= 1:
        return None

    h2 = h2_tags[1]

    # h2 내부 #text(한글 이름)만 추출
    korean_name = h2.find(text=True, recursive=False)
    if korean_name:
        cleaned = normalize_korean_name(korean_name)
        return cleaned

    return None

def extract_major0(scope) -> Optional[str]:
    """
    scope 내부에 li > span 이 여러 개 있을 때
    '두 번째(span index=1)'의 텍스트만 추출하여 반환한다.
    """

    # scope 안에서 모든 li > span 을 찾는다
    spans = scope.select("dl > dd > ul > li > span")

    # spans[1] 이 없으면 major가 없는 것
    if len(spans) < 2:
        return None

    # 두 번째 span 선택
    target = spans[1]

    # span 안의 실제 텍스트만 추출
    major_text = target.get_text(strip=True)

    # "전공" 같은 라벨은 제거
    # (예: "전공 약물경제학" → "약물경제학")
    major_text = re.sub(r"^\s*전공\s*", "", major_text)

    # 공백 정리
    major_text = normalize_space(major_text)

    return major_text if major_text else None


def extract_major(scope) -> Optional[str]:
    # li 하나 선택 (전공이 들어있는 li)
    li = scope.select_one("div.info > ul > li")
    if not li:
        return None

    # 1) li 바로 아래 텍스트 노드만 가져오기 (span 안 말고)
    txt = li.find(text=True, recursive=False)
    if txt:
        return normalize_space(txt)

    # 2) 혹시 구조가 조금 달라진 경우 대비: span 날리고 전체 텍스트 사용
    span = li.select_one("span")
    if span:
        span.extract()  # li에서 <span>전공</span> 제거
        raw = li.get_text(" ", strip=True)
        return normalize_space(raw) if raw else None

    return None


def parse_detail2(detail_url: str, base_url: str) -> Tuple[str, Optional[str], str]:
    html = fetch(detail_url)
    soup = BeautifulSoup(html, "html.parser")

    # 스코프 제한
    scope = None
    for sel in get_detail_scope_selectors2():
        cand = soup.select_one(sel)
        if cand:
            scope = cand
            break
    if scope is None:
        scope = soup

    # homepage_url
    hr = get_field_rule2("homepage_url")
    homepage_href = _pick_first_attr(scope, hr["selectors"], hr.get("attr", "href"))
    homepage_url = None
    if homepage_href:
        homepage_url = join_url(base_url, homepage_href)
        if looks_like_email(homepage_url):
            homepage_url = None  # 이메일인 경우 홈페이지 URL로 간주하지 않음

    img = get_field_rule2("images")
    image_href = _pick_first_attr(scope, img["selectors"], img.get("attr", "href"))
    image_url = None
    if image_href:
        image_url = join_url(base_url, image_href)

    er = get_field_rule2("emails")

    # 1️⃣ HTML 내부의 <a> 태그에서 href 추출 (예: mailto:gildong@skku.edu)
    email_href = _pick_first_attr(scope, er["selectors"], er.get("attr", "href"))
    email = None

    if email_href:
        # "mailto:" 제거 및 공백 정리
        email = email_href.replace("mailto:", "").strip()

    # 2️⃣ 만약 <a>태그에 이메일이 없으면 fallback 규칙 적용 (정규식 스캔)
    if not email and "fallback" in er and er["fallback"].get("from") == "scope_text":
        import re
        match = re.search(er["fallback"]["regex"], scope.get_text())
        if match:
            email = match.group(0)

    # 스코프 변경
    scope = soup
    education = get_field_rule2("education")
    education_text = _pick_first_text(scope, education["selectors"])

    major = get_field_rule2("major")
    major_text = extract_major(scope)

    return homepage_url, email, html, image_url, education_text, major_text

# medicine 전용 상세 파싱
def parse_detail3(detail_url: str, base_url: str) -> Tuple[str, Optional[str], str]:
    html = fetch2(detail_url)
    soup = BeautifulSoup(html, "html.parser")

    # 스코프 제한
    scope = None
    for sel in get_detail_scope_selectors(): #faculty-info-box.view
        cand = soup.select_one(sel)
        if cand:
            scope = cand
            break
    if scope is None:
        scope = soup

    rule = get_field_rule3("professor_name")
    prof = _pick_first_text(scope, rule["selectors"], rule.get("regex_sub"))
    # homepage_url
    hr = get_field_rule3("homepage_url")
    homepage_href = _pick_first_attr(scope, hr["selectors"], hr.get("attr", "href"))
    homepage_url = None
    if homepage_href:
        homepage_url = join_url(base_url, homepage_href)
        if looks_like_email(homepage_url):
            homepage_url = None  # 이메일인 경우 홈페이지 URL로 간주하지 않음

    img = get_field_rule3("images")
    image_href = _pick_first_attr(scope, img["selectors"], img.get("attr", "href"))
    image_url = None
    if image_href:
        image_url = join_url(base_url, image_href)

    er = get_field_rule3("emails")

    # 1️⃣ HTML 내부의 <a> 태그에서 href 추출 (예: mailto:gildong@skku.edu)
    email_href = _pick_first_attr(scope, er["selectors"], er.get("attr", "href"))
    email = None

    if email_href:
        # "mailto:" 제거 및 공백 정리
        email = email_href.replace("mailto:", "").strip()

    # 2️⃣ 만약 <a>태그에 이메일이 없으면 fallback 규칙 적용 (정규식 스캔)
    if not email and "fallback" in er and er["fallback"].get("from") == "scope_text":
        import re
        match = re.search(er["fallback"]["regex"], scope.get_text())
        if match:
            email = match.group(0)

    major = get_field_rule3("major")

    for sel in major["selectors"]:
        cand_list = scope.select(sel)  # 🔹 select()로 전부 가져오기
        if cand_list:
            spans = cand_list
            break
    
    if len(spans) > 2:
        # 인덱스 1 (두 번째 span)이 major
        raw = spans[2].get_text(" ", strip=True)
        major_text = normalize_space(raw)
    else:
        major_text = None
    #
    # 스코프 변경
    scope = soup
    uls = soup.select("ul.ul-type01")
    education_text = None
    edu_uls = uls[0] if uls else None
    li = edu_uls.select_one("li") if edu_uls else None
    if li:
        # 🔹 <br>를 "\n"으로 치환
        for br in li.select("br"):
            br.replace_with("\n")

        raw = li.get_text(separator="\n", strip=True)
        # 연속 개행/공백 정리
        lines = [normalize_space(x) for x in raw.splitlines() if x.strip()]
        if lines:
            education_text = "\n".join(lines)
    return prof, homepage_url, email, html, image_url, education_text, major_text