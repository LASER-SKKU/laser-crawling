# crawler/modules/external_scholar.py
import os
import re
import requests
from typing import Optional
from dotenv import load_dotenv
from pathlib import Path

# ✅ .env 로드 추가
ROOT_DIR = Path(__file__).resolve().parents[1]  # C:\rcp\laser
ENV_PATH = ROOT_DIR / "runner" / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=False)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

HEADERS = {
    "Authorization": f"Bearer {OPENAI_API_KEY}" if OPENAI_API_KEY else "",
    "Content-Type": "application/json",
}


def _extract_scholar_url(text: str) -> Optional[str]:
    # 가장 안전한 패턴(정식 프로필 URL)
    m = re.search(r"https://scholar\.google\.com/citations\?user=[\w-]+", text)
    if m:
        return m.group(0)
    # 그 외 scholar 도메인을 포함하는 URL도 허용 (후순위)
    m = re.search(r"https://scholar\.google\.com[^\s)\"'>]+", text)
    return m.group(0) if m else None

def search_scholar_via_gpt(professor_name: str, university: str, department: str) -> Optional[str]:
    """
    OpenAI SDK 없이 REST로 GPT 호출해 Scholar URL을 추출.
    """
    if not OPENAI_API_KEY:
        print("[ERROR] OPENAI_API_KEY not set.")
        return None

    system_msg = (
    "You are a helpful assistant that finds official Google Scholar profile URLs. "
    "Try your best to return a valid Google Scholar link that most likely belongs to the given professor. "
    "If multiple possible profiles exist, choose the one most likely associated with the provided university. "
    "Only if you are sure that no such profile exists, reply 'NONE'. "
    "Return ONLY the URL itself, nothing else."
    )
    user_prompt = (
        "Find the official Google Scholar profile link for the following professor. "
        "Respond ONLY with the URL (nothing else). If you cannot find it, reply 'NONE'.\n\n"
        f"Professor: {professor_name}\n"
        f"University: {university}\n\n"
        f"Department: {department}\n\n"
        "Example output:\n"
        "https://scholar.google.com/citations?user=abcd1234"
    )

    payload = {
        "model": "gpt-4o",
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0,
    }

    try:
        resp = requests.post(OPENAI_API_URL, headers=HEADERS, json=payload, timeout=30)
        # print("Status code:", resp.status_code)  # ✅ 추가
        # print("Response JSON:", resp.text[:500])
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        if text.upper() == "NONE":
            return None
        return _extract_scholar_url(text)
    except Exception as e:
        print(f"[ERROR] GPT REST call failed: {e}")
        return None
