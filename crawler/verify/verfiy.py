# crawler/verify/verify.py
import json, sys
from collections import Counter

def main(path: str):
    n = 0
    labname_src = Counter()
    scholar_conf = Counter()
    before_len = []
    missing = Counter()

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            n += 1
            meta = rec.get("extraction_meta", {})
            labname_src[meta.get("lab_name_source", "unknown")] += 1
            scholar_conf[meta.get("scholar_confidence", "unknown")] += 1

            bs = rec.get("before_summary") or []
            before_len.append(sum(b.get("content_length", 0) for b in bs))

            for k in ["professor_name", "lab_name", "homepage_url"]:
                if not rec.get(k):
                    missing[k] += 1

    print(f"# Records: {n}")
    print("LabName source:", dict(labname_src))
    print("Scholar confidence:", dict(scholar_conf))
    print("Missing fields:", dict(missing))
    if before_len:
        print(f"before_summary length avg={sum(before_len)/len(before_len):.1f}, min={min(before_len)}, max={max(before_len)}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m crawler.verify.verify data/json/labs_combined.jsonl")
        sys.exit(1)
    main(sys.argv[1])
