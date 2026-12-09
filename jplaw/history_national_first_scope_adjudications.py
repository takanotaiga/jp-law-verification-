"""Replay eight historical address absences across three legal relations."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_source_absence_audit import asof_body, exact_body, sha, source_reference, unique_address
from .ndl_history import get_json
from .source import json_bytes, write_atomic


BASELINE = "a324db291f78c917925758388eb275a56cdaa03e0678495c0cab4b8e46ecee00"
AUDIT = "322AC0000000073"
PRIVACY = "415AC0000000057"
RULE = "322M40000100023"
SAFETY = "347AC0000000057"
FORMER = "331AC0000000118"
WOMEN = "504AC0100000052"
LABOR = "322AC0000000049"
CONDITIONS = {
    (AUDIT, PRIVACY, ("105", "1", "")): "privacy-consultation",
    (RULE, SAFETY, ("66_8_4", "1", "")): "medical-interview",
    (RULE, FORMER, ("17", "", "")): "former-compensation-exception",
}
NUMBERS = {PRIVACY: "平成十五年法律第五十七号", SAFETY: "昭和四十七年法律第五十七号", FORMER: "昭和三十一年法律第百十八号"}
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
PUBLICATIONS = {
    "digital-act-37": ("20420210519037", "6f521f8dd87658e275f6e2232a03132821d12191c99d87101b65ac0a69aa5fa1",
                       ("CA00621", "CA01075", "DA01527", "DA01535", "DA01857", "DA01858")),
    "privacy-act-44": ("20120200612044", "309a556ac6d42b424c5aaa7d7448ca7245d8df67f1913dcd3cc4d4915ee1040c",
                       ("CA00003", "DA00155")),
    "work-reform-act-71": ("19620180706071", "7a2659c539bd4c41cec4f992a1801845a20523664af8de8763d170c9e3ab24c7",
                           ("CA00122", "CA00139", "DA00284", "DA00285", "DA00286")),
    "womens-support-act-52": ("20820220525052", "e4a26257dc0323391b3ce0007d771968676142f8ff600f3ea6d7e8811c7808ba",
                              ("DA00113", "DA00125", "DA00130", "DA00132", "DA00133", "DA00134", "DA00135",
                               "DA00136", "DA00138", "DA00140", "DA00144", "DA00146")),
}
CATALOGUES = {
    "digitization-commencement-order": ("0000156518", "dd01054b0b75d76d900f0ffbf71a4ab4c1c3635678c6837a2d21ee88e2b84d11", "令和3年政令第291号"),
    "medical-interview-implementing-order": ("0000147380", "9906ac9f0d2130e5c79f4f94960891e954602828103b600f0b0435a31d03850d", "平成31年厚労令第29号"),
    "compensation-amending-order": ("0000161923", "54302b330b84ea13514a68b41130d267be4373ab29b5fed5ad50f161d20803a4", "令和5年厚労令第68号"),
}
OLD_PRIVACY = "行政機関の保有する個人情報の保護に関する法律（平成十五年法律第五十八号）第四十三条第一項"
NEW_PRIVACY = "個人情報の保護に関する法律（平成十五年法律第五十七号）第百五条第一項"
FORMER_OPTION = "又は売春防止法（昭和三十一年法律第百十八号）第十七条の規定による補導処分として婦人補導院に収容されている場合"
YOUTH_COMMA = "場合、同法第六十六条の規定による決定"


def authorities(root, *, offline):
    publications = {}
    for key, (suffix, checksum, anchors) in PUBLICATIONS.items():
        pages, receipt = house_document(root, HOUSE + suffix + ".htm", expected=checksum, offline=offline, expanded_layout=True)
        publications[key] = {**receipt, "anchors": {a: pages.paragraphs[pages.at(a)][1] for a in anchors}}
    catalogues = {}
    for key, (identifier, checksum, number) in CATALOGUES.items():
        data, receipt = get_json(root, "detail/lawDetail", {"lawId": identifier}, offline=offline)
        record, = data["data"]
        if receipt["sha256"] != checksum or record["law_id"] != identifier or record["law_no_str"] != number:
            raise ValueError("The official NDL instrument identity differs")
        catalogues[key] = {**receipt, "title": record["law_nm"], "number": number, "promulgated": record["enact_promulgate_dt"]}
    return publications, catalogues


def one(unit):
    direct, = unit["direct_sentences"]
    return direct["text"]


def dated_unit(read, law, day, address):
    source, view = read(law, day)
    return {"source": source, "provision": unique_address(view, address)}


def check_privacy(publications, read, citation, selected):
    act = publications["digital-act-37"]["anchors"]
    event, prior = "2022-04-01", "2022-03-31"
    source = dated_unit(read, AUDIT, prior, ("19_2", "1", ""))
    former = dated_unit(read, "415AC0000000058", prior, ("43", "1", ""))
    shared = dated_unit(read, "411AC0000000042", event, ("19", "1", ""))
    sentence = one(source["provision"])
    operative = one(selected)
    if (act["DA01858"] != f"第十九条の二第一項中「{OLD_PRIVACY}」を「{NEW_PRIVACY}」に改める。"
            or any(item not in act["DA01527"] for item in ("第五十条", "第六十四条", "政令で定める日"))
            or sentence.count(OLD_PRIVACY) != 1 or sentence.replace(OLD_PRIVACY, NEW_PRIVACY) != citation
            or operative != act["CA01075"].split("　", 1)[1]
            or "別に法律で定める審査会" not in one(former["provision"])
            or "別に法律で定める審査会" not in one(shared["provision"])
            or "次の各号のいずれかに該当する場合を除き" not in operative
            or "院長の諮問に応じ審査請求について調査審議するため" not in citation
            or address_paths(read(PRIVACY, prior)[1][0], ("105", "1", ""))):
        raise ValueError("The exact parallel privacy review-board switch and its consultation scope differ")
    return {"former_board_statute": source, "former_privacy_review_destination": former,
            "parallel_public_access_review_destination": shared,
            "scope": "Article 105(1) directs consultation for the specified disclosure, correction, suspension or inaction appeals, subject to its enumerated exceptions. For the Board of Audit president the body is designated by another Act; Article 19-2 establishes it."}


def check_medical(publications, read, citation, selected):
    act = publications["work-reform-act-71"]["anchors"]
    event, prior = "2019-04-01", "2019-03-31"
    statutory_delegation = dated_unit(read, LABOR, event, ("41_2", "1", "6"))
    delegated_list = dated_unit(read, RULE, event, ("34_2", "14", ""))
    threshold = dated_unit(read, "347M50002000032", event, ("52_7_4", "1", ""))
    operative = one(selected)
    if (operative != act["CA00139"].split("　", 1)[1]
            or "平成三十一年四月一日から施行" not in act["DA00284"]
            or "厚生労働省令で定める時間を超えるもの" not in operative
            or not operative.endswith("医師による面接指導を行わなければならない。")
            or "法第四十一条の二第一項第六号" not in one(delegated_list["provision"])
            or "厚生労働省令で定める措置のうち当該決議で定めるもの" not in one(statutory_delegation["provision"])
            or "一週間当たりの健康管理時間" not in one(threshold["provision"])
            or "が四十時間を超えた場合におけるその超えた時間について、一月当たり百時間" not in one(threshold["provision"])
            or "第六十六条の八の四第一項の規定による面接指導を除く。）" not in citation
            or address_paths(read(SAFETY, prior)[1][0], ("66_8_4", "1", ""))
            or address_paths(read(RULE, prior)[1][0], ("34_2", "14", "2"))):
        raise ValueError("The high-professional worker safeguard and alternative interview condition differ")
    return {"statutory_delegation": statutory_delegation, "ordinance_safeguard_list": delegated_list,
            "mandatory_interview_threshold": threshold,
            "scope": "The employer's mandatory Safety Act interview applies to qualifying Article 41-2(1) workers exceeding the specified threshold. The Labor Standards Ordinance excludes that interview from its separate elective health/welfare safeguard. The threshold concerns excess over 40 weekly health-management hours, measured against 100 hours in a month."}


def check_former_text(old, new):
    if (old.count(FORMER_OPTION) != 1 or old.count(YOUTH_COMMA) != 1
            or old.replace(FORMER_OPTION, "", 1).replace(YOUTH_COMMA, "場合又は同法第六十六条の規定による決定", 1) != new):
        raise ValueError("The date-selected ordinance must remove exactly the former institution branch")


def check_former(publications, read, citation, selected):
    act = publications["womens-support-act-52"]["anchors"]
    event, prior = "2024-04-01", "2024-03-31"
    former_source = dated_unit(read, RULE, prior, ("37_2", "1", "2"))
    former_law = dated_unit(read, FORMER, prior, ("17", "", ""))
    compensable = dated_unit(read, LABOR, event, ("76", "1", ""))
    exceptions = dated_unit(read, RULE, event, ("37_2", "1", ""))
    new = one(selected)
    old = one(former_source["provision"])
    if (old != citation or "令和六年四月一日から施行する" not in act["DA00113"]
            or act["DA00130"] != "第三章及び第四章を削る。" or "婦人補導院法は、廃止する。" not in act["DA00144"]
            or "その刑の全部の執行を猶予するときは、その者を補導処分に付することができる。" not in one(former_law["provision"])
            or "使用者は、労働者の療養中平均賃金の百分の六十の休業補償を行わなければならない" not in one(compensable["provision"])
            or one(exceptions["provision"]) != "使用者は、労働者が次の各号のいずれかに該当する場合においては、休業補償を行わなくてもよい。"):
        raise ValueError("The source exception, former provision, repeal or compensation duty differs")
    check_former_text(old, new)
    onward = dated_unit(read, RULE, "2024-04-02", ("37_2", "1", "2"))
    if one(onward["provision"]) != new or address_paths(read(FORMER, "2024-04-02")[1][0], ("17", "", "")):
        raise ValueError("The day after commencement differs")
    return {"former_ordinance": former_source, "former_legal_destination": former_law,
            "compensation_obligation": compensable, "surviving_exceptions_introduction": exceptions,
            "next_day_ordinance": onward,
            "scope": "The removed rule was one specified exception to statutory leave compensation, defined by current confinement in the former women's correctional institution. The statutory transitional provisions cover support, specified consequences of suspended sentences, emergency protection and disbursement matters. This audit does not decide compensation for any pre-commencement conduct or extend an individual exception or sentence."}


def run(root, baseline, *, offline):
    if sha(baseline) != BASELINE:
        raise ValueError("The first national historical scan fingerprint differs")
    inputs = json.loads(baseline)
    publications, catalogues = authorities(root, offline=offline)
    by_day = {}
    exact = {}

    def read(law, day):
        key = law, day
        if key not in by_day:
            by_day[key] = asof_body(root, law, date.fromisoformat(day), offline=offline)
        return by_day[key]

    def copy_body(candidate):
        key = candidate["revision"], candidate["source_sha256"]
        if key not in exact:
            exact[key] = exact_body(root, *key, offline=offline)
        return exact[key]

    observations, groups, totals = [], {}, Counter()
    for row in inputs["references"]:
        targets = row["law_candidates"]
        key = (row["revision"].split("_", 1)[0], targets[0], tuple(row["address"])) if len(targets) == 1 else None
        if key not in CONDITIONS or not any(p["status"] == "address-absent" for p in row["targets"]):
            continue
        host, law, address = key
        group = CONDITIONS[key]
        only, = [p for p in row["targets"] if p["status"] == "address-absent"]
        if only["paths"]:
            raise ValueError("An absent address unexpectedly records locations")
        citation = source_reference(root, row, NUMBERS[law], offline=offline)
        candidate, missing_view = copy_body(only)
        if address_paths(missing_view[0], address) or any(n[0] == "Article" and n[1] == address[0] for n in missing_view[0].values()):
            raise ValueError("The literal absent address or an alternate scope is present in the candidate")
        day = row["asof"]
        source, host_view = read(host, day)
        chosen, target_view = read(law, day)
        source_addr = {"privacy-consultation": ("19_2", "1", ""), "medical-interview": ("34_2", "14", "2"),
                       "former-compensation-exception": ("37_2", "1", "2")}[group]
        selected_source = unique_address(host_view, source_addr)
        site = one(selected_source)
        if group == "former-compensation-exception":
            if (source["revision"] != f"{RULE}_20240401_505M60000100068" or chosen["sha256"] != candidate["sha256"]
                    or address_paths(target_view[0], address) or row["quote"] in site):
                raise ValueError("The repeal must accompany removal of the source clause in the dated edition")
            check_former_text(citation["source_text"], site)
            effective = None
            disposition = "removed-source-alternative-and-repealed-target-in-date-selected-editions"
        else:
            alternative, = [p for p in row["targets"] if p["status"] == "address-present"]
            selected_metadata, selected_view = copy_body(alternative)
            effective = unique_address(target_view, address)
            if (selected_metadata["sha256"] != chosen["sha256"] or source["sha256"] != row["source_sha256"]
                    or site != citation["source_text"] or [effective["path"]] != alternative["paths"]
                    or effective != unique_address(selected_view, address)):
                raise ValueError("The selected source and target must match the exact operative alternatives")
            disposition = "present-in-date-selected-target"
        if group not in groups:
            if group == "privacy-consultation":
                groups[group] = check_privacy(publications, read, citation["source_text"], effective)
            elif group == "medical-interview":
                groups[group] = check_medical(publications, read, citation["source_text"], effective)
            else:
                groups[group] = check_former(publications, read, citation["source_text"], selected_source)
        totals[group] += 1
        observations.append({"group": group, "asof": day, "exact_target": candidate,
                             "source_reference": {"revision": row["revision"], "path": citation["path"], "quote": citation["quote"],
                                                  "span": citation["span"], "source_sha256": row["source_sha256"],
                                                  "source_text": citation["source_text"], "source_url": citation["source"]["url"]},
                             "literal_address": address, "date_selected_source": source, "date_selected_source_text": selected_source,
                             "date_selected_target": chosen, "effective_target": effective,
                             "disposition": disposition, "legal_applicability": "unverified"})
    if totals != {"privacy-consultation": 1, "medical-interview": 3, "former-compensation-exception": 4}:
        raise ValueError("The three case groups must cover exactly the eight source-candidate pairs")
    return {"baseline_sha256": BASELINE, "counts": dict(totals), "observations": observations,
            "relationship_evidence": groups, "published_acts": publications, "catalogued_instruments": catalogues,
            "limits": [
                "Eight absent target pairs of the pinned historical scan are in scope. No ruling on applicability to an appeal, a worker or a compensation claim is made.",
                "Original amending Acts and e-Gov date-specific XML were checked. The separately indexed Cabinet and ministerial amending instruments were identified in the NDL catalogue; their separately promulgated full text was unavailable from the tested e-Gov routes.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-national-first-crossrefs.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    outcome = run(args.data, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(outcome)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The retained legal adjudication differs from the exact source replay")
    else:
        write_atomic(args.report, raw)
    print(json.dumps(outcome["counts"]), flush=True)


if __name__ == "__main__":
    main()
