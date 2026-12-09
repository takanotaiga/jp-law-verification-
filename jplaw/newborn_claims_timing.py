"""Replay distinct domestic birth registration and newborn allowance timing rules."""
import argparse
import csv
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .counted_reference_index import source_bytes
from .currency_payment_basis import PageText
from .history_source_absence_audit import asof_body, unique_address
from .next_paragraph_exclusion import article_parts
from .prove import check
from .source import digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.NewbornClaimsTimingCertificates"
SNAPSHOT = "2026-12-08"
BIRTH = "2026-02-26"
LATE_CLAIM = "2026-03-16"
LAWS = {
    "allowance": ("346AC0000000073", {"claim": ("7", "1", ""), "general_start": ("8", "2", ""),
                                      "special_start": ("8", "3", ""), "disbursement": ("8", "4", "")}),
    "registration": ("322AC0000000224", {"inclusive_start": ("43", "1", ""), "domestic_period": ("49", "1", ""),
                                          "who_notifies": ("52", "1", "")}),
    "local_holidays": ("322AC0000000067", {"local_extension": ("4_2", "4", "")}),
    "allowance_ordinance": ("346M50000100033", {"recognition_form": ("1_4", "1", "")}),
}
PUBLIC = {
    "allowance": ("cfa-guide.html", "https://www.cfa.go.jp/policies/kokoseido/jidouteate/annai",
                  "1fe0fd9fc767b4dd1779e33eb87df6054f4825e5f7d0fa56b8bc39adeeb39bb7"),
    "birth_notification": ("yokohama-birth.html",
        "https://www.city.yokohama.lg.jp/kurashi/koseki-zei-hoken/todokede/koseki-juminhyo/todokede-touroku/koseki/syuxtusyou.html",
        "64a655825bbb4d7f87099a32e9e491b6d523ef20074b6c3f851e22e66f02a138"),
    "calendar": ("calendar.csv", "https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv",
                 "cec37a743c96995cdb9cb52b685c9003634682a9b0e1a640a6b9b96881fe964a"),
}
GUIDANCE_CLAIMS = {
    "default_and_exception": "児童手当は、原則、申請した月の翌月分からの支給となります。ただし、出生日や転入した日（異動日）が月末に近い場合、申請日が翌月になっても異動日の翌日から15日以内であれば、申請月分から支給します。",
    "birth_timing": "出生の日の翌日から15日以内に、現住所の市区町村に申請が必要です！",
    "late_effect": "申請が遅れると、原則、遅れた月分の手当を受けられなくなりますので、ご注意ください。",
}
GUIDANCE_BIRTH = {
    "domestic_timing": "生まれた日を含め14日以内",
    "closed_local_office": "14日目が区役所の閉庁日に当たるときは、翌開庁日が届出期間の末日となります。",
}
CUES = {
    "claim": ("その受給資格及び児童手当の額について、内閣府令で定めるところにより", "の認定を受けなければならない"),
    "general_start": ("認定の請求をした日の属する月の翌月から始め",),
    "special_start": ("住所を変更した場合又は災害その他やむを得ない理由", "やむを得ない理由がやんだ後十五日以内",
                      "前項の規定にかかわらず", "属する月の翌月から始める"),
    "disbursement": ("毎年二月、四月、六月、八月、十月及び十二月の六期",),
    "inclusive_start": ("届出期間は、届出事件発生の日からこれを起算する。",),
    "domestic_period": ("出生の届出は、十四日以内（国外で出生があつたときは、三箇月以内）にこれをしなければならない。",),
    "who_notifies": ("嫡出子出生の届出は、父又は母がこれをし",),
    "local_extension": ("地方公共団体の休日に当たるときは、地方公共団体の休日の翌日をもつてその期限とみなす",),
    "recognition_form": ("法第七条第一項の規定による児童手当の受給資格及びその額についての認定の請求",
                         "様式第二号による請求書を市町村長に提出する"),
}


def guidance_dates(guide_text, municipal_text):
    for page, expected in ((guide_text, GUIDANCE_CLAIMS), (municipal_text, GUIDANCE_BIRTH)):
        for meaning, quote in expected.items():
            if quote not in page:
                raise ValueError(f"A reviewed official statement of the date rules changed: {meaning}")
    return {"birth_notification_days_including_birth": 14, "allowance_days_after_birth": 15}


def read_public(root, *, offline):
    materials, info = {}, {}
    for key, (filename, url, checksum) in PUBLIC.items():
        path = root / "newborn-claims" / filename

        def validate(candidate):
            if digest(candidate) != checksum:
                raise ValueError(f"The pinned official material differs: {url}")

        if not path.exists() and not offline:
            fetch(url, path, validate)
        validate(path)
        materials[key] = path.read_bytes()
        info[key] = {"url": url, "sha256": checksum, "archive": path.relative_to(root).as_posix()}
    rules = guidance_dates(PageText(materials["allowance"]).text(), PageText(materials["birth_notification"]).text())
    dates = csv.DictReader(materials["calendar"].decode("cp932").splitlines())
    holidays = {date(*(int(part) for part in row["国民の祝日・休日月日"].split("/"))):
                row["国民の祝日・休日名称"] for row in dates}
    return info, rules, holidays


def month_index(value):
    return value.year * 12 + value.month - 1


def next_month(value):
    year, month = divmod(month_index(value) + 1, 12)
    return date(year, month + 1, 1).isoformat()


def calendar_examples(rules, holidays):
    birth = date.fromisoformat(BIRTH)
    registry = birth + timedelta(days=rules["birth_notification_days_including_birth"] - 1)
    benefit = birth + timedelta(days=rules["allowance_days_after_birth"])
    late = date.fromisoformat(LATE_CLAIM)
    ordinary_days = (birth, registry, registry + timedelta(days=1), benefit, late)
    if any(day in holidays or day.weekday() >= 5 for day in ordinary_days):
        raise ValueError("The modeled filing and cutoff days must be national non-holiday weekdays")
    if month_index(benefit) != month_index(birth) + 1 or month_index(late) != month_index(benefit):
        raise ValueError("The two allowance filing examples must fall in the month after the birth")
    return {"birth": BIRTH, "birth_notice_cutoff": registry.isoformat(), "15_day_allowance_cutoff": benefit.isoformat(),
            "late_allowance_claim": late.isoformat(), "timely_special_first_accrual_month": next_month(birth),
            "late_default_first_accrual_month": next_month(late),
            "boundary_cases": [
                {"birth_notice_filed": benefit.isoformat(), "allowance_claim_filed": benefit.isoformat(),
                 "birth_notification_timely": False, "uses_birth_allowance_exception": True, "first_accrual_month": next_month(birth)},
                {"birth_notice_filed": registry.isoformat(), "allowance_claim_filed": late.isoformat(),
                 "birth_notification_timely": True, "uses_birth_allowance_exception": False, "first_accrual_month": next_month(late)},
            ],
            "ordinary_days": [{"date": day.isoformat(), "iso_weekday": day.isoweekday(),
                               "national_holiday": day in holidays} for day in ordinary_days]}


def bindings(root, db, archive, *, offline):
    inputs = {}
    for key, (law, units) in LAWS.items():
        source, view = asof_body(root, law, date.fromisoformat(BIRTH), offline=offline)
        date_receipt, later = asof_body(root, law, date.fromisoformat(LATE_CLAIM), offline=offline)
        if date_receipt["sha256"] != source["sha256"]:
            raise ValueError("This case must retain the same legal body through both events")
        exact = {name: unique_address(view, addr) for name, addr in units.items()}
        current, = db.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced' AND repeal='None'", (law,)).fetchone()
        raw, checksum = source_bytes(root, archive, db, current)
        modern = article_parts(raw, tuple(dict.fromkeys(addr[0] for addr in units.values())))
        for label, (article, paragraph, _) in units.items():
            operative = exact[label]["direct_sentences"][0]["text"]
            first = f"Paragraph[{paragraph}]/ParagraphSentence[1]/Sentence[1]"
            if (any(cue not in operative for cue in CUES[label]) or operative != modern[article]["sentence_rows"][first]
                    or exact[label] != unique_address(later, units[label])):
                raise ValueError(f"The original and current scoped operative wording differs: {label}")
        if key == "allowance" and "出生" in exact["special_start"]["direct_sentences"][0]["text"]:
            raise ValueError("The statutory exception text and administrative application must remain distinct")
        inputs[key] = {"birth_date_body": source, "last_filing_date_body": date_receipt,
                       "current_bulk_source": {"revision": current, "sha256": checksum},
                       "reviewed_provisions": exact}
    return inputs


def run(root, db, *, offline):
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if metadata.get("index_ready") != "1" or metadata["asof"] != SNAPSHOT or digest(root / "bulk.zip") != metadata["bulk_sha256"]:
        raise ValueError("The legislative snapshot must match its original bulk archive")
    with ZipFile(root / "bulk.zip") as archive:
        sources = bindings(root, db, archive, offline=offline)
    materials, rules, holidays = read_public(root, offline=offline)
    return {"asof": SNAPSHOT, "bulk_sha256": metadata["bulk_sha256"], "sources": sources,
            "official_guidance": {"allowance": {**materials["allowance"], "wording": GUIDANCE_CLAIMS},
                                  "birth_notification": {**materials["birth_notification"], "wording": GUIDANCE_BIRTH},
                                  "national_calendar": materials["calendar"]},
            "validated_windows": rules, "example_calendar": calendar_examples(rules, holidays),
            "assumptions": [
                "Domestic birth and an otherwise eligible general claimant. The municipality receives legally adequate forms and recognizes benefit eligibility under Article 7.",
                "For the at-birth case the source for applying the 15-day exception is the Children and Families Agency's guidance. Article 8(3) itself states address changes or unavoidable impediments.",
                "The calendar witnesses use weekdays outside national holidays. Both unextended periods are modeled, with no additional local closure or exceptional delay assumed.",
                "Separate dates can be supplied for the birth notification and the recognition claim. The first accrual month describes entitlement months; Article 8(4) governs the separate disbursement calendar.",
            ],
            "limits": [
                "Registration abroad, public-employee routes, higher amounts under Article 9, missing documentation, discretionary relief, additional municipal holidays and dependence on real records are outside this proof.",
                "The statements concern modeled time cutoffs under the published rules. Individual filings and eligibility remain unverified.",
            ]}


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    calendar = report["example_calendar"]
    birth = date.fromisoformat(calendar["birth"])
    registry = date.fromisoformat(calendar["birth_notice_cutoff"])
    last = date.fromisoformat(calendar["15_day_allowance_cutoff"])
    late = date.fromisoformat(calendar["late_allowance_claim"])
    first = month_index(date.fromisoformat(calendar["timely_special_first_accrual_month"]))
    second = month_index(date.fromisoformat(calendar["late_default_first_accrual_month"]))
    inclusive = report["validated_windows"]["birth_notification_days_including_birth"]
    after = report["validated_windows"]["allowance_days_after_birth"]
    born, registered, latest, delayed = (d.toordinal() for d in (birth, registry, last, late))
    birth_month, later_month = month_index(birth), month_index(last)
    model = f"""def registryTimely (birth notification : Nat) : Prop :=
  birth ≤ notification ∧ notification ≤ birth + {inclusive - 1}

def allowanceException (birth application : Nat) : Prop :=
  birth < application ∧ application ≤ birth + {after}

def firstAccrualMonth (birth application birthMonth applicationMonth : Nat) : Nat :=
  if birth < application ∧ application ≤ birth + {after}
  then birthMonth + 1
  else applicationMonth + 1
"""
    proofs = {
        "same-postbirth-date-registry-cutoff-implies-the-allowance-window": (
            "∀ birth day, birth < day → registryTimely birth day → allowanceException birth day",
            f"""by
  intro birth day afterBirth registry
  exact ⟨afterBirth, Nat.le_trans registry.2 (Nat.add_le_add_left (by decide : {inclusive - 1} ≤ {after}) birth)⟩"""),
        "same-day-birth-claim-uses-ordinary-month-rule": (
            "∀ birth birthMonth, ¬ allowanceException birth birth ∧\n"
            "  firstAccrualMonth birth birth birthMonth birthMonth = birthMonth + 1",
            """by
  intro birth birthMonth
  refine ⟨fun h => Nat.lt_irrefl birth h.1, ?_⟩
  unfold firstAccrualMonth
  exact if_neg (fun h => Nat.lt_irrefl birth h.1)"""),
        "last-allowance-day-is-outside-domestic-registration-window": (
            f"¬ registryTimely {born} {latest} ∧ allowanceException {born} {latest} ∧\n"
            f"  firstAccrualMonth {born} {latest} {birth_month} {later_month} = {first}",
            "by unfold registryTimely allowanceException firstAccrualMonth; decide"),
        "timely-birth-registration-does-not-preserve-benefit-month-for-a-separate-late-claim": (
            f"registryTimely {born} {registered} ∧ ¬ allowanceException {born} {delayed} ∧\n"
            f"  firstAccrualMonth {born} {delayed} {birth_month} {later_month} = {second}",
            "by unfold registryTimely allowanceException firstAccrualMonth; decide"),
        "a-shared-14-day-count-and-a-shared-15-day-count-each-fail": (
            f"¬ registryTimely {born} {registered + 1} ∧ allowanceException {born} {registered + 1} ∧\n"
            f"  ¬ registryTimely {born} {latest} ∧ allowanceException {born} {latest}",
            "by unfold registryTimely allowanceException; decide"),
    }
    declarations, ids = [], {}
    for kind, (proposition, proof) in proofs.items():
        record = {"report_sha256": fingerprint, "kind": kind,
                  "birth_date_source_revisions": {k: v["birth_date_body"]["revision"] for k, v in report["sources"].items()}}
        identifier = sha256(json_bytes(record)).hexdigest()
        ids[identifier] = record
        declarations.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\n\n{model}\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    for key in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        value = run(args.data, db, offline=args.offline)
    raw, (lean, ids) = json_bytes(value), generate(value)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": ids})
    outputs = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != contents for path, contents in outputs):
        raise ValueError("The source replay differs from the retained timing evidence")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, output = check(proof, ids, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, contents in outputs:
            write_atomic(path, contents)
    print(len(ids), "axiom-free newborn-claims timing certificates", flush=True)


if __name__ == "__main__":
    main()
