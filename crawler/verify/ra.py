from typing import List, Optional
from bs4 import BeautifulSoup
import time
import random
import requests
from typing import Dict

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
}

def fetch(url: str, timeout: float = 15.0, retries: int = 2, 
          sleep_range=(0.8, 1.6), headers: Optional[Dict] = None) -> str:
    h = dict(DEFAULT_HEADERS)
    if headers:
        h.update(headers)
    last_ex = None

    for i in range(retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers=h, allow_redirects=True)
            # 응답 OK + 내용 존재해야 성공
            if 200 <= resp.status_code < 300 and resp.text:
                return resp.text
            last_ex = RuntimeError(f"status={resp.status_code}")
        except Exception as e:
            last_ex = e

        time.sleep(random.uniform(*sleep_range))

    raise last_ex or RuntimeError("fetch failed")

def parse_professor_research_areas(detail_url: str) -> List[str]:
    html = fetch(detail_url)
    soup = BeautifulSoup(html, "html.parser")

    # 기존에 쓰던 scope 로직 그대로 써도 됨
    scope = soup
    try:
        selectors = [".info_w"]
    except NameError:
        selectors = []

    for sel in selectors:
        cand = soup.select_one(sel)
        if cand:
            scope = cand
            break

    # 1) div.info 찾기
    info_div = scope.select_one("div.info")
    if info_div is None:
        return []

    # 2) div.info 안의 ul > li 들에서 #text만 추출
    areas: List[str] = []
    for li in info_div.select("ul > li"):
        # li 바로 아래에 있는 텍스트 노드만 (자식 태그(span 등) 제외)
        txt = li.find(text=True, recursive=False)
        if not txt:
            continue
        txt = txt.strip()
        if txt:
            areas.append(txt)

    return areas

areas = parse_professor_research_areas("https://pharm.skku.edu/intro/professor_detail.php?pr_id=159")
print(areas[0])
