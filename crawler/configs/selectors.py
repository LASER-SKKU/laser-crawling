# crawler/configs/selectors.py
"""
공통 선택자/정규식/키워드 규칙 정의 모듈
- 목록 → 상세 이동 로직은 seeds/seed.yaml에 정의
- 이 파일은 '상세 페이지' 내부에서 필드를 어떻게 추출할지 규정
- 후처리(postprocess) 키워드는 utils/text.py에서 구현한다고 가정
"""

from typing import List, Dict, Any

# ------------------------------------------------------------
# 상세 페이지 공통 루트(학과가 달라도 공통: .faculty-info-box)
# ------------------------------------------------------------
DETAIL_SCOPE_SELECTORS: List[str] = [".faculty-info-box.view"]
DETAIL_SCOPE_SELECTORS_PHARMACY: List[str] = [".info_w"]  # 약대 전용 스코프
# ------------------------------------------------------------
# 목록 페이지 기본 규칙(필요 시 seed에서 override 가능)
# ------------------------------------------------------------
DEFAULT_ITEM_SELECTOR: str = "a.btn-more"
DEFAULT_LINK_ATTR: str = "href"

# ------------------------------------------------------------
# 공통 정규표현식 패턴 모음
# ------------------------------------------------------------
REGEX_EMAIL: str = r"\b[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}\b"
REGEX_PAREN_CLEAN: str = r"\(.*?\)"  # 괄호 영문명 등 제거에 사용

# lab_name/Scholar은 extractors.py에서 처리하되, 참조용 패턴 제공
LAB_NAME_PATTERNS: List[str] = [
    r"(?i)\b(.+?\s(Lab|Laboratory|Research\s*Group|Center|Institute))\b",
    r"([A-Za-z가-힣0-9·\-\s]+?)(연구실|실험실|센터|연구단|연구그룹)"
]
SCHOLAR_SUBSTRINGS: List[str] = [
    "scholar.google.com", "citations?user="
]

# ------------------------------------------------------------
# 필드 규칙 사전
# - 각 항목은 파서가 해석 가능한 약속된 키를 사용
#   selectors: CSS 선택자 목록(상위에서 DETAIL_SCOPE_SELECTORS로 스코프 제한)
#   attr: 해당 요소의 어떤 속성을 뽑을지 (없으면 innerText)
#   postprocess: 후처리 함수명 목록(utils/text.py에 구현)
#   regex_sub: [(pattern, repl)] 형태의 치환 규칙
#   fallback: 실패 시 대체 규칙
#   need_base_url: 상대경로 → 절대경로 보정 필요 시 True
#   collect_mode/join_with/min_chars 등은 텍스트 합성 시 사용
# ------------------------------------------------------------
FIELD_RULES: Dict[str, Dict[str, Any]] = {
    # DB: professor_name
    "professor_name": {
        "selectors": [
            "dl > dd > ul > li > span.professor-name",  # 실제 다수 학과에서 동일 경로
        ],
        "postprocess": ["normalize_space"],
        "regex_sub": [
            (REGEX_PAREN_CLEAN, ""),  # 예) '홍길동 (Hong, Gildong)' → '홍길동'
        ],
        # 실패 시, 상세 페이지 제목 등으로 폴백 시도 가능(원하면 추가)
        "fallback": {
            "from": "scope_text",
            "regex_pick_first": [r"^[^\n]{2,50}$"],  # 1줄짜리 큰 타이틀
        },
    },

    # DB에는 직접 매핑하지 않지만, 필요 시 ETL 확장에 대비해 둠
    "emails": {
        "selectors": [
            "dl > dd > ul > li.mail > a",
        ],
        "attr": "href",                 # mailto:aaa@bbb
        "postprocess": ["strip_mailto", "normalize_space"],
        "fallback": {
            "from": "scope_text",      # 페이지 내 텍스트에서 정규식 추출
            "regex": REGEX_EMAIL,
        },
    },

    # DB: homepage_url
    "homepage_url": {
        "selectors": [
            "dl > dd > ul > li > div.lab-div > a.profLabIcon",
            "dl > dd > ul > li > a",
        ],
        "attr": "href",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
        # 상세에 없으면 NULL 허용. 추후 extractors에서 lab_home으로 폴백 가능
    },

    # 요약의 원재료를 만들 때 참고(현재 DB로는 직접 매핑 X)
    "research_area": {
        "selectors": [
            "pre",              # 여러 <p>를 이어붙임
        ],
        "collect_mode": "concat_all",
        "join_with": " ",
        "min_chars": 20,
        "postprocess": ["normalize_space"],
        "keyword_rules": {
            "split_on": [",", ";", "/", "|", "·", "•", "ㆍ"],
            "min_len": 2,
            "top_k": 8,
        },
    },

    "publications": {
        "selectors": [
            "ul.ul-type01 > li",
        ],
        "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
        "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
        "min_chars": 10,                     # 너무 짧은 텍스트(예: 공백)는 무시
        # "postprocess": ["normalize_space"],  # 공백 정리
        "keyword_rules": {
            "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
            "min_len": 5,                    # 최소 길이 필터
            "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
        },
    },

    "images" : {
        "selectors": [
            "div.faculty-info-box.view > dl > dt > img",
        ],
        "attr": "src",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
    },

    "education": {
        "selectors": [
            "div.faculty-view-box.education_view_box ul.ul-type01 li"
        ],
         "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
        "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
        "min_chars": 5,                     # 너무 짧은 텍스트(예: 공백)는 무시
        # "postprocess": ["normalize_space"],  # 공백 정리
        "keyword_rules": {
            "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
            "min_len": 5,                    # 최소 길이 필터
            "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
        },
    },

    "major": {
        "selectors": [
            "dl > dd > ul > li > span",
        ],
        "collect_mode": "concat_all",
        "join_with": ", ",
        "min_chars": 2,
        "postprocess": ["normalize_space"],
        "keyword_rules": {
            "split_on": [",", ";", "/", "|", "·", "•", "ㆍ"],
            "min_len": 2,
            "top_k": 5,
        },
    }
}

FIELD_RULES2: Dict[str, Dict[str, Any]] = {
        # DB에는 직접 매핑하지 않지만, 필요 시 ETL 확장에 대비해 둠
    "emails": {
        "selectors": [
            "div.info > ul > li > a",
        ],
        "attr": "href",                 # mailto:aaa@bbb
        "postprocess": ["strip_mailto", "normalize_space"],
        "fallback": {
            "from": "scope_text",      # 페이지 내 텍스트에서 정규식 추출
            "regex": REGEX_EMAIL,
        },
    },

    # DB: homepage_url
    "homepage_url": {
        "selectors": [
            "ul.prof_btns > li > a[target='_blank']",
        ],
        "attr": "href",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
        # 상세에 없으면 NULL 허용. 추후 extractors에서 lab_home으로 폴백 가능
    },

    "publications": {
        "selectors": [
            "ul.ul-type01 > li",
        ],
        "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
        "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
        "min_chars": 10,                     # 너무 짧은 텍스트(예: 공백)는 무시
        # "postprocess": ["normalize_space"],  # 공백 정리
        "keyword_rules": {
            "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
            "min_len": 5,                    # 최소 길이 필터
            "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
        },
    },

    "images" : {
        "selectors": [
            "div.pic.prof_general > p > img",
        ],
        "attr": "src",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
    },

    "education": {
        "selectors": [
            "div.prof_detail.prof_detail1 > ul > li"
        ],
         "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
        "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
        "min_chars": 5,                     # 너무 짧은 텍스트(예: 공백)는 무시
        # "postprocess": ["normalize_space"],  # 공백 정리
        "keyword_rules": {
            "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
            "min_len": 5,                    # 최소 길이 필터
            "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
        },
    },

    "major": {
        "selectors": [
            "div.info > ul > li"
        ],
        "collect_mode": "concat_all",
        "join_with": ", ",
        "min_chars": 2,
    }
}

FIELD_RULES3: Dict[str, Dict[str, Any]] = {
    # DB: professor_name
    "professor_name": {
        "selectors": [
            "li.name",  # 실제 다수 학과에서 동일 경로
        ],
        "postprocess": ["normalize_space"],
        "regex_sub": [
            (REGEX_PAREN_CLEAN, ""),  # 예) '홍길동 (Hong, Gildong)' → '홍길동'
        ],
        # 실패 시, 상세 페이지 제목 등으로 폴백 시도 가능(원하면 추가)
        "fallback": {
            "from": "scope_text",
            "regex_pick_first": [r"^[^\n]{2,50}$"],  # 1줄짜리 큰 타이틀
        },
    },

    # DB에는 직접 매핑하지 않지만, 필요 시 ETL 확장에 대비해 둠
    "emails": {
        "selectors": [
            "li > span",
        ],                # mailto:aaa@bbb
        "postprocess": ["strip_mailto", "normalize_space"],
        "fallback": {
            "from": "scope_text",      # 페이지 내 텍스트에서 정규식 추출
            "regex": REGEX_EMAIL,
        },
    },

    "major": {
        "selectors": [
          "li > span",
        ],
        "collect_mode": "concat_all",
        "join_with": ", ",
        "min_chars": 2,
        "postprocess": ["normalize_space"],
        "keyword_rules": {
            "split_on": [",", ";", "/", "|", "·", "•", "ㆍ"],
            "min_len": 2,
            "top_k": 5,
        },
    },

    # DB: homepage_url
    "homepage_url": {
        "selectors": [
            "li.home > a",
        ],
        "attr": "href",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
        # 상세에 없으면 NULL 허용. 추후 extractors에서 lab_home으로 폴백 가능
    },

    # 요약의 원재료를 만들 때 참고(현재 DB로는 직접 매핑 X)
    "research_area": {
        "selectors": [
            "li > span",              # 여러 <p>를 이어붙임
        ],
        "collect_mode": "concat_all",
        "join_with": " ",
        "min_chars": 20,
        "postprocess": ["normalize_space"],
        "keyword_rules": {
            "split_on": [",", ";", "/", "|", "·", "•", "ㆍ"],
            "min_len": 2,
            "top_k": 8,
        },
    },

    

    "publications": {
        "selectors": [
            "ul.ul-type01 > li",
        ],
        "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
        "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
        "min_chars": 10,                     # 너무 짧은 텍스트(예: 공백)는 무시
        # "postprocess": ["normalize_space"],  # 공백 정리
        "keyword_rules": {
            "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
            "min_len": 5,                    # 최소 길이 필터
            "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
        },
    },

    "images" : {
        "selectors": [
            "div.faculty-info-box.view > div.imgBox > img",
        ],
        "attr": "src",
        "need_base_url": True,          # seeds의 base_url로 절대경로 보정
        "postprocess": ["normalize_space", "canonicalize_url"],
    },

    # "education": {
    #     "selectors": [
    #         "div.faculty-view-box ul.ul-type01 li"
    #     ],
    #      "collect_mode": "concat_all",        # li 여러 개를 모두 합치기
    #     "join_with": "\n",                   # 논문들을 줄바꿈으로 구분
    #     "min_chars": 5,                     # 너무 짧은 텍스트(예: 공백)는 무시
    #     # "postprocess": ["normalize_space"],  # 공백 정리
    #     "keyword_rules": {
    #         "split_on": [".", ";", "|"],     # 필요 시 논문간 추가 분리
    #         "min_len": 5,                    # 최소 길이 필터
    #         "top_k": 50                      # 상위 50개까지만 추출 (원하는 만큼 조절)
    #     },
    # }
}


# ------------------------------------------------------------
# 유틸: 필드 규칙 취득 헬퍼(선택)
# ------------------------------------------------------------
def get_detail_scope_selectors() -> List[str]:
    return DETAIL_SCOPE_SELECTORS

def get_detail_scope_selectors2() -> List[str]:
    return DETAIL_SCOPE_SELECTORS_PHARMACY

def get_field_rule(field_name: str) -> Dict[str, Any]:
    """
    주어진 필드명에 대한 추출 규칙을 반환.
    존재하지 않으면 KeyError를 발생시킨다.
    """
    return FIELD_RULES[field_name]

def get_field_rule2(field_name: str) -> Dict[str, Any]:
    """
    주어진 필드명에 대한 추출 규칙을 반환.
    존재하지 않으면 KeyError를 발생시킨다.
    """
    return FIELD_RULES2[field_name]

def get_field_rule3(field_name: str) -> Dict[str, Any]:
    """
    주어진 필드명에 대한 추출 규칙을 반환.
    존재하지 않으면 KeyError를 발생시킨다.
    """
    return FIELD_RULES3[field_name]

def get_lab_name_patterns() -> List[str]:
    return LAB_NAME_PATTERNS

def get_scholar_substrings() -> List[str]:
    return SCHOLAR_SUBSTRINGS
