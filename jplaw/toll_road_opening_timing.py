"""Replay the Article 29 toll-road opening sequence and check scoped Lean certificates."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .counted_reference_index import source_bytes
from .dated_enactment import xml_record
from .enactments import house_document
from .ndl_history import get_json
from .next_paragraph_exclusion import article_parts, verified_edition
from .prove import check
from .source import API, digest, fetch, json_bytes, write_atomic


LAW = "331AC0000000007"
CURRENT = f"{LAW}_20260723_508AC0000000065"
PROJECTED = f"{LAW}_20270122_508AC0000000065"
ROAD_ACT = "327AC1000000180_20260723_508AC0000000065"
MINISTRY = "331M50004000018_20251109_507M60000800103"
ROUTE = ("2", "18", "27", "28", "29")
NAMESPACE = "JPVerify.TollRoadOpeningTimingCertificates"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
P1_NOTICE = "会社等は、第二十七条第一項の規定による検査（高速自動車国道又は指定区間内の一般国道に係るものを除く。）に合格したときは、その旨を当該道路の道路管理者に通知しなければならない。"
P2_DUTY = "前項の通知を受けた道路管理者は、遅滞なく、当該道路の供用を開始しなければならない。"
P3_BAR = "有料道路管理者は、第二十七条第一項の規定による検査に合格した後でなければ、当該道路の供用を開始してはならない。"
INTERIM = "前項に規定する工事の検査は、国土交通省令で定めるところにより、同項に規定する工事の途中においても、行うことができる。"
MINISTRY_FINAL = "会社等又は有料道路管理者は、工事が完了した場合においては、遅滞なく、法第二十七条第一項に規定する工事の検査を申請しなければならない。"
COMMENCEMENT_ORDER_TITLE = "日本道路公団等民営化関係法施行法の施行期日を定める政令"


def sentence(articles, article, paragraph):
    return articles[article]["sentence_rows"][f"Paragraph[{paragraph}]/ParagraphSentence[1]/Sentence[1]"]


def inspect_chain(host, roads, ministry):
    chain = {key: sentence(ed, article, paragraph) for key, ed, article, paragraph in (
        ("road_administrator_definition", host, "2", 3), ("company_definition", host, "2", 4),
        ("company_or_public_corporation", host, "2", 6), ("municipal_or_prefectural_road", host, "18", 1),
        ("municipal_or_prefectural_construction_notice", host, "18", 2), ("toll_road_administrator", host, "18", 4),
        ("completed_work_inspection", host, "27", 1), ("interim_work_inspection", host, "27", 2),
        ("national_road_opening", host, "28", 1), ("company_inspection_result_notice", host, "29", 1),
        ("notice_receipt_opening_duty", host, "29", 2), ("toll_opening_bar", host, "29", 3),
        ("road_act_administrator", roads, "18", 1), ("road_act_public_opening_announcement", roads, "18", 2),
        ("ministry_inspection_application", ministry, "16", 2), ("ministry_interim_inspection", ministry, "16", 3),
    )}
    exact = {"company_inspection_result_notice": P1_NOTICE, "notice_receipt_opening_duty": P2_DUTY,
             "toll_opening_bar": P3_BAR, "interim_work_inspection": INTERIM,
             "ministry_inspection_application": MINISTRY_FINAL}
    for key, expected in exact.items():
        if chain[key] != expected:
            raise ValueError(f"The reviewed operative clause has changed: {key}")
    cues = {
        "road_administrator_definition": ("高速自動車国道にあつては国土交通大臣", "道路法第十八条第一項に規定する道路管理者"),
        "company_definition": ("東日本高速道路株式会社", "本州四国連絡高速道路株式会社"),
        "company_or_public_corporation": ("「会社等」とは、会社又は地方道路公社をいう。",),
        "municipal_or_prefectural_road": ("都道府県道又は市町村道の道路管理者に限る",),
        "municipal_or_prefectural_construction_notice": ("道路管理者は、前項の条例を制定したとき", "届け出なければならない"),
        "toll_road_administrator": ("第一項の規定により道路を新設し、又は改築して、料金を徴収する道路管理者をいう",),
        "completed_work_inspection": ("会社等又は有料道路管理者は", "第十八条第二項の規定による届出",
                                      "工事が完了した場合には", "検査を受けなければならない"),
        "national_road_opening": ("国土交通大臣は、高速自動車国道又は指定区間内の一般国道",
                                  "前条第一項の規定による検査をし、これを合格としたとき"),
        "road_act_administrator": ("指定区間内の国道にあつては国土交通大臣", "以下「道路管理者」という。"),
        "road_act_public_opening_announcement": ("供用を開始し、又は廃止しようとする場合", "その旨を公示し"),
        "ministry_interim_inspection": ("法第二十七条第二項", "について行うことができる。"),
    }
    for key, parts in cues.items():
        if not all(part in chain[key] for part in parts):
            raise ValueError(f"The reviewed role or qualification has changed: {key}")
    return chain


def publication_sources(root, specs, chain, *, offline):
    publications = {}
    for key, spec in specs.items():
        doc, metadata = house_document(root, HOUSE + spec["path"] + ".htm", offline=offline,
                                       expected=spec["sha256"], expanded_layout=True)
        publications[key] = {"source": metadata, "anchors": {
            address: doc.paragraphs[doc.at(address)][1] for address in spec["anchors"]}}
    original, amendment, commencement, latest = (publications[key]["anchors"] for key in (
        "1956-original", "2004-recast", "2004-commencement-act", "2026-amending-act"))
    if ("工事が完了したときも、同様とする。" not in original["CA00086"]
            or "前条第一項後段の規定による検査に合格したときは、その旨" not in original["CA00089"]
            or original["CA00090"] != "２　" + chain["notice_receipt_opening_duty"]
            or "前条第一項後段の規定による検査に合格した後でなければ" not in original["CA00091"]):
        raise ValueError("The 1956 inspection, notice and opening chain does not match its published anchors")
    if ("同条を第二十九条とする。" not in amendment["CA00163"]
            or "「公団等は、第十五条第一項」を「会社等は、第二十七条第一項」に改め" not in amendment["CA00163"]
            or "「道路管理者」を「有料道路管理者」に" not in amendment["CA00163"]
            or "又は指定区間内の一般国道」を加え、同条を第二十八条とする" not in amendment["CA00164"]
            or "工事が完了した場合には" not in amendment["CA00166"]
            or amendment["CA00167"] != "２　" + chain["interim_work_inspection"]
            or not amendment["CA00168"].endswith("同条を第二十七条とする。")
            or "日本道路公団等民営化関係法施行法（平成十六年法律第百二号）の施行の日から施行" not in amendment["DA00443"]
            or "政令で定める日から施行" not in commencement["DA00334"]
            or not latest["CA00153"].startswith("第三条　道路整備特別措置法")
            or "六月を超えない範囲内において政令で定める日から施行" not in latest["DA00167"]):
        raise ValueError("The recast, national branch or latest commencement clauses do not match the published anchors")
    return publications


def commencement_order(root, spec, *, offline):
    response, source = get_json(root, "detail/lawDetail", {"lawId": spec["ndl_id"]}, offline=offline)
    entry, = response["data"]
    if (source["sha256"] != spec["sha256"] or entry["law_id"] != spec["ndl_id"]
            or entry["law_no_str"] != "平成17年政令第200号"
            or entry["law_nm"] != COMMENCEMENT_ORDER_TITLE):
        raise ValueError("The commencement order identity differs from the official NDL index")
    return {"source": source, "title": entry["law_nm"], "number": entry["law_no_str"],
            "promulgated": entry["enact_promulgate_dt"], "establishes": "order identity and promulgation only"}


def checked_sample(raw, spec, articles, established, meta):
    if sha256(raw).hexdigest() != spec["held_out_sample_sha256"]:
        raise ValueError("The reviewed same-article sample must retain its frozen fingerprint")
    sample = json.loads(raw)
    row, = [r for r in sample["review"] if r["revision"] == CURRENT and r["article_number"] == "29"]
    article = articles["29"]
    if (any(sample[key] != meta[key] for key in ("asof", "bulk_sha256"))
            or row["source"]["sha256"] != established["indexed_source"]["sha256"]
            or row["article_path"] != article["path"]
            or row["class"] != "sequential-applicability"):
        raise ValueError("The held-out same-article observation and source edition differ")
    for record in row["anchors"] + row["candidates"]:
        relative = record["path"].removeprefix(article["path"] + "/")
        body = article["sentence_rows"][relative]
        start, stop = record["span"]
        if not 0 <= start < stop <= len(body) or body != record["text"] or body[start:stop] != record["quote"]:
            raise ValueError("A reviewed clause location or exact source span differs")
    return row


def checked_history(root, db, archive, spec, current, *, offline):
    url = f"{API}/law_revisions/{LAW}?response_format=json"
    path = root / "api" / "history" / f"{LAW}.json"

    def validate(candidate):
        if digest(candidate) != spec["law_history_sha256"]:
            raise ValueError("The pinned official edition list has changed")

    if not path.is_file() and not offline:
        fetch(url, path, validate)
    validate(path)
    catalogue = json.loads(path.read_bytes())
    by_revision = {row["law_revision_id"]: row for row in catalogue["revisions"]}
    hashes = spec["api_xml_sha256"]
    expected_editions = (set(hashes) - {MINISTRY, ROAD_ACT}) | {PROJECTED}
    if (catalogue["law_info"]["law_id"] != LAW or len(by_revision) != len(catalogue["revisions"])
            or set(by_revision) != expected_editions):
        raise ValueError("The catalogue does not cover exactly the pinned official edition set")
    records = []
    current_fingerprint = sha256(json_bytes(current["articles"])).hexdigest()
    for revision, row in sorted(by_revision.items()):
        status = row["current_revision_status"]
        date = row["amendment_enforcement_date"]
        availability = "law-api-v2"
        if revision == PROJECTED:
            if status != "UnEnforced" or date != row["amendment_scheduled_enforcement_date"]:
                raise ValueError("The archived future edition must remain explicitly unenforced")
            raw, checksum = source_bytes(root, archive, db, revision)
            kind, locator = db.execute("SELECT source,locator FROM revision WHERE id=?", (revision,)).fetchone()
            if checksum != spec["unenforced_bulk_sha256"] or kind != "bulk":
                raise ValueError("The unenforced projection must match its pinned bulk member")
            provenance = {"revision": revision, "sha256": checksum, "bulk_member": locator,
                          "url": f"https://laws.e-gov.go.jp/law/{LAW}/{revision.split('_', 1)[1]}"}
            availability = "official-bulk-projection"
        else:
            expected = "CurrentEnforced" if revision == CURRENT else "PreviousEnforced"
            if status != expected or row["repeal_status"] != "None":
                raise ValueError("The source catalogue's historical enforcement status has changed")
            raw, provenance = xml_record(root, {"revision": revision, "sha256": hashes[revision]}, offline=offline)
            if provenance["date"] != date or provenance["amendment"] != row["amendment_law_num"]:
                raise ValueError("The legal edition body and catalogue metadata differ")
        projection = sha256(json_bytes(article_parts(raw, ROUTE))).hexdigest()
        if projection != current_fingerprint:
            raise ValueError(f"A historical article's live wording or structure differs: {revision}")
        records.append({"source": provenance, "status": status, "release_channel": availability,
                        "catalogue_date_label": date, "catalogue_scheduled_date_label": row["amendment_scheduled_enforcement_date"],
                        "article_projection_sha256": projection})
    return {"catalogue": {"url": url, "sha256": spec["law_history_sha256"]}, "editions": records,
            "status_counts": dict(Counter(row["status"] for row in records)),
            "proof_eligibility": "The unenforced projection is a textual comparison only. Its date label is not a certification of commencement."}


def run(root, db, sources, sample, *, offline):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The index or official bulk source has changed")
    spec = json.loads(sources)
    with ZipFile(root / "bulk.zip") as archive:
        def verified(revision, route):
            return verified_edition(root, db, archive, {"revision": revision, "sha256": spec["api_xml_sha256"][revision]},
                                    route, offline=offline)
        host = verified(CURRENT, ROUTE)
        road_act = verified(ROAD_ACT, ("18",))
        ministry = verified(MINISTRY, ("16",))
        history = checked_history(root, db, archive, spec, host, offline=offline)
    review = checked_sample(sample, spec, host["articles"], host, meta)
    chain = inspect_chain(host["articles"], road_act["articles"], ministry["articles"])
    publications = publication_sources(root, spec["house_publications"], chain, offline=offline)
    order = commencement_order(root, spec["commencement_order"], offline=offline)
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "source_manifest_sha256": sha256(sources).hexdigest(),
            "held_out_sample_sha256": spec["held_out_sample_sha256"], "held_out_case": review,
            "host": host, "road_act": road_act, "ministry_rule": ministry, "history": history,
            "published_law": publications, "commencement_order_index": order, "operative_chain": chain,
            "classification": "sequential-applicability-under-valid-matched-notice-and-event-precedence",
            "formal_scope": [
                "A qualifying Article 29(1) notice comes from a company or local road corporation and is about a completed-work inspection pass for the same road and the same legally relevant work.",
                "Passing the §27(2) interim inspection is a separate predicate and cannot stand in for passing the §27(1) completion inspection.",
                "Historical and current proof use logical event order. The qualifying inspection pass precedes notice issuance, issuance is no later than receipt and an opening under §29(2) is no earlier than receipt. These are sequence ranks and do not impose a physical delay.",
                "For the two Article 29 rules the recipient holds the road-administrator role and may also hold the §18(4) toll-road-administrator role; the proof requires no disjoint-role presumption.",
                "Article 28 handles national motorways and designated segments of general national highways. The company-to-administrator Article 29(1) notice excludes those classes.",
            ],
            "unresolved": [
                "The audit makes no finding that one real project qualifies simultaneously under the permit route and the Article 18(2) municipal/prefectural route.",
                "Without delay is an unencoded timeliness condition. A lower event bound is only a necessary condition.",
                "The §18(2) notification about the work and the Road Act §18(2) public opening announcement are distinct from the §29(1) notification about the completion inspection.",
                "The NDL index identifies Order No. 200 of 2005. The exact effective day specified in its text is outside this replay. The 1956 and 2004 publications establish historical lineage, and full comparable e-Gov edition coverage starts September 2016.",
                "A reported eligibility event at the same timestamp as inspection is not sufficient chronology data. Prior-inspection ordering and source scope must be established for a real project.",
            ]}


MODEL = """inductive RoadClass where
  | nationalMotorway | designatedNationalSegment | other
  deriving DecidableEq

structure Inspection where
  work : Nat
  rank : Nat
  completion : Bool
  passed : Bool

structure Receipt where
  work : Nat
  issued : Nat
  received : Nat
  companyOrPublicCorporation : Bool

def completedBefore (work opening : Nat) (inspection : Inspection) : Prop :=
  inspection.work = work ∧ inspection.completion = true ∧ inspection.passed = true ∧
    inspection.rank < opening

def qualifyingNotice (road : RoadClass) (work : Nat) (inspection : Inspection)
    (notice : Receipt) : Prop :=
  road = .other ∧ notice.work = work ∧ notice.companyOrPublicCorporation = true ∧
    completedBefore work notice.issued inspection ∧ notice.issued ≤ notice.received

def article29DutyCandidate (road : RoadClass) (work opening : Nat) (isRoadAdmin : Bool)
    (inspection : Inspection) (notice : Receipt) : Prop :=
  isRoadAdmin = true ∧ qualifyingNotice road work inspection notice ∧ notice.received ≤ opening

def article29Bar (work opening : Nat) (isTollAdmin : Bool) (inspection : Inspection) : Prop :=
  isTollAdmin = true ∧ ¬ completedBefore work opening inspection

def article28Route (road : RoadClass) : Prop :=
  road = .nationalMotorway ∨ road = .designatedNationalSegment
"""

PROOFS = {
    "qualifying-opening-sequence-cannot-trigger-the-matched-bar": (
        "∀ road work opening isRoadAdmin isTollAdmin inspection notice,\n"
        "  article29DutyCandidate road work opening isRoadAdmin inspection notice →\n"
        "  ¬ article29Bar work opening isTollAdmin inspection",
        """by
  intro road work opening isRoadAdmin isTollAdmin inspection notice duty barred
  obtain ⟨_, ⟨_, _, _, ⟨matched, finished, passed, prior⟩, posted⟩, beforeOpening⟩ := duty
  exact barred.2 ⟨matched, finished, passed,
    Nat.lt_of_lt_of_le prior (Nat.le_trans posted beforeOpening)⟩"""),
    "excluded-national-routes-use-a-distinct-opening-branch": (
        "∀ road work inspection notice, article28Route road → ¬ qualifyingNotice road work inspection notice",
        """by
  intro road work inspection notice national noticeValid
  rcases national with motorway | designated
  · exact RoadClass.noConfusion (motorway.symm.trans noticeValid.1)
  · exact RoadClass.noConfusion (designated.symm.trans noticeValid.1)"""),
    "interim-pass-cannot-supply-the-completion-condition": (
        "∀ road work inspection notice, inspection.completion = false →\n"
        "  ¬ qualifyingNotice road work inspection notice",
        """by
  intro road work inspection notice interim noticeValid
  exact Bool.noConfusion (interim.symm.trans noticeValid.2.2.2.1.2.1)"""),
    "valid-at-receipt-with-both-roles-removes-the-inspection-bar": (
        "article29DutyCandidate .other 7 3 true ⟨7, 1, true, true⟩ ⟨7, 2, 3, true⟩ ∧\n"
        "  ¬ article29Bar 7 3 true ⟨7, 1, true, true⟩",
        """by
  refine ⟨⟨rfl, ⟨rfl, rfl, rfl, ⟨rfl, rfl, rfl, by decide⟩, by decide⟩, Nat.le_refl _⟩, ?_⟩
  exact fun barred => barred.2 ⟨rfl, rfl, rfl, by decide⟩"""),
    "receipt-alone-allows-a-premature-apparent-conflict": (
        "3 ≤ (3 : Nat) ∧ article29Bar 7 3 true ⟨7, 4, true, true⟩ ∧\n"
        "  ¬ article29DutyCandidate .other 7 3 true ⟨7, 4, true, true⟩ ⟨7, 2, 3, true⟩",
        """by
  refine ⟨Nat.le_refl _, ⟨rfl, ?_⟩, ?_⟩
  · exact fun completed => Nat.not_lt_of_ge (by decide : 3 ≤ 4) completed.2.2.2
  · exact fun duty => Nat.not_lt_of_ge (by decide : 2 ≤ 4) duty.2.1.2.2.2.1.2.2.2"""),
    "a-completion-pass-for-different-work-cannot-unlock-the-bar": (
        "article29Bar 7 3 true ⟨8, 1, true, true⟩ ∧\n"
        "  ¬ qualifyingNotice .other 7 ⟨8, 1, true, true⟩ ⟨7, 2, 3, true⟩",
        """by
  exact ⟨⟨rfl, fun passed => (by decide : (8 : Nat) ≠ 7) passed.1⟩,
    fun notice => (by decide : (8 : Nat) ≠ 7) notice.2.2.2.1.1⟩"""),
}


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    declarations, bindings = [], {}
    eligible = [record["source"]["revision"] for record in report["history"]["editions"]
                if record["status"] != "UnEnforced"]
    for case, (statement, proof) in PROOFS.items():
        binding = {"report_sha256": fingerprint, "kind": case, "reference_edition": CURRENT,
                   "enforced_host_editions_with_matching_projection": eligible}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
    raw = f"namespace {NAMESPACE}\n\n{MODEL}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n"
    return raw.encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/opposition-probability-review.json"))
    parser.add_argument("--sources", type=Path, default=Path("evidence/toll-road-opening-sources.json"))
    for output in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{output}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = run(args.data, db, args.sources.read_bytes(), args.sample.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    outputs = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("The exact source and proof replay differs from the retained result")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(log)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(len(bindings), "axiom-free toll-road opening timing certificates", flush=True)


if __name__ == "__main__":
    main()
