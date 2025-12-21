# crawler/runner/run_full.py
import os, json, time, argparse
from typing import Optional
from bs4 import BeautifulSoup
from crawler.modules.lab_list import collect_detail_links3, load_seed, iter_department_entries, collect_detail_links2
from crawler.modules.lab_detail import parse_detail2, parse_professor_name_h2, parse_detail3
from crawler.modules.before_summary import make_before_summary_blocks2, make_before_summary_blocks3
from crawler.configs.pipelines import build_record
from crawler.configs.settings import JSON_OUT_DIR, RAW_HTML_DIR, FETCH_DELAY_MIN, FETCH_DELAY_MAX
from crawler.utils.web import fetch, save_raw_html
from crawler.utils.web import canonicalize
import random
from dotenv import load_dotenv
from pathlib import Path

ENV_PATH = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise RuntimeError("OPENAI_API_KEY not set.")

def _write_jsonl(path: str, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

def _write_json(path: str, arr):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False, indent=2)

def main(seed_path: str, out_jsonl: Optional[str] = None, per_dept: bool = True):
    seed = load_seed(seed_path)
    combined_path = out_jsonl or os.path.join(JSON_OUT_DIR, "labs_med.jsonl")
    all_records = []

    for dept in iter_department_entries(seed):
        dept_name = dept["name"]
        fs = dept["faculty_source"]
        list_conf = fs["list"]
        base_url = list_conf.get("base_url", "")
        if dept_name == "Pharmacy":
            detail_urls = collect_detail_links2(dept)
        else:
            detail_urls = collect_detail_links3(dept)

        dept_records = []
        for i, detail_url in enumerate(detail_urls, 1):
            # 상세 페이지
            if dept_name == "Pharmacy":
                professor_name = parse_professor_name_h2(detail_url)
                homepage_url, email, detail_html, image_url, education_text, major_text = parse_detail2(detail_url, base_url)
            else: #medicine
                professor_name, homepage_url, email, detail_html, image_url, education_text, major_text = parse_detail3(detail_url, base_url)

            # raw 저장(옵션)
            save_raw_html(os.path.join(RAW_HTML_DIR, f"{dept_name}_detail_{i}.html"), detail_html)

            # 랩 홈페이지 HTML
            lab_home_html = None
            if homepage_url:
                try:
                    lab_home_html = fetch(homepage_url)
                    save_raw_html(os.path.join(RAW_HTML_DIR, f"{dept_name}_labhome_{i}.html"), lab_home_html)
                except Exception:
                    lab_home_html = None

            # before_summary 생성
            if dept_name == "Pharmacy":
                blocks = make_before_summary_blocks2(detail_url, detail_html, homepage_url, lab_home_html)
            else:
                blocks = make_before_summary_blocks3(detail_url, detail_html, homepage_url, lab_home_html)

            if major_text == professor_name:
                major_text = None
            # 레코드 조립
            rec = build_record(
                department=dept_name,
                detail_url=detail_url,
                detail_html=detail_html,
                lab_home_url=homepage_url,
                lab_home_html=lab_home_html,
                professor_name=professor_name,
                professor_email=email,
                major = major_text,
                homepage_url=homepage_url,
                image_url=image_url,
                education_text=education_text,
                before_summary_blocks=blocks,
            )

            # 저장
            dept_records.append(rec)
            _write_jsonl(combined_path, rec)

            # 예의상 슬립
            time.sleep(random.uniform(FETCH_DELAY_MIN, FETCH_DELAY_MAX))

        if per_dept:
            out_path = os.path.join(JSON_OUT_DIR, "per_dept", f"{dept_name}.json")
            _write_json(out_path, dept_records)
        all_records.extend(dept_records)

    # 옵션: 전체를 하나의 JSON으로도 저장하고 싶으면 주석 해제
    # _write_json(os.path.join(JSON_OUT_DIR, "labs_combined.json"), all_records)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", required=True, help="seeds/seed.yaml")
    ap.add_argument("--out", default=None, help="data/json/labs_combined.jsonl")
    args = ap.parse_args()
    main(seed_path=args.seed, out_jsonl=args.out)
