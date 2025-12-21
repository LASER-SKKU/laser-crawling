# crawler/configs/settings.py
import os

# 환경변수 UNIVERSITY가 설정되어 있으면 사용하고 그렇지 않으면 후자 사용
UNIVERSITY = os.getenv("UNIVERSITY", "Sungkyunkwan University")
# 크롤러가 각 페이지를 요청할 때 요청 사이의 랜덤 지연 시간 범위 지정
FETCH_DELAY_MIN = float(os.getenv("FETCH_DELAY_MIN", "0.8"))
FETCH_DELAY_MAX = float(os.getenv("FETCH_DELAY_MAX", "1.6"))
# HTML을 그대로 저장할 폴더 지정
RAW_HTML_DIR = os.getenv("RAW_HTML_DIR", "data/raw_html")
# 정제된 JSON 결과를 저장할 디렉터리.
JSON_OUT_DIR = os.getenv("JSON_OUT_DIR", "data/json")
