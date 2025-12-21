# crawler/configs/pipelines.py
# 여러 HTML 페이지에서 추출된 교수님 관련 데이터를 한데 모아 구조화된 JSON으로 정리
from typing import Dict, Any, List, Optional
from datetime import datetime
from crawler.configs.settings import UNIVERSITY
from crawler.db.extractors import extract_scholar
from crawler.utils.text import normalize_space

def build_record(
    department: str, #소속 학과명
    detail_url: str, #교수 상세페이지
    detail_html: str, #교수 상세페이지 HTML 원문
    lab_home_url: Optional[str], #연구실 홈페이지
    lab_home_html: Optional[str], #연구실 홈페이지 HTML
    professor_name: str, #교수 이름
    professor_email: Optional[str],
    major: Optional[str],
    homepage_url: Optional[str], #교수 개인 홈페이지
    image_url: Optional[str],
    education_text: Optional[str],
    before_summary_blocks: List[Dict[str, Any]],
) -> Dict[str, Any]:

    #연구실 이름 추출
    # lab_name, lab_name_source = extract_lab_name(
    #     professor_name=professor_name,
    #     detail_html=detail_html,
    #     lab_home_html=lab_home_html,
    # )

    #Google scholar 정보 추출
    scholar_url, scholar_conf = extract_scholar(
        professor_name=professor_name,
        department=department,
        university=UNIVERSITY,
        detail_html=detail_html,
        lab_home_html=lab_home_html,
    )

    record = {
        "professor_name": normalize_space(professor_name), # 교수 이름 공백 제거
        # "lab_name": lab_name,                                # NOT NULL 보장
        "e-mail": professor_email,
        "university": UNIVERSITY,
        "department": department,
        "major": major,
        "summary": None,                                     # 요약은 백엔드 담당
        "homepage_url": homepage_url or lab_home_url,
        "google_scholar_url": scholar_url,
        "image_url": image_url,
        "education_text": education_text,
        "before_summary": before_summary_blocks,
        "extraction_meta": {
            # "lab_name_source": lab_name_source,
            "scholar_confidence": scholar_conf,
            "detail_url": detail_url,
            "lab_home_url": lab_home_url,
            "built_at": datetime.utcnow().isoformat() + "Z",
        },
    }
    return record
