"""Preserve published, openly licensed journal PDFs using their original DOIs."""
import hashlib
import json
import os
import re
import time
from datetime import datetime
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from unicodedata import normalize

import requests

API = "https://zenodo.org/api"
SITE = "https://i-proclaim.com/"
DEPOSITS = API + "/deposit/depositions"
MANIFEST = Path("journals/assets/article-resources.json")
JOURNALS = {"ABCJAR", "AJHAL", "APJEE", "GDEB"}
LICENSES = {"by": "cc-by-4.0", "by-nc": "cc-by-nc-4.0"}
AUDIT_RECORDS = {
    "journals/abcjar/2018/10/": 4118126,
    "journals/abcjar/2019/5/": 3699521,
    "journals/ajhal/2014/5/": 25681831,
    "journals/apjee/2014/10/": 25682580,
    "journals/gdeb/2019/9/": 4541493,
    "journals/gdeb/2025/1/": 20689152,
}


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
    # Crossref's published-online dates for records whose issue pages give only the year.
    online_dates = {
        "10.18034/ajhal.v5i2.552": ("2018", "2021-06-06"),
        "10.18034/gdeb.v13i2.789": ("2024", "2025-03-01"),
    }
    issue_year, online_date = online_dates.get(doi, (None, None))
    if published == issue_year:
        published = online_date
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
    if not abstract:
        raise ValueError("Journal abstract could not be extracted")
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
    if not matched:
        title = metadata["title"].replace("\\", "\\\\").replace('"', '\\"')
        drafts = api(session, "GET", DEPOSITS, params={"q": f'title:"{title}"', "status": "draft", "size": 100})
        for candidate in drafts:
            saved = candidate.get("metadata", {})
            if (saved.get("doi") or "").lower() == doi:
                matched.append(candidate)
            elif saved.get("title") == metadata["title"] and not saved.get("doi"):
                raise RuntimeError(f"Zenodo draft {candidate['id']} has the same title but no original DOI")
    if len(matched) > 1:
        raise RuntimeError(f"Multiple account depositions for {doi}")
    if matched and matched[0].get("submitted"):
        if any(f.get("filename", "").lower().endswith(".pdf") for f in matched[0].get("files", [])):
            return matched[0]["id"]
        raise RuntimeError(f"Published account record for {doi} has no PDF")
    draft = matched[0] if matched else api(session, "POST", DEPOSITS, json={"metadata": metadata})
    endpoint = f'{DEPOSITS}/{draft["id"]}'
    try:
        draft = api(session, "GET", endpoint)
    except (RuntimeError, requests.RequestException) as exc:
        raise RuntimeError(f"Could not retrieve Zenodo draft {draft['id']}: {exc}") from exc
    saved = draft.get("metadata", {})
    if draft.get("submitted") and (saved.get("doi") or "").lower() == doi:
        return draft["id"]
    if draft.get("state") != "inprogress":
        raise RuntimeError(f"Zenodo draft {draft['id']} has state {draft.get('state')!r}")
    saved_license = saved.get("license")
    if isinstance(saved_license, dict):
        saved_license = saved_license.get("id")
    metadata_ready = (
        normalize_html(metadata["description"]) == normalize_html(saved.get("description") or "")
        and saved_license == metadata["license"]
        and all(
            saved.get(field) == metadata[field]
            for field in ("doi", "title", "publication_date", "upload_type", "publication_type", "access_right")
        )
    )
    if not metadata_ready:
        try:
            draft = api(session, "PUT", endpoint, json={"metadata": metadata})
        except (RuntimeError, requests.RequestException) as exc:
            raise RuntimeError(f"Could not save metadata for Zenodo draft {draft['id']}: {exc}") from exc
    if draft.get("metadata", {}).get("doi", "").lower() != doi:
        raise RuntimeError(f"Zenodo did not accept original DOI for draft {draft['id']}")
    if draft.get("submitted") or draft.get("state") != "inprogress":
        raise RuntimeError(f"Zenodo draft {draft['id']} is not open for file upload")
    if any(f.get("filename") != "article.pdf" for f in draft.get("files", [])):
        raise RuntimeError(f"Draft {draft['id']} contains unrelated files")
    upload_pdf(session, endpoint, draft, pdf)
    result = api(session, "POST", endpoint + "/actions/publish")
    returned_doi = result.get("doi") or result.get("metadata", {}).get("doi", "")
    if returned_doi.lower() != doi or not result.get("submitted"):
        raise RuntimeError(f"Publication not verified for draft {draft['id']}")
    return result["id"]


def upload_pdf(session, endpoint, draft, pdf):
    with pdf.open("rb") as file:
        checksum = hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
    size = pdf.stat().st_size

    def matching_file(files):
        return any(
            f.get("filename") == "article.pdf"
            and f.get("checksum", "").lower().removeprefix("md5:") == checksum
            and f.get("filesize") == size
            for f in files
        )

    if matching_file(draft.get("files", [])):
        return
    try:
        with pdf.open("rb") as file:
            api(session, "PUT", draft["links"]["bucket"] + "/article.pdf",
                data=file, headers={"Content-Type": "application/octet-stream"})
    except RuntimeError as exc:
        if not str(exc).startswith("Zenodo PUT returned HTTP 404:"):
            raise RuntimeError(f"Could not upload PDF for Zenodo draft {draft['id']}: {exc}") from exc
        # Confirm the same editable draft and avoid a second upload if Zenodo
        # stored the first request despite the bucket response.
        try:
            current = api(session, "GET", endpoint)
            if (current.get("submitted") or current.get("state") != "inprogress"
                    or current.get("metadata", {}).get("doi") != draft["metadata"]["doi"]):
                raise RuntimeError("The draft's state or DOI changed")
            files = api(session, "GET", endpoint + "/files")
            if matching_file(files):
                return
            if files:
                raise RuntimeError("The draft already contains a different file")
            print(f"Retrying file upload on existing Zenodo draft {draft['id']}", flush=True)
            with pdf.open("rb") as file:
                api(session, "POST", endpoint + "/files", data={"name": "article.pdf"},
                    files={"file": ("article.pdf", file, "application/pdf")})
        except (RuntimeError, requests.RequestException) as fallback:
            raise RuntimeError(f"Could not recover file upload for Zenodo draft {draft['id']}: {fallback}") from fallback

    if not matching_file(api(session, "GET", endpoint + "/files")):
        raise RuntimeError(f"Uploaded PDF checksum or size differs for Zenodo draft {draft['id']}")

def normalize_html(value):
    plain = " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())
    plain = plain.replace("â€™", "’")
    return normalize("NFC", plain).replace("ﬁ", "fi").translate(str.maketrans("‘’“”", "\u0027\u0027\u0022\u0022"))


def verify_record(session, record_id, metadata, pdf, *, repair_existing=False):
    endpoint = f"{DEPOSITS}/{int(record_id)}"
    public_endpoint = f"{API}/records/{int(record_id)}"
    expected_abstract = normalize_html(metadata["description"].rsplit("<p>Published in ", 1)[0])
    record = api(session, "GET", public_endpoint)
    current = record.get("metadata", {})
    if record.get("id") != record_id or (record.get("doi") or current.get("doi", "")).lower() != metadata["doi"]:
        raise RuntimeError(f"DOI mismatch for existing Zenodo record {record_id}")
    checksum = hashlib.md5(pdf.read_bytes(), usedforsecurity=False).hexdigest()
    matching_pdf = current.get("access_right") == "open" and any(
        f.get("key", "").lower().endswith(".pdf")
        and f.get("checksum", "").removeprefix("md5:").lower() == checksum
        and f.get("size") == pdf.stat().st_size
        for f in record.get("files", [])
    )
    abstract_error = None
    if matching_pdf or repair_existing:
        try:
            verify_abstract(session, record_id, metadata, current, expected_abstract)
        except (RuntimeError, requests.RequestException) as exc:
            if matching_pdf:
                raise
            abstract_error = str(exc).splitlines()[0]

    if not matching_pdf:
        names = ", ".join(f.get("key") or "(unnamed)" for f in record.get("files", []))
        try:
            deposit = api(session, "GET", endpoint)
            access = f"deposition state {deposit.get('state')}, created {deposit.get('created')}"
            if repair_existing:
                print(f"PDF details {record_id}: publisher size {pdf.stat().st_size}; "
                      f"Zenodo files {[(f.get('key'), f.get('size')) for f in record.get('files', [])]}", flush=True)
        except (RuntimeError, requests.RequestException) as exc:
            access = str(exc).split(":", 1)[0].splitlines()[0]
        abstract_status = f"; Abstract update: {abstract_error}" if abstract_error else ""
        raise RuntimeError(f"No matching publisher PDF in Zenodo record {record_id}; "
                           f"files: {names or 'none'}; {access}{abstract_status}")


def verify_abstract(session, record_id, metadata, current, expected_abstract):
    endpoint = f"{DEPOSITS}/{record_id}"
    if expected_abstract not in normalize_html(current.get("description", "")):
        deposit = api(session, "GET", endpoint)
        saved = deposit["metadata"]
        if saved.get("doi", "").lower() != metadata["doi"]:
            raise RuntimeError(f"Deposit DOI mismatch for Zenodo record {record_id}")
        if deposit.get("state") == "done":
            api(session, "POST", endpoint + "/actions/edit")
        elif deposit.get("state") != "inprogress":
            raise RuntimeError(f"Unexpected state for Zenodo record {record_id}")
        description = saved.get("description", "")
        if expected_abstract not in normalize_html(description):
            abstract_html = metadata["description"].rsplit("<p>Published in ", 1)[0]
            abstract_html = abstract_html.replace("â€™", "’").replace("ﬁ", "fi")
            api(session, "PUT", endpoint, json={"metadata": {**saved, "description": abstract_html + description}})
        result = api(session, "POST", endpoint + "/actions/publish")
        saved = result.get("metadata", {})
        if (not result.get("submitted") or saved.get("doi", "").lower() != metadata["doi"]
                or expected_abstract not in normalize_html(saved.get("description", ""))):
            from difflib import SequenceMatcher

            actual = normalize_html(saved.get("description") or "")
            best = SequenceMatcher(None, expected_abstract, actual, autojunk=False)
            delta = [
                (kind, expected_abstract[a:b][:16], actual[c:d][:16])
                for kind, a, b, c, d in best.get_opcodes()
                if kind in {"replace", "delete"} or (kind == "insert" and a not in {0, len(expected_abstract)})
            ][:6]
            raise RuntimeError(f"Abstract update not verified for Zenodo record {record_id}; text differences: {delta!r}")
        print(f"Reverified journal Abstract on Zenodo record {record_id}", flush=True)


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
            mapped_id = resources.get(route, {}).get("zenodoRecord")
            audit_id = AUDIT_RECORDS.get(route)
            if mapped_id and not audit_id:
                continue
            try:
                if audit_id and mapped_id not in (None, audit_id):
                    raise RuntimeError(f"Unexpected Zenodo mapping {mapped_id}; audit identified {audit_id}")
                record_id = audit_id or preserve(session, metadata, pdf)
                verify_record(session, record_id, metadata, pdf, repair_existing=bool(audit_id))
            except (RuntimeError, requests.RequestException) as exc:
                skipped.append((route, str(exc)))
                print(f"Unverified {route} {metadata['doi']}: {exc}", flush=True)
                continue
            print(f"Verified {entry['journal']} {route} {metadata['doi']} -> https://zenodo.org/records/{record_id}", flush=True)
            if mapped_id != record_id:
                resources.setdefault(route, {})["zenodoRecord"] = record_id
                MANIFEST.write_text(json.dumps(resources, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            processed += 1
            if limit and processed >= limit:
                break
    print(f"Verified {processed} records in this run; skipped {len(skipped)}.")
    if skipped:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
