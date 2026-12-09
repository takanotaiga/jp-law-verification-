"""Independently inventory all 37 absent address pairs in the second-spread cohort."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from functools import cache
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .asof_probe import read_asof_body
from .audit import independent
from .counted_reference_index import source_bytes
from .crossref_asof_audit import address_paths
from .history_source_absence_audit import ancestry, projection, sha
from .history_text import read_history_body
from .source import API, digest, json_bytes, write_atomic


INPUT_SHA = "a6d5eb7c0beb32a0221846d788aa3b54a0e30376647ccef0ce0437eb76c89dce"
ASOF_FLOOR = "2017-04-01"
MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
SUPPL = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[([1-9][0-9]*)\]")
ARCHITECT_ISSUE = "325AC1000000202"


def inspect(raw, *, revision, official_xml):
    if official_xml:
        metadata, nodes, texts = projection(raw, revision)
        body = ET.fromstring(raw).find("law_full_text/Law/LawBody")
    else:
        _, nodes, texts = independent(raw, extra_kinds={"Sentence"})
        law = ET.fromstring(raw)
        body = law.find("LawBody")
        metadata = {"law_revision_id": revision, "law_title": body.findtext("LawTitle"), "law_number": law.findtext("LawNum")}
    if body is None:
        raise ValueError("The source document must include an e-Gov LawBody")
    supplements = {i: {"amending_instrument": unit.get("AmendLawNum"),
                       "label": unit.findtext("SupplProvisionLabel"), "extract": unit.get("Extract")}
                   for i, unit in enumerate(body.findall("SupplProvision"), 1)}
    numbered = defaultdict(list)
    children = defaultdict(list)
    for path, (kind, number, *_flags) in nodes.items():
        if kind == "Article":
            numbered[number].append(path)
        if kind in {"Paragraph", "Item"}:
            children[path.rpartition("/")[0], kind, number].append(path)
    return metadata, (nodes, texts, numbered, children, supplements)


def scope(path, supplements):
    if path.startswith(MAIN + "/"):
        return {"type": "main"}
    found = SUPPL.match(path)
    if found:
        position = int(found[1])
        return {"type": "amending-supplement" if supplements[position]["amending_instrument"] else "original-supplement",
                "position": position, **supplements[position]}
    return {"type": "other"}


def direct_texts(view, path):
    nodes, sentences, *_ = view
    method = nodes[path][0]
    if method == "Article":
        path += "/Paragraph[1]"
    kind = "ItemSentence" if method == "Item" else "ParagraphSentence"
    direct = re.compile(re.escape(path) + rf"/{kind}\[\d+\](?:/Column\[\d+\])?/Sentence\[\d+\]")
    return [{"path": item, "text": text} for item, text in sentences.items()
            if item.startswith(path + "/") and direct.fullmatch(item) and not any(nodes[item][2:])]


def address_observations(view, address):
    nodes, _, numbered, children, supplements = view
    a, para, item = address
    records = []
    article_locations = []
    for article in numbered[a]:
        owner_scope = scope(article, supplements)
        article_locations.append({"path": article, "scope": owner_scope, "xml_flags": nodes[article][2:]})
        units = [article]
        for kind, number in (("Paragraph", para), ("Item", item)):
            if number:
                units = [found for parent in units for found in children[parent, kind, number]]
        records.extend({"path": p, "scope": owner_scope, "xml_flags": nodes[p][2:],
                        "direct_sentences": direct_texts(view, p)} for p in units)
    return {"containing_articles": article_locations, "matching_units": records,
            "main_live_paths": address_paths(nodes, address),
            "live_supplement_paths": [row["path"] for row in records
                                      if "supplement" in row["scope"]["type"] and not any(row["xml_flags"])]}


def source_address(n, path):
    levels = {x["kind"]: x["number"] for x in ancestry(n, path)}
    return tuple(levels.get(kind, "") for kind in ("Article", "Paragraph", "Item"))


def source_context(view, row):
    nodes, texts, *_ = view
    text = texts[row["path"]]
    start, stop = row["span"]
    if not 0 <= start < stop <= len(text) or text[start:stop] != row["quote"]:
        raise ValueError("The original source does not recreate the complete observed citation")
    addr = source_address(nodes, row["path"])
    if not addr[0]:
        raise ValueError("The scoped source must have a printed article")
    return text, addr


def date_source_state(view, address, quote, exact_text):
    found = address_observations(view, address)
    live = [row for row in found["matching_units"] if row["scope"]["type"] == "main" and not any(row["xml_flags"])]
    sentences = [s for row in live for s in row["direct_sentences"]]
    if not sentences:
        state = "dated-source-unit-unavailable"
    elif any(s["text"] == exact_text for s in sentences):
        state = "exact-source-text-retained"
    elif any(quote in s["text"] for s in sentences):
        state = "literal-quote-retained-in-changed-source"
    else:
        state = "literal-quote-absent-in-dated-source-unit"
    return {"state": state, "direct_sentences": sentences}


def architect_reading(text, quote_end, target_view):
    q = text[quote_end:quote_end + 9]
    if q != "級建築士試験に合格":
        raise ValueError("The raw quotation does not continue the claimed compound")
    verified = address_observations(target_view, ("12", "", ""))
    units = [r for r in verified["matching_units"] if r["scope"]["type"] == "main" and not any(r["xml_flags"])]
    if len(units) != 1 or not any("一級建築士試験" in s["text"] for s in units[0]["direct_sentences"]):
        raise ValueError("The unsuffixed Article 12 must expressly identify the first-class architect test")
    return {"observed_continuation": q, "corrected_address": ("12", "", ""), "target": units[0]}


def run(root, db, baseline, *, offline):
    if sha(baseline) != INPUT_SHA:
        raise ValueError("Expected the fixed national second-spread cohort")
    report = json.loads(baseline)
    rows = [row for row in report["references"] if any(t["status"] == "address-absent" for t in row["targets"])]
    if len(rows) != 30 or report["edition_results"]["address-absent"] != 37:
        raise ValueError("Expected 30 distinct occurrences and 37 candidate pairs")
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The original archive must match the repository index")
    dispositions, patterns = Counter(), set()
    output = []
    archive = ZipFile(root / "bulk.zip")

    @cache
    def load_exact(revision, checksum):
        historical = read_history_body(root, revision)
        index = db.execute("SELECT source,locator,sha256,title,number FROM revision WHERE id=?", (revision,)).fetchone()
        if historical is not None and sha(historical[1]) == checksum:
            locator, raw = historical
            facts, parsed = inspect(raw, revision=revision, official_xml=True)
            return {"revision": revision, "sha256": checksum, "archive": locator.relative_to(root).as_posix(),
                    "url": f"{API}/law_data/{revision}?response_format=xml", "metadata": facts}, parsed
        if index is None or index[2] != checksum:
            raise ValueError(f"The exact archived candidate body differs or is missing: {revision}")
        raw, observed = source_bytes(root, archive, db, revision)
        parsed_metadata, parsed = inspect(raw, revision=revision, official_xml=index[0] == "api")
        return {"revision": revision, "sha256": observed, "archive": index[1], "metadata": {
                **parsed_metadata, "law_title": index[3], "law_number": index[4]},
                "url": f"https://laws.e-gov.go.jp/law/{revision.split('_', 1)[0]}/{revision.split('_', 1)[1]}"}, parsed

    @cache
    def load_asof(law, observed_date):
        b, rev, url = read_asof_body(root, law, date.fromisoformat(observed_date), offline=offline)
        facts, parsed = inspect(b, revision=rev, official_xml=True)
        return {"revision": rev, "sha256": sha(b), "url": url, "asof": observed_date, "metadata": facts}, parsed

    with archive:
        for row in rows:
            host = row["revision"].split("_", 1)[0]
            target_law, = row["law_candidates"]
            expected = tuple(row["address"])
            day = row["asof"]
            patterns.add((host, target_law, row["quote"]))
            source_receipt, source_view = load_exact(row["revision"], row["source_sha256"])
            original, location = source_context(source_view, row)
            selected = None
            if day >= ASOF_FLOOR:
                host_receipt, dated_host = load_asof(host, day)
                target_receipt, dated_target = load_asof(target_law, day)
                selected = {"source": host_receipt, "target": target_receipt,
                            "source_unit": date_source_state(dated_host, location, row["quote"], original),
                            "target_scope": address_observations(dated_target, expected)}
            alternatives, absent = [], []
            for candidate in row["targets"]:
                rev = candidate["revision"]
                if candidate["status"] not in ("address-present", "address-absent"):
                    alternatives.append(candidate)
                    continue
                receipt, view = load_exact(rev, candidate["source_sha256"])
                observed = address_observations(view, expected)
                if candidate["paths"] != observed["main_live_paths"] or (candidate["status"] == "address-present") != bool(observed["main_live_paths"]):
                    raise ValueError(f"The exact main address disagrees with the candidate {rev}")
                record = {**receipt, "raw_main_status": candidate["status"], "address_scope": observed}
                if candidate["status"] == "address-absent":
                    absent.append((record, view))
                else:
                    alternatives.append(record)
            for candidate, view in absent:
                corrected = None
                if target_law == ARCHITECT_ISSUE and expected == ("12_1", "", ""):
                    corrected = architect_reading(original, row["span"][1], view)
                    state = "tokenizer-took-first-class-architect-prefix-as-article-suffix"
                elif selected and selected["source_unit"]["state"] == "literal-quote-absent-in-dated-source-unit":
                    state = "source-quote-changes-in-date-selected-unit"
                elif selected and selected["target_scope"]["main_live_paths"]:
                    state = "date-selected-target-main-contains-literal-address"
                elif candidate["address_scope"]["live_supplement_paths"] or selected and selected["target_scope"]["live_supplement_paths"]:
                    state = "number-matches-live-supplement-requires-legal-review"
                elif selected:
                    state = "literal-address-absent-in-date-selected-target"
                else:
                    state = "official-date-lower-bound-limits-the-historical-check"
                dispositions[state] += 1
                output.append({"source_reference": {**source_receipt, "path": row["path"], "span": row["span"],
                                                     "quote": row["quote"], "source_sha256": row["source_sha256"], "source_text": original,
                                                     "source_address": location},
                               "exact_target": candidate, "alternative_candidates": alternatives, "asof": day,
                               "literal_address": expected, "official_date_comparison": selected,
                               "api_asof_floor": ASOF_FLOOR, "corrected_parsing": corrected,
                               "disposition": state, "legal_applicability": "unverified"})
    if len(output) != 37 or len(patterns) != 29:
        raise ValueError("The independently bound output must match the pinned cohort")
    return {"scan_sha256": INPUT_SHA, "reviewed_pairs": len(output), "source_occurrences": len(rows),
            "patterns": len(patterns), "official_date_queries": load_asof.cache_info().misses, "dispositions": dict(dispositions),
            "observations": output, "limitations": [
                "Literal resolution and date selection are structural observations. A temporal or supplementary legal reading requires independent substantive review.",
                "Dates before April 1, 2017 fall outside the e-Gov as-of API. Exact bodies were rechecked for these pairs without inferring day-specific applicability.",
                "Other-language nomenclature, additional delegated sources and all other cohorts were excluded.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-national-second-spread-crossrefs.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = run(args.data, db, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The independent scope inventory differs from the retained report")
    else:
        write_atomic(args.report, raw)
    print(json.dumps(report["dispositions"]), flush=True)


if __name__ == "__main__":
    main()
