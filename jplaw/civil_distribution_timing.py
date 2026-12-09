"""Replay the coupled management and distribution waiting periods in civil enforcement."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .dated_enactment import xml_record
from .enactments import house_document
from .ndl_history import get_json
from .next_paragraph_exclusion import article_parts
from .prove import check
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.CivilDistributionTimingCertificates"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19820190517002.htm"
HOUSE_HASH = "249827121bdc7e79d0641681c37663b916ce6acaa11ab90676d29116ed55acb3"
ORDER_INDEX = "0000149866"
COMMENCEMENT = "2020-04-01"
CURRENT = {"revision": "354AC0000000004_20260521_505AC0000000053",
           "sha256": "9084fcc52f7dcc805f44f17e5280d0055c65e9cb9926772948ae066c6656eaf0"}
FORMER = {"revision": "354AC0000000004_20190517_501AC0000000002",
          "sha256": "e4a3006379f0e2178276dc42ee570ee9540d222d0f1c15651a8b8a6d96cb8756"}
ORIGINAL = {"revision": "354AC0000000004_20200401_501AC0000000002",
            "sha256": "0be8e125bb338a2370291893912da3796d08e0e44a6b69a92879179b05ad1ac5"}
ROUTE = ("107", "109", "151_2", "152", "155", "161", "166")
P = "ParagraphSentence[1]"
ASCERTAINMENT = "第一項の規定による決定は、確定しなければその効力を生じない。"
FROM_SERVICE = "債務者に対して差押命令が送達された日から四週間を経過するまでは"
SUPPORT_CLAIM = "第百五十一条の二第一項各号に掲げる義務に係る金銭債権"


def text(located, article, paragraph, sentence=1):
    return located[article]["sentence_rows"][f"Paragraph[{paragraph}]/{P}/Sentence[{sentence}]"]


def numbered_items(located, article, paragraph, length):
    return [located[article]["sentence_rows"][f"Paragraph[{paragraph}]/Item[{i}]/ItemSentence[1]/Sentence[1]"]
            for i in range(1, length + 1)]


def source_bindings(root, *, offline):
    acts = {}
    for key, spec, scope in (("former", FORMER, ROUTE), ("commencement", ORIGINAL, ROUTE), ("current", CURRENT, ROUTE)):
        raw, details = xml_record(root, spec, offline=offline)
        acts[key] = {"source": details, "articles": article_parts(raw, scope)}
    doc, source = house_document(root, HOUSE, offline=offline, expected=HOUSE_HASH, expanded_layout=True)
    addresses = ("CA00028", "CA00029", "CA00038", "CA00039", "CA00041", "CA00042", "DA00157", "DA00165", "DA00167", "DA00168")
    clauses = {key: doc.paragraphs[doc.at(key)][1] for key in addresses}
    order, ndl = get_json(root, "detail/lawDetail", {"lawId": ORDER_INDEX}, offline=offline)
    order_row, = order["data"]
    if (order_row["law_no_str"] != "令和元年政令第189号" or order_row["law_id"] != ORDER_INDEX
            or not order_row["law_nm"].endswith("法律の施行期日を定める政令")
            or acts["commencement"]["source"]["date"] != COMMENCEMENT):
        raise ValueError("The e-Gov commencement edition or NDL commencement order identity differs")
    return acts, {"source": source, "anchors": clauses}, {
        "e_gov_edition_date": COMMENCEMENT,
        "cabinet_order_catalogue": {"source": ndl, "number": order_row["law_no_str"],
                                    "title": order_row["law_nm"], "promulgation": order_row["enact_promulgate_dt"]},
        "date_authority_limit": "April 1 is confirmed by the official amended XML revision metadata; the indexed cabinet order's full promulgated text was not obtained",
    }


def verify_publication(acts, clauses):
    texts = {key: value["articles"] for key, value in acts.items()}
    former, after, current = (texts[which] for which in ("former", "commencement", "current"))
    for anchor, article, paragraph in (("CA00029", "155", 2), ("CA00039", "161", 5), ("CA00042", "166", 3)):
        added = clauses[anchor].split("　", 1)[1]
        if text(after, article, paragraph) != added or text(current, article, paragraph) != added:
            raise ValueError(f"The House amendment and both effective editions disagree for Article {article}({paragraph})")
    if (text(former, "161", 4) != ASCERTAINMENT or text(after, "161", 4) != ASCERTAINMENT
            or text(current, "161", 4) != ASCERTAINMENT
            or f"Paragraph[3]/{P}/Sentence[1]" in former["166"]["sentence_rows"]
            or not text(former, "161", 6).endswith("管理命令に基づく管理について準用する。")
            or "第百六十一条第六項において準用する第百九条" not in text(former, "166", 1)):
        raise ValueError("The former version's finality and incorporation must predate the new waiting-period provisions")
    prefix = "施行日前に申し立てられた民事執行の事件"
    for anchor, amended in (("DA00167", "第百六十一条第五項"), ("DA00168", "第百六十六条第三項")):
        para = clauses[anchor].split("　", 1)[1]
        if not para.startswith(prefix) or amended not in para or not para.endswith("にかかわらず、なお従前の例による。"):
            raise ValueError("Both waiting-period transitions must use the same filing-date boundary")
    route = {
        "initial_demand": text(current, "161", 1), "management_incorporation": text(current, "161", 7),
        "notice_upon_no_agreement": text(current, "107", 5), "immediate_execution_after_management_notice": text(current, "109", 1),
        "distribution_trigger": text(current, "166", 1), "management_period": text(current, "161", 5),
        "distribution_period": text(current, "166", 3), "separate_collection_period": text(current, "155", 1),
    }
    checks = {
        "initial_demand": ("差押債権者の申立てにより", "管理命令"),
        "management_incorporation": ("第百六条から第百十条まで", "管理命令に基づく管理について、それぞれ準用する。"),
        "notice_upon_no_agreement": ("第三項の協議が調わないときは、管理人は", "執行裁判所に届け出なければならない。"),
        "immediate_execution_after_management_notice": ("第百七条第五項の規定による届出があつた場合には直ちに", "配当等の手続を実施しなければならない"),
        "distribution_trigger": ("第百六十一条第七項において準用する第百九条に規定する場合のほか", "配当等を実施しなければならない"),
        "management_period": ("同項中「確定しなければ」", "確定し、かつ、", FROM_SERVICE, SUPPORT_CLAIM),
        "distribution_period": ("数人あるときは、そのうち少なくとも一人以上", FROM_SERVICE, SUPPORT_CLAIM),
        "separate_collection_period": ("差し押さえた債権者", "一週間を経過したときは、その債権を取り立てることができる。"),
    }
    for unit, cues in checks.items():
        if any(cue not in route[unit] for cue in cues):
            raise ValueError(f"The reviewed event, period or actor differs in {unit}")
    return route


def waiting_phrase_census(raw):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    source = {path: body for path, body in sentences.items()
              if path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/") and not any(nodes[path][2:])}
    occurrences = []
    for path, body in source.items():
        if "四週間" not in body:
            continue
        article_path = path.split("/Paragraph[", 1)[0]
        occurrences.append({"path": path, "article_number": nodes[article_path][1], "text": body,
                            "has_exactly_stated_service_based_wait": FROM_SERVICE in body})
    return {"screened_current_main_sentences": len(source), "four_week_wording": occurrences}


def run(root, db, sample_bytes, *, offline):
    sample = json.loads(sample_bytes)
    row, = [r for r in sample["review"] if r["revision"] == CURRENT["revision"] and r["article_number"] == "166"]
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]
            or any(meta[key] != sample[key] for key in ("asof", "bulk_sha256"))):
        raise ValueError("The official source bundle must match the earlier opposition sample")
    selected = db.execute("SELECT revision FROM inventory WHERE law=? AND asof=? AND status='CurrentEnforced' AND repeal='None'",
                          (CURRENT["revision"].split("_")[0], meta["asof"])).fetchone()
    if selected != (CURRENT["revision"],):
        raise ValueError("The rules must bind the in-force source revision for the audit date")
    editions, enacted, dates = source_bindings(root, offline=offline)
    with ZipFile(root / "bulk.zip") as archive:
        raw, checksum = source_bytes(root, archive, db, CURRENT["revision"])
    if checksum != row["source"]["sha256"] or article_parts(raw, ROUTE) != editions["current"]["articles"]:
        raise ValueError("The official raw bulk and API replay differ in the selected article chain")
    reviewed_article = editions["current"]["articles"]["166"]
    if row["article_path"] != reviewed_article["path"]:
        raise ValueError("The sampled article path must match original XML")
    for witness in row["candidates"]:
        relative = witness["path"].removeprefix(reviewed_article["path"] + "/")
        wording = reviewed_article["sentence_rows"][relative]
        start, stop = witness["span"]
        if wording != witness["text"] or not 0 <= start < stop <= len(wording) or wording[start:stop] != witness["quote"]:
            raise ValueError("The sampled wording and exact span must match original XML")
    route = verify_publication(editions, enacted["anchors"])
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "opposition_sample_sha256": sha256(sample_bytes).hexdigest(),
            "sample_rank": row["sample_rank"], "independent_annotation": row["class"], "current_bulk_sha256": checksum,
            "edition_dates": dates, "editions": editions, "enacted_amendment": enacted,
            "current_phrase_census": waiting_phrase_census(raw),
            "operative_text_chain": route,
            "covered_protected_claims": numbered_items(editions["current"]["articles"], "152", 1, 2) + [text(editions["current"]["articles"], "152", 2)],
            "family_support_types": numbered_items(editions["current"]["articles"], "151_2", 1, 4),
            "status": "immediate-notice-route-cannot-trigger-distribution-during-matched-stay",
            "assumptions": ["the Article 107(5) notice arises under valid management; operative order time is no later than the notice",
                            "the creditor tested in Article 161(5) is included among the creditors counted by Article 166(3)",
                            "the filing date selects the temporally matching gate and bar under the two transitional clauses",
                            "four-week end is a supplied chronological cut; the proof does not calculate service periods",
                            "the mixed-creditor witness reads the local Article 161(5) creditor as the Article 161(1) applicant"],
            "limitations": ["specific management-notice route; other reasons for distributions and every real case remain unassessed",
                            "conclusions are about the newly enacted four-week gates and do not decide other causes of invalidity",
                            "the source-side article scope and time ordering are assumptions of the formal interpretation"]}


MODEL = """def postCommencement (commencement petition : Nat) : Prop := commencement ≤ petition

def managementEffective (commencement petition endOfWait orderedAt : Nat)
    (restrictedDebt localSupport final : Bool) : Prop :=
  final = true ∧ (postCommencement commencement petition → restrictedDebt = true → localSupport = false → endOfWait ≤ orderedAt)

def distributionBarred (commencement petition endOfWait attemptedAt : Nat)
    (restrictedDebt : Bool) (supportClaims : List Bool) : Prop :=
  postCommencement commencement petition ∧ restrictedDebt = true ∧ supportClaims.any id = false ∧ attemptedAt < endOfWait
"""


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    c = date.fromisoformat(report["edition_dates"]["e_gov_edition_date"]).toordinal()
    proofs = {
        "valid-management-notice-cannot-trigger-during-distribution-stay": (
            "∀ commencement petition endOfWait orderedAt noticeTime restrictedDebt localSupport final supportClaims,\n"
            "  managementEffective commencement petition endOfWait orderedAt restrictedDebt localSupport final →\n"
            "  (localSupport = true → supportClaims.any id = true) → orderedAt ≤ noticeTime →\n"
            "  ¬ distributionBarred commencement petition endOfWait noticeTime restrictedDebt supportClaims",
            "by\n  intro commencement petition endOfWait orderedAt noticeTime restrictedDebt localSupport final supportClaims order admits within bar\n"
            "  obtain ⟨modern, protectedClaim, noneQualify, tooEarly⟩ := bar\n"
            "  have localExcluded : localSupport = false := by\n"
            "    cases localSupport\n    · rfl\n    · have included := admits rfl\n"
            "      rw [noneQualify] at included\n      exact Bool.noConfusion included\n"
            "  exact Nat.not_lt_of_ge (Nat.le_trans (order.2 modern protectedClaim localExcluded) within) tooEarly"),
        "same-filing-cutoff-grandfathers-both-new-gates": (
            "∀ commencement petition endOfWait orderedAt, petition < commencement →\n"
            "  managementEffective commencement petition endOfWait orderedAt true false true ∧\n"
            "  ¬ distributionBarred commencement petition endOfWait orderedAt true [false]",
            "by\n  intro commencement petition endOfWait orderedAt earlier\n"
            "  exact ⟨⟨rfl, fun h _ _ => False.elim (Nat.not_le_of_gt earlier h)⟩, fun h => Nat.not_le_of_gt earlier h.1⟩"),
        "commencement-day-petition-before-wait-end": (
            f"distributionBarred {c} {c} 28 7 true [false] ∧\n  ¬ managementEffective {c} {c} 28 7 true false true",
            "by\n  exact ⟨⟨Nat.le_refl _, rfl, rfl, by decide⟩, fun h => Nat.not_le_of_gt (by decide : 7 < 28) (h.2 (Nat.le_refl _) rfl rfl)⟩"),
        "at-cutoff-legal-order-does-not-violate-wait": (
            f"∀ endOfWait, managementEffective {c} {c} endOfWait endOfWait true false true ∧\n"
            f"  ¬ distributionBarred {c} {c} endOfWait endOfWait true [false]",
            "by\n  intro wait\n  exact ⟨⟨rfl, fun _ _ _ => Nat.le_refl _⟩, fun h => Nat.lt_irrefl _ h.2.2.2⟩"),
        "one-qualifying-co-creditor-removes-distribution-gate-only-in-local-applicant-model": (
            f"¬ distributionBarred {c} {c} 28 7 true [false, true] ∧\n  ¬ managementEffective {c} {c} 28 7 true false true",
            "by\n  exact ⟨fun h => Bool.noConfusion h.2.2.1, fun h => Nat.not_le_of_gt (by decide : 7 < 28) (h.2 (Nat.le_refl _) rfl rfl)⟩"),
    }
    declarations, bindings = [], {}
    for kind, (theorem, proof) in proofs.items():
        binding = {"report_sha256": fingerprint, "kind": kind, "revision": CURRENT["revision"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {theorem} := {proof}\n#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\n\n{MODEL}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/opposition-probability-review.json"))
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = run(args.data, db, args.sample.read_bytes(), offline=args.offline)
    raw = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    outputs = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("The independent timing replay differs from the retained result")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(len(bindings), "axiom-free management and distribution timing certificates", flush=True)


if __name__ == "__main__":
    main()
