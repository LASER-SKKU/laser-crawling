import json

# 파일 경로를 본인 환경에 맞게 수정하세요
file_path = "output_20251110_180211_publications.jsonl"

# 중복 없는 교수님 세기 (이름+학과 기준)
professors = set()

with open(file_path, "r", encoding="utf-8") as f:
    for line in f:
        try:
            data = json.loads(line)
            name = data.get("professor_name", "").strip()
            dept = data.get("department", "").strip()
            if name and dept:
                professors.add((name, dept))
        except json.JSONDecodeError:
            continue

print(f"총 교수 수 (이름+학과 기준 중복 제거): {len(professors)}")
