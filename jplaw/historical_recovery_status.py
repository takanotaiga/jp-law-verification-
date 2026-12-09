"""Reconcile the pinned historical citation cohort with replayed recovery evidence."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .april_2016_citation_observations import DAY as APRIL_2016, SPECS as APRIL_2016_DISPLAYS
from .enactments import cohort
from .local_government_history import LAW as LOCAL_GOVERNMENT
from .source import json_bytes, write_atomic


RECOVERIES = {
    "postal-replay": "article-slice-reconstructed-from-reviewed-enactments",
    "trust-and-corporations-replay": "article-slice-reconstructed",
    "real-property-replay": "article-slice-reconstructed",
    "civil-rehabilitation-replay": "paragraph-slice-reconstructed",
    "secured-bonds-comparison": "article-reconstructed-under-reviewed-inventory",
    "company-act-replay": "article-text-stable-under-reviewed-inventory",
    "digital-procedures-replay": "article-text-stable-under-reviewed-inventory",
    "railway-replay": "unit-reconstructed-from-reviewed-dated-amendments",
    "civil-modernization-replay": "whole-article-reconstructed-from-reviewed-replacement",
    "civil-preservation-html-replay": "whole-article-reconstructed-from-dated-legacy-bracket",
    "administrative-organization-html-stability": "whole-article-stable-under-reviewed-legacy-bracket",
    "penal-provision-replay": "whole-article-reconstructed-from-treaty-linked-enactments",
    "penal-article-two-stability": "whole-article-stable-under-reviewed-numbered-amendments",
    "trademark-commencement-stability": "whole-article-stable-under-reviewed-phased-commencement",
    "civil-execution-deposit-replay": "paragraph-reconstructed-under-reviewed-dated-deposit-amendment",
    "civil-execution-registration-stability": "whole-article-stable-under-reviewed-registration-amendments",
    "may-2015-cohort": "whole-article-stable-under-reviewed-may-2015-amendments",
    "december-2014-cohort": "numbered-text-stable-under-reviewed-december-2014-amendments",
    "october-2012-cohort": "numbered-text-stable-under-reviewed-october-2012-amendments",
    "factory-jurisdiction-stability": "numbered-jurisdiction-text-stable-under-reviewed-2011-amendments",
    "consumption-customs-stability": "numbered-import-declaration-stable-under-reviewed-2009-amendments",
    "bond-transfer-replay": "numbered-bond-deposit-reconstructed-from-phased-renumbering",
}
LOCAL_ARCHIVE = "local-government-history.json"
LOCAL_TRANSITIONS = "local-government-transition.json"
LOCAL_COMMENCEMENT = "local-government-commencement.json"
LOCAL_DEFINITION = "local-government-definition.json"
LOCAL_ARCHIVED_TEXT = "local-government-archived-text.json"
LEGACY_COMPARISONS = "legacy-citation-comparison.json"
SHARED_LEGACY_COMMENCEMENT = "shared-legacy-commencement.json"
APRIL_DISPLAY_OBSERVATIONS = "historical-april-2016-citation-observations.json"


def citation_key(law, citation):
    return law, citation["revision"], citation["path"], tuple(citation["span"])


def reconcile(directory):
    inputs = {}

    def read(filename):
        raw = (directory / filename).read_bytes()
        inputs[filename] = sha256(raw).hexdigest()
        return json.loads(raw)

    ndl = read("historical-ndl-index-gaps.json")
    references = {}
    for law, authority, citation in cohort(ndl):
        key = citation_key(law, citation)
        if key in references:
            raise ValueError(f"Duplicate historical citation cohort member: {key}")
        references[key] = {"law": law, "title": authority["title"], "citation": citation,
                           "text_status": "unverified", "legal_applicability": "unverified"}
    for name, accepted in RECOVERIES.items():
        filename = f"historical-{name}.json"
        report = read(filename)
        if report["legal_applicability"] != "unverified":
            raise ValueError(f"Unexpected applicability claim in {filename}")
        for body in report.get("laws", [report]):
            for result in body.get("results", [body]):
                citation = result["citation"]
                key = citation_key(body["law"], citation)
                target = references.get(key)
                if (target is None or citation != target["citation"] or result["status"] != accepted or
                        target["text_status"] != "unverified"):
                    raise ValueError(f"Unmatched, duplicated or unqualified recovery in {filename}: {key}")
                target["text_status"] = accepted
                target["evidence"] = filename
    archive = read(LOCAL_ARCHIVE)
    if (archive["law"] != LOCAL_GOVERNMENT or archive["citation_date_text_recovery"] != "unverified"
            or archive["legal_applicability"] != "unverified"):
        raise ValueError("Unexpected applicability or text recovery claim in the Local Autonomy Act archive")
    observed = {citation_key(LOCAL_GOVERNMENT, citation): citation for citation in archive["citations"]}
    expected = {key: row["citation"] for key, row in references.items() if row["law"] == LOCAL_GOVERNMENT}
    if observed != expected or len(observed) != len(archive["citations"]):
        raise ValueError("Unmatched or duplicated Local Autonomy Act archive citation")
    for key in observed:
        references[key]["supporting_evidence"] = LOCAL_ARCHIVE
    transitions = read(LOCAL_TRANSITIONS)
    item_evidence = transitions["selected_deferred_amendment"]
    relevant = [key for key, ref in observed.items() if ref["address"] == ["252_19", "1", ""]]
    if (transitions["law"] != LOCAL_GOVERNMENT or transitions["legal_applicability"] != "unverified"
            or transitions["remaining_coverage"]["whole_citation_date_text_recovery"] != "unverified"
            or item_evidence["citations"] != sorted(observed[key]["asof"] for key in relevant)):
        raise ValueError("Local Autonomy Act transition data differs from the unresolved citation scope")
    for key in relevant:
        references[key]["supplementary_transition_evidence"] = LOCAL_TRANSITIONS
    commencement = read(LOCAL_COMMENCEMENT)
    if (commencement["law"] != LOCAL_GOVERNMENT or commencement["legal_applicability"] != "unverified"
            or commencement["whole_citation_date_text_recovery"] != "unverified"
            or commencement["citation_dates"] != sorted({ref["asof"] for ref in observed.values()})):
        raise ValueError("Local Autonomy Act commencement data differs from the unresolved citation scope")
    for key in observed:
        references[key]["commencement_evidence"] = LOCAL_COMMENCEMENT
    definition = read(LOCAL_DEFINITION)
    definition_citation = definition["citation"]
    key = citation_key(LOCAL_GOVERNMENT, definition_citation)
    if (definition["law"] != LOCAL_GOVERNMENT or definition["provision"] != ["2", "9", "1"]
            or observed.get(key) != definition_citation or definition_citation["address"] != definition["provision"]
            or not {"citation-date-text", "legal-applicability"} <= set(definition["unverified"])):
        raise ValueError("Local Autonomy Act definition audit differs from the unresolved citation")
    references[key]["definition_amendment_evidence"] = LOCAL_DEFINITION
    historical_displays = read(LOCAL_ARCHIVED_TEXT)
    capture_comparisons = {}
    for comparison in historical_displays["comparisons"]:
        key = citation_key(LOCAL_GOVERNMENT, comparison["citation"])
        if (key in capture_comparisons or observed.get(key) != comparison["citation"]
                or comparison["date_text_status"] != "unverified" or comparison["legal_applicability"] != "unverified"):
            raise ValueError("Unexpected archived Local Autonomy Act comparison")
        capture_comparisons[key] = comparison
    if historical_displays["law"] != LOCAL_GOVERNMENT or capture_comparisons.keys() != observed.keys():
        raise ValueError("Incomplete archival comparison of the Local Autonomy Act citations")
    for key in capture_comparisons:
        references[key]["archived_display_evidence"] = LOCAL_ARCHIVED_TEXT
    legacy = read(LEGACY_COMPARISONS)
    targets = {}
    for comparison in legacy["comparisons"]:
        cite = comparison["citation"]
        key = citation_key(comparison["law"], cite)
        record = references.get(key)
        if (not record or record["citation"] != cite or key in targets or comparison["law"] == LOCAL_GOVERNMENT
                or comparison["citation_date_text"] != "unverified" or comparison["legal_applicability"] != "unverified"):
            raise ValueError("Unmatched or duplicated legacy e-Gov citation comparison")
        targets[key] = record
    legacy_recoveries = {RECOVERIES[name] for name in ("civil-preservation-html-replay",
                                                     "administrative-organization-html-stability",
                                                     "penal-provision-replay",
                                                     "penal-article-two-stability",
                                                     "trademark-commencement-stability",
                                                     "civil-execution-deposit-replay",
                                                     "civil-execution-registration-stability",
                                                     "december-2014-cohort",
                                                     "october-2012-cohort",
                                                     "factory-jurisdiction-stability",
                                                     "consumption-customs-stability",
                                                     "bond-transfer-replay",
                                                     "may-2015-cohort")}
    eligible = {key for key, row in references.items() if row["law"][3:5] == "AC" and row["law"] != LOCAL_GOVERNMENT
                and row["text_status"] in {"unverified", *legacy_recoveries}}
    if targets.keys() != eligible:
        raise ValueError("The legacy HTML comparison does not cover the eligible historical citations")
    for row in targets.values():
        row["legacy_egov_evidence"] = LEGACY_COMPARISONS
    shared = read(SHARED_LEGACY_COMMENCEMENT)
    if shared["inputs"]["captures"] != inputs[LEGACY_COMPARISONS]:
        raise ValueError("The shared commencement review references a different archival comparison")
    seen = set()
    for edge in shared["comparisons"]:
        citation = edge["citation"]
        key = citation_key(edge["law"], citation)
        binding = (key, edge["amendment"])
        target = targets.get(key)
        if (target is None or binding in seen or target["citation"] != citation
                or edge["citation_date_text"] != "unverified" or edge["legal_applicability"] != "unverified"):
            raise ValueError("Unmatched or duplicated shared legacy commencement review")
        seen.add(binding)
        target["legacy_commencement_evidence"] = SHARED_LEGACY_COMMENCEMENT
    filename = "historical-may-2015-cohort.json"
    may = read(filename)
    month_keys = set()
    recovered = RECOVERIES["may-2015-cohort"]
    for item in may["cases"]:
        key = citation_key(item["law"], item["citation"])
        reference = targets.get(key)
        if (key in month_keys or reference is None or reference["citation"] != item["citation"] or
                item["status"] not in {"unverified", recovered} or bool(item["unresolved"]) != (item["status"] == "unverified") or
                (item["status"] == recovered and reference["text_status"] != recovered) or
                item["legal_applicability"] != "unverified"):
            raise ValueError("The May 2015 cohort status differs from the recovery evidence")
        month_keys.add(key)
        reference["may_2015_cohort_evidence"] = filename
    if month_keys != {key for key, target in targets.items() if target["citation"]["asof"] == may["day"]}:
        raise ValueError("The May 2015 audit does not cover the eligible historical comparisons")
    filename = "historical-december-2014-cohort.json"
    december = read(filename)
    day = december["day"]
    recovered = RECOVERIES["december-2014-cohort"]
    cases = {citation_key(item["law"], item["citation"]): item for item in december["cases"]}
    if len(cases) != len(december["cases"]) or any(key not in targets for key in cases):
        raise ValueError("The December 2014 audit contains an ineligible or duplicate citation")
    previous = {row["law"] for key, row in references.items() if row["citation"]["asof"] == day and key not in cases
                and row["text_status"] not in {"unverified", recovered}}
    day_keys = {key for key, row in references.items() if row["citation"]["asof"] == day and row["law"] not in previous}
    if (day != "2014-12-01" or previous != set(december["previous_recoveries"]) or cases.keys() != day_keys):
        raise ValueError("The December 2014 audit does not account for all historical citations on its date")
    for key, item in cases.items():
        record = references[key]
        if (record["citation"] != item["citation"] or item["status"] not in {recovered, "unverified"}
                or item["status"] != record["text_status"] or bool(item["unresolved"]) != (item["status"] == "unverified")
                or item["legal_applicability"] != "unverified"):
            raise ValueError("The December 2014 cohort status differs from the recovery evidence")
        record["december_2014_cohort_evidence"] = filename
    filename = "historical-october-2012-cohort.json"
    october = read(filename)
    day = october["day"]
    recovered = RECOVERIES["october-2012-cohort"]
    came_before = {citation_key(citation["law_candidates"][0], citation) for citation in october["previous_citations"]}
    current = {citation_key(item["law"], item["citation"]): item for item in october["cases"]}
    expected = {key for key, row in references.items() if row["citation"]["asof"] == day}
    if (day != "2012-10-01" or len(current) != len(october["cases"]) or len(came_before) != len(october["previous_citations"])
            or came_before & current.keys() or came_before | current.keys() != expected or current.keys() - targets.keys()
            or any(references[key]["text_status"] in {"unverified", recovered} for key in came_before)):
        raise ValueError("The October 2012 audit does not account for all its source citations")
    for key, item in current.items():
        record = references[key]
        if (record["citation"] != item["citation"] or item["status"] not in {recovered, "unverified"}
                or item["status"] != record["text_status"] or bool(item["unresolved"]) != (item["status"] == "unverified")
                or item["legal_applicability"] != "unverified"):
            raise ValueError("The October 2012 cohort status differs from the recovery evidence")
        record["october_2012_cohort_evidence"] = filename
    april = read(APRIL_DISPLAY_OBSERVATIONS)
    if (april["date"] != APRIL_2016 or april["ndl_report_sha256"] != inputs["historical-ndl-index-gaps.json"]
            or april["citation_date_text"] != "unverified" or april["legal_applicability"] != "unverified"):
        raise ValueError("Unexpected status or source for April 2016 observations")
    observed_keys = set()
    for law in april["laws"]:
        for citation in law["citations"]:
            key = citation_key(law["law"], citation)
            record = references.get(key)
            if (key in observed_keys or not record or record["citation"] != citation or
                    record["text_status"] != "unverified" or "supporting_evidence" in record):
                raise ValueError("Unmatched or duplicated April 2016 observation")
            observed_keys.add(key)
            record["supporting_evidence"] = APRIL_DISPLAY_OBSERVATIONS
    expected = {key for key, row in references.items()
                if row["law"] in APRIL_2016_DISPLAYS and row["citation"]["asof"] == APRIL_2016}
    if observed_keys != expected:
        raise ValueError("April 2016 observations do not account for the expected citations")
    records = [references[key] for key in sorted(references)]
    pending = [row for row in records if row["text_status"] == "unverified"]
    return {"inputs": inputs, "cohort_count": len(records), "reconstructed": len(records) - len(pending),
            "unverified": len(pending), "unverified_by_law": dict(Counter(row["law"] for row in pending)),
            "unverified_with_supporting_evidence": sum("supporting_evidence" in row for row in pending),
            "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=Path("evidence"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    status = reconcile(args.evidence_dir)
    raw = json_bytes(status)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Historical recovery status differs")
    else:
        write_atomic(args.output, raw)
    print(f"{status['reconstructed']} recovered / {status['cohort_count']}; {status['unverified']} unverified")


if __name__ == "__main__":
    main()
