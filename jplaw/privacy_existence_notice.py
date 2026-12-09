"""Replay source-grounded neither-confirm-nor-deny disclosure and notice obligations."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .citation_probability import SENTENCES
from .counted_reference_index import source_bytes
from .currency_payment_basis import PageText
from .enactments import house_document
from .next_paragraph_exclusion import article_parts, verified_edition
from .prove import check
from .source import digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.PrivacyExistenceNoticeCertificates"
PRIVACY = {"revision": "415AC0000000057_20261102_508AC0000000062",
           "sha256": "4ed1d5f069b86b2e0a04f2eadb9995b0f3c18e766bf880cd22fa46175d3331a8"}
PROCEDURE = {"revision": "405AC0000000088_20260724_508AC0000000066",
             "sha256": "58eec97f664bd296f3fa224a73eb8d401e4e5c70829132e0f50a486c5f5fc173"}
PPC_PDF = "https://www.ppc.go.jp/files/pdf/261201_koutekibumon_jimutaiou_guide.pdf"
PPC_HTML = "https://www.ppc.go.jp/personalinfo/legal/guidelines_administrative/"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/20420210519037.htm"
HOUSE_SHA = "6f521f8dd87658e275f6e2232a03132821d12191c99d87101b65ac0a69aa5fa1"
SENTENCE = "ParagraphSentence[1]/Sentence[1]"
MARKERS = ("存否を明らかにしないで", "存在しているか否かを答えるだけで")
NOTICE_CUE = "開示をしない旨の決定をし、開示請求者に対し、その旨を書面により通知しなければならない。"
FORMS = {
    "411AC0000000042": ("8", "9", "行政文書", "行政機関の長"),
    "413AC0000000140": ("8", "9", "法人文書", "独立行政法人等"),
    "415AC0000000057": ("81", "82", "保有個人情報", "行政機関の長等"),
}


def sentence(articles, article, paragraph=1):
    return articles[article]["sentence_rows"][f"Paragraph[{paragraph}]/{SENTENCE}"]


def check_pair(articles, refusal_article, notice_article, object_name, actor):
    refusal, notice = sentence(articles, refusal_article), sentence(articles, notice_article, 2)
    before, after = (re.fullmatch(r"(.+/Article)\[([0-9]+)\]", articles[key]["path"])
                     for key in (refusal_article, notice_article))
    if before is None or after is None or before[1] != after[1] or int(before[2]) + 1 != int(after[2]):
        raise ValueError("The notice must occur in the provision immediately after the refusal")
    expected = (f"開示請求に対し、当該開示請求に係る{object_name}が存在しているか否かを答えるだけで、"
                f"不開示情報を開示することとなるときは、{actor}は、当該{object_name}の"
                "存否を明らかにしないで、当該開示請求を拒否することができる。")
    if refusal != expected:
        raise ValueError("The precise condition, authority, material, or refusal form changed")
    expected = (f"{actor}は、開示請求に係る{object_name}の全部を開示しないとき"
                f"（前条の規定により開示請求を拒否するとき、及び開示請求に係る{object_name}を保有していない"
                f"ときを含む。）は、{NOTICE_CUE}")
    if notice.replace("とき及び開示請求", "とき、及び開示請求") != expected:
        raise ValueError("The written notice must explicitly include the adjacent kind of refusal")
    return {"object": object_name, "actor": actor, "refusal": refusal, "notice": notice,
            "refusal_article": refusal_article, "notice_article": notice_article}


def legal_ground(privacy, procedure):
    checks = {
        "access_request": (sentence(privacy, "76"), ("自己を本人とする保有個人情報", "開示を請求することができる")),
        "general_disclosure": (sentence(privacy, "78"), ("不開示情報」という。）のいずれかが含まれている場合を除き",)),
        "sensitive_negotiation_category": (privacy["78"]["sentence_rows"]["Paragraph[1]/Item[4]/ItemSentence[1]/Sentence[1]"],
                                           ("他国若しくは国際機関との交渉上不利益を被るおそれ",)),
        "partial_disclosure": (sentence(privacy, "79"), ("不開示情報に該当する部分を容易に区分して除くことができるときは",)),
        "discretionary_disclosure": (sentence(privacy, "80"), ("個人の権利利益を保護するため特に必要があると認めるときは",)),
        "give_the_reason": (sentence(procedure, "8"), ("同時に、当該処分の理由を示さなければならない",)),
        "give_the_reason_in_writing": (sentence(procedure, "8", 2), ("同項の理由は、書面により示さなければならない",)),
    }
    for label, (body, parts) in checks.items():
        if any(part not in body for part in parts):
            raise ValueError(f"The scope or form of the adjacent rule differs: {label}")
    return {label: body for label, (body, _) in checks.items()}


def checked_public_file(root, filename, url, checksum, *, offline):
    path = root / "ppc" / filename

    def validate(candidate):
        if digest(candidate) != checksum:
            raise ValueError(f"The pinned PPC guidance differs: {url}")

    if not path.exists() and not offline:
        fetch(url, path, validate)
    validate(path)
    return path, {"url": url, "sha256": checksum, "archive": path.relative_to(root).as_posix()}


def guidance(root, *, offline):
    pdf, pdf_source = checked_public_file(root, "handling-guide.pdf", PPC_PDF,
        "19201b0f9721d02c9f118105714a3850659015d7bad35f751491341a0ac544b5", offline=offline)
    html, html_source = checked_public_file(root, "administrative-guidelines.html", PPC_HTML,
        "064f6691a38e570b23269ca61563148b8bd936151d62205866d1eae343f95fd0", offline=offline)
    guide = {
        "uniform_even_if_absent": (228, "6-1-3-4",
            "なお、このような性質の保有個人情報については、開示請求の対象となるものが存在しない場合であっても、その性質上常に存否を明らかにしないで不開示決定をしなければならない。"),
        "reason_within_nondisclosure": (232, "6-1-4-2",
            "存否応答拒否をする場合においても、不開示情報が明らかにならない範囲で、法第81条の条項を示す以外に、存否そのものを答えられない理由、存否を答えた場合に法第78条に規定するどの不開示情報を開示することになるかについて示す必要がある。"),
        "same_policy_for_similar_requests": (232, "6-1-4-2",
            "なお、存否応答拒否をする場合には、以後の同様の開示請求に対しても、同じ対応を採る必要があることから、存否応答拒否に該当する類型として整理しておく必要がある。"),
        "published_reason_example": (440, "form-completion-directions",
            "開示請求のあった保有個人情報は、その存否を答えることにより、他国との交渉上不利益を被るおそれがあると認められることから、法第81条の規定により開示請求を拒否する。"),
    }
    pages = {page: subprocess.check_output(["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(pdf), "-"],
                                          text=True, encoding="utf-8", timeout=30)
             for page in sorted({page for page, _, _ in guide.values()})}
    for page, _, quote in guide.values():
        if quote not in re.sub(r"\s+", "", pages[page]):
            raise ValueError(f"The independently extracted PPC handling-guide page differs: {page}")
    extracted = PageText(html.read_bytes()).text()
    reason = "開示決定等は、行政手続法に規定する申請に対する処分に該当するものであるので、各行政機関の長等は、同法第8条の規定に基づき処分の理由を示す必要がある。"
    local = "なお、地方公共団体の機関及び地方独立行政法人が行う開示決定等も、法の規定に基づき行うものであることから、同法第 8 条の適用がある点に留意が必要である。"
    if any(quote not in extracted for quote in (reason, local)):
        raise ValueError("The PPC guidance must confirm the administrative reason-giving route")
    return {"handling_guide": {**pdf_source, "passages": {
                key: {"pdf_page": page, "printed_page": page - 1, "section": section, "text": text}
                for key, (page, section, text) in guide.items()}},
            "administrative_guidelines": {**html_source, "section_url": PPC_HTML + "#a7-1-8",
                                            "general": reason, "local_body_note": local}}


def lexical_relations(root, db, archive):
    filtered = "AND (instr(s.text,?)>0 OR instr(s.text,?)>0) ORDER BY"
    hits = list(db.execute(SENTENCES.replace("ORDER BY", filtered), MARKERS))
    if len(hits) != len(FORMS) or {r.split("_", 1)[0] for r, _, _ in hits} != set(FORMS):
        raise ValueError("The group with the two precise cue strings has changed")
    rows = []
    for revision, path, text in hits:
        law = revision.split("_", 1)[0]
        raw, checksum = source_bytes(root, archive, db, revision)
        refusal, notice, object_name, actor = FORMS[law]
        articles = article_parts(raw, (refusal, notice))
        checked = check_pair(articles, refusal, notice, object_name, actor)
        raw_path = articles[refusal]["path"] + f"/Paragraph[1]/{SENTENCE}"
        if text != checked["refusal"] or path != raw_path:
            raise ValueError("The scoped matching sentence differs from the original XML")
        _, locator = db.execute("SELECT source,locator FROM revision WHERE id=?", (revision,)).fetchone()
        rows.append({"revision": revision, "sha256": checksum, "source_locator": locator,
                     "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}",
                     "refusal_path": path, "notice_path": articles[notice]["path"] + f"/Paragraph[2]/{SENTENCE}",
                     **checked})
    return {"screened_sentences": db.execute(f"SELECT count(*) FROM ({SENTENCES})").fetchone()[0],
            "literal_cues": MARKERS, "matching_sentence_count": len(rows), "reviewed_pairs": rows}


def run(root, db, *, offline):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The original bulk archive must match the selected index")
    with ZipFile(root / "bulk.zip") as archive:
        privacy = verified_edition(root, db, archive, PRIVACY, ("76", "78", "79", "80", "81", "82"), offline=offline)
        procedure = verified_edition(root, db, archive, PROCEDURE, ("8",), offline=offline)
        corpus = lexical_relations(root, db, archive)
    provisions = privacy["articles"]
    relation = check_pair(provisions, *FORMS["415AC0000000057"])
    context = legal_ground(provisions, procedure["articles"])
    doc, house = house_document(root, HOUSE, expected=HOUSE_SHA, offline=offline, expanded_layout=True)
    original = {addr: doc.paragraphs[doc.at(addr)][1] for addr in ("CA00972", "CA00975", "CA00977", "CA00980")}
    expected = {"CA00972": context["partial_disclosure"], "CA00975": context["discretionary_disclosure"],
                "CA00977": relation["refusal"], "CA00980": relation["notice"]}
    if any(text.split("　", 1)[1] != expected[addr] for addr, text in original.items()):
        raise ValueError("Current partial/discretionary disclosure and refusal/notice clauses disagree with the printed amendment")
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "privacy": privacy, "administrative_procedure": procedure,
            "recast_publication": {**house, "passages": original},
            "corpus": corpus, "case": relation, "operative_context": context,
            "official_guidance": guidance(root, offline=offline),
            "scope": [
                "A single valid APPI Article 76 request and a public request class for which deciding existence would reveal protected information are fixed. The agency has selected the Article 81 refusal route. The two worlds differ only in whether the records are held.",
                "Article 82(2) explicitly includes this refusal in its duty to send a written negative decision. The model tests the decision and the modeled reason as an externally observable transcript.",
                "Administrative Procedure Act Article 8 and the PPC guidance establish the requirement to provide reasons. The represented protected category and explanatory label stand for supplied public-safe text and their existence does not prove reason adequacy.",
                "The retained public-information and incorporated-agency statutes match the mechanical relation only. Their policy implementation and applicable administrative guidelines are outside the proofs.",
            ],
            "limitations": [
                "Article 79 partial disclosure, Article 80 discretion and statutory or local exceptions are not evaluated for any real request. No unconditional duty to refuse disclosure is inferred.",
                "The property tests equality of the modeled message fields under two record states. Timing, payment, envelopes, channels, appeal instructions, document lengths, logistical details and outside correlations are unmodeled.",
                "The certificates demonstrate compatible modeled conditions and deliberate counterexamples to faulty implementations. They do not establish a legal violation by an agency or approve any live notice.",
            ]}


MODEL = """inductive Decision where
  | nonDisclosure | none
  deriving DecidableEq

structure Reason where
  legalBasis : Nat
  protectedCategory : Nat
  publicExplanation : Nat
  statesPresence : Option Bool
  deriving DecidableEq

structure Reply where
  decision : Decision
  written : Bool
  reasoning : Option Reason
  deriving DecidableEq

def writtenDecision (reply : Reply) : Prop :=
  reply.decision = .nonDisclosure ∧ reply.written = true

def statesReason (reply : Reply) : Prop := ∃ reason, reply.reasoning = some reason

def sameAcrossRecordStates (policy : Bool → Reply) : Prop := policy false = policy true

def safeNotice (category explanation : Nat) (_present : Bool) : Reply :=
  ⟨.nonDisclosure, true, some ⟨81, category, explanation, none⟩⟩

def treatedAsAbsent (present : Bool) : Reply :=
  if present then safeNotice 4 0 true
  else ⟨.nonDisclosure, true, some ⟨82, 0, 0, some false⟩⟩

def recordsAffectReason (present : Bool) : Reply :=
  safeNotice 4 (if present then 1 else 0) present

def silent (_present : Bool) : Reply := ⟨.none, false, none⟩
"""
PROOFS = {
    "written-reasoned-notice-compatible-with-withholding-existence": (
        "∀ category explanation, sameAcrossRecordStates (safeNotice category explanation) ∧\n"
        "  (∀ present, writtenDecision (safeNotice category explanation present) ∧\n"
        "    statesReason (safeNotice category explanation present))",
        """by
  intro category explanation
  exact ⟨rfl, fun _ => ⟨⟨rfl, rfl⟩, ⟨⟨81, category, explanation, none⟩, rfl⟩⟩⟩"""),
    "direct-absent-answer-distinguishes-record-states-even-with-written-reasons": (
        "(∀ present, writtenDecision (treatedAsAbsent present) ∧ statesReason (treatedAsAbsent present)) ∧\n"
        "  ¬ sameAcrossRecordStates treatedAsAbsent",
        """by
  refine ⟨?_, by unfold sameAcrossRecordStates; decide⟩
  intro present
  cases present
  · exact ⟨⟨rfl, rfl⟩, ⟨⟨82, 0, 0, some false⟩, rfl⟩⟩
  · exact ⟨⟨rfl, rfl⟩, ⟨⟨81, 4, 0, none⟩, rfl⟩⟩"""),
    "different-reason-can-leak-without-an-explicit-existence-claim": (
        "(∀ present, writtenDecision (recordsAffectReason present) ∧\n"
        "  (recordsAffectReason present).reasoning.map Reason.statesPresence = some none) ∧\n"
        "  ¬ sameAcrossRecordStates recordsAffectReason",
        """by
  exact ⟨fun _ => ⟨⟨rfl, rfl⟩, rfl⟩, by unfold sameAcrossRecordStates; decide⟩"""),
    "silence-can-hide-existence-but-does-not-meet-written-notice": (
        "sameAcrossRecordStates silent ∧ (∀ present, ¬ writtenDecision (silent present))",
        """by
  exact ⟨rfl, fun _ h => Bool.noConfusion h.2⟩"""),
    "full-transcript-equality-forces-the-same-reason-and-notice-form": (
        "∀ policy, sameAcrossRecordStates policy →\n"
        "  (policy false).reasoning = (policy true).reasoning ∧ (policy false).written = (policy true).written",
        """by
  intro policy same
  exact ⟨congrArg Reply.reasoning same, congrArg Reply.written same⟩"""),
}


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    declarations, bindings = [], {}
    for kind, (statement, proof) in PROOFS.items():
        binding = {"report_sha256": fingerprint, "kind": kind, "source_revision": PRIVACY["revision"],
                   "administrative_procedure_revision": PROCEDURE["revision"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
    lean = f"namespace {NAMESPACE}\n\n{MODEL}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n"
    return lean.encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = run(args.data, db, offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    outputs = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("The exact evidence and proof replay differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(log)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(report["corpus"]["matching_sentence_count"], "source pairs and", len(bindings), "axiom-free notice certificates", flush=True)


if __name__ == "__main__":
    main()
