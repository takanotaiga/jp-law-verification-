"""Recheck the Lottery Act's exact historical citation to original supplemental Article 32."""
import argparse
from datetime import date
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from .asof_probe import read_asof_body
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_source_absence_audit import exact_body, projection, sha, source_reference, unique_address
from .source import json_bytes, write_atomic


SOURCE = "323AC0000000144"
TARGET = "323AC0000000109"
MINISTRY = "363M50000008004"
SCAN_SHA = "d9b62da9bac69344154a4dc7084277e348da24fd80a2694d91befa2cfa11e7ec"
DAYS = ("2017-06-01", "2017-06-02", "2017-06-03", "2018-04-01", "2020-04-01", "2026-12-08")
EVENT = "2017-06-02"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
PUBLICATIONS = {
    "1948-finance": ("houritsu/00219480707109", "59f697b6884471a9e3c64fb06beed86462bb614ea8446aee37570d141dc4bb1c",
                     ("DA00138", "DA00140", "DA00142")),
    "1948-lottery": ("houritsu/00219480712144", "b014efb193090fc95182e4508e8bf686fb1fd87e3c8738781a505955410ae554",
                      ("CA00009",)),
    "2017-finance-amendment": ("housei/19320170331003", "b7290b01f377bf72722e2ff6dad76bcfb703d60b462ff2cd3dcf4de8708cd81f",
                               ("CA00048", "CA00049", "DA00057")),
    "2017-lottery-amendment": ("housei/19320170602045", "4895cef8bb4280d64382ce552bc651870b54037ce63b94305afe71c1b6feb5f9",
                               ("CA00604", "CA00605", "DA01538")),
    "2018-finance-amendment": ("housei/18920150529031", "4dbcc64df8f11a4c4515309cdc89072551aa93ff2856df3c0080ecf7ce7cb73a",
                               ("DA00660", "DA00853", "DA00854", "DA00855")),
}
ART32 = ("32", "", "")
LOTTERY_QUOTE = "地方財政法（昭和二十三年法律第百九号）第三十二条の規定により"
CITY = "戦災による財政上の特別の必要を勘案して総務大臣が指定する市"
PROJECT = "公共事業その他公益の増進を目的とする事業で地方行政の運営上緊急に推進する必要があるものとして総務省令で定める事業"
ORDINANCE_ROUTE = "/Law[1]/LawBody[1]/MainProvision[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"


def numbered_supplement(raw, view):
    nodes, texts = view
    body = ET.fromstring(raw).find("law_full_text/Law/LawBody")
    supplements = body.findall("SupplProvision")
    if (not supplements or "AmendLawNum" in supplements[0].attrib
            or "".join(supplements[0].findtext("SupplProvisionLabel", "").split()) != "附則"
            or supplements[0].findtext("Article/ArticleTitle") != "第三十一条"
            or address_paths(nodes, ART32)):
        raise ValueError("The original supplementary numbering, original scope, or main absence has changed")
    candidates = []
    original_matches = []
    for ordinal, block in enumerate(supplements, 1):
        for position, article in enumerate(block.findall("Article"), 1):
            if article.get("Num") != "32":
                continue
            path = f"/Law[1]/LawBody[1]/SupplProvision[{ordinal}]/Article[{position}]"
            matching = nodes[path]
            direct = path + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
            candidates.append({"path": path, "title": article.findtext("ArticleTitle"),
                               "amending_instrument": block.get("AmendLawNum"),
                               "visible_unquoted_live": not any(matching[2:]), "opening": texts.get(direct)})
            if ordinal == 1:
                original_matches.append((article, path, direct))
    if len(original_matches) != 1:
        raise ValueError("Expected a unique Article 32 in the original supplement")
    article, path, direct = original_matches[0]
    paragraph = path + "/Paragraph[1]"
    if (article.findtext("ArticleTitle") != "第三十二条" or nodes[path] != ("Article", "32", 0, 0, 0)
            or nodes[paragraph] != ("Paragraph", "1", 0, 0, 0) or any(nodes[direct][2:])):
        raise ValueError("The numbered original provision is not a live unquoted article and sentence")
    destination = texts[direct]
    for fragment in (CITY, PROJECT, "当分の間", "当せん金付証票法（昭和二十三年法律第百四十四号）の定めるところにより"):
        if fragment not in destination:
            raise ValueError("The original supplemental article does not carry the delegated lottery authority")
    return {"path": path, "title": article.findtext("ArticleTitle"), "opening": destination,
            "original_supplement_attributes": supplements[0].attrib, "other_number_matches": candidates[1:]}


def publications(root, *, offline):
    result = {}
    for label, (suffix, checksum, addresses) in PUBLICATIONS.items():
        doc, receipt = house_document(root, HOUSE + suffix + ".htm", expected=checksum,
                                      offline=offline, expanded_layout=True)
        result[label] = {**receipt, "passages": {a: doc.paragraphs[doc.at(a)][1] for a in addresses}}
    return result


def check_amendments(auth, old, new):
    original = auth["1948-finance"]["passages"]
    start = auth["2017-finance-amendment"]["passages"]
    next_ = auth["2018-finance-amendment"]["passages"]
    lottery = auth["2017-lottery-amendment"]["passages"]
    if ("附" not in original["DA00138"] or "則" not in original["DA00138"]
            or not original["DA00140"].startswith("第三十一条　この法律は、公布の日から")
            or not original["DA00142"].startswith("第三十二条　都道府県は、当分の間")
            or "当せん金附証票法の定めるところにより" not in original["DA00142"]
            or not start["CA00049"].startswith("第三十三条の五の二の見出し及び同条第一項中")
            or "平成二十九年四月一日から施行する" not in start["DA00057"]
            or not next_["DA00854"].startswith("第十条第十六号中")
            or not next_["DA00855"].startswith("第十一条の二ただし書中")
            or "平成三十年四月一日から施行する" not in next_["DA00660"]
            or "民法改正法の施行の日から施行する" not in lottery["DA01538"]):
        raise ValueError("The originally published supplement or surrounding amendments differ")
    instruction = lottery["CA00605"]
    replacements = (("一年間これを行わない", "これを行使することができる時から一年間行使しない"), ("因つて", "よつて"))
    for before, after in replacements:
        if not instruction.startswith("第十二条中") or f"「{before}」を「{after}」に" not in instruction or old.count(before) != 1:
            raise ValueError("The published accompanying lottery amendment must make the reviewed Article 12 edits")
        old = old.replace(before, after, 1)
    if old != new:
        raise ValueError("The published Article 12 change must be visible in the 2020 date-selected body")


def date_record(root, law, day, *, offline):
    raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
    metadata, nodes, texts = projection(raw, revision)
    receipt = {"url": url, "revision": revision, "date": day, "sha256": sha(raw), "metadata": metadata}
    return receipt, (nodes, texts), raw


def run(root, scan_raw, *, offline):
    if sha(scan_raw) != SCAN_SHA:
        raise ValueError("The fourth-priority refresh ledger differs")
    report = json.loads(scan_raw)
    row, = [r for r in report["references"] if any(t["status"] == "address-absent" for t in r["new_nonpresent_targets"])]
    absent, = row["new_nonpresent_targets"]
    if (row["revision"] != f"{SOURCE}_20170602_429AC0000000045" or row["law_candidates"] != [TARGET]
            or row["asof"] != EVENT or tuple(row["address"]) != ART32 or absent["paths"] or absent["status"] != "address-absent"):
        raise ValueError("The reviewed exact new address-absence pair differs")
    citation = source_reference(root, row, "昭和二十三年法律第百九号", offline=offline)
    bad, _ = exact_body(root, absent["revision"], absent["source_sha256"], offline=offline)
    quote = citation["source_text"]
    if any(fragment not in quote for fragment in (LOTTERY_QUOTE + CITY, "同条に規定する" + PROJECT,
                                                  "総務大臣の許可を受けて、当せん金付証票を発売")):
        raise ValueError("The source must cite the numbered lottery article for the same route")

    groups = []
    period = {}
    destination = None
    for day in DAYS:
        host, host_view, _ = date_record(root, SOURCE, day, offline=offline)
        target, target_view, raw = date_record(root, TARGET, day, offline=offline)
        current = unique_address(host_view, ("4", "1", ""))
        if current["direct_sentences"] != [{"path": row["path"], "text": quote}]:
            raise ValueError("The date-selected citation wording or article location changed")
        link = numbered_supplement(raw, target_view)
        destination = destination or link["opening"]
        if link["opening"] != destination:
            raise ValueError("The destination's exact legal wording differs across the tested dates")
        limitation, = unique_address(host_view, ("12", "1", ""))["direct_sentences"]
        period[day] = limitation["text"]
        if day == EVENT and (host["sha256"] != citation["source"]["sha256"] or target["sha256"] != bad["sha256"]):
            raise ValueError("The two date-selected June 2 responses must match the exact candidate bodies byte for byte")
        groups.append({"source": host, "target": target, "numbered_original_supplement": link,
                       "source_article_12": limitation})
    auth = publications(root, offline=offline)
    if any(period[day] != period[DAYS[0]] for day in DAYS[:4]):
        raise ValueError("The Article 12 reform must not be attributed to the 2017 catalogue day")
    check_amendments(auth, period[EVENT], period["2020-04-01"])

    orders = []
    for day in (EVENT, DAYS[-1]):
        minister, view, _ = date_record(root, MINISTRY, day, offline=offline)
        nodes, text = view
        wording = text[ORDINANCE_ROUTE]
        if any(nodes[ORDINANCE_ROUTE][2:]) or not wording.startswith("地方財政法第三十二条に規定する総務省令で定める事業は、"):
            raise ValueError("The date-specific delegated ministry route does not bind the same printed citation")
        orders.append({**minister, "path": ORDINANCE_ROUTE, "opening": wording})
    return {"scan_sha256": SCAN_SHA, "reviewed_pair": {"citation": citation, "target_from_scan": bad},
            "disposition": "present-in-the-live-original-continuously-numbered-supplement",
            "asof_pairs": groups, "publications": auth, "delegated_projects": orders,
            "historical_relationship": "The 1948 publication places printed Article 32 after Article 31 in the original supplementary provisions. The current and historical XML keep Article 32 in that original block. The reviewed amendment instruments do not delete that provision.",
            "legacy_transition": "The checked route uses Article 32 in its relevant legal body. The 2017 edition label does not mark commencement of the lottery Article 12 amendment, whose updated wording appears in the 2020 body.",
            "applicability_limits": ["The report verifies citation identity, edition, scope, and relationship. The ministerial designation of a particular city, qualification of a project, applicable fiscal-year deadline, and permit are unadjudicated.",
                                     "The supplemental Article 32 in a separate amendment block of the 2026 body is a different address."],
            "scope": {"historical_candidate_pairs": 1, "official_date_pairs": len(groups),
                      "legislative_publications": len(auth), "ministry_ordinance_reads": len(orders)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-source-new-revisions-fourth-priority-review/nonpresent.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = run(args.data, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The historical replay differs from the retained original")
    else:
        write_atomic(args.report, raw)
    print(report["disposition"], json.dumps(report["scope"]), flush=True)


if __name__ == "__main__":
    main()
