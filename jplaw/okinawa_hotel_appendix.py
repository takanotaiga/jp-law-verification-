"""Audit the promulgated removal of the schedules still cited by Okinawa hotel rules."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, number
from .counted_reference_index import source_bytes
from .enactments import house_document
from .ndl_history import announcement_date, get_json
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.OkinawaHotelAppendixCertificates"
ROOT = "/Law[1]/LawBody[1]/"
DIRECT_APPENDIX = re.compile(rf"{re.escape(ROOT)}Appdx[\w]*\[[1-9]\d*\]")
SCHEDULE_REFERENCE = re.compile(rf"別表第({NUM})第({NUM})号(?:の({NUM}))?")
DELETE = re.compile(rf"別表第({NUM})から別表第({NUM})までを削る。")
OLD_ENACTMENT = (
    "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04619640502079.htm",
    "f43549f51d38c87eda34730f780a275683378777b7e0a81bc4c1b6c68d875733",
)
AMENDMENT = (
    "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/12319920529064.htm",
    "e4fb35fc290f533becef59c8e39e0c66b41e9497424078fbd81f9d8bfe64c474",
)
ORDINANCE = (
    "347M50000800030_20030707_415M60000800081", "d9e0d72ccdbfb351451af64167163eda4a93cdd1507b8d4bdc0096dba2441108",
)
ORDER = (
    "347CO0000000112_20090401_420CO0000000364", "67c05a85432fd7b5c1db251bf54b19ae3d572cc56f21c628b14474b1be2b0b9f",
)
ACT = (
    "324AC1000000279_20250601_504AC0000000068", "9192d26abc17eafab4841dba741f40cd19682e549bc3f0b5303493e9ad0f7f58",
)
IMPLEMENTING_RULE = (
    "405M50000800003_20240527_506M60000800062", "7b9e8c8e29f449c5497cd61a60219447ee11e2e1effbe189ed272e1fe84200be",
)
COMMENCEMENT_NDL = "0000078788"
ORDINANCE_ADDRESS = ROOT + "MainProvision[1]/Chapter[8]/Article[2]"
ORDER_ADDRESS = ROOT + "MainProvision[1]/Chapter[9]/Article[3]"
PARAGRAPH_SENTENCE = "/Paragraph[{paragraph}]/ParagraphSentence[1]/Sentence[{sentence}]"


def raw_edition(root, archive, db, spec):
    revision, expected = spec
    raw, checksum = source_bytes(root, archive, db, revision)
    inventory = db.execute("SELECT revision,asof,status,repeal FROM inventory WHERE law=?", (revision[:15],)).fetchone()
    if checksum != expected or inventory != (revision, "2026-12-08", "CurrentEnforced", "None"):
        raise ValueError(f"Expected the reviewed current e-Gov edition {revision}")
    _, nodes, sentences = independent(raw)
    provenance = {"revision": revision, "sha256": expected, "asof": inventory[1], "status": inventory[2],
                  "edition_date_label": revision[16:24],
                  "url": f"https://laws.e-gov.go.jp/law/{revision[:15]}/{revision[16:]}"}
    return provenance, nodes, sentences


def article(path, printed, nodes, sentences):
    if nodes.get(path) != ("Article", printed, 0, 0, 0):
        raise ValueError(f"Expected active Article {printed} at {path}")
    return [{"path": key, "text": text} for key, text in sentences.items() if key.startswith(path + "/")]


def extract_schedules(text):
    return [[int(number(value)) for value in match.groups() if value]
            for match in SCHEDULE_REFERENCE.finditer(text)]


def project(root, db, baseline, *, offline):
    index = json.loads(baseline.read_bytes())
    if digest(root / "bulk.zip") != index["bulk_sha256"]:
        raise ValueError("The archive differs from the appendix audit snapshot")
    path = ORDINANCE_ADDRESS + PARAGRAPH_SENTENCE.format(paragraph=2, sentence=1)
    reference, = [row for row in index["named_exceptions"] if row["revision"] == ORDINANCE[0] and row["path"] == path
                  and row["quote"] == "別表第一" and row["target_revision"] == ACT[0]]
    with ZipFile(root / "bulk.zip") as archive:
        ordinance, ordinance_nodes, ordinance_sentences = raw_edition(root, archive, db, ORDINANCE)
        order, order_nodes, order_sentences = raw_edition(root, archive, db, ORDER)
        act, act_nodes, _ = raw_edition(root, archive, db, ACT)
        implementing, _, implementing_sentences = raw_edition(root, archive, db, IMPLEMENTING_RULE)
    detail, detail_source = get_json(root, "detail/lawDetail", {"lawId": COMMENCEMENT_NDL}, offline=offline)
    links, link_source = get_json(root, "detail/relationUrl", {"lawId": COMMENCEMENT_NDL}, offline=offline)
    detail_row, = detail["data"]
    if (detail_row["law_id"], detail_row["law_no_str"], detail_row["law_nm"]) != (
            COMMENCEMENT_NDL, "平成4年政令第390号", "国際観光ホテル整備法の一部を改正する法律の施行期日を定める政令"):
        raise ValueError("The NDL commencement order record differs from the reviewed citation")
    archived_order = [link["disp_uri"] for link in links["relation_url_law_list"]
                      if link["site_nm"] == "国立公文書館デジタルアーカイブ"]
    inserted, inserted_source = house_document(root, OLD_ENACTMENT[0], offline=offline,
                                               expected=OLD_ENACTMENT[1], expanded_layout=True)
    amended, amended_source = house_document(root, AMENDMENT[0], offline=offline,
                                             expected=AMENDMENT[1], expanded_layout=True)
    insertion_docs = {anchor: inserted.paragraphs[inserted.at(anchor)][1] for anchor in
                      ("CA00020", "CA00021", "CA00031", "CA00032", "DA00035", "DA00037", "DA00038")}
    deletion_text = amended.paragraphs[amended.at("CA00223")][1]
    deletion = DELETE.fullmatch(deletion_text)
    if deletion is None:
        raise ValueError("The retained enactment does not explicitly delete a schedule range")
    endpoints = [int(number(value)) for value in deletion.groups()]
    ordinance_article = article(ORDINANCE_ADDRESS, "44", ordinance_nodes, ordinance_sentences)
    order_article = article(ORDER_ADDRESS, "27", order_nodes, order_sentences)
    source_text = ordinance_sentences[path]
    start, stop = reference["span"]
    order_clause = order_sentences[ORDER_ADDRESS + PARAGRAPH_SENTENCE.format(paragraph=3, sentence=2)]
    targets = extract_schedules(source_text)
    order_targets = extract_schedules(order_clause)
    direct_appendices = [key for key in act_nodes if DIRECT_APPENDIX.fullmatch(key) and not any(act_nodes[key][2:])]
    commencement_path = ROOT + "SupplProvision[1]/Article[1]" + PARAGRAPH_SENTENCE.format(paragraph=1, sentence=1)
    commencement = implementing_sentences[commencement_path]
    japanese_date = re.search(rf"の施行の日（(平成{NUM}年{NUM}月{NUM}日)）から施行する。\Z", commencement)
    effective_date = announcement_date(japanese_date[1]) if japanese_date else None
    if (reference["status"] != "displayed-appendix-name-absent" or reference["source_sha256"] != ordinance["sha256"]
            or reference["target_sha256"] != act["sha256"] or source_text[start:stop] != reference["quote"]
            or targets != [[1, 7, 2], [3, 4, 3]] or [values[0] for values in order_targets] != [1, 3]
            or extract_schedules(insertion_docs["DA00038"]) != targets or endpoints != [1, 3]
            or direct_appendices or effective_date != "1993-04-01"
            or "平成四年法律第六十四号" not in commencement):
        raise ValueError("The retained published amendment, source references or displayed targets differ")
    title = "国際観光ホテル整備法の一部を改正する法律"
    statute_block = amended.paragraphs[amended.at("AA00001"):amended.at("DA00224")]
    transition_block = amended.paragraphs[amended.at("DA00224"):amended.at("DB00245")]
    if statute_block[-1] != ("CA00223", deletion_text) or not any(title in line for _, line in statute_block[:3]):
        raise ValueError("The complete retained 1992 enacting block has unexpected boundaries")
    return {"index_report_sha256": digest(baseline), "bulk_sha256": index["bulk_sha256"],
            "finding": "references-to-schedules-retained-after-explicit-deletion",
            "ordinance": {"edition": ordinance, "article": ordinance_article, "index_reference": reference,
                          "express_schedule_addresses": targets},
            "delegating_order": {"edition": order, "article": order_article, "express_schedule_addresses": order_targets},
            "current_act": {"edition": act, "active_direct_appendix_paths": direct_appendices},
            "creation": {"house_source": inserted_source, "clauses": insertion_docs},
            "deletion": {"house_source": amended_source, "enacting_block": statute_block,
                         "relevant_supplementary_block": transition_block, "deletion_anchor": "CA00223",
                         "deletion_text": deletion_text, "schedule_interval": endpoints},
            "commencement": {"date": effective_date, "implementing_rule": implementing, "path": commencement_path,
                             "text": commencement, "date_basis": "published implementing rule states the date",
                             "related_commencement_order_index": {"title": detail_row["law_nm"],
                                 "announcement": detail_row["announcement_disp"], "detail_source": detail_source,
                                 "links_source": link_source, "archive_urls": archived_order}},
            "legal_applicability": "unverified",
            "limitations": ["the surviving ministerial and cabinet references operate in historical Okinawa registration contexts",
                            "the date is observed in the implementing rule; the separately indexed commencement order text is not replayed",
                            "the 1992 transitional provisions and delegation are recorded without deciding preservation for a particular case"]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "finding": report["finding"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    start, last = report["deletion"]["schedule_interval"]
    ordinance = report["ordinance"]
    targets = lean_list([row[0] for row in ordinance["express_schedule_addresses"]], str)
    current = lean_list(report["current_act"]["active_direct_appendix_paths"], lean_string)
    date = int(report["commencement"]["date"].replace("-", ""))
    ministry_date = int(ordinance["edition"]["edition_date_label"])
    cabinet_date = int(report["delegating_order"]["edition"]["edition_date_label"])
    lean = f"""namespace {NAMESPACE}

theorem cert_{identifier} :
  ({targets} : List Nat).all (fun schedule => decide ({start} ≤ schedule ∧ schedule ≤ {last})) = true ∧
  ({current} : List String).isEmpty = true ∧
  decide ({date} < {ministry_date} ∧ {date} < {cabinet_date}) = true := ⟨rfl, rfl, rfl⟩
#print axioms cert_{identifier}

end {NAMESPACE}
""".encode()
    return lean, {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    for name in ("index-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = project(args.data, db, args.index_report, offline=args.offline)
    lean, bindings = generate(report)
    body = json_bytes(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(body).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    outputs = (args.output, body), (args.lean_output, lean), (args.proof_manifest, manifest)
    if args.verify and any(path.read_bytes() != expected for path, expected in outputs):
        raise ValueError("The Okinawa hotel appendix replay differs from the retained evidence")
    with TemporaryDirectory() as temporary:
        source = Path(temporary) / "OkinawaHotelAppendixCertificates.lean"
        source.write_bytes(lean)
        valid, diagnostic = check(source, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, expected in outputs:
            write_atomic(path, expected)
    print("Replayed the published schedule deletion and one axiom-free structural certificate", flush=True)


if __name__ == "__main__":
    main()
