import time
import random
import requests
from typing import Optional, Dict
from bs4 import BeautifulSoup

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



# ================================================
#     🔥 h2 태그 개수 세기 + 한글 이름 추출
# ================================================
def parse_h2(url: str):
    html = fetch(url)
    soup = BeautifulSoup(html, "html.parser")

    # 1) h2 태그 개수 세기
    h2_tags = soup.select("h2")
    print("h2 개수:", len(h2_tags))

    if not h2_tags:
        print("❗ h2 태그를 찾지 못했습니다.")
        return

    h2 = h2_tags[1]  # 첫 번째 h2가 이름 영역

    # 2) h2 내부 #text(한국 이름)만 추출
    korean_name = h2.find(text=True, recursive=False)
    if korean_name:
        korean_name = korean_name.strip()
    else:
        korean_name = None

    # 3) h2 내부 span(영문 이름) 추출
    eng_span = h2.select_one("span")
    eng_name = eng_span.get_text(strip=True) if eng_span else None

    print("한글 이름:", korean_name)
    print("영문 이름:", eng_name)


# ================================================
# 실행 테스트
# ================================================
if __name__ == "__main__":
    parse_h2("https://pharm.skku.edu/intro/professor_detail.php?pr_id=159")
