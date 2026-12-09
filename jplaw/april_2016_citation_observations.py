"""Keep dated display observations separate from enforceable 2016 law."""
import argparse
from datetime import timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

from .audit import independent
from .dated_enactment import xml_record
from .december_2014_historical_cohort import select_units
from .enactments import cohort
from .foreign_measurement_fee import BUDGET_ORDER, DAY, SOURCES
from .history_target_refresh import verify_source_spans
from .legacy_egov import capture_time, captures
from .legacy_location import project
from .may_2015_historical_cohort import compared
from .numbered_article import ARTICLE_PATH, archive_article, xml_article
from .source import json_bytes, write_atomic


SHIP_RULE = "338M50000800041"
BUDGET_AMENDING_EDITION = {"revision": "428CO0000000043_20160401_000000000000000",
                           "sha256": "9361041282418ca506ed0ebfce8748c55b60f5aa87797fae3c8d375de2babb33"}
SPECS = {
    BUDGET_ORDER: {
        "address": ["114", "", ""],
        "path": "/htmldata/S22/S22CO165.html",
        "captures": [
            {"timestamp": "20160311005723", "sha256": "73c8d2549c6e2563167c546d90322eecc7a4aff12f34a03737bddd0252814729"},
            {"timestamp": "20160420082719", "sha256": "68a2b565f822075bccb3e60a63c49787606f0927ebc7cd1642f88ba1017669b8"},
        ],
        "comparison": {"revision": "322IO0000000165_20170401_429CO0000000040",
                       "sha256": "de80d6f6726939806aef7876cdbe01c04f401e593f490555ede8b69e0c33006b"},
        "relevant_ndl_ids": ["0000133634", "0000137991"],
        "added_addresses": [],
        "unverified": ["complete original amendments and their effect on the target article and date",
                       "meaning and completeness of uncommenced amendment notices in the surviving display"],
    },
    SHIP_RULE: {
        "address": ["2", "2", ""],
        "path": "/htmldata/S38/S38F03901000041.html",
        "captures": [
            {"timestamp": stamp, "sha256": "b164a5ab4c64b9dbb95c953407fb46d86a4c220a6f8c2b1fb0cb16fb1edffc3d"}
            for stamp in ("20160310215517", "20160403150903")
        ],
        "comparison": {"revision": "338M50000800041_20170101_428M60000800084",
                       "sha256": "5e99a2d9afff2b72ffc402d1d19f69c311f5293f2b83ced1cbd83a99232e9c58"},
        "relevant_ndl_ids": ["0000137575", "0000140979"],
        "added_addresses": [("2", "7")],
        "unverified": ["complete original amending ordinances and their provision-specific commencement",
                       "legal applicability of the citation's explicit item 5 exclusion to an individual vessel"],
    },
}
JST = timezone(timedelta(hours=9))


def budget_amendment_excerpt(root, *, offline):
    raw, source = xml_record(root, BUDGET_AMENDING_EDITION, offline=offline)
    _, nodes, _ = independent(raw)
    articles = [{"number": value[1], "path": path} for path, value in nodes.items()
                if value[0] == "Article" and not any(value[2:]) and ARTICLE_PATH.fullmatch(path)]
    if [article["number"] for article in articles] != ["35", "36", "37", "38", "39"]:
        raise ValueError("The e-Gov excerpt of Cabinet Order 43 does not match recorded scope")
    return {"source": source, "main_articles": articles, "catalogue_amending_article": "4",
            "amending_article_present_in_excerpt": False}


def observations(root, index, *, offline):
    report = {"date": DAY, "citation_date_text": "unverified", "legal_applicability": "unverified", "laws": []}
    report["citing_sources"] = [
        xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)[1]
        for revision, checksum in SOURCES.items()
    ]
    for law, spec in SPECS.items():
        rows = [(authority, citation) for target, authority, citation in cohort(index) if target == law
                and citation["asof"] == DAY and citation["revision"] in SOURCES]
        if (len(rows) != len(SOURCES) or {r["revision"]: r["source_sha256"] for _, r in rows} != SOURCES
                or any(c["address"] != spec["address"] for _, c in rows)):
            raise ValueError("The expected April 2016 citation addresses differ")
        authority = rows[0][0]
        citations = [c for _, c in rows]
        verify_source_spans(root, citations, explicit_addresses=True)
        events = [e for e in authority["events"] if e["related_ndl_id"] in spec["relevant_ndl_ids"]]
        if sorted(e["related_ndl_id"] for e in events) != spec["relevant_ndl_ids"]:
            raise ValueError("The cited law's catalogue events differ")
        window = {"from": "20160301", "through": "20160426", "captures": spec["captures"]}
        before, after = [
            {"source": source, "day_jst": capture_time(source["timestamp"]).astimezone(JST).date().isoformat(),
             "display": project(raw, authority, spec["address"], inline_subitems=True)}
            for raw, source in captures(root, spec["path"], window, offline=offline)
        ]
        article = spec["address"][0]
        sides = [archive_article(view["display"], article) for view in (before, after)]
        if not before["day_jst"] < DAY < after["day_jst"] or compared(*sides):
            raise ValueError("The archived article displays must agree and bracket the citation date")
        raw, source = xml_record(root, spec["comparison"], offline=offline)
        later = select_units(xml_article(raw, article), {"address": spec["address"]})
        changes = compared(sides[1], later)
        if ([(d["address"], d["left"]) for d in changes] != [(a, None) for a in spec["added_addresses"]]
                or source["date"] <= after["day_jst"]):
            raise ValueError("The independent later XML differs beyond the reviewed observations")
        report["laws"].append({"law": law, "authority": authority["title"], "citations": citations,
                               "before": before, "after": after, "catalogue_events": events,
                               "comparison": {"source": source, "units": later, "differences": changes},
                               "agreed_display_units": len(sides[0]), "unverified": spec["unverified"]})
    report["budget_amendment_excerpt"] = budget_amendment_excerpt(root, offline=offline)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ndl-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    index = args.ndl_report.read_bytes()
    report = observations(args.data, json.loads(index), offline=args.offline)
    report["ndl_report_sha256"] = sha256(index).hexdigest()
    raw = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("The archived April 2016 display observations differ from replay")
    else:
        write_atomic(args.output, raw)
    print(sum(len(row["citations"]) for row in report["laws"]), "verified source citations with display evidence")


if __name__ == "__main__":
    main()
