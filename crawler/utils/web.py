# crawler/utils/web.py
# HTTP 요청/재시도, raw HTML저장, 절대경로 보정 등
import os, time, random, urllib.parse
from typing import Optional, Dict
import requests

DEFAULT_HEADERS = { #이 요청이 어디서 오는지를 나타내는 문자열
    "User-Agent": "laser-skkulabs/1.0 (+https://example.org)"
}

DEFAULT_HEADERS2 = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
}

def canonicalize(url: str) -> str: #URL정규화
    return urllib.parse.urlunparse(urllib.parse.urlparse(url))

def join_url(base_url: str, href: str) -> str: #HTML내의 상대경로를 절대경로 URL로 바꿔주는 함수
    if not href:
        return href
    return urllib.parse.urljoin(base_url, href) #href가 절대/상대인지에 따라 base_url사용법 다름

#핵심 함수: 웹페이지를 요청하고 HTML 텍스트를 반환함
def fetch(url: str, timeout: float = 15.0, retries: int = 2, sleep_range=(0.8, 1.6), 
          headers: Optional[Dict]=None) -> str:
    h = dict(DEFAULT_HEADERS)
    if headers:
        h.update(headers)
    last_ex = None
    for i in range(retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers=h, allow_redirects=True)
            if 200 <= resp.status_code < 300 and resp.text:
                return resp.text
            last_ex = RuntimeError(f"status={resp.status_code}")
        except Exception as e:
            last_ex = e
        time.sleep(random.uniform(*sleep_range))
    raise last_ex or RuntimeError("fetch failed")

#가져온 HTML을 파일로 저장함.
def save_raw_html(path: str, html: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

def fetch2(url: str, timeout: float = 15.0, retries: int = 2,
          sleep_range=(0.8, 1.6), headers: Optional[Dict] = None) -> str:
    h = dict(DEFAULT_HEADERS2)
    if headers:
        h.update(headers)
    last_ex = None

    for _ in range(retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers=h, allow_redirects=True)
            if 200 <= resp.status_code < 300 and resp.content:

                # 🔹 1) 도메인별 인코딩 강제 (의대 사이트)
                if "skkumed.ac.kr" in url:
                    resp.encoding = "euc-kr"

                # 🔹 2) 기타 사이트는 apparent_encoding 사용 (ISO-8859-1 추정일 때)
                elif not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                    resp.encoding = resp.apparent_encoding

                return resp.text

            last_ex = RuntimeError(f"status={resp.status_code}")
        except Exception as e:
            last_ex = e

        time.sleep(random.uniform(*sleep_range))

    raise last_ex or RuntimeError("fetch failed")
