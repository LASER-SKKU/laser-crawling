import json

file_path = "test_labs_combined.jsonl"

total = 0
none_count = 0

with open(file_path, "r", encoding="utf-8") as f:
    for line in f:
        try:
            data = json.loads(line)
            total += 1

            before_summary = data.get("before_summary", [])
            pub_content = None

            # before_summary 내에서 type이 "publications"인 항목의 content 값 추출
            for item in before_summary:
                if item.get("type") == "publications":
                    pub_content = item.get("content", None)
                    break

            # content가 None인 경우 none_count 증가
            if pub_content is None:
                none_count += 1

        except json.JSONDecodeError:
            continue

print(f"총 교수 수: {total}")
print(f"publications의 content가 None인 교수 수: {none_count}")
print(f"논문 데이터(content)가 존재하는 교수 수: {total - none_count}")
