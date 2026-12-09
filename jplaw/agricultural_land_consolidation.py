"""Replay three same-day citation discrepancies around the 2020 agricultural reform."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory

from .asof_probe import read_asof_body
from .audit import independent
from .dated_enactment import xml_record
from .enactment_replay import replay
from .enactments import house_document
from .ndl_history import get_json
from .numbered_article import ARTICLE_PATH, xml_article
from .prove import check, lean_list, lean_string
from .source import digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.AgriculturalLandConsolidation"
TARGET = "355AC0000000065"
COOP = "322AC0000000132"
TAX = "325AC0000000226"
TARGET_ART = "11_14"
COOP_ART = "11_50"
TAX_ART = "73_27_6"
PHASED = "501AC0000000012"
TAX_PHASED = "431AC0000000002"
PREVIOUS = "2020-03-31"
EFFECTIVE = "2020-04-01"
CITE = "昭和五十五年法律第六十五号）第十一条の十四"
SUB_SECTION = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[2]/Section[3]"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
PUBLICATIONS = {
    "consolidation": ("19820190524012.htm", "1e6a6cd6dbb81999e6093f9a7c1a3fe4bcc68a8b03a26f8f1e0ddefa6694bff1"),
    "tax": ("19820190329002.htm", "d2c3082d957759643ceec3ad9dd4ff3dce8bb37004fbb08cf06ae8d19a4effb8"),
}
ASOF = {
    TARGET: [
        ("355AC0000000065_20191101_501AC0000000012", "4749ca578fbe8c8ce346a5b32600ca76f0418707887ab80d4b187202d51eeacd"),
        ("355AC0000000065_20200401_501AC0000000012", "de4e2151d0b099fac246ced4d5524eb6d29491b2593aaa9dce626ff5b19259eb"),
    ],
    COOP: [
        ("322AC0000000132_20191214_501AC0000000037", "3e8cab7bb77a36966ebcdde15d02e7bb9909286fa372bacbe1fff7a671285537"),
        ("322AC0000000132_20200401_502AC0000000008", "3b4de787f920caf1445f0f46441f4528742d1a7c11b320da9eeb620c5f5a9588"),
    ],
    TAX: [
        ("325AC0000000226_20200101_431AC0000000002", "37406341d2bb24a4ea300377f38b4e3a9d44a659f3dfc46ec24ae77bb5792012"),
        ("325AC0000000226_20200401_502AC0000000005", "18f8a2890f03939b78f88fea6883e90bc215fd82983b0f8583bed34fa1b5c213"),
    ],
}
AMENDING_EDITIONS = {
    COOP: ("322AC0000000132_20200401_501AC0000000012", "823d8998d4e52e80d3cd9c4a4dcf9353d73ce947b275fa9f340cdc4c503dd88d"),
    TAX: ("325AC0000000226_20200401_431AC0000000002", "0868f3cee466c265e7175de9b7c191b335c03256d6d4f5407e09a98eef404bbc"),
}
DATE_ORDER_ID = "0000149555"
DATE_ORDER_TITLE = "農地中間管理事業の推進に関する法律等の一部を改正する法律の施行期日を定める政令"
ANNUAL_URL = "https://www.maff.go.jp/j/pr/annual/attach/pdf/r01mokuzi-6.pdf"
ANNUAL_SHA = "ec9d18d3a954e0ea92385735ce7637b055154159b52d19f833097eda19bf4166"
ANNUAL_QUOTE = "なお、令和元年度に成立した改正農地バンク法の施行により、農地利用集積円滑化事業は令和元年度末をもって廃止された（一部経過措置あり）。"
QUOTED_BODY = r"(?:[^「」]|「[^「」]*」)+"
TAX_DELETE = re.compile(rf"「({QUOTED_BODY})」及び「({QUOTED_BODY})」を削り、")
TAX_CHANGE = re.compile(
    rf"「(?P<old>{QUOTED_BODY})」(?:を「(?P<new>{QUOTED_BODY})」に(?:改め)?|を削り|の下に「(?P<insert>{QUOTED_BODY})」を加え)"
)


def row(document, ref):
    return document.paragraphs[document.at(ref)]


def implementation_report(root, *, offline):
    archive = root / "farm-consolidation" / "maff-annual-2019-ch7.pdf"

    def check_hash(path):
        if digest(path) != ANNUAL_SHA:
            raise ValueError("The Ministry's published annual report differs")

    if not archive.exists():
        if offline:
            raise FileNotFoundError(archive)
        fetch(ANNUAL_URL, archive, check_hash)
    check_hash(archive)
    # Read the left column of the double-column PDF in publication order.
    column = run(["pdftotext", "-r", "72", "-f", "5", "-l", "5", "-x", "0", "-y", "0", "-W", "299", "-H", "843",
                  "-layout", str(archive), "-"], capture_output=True, check=True).stdout.decode()
    if "".join(column.split()).count(ANNUAL_QUOTE) != 1:
        raise ValueError("The retrospective FY-end statement is missing")
    return {"url": ANNUAL_URL, "sha256": ANNUAL_SHA, "archive": str(archive.relative_to(root)),
            "pdf_page": 5, "quote": ANNUAL_QUOTE}


def tax_substitutions(line):
    heading, start, tail = line.partition("、同条第一項中")
    text, end, second = tail.partition("、同条第二項中")
    first = TAX_DELETE.match(text)
    if (heading != "第七十三条の二十七の六の見出し中「農地利用集積円滑化団体等」を「農地中間管理機構」に改め"
            or not start or not end or first is None or not second.endswith("に改める。")):
        raise ValueError("The tax paragraph is not delimited by its published heading and paragraph 2")
    edits = [(old, "") for old in first.groups()]
    tail = text[first.end():]
    while tail:
        match = TAX_CHANGE.match(tail)
        if match is None:
            raise ValueError("Unsupported substitution in the published tax paragraph")
        old, new, inserted = match.group("old", "new", "insert")
        edits.append((old, old + inserted if inserted else new or ""))
        tail = tail[match.end():]
        if tail.startswith("、"):
            tail = tail.removeprefix("、")
        elif tail:
            raise ValueError("Unconsumed text after the published tax edit")
    return edits


def promulgated(root, *, offline):
    records = {}
    for kind, (name, checksum) in PUBLICATIONS.items():
        records[kind] = house_document(root, HOUSE + name, expected=checksum, offline=offline, expanded_layout=True)
    farm, primary = records["consolidation"]
    tax, secondary = records["tax"]
    farm_heading, deletion, phase = (row(farm, anchor) for anchor in ("CA00043", "CA00053", "DA00134"))
    coop_heading, coop_edit = (row(farm, anchor) for anchor in ("DA00165", "DA00167"))
    tax_edit, tax_phase, tax_savings, taxing_transfer = (row(tax, anchor) for anchor in
                                                       ("CA00614", "DA00809", "DA00833", "CA00624"))
    if (not farm_heading[1].startswith("第二条　農業経営基盤強化促進法（昭和五十五年法律第六十五号）")
            or deletion[1] != "第二章第三節を削る。"
            or "同法第二章第三節を削る改正規定" not in phase[1]
            or not phase[1].startswith("二　") or "附則第十二条、第十三条及び第十五条から第十八条までの規定" not in phase[1]
            or not coop_heading[1].startswith("第十二条　農業協同組合法（昭和二十二年法律第百三十二号）")
            or coop_edit[1] != "第十一条の五十第一項第二号を削り、同項第三号中「前二号」を「前号」に改め、同号を同項第二号とする。"
            or not tax_phase[1].startswith("十三　第三条中地方税法第七十三条の二十七の六の改正規定")
            or not tax_phase[1].endswith("農地中間管理事業の推進に関する法律等の一部を改正する法律（令和元年法律第十二号）附則第一条第二号に掲げる規定の施行の日")
            or "施行の日以後の同項に規定する土地の取得" not in tax_savings[1]
            or "なお従前の例による。" not in tax_savings[1]
            or "改正前の農業経営基盤強化促進法第十一条の十四" not in taxing_transfer[1]):
        raise ValueError("The published deletion, consequential edits, or concurrent commencement scope differs")
    detail, order_source = get_json(root, "detail/lawDetail", {"lawId": DATE_ORDER_ID}, offline=offline)
    order, = detail["data"]
    if order["law_nm"] != DATE_ORDER_TITLE or order["announcement_disp"] != "令和元年9月11日政令第101号":
        raise ValueError("The official index does not identify the delegated-date order")
    return {
        "consolidation": {"source": primary, "main_heading": farm_heading, "deletion": deletion, "phase": phase,
                          "cooperative_heading": coop_heading, "cooperative_edit": coop_edit,
                          "former_entity_savings_and_succession": [[a, b] for a, b in farm.section("DA00139", "DB00146")]},
        "tax": {"source": secondary, "directive": tax_edit, "phase": tax_phase, "acquisition_savings": tax_savings,
                "former_entity_transfer": taxing_transfer, "edits": tax_substitutions(tax_edit[1])},
        "date_order": {**order_source, "announcement": order["announcement_disp"], "title": DATE_ORDER_TITLE},
        "ministry_implementation_report": implementation_report(root, offline=offline),
    }


def dates(root, law, *, offline):
    results = []
    for day, (expected, checksum) in zip((PREVIOUS, EFFECTIVE), ASOF[law], strict=True):
        raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
        if revision != expected or sha256(raw).hexdigest() != checksum:
            raise ValueError("The authoritative date selector does not reproduce the pinned choice")
        results.append((raw, {"date": day, "revision": revision, "url": url, "sha256": checksum}))
    return results


def exact(root, revision, checksum, *, offline):
    raw, source = xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
    return raw, {key: value for key, value in source.items() if key != "archive"}


def legal_nodes(raw, article):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    address, = [path for path, node in nodes.items() if node == ("Article", article, 0, 0, 0)
                and ARTICLE_PATH.fullmatch(path)]
    para, = [path for path, node in nodes.items() if node == ("Paragraph", "1", 0, 0, 0)
             and path.rsplit("/", 1)[0] == address]
    return nodes, sentences, para


def tax_paragraph(raw):
    _, sentences, para = legal_nodes(raw, TAX_ART)
    source, = [path for path in sentences if path == para + "/ParagraphSentence[1]/Sentence[1]"]
    return {"path": source, "text": sentences[source]}


def enacted_transfer(raw, directive):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    scope = "/Law[1]/LawBody[1]/SupplProvision[1]"
    article, = [path for path, info in nodes.items() if info == ("Article", "10", 0, 0, 0)
                and path.rsplit("/", 1)[0] == scope]
    paragraph, = [path for path, info in nodes.items() if info == ("Paragraph", "6", 0, 0, 0)
                  and path.rsplit("/", 1)[0] == article]
    address = paragraph + "/ParagraphSentence[1]/Sentence[1]"
    published = directive.removeprefix("６　")
    if published == directive or sentences[address] != published or any(nodes[address][2:]):
        raise ValueError("The published transitional tax exemption differs from the selected XML")
    return {"path": address, "address": ["10", "6"], "xml_text": sentences[address], "published_text": published}


def target_replay(root, *, offline):
    previous, current = dates(root, TARGET, offline=offline)
    old_article = xml_article(previous[0], TARGET_ART)
    _, before, _ = independent(previous[0])
    _, after, _ = independent(current[0])
    expected = ["11_11", "11_12", "11_13", "11_14", "11_15"]
    section = [(path, node[1]) for path, node in before.items() if path.rsplit("/", 1)[0] == SUB_SECTION
               and node[0] == "Article" and not any(node[2:])]
    selected_paths = [path for path, node in after.items() if node[0] == "Article" and node[1] in expected
                      and ARTICLE_PATH.fullmatch(path)]
    if ([number for _, number in section] != expected or SUB_SECTION in after
            or selected_paths or not current[1]["revision"].endswith("_" + PHASED)):
        raise ValueError("The dated original Section 3 deletion does not reproduce in raw XML")
    return {"previous": previous[1], "selected": current[1], "section_path": SUB_SECTION,
            "removed_articles": [{"path": path, "article": number} for path, number in section],
            "former_article_11_14": old_article, "selected_article_paths": selected_paths}


def intermediate_sources(root, cases, target, *, offline):
    if sorted(row["revision"].split("_")[0] for row in cases) != sorted([COOP, TAX, TAX]):
        raise ValueError("The original three source pairs must all be included")
    evidence = []
    for ref in cases:
        law = ref["revision"].split("_")[0]
        reported, = ref["new_nonpresent_targets"]
        raw, source = exact(root, ref["revision"], ref["source_sha256"], offline=offline)
        nodes, sentences, para = legal_nodes(raw, COOP_ART if law == COOP else TAX_ART)
        path = ref["path"]
        first, last = ref["span"]
        expected_path = para + ("/Item[2]/ItemSentence[1]/Sentence[1]" if law == COOP else "/ParagraphSentence[1]/Sentence[1]")
        if (ref["asof"] != EFFECTIVE or ref["quote"] != CITE or ref["address"] != [TARGET_ART, "", ""]
                or reported["status"] != "address-absent" or reported["paths"]
                or reported["revision"] != target["selected"]["revision"] or reported["source_sha256"] != target["selected"]["sha256"]
                or path != expected_path or sentences[path][first:last] != CITE or any(nodes[path][2:])):
            raise ValueError("The candidate or exact source span disagrees with its raw edition")
        evidence.append({"reference": ref, "source": source, "text": sentences[path],
                         "status": "reference-present-in-exact-same-day-source-version"})
    return evidence


def cooperative_replay(root, intermediate, *, offline):
    previous, current = dates(root, COOP, offline=offline)
    phased_raw, phased = exact(root, *AMENDING_EDITIONS[COOP], offline=offline)
    units = [xml_article(raw, COOP_ART) for raw in (previous[0], phased_raw, current[0])]
    members = [[item for item in body if len(item["address"]) == 2 and item["address"][0] == "1"] for body in units]
    former, amended, selected = members
    projected = [former[0]["text"], former[2]["text"].replace("前二号", "前号", 1)]
    if ([[item["address"][1] for item in group] for group in members] != [["1", "2", "3"], ["1", "2"], ["1", "2"]]
            or former[1]["text"] != intermediate["text"] or former[2]["text"].count("前二号") != 1
            or projected != [r["text"] for r in amended] or amended != selected
            or any(CITE in unit["text"] for unit in selected)):
        raise ValueError("Deleting and moving the cooperative items does not reproduce the official day")
    return {"before": previous[1], "amendment_stage": phased, "selected": current[1], "former_items": former,
            "selected_items": selected, "deleted_item": former[1], "projected_item_prose": projected}


def property_tax_replay(root, cases, publication, *, offline):
    previous, current = dates(root, TAX, offline=offline)
    phased_raw, phased = exact(root, *AMENDING_EDITIONS[TAX], offline=offline)
    before, amended, selected = (tax_paragraph(raw) for raw in (previous[0], phased_raw, current[0]))
    changes, edits = replay({("1",): before}, {"H31/2 Art 3": [(("1",), old, new) for old, new in publication["edits"]]})
    if (any(case["text"] != before["text"] for case in cases) or changes[("1",)] != amended["text"]
            or amended != selected or CITE in selected["text"] or not phased["revision"].endswith("_" + TAX_PHASED)):
        raise ValueError("The complete property tax edit does not reproduce the selected day")
    return {"before": {**before, "source": previous[1]}, "amendment_stage": {**amended, "source": phased},
            "selected": {**selected, "source": current[1]}, "substitutions": edits, "replayed": changes[("1",)],
            "explicit_former_law_transfer": enacted_transfer(current[0], publication["former_entity_transfer"][1])}


def evaluate(root, cohort, *, offline):
    input_report = json.loads(cohort)
    pub = promulgated(root, offline=offline)
    target = target_replay(root, offline=offline)
    intermediate = intermediate_sources(root, input_report["references"], target, offline=offline)
    coop, = [row for row in intermediate if row["source"]["revision"].startswith(COOP)]
    return {
        "source_cohort_sha256": sha256(cohort).hexdigest(), "publications": pub, "target": target,
        "same_day_intermediate_sources": intermediate, "cooperative": cooperative_replay(root, coop, offline=offline),
        "local_tax": property_tax_replay(root, [row for row in intermediate if row is not coop], pub["tax"], offline=offline),
        "disposition": "same-day-source-editions-precede-the-consequential-edit-for-these-provisions",
        "pairs_reviewed": len(intermediate), "positive_legal_defects": 0, "legal_applicability": "unverified",
        "limits": ["The identified Cabinet Order's original commencement text is unverified.",
                   "Exact e-Gov responses establish the edition boundary. The Ministry report independently identifies the FY-end phase.",
                   "Former land purchase, lease, qualifications, and transfers have distinct savings in the published statute.",
                   "The tax acquisition boundary and the transfer exemption are distinct from general current article text."],
    }


def generate(report):
    fingerprints = sha256(json_bytes(report)).hexdigest()
    section = lean_list(report["target"]["removed_articles"], lambda row: row["article"][3:])
    coop = report["cooperative"]
    stated = lean_list(coop["selected_items"], lambda r: lean_string(r["text"]))
    predicted = lean_list(coop["projected_item_prose"], lean_string)
    tax = report["local_tax"]
    transfer = tax["explicit_former_law_transfer"]
    before = tax["before"]["source"]["date"].replace("-", "")
    current = tax["selected"]["source"]["date"].replace("-", "")
    cutoff = report["target"]["selected"]["date"].replace("-", "")
    claims = {
        "removed-section-addresses": (f"({section} : List Nat).contains 14 = true ∧ ([] : List String) = "
                                       f"{lean_list(report['target']['selected_article_paths'], lean_string)}", "⟨rfl, rfl⟩"),
        "cooperative-two-items-after-replay": (f"({predicted} : List String) = {stated}", "rfl"),
        "tax-edition-equals-published-replay": (f'{lean_string(tax["replayed"])} = {lean_string(tax["selected"]["text"])}', "rfl"),
        "tax-acquisition-boundaries": (f"decide ({before} < {cutoff}) = true ∧ "
                                       f"decide ({current} < {cutoff}) = false", "⟨rfl, rfl⟩"),
        "explicit-former-law-transfer": (
            f'{lean_string(transfer["published_text"])} = {lean_string(transfer["xml_text"])}', "rfl"),
    }
    parts, bindings = [], {}
    for name, (statement, proof) in claims.items():
        binding = {"report_sha256": fingerprints, "claim": name}
        certificate = sha256(json_bytes(binding)).hexdigest()
        bindings[certificate] = binding
        parts.append(f"theorem cert_{certificate} :\n  {statement} := {proof}\n#print axioms cert_{certificate}")
    return (f"namespace {NAMESPACE}\n\n" + "\n\n".join(parts) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--cohort", type=Path, default=Path("evidence/agricultural-land-consolidation-source-cases.json"))
    parser.add_argument("--output", type=Path, default=Path("evidence/agricultural-land-consolidation.json"))
    parser.add_argument("--lean-output", type=Path, default=Path("evidence/cases/AgriculturalLandConsolidation.lean"))
    parser.add_argument("--proof-manifest", type=Path, default=Path("evidence/agricultural-land-consolidation-certificates.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, args.cohort.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"bindings": bindings, "namespace": NAMESPACE, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The official-source replay does not match retained evidence")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["pairs_reviewed"], "reviewed raw absence pairs;", len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
