import json

path = "augmented_papers.json"  # 파일 이름을 여기에 넣으세요

with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)

total = len(data)
with_abstract = sum(
    1 for d in data
    if d.get("abstract") and isinstance(d["abstract"], str) and d["abstract"].strip()
)

if total > 0:
    percent = with_abstract / total * 100
    print(f"총 {total}개 중 abstract가 있는 데이터: {with_abstract}개 ({percent:.2f}%)")
else:
    print("파일이 비어 있습니다.")
