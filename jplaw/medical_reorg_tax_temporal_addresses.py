"""Replay the expressly temporary citations in the medical reorganization tax rule."""
import argparse
from datetime import date
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from .asof_probe import read_asof_body
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_source_absence_audit import exact_body, projection, sha, source_reference, unique_address
from .ndl_history import get_json
from .source import json_bytes, write_atomic


TAX = "332AC0000000026"
MEDICAL = "401AC0000000064"
ORIGINAL_APPLICATION = "2021-05-28"
RENUMBERING = "2021-10-01"
CITATION_DATES = (ORIGINAL_APPLICATION, "2021-08-20")
DAYS = ("2021-05-27", ORIGINAL_APPLICATION, "2021-08-20", "2021-09-30", RENUMBERING)
SCAN_HASH = "c8aad70444b6a5f22b535bb6c83bd198a302602b9d6cdbcc3fcda5015a7c76f3"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
ACT52 = "地域共生社会の実現のための社会福祉法等の一部を改正する法律"
ACT49 = "良質かつ適切な医療を効率的に提供する体制の確保を推進するための医療法等の一部を改正する法律"
ORDER_NDL_ID = "0000155881"
ORDER_NDL_HASH = "805a3c8e84fe17d3ce744d84c4eb5cac99556bc2afaad3922b3275088a849bef"
LATER_SAME_DAY = {"revision": f"{MEDICAL}_20211001_502AC0000000052",
                  "sha256": "f3c8a200160125cb80b2a0a5544cfbb1aa83c68535a2c12b913f4f8ca25dc3b8"}
SUBSTITUTIONS = (("第十二条の二第一項", "第十一条の二第一項"), ("第十二条の六第一項", "第十一条の六第一項"))
SOURCE_ADDRESS = ("80_3", "1", "")
FOREIGN_SCOPE = "令和三年三月三一日法律第一一号"
PUBLICATIONS = {
    "tax-act-11": ("20420210331011", "6ea167e3c1d243ed880bf2fc4b0fac2bf337a105fed26a968a264709ab262b31",
                   ("CA00774", "CA00776", "DA01378", "DA01596", "DA01598")),
    "medical-act-49": ("20420210528049", "ffe927009b939279ca1c05bf0bca87b0655b9650e6448b9c8ad3c5759eb6c397",
                       ("CA00242", "CA00249", "CA00252", "DA00292", "DA00364", "DA00376", "DA00377")),
    "social-welfare-act-52": ("20120200612052", "98b4c564618420f7ed3b88199c91832e81c35e995ae9130195786f02f4a77a0f",
                              ("CA00308", "DA00375")),
    "health-insurance-act-66": ("20420210611066", "ba92e2eedb2f399649653080fe3ce531b4927506085990395dabf9ac721fe290",
                                ("CA00174", "CA00175", "DA00178")),
}


def publications(root, *, offline):
    out = {}
    for label, (suffix, checksum, anchors) in PUBLICATIONS.items():
        doc, receipt = house_document(root, HOUSE + suffix + ".htm", expected=checksum,
                                      offline=offline, expanded_layout=True)
        out[label] = {**receipt, "promulgation_heading": doc.paragraphs[0][1],
                      "passages": {a: doc.paragraphs[doc.at(a)][1] for a in anchors}}
    return out


def check_publication(auth):
    tax, medical, social, intervening = (auth[key]["passages"] for key in (
        "tax-act-11", "medical-act-49", "social-welfare-act-52", "health-insurance-act-66"))
    start_link = f"{ACT49}（令和三年法律第四十九号）附則第一条第二号に掲げる規定の施行の日"
    end_link = f"{ACT52}（令和二年法律第五十二号）附則第一条第二号に定める日の前日まで"
    expected_transition = (
        f"３　附則第一条第十七号に定める日から{end_link}の間における新租税特別措置法第八十条の三の"
        f"規定の適用については、同条第一項中「{SUBSTITUTIONS[0][0]}」とあるのは「{SUBSTITUTIONS[0][1]}」と、"
        f"「{SUBSTITUTIONS[1][0]}」とあるのは「{SUBSTITUTIONS[1][1]}」とする。"
    )
    if ("第八十条の二の次に次の一条を加える" not in tax["CA00774"]
            or not tax["DA01378"].endswith(start_link)
            or "附則第七十六条第三項の規定" not in tax["DA01378"]
            or not tax["DA01596"].startswith("第七十六条　")
            or tax["DA01598"] != expected_transition
            or f"{start_link}から令和五年三月三十一日までの間に当該再編計画の認定を受けた者に限る" not in tax["CA00776"]
            or not medical["CA00242"].startswith("第十三条　地域における")
            or "第二章の次に次の一章を加える" not in medical["CA00249"]
            or not medical["CA00252"].startswith("第十一条の二　")
            or not medical["DA00292"].startswith("二　第十三条の規定（第四号に掲げる改正規定を除く。）")
            or not medical["DA00292"].endswith("令和三年四月一日又はこの法律の公布の日のいずれか遅い日")
            or auth["medical-act-49"]["promulgation_heading"] != "法律第四十九号（令三・五・二八）"
            or f"第二十五条　{ACT52}の一部を次のように改正する" not in medical["DA00364"]
            or "同条を第十二条の六とする" not in medical["DA00376"]
            or "第十一条の二を第十二条の二とする" not in medical["DA00377"]
            or "第二条及び第七条の規定　公布の日から起算して二年を超えない範囲内において政令で定める日" not in social["DA00375"]
            or not intervening["CA00175"].startswith("第十二条第一項中")):
        raise ValueError("The published source, exact deeming scope or linked commencement differs")
    return expected_transition.split("　", 1)[1]


def day_addresses(day):
    day = date.fromisoformat(day)
    if day < date.fromisoformat(ORIGINAL_APPLICATION):
        return ()
    base = "11" if day < date.fromisoformat(RENUMBERING) else "12"
    return ((f"{base}_2", "1", ""), (f"{base}_6", "1", ""))


def effective_tax_paragraph(printed, day):
    addresses = day_addresses(day)
    if not addresses:
        raise ValueError("The reviewed paragraph had not commenced")
    if addresses[0][0] == "11_2":
        for (before, after), count in zip(SUBSTITUTIONS, (2, 1), strict=True):
            if printed.count(before) != count:
                raise ValueError("The reviewed paragraph must contain the exact recognition and amendment citations")
            printed = printed.replace(before, after)
    return printed


def dates(root, law, day, *, offline):
    raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
    metadata, nodes, texts = projection(raw, revision)
    return {"revision": revision, "url": url, "asof": day, "sha256": sha(raw), "metadata": metadata}, (nodes, texts), raw


def act11_transition(raw, view, transition):
    main = ET.fromstring(raw).find("law_full_text/Law/LawBody")
    section, = [i for i, scope in enumerate(main.findall("SupplProvision"), 1)
                if scope.get("AmendLawNum") == FOREIGN_SCOPE]
    intro = f"/Law[1]/LawBody[1]/SupplProvision[{section}]/"
    nodes, texts = view
    parent, = [path for path, node in nodes.items() if path.startswith(intro) and node == ("Article", "76", 0, 0, 0)]
    clause, = [path for path, node in nodes.items() if path.rpartition("/")[0] == parent
               and node == ("Paragraph", "3", 0, 0, 0)]
    path = clause + "/ParagraphSentence[1]/Sentence[1]"
    if any(nodes[path][2:]) or texts[path] != transition:
        raise ValueError("The live Article 76(3) saving must come from the matching amendment supplement")
    return {"path": path, "text": texts[path], "amendment_number": FOREIGN_SCOPE}


def literal_text(witness):
    return [entry["text"] for entry in witness["direct_sentences"]]


def typed_address_group(view, day):
    addresses = day_addresses(day)
    alternatives = {(f"{base}_{number}", "1", "") for base in ("11", "12") for number in (2, 6)}
    if any(address_paths(view[0], addr) for addr in alternatives - set(addresses)):
        raise ValueError("The inactive legal address is unexpectedly enacted for this day")
    return [unique_address(view, address) for address in addresses]


def commencement_authority(root, *, offline):
    record, receipt = get_json(root, "detail/lawDetail", {"lawId": ORDER_NDL_ID}, offline=offline)
    order, = record["data"]
    if (receipt["sha256"] != ORDER_NDL_HASH or order["law_id"] != ORDER_NDL_ID
            or order["law_no_str"] != "令和3年政令第269号"
            or order["law_nm"] != ACT52 + "の一部の施行期日を定める政令"):
        raise ValueError("The delegated commencement instrument identity differs")
    return {"ndl_source": receipt, "title": order["law_nm"], "number": order["law_no_str"],
            "promulgated": order["enact_promulgate_dt"],
            "e_gov_exact_order_url": "https://laws.e-gov.go.jp/api/2/law_data/503CO0000000269?response_format=xml",
            "coverage": "NDL verifies the order's identity and promulgation. Its original full text was unavailable from e-Gov; the October 1 date is verified with the e-Gov edition transition and amendment metadata."}


def run(root, scan, *, offline):
    if sha(scan) != SCAN_HASH:
        raise ValueError("The pinned historical target refresh scope differs")
    queue = json.loads(scan)
    rows = queue["references"]
    if tuple(row["asof"] for row in rows) != CITATION_DATES:
        raise ValueError("Exactly two reviewed historical source citations are required")
    authority = publications(root, offline=offline)
    transition = check_publication(authority)
    tax_printed = authority["tax-act-11"]["passages"]["CA00776"].split("　", 1)[1]
    legal_opening = authority["medical-act-49"]["passages"]["CA00252"].split("　", 1)[1]
    snapshots, originals, previous_texts = [], {}, None
    for day in DAYS:
        host, host_view, host_raw = dates(root, TAX, day, offline=offline)
        target, target_view, _ = dates(root, MEDICAL, day, offline=offline)
        legal_targets = typed_address_group(target_view, day)
        scope = {"source": host, "target": target, "legally_read_addresses": legal_targets}
        if day < ORIGINAL_APPLICATION:
            if address_paths(host_view[0], SOURCE_ADDRESS):
                raise ValueError("The main tax provision predates the published commencement")
        else:
            opening = unique_address(host_view, SOURCE_ADDRESS)
            if literal_text(opening) != [tax_printed]:
                raise ValueError("The published main text must retain both literal citations and the qualification window")
            scope["main_tax_paragraph"] = opening
            scope["printed_temporary_clause"] = act11_transition(host_raw, host_view, transition)
            scope["legal_reading_of_main_tax_paragraph"] = effective_tax_paragraph(tax_printed, day)
            if literal_text(legal_targets[0]) != [legal_opening]:
                raise ValueError("The published original medical recognition wording changed")
            operative = [literal_text(unit) for unit in legal_targets]
            if previous_texts is not None and operative != previous_texts:
                raise ValueError("The lawful recognition and change provisions must preserve their wording after renumbering")
            previous_texts = operative
        if day == RENUMBERING and target["metadata"]["amendment_enforcement_date"] != RENUMBERING:
            raise ValueError("The XML amendment date does not confirm the renumbering")
        snapshots.append(scope)
        originals[day] = scope
    sibling, sibling_view = exact_body(root, LATER_SAME_DAY["revision"], LATER_SAME_DAY["sha256"], offline=offline)
    sibling_read = typed_address_group(sibling_view, RENUMBERING)
    if [literal_text(unit) for unit in sibling_read] != previous_texts:
        raise ValueError("The other October 1 historical edition changes the renumbered provisions")

    observations = []
    for row in rows:
        only, = row["new_nonpresent_targets"]
        day = row["asof"]
        if (row["law_candidates"] != [MEDICAL] or row["address"] != ["12_2", "1", ""]
                or only["status"] != "address-absent" or only["paths"]):
            raise ValueError("The two references must match the historical absence ledger")
        citation = source_reference(root, row, "平成元年法律第六十四号", offline=offline)
        target, view = exact_body(root, only["revision"], only["source_sha256"], offline=offline)
        checked = originals[day]
        if (target["sha256"] != checked["target"]["sha256"] or citation["source"]["sha256"] != checked["source"]["sha256"]
                or citation["source_text"] != tax_printed or address_paths(view[0], row["address"])):
            raise ValueError("Date-selected and exact editions must match, including the literal target's true absence")
        replacement = typed_address_group(view, day)[0]
        observations.append({"source_reference": {"revision": row["revision"], "path": citation["path"], "span": citation["span"],
                                                "quote": citation["quote"], "source_sha256": row["source_sha256"],
                                                "source_text": citation["source_text"], "source_url": citation["source"]["url"]},
                             "exact_target": target, "asof": day, "literal_address": row["address"],
                             "effective_address": replacement["address"], "effective_witness": replacement,
                             "amending_supplement": checked["printed_temporary_clause"],
                             "disposition": "resolved-by-express-temporary-substitution",
                             "legal_applicability": "unverified"})
    return {"historical_refresh_sha256": SCAN_HASH, "observations": observations, "snapshots": snapshots,
            "publications": authority, "commencement_order": commencement_authority(root, offline=offline),
            "parallel_renumbering_day_body": {"source": sibling, "addresses": sibling_read},
            "window": {"from_inclusive": ORIGINAL_APPLICATION, "through_inclusive": "2021-09-30",
                       "successor_starts": RENUMBERING, "substitutions": SUBSTITUTIONS},
            "scope_limits": [
                "The dates select the reviewed legal readings of Article 80-3(1). The application or transitional treatment of a particular certification, registration, acquisition or tax rate remains unverified.",
                "The historical edition sets March 31, 2023 as the closing date for qualifying approvals and September 30, 2021 as the final day of the citation substitution.",
                "The express substitutions remedy both historical candidate pairs. A printed Article 12-2 is genuinely absent in both exact candidate bodies.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-source-new-revisions-fifth-priority-review/nonpresent.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = run(args.data, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The bounded original-source replay differs")
    else:
        write_atomic(args.report, raw)
    print(len(report["observations"]), "temporarily substituted citations across", len(report["snapshots"]), "official date pairs", flush=True)


if __name__ == "__main__":
    main()
