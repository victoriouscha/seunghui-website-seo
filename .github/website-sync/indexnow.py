"""Plan notifications against the currently deployed public site, then send after deploy."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

HOST = "seunghui.com"
BASE = "https://" + HOST
ENDPOINT = "https://api.indexnow.org/indexnow"
# IndexNow requires this ownership proof to be PUBLIC; it is not an account credential.
KEY = "4c27a5741f1807622b71fe9bf1784bba"
KEY_URL = BASE + "/" + KEY + ".txt"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
Q = lambda name: "{" + NS + "}" + name
MAX_BYTES = 4 * 1024 * 1024
MAX_URLS = 1000  # conservative cap for this small site
RETIRED = {301, 302, 307, 308, 404, 410}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, payload=None):
    headers = {"User-Agent": "SeunghuiWebsiteSync/1.0", "Cache-Control": "no-cache",
               "Accept-Encoding": "identity"}
    if payload is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = Request(url, data=payload, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return 0, b""
            return response.status, body
    except HTTPError as e:
        return e.code, b""
    except (URLError, TimeoutError, OSError):
        return 0, b""


def warn(message):
    print("::warning::" + message)


def path_for(url):
    """Allow only this site's canonical HTML routes; never fetch arbitrary hosts."""
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != HOST or u.query or u.fragment:
        raise ValueError("Non-canonical URL: " + url)
    if not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*(?:[A-Za-z0-9_-]+\.html)?", u.path):
        raise ValueError("Unsupported public HTML route: " + url)
    if url != BASE + u.path:
        raise ValueError("Non-canonical URL: " + url)
    return u.path.lstrip("/") + ("index.html" if u.path.endswith("/") else "")


def sitemap(data):
    root = ET.fromstring(data)
    if root.tag != Q("urlset"):
        raise ValueError("Expected sitemap urlset")
    entries = {}
    for node in root.findall(Q("url")):
        url = node.findtext(Q("loc"))
        if not url or url in entries:
            raise ValueError("Missing/duplicate sitemap loc")
        path_for(url)
        entries[url] = node
    if not entries or len(entries) > MAX_URLS:
        raise ValueError("Unexpected sitemap size")
    return root, entries


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def valid_date(value, today):
    try:
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or "")) and datetime.fromisoformat(value).date() <= datetime.fromisoformat(today).date()
    except ValueError:
        return False


def set_date(node, value):
    if not value:
        return
    child = node.find(Q("lastmod"))
    if child is None:
        child = ET.SubElement(node, Q("lastmod"))
    child.text = value


def plan(stage, output, fetch=request, today=None):
    """No IndexNow POST here. Only GETs to public HTML/sitemap from this host."""
    stage, output = Path(stage), Path(output)
    today = today or datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    site_tree, new = sitemap((stage / "sitemap.xml").read_bytes())
    for url in new:
        if not (stage / path_for(url)).is_file():
            raise ValueError("Canonical page missing: " + url)
    (stage / (KEY + ".txt")).write_text(KEY, encoding="ascii")
    result = {"version": 1, "host": HOST, "entries": [], "skipped": [], "baseline": False}
    status, data = fetch(BASE + "/sitemap.xml")
    try:
        if status != 200:
            raise ValueError("HTTP " + str(status))
        _, old = sitemap(data)
    except (ValueError, ET.ParseError) as exc:
        warn("Public sitemap unavailable; no guessed URLs submitted: " + str(exc))
        output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result

    result["baseline"] = True
    shared = sorted(new.keys() & old.keys())
    # Bounded parallelism, fetch each existing public canonical page once.
    with ThreadPoolExecutor(max_workers=6) as pool:
        previous = dict(zip(shared, pool.map(fetch, shared)))
    for url, node in new.items():
        new_hash = digest((stage / path_for(url)).read_bytes())
        if url not in old:
            kind = "added"
        else:
            code, body = previous[url]
            old_date = old[url].findtext(Q("lastmod"))
            if code == 200 and digest(body) == new_hash:
                # Carry forward the deployed date, not a later unrelated batch date.
                if valid_date(old_date, today):
                    set_date(node, old_date)
                continue
            if code not in ({200} | RETIRED):
                result["skipped"].append(url)
                warn("Could not compare " + url + " (HTTP " + str(code) + "); skipped")
                continue
            kind = "updated"
        set_date(node, today)
        result["entries"].append({"url": url, "kind": kind, "sha256": new_hash})
    for url in sorted(old.keys() - new.keys()):
        file = stage / path_for(url)
        # Existing consolidation aliases are static HTML redirects, not necessarily HTTP 3xx.
        result["entries"].append({"url": url, "kind": "retired",
                                  "sha256": digest(file.read_bytes()) if file.is_file() else None})
    # Sitemap dates are adjusted on the artifact only; source sync remains unchanged.
    ET.register_namespace("", NS)
    temp = stage / "sitemap.xml.tmp"
    ET.ElementTree(site_tree).write(temp, encoding="utf-8", xml_declaration=True)
    temp.replace(stage / "sitemap.xml")
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("IndexNow plan: " + str(len(result["entries"])) + " changed URLs; "
          + str(len(result["skipped"])) + " skipped")
    for entry in result["entries"]:
        print(entry["kind"] + " " + entry["url"])
    return result


def verify_entry(entry, fetch):
    code, data = fetch(entry["url"])
    expected = entry["sha256"]
    if expected is None:
        return entry["kind"] == "retired" and code in RETIRED
    return code == 200 and digest(data) == expected


def notify(plan_file, fetch=request, pause=time.sleep):
    """POST once, only after successful deployment AND live ownership/content checks."""
    result = json.loads(Path(plan_file).read_text(encoding="utf-8"))
    if result["version"] != 1 or result["host"] != HOST:
        raise ValueError("Invalid plan")
    entries = result["entries"]
    if len(entries) > MAX_URLS or len({e["url"] for e in entries}) != len(entries):
        raise ValueError("Invalid plan size/duplicates")
    for entry in entries:
        path_for(entry["url"])
        if entry["kind"] not in {"added", "updated", "retired"}:
            raise ValueError("Invalid plan kind")
        value = entry["sha256"]
        if not (isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)) and not (
                value is None and entry["kind"] == "retired"):
            raise ValueError("Invalid plan hash")
    if not entries:
        print("IndexNow: no verified changes; no POST.")
        return 0

    # CDN propagation: bounded retry of GET only, never blind repeat of a POST.
    verified = []
    for attempt in range(4):
        code, body = fetch(KEY_URL)
        if code == 200 and body.strip() == KEY.encode("ascii"):
            with ThreadPoolExecutor(max_workers=6) as pool:
                checks = list(pool.map(lambda e: verify_entry(e, fetch), entries))
            verified = [e["url"] for e, ok in zip(entries, checks) if ok]
            if len(verified) == len(entries):
                break
        else:
            verified = []
        if attempt < 3:
            pause(10)
    for entry in entries:
        if entry["url"] not in verified:
            warn("Post-deploy content/key not verified: " + entry["url"] + "; not submitted")
    if not verified:
        warn("No deployed URLs verified; IndexNow POST skipped.")
        return 1
    payload = {"host": HOST, "key": KEY, "keyLocation": KEY_URL, "urlList": verified}
    code, _ = fetch(ENDPOINT, json.dumps(payload).encode("utf-8"))
    if code in {200, 202}:
        print("IndexNow HTTP " + str(code) + ": " + str(len(verified))
              + " URL notifications received; indexing is not guaranteed.")
        return int(len(verified) != len(entries))
    warn("IndexNow HTTP " + str(code) + "; notification not confirmed. "
         "No automatic POST retry. Review the plan/log and submit affected URLs manually if needed.")
    return 1


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--stage", required=True)
    p.add_argument("--output", required=True)
    n = sub.add_parser("notify")
    n.add_argument("--plan", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        plan(args.stage, args.output)
        return 0
    return notify(args.plan)


if __name__ == "__main__":
    raise SystemExit(main())
