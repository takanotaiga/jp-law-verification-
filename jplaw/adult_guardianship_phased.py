"""Bind the linked commencement and consumer-contract transition of 2026 Act 46."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .enactments import house_document
from .prove import check, lean_list
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.AdultGuardianshipPhasedCertificates"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
ORDERED_ACTS = {
    45: ("22120260624045.htm", "7b980d3ec57692e554dec36789fd93d3c67485c04a44643b48dba6c87fc11097"),
    46: ("22120260624046.htm", "96382c8b258c38f9a1a2cb43be39732d30c6940b043aad6014e934d2e90a6fc8"),
}
PROMULGATION = "2026-06-24"
ACT_45_GENERAL = "公布の日から起算して二年六月を超えない範囲内において政令で定める日"
ACT_45_EARLY = "公布の日から起算して一年を超えない範囲内において政令で定める日"
ACT_45_LATE = "公布の日から起算して三年を超えない範囲内において政令で定める日"
ACT_46_GENERAL_LABEL = "民法等の一部を改正する法律（令和八年法律第四十五号）の施行の日"
ACT_46_EARLY_LABEL = "民法等改正法附則第一条第二号に掲げる規定の施行の日"
CIVIL = "129AC0000000089"
CONSUMER = "412AC0000000061"
REGISTRY = "322AC0000000224"
OLD_TRIGGER = "後見開始、保佐開始又は補助開始の審判"
NEW_TRIGGER = "補助開始の審判又は特定補助人を付する処分の審判"


def printed(document, anchor):
    return {"anchor": anchor, "text": document.paragraphs[document.at(anchor)][1]}


def publications(root, *, offline):
    phase, sources = {}, {}
    for number, (filename, checksum) in ORDERED_ACTS.items():
        doc, source = house_document(root, HOUSE + filename, offline=offline, expected=checksum, expanded_layout=True)
        display_number = "四十五" if number == 45 else "四十六"
        if doc.paragraphs[0] != (None, f"法律第{display_number}号（令八・六・二四）"):
            raise ValueError("The official printed promulgation date or identifier differs")
        phase[number], sources[number] = doc, source
    act45, act46 = phase[45], phase[46]
    act45_anchors = ("DA00703", "DA00704", "DA00705", "DA00706", "DA00708", "DA00717")
    act46_anchors = ("DA00229", "DA00230", "DA00231", "DA00233", "DA00235", "DA00237", "DA00239", "CA00030", "CA00032", "CA00168")
    anchors45 = {anchor: printed(act45, anchor)["text"] for anchor in act45_anchors}
    anchors46 = {anchor: printed(act46, anchor)["text"] for anchor in act46_anchors}
    if not (anchors45["DA00703"].startswith(f"第一条　この法律は、{ACT_45_GENERAL}から施行する。")
            and anchors45["DA00705"].startswith("二　第一条中民法第八百九十一条第五号の改正規定")
            and anchors45["DA00705"].endswith("　" + ACT_45_EARLY)
            and anchors45["DA00706"].endswith("　" + ACT_45_LATE)):
        raise ValueError("The primary act's three designated-day windows differ")
    if not (anchors46["DA00229"].startswith("第一条　この法律は、民法等の一部を改正する法律（令和八年法律第四十五号。以下「民法等改正法」という。）の施行の日から施行する。ただし、")
            and anchors46["DA00230"] == "一　附則第五条の規定　公布の日"
            and anchors46["DA00231"] == "二　第六条中戸籍法第六十四条の改正規定及び同法第八十一条第二項の改正規定（同項第一号の改正規定を除く。）　" + ACT_46_EARLY_LABEL
            and anchors46["DA00235"] == "第三条　この法律の施行前に締結された消費者契約の条項については、第二十九条の規定による改正後の消費者契約法第八条の三の規定にかかわらず、なお従前の例による。"
            and anchors46["DA00239"] == "第五条　前三条に定めるもののほか、この法律の施行に関し必要な経過措置は、政令で定める。"):
        raise ValueError("The linked commencement or consumer grandfathering wording differs")
    return {"act45": {"source": sources[45], "anchors": anchors45},
            "act46": {"source": sources[46], "anchors": anchors46}}


def project(raw, numbers):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    result = {}
    for name, (number, suffix) in numbers.items():
        article, = [path for path, node in nodes.items() if node == ("Article", number, 0, 0, 0)
                    and path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/")]
        path = article + suffix
        if nodes[path][0] != "Sentence" or any(nodes[path][2:]):
            raise ValueError(f"The source sentence is not a live provision: {path}")
        result[name] = {"printed_article_number": number, "path": path, "text": sentences[path]}
    return result


def edition(root, archive, db, law, label, act, note, fields):
    wanted = f"{law}_{label.replace('-', '')}_{act}"
    row = db.execute("SELECT source,locator,metadata FROM revision WHERE id=?", (wanted,)).fetchone()
    if row is None:
        raise ValueError(f"The pinned edition is missing: {wanted}")
    source, locator, raw_metadata = row
    metadata = json.loads(raw_metadata)
    if metadata["施行日備考"] != note or (metadata["未施行"] == "○") != (note != ""):
        raise ValueError(f"Edition labels and operative authority must be distinguished: {wanted}")
    raw, checksum = source_bytes(root, archive, db, wanted)
    return {"revision": wanted, "source": source, "locator": locator, "raw_sha256": checksum,
            "catalogue_date_label": label, "catalogue_remarks": metadata["施行日備考"],
            "catalogue_unenforced": metadata["未施行"], "passages": project(raw, fields)}


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"The exact printed substitution is ambiguous: {old}")
    return text.replace(old, new)


def source_replay(root, archive, db, articles):
    first = "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
    fields = {"article-64": ("64", first), "article-81-2-application": ("81", "/Paragraph[2]/ParagraphSentence[1]/Sentence[1]"),
              "article-81-2-item-1": ("81", "/Paragraph[2]/Item[1]/ItemSentence[1]/Sentence[1]")}
    specifications = {
        "civil-phase-early": (CIVIL, "2027-06-23", "508AC0000000045", ACT_45_EARLY, {}),
        "civil-phase-general": (CIVIL, "2028-12-23", "508AC0000000045", ACT_45_GENERAL, {}),
        "civil-phase-late": (CIVIL, "2029-06-23", "508AC0000000045", ACT_45_LATE, {}),
        "consumer-promulgated": (CONSUMER, PROMULGATION, "508AC0000000046", "", {"8_3": ("8_3", first)}),
        "consumer-general-projection": (CONSUMER, "2028-12-23", "508AC0000000046", ACT_46_GENERAL_LABEL, {"8_3": ("8_3", first)}),
        "registry-current": (REGISTRY, "2026-09-03", "508AC0000000027", "", fields),
        "registry-early-projection": (REGISTRY, "2027-06-23", "508AC0000000046", ACT_46_EARLY_LABEL, fields),
        "registry-general-projection": (REGISTRY, "2028-12-23", "508AC0000000046", ACT_46_GENERAL_LABEL, fields),
    }
    editions = {name: edition(root, archive, db, *parts) for name, parts in specifications.items()}
    act46 = articles["act46"]["anchors"]
    if not act46["CA00168"].endswith("同条中「後見開始、保佐開始又は」を削り、「審判」の下に「又は特定補助人を付する処分の審判」を加える。"):
        raise ValueError("Consumer contract substitutions differ")
    old = editions["consumer-promulgated"]["passages"]["8_3"]["text"]
    future = editions["consumer-general-projection"]["passages"]["8_3"]["text"]
    if replace_one(old, OLD_TRIGGER, NEW_TRIGGER) != future or "を提供することとされているものを除く。" not in old or "のみを理由とする解除権" not in future:
        raise ValueError("The projected consumer article is inconsistent with the promulgated substitution")
    substitution = re.fullmatch(r"第六十四条中「([^」]+)」を「([^」]+)」に改める。", act46["CA00030"])
    if substitution is None:
        raise ValueError("The published Article 64 substitution differs")
    item_edits = re.search(r"同条第二項中「([^」]+)」を「([^」]+)」に改め、同項第一号中「([^」]+)」を「([^」]+)」に改める。$", act46["CA00032"])
    if item_edits is None:
        raise ValueError("The two distinct edits in Article 81(2) differ")
    texts = [{key: part["text"] for key, part in editions[f"registry-{phase}"]["passages"].items()}
             for phase in ("current", "early-projection", "general-projection")]
    at_present, early, general = texts
    if (replace_one(at_present["article-64"], *substitution.groups()) != early["article-64"]
            or replace_one(at_present["article-81-2-application"], *item_edits.groups()[:2]) != early["article-81-2-application"]
            or early["article-81-2-item-1"] != at_present["article-81-2-item-1"]
            or general != {**early, "article-81-2-item-1": replace_one(early["article-81-2-item-1"], *item_edits.groups()[2:])}):
        raise ValueError("The split family registry edits differ from the three XML editions")
    return editions


def run(root, db, baseline, *, offline):
    original = publications(root, offline=offline)
    report = json.loads(baseline)
    cohort = report["cohorts"]["令和8年法律第46号"]
    refs = [row["article"] for row in cohort["publication"]["original_preceding_targets"]]
    if refs != [2, 3, 4] or cohort["publication"]["source"]["sha256"] != original["act46"]["source"]["sha256"]:
        raise ValueError("The scope must match the independently audited original relative link")
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The pinned official corpus is required")
    with ZipFile(root / "bulk.zip") as archive:
        editions = source_replay(root, archive, db, original)
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "promulgation": PROMULGATION,
            "sources": original, "indexed_editions": editions,
            "relative_reference": {"printed": "前三条", "promulgated_targets": refs,
                                   "baseline_case_sha256": sha256(json_bytes(cohort)).hexdigest(),
                                   "baseline_outcomes": cohort["outcomes"]},
            "phase_assignments": {"2": "general", "3": "general", "4": "general", "5": "publication",
                                  "registry-64": "early", "registry-81-application": "early",
                                  "registry-81-item-1": "general", "consumer-8_3": "general"},
            "consumer_trigger_model": {"ordinary-old": ["guardianship", "curatorship", "assistance"],
                                       "preserved-old": ["guardianship", "curatorship", "assistance"],
                                       "amended": ["assistance", "special-assistant"]},
            "consumer_presuppositions": {
                "contract_clause": "a consumer-contract clause grants the business a cancellation right",
                "consumer_supplies": "the consumer must furnish the goods, rights, services, or other subject matter",
                "only_reason": "the supplied adjudication is the only ground for that cancellation right",
                "day_boundary": "Japan civil dates; conclusion on the commencement date is outside the prior-contract saving",
            },
            "limitations": ["the primary act states that the three dates are to be designated by Cabinet Order",
                            "this run establishes no final delegated date; repository assumptions retain e-Gov dates as projected labels",
                            "no temporal ordering is assumed between separately specified dates",
                            "the consumer truth values are limited to the invalidity test supplied by Article 8-3 and the reviewed transition",
                            "the particular grounds and effective rules for actual adults, penalties and other provisions are not transcribed into this model"]}


MODEL = """inductive Basis where
  | ordinaryOld | preservedOld | amended

inductive Trigger where
  | guardianship | curatorship | assistance | specialAssistant
  deriving BEq

def consumerBasis (general decision conclusion : Nat) : Basis :=
  if decision < general then .ordinaryOld
  else if conclusion < general then .preservedOld else .amended

TRIGGER_SCOPE

def invalidUnderArticle (basis : Basis) (trigger : Trigger) (consumerSupplies onlyReason : Bool) : Bool :=
  !consumerSupplies && onlyReason && inTriggerScope basis trigger

inductive Phase where
  | publication | early | general

def Phase.date (published early general : Nat) : Phase → Nat
  | .publication => published
  | .early => early
  | .general => general

def active (published early general day : Nat) (phase : Phase) : Bool :=
  decide (phase.date published early general ≤ day)
"""


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    publication = date.fromisoformat(report["promulgation"]).toordinal()
    phases = report["phase_assignments"]
    target_phases = lean_list(report["relative_reference"]["promulgated_targets"], lambda n: "." + phases[str(n)])
    delegation = "." + phases["5"]
    registry_copy = "." + phases["registry-81-application"]
    registry_item = "." + phases["registry-81-item-1"]
    registry_recognition = "." + phases["registry-64"]
    namespaces = {"ordinary-old": "ordinaryOld", "preserved-old": "preservedOld", "amended": "amended",
                  "guardianship": "guardianship", "curatorship": "curatorship", "assistance": "assistance",
                  "special-assistant": "specialAssistant"}
    scopes = ["def inTriggerScope (basis : Basis) (trigger : Trigger) : Bool :=",
              "  let triggers : List Trigger := match basis with"]
    for basis, triggers in sorted(report["consumer_trigger_model"].items()):
        scopes.append(f"    | .{namespaces[basis]} => {lean_list(triggers, lambda trigger: '.' + namespaces[trigger])}")
    scopes.append("  triggers.contains trigger")
    model = MODEL.replace("TRIGGER_SCOPE", "\n".join(scopes))
    proofs = {
        "promulgated-reference-branches": (f"({target_phases} : List Phase) = [.general, .general, .general]", "rfl"),
        "delegation-from-publication": (f"∀ early general, active {publication} early general {publication} {delegation} = true", "fun _ _ => rfl"),
        "no-premature-linked-transition": (
            f"∀ early general, {publication} < general → active {publication} early general {publication} .general = false",
            "by\n  intro early general h\n  exact decide_eq_false (Nat.not_le_of_gt h)"),
        "registry-document-and-item-use-separate-dates": (
            f"∀ early general day, early ≤ day → day < general →\n  active {publication} early general day {registry_recognition} = true ∧\n  active {publication} early general day {registry_copy} = true ∧ active {publication} early general day {registry_item} = false",
            "by\n  intro early general day earlyBound generalBound\n  exact ⟨decide_eq_true earlyBound, decide_eq_true earlyBound, decide_eq_false (Nat.not_le_of_gt generalBound)⟩"),
        "consumer-prior-contract-survives-at-commencement": (
            "∀ general conclusion, conclusion < general → consumerBasis general general conclusion = .preservedOld",
            "by\n  intro general conclusion before\n  unfold consumerBasis\n  rw [if_neg (Nat.lt_irrefl general), if_pos before]"),
        "consumer-same-day-does-not-enter-the-saving": (
            "∀ general, consumerBasis general general general = .amended",
            "by\n  intro general\n  unfold consumerBasis\n  rw [if_neg (Nat.lt_irrefl general), if_neg (Nat.lt_irrefl general)]"),
        "changed-article-scope-under-printed-condition": (
            "invalidUnderArticle .preservedOld .guardianship false true = true ∧ invalidUnderArticle .amended .guardianship false true = false ∧\n  invalidUnderArticle .amended .specialAssistant false true = true ∧ invalidUnderArticle .amended .specialAssistant true true = false ∧\n  invalidUnderArticle .amended .specialAssistant false false = false",
            "⟨rfl, rfl, rfl, rfl, rfl⟩"),
        "different-consumer-outcomes-by-conclusion-date": (
            "∀ general earlierContract, earlierContract < general →\n"
            "  invalidUnderArticle (consumerBasis general general earlierContract) .guardianship false true = true ∧\n"
            "  invalidUnderArticle (consumerBasis general general general) .guardianship false true = false",
            "by\n  intro general earlierContract before\n  unfold consumerBasis\n"
            "  rw [if_neg (Nat.lt_irrefl general), if_pos before, if_neg (Nat.lt_irrefl general), if_neg (Nat.lt_irrefl general)]\n"
            "  exact ⟨rfl, rfl⟩"),
    }
    bindings, declarations = {}, []
    for kind, (theorem, proof) in proofs.items():
        binding = {"report_sha256": fingerprint, "kind": kind}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        declarations.append(f"theorem cert_{key} :\n  {theorem} := {proof}\n#print axioms cert_{key}")
    return (f"namespace {NAMESPACE}\n\n{model}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--baseline", type=Path, default=Path("evidence/counted-supplement-article-publication.json"))
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = run(args.data, db, args.baseline.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    files = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != body for path, body in files):
        raise ValueError("The linked-commencement replay differs from the retained evidence")
    with TemporaryDirectory() as temporary:
        path = Path(temporary) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, body in files:
            write_atomic(path, body)
    print(len(bindings), "axiom-free linked-commencement and transition certificates")


if __name__ == "__main__":
    main()
