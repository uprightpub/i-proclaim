import json
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SITE = "https://i-proclaim.com/"
WAYBACK = "https://web.archive.org"
ARTICLE = re.compile(r"journals/(abcjar|ajhal|apjee|gdeb)/\d{4}/\d+/")


def article_paths():
    if os.environ.get("ARTICLE_PATH"):
        yield os.environ["ARTICLE_PATH"].strip("/") + "/"
        return
    files = subprocess.check_output(
        ["git", "diff", "--name-only", "--diff-filter=A", os.environ["BEFORE"], os.environ["AFTER"]],
        text=True,
    )
    yield from sorted({path.rsplit("/", 1)[0] + "/" for path in files.splitlines()
                       if path.endswith(("/index.html", "/article.pdf"))})


def api(path, data=None):
    auth = "LOW " + os.environ["WAYBACK_ACCESS_KEY"] + ":" + os.environ["WAYBACK_SECRET_KEY"]
    request = Request(WAYBACK + path, data=data, headers={
        "Authorization": auth, "Accept": "application/json",
    })
    with urlopen(request, timeout=40) as response:
        return json.load(response)


def wait_for_publication(path):
    for _ in range(30):
        try:
            for name in ("index.html", "article.pdf"):
                expected = Path(path, name).read_bytes()
                url = SITE + path + (name if name == "article.pdf" else "")
                request = Request(url, headers={"Cache-Control": "no-cache"})
                with urlopen(request, timeout=20) as response:
                    if response.url != url or response.read() != expected:
                        break
            else:
                return
        except OSError:
            pass
        time.sleep(20)
    raise RuntimeError("Published HTML and PDF did not match this deployment: " + path)


def capture(url):
    job = api("/save/", urlencode({"url": url}).encode())["job_id"]
    for _ in range(36):
        time.sleep(10)
        try:
            result = api("/save/status/" + job)
        except HTTPError:
            raise
        except (URLError, TimeoutError) as error:
            print(f"Wayback status temporarily unreachable ({type(error).__name__}); polling the same job again.", flush=True)
            continue
        if result["status"] == "pending":
            continue
        if result["status"] != "success":
            raise RuntimeError("Wayback capture failed: " + str(result.get("status_ext", result["status"])))
        timestamp = result["timestamp"]
        if result["original_url"] != url or not re.fullmatch(r"\d{14}", timestamp):
            raise RuntimeError("Wayback returned an unexpected capture")
        snapshot = f"{WAYBACK}/web/{timestamp}/{url}"
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print(f"- [{url}]({snapshot})", file=summary)
        return
    raise TimeoutError("Wayback capture is still pending: " + job)


def main():
    paths = [path for path in article_paths() if ARTICLE.fullmatch(path)
             and Path(path, "index.html").is_file() and Path(path, "article.pdf").is_file()]
    if os.environ.get("ARTICLE_PATH") and not paths:
        raise ValueError("Provide a journal article directory containing index.html and article.pdf")
    if paths and not all(os.environ.get(key) for key in ("WAYBACK_ACCESS_KEY", "WAYBACK_SECRET_KEY")):
        raise RuntimeError("Configure WAYBACK_ACCESS_KEY and WAYBACK_SECRET_KEY in Actions secrets")
    for path in paths:
        wait_for_publication(path)
        for suffix in ("", "article.pdf"):
            capture(SITE + path + suffix)


if __name__ == "__main__":
    main()
