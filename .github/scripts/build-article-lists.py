"""Build the journal landing-page article lists from published HTML and Crossref."""
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ISSNS = {
    "abcjar": ("2304-2621", "2312-203X"),
    "ajhal": ("2311-8636", "2312-2021"),
    "apjee": ("2312-2005", "2312-282X"),
    "gdeb": ("2305-9168", "2307-9592"),
}


def crossref_counts(issns):
    counts = {}
    cursor = "*"
    while True:
        query = urlencode({
            "filter": ",".join(f"issn:{issn}" for issn in issns),
            "select": "DOI,is-referenced-by-count",
            "rows": 500,
            "cursor": cursor,
            "mailto": "support@i-proclaim.com",
        })
        request = Request(f"https://api.crossref.org/works?{query}")
        with urlopen(request, timeout=45) as response:
            page = json.load(response)["message"]
        for item in page["items"]:
            counts[item["DOI"].lower()] = item["is-referenced-by-count"]
        if len(page["items"]) < 500:
            return counts
        cursor = page["next-cursor"]


def clean(markup):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", markup)).split())


catalog = json.loads(Path("journal-search-data.json").read_text(encoding="utf-8"))
articles = defaultdict(list)
for entry in catalog:
    slug = entry["journal"].lower()
    if entry["type"] != "Research article" or slug not in ISSNS:
        continue
    path = Path(entry["url"]) / "index.html"
    html = path.read_text(encoding="utf-8")
    metadata = dict(re.findall(r'<meta name="([^"]+)" content="([^"]*)"', html))
    abstract = re.search(r'<section class="abstract"[^>]*>\s*<h2>Abstract</h2>(.*?)</section>', html, re.S)
    downloads = re.search(r'<ul class="download-history"[^>]*>(.*?)</ul>', html, re.S)
    monthly = re.findall(r'<time datetime="(\d{4}-\d{2})"[^>]*>.*?</time>\s*<progress value="(\d+)"', downloads[1], re.S) if downloads else []
    date = metadata.get("citation_date") or metadata.get("citation_publication_date") or entry.get("year", "")
    record = {
        "title": entry["title"],
        "authors": entry["authors"],
        "url": "/" + entry["url"],
        "doi": entry["doi"].lower(),
        "date": date.replace("/", "-"),
        "pdf": unescape(metadata.get("citation_pdf_url", "")),
        "abstract": clean(abstract[1]) if abstract else "",
        "references": bool(re.search(r'<h2[^>]*>\s*References\s*</h2>', html, re.I)),
    }
    if monthly:
        record["downloads"] = sum(int(count) for _, count in monthly)
        record["downloadThrough"] = max(month for month, _ in monthly)
    articles[slug].append(record)

result = {}
for slug, issns in ISSNS.items():
    counts = crossref_counts(issns)
    recent = sorted(articles[slug], key=lambda row: row["date"], reverse=True)
    cited = [dict(row, citations=counts[row["doi"]]) for row in recent if row["doi"] in counts]
    read = [row for row in recent if row.get("downloads", 0) > 0]
    if not recent or not cited:
        raise ValueError(f"No articles or Crossref matches for {slug}")
    result[slug] = {
        "recent": recent[:8],
        "cited": sorted(cited, key=lambda row: row["citations"], reverse=True)[:8],
        "read": sorted(read, key=lambda row: row["downloads"], reverse=True)[:8],
    }
    print(slug, len(recent), len(cited), len(read))

result["updated"] = datetime.now(timezone.utc).date().isoformat()
Path("journals/assets/article-lists.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
