"""Rebind the six newly nonpresent pairs in the first national target refresh."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from .crossref_asof_audit import address_paths
from .history_cessation import catalog
from .history_lookup import date_candidates
from .history_national_empty_main import xml_to_wire_tree
from .history_second_spread_empty_main import ordered_comparison, physical_shape, request
from .history_source_absence_audit import ancestry, exact_body, projection, source_reference, unique_address
from .history_text import read_history_body
from .source import api_law, fetch, json_bytes, write_atomic


BASELINE = Path("data/history-national-first-target-priority-review/nonpresent.json")
RESPONSES = Path("evidence/history-national-first-target-nonpresent-responses.json")
EVIDENCE = Path("evidence/history-national-first-target-nonpresent.json")
BASELINE_SHA = "231e807bf6c98396fc4691a712fccf080275a569bc0c829dc38b0eb56b484cca"
PAY = "327CO0000000368"
MARINE = "346M50000800038"
SAIL = "322M40000800023"
PAY_NO = "昭和二十七年政令第三百六十八号"
MARINE_NO = "昭和四十六年運輸省令第三十八号"
PAY_NEW = "327CO0000000368_20170401_429CO0000000104"
MARINE_NEW = "346M50000800038_20240401_506M60000800048"
SOURCE_ADDRESS = ("11", "2", "19")
OLD = "12_2_44"
NEW = "12_2_43"
OLD_PRINT = "第十二条の二の四十四"
NEW_PRINT = "第十二条の二の四十三"
START = "2024-03-31"
CHANGE = "2024-04-01"
AFTER = "2024-04-02"
CURRENT = "2026-12-08"
EXPECTED = ((PAY_NEW, None), (MARINE_NEW, None), (PAY, "2017-04-01"),
            (MARINE, START), (MARINE, CHANGE), (MARINE, AFTER), (MARINE, CURRENT),
            (SAIL, START), (SAIL, CHANGE), (SAIL, CURRENT))


def sha(raw):
    return sha256(raw).hexdigest()


def check_receipt(raw):
    rows = json.loads(raw)
    expected = {request(key, day, kind) for key, day in EXPECTED for kind in ("xml", "json")}
    if len(rows) != len(expected) or {(r["key"], r["url"]) for r in rows} != expected:
        raise ValueError("The exact and dated official response inventory differs")
    if any(r["http"] != 200 or r["media_type"] != f"application/{r['key'].rsplit('.', 1)[-1]}" for r in rows):
        raise ValueError("Unexpected format or unsuccessful official response")
    return {row["key"]: row for row in rows}


def read_response(data, row, *, offline):
    path = data / "api" / "national-first-target-priority-review" / row["key"]

    def validate(raw):
        if sha(raw) != row["sha256"] or len(raw) != row["bytes"]:
            raise ValueError(f"Official response differs from the archived receipt: {row['key']}")
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(row["url"], path, lambda p: validate(p.read_bytes()))
    return validate(path.read_bytes())


def observed(data, rows, *, offline):
    snapshots = {}
    for key, day in EXPECTED:
        xml = rows[request(key, day, "xml")[0]]
        js = rows[request(key, day, "json")[0]]
        revision = xml["revision"]
        if revision != js["revision"] or (day is None and revision != key):
            raise ValueError("The two source representations name different revisions")
        raw = read_response(data, xml, offline=offline)
        decoded = json.loads(read_response(data, js, offline=offline))
        comparison = ordered_comparison(raw, decoded, revision)
        snapshots[key, day] = (raw, {"revision": revision, "asof": day, "xml": xml, "json": js, **comparison})
    return snapshots


def candidate(data, ref):
    missing, = ref["new_nonpresent_targets"]
    if missing["paths"] or missing["status"] not in {"address-absent", "main-provision-unavailable"}:
        raise ValueError("Unexpected newly checked candidate")
    edition, view = exact_body(data, missing["revision"], missing["source_sha256"], offline=True)
    if address_paths(view[0], tuple(ref["address"])):
        raise ValueError("The exact candidate does have the originally cited address")
    return edition, view


def ranked_candidates(data, law, day, ref, selected):
    rows, digest = catalog(data, law)
    ranked = date_candidates(rows, date.fromisoformat(day))["latest_dated_candidates"]
    if ranked != sorted(r["revision"] for r in ref["targets"]) or selected not in ranked:
        raise ValueError("The official dated selection differs from the original exact candidate set")
    return {"sha256": digest, "latest_date_candidates": ranked}


def payroll(data, refs, snapshot, exact):
    day = "2017-04-01"
    raw, selected = snapshot
    old, view = candidate(data, refs[0])
    archived = read_history_body(data, old["revision"])
    if archived is None:
        raise FileNotFoundError(old["revision"])
    shape = physical_shape(archived[1], old["revision"], old["metadata"], view)
    if (shape["status"] != "empty-main-and-supplement-xml" or raw != exact[0]
            or selected["json"]["sha256"] != exact[1]["json"]["sha256"]):
        raise ValueError("The observed payroll revision is not the alternative to the empty exact body")
    meta, nodes, texts = projection(raw, PAY_NEW)
    address = ("17_3", "1", "")
    witness = unique_address((nodes, texts), address)
    if not any("以下第十七条の八までにおいて「自衛官等」という。" in r["text"] for r in witness["direct_sentences"]):
        raise ValueError("The date-selected provision does not define the cited term")
    matched = []
    for ref in refs:
        original = source_reference(data, ref, PAY_NO, offline=True)
        prior, = ref["new_nonpresent_targets"]
        if (prior["revision"] != old["revision"] or prior["source_sha256"] != old["sha256"]
                or ref["asof"] != day or tuple(ref["address"]) != address or "第一項に規定する自衛官等" not in original["source_text"]
                or "/TableRow[" not in original["path"] or original["source"]["metadata"]["amendment_enforcement_date"] != day):
            raise ValueError("One of the five insurance table citations does not match the empty/populated candidate pair")
        matched.append(original)
    return {"disposition": "empty-exact-xml-date-selected-alternative-address-present",
            "source_occurrences": matched, "empty_exact": {**old, "shape": shape},
            "dated_selection": selected, "exact_alternative": exact[1], "date_selected_metadata": meta,
            "target_witness": witness, "catalogue": ranked_candidates(data, PAY, day, refs[0], PAY_NEW)}


def source_item(raw, revision):
    _, nodes, texts = projection(raw, revision)
    item, = address_paths(nodes, SOURCE_ADDRESS)
    path = item + "/ItemSentence[1]/Sentence[1]"
    text = texts[path]
    word = re.search(fr"（{MARINE_NO}）(?P<number>{OLD_PRINT}|{NEW_PRINT})ただし書の場合を除く。", text)
    if word is None:
        raise ValueError("The complete maritime waste reporting exclusion is not present")
    return {"revision": revision, "path": path, "address": list(SOURCE_ADDRESS), "text": text,
            "span": list(word.span()), "cited_number": word["number"], "ancestry": ancestry(nodes, path)}


def article_tree(raw, revision, address, title):
    _, nodes, texts = projection(raw, revision)
    witness = unique_address((nodes, texts), (address, "", ""))
    law = api_law(raw, revision)
    element = law.find("." + witness["path"].removeprefix("/Law[1]"))
    if element is None or element.get("Num") != address or element.findtext("ArticleTitle") != title:
        raise ValueError("Article address differs between XML traversals")
    if not any(s["text"].startswith("ただし、") for s in witness["direct_sentences"]):
        raise ValueError("The target has no directly stated proviso")
    derived = xml_to_wire_tree(element)
    derived["attr"] = {**derived["attr"], "Num": OLD}
    (printed,) = [node for node in derived["children"] if isinstance(node, dict) and node["tag"] == "ArticleTitle"]
    if printed["children"] != [title]:
        raise ValueError("The raw article title contains unexpected markup")
    printed["children"] = [OLD_PRINT]
    return witness, derived, nodes


def maritime(data, ref, snapshots):
    old_snapshot = source_reference(data, ref, MARINE_NO, offline=True)
    old_body, old_view = candidate(data, ref)
    exact = snapshots[MARINE_NEW, None]
    target_days = []
    old_tree = None
    for day in (START, CHANGE, AFTER, CURRENT):
        raw, receipt = snapshots[MARINE, day]
        revision = receipt["revision"]
        before = day == START
        number, display = (OLD, OLD_PRINT) if before else (NEW, NEW_PRINT)
        witness, tree, nodes = article_tree(raw, revision, number, display)
        if before:
            old_tree = tree
        elif tree != old_tree or address_paths(nodes, (OLD, "", "")):
            raise ValueError("The renumbered provision differs beyond its number and printed article title")
        if day in (CHANGE, AFTER) and (raw != exact[0] or receipt["json"]["sha256"] != exact[1]["json"]["sha256"]):
            raise ValueError("The date-selected maritime editions disagree with the exact complete candidate")
        target_days.append({"asof": day, "selection": receipt, "witness": witness,
                            "formerly_numbered_article_present": before})

    prior_xml = read_history_body(data, old_body["revision"])
    if prior_xml is None:
        raise FileNotFoundError(old_body["revision"])
    old_candidate_witness, old_candidate_tree, _ = article_tree(prior_xml[1], old_body["revision"], NEW, NEW_PRINT)
    if old_candidate_tree != old_tree or address_paths(old_view[0], (OLD, "", "")):
        raise ValueError("The fixed-study 26-edition lacks the expected renumbered full article")
    source_days = []
    earlier = old_snapshot["source_text"]
    if (earlier.count(OLD_PRINT) != 1 or ref["address"] != [OLD, "", ""]
            or old_snapshot["source"]["metadata"]["amendment_enforcement_date"] != CHANGE):
        raise ValueError("The exact survey source is not the earlier-numbered reporting provision")
    for day in (START, CHANGE, CURRENT):
        raw, receipt = snapshots[SAIL, day]
        witnessed = source_item(raw, receipt["revision"])
        wanted = earlier if day == START else earlier.replace(OLD_PRINT, NEW_PRINT, 1)
        if witnessed["text"] != wanted or witnessed["revision"] == old_snapshot["source"]["revision"]:
            raise ValueError("The date-selected citing source differs beyond the article number")
        source_days.append({"asof": day, "selection": receipt, "source_item": witnessed})
    return {"disposition": "same-day-exact-source-retains-former-number-date-selected-source-renumbered",
            "citation": old_snapshot, "initial_exact_absence": old_body,
            "initial_exact_target_former_provision_at_new_number": old_candidate_witness,
            "dated_target_exact_alternative": exact[1], "target_dated_series": target_days,
            "source_dated_series": source_days, "target_catalogue": ranked_candidates(data, MARINE, CHANGE, ref, MARINE_NEW),
            "complete_normalized_article_tree_sha256": sha(json_bytes(old_tree)),
            "normalized_article_fields": ["Article/@Num", "ArticleTitle"],
            "scope": "The corresponding proviso's location and original wording are verified. The promulgated amendment directive and its application to individual records remain unverified."}


def evaluate(data, baseline, responses, *, offline=True):
    if sha(baseline) != BASELINE_SHA:
        raise ValueError("The fixed newly nonpresent delta differs")
    raw = json.loads(baseline)
    refs = raw["references"]
    pairs = Counter(t["status"] for r in refs for t in r["new_nonpresent_targets"])
    if (len(refs) != 6 or pairs != {"main-provision-unavailable": 5, "address-absent": 1}
            or raw["reference_selection"] != "newly-checked-nonpresent-targets"):
        raise ValueError("The six-site newly nonpresent queue differs")
    groups = {
        law: [r for r in refs if r["law_candidates"] == [law]]
        for law in (PAY, MARINE)
    }
    if len(groups[PAY]) != 5 or len(groups[MARINE]) != 1 or len({(r["revision"], r["path"], tuple(r["span"])) for r in refs}) != 6:
        raise ValueError("Unexpected new-candidate support groups")
    snapshots = observed(data, check_receipt(responses), offline=offline)
    closed = payroll(data, groups[PAY], snapshots[PAY, "2017-04-01"], snapshots[PAY_NEW, None])
    rename = maritime(data, groups[MARINE][0], snapshots)
    return {"baseline_sha256": BASELINE_SHA, "responses_sha256": sha(responses), "reviewed_pairs": dict(pairs),
            "reviewed_citation_sites": len(refs), "insurance_payroll": closed, "maritime_proviso": rename,
            "legal_applicability": "unverified", "positive_legal_defects": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--responses", type=Path, default=RESPONSES)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, args.baseline.read_bytes(), args.responses.read_bytes(), offline=not args.fetch)
    raw = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored target-priority adjudication differs from original-data replay")
    else:
        write_atomic(args.output, raw)
    print(report["reviewed_pairs"], "in", report["reviewed_citation_sites"], "original citation sites")


if __name__ == "__main__":
    main()
