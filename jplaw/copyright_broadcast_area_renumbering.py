"""Replay the synchronized copyright and Radio Act citation change on 2025-10-01."""
import argparse
from datetime import date
import json
from pathlib import Path

from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_source_absence_audit import asof_body, exact_body, sha, source_reference, unique_address
from .ndl_history import get_json
from .source import json_bytes, write_atomic


COPYRIGHT = "345AC0000000048"
RADIO = "325AC0000000131"
BROADCAST = "325AC0000000132"
EVENT = "2025-10-01"
SCAN_HASH = "6e0a2ab1aa1cd116f3060783ace80df39ac91ce087705541c8ffcf43ef344c5a"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
OLD, NEW = "第十四条第三項第二号", "第十四条第二項第二号"
OLD_ADDRESS, NEW_ADDRESS = ("14", "3", "2"), ("14", "2", "2")
HOST_ADDRESS = ("34", "1", "")
PUBLICATIONS = {
    "2023-act-53": ("21120230614053", "1c948b0e987bd0eff1fe33d9f4add7bba395cb3ed83b09bd3d096e915811e3de",
                    ("CA00302", "CA00303", "CA00304")),
    "2024-act-36": ("21320240524036", "41495c1181a297d0dcbb8101c58cc32090bbf50ba49c667c071a566d77c270eb",
                    ("DA00124", "DA00160", "DA00161")),
    "2025-act-27": ("21720250425027", "28464422ba0effa703776186e393fedcd52f5d5cbe630742a30f8808c85b4348",
                    ("CA00003", "CA00013", "CA00027", "CA00028", "CA00029", "DA00282", "DA00283", "DA00284",
                     "DA00292", "DA00293", "DA00328", "DA00329")),
}
REQUIRED_SCOPE = (
    "公表された著作物",
    "学校教育の目的上必要と認められる限度において",
    "学校教育に関する法令の定める教育課程の基準に準拠した学校向けの放送番組又は有線放送番組",
    "地域限定特定入力型自動公衆送信（特定入力型自動公衆送信のうち、専ら当該放送に係る放送対象地域",
    "放送法（昭和二十五年法律第百三十二号）第九十一条第二項第二号に規定する放送対象地域をいい、これが定められていない放送にあつては、電波法（昭和二十五年法律第百三十一号）",
    "に規定する放送区域をいう。）において受信されることを目的として行われるものをいう。",
)


def text_of(unit):
    body, = unit["direct_sentences"]
    return body["text"]


def check_amendments(publications, historical, combined):
    act27 = publications["2025-act-27"]["passages"]
    act36 = publications["2024-act-36"]["passages"]
    act53 = publications["2023-act-53"]["passages"]
    if (act27["CA00013"] != "第十四条を次のように改める。" or act27["CA00029"] != "二　放送区域"
            or not act27["CA00027"].startswith("２　総務大臣は、基幹放送局の免許を与えたときは")
            or "公布の日から起算して九月を超えない範囲内において政令で定める日" not in act27["DA00282"]
            or not act27["DA00328"].startswith("第十三条　著作権法（昭和四十五年法律第四十八号）")
            or act27["DA00329"] != f"第三十四条第一項中「{OLD}」を「{NEW}」に改める。"
            or "第十四条及び第二十七条の五第二項の規定は" not in act27["DA00292"]
            or "この法律の施行の際現に効力を有している全ての無線局の免許" not in act27["DA00293"]
            or not act36["DA00161"].startswith("第五条第四項第二号中")
            or not act53["CA00303"].startswith("第四十一条の二第二項中")
            or not act53["CA00304"].startswith("第百十四条の三第四項中")):
        raise ValueError("The published recast, paired citation amendment or licence transition differs")
    for statement in (historical, combined):
        if any(part not in statement for part in REQUIRED_SCOPE):
            raise ValueError("The school-education scope and fallback to the Radio Act have changed")
    if historical.count(OLD) != 1 or historical.replace(OLD, NEW) != combined:
        raise ValueError("The selected source must implement exactly the published citation substitution")


def publications(root, *, offline):
    out = {}
    for key, (suffix, checksum, anchors) in PUBLICATIONS.items():
        doc, receipt = house_document(root, HOUSE + suffix + ".htm", expected=checksum, offline=offline, expanded_layout=True)
        out[key] = {**receipt, "passages": {a: doc.paragraphs[doc.at(a)][1] for a in anchors}}
    return out


def order(root, *, offline):
    identifier = "0000168715"
    result, receipt = get_json(root, "detail/lawDetail", {"lawId": identifier}, offline=offline)
    entry, = result["data"]
    if (receipt["sha256"] != "ee91819834744bc5fce8e997204b48e7990235cc9d42672f2a9c05384c19a744"
            or entry["law_id"] != identifier or entry["law_no_str"] != "令和7年政令第269号"
            or entry["law_nm"] != "電波法及び放送法の一部を改正する法律の施行期日を定める政令"):
        raise ValueError("The delegated commencement order identity differs")
    return {"index": receipt, "title": entry["law_nm"], "number": entry["law_no_str"], "promulgated": entry["enact_promulgate_dt"],
            "e_gov_full_text_probe": {"url": "https://laws.e-gov.go.jp/api/2/law_data/507CO0000000269?response_format=xml",
                                     "observed_status": 404, "observed_code": "404004"},
            "scope": "The order is identified by the NDL catalogue. The date is established separately by edition metadata and the tested before/after bodies."}


def run(root, scan, *, offline):
    if sha(scan) != SCAN_HASH:
        raise ValueError("The pinned final-priority scan differs")
    report = json.loads(scan)
    row, = report["references"]
    absent, = row["new_nonpresent_targets"]
    if (row["revision"] != f"{COPYRIGHT}_20251001_505AC0000000053" or row["asof"] != EVENT
            or tuple(row["address"]) != OLD_ADDRESS or row["law_candidates"] != [RADIO]
            or absent["revision"] != f"{RADIO}_20251001_507AC0000000027" or absent["status"] != "address-absent"):
        raise ValueError("The final-priority missing exact address differs")
    original = source_reference(root, row, "昭和二十五年法律第百三十一号", offline=offline)
    expected, view = exact_body(root, absent["revision"], absent["source_sha256"], offline=offline)
    alternate, = [q for q in row["targets"] if q["status"] == "address-present"]
    if alternate["revision"] != f"{RADIO}_20251001_506AC0000000036" or address_paths(view[0], OLD_ADDRESS):
        raise ValueError("The literal absence and the competing historical projection differ")
    present, present_view = exact_body(root, alternate["revision"], alternate["source_sha256"], offline=offline)
    older_word = unique_address(present_view, OLD_ADDRESS)
    if text_of(older_word) != "放送区域" or alternate["paths"] != [older_word["path"]]:
        raise ValueError("The Act 36 projection must retain the exact old broadcasting-area item")

    authorities = publications(root, offline=offline)
    snapshots = []
    for day in (date(2025, 9, 30), date.fromisoformat(EVENT), date(2025, 10, 2)):
        host, host_view = asof_body(root, COPYRIGHT, day, offline=offline)
        target, view = asof_body(root, RADIO, day, offline=offline)
        updated = day.isoformat() >= EVENT
        source_unit = unique_address(host_view, HOST_ADDRESS)
        area = unique_address(view, NEW_ADDRESS if updated else OLD_ADDRESS)
        if text_of(area) != "放送区域":
            raise ValueError("The two date readings must locate the same legal field")
        pre_recast_item = None
        if updated:
            check_amendments(authorities, original["source_text"], text_of(source_unit))
            if (host["revision"] != f"{COPYRIGHT}_20251001_507AC0000000027" or target["sha256"] != expected["sha256"]
                    or address_paths(view[0], OLD_ADDRESS)
                    or text_of(unique_address(view, ("14", "2", ""))) != authorities["2025-act-27"]["passages"]["CA00027"].split("　", 1)[1]):
                raise ValueError("The selected source and target must both incorporate the Article 14 recast")
        else:
            pre_recast_item = unique_address(view, NEW_ADDRESS)
            if "氏名又は名称及び住所" not in text_of(pre_recast_item) or text_of(source_unit) != original["source_text"]:
                raise ValueError("The previous-date source and unrelated old paragraph 2 item 2 differ")
        snapshots.append({"official_source": host, "official_target": target, "source_paragraph": source_unit,
                          "radio_area": area, "pre_recast_other_field_at_new_address": pre_recast_item})

    radio_route = snapshots[1]
    broadcast, broadcasting = asof_body(root, BROADCAST, date.fromisoformat(EVENT), offline=offline)
    area = unique_address(broadcasting, ("91", "2", "2"))
    if "一定の区域（以下「放送対象地域」という。）" not in text_of(area):
        raise ValueError("The primary Broadcasting Act area definition differs")
    active_text = text_of(radio_route["source_paragraph"])
    start = active_text.index(NEW)
    return {
        "refresh_sha256": SCAN_HASH,
        "observations": [{"source_reference": {"revision": row["revision"], "path": original["path"], "span": original["span"],
                                               "quote": original["quote"], "source_sha256": row["source_sha256"],
                                               "source_uri": original["source"]["url"], "source_text": original["source_text"]},
                          "exact_target": expected, "asof": EVENT, "literal_address": OLD_ADDRESS,
                          "disposition": "resolved-by-simultaneous-source-and-target-renumbering",
                          "effective_address": NEW_ADDRESS, "effective_witness": radio_route["radio_area"],
                          "date_selected_source_witness": {"revision": radio_route["official_source"]["revision"],
                              "sha256": radio_route["official_source"]["sha256"], "span": [start, start + len(NEW)], "quote": NEW},
                          "legal_applicability": "unverified"}],
        "same_day_older_target": {"source": present, "preserved_old_area": older_word},
        "dated_source_target_lineage": snapshots, "publications": authorities,
        "primary_broadcast_area": {"source": broadcast, "provision": area},
        "delegated_commencement": order(root, offline=offline),
        "scope": {
            "school_use": "Article 34(1) covers published works within the necessary extent for school education and the specified school programs conforming to curriculum standards.",
            "fallback": "The citation concerns the regional automatic-public-transmission definition. Reception within the specified Broadcasting Act 91(2)(2) area is primary. The cited Radio Act broadcasting area supplies the geographic field where such an area is undesignated.",
            "new_and_existing_licences": "Act 27 Supplementary Article 3(1) applies the new record provisions to licences granted from commencement. Paragraph 2 instructs the Minister to create records for licences in force at commencement.",
            "untested": "No particular broadcaster, programme, service, geographic footprint, licence or copyright exception is adjudicated.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-source-new-revisions-final-priority-review/nonpresent.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = run(args.data, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The source replay differs from retained evidence")
    else:
        write_atomic(args.report, raw)
    print(len(report["observations"]), "synchronized citation across", len(report["dated_source_target_lineage"]), "official date pairs", flush=True)


if __name__ == "__main__":
    main()
