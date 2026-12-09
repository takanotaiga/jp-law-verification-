"""Audit exact next-paragraph exclusions and verify the Land Improvement Act overlap boundary."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .citation_probability import SENTENCES
from .cite import quoted_before
from .counted_reference_index import source_bytes
from .dated_enactment import xml_record
from .prove import check
from .same_article_opposition import MARKER, MARKERS
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.NextParagraphExclusionCertificates"
SPELLINGS = ("次項の規定に該当する場合を除", "次項に規定する場合を除")
CUE = re.compile(r"(?:" + "|".join(SPELLINGS) + r")(?:いて|き|く)")
DIRECT = re.compile(r"(.+/Article\[[1-9]\d*\])/Paragraph\[([1-9]\d*)\]/ParagraphSentence\[1\]/Sentence\[[1-9]\d*\]")
INTRO = "ParagraphSentence[1]/Sentence[1]"
ACT = {"revision": "324AC0000000195_20250601_504AC0000000068",
       "sha256": "4dbb5319137d278ad798fc369ec91a10e2afa8bf1fb58c4d1d95d09184684753"}
ORDER = {"revision": "324CO0000000295_20260415_508CO0000000140",
         "sha256": "d0058bd3030159f73ceaf92eb90e1eebd3c251826da9d906801b680a67e7494f"}
REGULATION = {"revision": "324M50010000075_20260521_508M60000200040",
              "sha256": "729b67b019fb159d9638b466ff7074049e46bd998809790ea0e58d10ce346696"}
DUTY = "都道府県知事は、前条第一項の規定による申請について、次の各号の一に該当する場合及び次項の規定に該当する場合を除き、第一項の規定により適当とする旨の決定をしなければならない。"
BAN = "都道府県知事は、前条第四項に規定する土地改良事業に係る同条第一項の規定による申請については、当該土地改良事業計画において定められた非農用地区域が次に掲げる要件に適合する場合でなければ、第一項の規定により適当とする旨の決定をしてはならない。"


def projected(raw):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    return nodes, sentences


def actives(node):
    return node is not None and node[2:] == (0, 0, 0)


def matches(text):
    return sorted({MARKERS[match[0]] for match in MARKER.finditer(text) if not quoted_before(text, match.start())})


def occurrence(revision, path, text, found, nodes, sentences):
    info = {"revision": revision, "path": path, "text": text, "span": list(found.span()), "quote": found[0]}
    if not actives(nodes.get(path)) or sentences.get(path) != text:
        raise ValueError(f"The linked marker differs from the official XML: {revision} {path}")
    if quoted_before(text, found.start()):
        return {**info, "status": "inline-quotation-review"}
    direct = DIRECT.fullmatch(path)
    if direct is None:
        return {**info, "status": "outside-direct-article-prose"}
    article, ordinal = direct.groups()
    current = f"{article}/Paragraph[{ordinal}]"
    next_path = f"{article}/Paragraph[{int(ordinal) + 1}]"
    current_node, next_node = nodes.get(current), nodes.get(next_path)
    if (not actives(current_node) or not actives(next_node) or current_node[0] != "Paragraph"
            or next_node[0] != "Paragraph" or not current_node[1].isdigit() or not next_node[1].isdigit()
            or int(next_node[1]) != int(current_node[1]) + 1):
        return {**info, "status": "next-paragraph-order-unverified"}
    next_prefix = next_path + "/ParagraphSentence[1]/"
    target = [{"path": other, "text": body} for other, body in sentences.items()
              if other.startswith(next_prefix) and DIRECT.fullmatch(other) and actives(nodes.get(other))]
    if not target:
        return {**info, "status": "next-paragraph-prose-unavailable"}
    left, right = matches(text), sorted({mode for row in target for mode in matches(row["text"])})
    opposition = (left, right) in ((["obligation"], ["prohibition"]), (["prohibition"], ["obligation"]))
    return {**info, "status": "opposing-marker-lead" if opposition else "no-opposing-marker-pair",
            "source_paragraph_number": current_node[1], "target_paragraph_number": next_node[1],
            "target_paragraph": next_path, "target_prose": target, "source_markers": left, "target_markers": right}


def census(root, db, archive):
    groups = defaultdict(list)
    predicate = "AND (instr(s.text,?)>0 OR instr(s.text,?)>0) ORDER BY"
    filtered = db.execute(SENTENCES.replace("ORDER BY", predicate), SPELLINGS)
    for revision, path, text in filtered:
        for found in CUE.finditer(text):
            groups[revision].append((path, text, found))
    sources, rows = {}, []
    for revision, occurrences in groups.items():
        raw, checksum = source_bytes(root, archive, db, revision)
        source, locator = db.execute("SELECT source,locator FROM revision WHERE id=?", (revision,)).fetchone()
        nodes, texts = projected(raw)
        sources[revision] = {"kind": source, "locator": locator, "sha256": checksum}
        rows.extend(occurrence(revision, path, text, found, nodes, texts) for path, text, found in occurrences)
    return {"screened_sentences": db.execute(f"SELECT count(*) FROM ({SENTENCES})").fetchone()[0],
            "official_source_revisions": sources, "cue_counts": dict(Counter(row["quote"] for row in rows)),
            "status_counts": dict(Counter(row["status"] for row in rows)), "occurrences": rows}


def article_parts(raw, numbers):
    nodes, sentences = projected(raw)
    found = {}
    for number in numbers:
        parent, = [path for path, node in nodes.items() if node == ("Article", number, 0, 0, 0)
                   and path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/")]
        found[number] = {"path": parent, "sentence_rows": {p.removeprefix(parent + "/"): text
                           for p, text in sentences.items() if p.startswith(parent + "/") and actives(nodes.get(p))}}
    return found


def verified_edition(root, db, archive, spec, numbers, *, offline):
    revision = spec["revision"]
    status = db.execute("SELECT status,repeal FROM inventory WHERE revision=?", (revision,)).fetchone()
    if status != ("CurrentEnforced", "None"):
        raise ValueError(f"The reviewed law edition is not the snapshot's in-force edition: {revision}")
    raw, checksum = source_bytes(root, archive, db, revision)
    api_raw, api = xml_record(root, spec, offline=offline)
    article = article_parts(raw, numbers)
    if article != article_parts(api_raw, numbers):
        raise ValueError(f"The official XML distributions differ in the reviewed articles: {revision}")
    source, locator = db.execute("SELECT source,locator FROM revision WHERE id=?", (revision,)).fetchone()
    return {"api": api, "indexed_source": {"sha256": checksum, "kind": source, "locator": locator}, "articles": article}


def land_improvement(root, db, archive, lead, *, offline):
    act = verified_edition(root, db, archive, ACT, ("7", "8"), offline=offline)
    order = verified_edition(root, db, archive, ORDER, ("2", "3"), offline=offline)
    admin = verified_edition(root, db, archive, REGULATION, ("15",), offline=offline)
    article = act["articles"]["8"]
    parts = article["sentence_rows"]
    source = f"Paragraph[4]/{INTRO}"
    target = f"Paragraph[5]/{INTRO}"
    if (lead["revision"] != ACT["revision"] or lead["path"] != article["path"] + "/" + source
            or lead["target_prose"] != [{"path": article["path"] + "/" + target, "text": BAN}]
            or parts[source] != DUTY or parts[target] != BAN):
        raise ValueError("The exact reviewed same-action exception must match both official XML distributions")
    exception_items = {p: s for p, s in parts.items() if p.startswith("Paragraph[4]/Item[")}
    special_items = {p: s for p, s in parts.items() if p.startswith("Paragraph[5]/Item[")}
    if (len(exception_items) != 3 or len(special_items) != 3
            or "非農用地区域" not in act["articles"]["7"]["sentence_rows"][f"Paragraph[4]/{INTRO}"]
            or not order["articles"]["2"]["sentence_rows"][f"Paragraph[1]/{INTRO}"].startswith("法第八条第四項第一号")
            or not order["articles"]["3"]["sentence_rows"][f"Paragraph[1]/{INTRO}"].startswith("法第八条第四項第三号")
            or admin["articles"]["15"]["sentence_rows"]["Paragraph[1]/Item[6]/ItemSentence[1]/Sentence[1]"]
            != "当該土地改良事業が法第七条第四項に規定する土地改良事業である場合には、当該土地改良事業計画において定められた非農用地区域が法第八条第五項各号に掲げる要件に適合しているかどうかについての意見"):
        raise ValueError("The application, disqualification, or ministry assessment has changed")
    return {"act": act, "cabinet_order": order, "ministry_regulation": admin,
            "interpretations": {"next-paragraph-subject": "the fourth paragraph excludes all applications within the fifth paragraph's project class",
                                "next-paragraph-prohibition": "the fourth paragraph excludes fifth-paragraph applications when the prohibition applies"},
            "actor": "都道府県知事", "action": "第一項の規定により適当とする旨の決定",
            "inputs": {"application": "an application under Article 7(1)",
                       "general_disqualification": "any listed ground under Article 8(4)(i)-(iii) holds",
                       "special_project": "an Article 7(4) project within Article 8(5)'s scope",
                       "criteria_met": "the non-agricultural zone meets the applicable listed conditions"},
            "compliant_special_project": {"inputs": [True, False, True, True],
                                           "next-paragraph-subject": {"duty": False, "ban": False},
                                           "next-paragraph-prohibition": {"duty": True, "ban": False}},
            "counterfactual_omit_exception": {"inputs": [True, False, True, False], "duty": True, "ban": True},
            "status": "no-coactive-opposition-under-either-reviewed-scope-model",
            "limitations": ["the Boolean inputs require separate legal and factual qualification",
                            "both readings exclude each of the listed general grounds and the relevant next-paragraph cases",
                            "neither formal interpretation is selected as the final reading of paragraph 4",
                            "the opinion required by the implementation regulation records whether the special conditions are met",
                            "general duties to examine and notify under paragraph 1 and approvals under other provisions are outside this model"]}


def run(root, db, screen_bytes, *, offline):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    screen = json.loads(screen_bytes)
    if (meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]
            or any(meta[key] != screen[key] for key in ("asof", "bulk_sha256"))):
        raise ValueError("The current pinned official corpus must match the earlier candidate frame")
    with ZipFile(root / "bulk.zip") as archive:
        audit = census(root, db, archive)
        lead, = [row for row in audit["occurrences"] if row["status"] == "opposing-marker-lead"]
        reviewed = land_improvement(root, db, archive, lead, offline=offline)
    original, = [row for row in screen["candidates"] if row["revision"] == lead["revision"]
                 and any(w["path"] == lead["path"] and w["text"] == DUTY for w in row["witnesses"])
                 and any(w["text"] == BAN for w in row["witnesses"])]
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "census": audit,
            "earlier_frame": {"sha256": sha256(screen_bytes).hexdigest(), "candidate_count": screen["candidate_count"],
                              "cue": original["cue"], "former_disposition": original["disposition"]},
            "land_improvement": reviewed,
            "limitations": ["exact explicit exclusion strings and two exact deontic suffixes only",
                            "the screen checks immediate direct following paragraphs with consecutive printed numbers",
                            "a lexical match does not identify actors, underlying actions, or governing scope"]}


MODEL = """inductive ScopeReading where
  | nextParagraphSubject | nextParagraphProhibition

def approvalBan (application special criteria : Bool) : Bool :=
  application && special && !criteria

def nextScope (reading : ScopeReading) (special criteria : Bool) : Bool :=
  match reading with
  | .nextParagraphSubject => special
  | .nextParagraphProhibition => special && !criteria

def approvalDuty (reading : ScopeReading) (application disqualified special criteria : Bool) : Bool :=
  application && !disqualified && !(nextScope reading special criteria)

def coactive (reading : ScopeReading) (application disqualified special criteria : Bool) : Bool :=
  approvalDuty reading application disqualified special criteria && approvalBan application special criteria
"""


def generate(report):
    declarations, bindings = [], {}
    fingerprint = sha256(json_bytes(report)).hexdigest()
    reviewed = report["land_improvement"]
    def render(arguments):
        return " ".join(str(x).lower() for x in arguments)
    admissible = reviewed["compliant_special_project"]
    inputs = render(admissible["inputs"])
    duty1 = str(admissible["next-paragraph-subject"]["duty"]).lower()
    duty2 = str(admissible["next-paragraph-prohibition"]["duty"]).lower()
    ban = str(admissible["next-paragraph-prohibition"]["ban"]).lower()
    missing = reviewed["counterfactual_omit_exception"]["inputs"]
    witnesses = {
        "no-conflict-under-either-next-paragraph-scope":
            ("∀ reading application disqualified special criteria, coactive reading application disqualified special criteria = false",
             "by\n  intro reading application disqualified special criteria\n  cases reading <;> cases application <;> cases disqualified <;> cases special <;> cases criteria <;> rfl"),
        "approval-duty-differs-on-compliant-special-project":
            (f"approvalDuty .nextParagraphSubject {inputs} = {duty1} ∧ approvalDuty .nextParagraphProhibition {inputs} = {duty2} ∧ approvalBan {render(admissible['inputs'][0:1]+admissible['inputs'][2:])} = {ban}",
             "⟨rfl, rfl, rfl⟩"),
        "hypothetical-omission-falsely-overlaps":
            (f"(({render(missing[:1])} && !{render(missing[1:2])}) && approvalBan {render(missing[0:1]+missing[2:])}) = true", "rfl"),
    }
    for kind, (statement, proof) in witnesses.items():
        binding = {"report_sha256": fingerprint, "kind": kind, "revision": ACT["revision"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\n\n{MODEL}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--screen", type=Path, default=Path("evidence/same-article-opposition.json"))
    for option in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = run(args.data, db, args.screen.read_bytes(), offline=args.offline)
    report = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"report_sha256": sha256(report).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    artifacts = [(args.report, report), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != body for path, body in artifacts):
        raise ValueError("The pinned exclusion audit differs from the independent replay")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, body in artifacts:
            write_atomic(path, body)
    print(result["census"]["status_counts"], len(bindings), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
