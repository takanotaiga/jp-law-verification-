"""Acquire content-addressed captures from the retired e-Gov HTML service."""
from base64 import b32encode
from datetime import datetime, timezone
import gzip
from hashlib import sha1, sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit

from .source import fetch, write_atomic


ARCHIVE = "https://web.archive.org"
CDX_FIELDS = ["urlkey", "timestamp", "original", "mimetype", "statuscode", "digest", "length"]
RETAINED_CAPTURES = Path(__file__).resolve().parent.parent / "evidence" / "archive" / "legacy-egov"


def capture_time(value):
    if not re.fullmatch(r"[0-9]{14}", value):
        raise ValueError("Invalid legacy capture timestamp")
    return datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def captures(root, source_path, window, *, offline):
    """Select exact HTTP 200 origins from a CDX query and verify replayed bytes."""
    if not re.fullmatch(r"/htmldata/[MTSHR][0-9]{2}/[A-Z0-9]+\.html", source_path):
        raise ValueError("Unsupported legacy e-Gov origin")
    start, stop = window["from"], window["through"]
    query = urlencode({
        "url": "law.e-gov.go.jp" + source_path, "output": "json",
        "filter": ["statuscode:200", "mimetype:text/html"], "collapse": "timestamp:8",
        "from": start, "to": stop,
    }, doseq=True)
    url = f"{ARCHIVE}/cdx/search/cdx?{query}"
    directory = root / "api" / "legacy-egov"
    index = directory / f"{sha256(url.encode()).hexdigest()}.json"

    def read_index(path):
        data = json.loads(path.read_bytes())
        if not data or data[0] != CDX_FIELDS or any(len(row) != len(CDX_FIELDS) for row in data[1:]):
            raise ValueError("Unexpected CDX index columns")
        return [dict(zip(CDX_FIELDS, row)) for row in data[1:]]

    if not index.exists():
        if offline:
            raise ValueError("Missing legacy e-Gov CDX index")
        fetch(url, index, read_index)
    rows = read_index(index)
    seen = set()
    for spec in window["captures"]:
        timestamp = spec["timestamp"]
        instant = capture_time(timestamp)
        if timestamp in seen or not start <= timestamp[:8] <= stop:
            raise ValueError("Duplicate or out-of-range legacy capture")
        seen.add(timestamp)
        matches = []
        for row in rows:
            origin = urlsplit(row["original"])
            if (row["timestamp"] == timestamp and row["statuscode"] == "200" and row["mimetype"] == "text/html"
                    and origin.scheme == "http" and origin.netloc in {"law.e-gov.go.jp", "law.e-gov.go.jp:80"}
                    and origin.path == source_path and not origin.query and not origin.fragment):
                matches.append(row)
        if len(matches) != 1:
            raise ValueError(f"No unique exact-origin CDX entry for {timestamp}")
        row = matches[0]
        replay = f"{ARCHIVE}/web/{timestamp}id_/{row['original']}"
        path = directory / f"{spec['sha256']}.html"

        def verified(raw):
            if (sha256(raw).hexdigest() != spec["sha256"]
                    or b32encode(sha1(raw).digest()).decode("ascii") != row["digest"]):
                raise ValueError(f"Legacy e-Gov capture digest differs at {timestamp}")
            return raw

        if not re.fullmatch(r"[a-f0-9]{64}", spec["sha256"]):
            raise ValueError("Invalid legacy capture SHA-256")
        retained = spec.get("retained_html")
        if retained is not None:
            restored = verified(retained.encode("ascii"))
            if not path.exists():
                write_atomic(path, restored)
        elif not path.exists():
            backup = RETAINED_CAPTURES / f"{spec['sha256']}.html.gz"
            if backup.exists():
                write_atomic(path, verified(gzip.decompress(backup.read_bytes())))
            elif offline:
                raise ValueError(f"Missing legacy e-Gov capture at {timestamp}")
            else:
                fetch(replay, path, lambda candidate: verified(candidate.read_bytes()))
        raw = verified(path.read_bytes())
        origin = {"timestamp": timestamp, "captured_utc": instant.isoformat(), "sha256": spec["sha256"],
                  "cdx_url": url, "cdx_record": row, "cdx_archive": str(index.relative_to(root)),
                  "url": replay, "archive": str(path.relative_to(root)), "bytes": len(raw)}
        if retained is not None:
            origin["retained_response"] = True
        yield raw, origin


class LegacyDocument(HTMLParser):
    """Read labelled DIVs and their own text. Child items retain distinct anchors."""

    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.divs = []
        self.stack = []
        self.title = []
        self.in_title = False
        self.bold = False
        self.miseko = {}
        self.pending_href = None
        self.in_supplement = False
        self.unmatched_div_ends = []
        self.feed(raw.decode("cp932"))
        self.close()
        if self.stack:
            raise ValueError("Unclosed legacy e-Gov DIV")
        self.anchors = {}
        for div in self.divs:
            for anchor in div["anchors"]:
                self.anchors.setdefault(anchor, []).append(div)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "div":
            div = {"class": attrs.get("class"), "anchors": [], "label": [], "text": [], "children": [], "breaks": []}
            self.divs.append(div)
            if self.stack:
                self.stack[-1]["children"].append(div)
            self.stack.append(div)
        elif tag == "b":
            self.bold = True
        elif tag == "br" and self.stack and not self.bold:
            div = self.stack[-1]
            div["breaks"].append(len(div["text"]))
        elif tag == "a":
            anchor = attrs.get("name", "")
            if self.stack and anchor:
                self.stack[-1]["anchors"].append(anchor)
            if re.fullmatch(r"5[0-9]{78}", anchor):
                self.in_supplement = True
            href = attrs.get("href", "")
            if href.startswith("/cgi-bin/idxmiseko.cgi?") and "H_PATH=/miseko/" in href:
                self.pending_href = href
                self.miseko[href] = []

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "div":
            if not self.stack:
                if not self.in_supplement:
                    raise ValueError("Unexpected legacy e-Gov DIV end before supplementary provisions")
                self.unmatched_div_ends.append(self.getpos()[0])
            else:
                self.stack.pop()
        elif tag == "b":
            self.bold = False
        elif tag == "a":
            self.pending_href = None

    def handle_data(self, text):
        if self.in_title:
            self.title.append(text)
        if self.pending_href:
            self.miseko[self.pending_href].append(text)
        if self.stack:
            self.stack[-1]["label" if self.bold else "text"].append(text)

    def at(self, anchor, *, kind, label):
        found = self.anchors.get(anchor, [])
        if len(found) != 1 or found[0]["class"] != kind or "".join(found[0]["label"]).strip() != label:
            raise ValueError(f"Missing or wrongly labelled legacy e-Gov provision {anchor}")
        return found[0]
