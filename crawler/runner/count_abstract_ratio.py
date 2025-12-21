import json

# path = "output_20251110_180211_publications.jsonl"
path = "augmented_papers.json"

total = 0
with_abstract = 0

with open(path, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        total += 1
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue

        abs_text = data.get("abstract")
        if abs_text and abs_text.strip():
            with_abstract += 1

if total > 0:
    percent = with_abstract / total * 100
    print(f"총 {total}개 중 abstract가 있는 데이터: {with_abstract}개 ({percent:.2f}%)")
else:
    print("파일이 비어 있습니다.")
