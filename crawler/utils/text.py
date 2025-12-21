# crawler/utils/text.py
# 공백 정리, 메일 정리, 정규식 치환, 언어 감지, 문단 단위 자르기 함수
import re
from typing import Iterable, List, Optional, Tuple

_whitespace_re = re.compile(r"\s+") #공백을 하나 이상 찾는 패턴.

def looks_like_email(s: str) -> bool:
    if not s:
        return False

    # mailto: 형태
    if s.lower().startswith("mailto:"):
        return True

    # 일반적인 이메일 정규식
    email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    return bool(email_re.search(s))

def normalize_korean_name(name: str) -> str:
    if not name:
        return ""
    # normalize_space로 기본 정리 1차
    cleaned = normalize_space(name)
    # 공백 모두 제거
    return cleaned.replace(" ", "")

def normalize_space(s: str) -> str: #문자열 내의 모든 연속된 공백 문자를 하나의 공백으로 바꿈.
    if s is None: return ""
    return _whitespace_re.sub(" ", s).strip()

def strip_mailto(s: str) -> str: #이메일 주소 앞의 mailto 접두사 제거
    if not s: return s
    return s.replace("mailto:", "").strip()

# rules에는 (정규식 패턴, 대체 문자열) 쌍들의 리스트가 존재.
# 원본 문자열을 대체 문자열로 교체하고 out에 저장 후 반환
def regex_sub_all(s: str, rules: Iterable[Tuple[str, str]]) -> str:
    out = s
    for pattern, repl in rules:
        out = re.sub(pattern, repl, out)
    return out

def detect_lang(text: str) -> str: #한글 포함 여부 반환
    # 매우 단순한 휴리스틱(한글 포함 여부)
    return "ko" if re.search(r"[\uac00-\ud7af]", text or "") else "en"

def truncate_by_paragraph(text: str, max_chars: int = 12000) -> str:
    if not text or len(text) <= max_chars:
        return text
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    out, size = [], 0
    for p in paras:
        if size + len(p) + 2 > max_chars:
            break
        out.append(p)
        size += len(p) + 2
    return "\n\n".join(out)
