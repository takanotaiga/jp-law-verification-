"""Independently adjudicate the absent-address pairs from 1,238 historical sources."""
import argparse
from collections import Counter
from datetime import date, timedelta
from functools import cache
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .asof_probe import archive_asof, asof_urls, has_asof_archive, inspect_response, read_asof_archive, read_asof_body
from .audit import independent
from .counted_reference_index import source_bytes
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_source_absence_audit import ancestry, exact_body, projection, sha, unique_address
from .source import API, digest, fetch, json_bytes, write_atomic


REPORT_SHA = "ef6feb976854af99ad664c06e5852d15a72bbf0ebcb7ae6696d03c0b046cc5f4"
TAX = "325AC0000000226"
FARM = "322AC0000000185"
SCHOOL = "324AC0000000270"
CREDIT = "331CO0000000337"
CREDIT_ACT = "331AC0000000114"
RELIEF = "328AC0000000161"
NTAX = "337AC0000000066"
CHILD = "322AC0000000164"
SOCIAL = "425AC0000000105"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
ALTERNATE = {(TAX, "2025-04-01"), (CREDIT, "2018-04-01"), (CREDIT, "2023-11-15"),
             ("408AC0000000095", "2018-04-01"), ("414AC0000000154", "2018-04-01")}
PUBLICATIONS = {
    "original-relief-act": ("houritsu/01619530801161", "28fa4486aeaf2fb47349afa16a304a927fb41053a94a16b70873a12a44b3ba88",
                            ("CA00077", "CA00078")),
    "relief-deletion-and-saving": ("houritsu/03419600801135", "8296fdd884a3e11a1da249820e63ef479431147223e1d3b71cdab4e3cb13c15d",
                                  ("CA00005", "DA00015", "DA00017")),
    "farm-recast": ("housei/19320170623074", "b0fbc891cab8d75d55a9b76b7cfcbaaf9b00b59644e35f23caad6285e68387e5",
                    ("CA00004", "DA00612", "DA00665")),
    "tax-farm-replacement": ("housei/19620180331003", "1f25e693709d75859f2f629f6e459d45da82cb305c34ce40eeb4ddce282eca26",
                             ("CA00040", "DA00702")),
    "school-recast": ("housei/21120230508021", "1cddcec3749442867220b68d6f685209db6a577f2625e1a5f4ca4d4177892d40",
                      ("DA00683", "DA00685")),
    "tax-school-replacement": ("housei/21320240330004", "c554ded99992f6cfe8822c73f687174c0efdf7c1c1b8b8531b338f0517f9fdd3",
                               ("CA00178", "CA00179", "DA00263")),
    "national-tax-reform": ("housei/19320170331004", "7f48ca553345ecd24196c704b817063fb9c28f16f58f5e49cb28844591d92daf",
                            ("CA00470",)),
    "local-tax-reform": ("housei/19320170331002", "607f1e440da86b815fd720c6f304d853bd2bdfaffda868de14897da42903edef",
                         ("CA00560", "DA00827")),
    "child-welfare-addition": ("housei/20820220615066", "308f05f6aa627650e54bd0db7368f5666a13cd3c767b6f76939ec2cbfbfd01d3",
                               ("CA00036", "DA00269")),
    "social-support-citation": ("housei/21320240424021", "c4de4ad6719e8e456b8f42e05f3842ed7132d5ff8bb633bd77b60ea46d2ab3a0",
                                ("CA00011", "DA00110")),
}
STATUS_COUNTS = {"present-in-date-selected-target": 11, "enacted-source-and-target-replacement": 4,
                 "deleted-target-with-express-historic-saving": 3}
REPLACEMENTS = {
    FARM: (("農業災害補償法", "農業保険法"), ("第九十八条の二", "第百三十一条第一項"),
           ("第百三十二条第一項", "第百七十二条、第百七十四条及び第百八十七条")),
    SCHOOL: (("第六十四条第四項", "第百五十二条第五項"),),
}
NEW_ADDRESS = {FARM: ("131", "1", ""), SCHOOL: ("152", "5", "")}
REPLACEMENT_AUTHORITY = {FARM: ("tax-farm-replacement", "CA00040"), SCHOOL: ("tax-school-replacement", "CA00179")}
TARGET_AUTHORITY = {NTAX: ("national-tax-reform", "CA00470"), TAX: ("local-tax-reform", "CA00560"),
                    CHILD: ("child-welfare-addition", "CA00036")}
TRANSITION = "この法律の施行前に行なわれた療養の給付に係る一部負担金の徴収及びこの法律の施行前に行なわれた療養に係る療養費の額の算定については、なお従前の例による。"
TRANSITION_PATH = "/Law[1]/LawBody[1]/SupplProvision[10]/Paragraph[2]/ParagraphSentence[1]/Sentence[1]"


def check_replacement(law, original, selected, instruction):
    for before, after in REPLACEMENTS[law]:
        if original.count(before) != 1 or f"「{before}」を「{after}」に" not in instruction:
            raise ValueError(f"The enacted replacement does not apply exactly once: {law} {before}")
        original = original.replace(before, after, 1)
    if original != selected:
        raise ValueError(f"Date-selected source wording differs outside the enacted replacement: {law}")


def selected_source(root, law, day, *, offline):
    if (law, day) in ALTERNATE:
        # The equivalent order of these documented parameters returned XML after the normal URL returned HTML.
        canonical, url = asof_urls(law, day)
        path = root / "api" / "asof-text" / law / f"{day}.xml"
        if not has_asof_archive(path) and not offline:
            with TemporaryDirectory() as directory:
                response = Path(directory) / path.name
                fetch(url, response, lambda candidate: inspect_response(candidate.read_bytes(), law))
                archive_asof(path, response.read_bytes(), url, canonical)
        raw = read_asof_archive(path)
        revision = inspect_response(raw, law)
    else:
        raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
    metadata, nodes, sentences = projection(raw, revision)
    if not metadata["amendment_enforcement_date"] or metadata["amendment_enforcement_date"] > day:
        raise ValueError("The selected edition date is later than the requested legal date")
    return {"revision": revision, "date": day, "url": url, "sha256": sha(raw), "metadata": metadata}, (nodes, sentences)


def check_publications(root, *, offline):
    out = {}
    for key, (suffix, checksum, anchors) in PUBLICATIONS.items():
        doc, receipt = house_document(root, HOUSE + suffix + ".htm", expected=checksum,
                                      offline=offline, expanded_layout=True)
        out[key] = {**receipt, "promulgation_heading": doc.paragraphs[0][1],
                    "anchors": {a: doc.paragraphs[doc.at(a)][1] for a in anchors}}

    def clause(pub, anchor):
        return out[pub]["anchors"][anchor]
    required = (
        ("original-relief-act", "CA00078", "一部負担金として徴収するものとする。"),
        ("relief-deletion-and-saving", "CA00005", "第二十条第二項を削る。"),
        ("relief-deletion-and-saving", "DA00015", "公布の日から施行する。"),
        ("relief-deletion-and-saving", "DA00017", TRANSITION),
        ("farm-recast", "DA00612", "この法律は、平成三十年四月一日から施行する"),
        ("tax-farm-replacement", "DA00702", "この法律は、平成三十年四月一日から施行する"),
        ("school-recast", "DA00683", "この法律は、令和七年四月一日から施行する"),
        ("tax-school-replacement", "CA00178", "第二条　地方税法の一部を次のように改正する。"),
        ("tax-school-replacement", "DA00263", "第二条並びに附則第七条及び第十五条の規定　令和七年四月一日"),
        ("social-support-citation", "DA00110", "公布の日又は令和六年四月一日のいずれか遅い日"),
    )
    if (out["relief-deletion-and-saving"]["promulgation_heading"] != "法律第百三十五号（昭三五・八・一）"
            or any(fragment not in clause(pub, anchor) for pub, anchor, fragment in required)):
        raise ValueError("The original charging rule, published commencement or saving differs")
    return out


def check_published_target(law, chosen, publications):
    key, anchor = TARGET_AUTHORITY[law]
    original = publications[key]["anchors"][anchor]
    if law in {NTAX, TAX}:
        original = original.split("　", 1)[1]
    if original != "".join(unit["text"] for unit in chosen["direct_sentences"]):
        raise ValueError("The date-selected target must preserve the published insertion at that address")


def scope_address(nodes, path):
    return tuple(next((unit["number"] for unit in ancestry(nodes, path) if unit["kind"] == kind), "")
                 for kind in ("Article", "Paragraph", "Item"))


def target_occurrences(view, address):
    return address_paths(view[0], address)


def quote_source(view, row):
    nodes, sentences = view
    text = sentences[row["path"]]
    start, stop = row["span"]
    if not 0 <= start < stop <= len(text) or text[start:stop] != row["quote"]:
        raise ValueError("Candidate source wording and offset differ from the original XML")
    return text, scope_address(nodes, row["path"])


def check_saving(view, selected_text):
    nodes, texts = view
    deleted, = address_paths(nodes, ("18:25", "", ""))
    sentence = f"{deleted}/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
    if (texts[sentence] != "削除" or texts[TRANSITION_PATH] != TRANSITION
            or selected_text != "未帰還者留守家族等援護法（昭和二十八年法律第百六十一号）第二十条第二項に規定する一部負担金に係る債権"):
        raise ValueError("The deleted range, the transitional saving or the retained legacy claim changed")
    return {"deleted_range": {"path": deleted, "text": texts[sentence]},
            "saved_collection": {"path": TRANSITION_PATH, "text": texts[TRANSITION_PATH]},
            "promulgation_and_effective_date": "1960-08-01",
            "scope": "collection of copayments for medical benefits provided before commencement",
            "applicability": "Whether any individual surviving claim can be collected or waived is unverified."}


def current_credit_route(db, indexed_view):
    def current(law, address):
        revision, = db.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced' AND repeal='None'",
                               (law,)).fetchone()
        checksum, = db.execute("SELECT sha256 FROM revision WHERE id=?", (revision,)).fetchone()
        source, view = indexed_view(revision, checksum)
        return source, unique_address(view, address)

    order, item = current(CREDIT, ("34", "1", "4"))
    _, opening = current(CREDIT, ("34", "1", ""))
    act, waiver = current(CREDIT_ACT, ("33", "3", ""))
    item_text, = item["direct_sentences"]
    intro, = opening["direct_sentences"]
    rule, = waiver["direct_sentences"]
    if ("第二十条第二項に規定する一部負担金に係る債権" not in item_text["text"]
            or intro["text"] != "法第三十三条第三項に規定する政令で定める国の債権は、次に掲げる債権とする。"
            or "弁済金額の合計額が当該債権の金額の全部に相当する金額に達することとなつた場合" not in rule["text"]
            or "延滞金の額に相当する金額の全部又は一部を免除することができる" not in rule["text"]):
        raise ValueError("The current order-and-act route must concern default-charge waiver after principal repayment")
    return {"order": {**order, "qualification": opening, "legacy_item": item},
            "delegating_act": {**act, "waiver_provision": waiver},
            "interpretation": "The order identifies a class of claims for a possible default-charge waiver under the Act after principal repayment. It does not authorize a new medical copayment."}


def run(root, db, baseline, *, offline):
    if sha(baseline) != REPORT_SHA:
        raise ValueError("The 1,238-source baseline fingerprint differs")
    report = json.loads(baseline)
    rows = [row for row in report["references"] if any(t["status"] == "address-absent" for t in row["targets"])]
    if report["revisions"] != 1238 or len(report["references"]) != 35895 or len(rows) != 15:
        raise ValueError("The historical baseline or absent row set differs")
    publications = check_publications(root, offline=offline)
    archive = ZipFile(root / "bulk.zip")
    output, counts = [], Counter()
    laws, legacy, changes = Counter(), {}, {}
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if metadata.get("bulk_sha256") != digest(root / "bulk.zip"):
        raise ValueError("The indexed XML must come from the retained bulk archive")

    @cache
    def exact(revision, checksum):
        indexed = db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?", (revision,)).fetchone()
        if indexed and indexed[2] == checksum:
            raw, receipt_sha = source_bytes(root, archive, db, revision)
            _, nodes, texts = independent(raw, extra_kinds={"Sentence"})
            return {"revision": revision, "sha256": receipt_sha, "archive_member": indexed[1],
                    "url": f"https://laws.e-gov.go.jp/law/{revision.split('_', 1)[0]}/{revision.split('_', 1)[1]}"}, (nodes, texts)
        return exact_body(root, revision, checksum, offline=offline)

    @cache
    def date_read(law, day):
        return selected_source(root, law, day, offline=offline)

    with archive:
        for row in rows:
            host = row["revision"].split("_", 1)[0]
            target, = row["law_candidates"]
            day = row["asof"]
            address = tuple(row["address"])
            source, source_view = exact(row["revision"], row["source_sha256"])
            original, source_address = quote_source(source_view, row)
            selected_host, host_view = date_read(host, day)
            chosen_source = unique_address(host_view, source_address)
            selected_text = next((unit["text"] for unit in chosen_source["direct_sentences"]
                                  if row["quote"] in unit["text"]), chosen_source["direct_sentences"][0]["text"])
            selected_target, target_view = date_read(target, day)
            paths = target_occurrences(target_view, address)
            candidates = []
            for ref in row["targets"]:
                if ref["status"] not in {"address-absent", "address-present"}:
                    raise ValueError("An absent reference row unexpectedly has an unavailable candidate body")
                ref_receipt, ref_view = exact(ref["revision"], ref["source_sha256"])
                matches = target_occurrences(ref_view, address)
                if (bool(matches) != (ref["status"] == "address-present") or matches != ref["paths"]
                        or ref["revision"].split("_", 1)[0] != target):
                    raise ValueError("Computed address membership differs from the candidate ledger")
                candidates.append({**ref_receipt, "paths": matches, "status": ref["status"]})
            confirmed_count = sum(rev["status"] == "address-absent" for rev in candidates)
            if paths:
                if row["quote"] not in selected_text:
                    raise ValueError("The same-day repair must retain the original citation on the source side")
                status = "present-in-date-selected-target"
                chosen_target = unique_address(target_view, address)
                check_published_target(target, chosen_target, publications)
            elif target in REPLACEMENTS:
                pub, anchor = REPLACEMENT_AUTHORITY[target]
                restriction = publications[pub]["anchors"][anchor]
                check_replacement(target, original, selected_text, restriction)
                chosen_target = unique_address(target_view, NEW_ADDRESS[target])
                if target not in changes:
                    previous = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
                    prior_host, prior_host_view = date_read(host, previous)
                    previous_source = unique_address(prior_host_view, source_address)
                    previous_target, previous_target_view = date_read(target, previous)
                    prior = unique_address(previous_target_view, address)
                    if not any(unit["text"] == original for unit in previous_source["direct_sentences"]):
                        raise ValueError("The prior dated local-tax source does not use the precise historical formula")
                    changes[target] = {"source": prior_host, "source_address": previous_source,
                                       "prior_target": previous_target, "prior_target_address": prior,
                                       "replacement_target": chosen_target, "published_source_amendment": pub}
                status = "enacted-source-and-target-replacement"
            elif target == RELIEF and host == CREDIT and source_address == ("34", "1", "4"):
                legacy[day] = check_saving(target_view, selected_text)
                status = "deleted-target-with-express-historic-saving"
                chosen_target = None
            else:
                raise ValueError("A candidate still needs review of its source and target dates")
            counts[status] += confirmed_count
            laws[host, target] += confirmed_count
            output.append({"source": source, "source_path": row["path"], "source_address": source_address,
                           "source_text": original, "quote": row["quote"], "span": row["span"],
                           "selected_source": selected_host, "selected_source_address": chosen_source,
                           "selected_target": selected_target, "selected_target_address": chosen_target,
                           "reported_address": address, "candidate_revisions": candidates,
                           "absent_candidate_pairs": confirmed_count, "status": status,
                           "legal_applicability": "unverified"})
        current_legacy = current_credit_route(db, exact)
    if counts != STATUS_COUNTS or sum(counts.values()) != report["edition_results"]["address-absent"]:
        raise ValueError("The replay must cover all 18 absent pairs with the reviewed dispositions")
    return {
        "baseline": {"sha256": sha(baseline), "source_revisions": report["revisions"],
                     "reference_occurrences": len(report["references"])},
        "counts": {"affected_occurrences": len(rows), "absent_pairs": sum(counts.values()),
                   "distinct_host_target_pairs": len(laws), "dispositions": dict(counts)},
        "by_host_target": [{"host": source, "target": target, "absent_pairs": count}
                           for (source, target), count in sorted(laws.items())],
        "pairs": output, "published_amendments": publications, "replacements": changes,
        "historic_copayment_path": legacy, "current_legacy_claim_waiver_path": current_legacy,
        "limitations": [
            "The case review checks every absent pair in this exact 1,238-source run. Other unresolved references remain outside this report.",
            "Date-specific XML and published amendments confirm the tested editions and substitutions. They do not decide legal applicability to a particular assessment, tax offence, service or debt.",
            "The post-1960 date-selected body has a deleted range in the main provisions and the express saving in its supplementary provisions. The saving establishes a historical legal path without establishing continuing collectibility, entitlement to waiver, interruption or expiration of the limitation period, or the existence of any live claim.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-source-new-revisions-crossrefs.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = run(args.data, db, args.scan.read_bytes(), offline=args.offline)
    raw = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The original-source replay differs from retained evidence")
    else:
        write_atomic(args.report, raw)
    print(json.dumps(result["counts"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
