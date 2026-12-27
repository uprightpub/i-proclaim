"""Preserve published, openly licensed journal PDFs using their original DOIs."""
import json
import os
import re
import time
from datetime import datetime
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

import requests

API = "https://zenodo.org/api"
SITE = "https://i-proclaim.com/"
DEPOSITS = API + "/deposit/depositions"
MANIFEST = Path("journals/assets/article-resources.json")
JOURNALS = {"ABCJAR", "AJHAL", "APJEE", "GDEB"}
LICENSES = {"by": "cc-by-4.0", "by-nc": "cc-by-nc-4.0"}


class ArticleMetadata(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.meta = {}
        self.feed(body)

    def handle_starttag(self, tag, attributes):
        if tag == "meta":
            attrs = dict(attributes)
            if attrs.get("name") and attrs.get("content"):
                self.meta.setdefault(attrs["name"], []).append(attrs["content"].strip())


def api(session, method, url, **kwargs):
    if not url.startswith(API + "/"):
        raise ValueError("Unexpected Zenodo API endpoint")
    for attempt in range(5):
        data = kwargs.get("data")
        if hasattr(data, "seek"):
            data.seek(0)
        try:
            response = session.request(method, url, timeout=90, allow_redirects=False, **kwargs)
        except (requests.Timeout, requests.ConnectionError):
            if method not in {"GET", "PUT"} or attempt == 4:
                raise
            time.sleep(5 * 2**attempt)
            continue
        if response.status_code == 429 or (method in {"GET", "PUT"} and response.status_code in {500, 502, 503, 504}):
            delay = response.headers.get("Retry-After", "")
            time.sleep(min(120, int(delay)) if delay.isdigit() else 5 * 2**attempt)
            continue
        if not 200 <= response.status_code < 300:
            raise RuntimeError(f"Zenodo {method} returned HTTP {response.status_code}: {response.text[:600]}")
        return response.json() if response.content else None
    raise RuntimeError("Zenodo rate limit or server error persisted after retries")


def article_abstract(html):
    section = re.search(r'<section\b[^>]*\bclass=["\x27][^"\x27]*\babstract\b[^"\x27]*["\x27][^>]*>(.*?)</section>', html, re.I | re.S)
    if not section:
        return ""
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", section[1], re.I | re.S)
    return "".join(f"<p>{escape(' '.join(unescape(re.sub(r'<[^>]+>', ' ', paragraph)).split()))}</p>"
                   for paragraph in paragraphs if paragraph.strip())


def publication(entry):
    route = entry["url"]
    if not re.fullmatch(r"journals/(abcjar|ajhal|apjee|gdeb)/\d{4}/\d+/", route):
        raise ValueError("Unexpected article route")
    base = Path(route)
    html = (base / "index.html").read_text(encoding="utf-8")
    meta = ArticleMetadata(html).meta

    def field(name):
        return meta.get("citation_" + name, [""])[0]

    doi = field("doi").lower()
    if doi != entry["doi"].strip().lower() or not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        raise ValueError("Missing or inconsistent existing DOI")
    license_match = re.search(
        r'(?:<dt>\s*Rights\s*</dt>\s*<dd>\s*<a href=|"license"\s*:\s*)"https://creativecommons.org/licenses/(by-nc|by)/4\.0/?["/]',
        html, re.I,
    )
    if not license_match:
        raise ValueError("Article has no supported explicit reuse licence")
    pdf_url = field("pdf_url")
    if pdf_url != SITE + route + "article.pdf":
        raise ValueError("PDF metadata does not point to the expected article file")
    pdf = base / "article.pdf"
    with pdf.open("rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("File is not a PDF")
    published = field("publication_date") or field("date")
    published = datetime.strptime(published.replace("/", "-"), "%Y-%m-%d").date().isoformat()
    authors = meta.get("citation_author", [])
    if not authors or not field("title") or not field("journal_title"):
        raise ValueError("Missing publication metadata")
    metadata = {
        "doi": doi, "upload_type": "publication", "publication_type": "article",
        "title": field("title"), "publication_date": published,
        "creators": [{"name": name} for name in authors],
        "description": f'<p>Published in {escape(field("journal_title"))}. <a href="{SITE}{route}">Publisher version</a>.</p>',
        "access_right": "open", "license": LICENSES[license_match[1].lower()],
        "journal_title": field("journal_title"),
        "related_identifiers": [{"identifier": SITE + route, "relation": "isIdenticalTo", "scheme": "url"}],
    }
    for name in ("volume", "issue"):
        if field(name):
            metadata["journal_" + name] = field(name)
    if field("firstpage"):
        metadata["journal_pages"] = "-".join(filter(None, (field("firstpage"), field("lastpage"))))
    abstract = article_abstract(html)
    if abstract:
        metadata["description"] = abstract + metadata["description"]
    return metadata, pdf


def preserve(session, metadata, pdf):
    doi = metadata["doi"]
    query = {"q": f'doi:"{doi}"', "size": 10}
    hits = api(session, "GET", API + "/records", params=query)["hits"]["hits"]
    for record in hits:
        if (record.get("doi") or record.get("metadata", {}).get("doi") or "").lower() == doi:
            if any(f.get("key", "").lower().endswith(".pdf") for f in record.get("files", [])):
                return record["id"]
            raise RuntimeError(f"Existing Zenodo DOI {doi} has no public PDF")

    drafts = api(session, "GET", DEPOSITS, params=query)
    matched = [d for d in drafts if d.get("metadata", {}).get("doi", "").lower() == doi]
    if len(matched) > 1:
        raise RuntimeError(f"Multiple account depositions for {doi}")
    if matched and matched[0].get("submitted"):
        if any(f.get("filename", "").lower().endswith(".pdf") for f in matched[0].get("files", [])):
            return matched[0]["id"]
        raise RuntimeError(f"Published account record for {doi} has no PDF")
    draft = matched[0] if matched else api(session, "POST", DEPOSITS, json={"metadata": metadata})
    endpoint = f'{DEPOSITS}/{draft["id"]}'
    draft = api(session, "PUT", endpoint, json={"metadata": metadata})
    if draft.get("metadata", {}).get("doi", "").lower() != doi:
        raise RuntimeError(f"Zenodo did not accept original DOI for draft {draft['id']}")
    if any(f.get("filename") != "article.pdf" for f in draft.get("files", [])):
        raise RuntimeError(f"Draft {draft['id']} contains unrelated files")
    with pdf.open("rb") as file:
        api(session, "PUT", draft["links"]["bucket"] + "/article.pdf",
            data=file, headers={"Content-Type": "application/octet-stream"})
    result = api(session, "POST", endpoint + "/actions/publish")
    returned_doi = result.get("doi") or result.get("metadata", {}).get("doi", "")
    if returned_doi.lower() != doi or not result.get("submitted"):
        raise RuntimeError(f"Publication not verified for draft {draft['id']}")
    return result["id"]


def backfill_abstract(session, record_id, metadata):
    description = metadata["description"]
    publisher_note = description[description.rfind("<p>Published in "):]
    if description == publisher_note:
        return
    endpoint = f"{DEPOSITS}/{int(record_id)}"
    record = api(session, "GET", endpoint)
    current = record.get("metadata", {})
    if current.get("doi", "").lower() != metadata["doi"]:
        raise RuntimeError(f"DOI mismatch for existing Zenodo record {record_id}")
    if current.get("description", "").strip() != publisher_note:
        return
    if record.get("state") == "done":
        api(session, "POST", endpoint + "/actions/edit")
    elif record.get("state") != "inprogress":
        raise RuntimeError(f"Unexpected state for Zenodo record {record_id}")
    api(session, "PUT", endpoint, json={"metadata": {**current, "description": description}})
    result = api(session, "POST", endpoint + "/actions/publish")
    saved = result.get("metadata", {})
    if not result.get("submitted") or saved.get("doi", "").lower() != metadata["doi"] or saved.get("description") != description:
        raise RuntimeError(f"Abstract update not verified for Zenodo record {record_id}")
    print(f"Verified abstract for https://zenodo.org/records/{record_id}", flush=True)


def main():
    if not os.environ.get("ZENODO_TOKEN"):
        raise RuntimeError("ZENODO_TOKEN is missing")
    resources = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = json.loads(Path("journal-search-data.json").read_text(encoding="utf-8"))
    limit = int(os.environ.get("ZENODO_LIMIT", "0"))
    skipped = []
    processed = 0
    seen = set()
    with requests.Session() as session:
        session.headers.update({
            "Authorization": "Bearer " + os.environ["ZENODO_TOKEN"],
            "User-Agent": "i-Proclaim Preservation/1.0 (+https://i-proclaim.com/; support@i-proclaim.com)",
        })
        for entry in entries:
            if entry["journal"] not in JOURNALS or entry["type"] != "Research article":
                continue
            route = entry["url"]
            try:
                metadata, pdf = publication(entry)
                if metadata["doi"] in seen:
                    raise ValueError("Duplicate DOI in article index")
                seen.add(metadata["doi"])
            except (ValueError, OSError) as exc:
                skipped.append((route, str(exc)))
                print(f"Skipped {route}: {exc}", flush=True)
                continue
            existing = resources.get(route, {}).get("zenodoRecord")
            if existing:
                try:
                    backfill_abstract(session, existing, metadata)
                except (RuntimeError, requests.RequestException) as exc:
                    skipped.append((route, str(exc)))
                    print(f"Abstract update failed for {route}: {exc}", flush=True)
                continue
            record_id = preserve(session, metadata, pdf)
            resources.setdefault(route, {})["zenodoRecord"] = record_id
            MANIFEST.write_text(json.dumps(resources, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{entry['journal']} {metadata['doi']} -> https://zenodo.org/records/{record_id}", flush=True)
            processed += 1
            if limit and processed >= limit:
                break
    print(f"Verified {processed} records in this run; skipped {len(skipped)}.")


if __name__ == "__main__":
    main()
