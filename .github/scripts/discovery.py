"""Notify search engines and preserve public journal URLs in bounded batches."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SITE = "https://i-proclaim.com/"
WAYBACK = "https://web.archive.org"
AVAILABILITY = "https://archive.org/wayback/available"
INDEXNOW = "https://api.indexnow.org/indexnow"
ARTICLE = re.compile(r"journals/(abcjar|ajhal|apjee|gdeb)/\d{4}/\d+/")
STATE = Path(".github/discovery-state.json")
PUBLIC_KEY = Path("indexnow-key.txt")
PAUSE = 4
BATCH = 8


def read_json(request):
    with urlopen(request, timeout=35) as response:
        return json.load(response)


def save(state):
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def article_blobs():
    return dict(line.split("\t", 1)[::-1] for line in subprocess.check_output(
        ["git", "ls-tree", "-r", "HEAD", "journals"], text=True
    ).splitlines())


def catalog(blobs):
    entries = json.loads(Path("journal-search-data.json").read_text())
    return sorted({entry["url"] for entry in entries
                   if entry["type"] == "Research article" and ARTICLE.fullmatch(entry["url"])
                   and entry["url"] + "index.html" in blobs
                   and entry["url"] + "article.pdf" in blobs},
                  key=lambda path: (path.split("/")[2], int(path.split("/")[3]), path), reverse=True)


def check_origin(url):
    request = Request(url, method="HEAD")
    with urlopen(request, timeout=20) as response:
        if response.status != 200 or response.url != url:
            raise RuntimeError("Publisher URL unavailable: " + url)
        expected = "application/pdf" if url.endswith(".pdf") else "text/html"
        if response.headers.get_content_type() != expected:
            raise RuntimeError("Unexpected content type at " + url)


def snapshot(url, entry):
    if entry.get("available") is not True or str(entry.get("status")) != "200":
        return None
    stamp = entry.get("timestamp", "")
    expected_path = "/web/" + stamp + "/" + url
    if not re.fullmatch(r"\d{14}", stamp) or entry.get("url") not in (
        "https://web.archive.org" + expected_path, "http://web.archive.org" + expected_path,
    ):
        return None
    return WAYBACK + expected_path


def capture_api(path, auth, data=None):
    return read_json(Request(WAYBACK + path, data=data,
                             headers={"Authorization": auth, "Accept": "application/json"}))


def wayback(paths, state):
    auth = "LOW " + os.environ["WAYBACK_ACCESS_KEY"] + ":" + os.environ["WAYBACK_SECRET_KEY"]
    archive = state.setdefault("wayback", {})
    now = int(time.time())
    if archive.get("retryAfter", 0) > now:
        print("Wayback recovery window is still active.")
        return
    records = archive.setdefault("records", {})
    # Process pending saves first. Exclude retries until their cooldown expires.
    urls = [SITE + path + suffix for path in paths for suffix in ("", "article.pdf")]
    pending = [url for url in urls if records.get(url, {}).get("job") and records[url].get("retryAfter", 0) <= now]
    needs_check = [url for url in urls if not records.get(url, {}).get("job")
                   and not records.get(url, {}).get("snapshot") and records.get(url, {}).get("retryAfter", 0) <= now]
    for url in (pending + needs_check)[:BATCH]:
        current = records.setdefault(url, {})
        try:
            if not current.get("job"):
                check_origin(url)
                near = read_json(AVAILABILITY + "?" + urlencode({"url": url}))
                found = snapshot(url, near.get("archived_snapshots", {}).get("closest", {}))
                if found:
                    records[url] = {"snapshot": found, "source": "availability-api"}
                    print("Already captured:", found)
                    save(state)
                    time.sleep(PAUSE)
                    continue
                job = capture_api("/save/", auth, urlencode({"url": url}).encode())["job_id"]
                current["job"] = job
                save(state)
            time.sleep(12)
            result = capture_api("/save/status/" + current["job"], auth)
            status = result.get("status")
            if status == "success":
                stamp = result["timestamp"]
                if result.get("original_url") != url or not re.fullmatch(r"\d{14}", stamp):
                    raise ValueError("Capture result does not match the exact publisher URL")
                saved = f"{WAYBACK}/web/{stamp}/{url}"
                records[url] = {"snapshot": saved, "source": "save-page-now"}
                print("Captured:", saved)
            elif status != "pending":
                records[url] = {"retryAfter": now + 86400,
                                "reason": str(result.get("status_ext", status))[:150]}
                print("Capture failed; retry scheduled:", url)
        except HTTPError as exc:
            if exc.code == 429:
                seconds = exc.headers.get("Retry-After", "")
                archive["retryAfter"] = now + max(3600, int(seconds) if seconds.isdecimal() else 21600)
                print("Wayback rate limited this batch. Pausing until the next eligible run.")
                save(state)
                break
            if exc.code in (401, 403):
                print("Wayback denied this request. Stopping the batch.")
                archive["retryAfter"] = now + 86400
                save(state)
                break
            print("HTTP error; queued for retry:", url, exc.code)
            current["retryAfter"] = now + 86400
        except (OSError, KeyError, ValueError, RuntimeError) as exc:
            print("Temporary capture failure:", url, type(exc).__name__)
            current["retryAfter"] = now + 86400
        save(state)
        time.sleep(PAUSE)
    print("Capture confirmed:", sum(bool(r.get("snapshot")) for r in records.values()), "/", len(urls))


def indexnow(paths, state, blobs):
    key = PUBLIC_KEY.read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        raise ValueError("Invalid IndexNow ownership key file")
    key_url = SITE + PUBLIC_KEY.name
    with urlopen(key_url, timeout=20) as response:
        if response.read(200).decode().strip() != key:
            raise RuntimeError("IndexNow ownership key has not deployed")
    signatures = {SITE + path: blobs[path + "index.html"].split()[2] + ":" +
                  blobs[path + "article.pdf"].split()[2] for path in paths}
    notified = state.setdefault("indexnow", {})
    changed = [url for url, signature in signatures.items() if notified.get(url) != signature]
    if not changed:
        print("No new or updated articles to notify.")
        return
    for start in range(0, len(changed), 100):
        urls = changed[start:start + 100]
        payload = json.dumps(dict(host="i-proclaim.com", key=key, keyLocation=key_url, urlList=urls)).encode()
        with urlopen(Request(INDEXNOW, data=payload, headers={"Content-Type": "application/json; charset=utf-8"}),
                     timeout=35) as response:
            if response.status not in (200, 202):
                raise RuntimeError(f"Unexpected IndexNow response {response.status}")
            print("IndexNow accepted", len(urls), "URLs with HTTP", response.status)
        notified.update({url: signatures[url] for url in urls})
        save(state)
        time.sleep(PAUSE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("service", choices=("wayback", "indexnow"))
    service = parser.parse_args().service
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    blobs = article_blobs()
    paths = catalog(blobs)
    if service == "wayback":
        wayback(paths, state)
    else:
        indexnow(paths, state, blobs)


if __name__ == "__main__":
    main()
