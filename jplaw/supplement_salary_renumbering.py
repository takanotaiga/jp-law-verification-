"""Replay the published renumberings of the 2004 salary Act's supplementary Paragraph 4."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .counted_supplement import supplement_attributes
from .dated_enactment import xml_record
from .enactment_replay import replay
from .enactments import house_document
from .legacy_egov import captures
from .legacy_location import project as legacy_project
from .ndl_history import announcement_date, get_json, law_number_key
from .numbered_article import archive_article, xml_article
from .phased_amendment import speech_evidence
from .prove import check, lean_string
from .source import digest, json_bytes, write_atomic
from .supplement_salary_amendment_replay import (
    AMENDMENT, TARGET, amendment_stages, instruction, read_enactment,
)


NAMESPACE = "JPVerify.SalarySupplementRenumbering"
SPEECH = {"id": "117104024X02320090331_014",
          "sha256": "2c3f33e2ecfdf9a2d8ab751381b74bdb7e61d13a751c3e2fe1cb978df72e4f54",
          "quote": "国家公務員退職手当法等の一部を改正する法律（平成二十年法律第九十五号）が施行される本年四月一日"}
ORDER_NDL = "0000116903"
ORDER_TITLE = "国家公務員退職手当法等の一部を改正する法律の施行期日を定める政令"
HOUSE_2008 = (95, "17020081226095.htm", "2c03b2b1a4a1dffc89bdff8e7e28d37f5cf394b1d2e272e90041e3e1c1fd7b6c")
HOUSE_2014 = (107, "18720141119107.htm", "b90e26eb88e3d896618f95b950e33108676913648e665fc40d5e2a0b053cfbf4")
HOST = {"title": "国家公務員退職手当法", "announcement": "昭和28年8月8日法律第182号", "promulgated": "1953-08-08"}
LEGACY_PATH = "/htmldata/S28/S28HO182.html"
WINDOW = {"from": "20060601", "through": "20150731", "captures": [
    {"timestamp": "20060622202617", "sha256": "84bdc49ad003841ceafee9f8b1e9d00f8fa5225335bdbee20b3b40a735a13a99"},
    {"timestamp": "20100203233916", "sha256": "8529a2d14b8df414783e4506ff5748cf240e3da7a6d6afdc50035aa732a47b68"},
    {"timestamp": "20130120055306", "sha256": "5dafca715a082187e3e83f442e968d03a9b99d48a7200d64501ce70723f47095"},
    {"timestamp": "20150627064400", "sha256": "b925dbf6d6b8536c0b42b194380642b6f42d8d37d41c168ca6fb24a7f5c4a46b"},
]}
XML_EDITIONS = [
    {"revision": "328AC1000000182_20170401_429AC0000000014",
     "sha256": "e138b0f993d0c92cbe09fa109d1fcf0071a51b3926dad66fe6a751d5205d2bda"},
    {"revision": "328AC1000000182_20251001_506AC1000000080",
     "sha256": "34908bd38318d97ca597d8b455216f0e972d048532f2c9a1c424f33c0e83c48c"},
]
TIP_ARTICLE = "第二条の"
TIP_ITEM = "第六条の四第四項第"
CHAIN = (("3", "三"), ("4", "六"), ("4", "六"), ("4", "五"))
LEGACY_HEADING = re.compile(r'<A NAME="(5[0-9]{78})"><B>附　則　（([^）]+)）(?:　抄)?</B></A>', re.I)
LEGACY_PARAGRAPH = re.compile(
    r'<DIV class="arttitle">（国家公務員退職手当法の一部改正に伴う経過措置）</DIV>'
    r'\s*<DIV class="item"><B>４</B>\s*([^<]+?)\s*</DIV>', re.I)


def row(document, anchor):
    return document.paragraphs[document.at(anchor)]


def amendment_block(document, start, replacement, next_heading, article):
    entries = document.section(start, next_heading)
    if entries != [(start, f"第{article}条　{TARGET}"), row(document, replacement)]:
        raise ValueError("The complete published amendment block must target the salary Act")
    paragraph, edits = instruction(entries[1][1])
    if paragraph != 4:
        raise ValueError("The published amendment does not target supplementary Paragraph 4")
    return entries, [((paragraph,), old, new) for old, new in edits]


def new_stages(root, *, offline):
    first, old, _ = read_enactment(root, *HOUSE_2008, offline=offline)
    second, new, _ = read_enactment(root, *HOUSE_2014, offline=offline)
    old_block, old_edits = amendment_block(first, "DA00169", "DA00170", "DB00171", "六")
    new_block, new_edits = amendment_block(second, "DA00012", "DA00013", "DA00014", "四")
    old_main = [row(first, anchor) for anchor in ("CA00003", "CA00007", "CA00023")]
    new_main = [row(second, anchor) for anchor in ("CA00002", "CA00003")]
    if (not old_main[0][1].startswith("第一条　国家公務員退職手当法（昭和二十八年法律第百八十二号）")
            or not old_main[1][1].startswith("第二条の三を第二条の四とし、")
            or not old_main[2][1].startswith("第六条の四第四項第三号を同項第六号とし、")
            or not new_main[0][1].startswith("国家公務員退職手当法（昭和二十八年法律第百八十二号）")
            or "同項第六号中「百分の六」を「百分の八」に改め" not in new_main[1][1]
            or not new_main[1][1].endswith("同号を同項第五号とする。")):
        raise ValueError("The main Act renumberings do not match the consequential amendments")
    old_dates = first.section("DA00152", "DB00155")
    fixed = row(second, "DA00006")
    date_clause = re.fullmatch(
        r"第一条　この法律は、(平成二十七年四月一日)から施行する。ただし、附則第三条の規定は、公布の日から施行する。",
        fixed[1])
    if (not old_dates[0][1].startswith("第一条　この法律は、公布の日から起算して六月を超えない範囲内において政令で定める日")
            or [entry[1].split("の規定", 1)[0] for entry in old_dates[1:]] != ["一　附則第十八条", "二　附則第二十条"]
            or date_clause is None):
        raise ValueError("Unexpected scope or exceptions in the printed commencement provisions")
    speech = speech_evidence(root, SPEECH, offline=offline)
    detail, order_source = get_json(root, "detail/lawDetail", {"lawId": ORDER_NDL}, offline=offline)
    order, = detail["data"]
    if (order["law_id"] != ORDER_NDL or order["law_nm"] != ORDER_TITLE
            or order["announcement_disp"] != "平成21年3月31日政令第75号" or speech["date"] != "2009-03-31"):
        raise ValueError("The numbered implementing order and the dated Diet testimony do not match")
    return [
        ({"id": "H20/95 supplementary Art 6", "publication": old, "published_block": old_block,
          "main_act_edits": old_main, "commencement_date": speech["date"][:4] + "-04-01",
          "commencement_basis": "delegated date confirmed in contemporaneous Diet proceedings",
          "published_commencement": old_dates, "diet_confirmation": speech,
          "implementing_order_catalogue": {**order_source, "announcement": order["announcement_disp"], "title": ORDER_TITLE},
          "savings": row(first, "DA00156")}, old_edits),
        ({"id": "H26/107 supplementary Art 4", "publication": new, "published_block": new_block,
          "main_act_edits": new_main, "commencement_date": announcement_date(date_clause[1]),
          "commencement_basis": "general fixed date in the published Act", "published_commencement": [fixed],
          "savings": row(second, "DA00008")}, new_edits),
    ]


def old_display(raw, stage):
    markup = raw.decode("cp932")
    headings = list(LEGACY_HEADING.finditer(markup))
    index, = [i for i, entry in enumerate(headings) if law_number_key(entry[2]) == AMENDMENT]
    extract = markup[headings[index].end():headings[index + 1].start()]
    body, = LEGACY_PARAGRAPH.findall(extract)
    article_suffix, item_japanese = stage
    item = {"三": "3", "六": "6", "五": "5"}[item_japanese]
    address = "2_" + article_suffix
    article = legacy_project(raw, HOST, [address, "1", ""], inline_subitems=True)
    item_view = legacy_project(raw, HOST, ["6_4", "", ""], inline_subitems=True)
    total, = archive_article(article, address)
    adjustments = [unit for unit in archive_article(item_view, "6_4") if unit["address"][:2] == ["4", item]]
    if (not adjustments or not adjustments[0]["text"].startswith("次のいずれかに該当する者")
            or len(adjustments) != 3 or adjustments[0]["label"] != item_japanese):
        raise ValueError("The numbered main-act item or its subitems are missing")
    return {"heading_anchor": headings[index][1], "printed_enactment": headings[index][2],
            "text": body.strip(), "latest_amendment": article["latest_amendment"],
            "total_article": total, "adjustment_item": adjustments}


def xml_supplement(raw, revision):
    scope, = [scope for scope, attrs in supplement_attributes(raw, revision).items()
              if attrs["amend_law_num"] and law_number_key(attrs["amend_law_num"]) == AMENDMENT]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    paths = [path for path, info in nodes.items() if path.rsplit("/", 1)[0] == scope
             and info == ("Paragraph", "4", 0, 0, 0)]
    path, = paths
    direct = re.compile(re.escape(path) + r"/ParagraphSentence\[1\]/Sentence\[\d+\]")
    source = [p for p in sentences if direct.fullmatch(p) and nodes[p][0] == "Sentence"
              and nodes[p][1] in {"", "1"} and not any(nodes[p][2:])]
    if len(source) != 1:
        raise ValueError("Paragraph 4 must contain one directly comparable XML sentence")
    total, = xml_article(raw, "2_4")
    items = [unit for unit in xml_article(raw, "6_4") if unit["address"][:2] == ["4", "5"]]
    if len(items) != 3:
        raise ValueError("The current XML does not reproduce the adjustment item and both subitems")
    return {"path": path, "sentence_path": source[0], "text": sentences[source[0]],
            "total_article": total, "adjustment_item": items}


def evaluate(root, baseline_bytes, *, offline):
    baseline = json.loads(baseline_bytes)
    source = baseline["original_publication"]
    original, original_source = house_document(root, source["url"], expected=source["sha256"], offline=offline,
                                               expanded_layout=True)
    original_line = row(original, "DA00085")
    token = re.fullmatch(r"[４4]　(.+)", original_line[1])
    if token is None or baseline["amendment"] != AMENDMENT:
        raise ValueError("The anchored original publication does not supply Paragraph 4")
    previous_stages, patches = amendment_stages(root, offline=offline)
    old_stages = [(stage, patches[stage["id"]]) for stage in previous_stages if stage["target_paragraphs"] == [4]]
    staged = sorted([*old_stages, *new_stages(root, offline=offline)], key=lambda s: s[0]["commencement_date"])
    body = token[1]
    stages = []
    for stage, edits in staged:
        after, replayed = replay({(4,): {"text": body}}, {stage["id"]: edits})
        stages.append({**stage, "before_text": body, "after_text": after[(4,)], "replayed_edits": replayed})
        body = after[(4,)]
    if len(stages) != len(CHAIN):
        raise ValueError("Unexpected number of independently dated amendment stages")
    displays = []
    for (raw, evidence), stage, coordinate in zip(captures(root, LEGACY_PATH, WINDOW, offline=offline),
                                                  stages, CHAIN, strict=True):
        comparison = old_display(raw, coordinate)
        suffix, item = coordinate
        if (comparison["text"] != stage["after_text"] or "同法" + TIP_ARTICLE + {"3": "三", "4": "四"}[suffix] not in comparison["text"]
                or TIP_ITEM + item + "号" not in comparison["text"]
                or evidence["captured_utc"][:10] < stage["commencement_date"]):
            raise ValueError("The archived display does not reproduce the cited targets and exact amended text")
        displays.append({**comparison, "source": evidence,
                         "tied_to_stage": stage["id"], "numbered_targets": [f"2_{suffix}", "6_4.4." + {"三": "3", "六": "6", "五": "5"}[item]]})
    prior, = [o for o in baseline["observations"] if o["number"] == 4 and not o["matches_replay"]]
    revisions = []
    for spec in XML_EDITIONS:
        raw, provenance = xml_record(root, spec, offline=offline)
        observation = xml_supplement(raw, spec["revision"])
        if observation["text"] != body:
            raise ValueError("The historical API text does not match the final replay")
        revisions.append({**observation, "source": provenance})
    member = f"{prior['revision']}/{prior['revision']}.xml"
    with ZipFile(root / "bulk.zip") as archive:
        raw = archive.read(member)
    bulk = xml_supplement(raw, prior["revision"])
    if (sha256(raw).hexdigest() != prior["source_sha256"] or bulk["path"] != prior["source_path"]
            or bulk["text"] != prior["xml_direct_prose"] or bulk["text"] != body
            or bulk != {k: v for k, v in revisions[-1].items() if k != "source"}):
        raise ValueError("The bulk member, prior observation, current API and final replay differ")
    computation = [show["total_article"]["text"] for show in displays]
    if len(set(computation)) != 1 or any(row["total_article"]["text"] != computation[0] for row in revisions):
        raise ValueError("The computation provision's text changed across the studied editions")
    return {
        "parent_report_sha256": sha256(baseline_bytes).hexdigest(),
        "original": {"publication": original_source, "paragraph": original_line},
        "stages": stages, "archived_displays": displays, "xml_api_editions": revisions,
        "bulk": {**bulk, "member": member, "sha256": prior["source_sha256"], "revision": prior["revision"]},
        "text_comparisons": len(displays) + len(revisions) + 1, "residual_text_differences": 0,
        "legal_applicability": "unverified",
        "limits": ["2009 commencement is dated by a contemporaneous official Diet record and linked by the NDL catalogue.",
                   "The original implementing Cabinet Order text was not recovered.",
                   "Archived display dates and statutory commencement dates are separately recorded.",
                   "The published savings are preserved. Their applicability to individual facts is unverified."],
    }


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    claims = []
    previous = lean_string(report["original"]["paragraph"][1].split("　", 1)[1])
    for stage, display in zip(report["stages"], report["archived_displays"], strict=True):
        comparisons = []
        for edit in stage["replayed_edits"]:
            prefix, suffix = lean_string(edit["before"]), lean_string(edit["after"])
            comparisons.append(f'{previous} = ({prefix} ++ {lean_string(edit["old"])} ++ {suffix})')
            previous = f'({prefix} ++ {lean_string(edit["new"])} ++ {suffix})'
        stated = lean_string(stage["after_text"])
        comparisons.extend((f"{previous} = {stated}", f'{stated} = {lean_string(display["text"])}'))
        claims.append((stage["id"], comparisons))
        previous = stated
    claims.extend((row["source"]["revision"], [f'{previous} = {lean_string(row["text"])}'])
                  for row in report["xml_api_editions"])
    claims.append(("bulk-" + report["bulk"]["revision"], [f'{previous} = {lean_string(report["bulk"]["text"])}']))
    proofs, bindings = [], {}
    for evidence, comparisons in claims:
        binding = {"report_sha256": fingerprint, "observation": evidence}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        proposition = " ∧\n  ".join(comparisons)
        proof = "rfl" if len(comparisons) == 1 else "⟨" + ", ".join("rfl" for _ in comparisons) + "⟩"
        proofs.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n"
                      f"#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\n\nset_option maxRecDepth 2048\n\n"
            + "\n\n".join(proofs) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=Path("evidence/supplement-salary-amendment-replay.json"))
    parser.add_argument("--output", type=Path, default=Path("evidence/supplement-salary-renumbering.json"))
    parser.add_argument("--lean-output", type=Path, default=Path("evidence/cases/SalarySupplementRenumbering.lean"))
    parser.add_argument("--proof-manifest", type=Path, default=Path("evidence/supplement-salary-renumbering-certificates.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, args.baseline.read_bytes(), offline=args.offline)
    lean, bindings = generate(report)
    raw = json_bytes(report)
    manifest = json_bytes({"bindings": bindings, "namespace": NAMESPACE, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The replayed publication and archived observations differ from retained evidence")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(bindings), "salary paragraph text certificates;", report["residual_text_differences"], "remaining differences")


if __name__ == "__main__":
    main()
