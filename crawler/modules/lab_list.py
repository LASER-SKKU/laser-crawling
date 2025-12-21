# crawler/modules/lab_list.py
import yaml
from typing import Dict, Any, Iterable, List
from bs4 import BeautifulSoup
from crawler.utils.web import fetch, fetch2, join_url

# seed.yaml 파일을 로드함
def load_seed(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

# seed.yaml의 "departments" 목록을 하나씩 순회하는 제너레이터 함수
# 예시) for dept in iter_department_entries(seed):
#         print(dept["name"]) 이면 모든 학과 이름을 차례로 출력
def iter_department_entries(seed: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    for dept in seed.get("departments", []):
        yield dept

# 교수님 상세페이지 링크 수집
def collect_detail_links(dept: Dict[str, Any]) -> List[str]:
    """
    dept의 하위 구조
    faculty_source:
      list:
        url: "https://cscience.skku.edu/cscience/intro/faculty_bio.do"
        base_url: "https://cscience.skku.edu/cscience"
    """
    fs = dept["faculty_source"]["list"]
    url = fs["url"]
    # base_url = fs.get("base_url", "")
    item_selector = fs.get("item_selector", "a.btn-more") #각 교수 상세 링크가 들어있는 HTML 선택자
    link_attr = fs.get("link_attr", "href")
    # pagination = fs.get("pagination")

    pages = [url]
    # if pagination and pagination.get("mode") == "param":
    #     start = int(pagination.get("start", 1))
    #     max_pages = int(pagination.get("max_pages", 1))
    #     param = pagination.get("param", "page")
    #     # 첫 페이지 포함하여 포맷
    #     pages = [f"{url}?{param}={p}" for p in range(start, max_pages + 1)]

    detail_urls = []
    for purl in pages:
        html = fetch(purl) #http get 요청
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select(item_selector): # 각 교수의 상세 링크 선택
            href = a.get(link_attr) # 각 교수의 href 속성 추출
            if not href: continue
            detail_urls.append(join_url(url, href))
    return list(dict.fromkeys(detail_urls))  # dedup

def collect_detail_links2(dept: Dict[str, Any]) -> List[str]:
    """
    dept의 하위 구조
    faculty_source:
      list:
        url: "https://cscience.skku.edu/cscience/intro/faculty_bio.do"
        base_url: "https://cscience.skku.edu/cscience"
    """
    fs = dept["faculty_source"]["list"]
    url = fs["url"]
    # base_url = fs.get("base_url", "")
    item_selector = fs.get("item_selector", "a.bt_pop") #각 교수 상세 링크가 들어있는 HTML 선택자
    link_attr = fs.get("link_attr", "href")
    # pagination = fs.get("pagination")

    pages = [url]
    # if pagination and pagination.get("mode") == "param":
    #     start = int(pagination.get("start", 1))
    #     max_pages = int(pagination.get("max_pages", 1))
    #     param = pagination.get("param", "page")
    #     # 첫 페이지 포함하여 포맷
    #     pages = [f"{url}?{param}={p}" for p in range(start, max_pages + 1)]

    detail_urls = []
    for purl in pages:
        html = fetch(purl) #http get 요청
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select(item_selector): # 각 교수의 상세 링크 선택
            href = a.get(link_attr) # 각 교수의 href 속성 추출
            if not href: continue
            detail_urls.append(join_url(url, href))
    return list(dict.fromkeys(detail_urls))  # dedup

def collect_detail_links3(dept: Dict[str, Any]) -> List[str]:
    """
    dept의 하위 구조
    faculty_source:
      list:
        url: "https://cscience.skku.edu/cscience/intro/faculty_bio.do"
        base_url: "https://cscience.skku.edu/cscience"
    """
    fs = dept["faculty_source"]["list"]
    url = fs["url"]
    # base_url = fs.get("base_url", "")
    item_selector = fs.get("item_selector", "div.photo.mbn > a") #각 교수 상세 링크가 들어있는 HTML 선택자
    link_attr = fs.get("link_attr", "href")
    # pagination = fs.get("pagination")

    pages = [url]
    # if pagination and pagination.get("mode") == "param":
    #     start = int(pagination.get("start", 1))
    #     max_pages = int(pagination.get("max_pages", 1))
    #     param = pagination.get("param", "page")
    #     # 첫 페이지 포함하여 포맷
    #     pages = [f"{url}?{param}={p}" for p in range(start, max_pages + 1)]

    detail_urls = []
    for purl in pages:
        html = fetch2(purl) #http get 요청
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select(item_selector): # 각 교수의 상세 링크 선택
            href = a.get(link_attr) # 각 교수의 href 속성 추출
            if not href: continue
            detail_urls.append(join_url(url, href))
    return list(dict.fromkeys(detail_urls))  # dedup