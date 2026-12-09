"""Independently classify the empty exact-revision XML in one historical source expansion."""
import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

from .asof_probe import read_asof_body
from .history_cessation import catalog
from .history_lookup import date_candidates
from .history_source_absence_audit import exact_body, source_reference, unique_address
from .history_text import read_history_body
from .source import API, api_law, json_bytes, write_atomic


TAX = "325AC0000000226"
GRANT = "325AC0000000211"
NUMBERS = {TAX: "昭和二十五年法律第二百二十六号", GRANT: "昭和二十五年法律第二百十一号"}
EMPTY = "main-provision-unavailable"
PRESENT = "address-present"
REJECTED_DAY = "2017-05-17"
DEFAULT_SCAN = Path("data/history-source-new-revisions-crossrefs.json")
DEFAULT_FAILURE = Path("evidence/history-source-empty-main-rejection.json")
PREVIOUS_TAX = "history-source-absences.json"
PREVIOUS_GRANT = "history-source-third-priority-date-selection.json"


def selection(scan):
    rows, keys, pairs = [], set(), 0
    for row in scan["references"]:
        invalid = [target for target in row["targets"] if target["status"] == EMPTY]
        if not invalid:
            continue
        locator = row["revision"], row["path"], tuple(row["span"])
        if (locator in keys or len({target["revision"] for target in row["targets"]}) != len(row["targets"])
                or set(row["law_candidates"]) - NUMBERS.keys() or len(row["law_candidates"]) != 1
                or len(row["targets"]) != len(invalid) + 1):
            raise ValueError(f"Duplicate or unreviewed source/candidate scope: {locator}")
        keys.add(locator)
        pairs += len(invalid)
        rows.append(row)
    if len(rows) != 9 or pairs != 57 or scan["edition_results"][EMPTY] != pairs:
        raise ValueError("The fixed expansion must account for every source and empty-candidate pair")
    return rows, pairs


def exact_projection(root, record, law, *, offline):
    revision, checksum = record["revision"], record["source_sha256"]
    document, view = exact_body(root, revision, checksum, offline=offline)
    if not revision.startswith(law + "_") or document["metadata"]["law_number"] != NUMBERS[law]:
        raise ValueError(f"Exact XML law identity differs: {revision}")
    return document, view


def empty_shape(root, document, view):
    archive, raw = read_history_body(root, document["revision"])
    law = api_law(raw, document["revision"])
    body = law.find("LawBody")
    main, supplement = body.find("MainProvision"), body.find("SupplProvision")
    main_info = document["metadata"]["main_provision"]
    if (not main_info["present"] or main_info["structural_units"] or main_info["xml_article_elements"]
            or view[1] or [node.tag for node in body] != ["LawTitle", "MainProvision", "SupplProvision"]
            or len(main) or len(supplement) or (main.text or "").strip() or (supplement.text or "").strip()):
        raise ValueError(f"Exact body is not the positively observed empty XML shape: {document['revision']}")
    return {"archive": archive.relative_to(root).as_posix(), "bytes": len(raw),
            "law_body_children": [node.tag for node in body], "main_children": len(main),
            "supplement_children": len(supplement), "xml_sentences": len(view[1]),
            "status": "empty-main-and-supplement-xml"}


def rejected_observation(raw):
    evidence = json.loads(raw)
    url = f"{API}/law_data/{TAX}?asof={REJECTED_DAY}&response_format=xml"
    attempts = evidence["attempts"]
    expected = (200, "text/html", "html-doctype", "DTD in API XML")
    keys = ("status", "media_type", "shape", "validation_error")
    if (evidence["url"] != url or [entry["attempt"] for entry in attempts] != [1, 2, 3, 4]
            or any(tuple(entry[k] for k in keys) != expected for entry in attempts)
            or len({(entry["sha256"], entry["bytes"]) for entry in attempts}) != 1):
        raise ValueError("The recorded date rejection does not establish the expected HTTP 200 HTML response")
    return {"law": TAX, "asof": REJECTED_DAY, "url": url, "receipt_sha256": sha256(raw).hexdigest(),
            "status": "same-date-api-response-not-xml", "attempts": attempts}


def observed_date(root, day, law, candidates, history, *, offline):
    raw, revision, url = read_asof_body(root, law, day, offline=offline)
    checksum = sha256(raw).hexdigest()
    ranked = date_candidates(history, day)["latest_dated_candidates"]
    if (set(ranked) != set(candidates) or revision not in candidates or candidates[revision]["sha256"] != checksum
            or not candidates[revision]["metadata"]["main_provision"]["structural_units"]):
        raise ValueError(f"The official date response is not the populated listed candidate: {law} {day}")
    return {"law": law, "asof": day.isoformat(), "url": url, "sha256": checksum, "revision": revision,
            "latest_dated_candidates": ranked, "status": "official-asof-populated-candidate"}


def prior_evidence(evidence_dir, candidates, direct):
    previous_tax = (evidence_dir / PREVIOUS_TAX).read_bytes()
    earlier_tax = json.loads(previous_tax)["empty_main_revisions"]
    states = {row["revision"]: row for row in earlier_tax["empty_main_candidates"]}
    current = {revision: row for revision, row in candidates[TAX].items()
               if row["physical_shape"]["status"] == "empty-main-and-supplement-xml"}
    if (states.keys() != current.keys()
            or any(states[key]["sha256"] != row["sha256"] or states[key]["metadata"] != row["metadata"]
                   for key, row in current.items())
            or earlier_tax["date_selected_body"]["sha256"] != direct[TAX, "2017-04-01"]["sha256"]):
        raise ValueError("Previously checked Local Tax XML provenance does not replay")
    previous_grant = (evidence_dir / PREVIOUS_GRANT).read_bytes()
    day = direct[GRANT, "2017-06-02"]
    witness, = [row for row in json.loads(previous_grant)["dated_targets"] if row["revision"] == day["revision"]
                and row["date"] == day["asof"]]
    if witness["sha256"] != day["sha256"]:
        raise ValueError("Previously checked Local Allocation Tax XML provenance does not match")
    return {PREVIOUS_TAX: {"sha256": sha256(previous_tax).hexdigest(), "matching_empty_editions": len(states)},
            PREVIOUS_GRANT: {"sha256": sha256(previous_grant).hexdigest(), "matching_date_response_sha256": day["sha256"]}}


def evaluate(root, report_bytes, rejected_bytes, evidence_dir, *, offline):
    rows, pair_count = selection(json.loads(report_bytes))
    references = []
    candidates = {law: {} for law in NUMBERS}
    populated = {}
    histories = {law: catalog(root, law) for law in NUMBERS}
    requested_dates = set()
    for ref in rows:
        law, = ref["law_candidates"]
        requested_dates.add((law, ref["asof"]))
        history = histories[law][0]
        latest = date_candidates(history, date.fromisoformat(ref["asof"]))["latest_dated_candidates"]
        if set(latest) != {target["revision"] for target in ref["targets"]}:
            raise ValueError("A source's historical candidate set differs from the pinned catalogue")
        citation = source_reference(root, ref, NUMBERS[law], offline=offline)
        empty = []
        selected = None
        for target in ref["targets"]:
            revision = target["revision"]
            if revision not in candidates[law]:
                document, view = exact_projection(root, target, law, offline=offline)
                if target["status"] == EMPTY and not target["paths"]:
                    shape = empty_shape(root, document, view)
                elif target["status"] == PRESENT and document["metadata"]["main_provision"]["structural_units"]:
                    shape = {"status": "populated-exact-revision-xml"}
                    populated[revision] = view
                else:
                    raise ValueError(f"Unrecognized exact XML disposition: {revision}")
                candidates[law][revision] = {**document, "physical_shape": shape}
            document = candidates[law][revision]
            if document["sha256"] != target["source_sha256"]:
                raise ValueError("A candidate revision has inconsistent source hashes")
            if document["physical_shape"]["status"] == "empty-main-and-supplement-xml":
                if target["status"] != EMPTY or target["paths"]:
                    raise ValueError("An empty XML candidate cannot certify the address")
                empty.append(revision)
            else:
                witness = unique_address(populated[revision], ref["address"])
                if selected or target["status"] != PRESENT or target["paths"] != [witness["path"]]:
                    raise ValueError("The populated exact candidate does not reproduce its target witness")
                selected = {"revision": revision, "sha256": document["sha256"], "witness": witness}
        if not selected or not empty:
            raise ValueError("Each citation must retain its empty exact candidate and populated alternative")
        references.append({"law": law, "asof": ref["asof"], "citation": citation,
                           "empty_exact_revisions": empty, "populated_exact_candidate": selected,
                           "legal_applicability": "unverified"})

    rejection = rejected_observation(rejected_bytes)
    retried = TAX, REJECTED_DAY
    if requested_dates != {(TAX, "2017-04-01"), (GRANT, "2017-06-02"), retried}:
        raise ValueError("The fixed publication-date observation set differs")
    direct = {}
    for law, day in sorted(requested_dates):
        direct[law, day] = observed_date(root, date.fromisoformat(day), law, candidates[law], histories[law][0], offline=offline)
    gap = date.fromisoformat(REJECTED_DAY)
    neighbors = [observed_date(root, neighbor, TAX, candidates[TAX], histories[TAX][0], offline=offline)
                 for neighbor in (gap - timedelta(days=1), gap + timedelta(days=1))]
    if len({(row["revision"], row["sha256"]) for row in [direct[retried], *neighbors]}) != 1:
        raise ValueError("The recovered date and neighboring-day official XML bodies differ")
    if any(neighbors[0]["asof"] < (event.get("amendment_enforcement_date") or "") < neighbors[1]["asof"]
           for event in histories[TAX][0]):
        raise ValueError("A catalogue event intervenes between the matching neighboring observations")
    rejection["neighboring_date_responses"] = neighbors
    rejection["no_intervening_catalogued_enforcement_date"] = True
    rejection["subsequent_same_date_xml_response"] = direct[retried]
    outcomes, pairs = Counter(), Counter()
    for result in references:
        key = result["law"], result["asof"]
        alternative = result["populated_exact_candidate"]
        day = direct[key]
        tag = "empty-exact-xml-official-same-date-address-present"
        if day["revision"] != alternative["revision"] or day["sha256"] != alternative["sha256"]:
            raise ValueError("Date observations do not corroborate the populated body")
        result["disposition"] = tag
        outcomes[tag] += 1
        pairs[tag] += len(result["empty_exact_revisions"])
    return {"historical_source_report_sha256": sha256(report_bytes).hexdigest(),
            "source_occurrences": len(references), "candidate_pairs": pair_count,
            "distinct_empty_exact_bodies": sum(row["physical_shape"]["status"] == "empty-main-and-supplement-xml"
                                              for values in candidates.values() for row in values.values()),
            "distinct_populated_exact_bodies": len(populated), "citation_dispositions": dict(outcomes),
            "candidate_pair_dispositions": dict(pairs),
            "catalogue_sha256": {law: value[1] for law, value in histories.items()},
            "exact_xmls": [row for values in candidates.values() for row in values.values()],
            "same_date_xml_observations": list(direct.values()), "earlier_same_date_rejected_response": rejection,
            "reused_primary_provenance": prior_evidence(evidence_dir, candidates, direct), "references": references,
            "legal_applicability": "unverified",
            "limitations": ["An empty exact XML response does not establish that the text is absent from the operative law.",
                            "The first recorded May 17 request returned HTML; the later official response corroborates the target.",
                            "An available and addressed XML response does not decide legal applicability."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--crossrefs", type=Path, default=DEFAULT_SCAN)
    parser.add_argument("--rejected", type=Path, default=DEFAULT_FAILURE)
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.output.resolve() in {args.crossrefs.resolve(), args.rejected.resolve()}:
        parser.error("The source and generated evidence require separate paths")
    report = evaluate(args.data, args.crossrefs.read_bytes(), args.rejected.read_bytes(), args.evidence, offline=args.offline)
    output = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("The empty-main publication audit differs from retained evidence")
    else:
        write_atomic(args.output, output)
    print(report["source_occurrences"], "source citations,", report["candidate_pairs"],
          "empty exact XML pairs,", len(report["same_date_xml_observations"]), "verified date selections", flush=True)


if __name__ == "__main__":
    main()
