"""Replay the first national scan's empty Local Tax Act candidate pairs."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from .asof_probe import read_asof_body
from .crossref_asof_audit import address_paths
from .history_cessation import catalog
from .history_lookup import date_candidates
from .history_source_absence_audit import exact_body, source_reference, unique_address
from .history_source_empty_main import EMPTY, NUMBERS, PRESENT, TAX, empty_shape, observed_date
from .history_text import read_history_body
from .numbered_article import xml_article
from .source import API, fetch, json_bytes, write_atomic


AUTONOMY = "322AC0000000067"
AUTONOMY_ORDER = "322CO0000000016"
DISBURSEMENT = "322M40000040094"
SCOPES = {
    AUTONOMY: ("地方自治法", ["231_3", "6"], ["19_4", "", ""], "applies-by-reference"),
    AUTONOMY_ORDER: ("地方自治法施行令", ["142", "1", "1"], ["20_5", "", ""], "counterfactual-disregard-of-deadline-rule"),
    DISBURSEMENT: ("支出官事務規程", ["6", "2"], ["41", "1", ""], "condition-in-disbursement-scope"),
}
SENTENCE_SCOPES = {"Article", "Paragraph", "Item"}
EXPECTED_DAYS = {"2017-04-01", "2017-04-10", "2017-06-01"}
EXPECTED_PAIRS = {AUTONOMY: 7, AUTONOMY_ORDER: 56, DISBURSEMENT: 7}
SCAN = Path("data/history-national-first-crossrefs.json")
SCAN_SHA = "a324db291f78c917925758388eb275a56cdaa03e0678495c0cab4b8e46ecee00"
REPORT = Path("evidence/history-national-first-tax-empty-main.json")
PRIOR = Path("evidence/history-source-empty-main-audit.json")
PRIOR_SHA = "fa719def433e56bafc55c110f199ad13bdf88461f76b31bd3c3c15e7e9c38be8"
TAX_CATALOGUE_SHA = "f041557c27e6bcfe35827ee29725573e4ae908f792f9109c7b185aca12e12726"


def key(version, path, span):
    return version, path, tuple(span)


def selection(scan):
    rows = [row for row in scan["references"] if any(target["status"] == EMPTY for target in row["targets"])]
    locators = {key(row["revision"], row["path"], row["span"]) for row in rows}
    pairs = Counter()
    for row in rows:
        target_ids = {target["revision"] for target in row["targets"]}
        counts = Counter(target["status"] for target in row["targets"])
        if (row["law_candidates"] != [TAX] or len(target_ids) != len(row["targets"])
                or counts != {EMPTY: 7, PRESENT: 1} or any(
                    not t["revision"].startswith(TAX + "_") or (t["status"] == EMPTY and t["paths"])
                    for t in row["targets"])):
            raise ValueError("A source span differs from the seven empty and one populated Local Tax candidates")
        pairs[row["revision"][:15]] += counts[EMPTY]
    if (len(rows) != 10 or len(locators) != len(rows) or pairs != EXPECTED_PAIRS
            or scan["edition_results"][EMPTY] != sum(pairs.values()) or {row["asof"] for row in rows} != EXPECTED_DAYS):
        raise ValueError("The pinned scan does not contain the expected disjoint source observations")
    return rows


def source_scope(law, citation):
    title, source_address, destination, role = SCOPES[law]
    text = citation["source_text"]
    address = [element["number"] for element in citation["ancestry"] if element["kind"] in SENTENCE_SCOPES]
    if (citation["source"]["metadata"]["law_title"] != title or address != source_address
            or citation["address"] != destination):
        raise ValueError("The exact source sentence differs in title or legal address")
    if law == AUTONOMY and not text.endswith("第十九条の四の規定を準用する。"):
        raise ValueError("The Local Autonomy Act's incorporation wording differs")
    if law == AUTONOMY_ORDER and ("第二十条の五又は当該期日が土曜日に当たる場合" not in text
                                  or "規定の適用がないものとしたときの納期の末日" not in text):
        raise ValueError("The order's counterfactual fiscal-year scope differs")
    if law == DISBURSEMENT and (not text.startswith("前項の規定は、地方税法")
                                or "第四十一条第一項、第三百二十一条の五第一項" not in text
                                or not text.endswith("支出の決定をする場合について準用する。")):
        raise ValueError("The disbursement regulation's conditional application wording differs")
    return {"source_law": law, "title": title, "legal_address": source_address, "citation_role": role,
            "source_text": text}


def reused_bodies(documents, refs):
    raw = PRIOR.read_bytes()
    if sha256(raw).hexdigest() != PRIOR_SHA:
        raise ValueError("The preceding source audit differs from its pinned input")
    prior = json.loads(raw)
    earlier = {row["revision"]: row["sha256"] for row in prior["exact_xmls"]
               if row["physical_shape"]["status"] == "empty-main-and-supplement-xml" and row["revision"].startswith(TAX + "_")}
    empty = {row["revision"]: row["sha256"] for row in documents.values()
             if row["physical_shape"]["status"] == "empty-main-and-supplement-xml"}
    old = {key(row["citation"]["source"]["revision"], row["citation"]["path"], row["citation"]["span"])
           for row in prior["references"]}
    repeated = old & {key(row["revision"], row["path"], row["span"]) for row in refs}
    if len(empty) != 7 or empty != earlier or repeated:
        raise ValueError("The reused target responses or new source observations differ")
    return {"path": PRIOR.as_posix(), "sha256": PRIOR_SHA, "reused_empty_exact_bodies": len(empty),
            "shared_source_occurrences": len(repeated)}


def source_date_checks(root, rows, *, offline):
    by_group = {}
    for row in rows:
        source = row["citation"]["source"]
        day = row["asof"]
        law = source["revision"][:15]
        by_group.setdefault((law, day), {})[source["revision"]] = source["sha256"]
    results = []
    for (law, day), sampled in sorted(by_group.items()):
        raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
        checksum = sha256(raw).hexdigest()
        if sampled.get(revision) != checksum:
            raise ValueError("The source date selector does not reproduce a sampled source edition")
        results.append({"law": law, "asof": day, "url": url, "sha256": checksum, "revision": revision,
                        "sampled_exact_editions": sorted(sampled)})
    return results


def target_scope_projections(root, observations):
    revisions = {observation["revision"] for observation in observations.values()}
    revision, = revisions
    _, raw = read_history_body(root, revision)
    if {observation["sha256"] for observation in observations.values()} != {sha256(raw).hexdigest()}:
        raise ValueError("The target scope is outside the identical selected editions")
    projections = {}
    for law, (_, _, address, _) in SCOPES.items():
        article, paragraph, _ = address
        rows = xml_article(raw, article)
        projections[law] = {"address": address, "revision": revision,
                            "units": [row for row in rows if not paragraph or row["address"][0] == paragraph]}
    return projections


def evaluate(root, scan_raw, *, offline):
    if sha256(scan_raw).hexdigest() != SCAN_SHA:
        raise ValueError("The first national scan differs from its pinned input")
    refs = selection(json.loads(scan_raw))
    catalogue_path = root / "api/history" / f"{TAX}.json"
    catalogue_url = f"{API}/law_revisions/{TAX}?response_format=json"
    if not catalogue_path.exists() and not offline:
        fetch(catalogue_url, catalogue_path)
    history, checksum = catalog(root, TAX)
    if checksum != TAX_CATALOGUE_SHA:
        raise ValueError("The Local Tax Act history catalogue differs")
    records, cases, scopes = {}, [], {}
    for ref in refs:
        cited = source_reference(root, ref, NUMBERS[TAX], offline=offline)
        owner = ref["revision"][:15]
        context = source_scope(owner, cited)
        if cited["source"]["metadata"]["amendment_enforcement_date"] != ref["asof"]:
            raise ValueError("The original citation edition does not carry the observed effective date")
        scopes.setdefault(owner, context)
        if scopes[owner] != context:
            raise ValueError("A reviewed source scope unexpectedly changes between editions")
        empty = []
        for target in ref["targets"]:
            revision = target["revision"]
            if revision not in records:
                document, view = exact_body(root, revision, target["source_sha256"], offline=offline)
                if document["metadata"]["law_number"] != NUMBERS[TAX]:
                    raise ValueError("The exact edition has a different statute number")
                if target["status"] == EMPTY:
                    shape = empty_shape(root, document, view)
                    shape.pop("archive")
                elif document["metadata"]["main_provision"]["structural_units"] > 0:
                    shape = {"status": "populated-exact-revision-xml"}
                else:
                    raise ValueError("The supposed populated alternative lacks an active main provision")
                records[revision] = ({**document, "physical_shape": shape}, view)
            document, view = records[revision]
            if (document["sha256"] != target["source_sha256"]
                    or (target["status"] == EMPTY) != (document["physical_shape"]["status"] == "empty-main-and-supplement-xml")
                    or address_paths(view[0], ref["address"]) != target["paths"]):
                raise ValueError("The physical candidate shape or verified target address differs")
            if target["status"] == EMPTY:
                empty.append(revision)
            else:
                available = {"revision": revision, "witness": unique_address(view, ref["address"])}
        ranked = date_candidates(history, date.fromisoformat(ref["asof"]))["latest_dated_candidates"]
        if ranked != sorted(t["revision"] for t in ref["targets"]):
            raise ValueError("Official catalogue and scanned candidate sets disagree")
        cited.pop("source_text")
        cases.append({"asof": ref["asof"], "source_law": owner, "citation": cited,
                      "empty_exact_revisions": sorted(empty), "populated_exact_candidate": available})
    docs = {revision: record for revision, (record, _) in records.items()}
    observed = {day: observed_date(root, date.fromisoformat(day), TAX, docs, history, offline=offline)
                for day in sorted(EXPECTED_DAYS)}
    for case in cases:
        if observed[case["asof"]]["revision"] != case["populated_exact_candidate"]["revision"]:
            raise ValueError("The same-date official selector does not corroborate the available target")
    source_counts = Counter(case["source_law"] for case in cases)
    return {"source_scan_sha256": SCAN_SHA, "target_law": TAX,
            "status": "all-empty-candidates-have-direct-same-date-populated-alternatives",
            "candidate_pairs": sum(len(row["empty_exact_revisions"]) for row in cases),
            "source_revision_spans": len(cases), "distinct_source_scopes": len(scopes), "distinct_empty_exact_bodies": 7,
            "pairs_by_source_law": EXPECTED_PAIRS, "source_revision_spans_by_law": dict(source_counts),
            "catalogue": {"url": catalogue_url, "sha256": checksum},
            "exact_xmls": list(docs.values()), "official_same_date_target_selections": list(observed.values()),
            "official_same_date_source_selections": source_date_checks(root, cases, offline=offline),
            "source_scopes": scopes, "target_scope_projections": target_scope_projections(root, observed),
            "references": cases, "prior_source_audit_overlap": reused_bodies(docs, refs),
            "legal_applicability": "unverified",
            "limits": ["The seven exact empty bodies are reused across source observations. Counts represent source revision–candidate pairs.",
                       "The six sampled April 1 order editions preserve the same cited sentence. The date selector chooses one consolidated edition.",
                       "The witnesses establish active legal addresses in the selected XML with the source language preserved.",
                       "No legal defect, fiscal-year classification, administrative appeal outcome or individual applicability is inferred from this check."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--crossrefs", type=Path, default=SCAN)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.crossrefs.read_bytes(), offline=args.offline)
    payload = json_bytes(result)
    if args.verify:
        if REPORT.read_bytes() != payload:
            raise ValueError("The Local Tax main-provision audit differs from retained evidence")
    else:
        write_atomic(REPORT, payload)
    print(f"Replayed {result['candidate_pairs']} empty pairs and {result['source_revision_spans']} exact source spans")


if __name__ == "__main__":
    main()
