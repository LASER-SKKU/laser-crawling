import requests, re

def find_scholar_url(professor_name: str, university: str, department: str):
    query = f"site:scholar.google.com {professor_name} {university} {department}"
    headers = {"User-Agent": "Mozilla/5.0"}
    html = requests.get("https://www.google.com/search?q=" + query, headers=headers).text
    m = re.search(r"https://scholar\.google\.com/citations\?user=[\w-]+", html)
    if m:
        print("request is accepted")
        return m.group(0)
    return None
