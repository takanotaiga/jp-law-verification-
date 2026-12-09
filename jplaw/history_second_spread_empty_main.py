"""Adjudicate the empty target XML in the second national history spread."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .asof_probe import inspect_response
from .cite import LAW_ONLY, Titles, citations as extract_citations
from .crossref_asof_audit import address_paths
from .history_cessation import catalog
from .history_lookup import cessation_at, date_candidates
from .history_national_absence_adjudication import normal_wire_tree
from .history_national_empty_main import FLOOR, xml_to_wire_tree
from .history_source_absence_audit import ancestry, projection, unique_address
from .history_source_empty_main import EMPTY, PRESENT
from .history_text import read_history_body
from .source import API, api_law, fetch, json_bytes, write_atomic


BASELINE = Path("data/history-national-second-spread-crossrefs.json")
RESPONSES = Path("evidence/history-national-second-spread-empty-main-responses.json")
EVIDENCE = Path("evidence/history-national-second-spread-empty-main.json")
BASELINE_SHA = "a6d5eb7c0beb32a0221846d788aa3b54a0e30376647ccef0ce0437eb76c89dce"
API_FLOOR = "2017-04-01"
NUMBERS = {
    "325AC0000000211": "昭和二十五年法律第二百十一号",
    "325AC0000000226": "昭和二十五年法律第二百二十六号",
    "327CO0000000445": "昭和二十七年政令第四百四十五号",
    "329CO0000000305": "昭和二十九年政令第三百五号",
    "336AC0000000234": "昭和三十六年法律第二百三十四号",
    "405AC0000000072": "平成五年法律第七十二号",
}
EMPTY_BYTES = "empty-main-and-supplement-xml"
POPULATED = "populated-main-xml"


def fingerprint(raw):
    return sha256(raw).hexdigest()


def cohort(scan):
    refs = [r for r in scan["references"] if any(t["status"] == EMPTY for t in r["targets"])]
    locators, groups, empty, missing = set(), set(), set(), set()
    pairs = 0
    for ref in refs:
        law, = ref["law_candidates"]
        locator = ref["revision"], ref["path"], tuple(ref["span"])
        if (locator in locators or law not in NUMBERS
                or len({t["revision"] for t in ref["targets"]}) != len(ref["targets"])):
            raise ValueError("A duplicate or out-of-scope citation appears in the pinned study")
        for target in ref["targets"]:
            status = target["status"]
            if (not target["revision"].startswith(law + "_")
                    or status not in {EMPTY, PRESENT, "body-unavailable"}):
                raise ValueError("Unreviewed target candidate in the fixed cohort")
            if status == EMPTY:
                empty.add(target["revision"])
                pairs += 1
            elif status == "body-unavailable":
                missing.add(target["revision"])
        locators.add(locator)
        groups.add((law, ref["asof"]))
    if (len(refs), len(empty), len(missing), len(groups), pairs) != (28, 12, 4, 9, 118):
        raise ValueError("The fixed cohort differs from 28 citations and 118 empty-body pairs")
    return refs, sorted(missing), sorted(groups)


def request(key, day, kind):
    query = f"asof={day}&response_format={kind}" if day else f"response_format={kind}"
    filename = f"{key}-{day}.{kind}" if day else f"{key}.{kind}"
    return filename, f"{API}/law_data/{key}?{query}"


def checked_responses(raw, missing, groups):
    receipts = json.loads(raw)
    expected = {request(edition, None, kind): 200 for edition in missing for kind in ("xml", "json")}
    expected.update({request(law, API_FLOOR, kind): 200 for law in NUMBERS for kind in ("xml", "json")})
    expected.update({request(law, day, "json"): 400 for law, day in groups if day < API_FLOOR})
    actual = {(r["key"], r["url"]): r["http"] for r in receipts}
    if len(actual) != len(receipts) or actual != expected or len(receipts) != 26:
        raise ValueError("Official response receipts do not cover the exact distinct requests")
    return {r["key"]: r for r in receipts}


def read_reply(data, receipt, *, offline):
    path = data / "api" / "national-second-empty" / receipt["key"]
    status, url = receipt["http"], receipt["url"]

    def validate(raw):
        if len(raw) != receipt["bytes"] or fingerprint(raw) != receipt["sha256"]:
            raise ValueError(f"Archived response differs from the official receipt: {receipt['key']}")
        if status == 400 and (json.loads(raw) != FLOOR or receipt.get("code") != "400044"):
            raise ValueError("The original rejection does not establish the e-Gov lower date bound")
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        if status == 200:
            fetch(url, path, lambda p: validate(p.read_bytes()))
        else:
            try:
                with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=30):
                    raise ValueError("Expected the official preliminary-date rejection")
            except HTTPError as error:
                with error:
                    if error.code != status:
                        raise
                    write_atomic(path, validate(error.read()))
    return validate(path.read_bytes())


def ordered_comparison(xml, wire, revision):
    law = revision.split("_", 1)[0]
    if (wire["law_info"]["law_id"] != law or wire["revision_info"]["law_revision_id"] != revision
            or inspect_response(xml, law) != revision):
        raise ValueError("The XML and JSON responses do not identify the same edition")
    tree = xml_to_wire_tree(api_law(xml, revision))
    discarded = []
    if normal_wire_tree(wire["law_full_text"], discarded) != tree:
        raise ValueError("JSON and XML differ outside whitespace-only text nodes")
    return {"tree_sha256": fingerprint(json_bytes(tree)), "json_whitespace_only_nodes": len(discarded),
            "same_ordered_elements_attributes_and_nonblank_text": True}


def physical_shape(raw, revision, metadata, view):
    main_info = metadata["main_provision"]
    if main_info["structural_units"]:
        return {"status": POPULATED, "structural_units": main_info["structural_units"]}
    law = api_law(raw, revision)
    body = law.find("LawBody")
    main, supplement = body.find("MainProvision"), body.find("SupplProvision")
    if (not main_info["present"] or main_info["xml_article_elements"] or view[1]
            or [node.tag for node in body] != ["LawTitle", "MainProvision", "SupplProvision"]
            or len(main) or len(supplement) or (main.text or "").strip() or (supplement.text or "").strip()):
        raise ValueError(f"Unverified nonempty or unsupported main body: {revision}")
    return {"status": EMPTY_BYTES, "main_children": len(main), "supplement_children": len(supplement),
            "xml_sentences": len(view[1])}


def candidate(data, revision, digest, requests, addresses, *, offline):
    if digest is None:
        request_key, _ = request(revision, None, "xml")
        receipt = requests[request_key]
        if receipt["revision"] != revision:
            raise ValueError("New exact body names a different revision")
        raw = read_reply(data, receipt, offline=offline)
        digest = receipt["sha256"]
        origin = receipt["url"]
    else:
        body = read_history_body(data, revision)
        if body is None:
            raise FileNotFoundError(revision)
        _, raw = body
        origin = f"{API}/law_data/{revision}?response_format=xml"
    metadata, nodes, sentences = projection(raw, revision, digest)
    if metadata["law_number"] != NUMBERS[revision.split("_")[0]]:
        raise ValueError("An exact target body belongs to another law")
    view = nodes, sentences
    shape = physical_shape(raw, revision, metadata, view)
    entries = {}
    for address in addresses:
        paths = address_paths(nodes, address)
        if len(paths) > 1:
            raise ValueError(f"An active address is ambiguous in {revision}")
        if paths:
            entries[address] = unique_address(view, address)
    return {"revision": revision, "sha256": digest, "url": origin, "metadata": metadata,
            "shape": shape, "address_witnesses": list(entries.values())}, entries


def source_citations(data, refs):
    groups = defaultdict(list)
    for ref in refs:
        groups[ref["revision"]].append(ref)
    citations = {}
    titles = Titles(())
    for revision, rows in groups.items():
        body = read_history_body(data, revision)
        if body is None:
            raise FileNotFoundError(revision)
        _, raw = body
        digest = fingerprint(raw)
        metadata, nodes, sentences = projection(raw, revision, digest)
        for ref in rows:
            cited_law, = ref["law_candidates"]
            path, span = ref["path"], ref["span"]
            start, end = span
            text = sentences[path]
            if (digest != ref["source_sha256"] or metadata["amendment_enforcement_date"] != ref["asof"]
                    or not 0 <= start < end <= len(text) or text[start:end] != ref["quote"]
                    or not ref["quote"].startswith(NUMBERS[cited_law])
                    or not any((match.start, match.end) == (start, end)
                               and [match.article, match.paragraph, match.item] == ref["address"]
                               and LAW_ONLY.fullmatch(match.law) and not (match.relative or match.inherited)
                               for match in extract_citations(text, titles))):
                raise ValueError("The exact original citation digest, date, span or law number differs")
            citations[revision, path, tuple(span)] = {"revision": revision, "path": path, "span": span, "quote": ref["quote"],
                                                       "text": text, "source_sha256": digest,
                                                       "ancestry": ancestry(nodes, path)}
    return citations


def evaluate(data, raw_scan, raw_receipts, *, offline=True):
    if fingerprint(raw_scan) != BASELINE_SHA:
        raise ValueError("Expected the fixed second national spread scan")
    refs, missing, groups = cohort(json.loads(raw_scan))
    requests = checked_responses(raw_receipts, missing, groups)
    addresses = defaultdict(set)
    hashes_by_revision = {}
    for ref in refs:
        for target in ref["targets"]:
            revision, digest = target["revision"], target["source_sha256"]
            if hashes_by_revision.setdefault(revision, digest) != digest:
                raise ValueError("Candidate XML has conflicting source digests")
            addresses[revision].add(tuple(ref["address"]))
    bodies, witnesses = {}, {}
    for revision in sorted(hashes_by_revision):
        bodies[revision], witnesses[revision] = candidate(data, revision, hashes_by_revision[revision],
                                                         requests, sorted(addresses[revision]), offline=offline)

    histories = {law: catalog(data, law) for law in NUMBERS}
    chosen, comparisons, rejections = {}, [], []
    for key, day in [(r, None) for r in missing] + [(law, API_FLOOR) for law in sorted(NUMBERS)]:
        xml_receipt = requests[request(key, day, "xml")[0]]
        json_receipt = requests[request(key, day, "json")[0]]
        revision = xml_receipt["revision"]
        if (revision != json_receipt["revision"] or bodies[revision]["sha256"] != xml_receipt["sha256"]
                or xml_receipt["media_type"] != "application/xml" or json_receipt["media_type"] != "application/json"):
            raise ValueError("A dated or exact representation differs from its inspected exact XML")
        xml = read_reply(data, xml_receipt, offline=offline)
        wire = json.loads(read_reply(data, json_receipt, offline=offline))
        comparison = {"law_or_edition": key, "date": day, "revision": revision,
                      "xml": xml_receipt, "json": json_receipt, **ordered_comparison(xml, wire, revision)}
        comparisons.append(comparison)
        if day:
            chosen[key] = comparison
    for law, day in groups:
        if day < API_FLOOR:
            receipt = requests[request(law, day, "json")[0]]
            error = json.loads(read_reply(data, receipt, offline=offline))
            rejections.append({"law": law, "date": day, "error": error, "receipt": receipt})

    citations = source_citations(data, refs)
    reviewed, dispositions, pair_counts, recovered = [], Counter(), Counter(), Counter()
    for ref in refs:
        law, = ref["law_candidates"]
        day = date.fromisoformat(ref["asof"])
        history = histories[law][0]
        ranked = date_candidates(history, day)["latest_dated_candidates"]
        latest = date_candidates(history, date.fromisoformat(API_FLOOR))["latest_dated_candidates"]
        selected = chosen[law]["revision"]
        if (ranked != sorted(t["revision"] for t in ref["targets"]) or ranked != latest or selected not in ranked
                or cessation_at(history, day, ranked)):
            raise ValueError("Catalogue ranking or cessation does not support the recorded candidate comparison")
        projected = []
        original_empty = 0
        for target in ref["targets"]:
            revision = target["revision"]
            empty = bodies[revision]["shape"]["status"] == EMPTY_BYTES
            matched = witnesses[revision].get(tuple(ref["address"]))
            if (target["status"] == EMPTY and (not empty or target["paths"])
                    or target["status"] == PRESENT and (not matched or target["paths"] != [matched["path"]])):
                raise ValueError("The original exact candidate classification differs from the replay")
            status = EMPTY if empty else PRESENT if matched else "address-absent"
            original_empty += target["status"] == EMPTY
            if target["status"] == "body-unavailable":
                recovered[status] += 1
            projected.append({"revision": revision, "baseline_status": target["status"],
                              "observed_status": status, "witness": matched})
        positive = [c for c in projected if c["observed_status"] == PRESENT]
        if len(positive) != 1 or positive[0]["revision"] != selected:
            raise ValueError("Expected the earliest supported-date edition to be the only populated matching candidate")
        status = "date-selected-xml-and-json-address-present" if day.isoformat() == API_FLOOR else (
            "pre-api-floor-exact-candidate-address-present-date-selection-unverified")
        locator = ref["revision"], ref["path"], tuple(ref["span"])
        dispositions[status] += 1
        pair_counts[status] += original_empty
        reviewed.append({"citation": citations[locator], "asof": ref["asof"], "address": ref["address"], "target_law": law,
                         "candidates": projected, "disposition": status, "legal_applicability": "unverified"})
    return {"baseline_sha256": BASELINE_SHA, "responses_receipt_sha256": fingerprint(raw_receipts),
            "reviewed_source_sites": len(reviewed), "reviewed_original_empty_pairs": sum(pair_counts.values()),
            "initial_empty_editions": sum(bool(d) and bodies[r]["shape"]["status"] == EMPTY_BYTES
                                          for r, d in hashes_by_revision.items()),
            "verified_empty_editions_with_new_exact_bodies": sum(d["shape"]["status"] == EMPTY_BYTES for d in bodies.values()),
            "new_exact_editions_acquired": len(missing), "previously_unavailable_pairs_now_observed": dict(recovered),
            "dispositions_by_source_site": dict(dispositions), "dispositions_by_original_empty_pair": dict(pair_counts),
            "catalogue_sha256": {k: v[1] for k, v in histories.items()}, "exact_editions": list(bodies.values()),
            "representation_comparisons": comparisons, "pre_floor_date_rejections": rejections,
            "references": reviewed, "legal_applicability": "unverified", "positive_legal_defects": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--responses", type=Path, default=RESPONSES)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--fetch", action="store_true", help="Retrieve missing pinned raw responses")
    args = parser.parse_args()
    result = evaluate(args.data, args.baseline.read_bytes(), args.responses.read_bytes(), offline=not args.fetch)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored second-spread empty-body audit differs from raw XML replay")
    else:
        write_atomic(args.output, raw)
    print(result["reviewed_original_empty_pairs"], "original empty pairs", result["dispositions_by_original_empty_pair"])


if __name__ == "__main__":
    main()
