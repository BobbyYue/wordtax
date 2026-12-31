#!/usr/bin/env python3
"""Freeze one explicitly authorized public source; never bypass an access denial."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import ipaddress
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


_spec = importlib.util.spec_from_file_location("fetch_source_quality", Path(__file__).with_name("source_quality.py"))
quality = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(quality)


def authorized_url(url):
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or parsed.username or parsed.password or host in {"localhost", ""} or "." not in host:
        raise ValueError("Use an explicitly authorized public HTTPS source, without credentials")
    try:
        if not ipaddress.ip_address(host).is_global:
            raise ValueError("Private or local network sources require their authorized connector")
    except ValueError as error:
        if "Private" in str(error):
            raise
    if any(host == suffix or host.endswith("." + suffix) for suffix in ("larkoffice.com", "feishu.cn")):
        raise ValueError("Read private workspace sources through the authorized connector")


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        authorized_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, output):
    authorized_url(url)
    if output.exists():
        raise ValueError("Use a new source directory; do not replace frozen observations")
    output.mkdir(parents=True)
    record = {"url": url, "observed_at": datetime.now(timezone.utc).isoformat(), "attempts": 0, "usable": False}
    opener = build_opener(Redirect())
    for attempt in range(2):
        record["attempts"] = attempt + 1
        try:
            with opener.open(Request(url, headers={"User-Agent": "TheGrader/0.10 (source verification)"}), timeout=20) as response:
                raw = response.read(20 * 1024 * 1024 + 1)
                if len(raw) > 20 * 1024 * 1024:
                    raise ValueError("Source exceeds the bounded reader size; use an authorized document tool")
                record["http_status"] = response.status
                charset = response.headers.get_content_charset()
                record["content_type"] = response.headers.get_content_type()
                record["final_url"] = response.geturl()
            (output / "response.bin").write_bytes(raw)
            record.update(raw_sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw), downloaded=True)
            text, observation = quality.extract(raw, charset)
            (output / "source.txt").write_text(text, encoding="utf-8")
            record.update(observation)
            break
        except HTTPError as error:
            record.update(http_status=error.code, reason="HTTP " + str(error.code))
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt:
                break
            time.sleep(1)
        except (URLError, OSError, ValueError) as error:
            record["reason"] = str(error)
            break
    (output / "receipt.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(fetch(args.url, args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
