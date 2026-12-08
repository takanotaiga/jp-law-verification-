"""Reconcile the NDL amendment catalogue with the comparator's supplementary provisions."""
import argparse
from calendar import monthrange
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .audit import independent
from .cite import ERA, NUM, number
from .dated_enactment import xml_record
from .enactments import cohort
from .ndl_history import announcement_date, law_number_key, lookup
from .source import json_bytes, write_atomic


LEGAL_DATE = rf"{ERA}(?:元|{NUM})年{NUM}月{NUM}日"
DATE_RULE = re.compile(rf"この法律(?:（[^）]*）)?は、({LEGAL_DATE})から施行する。")
DATE_IN_REFERENCE = re.compile(rf"この法律は、.+の施行の日（({LEGAL_DATE})）から施行する。")
DEADLINE = re.compile(
    rf"この法律(?:の)?(?:は、|施行(?:の)?期日は、)公布の日から(?:起算して)?"
    rf"(?P<count>{NUM})(?P<unit>年|[か箇個]?月|日)(?:(?P<months>{NUM})[か箇個]?月)?"
    r"を(?:超|こ)えない(?:期間|範囲)内において、?政令で定める(?:日(?:（以下「[^」]+」という。）)?から施行する|)。"
)
PUBLISHED = {"この法律は、公布の日から施行する。", "本法ハ公布ノ日ヨリ之ヲ施行ス"}


class PrepublicationCommencement(ValueError):
    """A stated date precedes promulgation and needs clause-level review."""

    def __init__(self, statement, stated_date):
        super().__init__(f"Invalid commencement ordering: {statement}")
        self.stated_date = stated_date


def add_months(origin, delta):
    year, month = divmod(origin.year * 12 + origin.month - 1 + delta, 12)
    return date(year, month + 1, min(origin.day, monthrange(year, month + 1)[1]))


def general_date(statement, publication_day):
    """Interpret only the date language in a single general clause."""
    if publication_day is None:
        return None
    issued = date.fromisoformat(publication_day)
    clause, _, _ = statement.partition("ただし、")
    direct = DATE_RULE.fullmatch(clause)
    by_reference = DATE_IN_REFERENCE.fullmatch(clause)
    months, days = 0, 0
    if direct or by_reference:
        actual = announcement_date((direct or by_reference)[1])
        if actual is None:
            raise ValueError(f"Invalid commencement ordering: {statement}")
        if actual < publication_day:
            raise PrepublicationCommencement(statement, actual)
        return {"kind": "fixed-by-reference" if by_reference else "fixed",
                "earliest": actual, "latest": actual}
    if clause in PUBLISHED:
        return {"kind": "on-publication", "earliest": publication_day, "latest": publication_day}
    match = DEADLINE.fullmatch(clause)
    if match is None:
        return None
    count = int(number(match["count"]))
    if match["months"] and match["unit"] != "年":
        raise ValueError("Compound commencement deadlines require years before months")
    if match["unit"] == "日":
        days = count
    else:
        months = count * (12 if match["unit"] == "年" else 1)
        if match["months"]:
            months += int(number(match["months"]))
    example = add_months(issued, months) + timedelta(days=days)
    return {"kind": "statutory-deadline", "earliest": publication_day, "latest": example.isoformat()}


def xml_supplements(raw):
    _, nodes, sentences = independent(raw)
    root = ET.fromstring(raw)
    main, = root.findall(".//Law/LawBody")
    supplements = {}
    for index, element in enumerate(main.findall("SupplProvision"), 1):
        num = element.get("AmendLawNum")
        if not num:
            continue
        key = law_number_key(num)
        if key in supplements:
            raise ValueError(f"Duplicate normalized supplementary law number: {key}")
        path = f"/Law[1]/LawBody[1]/SupplProvision[{index}]"
        if nodes.get(path) != ("SupplProvision", "", 0, 0, 0):
            raise ValueError(f"Unexpected supplementary node: {path}")
        lead = re.compile(fr"{re.escape(path)}(?:/Article\[1\])?/Paragraph\[1\]/ParagraphSentence\[1\]/Sentence\[\d+\]")
        lines = [{"path": p, "text": text} for p, text in sentences.items() if lead.fullmatch(p)]
        supplements[key] = {"law_number": num, "path": path, "extract": element.get("Extract") == "true",
                            "dated_label": announcement_date(num), "opening_sentences": lines}
    return supplements


def reconcile(catalogue, supplements, cutoff):
    events = {}
    unknown = []
    for event in catalogue["events"]:
        day = event["promulgated"]
        if day is None:
            unknown.append(event)
        elif day <= cutoff:
            key = law_number_key(event["announcement"])
            if key in events:
                raise ValueError(f"Duplicate normalized NDL amendment law number: {key}")
            events[key] = event

    records = []
    for key in sorted(events.keys() | supplements.keys()):
        event, supplement = events.get(key), supplements.get(key)
        days = [d for d in (event["promulgated"] if event else None,
                            supplement["dated_label"] if supplement else None) if d]
        if not days:
            raise ValueError(f"Unidentifiable amendment time: {key}")
        if not event and min(days) > cutoff:
            status = "egov-only-after-cutoff"
        else:
            status = "both" if event and supplement else "ndl-only" if event else "egov-only"
        rule, observation = None, None
        if supplement and supplement["opening_sentences"] and len(set(days)) == 1:
            supplemental_lead = supplement["opening_sentences"][0]
            try:
                rule = general_date(supplemental_lead["text"], days[0])
            except PrepublicationCommencement as error:
                observation = {"kind": "stated-commencement-precedes-promulgation", "stated_date": error.stated_date,
                               "promulgated": days[0], "clause": supplemental_lead, "legal_effect": "unverified"}
        record = {
            "law_number": key, "earliest_label": min(days), "inventory_status": status,
            "labels_disagree": len(set(days)) > 1, "ndl_event": event, "egov_supplement": supplement,
            "general_rule": rule, "clause_applicability": "unverified",
        }
        if observation:
            record["commencement_observation"] = observation
        records.append(record)
    return sorted(records, key=lambda row: (row["earliest_label"], row["law_number"])), unknown


def audit(root, ndl, spec, *, offline):
    law = spec["comparison"]["revision"].split("_", 1)[0]
    catalogues = [catalogue for identifier, catalogue, _ in cohort(ndl) if identifier == law]
    if not catalogues or any(c != catalogues[0] for c in catalogues):
        raise ValueError(f"No single cited NDL law for {law}")
    catalogue = catalogues[0]
    current = lookup(root, law_number_key(catalogue["announcement"]), offline=offline)
    if [row for row in current["matches"] if row["ndl_id"] == catalogue["ndl_id"]] != [catalogue]:
        raise ValueError("Archived NDL inventory differs from the cited legal catalogue")
    raw, comparator = xml_record(root, spec["comparison"], offline=offline)
    if law_number_key(comparator["law_number"]) != law_number_key(catalogue["announcement"]):
        raise ValueError("Comparator law number differs from the NDL inventory")
    rows, unknown = reconcile(catalogue, xml_supplements(raw), comparator["date"])
    return {"law": law, "comparator": comparator, "ndl_index": catalogue["sources"], "records": rows,
            "undated_ndl_events": unknown, "counts": dict(Counter(r["inventory_status"] for r in rows)),
            "clause_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("review", "ndl-report", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    reviewed = args.review.read_bytes()
    ndl = args.ndl_report.read_bytes()
    result = audit(args.data, json.loads(ndl), json.loads(reviewed), offline=args.offline)
    result["inputs"] = {"review_sha256": sha256(reviewed).hexdigest(), "ndl_report_sha256": sha256(ndl).hexdigest()}
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Amendment inventory differs")
    else:
        write_atomic(args.output, raw)
    print(result["counts"], len(result["undated_ndl_events"]), "undated NDL records")


if __name__ == "__main__":
    main()
