"""Acquire enactment publications linked by the National Diet Library."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from .history_target_refresh import verify_source_spans
from .source import fetch, json_bytes, write_atomic


HOUSE_SITE = "衆議院_制定法律"
GAZETTE_SITE = "国立国会図書館デジタルコレクション_『官報』"
HOUSE_PATH = re.compile(
    r"https?://www\.shugiin\.go\.jp/([iI]nternet/itdb_housei\.nsf/html/(?:housei|houritsu)/[a-z0-9]+\.htm)"
)
GAZETTE_PATH = re.compile(r"https?://dl\.ndl\.go\.jp/(?:info:ndljp/pid/(\d+)/(\d+)|pid/(\d+)/1/(\d+))")
CURRENT_PARAGRAPH_CLASSES = frozenset({"hj3pj"})
HOUSE_PARAGRAPH_CLASSES = CURRENT_PARAGRAPH_CLASSES | {"hj1pj", "hj4pj"}


class EnactedLaw(HTMLParser):
    """Retain House legal paragraphs and their document-local anchor IDs."""

    def __init__(self, raw, *, expanded_layout=False, unstyled_legal_paragraphs=False):
        super().__init__(convert_charrefs=True)
        self.raw_text = raw.decode("cp932")
        self.title = ""
        self.in_title = False
        self.anchor = None
        self.paragraph = None
        self.paragraphs = []
        self.paragraph_cells = []
        self.tables = []
        self.table_count = 0
        self.current_cell = None
        self.expanded_layout = expanded_layout
        self.unstyled_legal_paragraphs = unstyled_legal_paragraphs
        self.paragraph_classes = HOUSE_PARAGRAPH_CLASSES if expanded_layout else CURRENT_PARAGRAPH_CLASSES
        self.main_depth = 0
        self.feed(self.raw_text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "div" and (self.main_depth or attrs.get("id") == "mainlayout"):
            self.main_depth += 1
        elif tag == "a" and "name" in attrs:
            self.anchor = attrs["name"]
        elif tag == "table":
            self.table_count += 1
            self.tables.append([self.table_count, 0, 0, False])
        elif tag == "tr" and self.tables:
            self.tables[-1][1] += 1
            self.tables[-1][2:] = [0, False]
        elif tag in {"td", "th"} and self.tables:
            self.tables[-1][2] += 1
            self.tables[-1][3] = True
        elif tag == "p":
            self.handle_endtag("p")
            legacy_alignment = self.expanded_layout and self.main_depth and attrs.get("align") == "justify"
            unstyled_anchor = (self.unstyled_legal_paragraphs and self.main_depth and not attrs
                               and re.fullmatch(r"[CD][AB][0-9]{5}", self.anchor or "") is not None)
            if attrs.get("class") in self.paragraph_classes or legacy_alignment or unstyled_anchor:
                self.paragraph = []
                if self.tables and all(self.tables[-1]):
                    self.current_cell = tuple(self.tables[-1][:3])

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.paragraph is not None:
            self.paragraph.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "div" and self.main_depth:
            self.main_depth -= 1
        elif tag == "table" and self.tables:
            self.tables.pop()
        elif tag in {"td", "th", "tr"} and self.tables:
            self.tables[-1][3] = False
        elif tag == "p" and self.paragraph is not None:
            text = "".join(self.paragraph).strip()
            if text:
                self.paragraphs.append((self.anchor, text))
                self.paragraph_cells.append(self.current_cell)
            self.paragraph = None
            self.anchor = None
            self.current_cell = None

    def at(self, anchor):
        positions = [index for index, (key, _) in enumerate(self.paragraphs) if key == anchor]
        if len(positions) != 1:
            raise ValueError(f"Missing or ambiguous House legal paragraph: {anchor}")
        return positions[0]

    def section(self, start, stop):
        first, last = self.at(start), self.at(stop)
        if first >= last:
            raise ValueError(f"Empty or reversed House section: {start} to {stop}")
        return self.paragraphs[first:last]


def house_document(root, link, *, offline, expected=None, expanded_layout=False):
    match = HOUSE_PATH.fullmatch(link)
    if match is None:
        raise ValueError(f"Unexpected House enactment URL: {link}")
    url = "https://www.shugiin.go.jp/" + match[1]
    path = root / "ndl" / "house-enactments" / (sha256(url.encode()).hexdigest() + ".html")

    def inspect(candidate):
        raw = candidate.read_bytes()
        digest = sha256(raw).hexdigest()
        if expected is not None and digest != expected:
            raise ValueError(f"House publication hash mismatch: {url}")
        document = EnactedLaw(raw, expanded_layout=expanded_layout)
        if "衆議院" not in document.raw_text or not document.title.strip():
            raise ValueError(f"Invalid House publication response: {url}")
        return document, {"url": url, "archive": str(path.relative_to(root)), "sha256": digest,
                          "bytes": len(raw), "page_title": document.title.strip()}

    if not path.exists():
        if offline:
            raise ValueError(f"Missing House publication: {url}")
        fetch(url, path, inspect)
    return inspect(path)


def gazette_manifest(root, link, *, offline):
    match = GAZETTE_PATH.fullmatch(link)
    if match is None:
        raise ValueError(f"Unexpected NDL Gazette link: {link}")
    old_pid, old_frame, new_pid, new_frame = match.groups()
    pid, frame = (old_pid, old_frame) if old_pid else (new_pid, new_frame)
    url = f"https://dl.ndl.go.jp/api/iiif/{pid}/manifest.json"
    path = root / "ndl" / "gazette" / f"{pid}-manifest.json"

    def inspect(file):
        raw = file.read_bytes()
        manifest = json.loads(raw)
        candidates = [canvas for sequence in manifest["sequences"] for canvas in sequence["canvases"]
                      if canvas["@id"] == f"https://dl.ndl.go.jp/api/iiif/{pid}/canvas/{frame}"]
        if len(candidates) != 1 or "官報" not in manifest["label"]:
            raise ValueError(f"Gazette issue or enactment frame differs: {link}")
        canvas, = candidates
        return {"catalog_link": link, "url": url, "archive": str(path.relative_to(root)),
                "sha256": sha256(raw).hexdigest(), "label": manifest["label"], "canvas": canvas["@id"]}

    if not path.exists():
        if offline:
            raise ValueError(f"Missing Gazette manifest: {url}")
        fetch(url, path, inspect)
    return inspect(path)


def cohort(report):
    for entry in report["entries"]:
        records = {match["ndl_id"]: match for match in entry["matches"]}
        for row in entry["references"]:
            ref = row["source"]
            if ref["status"] != "edition-unavailable":
                continue
            identifier, = row["ndl_candidates"]
            law, = ref["law_candidates"]
            if row["status"] != "linked-catalog-record":
                raise ValueError(f"An exact NDL linkage is required: {ref['quote']}")
            yield law, records[identifier], ref


def inventory(root, report, *, offline):
    grouped = {}
    for law, record, ref in cohort(report):
        prior, refs = grouped.setdefault(law, (record, []))
        if prior != record:
            raise ValueError(f"Conflicting NDL bindings for {law}")
        refs.append(ref)
    audited = verify_source_spans(root, [ref for _, refs in grouped.values() for ref in refs],
                                  explicit_addresses=True)

    def acquire(entry):
        law, (record, refs) = entry
        publications = []
        for link in record["links"]:
            try:
                if link["site"] == HOUSE_SITE:
                    document, source = house_document(root, link["url"], offline=offline)
                    publications.append({**source, "kind": "House-enactment-HTML",
                                         "anchored_legal_paragraphs": sum(anchor is not None
                                                                          for anchor, _ in document.paragraphs)})
                elif link["site"] == GAZETTE_SITE:
                    source = gazette_manifest(root, link["url"], offline=offline)
                    publications.append({**source, "kind": "NDL-Gazette-canvas"})
            except (OSError, ValueError, KeyError) as exc:
                if offline:
                    raise
                publications.append({"kind": "retrieval-failed", "site": link["site"],
                                     "catalog_link": link["url"], "error": str(exc)})
        cutoff = max(ref["asof"] for ref in refs)
        relevant = [event for event in record["events"]
                    if event["promulgated"] is None or event["promulgated"] <= cutoff]
        return {"law": law, "ndl_id": record["ndl_id"], "title": record["title"],
                "citations": len(refs), "latest_query": cutoff, "publications": publications,
                "catalog_events_through_latest_query": dict(Counter(event["relation"] for event in relevant)),
                "edition_status": "not-reconstructed"}

    with ThreadPoolExecutor(max_workers=4) as pool:
        entries = list(pool.map(acquire, sorted(grouped.items())))
    return {"source_audit": audited, "entries": entries,
            "counts": dict(Counter(row["kind"] for entry in entries for row in entry["publications"])),
            "without_publication": [entry["law"] for entry in entries if not any(
                pub["kind"] != "retrieval-failed" for pub in entry["publications"])],
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ndl-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    raw = args.ndl_report.read_bytes()
    result = inventory(args.data, json.loads(raw), offline=args.offline)
    result["ndl_report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["source_audit"], result["counts"], "without publication:", result["without_publication"])


if __name__ == "__main__":
    main()
