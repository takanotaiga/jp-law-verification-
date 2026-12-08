"""Replay individually dated edits in an enacted paragraph and preserve fiscal applicability."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import archived_act, date_key
from .amendment_inventory import LEGAL_DATE, xml_supplements
from .article_text_history import paragraph
from .cite import ERA, NUM, number
from .dated_enactment import xml_record
from .early_commencement import extract_schedule, outer_text
from .linked_commencement import catalogue, scheduled_source
from .local_government_definition import LAW, bound_document, note_clauses, qualifier, read_clause
from .ndl_history import announcement_date, law_number_key
from .prove import check, lean_list, lean_string
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.PhasedAmendmentCertificates"
SELECTOR = rf"第(?P<article>{NUM})条第(?P<paragraph>{NUM})項第(?P<item>{NUM})号"
AMENDING_TARGET = re.compile(r"([^（]+)（([^（）]+)）の一部を次のように改正する。")
OPERAND = re.compile(
    rf"(?:(?:第(?P<article>{NUM})条|同条)?第(?P<paragraph>{NUM})項|(?P<same>同項))"
    rf"第(?P<first>{NUM})号(?:から第(?P<last>{NUM})号までの各号)?中"
    r"「(?P<old>[^「」]+)」を「(?P<new>[^「」]+)」に改め"
    r"(?P<tail>、|る。)"
)
PHASE_END = re.compile(rf"は(?P<when>公布の日|{LEGAL_DATE}|同年{NUM}月{NUM}日)から(?P<suffix>、|施行する。)")
FISCAL_CLAUSE = re.compile(rf"(?P<subjects>.+)は、(?P<year>{ERA}(?:元|{NUM})年)度の予算及び決算から適用する。")
FISCAL_YEAR = re.compile(
    rf"第{NUM}条　普通地方公共団体の会計年度は、毎年四月一日に始まり、翌年三月三十一日に終わるものとする。"
)
SPEECH_ID = re.compile(r"[0-9]{9}X[0-9]{11}_[0-9]{3}")
RELATED_OPERAND = re.compile(
    rf"(?:第(?P<article>{NUM})条|同条)第(?P<paragraph>{NUM})項第(?P<item>{NUM})号中")


def parse_edits(text):
    """Recover absolute addresses for a sequence of whole-token substitution commands."""
    edits = []
    pos = 0
    article, par = None, None
    while pos < len(text):
        found = OPERAND.match(text, pos)
        if not found:
            raise ValueError(f"Unrecognized substitution at character {pos + 1}")
        raw = found.groupdict()
        if raw["article"]:
            article = int(number(raw["article"]))
        elif not article:
            raise ValueError("Relative article has no previous address")
        if raw["paragraph"]:
            par = int(number(raw["paragraph"]))
        elif not par:
            raise ValueError("Relative paragraph has no previous address")
        first = int(number(raw["first"]))
        last = int(number(raw["last"])) if raw["last"] else first
        if not (0 < first <= last and 0 < article and 0 < par):
            raise ValueError("Invalid or reversed edit address")
        end = found.end()
        if (end == len(text)) != (raw["tail"] == "る。"):
            raise ValueError("The printed sequence of substitutions ends prematurely")
        edits.append({"start": pos, "end": end, "text": text[pos:end], "old": raw["old"], "new": raw["new"],
                      "article": article, "paragraph": par, "first": first, "last": last,
                      "coordinates": [[article, par, item] for item in range(first, last + 1)]})
        pos = end
    coordinates = [tuple(coord) for edit in edits for coord in edit["coordinates"]]
    if not coordinates or len(coordinates) != len(set(coordinates)):
        raise ValueError("The paragraph has an empty scope or duplicate item edits")
    return edits


def parse_calendar(source, issued):
    text = source["text"].removeprefix("第一条　この法律中")
    if text == source["text"]:
        raise ValueError("Unsupported phased commencement opener")
    exposed = outer_text(text)
    branches, offset, era_year = [], 0, None
    for match in PHASE_END.finditer(exposed):
        raw = text[offset:match.start()]
        date_text = match["when"]
        if date_text == "公布の日":
            day = issued
        elif date_text.startswith("同年"):
            if not era_year:
                raise ValueError("The relative calendar year has no antecedent")
            day = announcement_date(era_year + date_text.removeprefix("同年"))
        else:
            era_year = date_text.split("年", 1)[0] + "年"
            day = announcement_date(date_text)
        if not day or not raw or (branches and day <= branches[-1]["date"]):
            raise ValueError("The selected calendar phases are not strictly chronological")
        branches.append({"selector": raw, "date_text": date_text, "date": day})
        offset = match.end()
        if match["suffix"] == "施行する。":
            break
    if (len(branches) != 3 or branches[0]["date_text"] != "公布の日" or
            not branches[1]["selector"].endswith("（以下「予算関係の改正規定」という。）") or
            not branches[2]["selector"].startswith("その他の改正規定並びに")):
        raise ValueError("Expected the publication, budget and residual phases in the original source")
    if not text[offset:].startswith("ただし、"):
        raise ValueError("The original phase selection has no separately stated application clause")
    fiscal = FISCAL_CLAUSE.fullmatch(text[offset:].removeprefix("ただし、"))
    if not fiscal:
        raise ValueError("The accounting-year application is unresolved")
    first_year = date.fromisoformat(announcement_date(fiscal["year"] + "一月一日")).year
    match = re.compile(SELECTOR + "の改正規定")
    express = [[int(number(coordinate)) for coordinate in row.groups()]
               for row in match.finditer(outer_text(branches[0]["selector"]))]
    if not express:
        raise ValueError("The original publication phase has no explicit numbered edit")
    return {"branches": branches, "express": express, "application": {"text": text[offset:],
            "subjects": fiscal["subjects"], "first_fiscal_year": first_year}}


def date_of(calendar, coordinate, budget):
    express = bool(coordinate in calendar["express"])
    if budget is None or (express and budget):
        return None
    return calendar["branches"][0 if express else 1 if budget else 2]["date"]


def original_sources(root, history, entry, schedule, *, offline):
    """Compare the same amending-law supplement across independently fetched e-Gov revisions."""
    editions = {row["xml"]["revision"]: row["xml"] for row in history["editions"]}
    if not editions or editions.keys() != entry["supplements"].keys():
        raise ValueError("The comparison edition set has changed")
    expected = schedule["text"].removeprefix("第一条　")
    matches = []
    for revision, edition in sorted(editions.items()):
        xml, source = xml_record(root, {k: edition[k] for k in ("revision", "sha256")}, offline=offline)
        supplement = xml_supplements(xml).get(entry["record"]["law_number"])
        if supplement is None:
            raise ValueError("A compared edition lacks the source amending statute")
        sentences = supplement["opening_sentences"]
        if "".join(sentence["text"] for sentence in sentences) != expected:
            raise ValueError("The reproduced commencement wording differs from the comparison edition")
        matches.append({"source": source, "path": supplement["path"], "sentences": sentences})
    return matches


def source_identity(root, document, entry, source, target, comparison, *, offline):
    opening = paragraph(document, target["opening"])
    declared = AMENDING_TARGET.fullmatch(opening["text"])
    if not declared or declared[1] != "地方自治法":
        raise ValueError("The House publication does not name the Local Autonomy Act")
    prim = catalogue(root, target["catalogue"], offline=offline)
    fact = catalogue(root, target["printed_number_catalogue"], offline=offline)
    intended = target["catalogue"]["law_number"]
    printed = law_number_key(declared[2])
    observed = [event for event in prim["events"] if event["related_ndl_id"] == source["id"]]
    if (prim["title"] != declared[1] or len(observed) != 1 or observed[0] != entry["record"]["ndl_event"]
            or printed != target["printed_number_catalogue"]["law_number"] or fact["title"] == declared[1]
            or printed == intended or not comparison):
        raise ValueError("The incoherent opening is not independently grounded")
    return {"opening": opening, "catalogue_event": observed[0],
            "intended": {"number": intended, "title": prim["title"], "catalogue": prim["sources"]},
            "printed": {"number": printed, "title_by_number": fact["title"], "catalogue": fact["sources"]},
            "classification": "mismatched-law-number-in-house-publication",
            "signed_original_text": "unverified",
            "basis": "title, independent catalogue amendment relation, and e-Gov supplement concordance"}


def audited_edits(document, spec, calendar, publication_day):
    source = paragraph(document, spec["paragraph"])
    edits = parse_edits(source["text"])
    reviews = spec["classification"]
    if len(edits) != len(reviews):
        raise ValueError("One or more edits lack a date-selector review")
    for edit, review in zip(edits, reviews, strict=True):
        binding = sha256(edit["text"].encode()).hexdigest()
        if binding != review["sha256"] or review["budget"] not in (True, False, None) or not review["basis"].strip():
            raise ValueError("An edit no longer matches its reviewed subject-matter classification")
        supporting = [paragraph(document, anchor) for anchor in review.get("anchors", [])]
        edit["review"] = {**review, "supporting_text": supporting}
        edit["targets"] = [{"coordinate": address, "date": date_of(calendar, address, review["budget"])}
                           for address in edit["coordinates"]]
        if any(row["date"] and row["date"] < publication_day for row in edit["targets"]):
            raise ValueError("The interpreted operation predates the amending publication")
    return {"source": source, "edits": edits}


def fiscal_operation(document, spec, calendar):
    heading = paragraph(document, spec["heading"])
    clause = paragraph(document, spec["article"])
    coordinate = re.fullmatch(rf"第({NUM})条　(.+)", clause["text"])
    topic = re.fullmatch(r"（([^）]+)）", heading["text"])
    if (not topic or not coordinate or clause["paragraph"] != heading["paragraph"] + 1
            or topic[1] not in outer_text(calendar["branches"][1]["selector"])
            or topic[1] not in outer_text(calendar["application"]["subjects"])):
        raise ValueError("The finance title is not selected by both the commencement and fiscal clauses")
    year_rule = paragraph(document, spec["fiscal_year"])
    if not FISCAL_YEAR.fullmatch(year_rule["text"]):
        raise ValueError("The enacted fiscal-year definition differs")
    savings = [paragraph(document, anchor) for anchor in spec["savings"]]
    if (len(savings) != 3 or any("なお従前の例による" not in row["text"] for row in savings)
            or "予算関係の改正規定の施行" not in savings[0]["text"]):
        raise ValueError("The enacted special fiscal protections are not the reviewed clauses")
    target = [int(number(coordinate[1])), 0, 0]
    first_year = calendar["application"]["first_fiscal_year"]
    return {"heading": heading, "article": clause, "coordinate": target, "commencement": date_of(calendar, target, True),
            "fiscal_year_rule": year_rule, "first_fiscal_year": first_year,
            "first_fiscal_year_start": date(first_year, 4, 1).isoformat(), "savings": savings}


def speech_evidence(root, spec, *, offline):
    identifier = spec["id"]
    if not SPEECH_ID.fullmatch(identifier):
        raise ValueError("Invalid Diet speech identity")
    url = f"https://kokkai.ndl.go.jp/api/speech?speechID={identifier}&recordPacking=json"
    archive = root / "diet" / f"{identifier}.json"

    def validate(candidate):
        raw = candidate.read_bytes()
        speech, = json.loads(raw)["speechRecord"]
        quote = spec["quote"]
        if (sha256(raw).hexdigest() != spec["sha256"] or speech["speechID"] != identifier
                or speech["speech"].count(quote) != 1):
            raise ValueError("The Diet proceedings no longer match the archived evidence")
        return {"url": url, "viewer": speech["speechURL"], "sha256": spec["sha256"], "id": identifier,
                "speaker": speech["speaker"], "date": speech["date"], "quote": quote}

    if not archive.exists():
        if offline:
            raise ValueError("The Diet proceedings are missing from the offline archive")
        fetch(url, archive, validate)
    return validate(archive)


def intervening(root, entries, reviews, from_day, through_day, fragment, *, offline):
    cohort = {identity for identity, entry in entries.items()
              if from_day < entry["record"]["earliest_label"] <= through_day}
    if cohort != {review["id"] for review in reviews} or len(cohort) != len(reviews):
        raise ValueError("The intervening Local Autonomy Act catalogue is not fully reviewed")
    dates = {tuple(item["coordinate"]): item["date"] for edit in fragment["edits"] for item in edit["targets"]}
    rows = []
    for review in reviews:
        entry = entries[review["id"]]
        doc, _ = bound_document(root, entry, offline=offline)
        begin, end = (doc.at(review[key]) for key in ("start", "stop"))
        opening = paragraph(doc, begin)
        coordinate = read_clause(doc, begin, opening)
        if (not qualifier(doc, opening, begin)
                or note_clauses(entry["record"]["ndl_event"]["note"]) != [coordinate]
                or end <= begin + 1):
            raise ValueError("The intervening amendment coordinate is unresolved")
        body = [paragraph(doc, i) for i in range(begin + 1, end)]
        if sha256(json_bytes(body)).hexdigest() != review["body_sha256"]:
            raise ValueError("The intervening amendment's reviewed body differs")
        calendar = extract_schedule(doc, entry["record"]["earliest_label"])
        window = calendar.get("general")
        if not window or calendar.get("reason") or calendar["exceptions"]:
            raise ValueError("The intervening amendment has unresolved dates")
        coords = []
        for text_source in body:
            current_article = None
            for match in RELATED_OPERAND.finditer(outer_text(text_source["text"])):
                if match["article"]:
                    current_article = int(number(match["article"]))
                if not current_article:
                    raise ValueError("The intervening operation has an unresolved article")
                affected = [current_article, int(number(match["paragraph"])), int(number(match["item"]))]
                coords.append(affected)
        overlapping = [{"coordinate": c, "earlier_publication_edit_commencement": dates[tuple(c)],
                        "intervening_precedes_commencement": bool(dates[tuple(c)] and window["latest"] < dates[tuple(c)])}
                       for c in coords if tuple(c) in dates]
        if not overlapping:
            raise ValueError("No projected intervening overlap matches the reviewed case")
        rows.append({"id": review["id"], "law_number": entry["record"]["law_number"],
                     "publication": entry["house"], "catalogue_event": entry["record"]["ndl_event"],
                     "opening": opening, "boundary": paragraph(doc, end), "body": body,
                     "schedule": calendar, "addresses": coords, "same_addresses": overlapping,
                     "complete_combined_text": "unverified"})
    return rows


def evaluate(root, history, previous, spec, *, offline):
    if history["law"] != LAW or previous["law"] != LAW:
        raise ValueError("Expected the Local Autonomy Act histories")
    entries = {entry["ndl_id"]: entry for entry in history["amendments"]}
    law = spec["amending_act"]
    identity = law["id"]
    if identity not in previous["priority_remaining"]:
        raise ValueError("The amending publication is outside the current priority cohort")
    doc, source = archived_act(root, law, entries, offline=offline)
    index = catalogue(root, law, offline=offline)
    schedule = scheduled_source(doc, spec["schedule"])
    calendar = parse_calendar(schedule, source["promulgated"])
    last_day = calendar["branches"][-1]["date"]
    if any(not event["promulgated"] or event["promulgated"] <= last_day for event in index["events"]):
        raise ValueError("The amending statute has a further amendment that requires review")
    comparison = original_sources(root, history, entries[identity], schedule, offline=offline)
    finding = source_identity(root, doc, entries[identity], source, spec["target_law"], comparison, offline=offline)
    fragment = audited_edits(doc, spec["edits"], calendar, source["promulgated"])
    finance = fiscal_operation(doc, spec["finance"], calendar)
    followups = intervening(root, entries, spec["intervening_amendments"], source["promulgated"], last_day,
                           fragment, offline=offline)
    proceedings = [speech_evidence(root, row, offline=offline) for row in spec["proceedings"]]
    dated = [subject for edit in fragment["edits"] for subject in edit["targets"] if subject["date"]]
    return {"law": LAW, "amending_act": source, "opening_number_finding": finding,
            "schedule": {**calendar, "source": schedule, "comparison_editions": comparison},
            "article_two": fragment, "finance": finance, "intervening_amendments": followups, "proceedings": proceedings,
            "counts": {"source_paragraph_replacements": len(fragment["edits"]), "dated_item_effects": len(dated),
                       "comparison_editions": len(comparison), "intervening_amendments": len(followups),
                       "intervening_same_coordinates": sum(len(row["same_addresses"]) for row in followups)},
            "priority_without_this_article_level_review": [law for law in previous["priority_remaining"] if law != identity],
            "unverified": ["complete-1963-and-1964-article-two-editions", "text-of-signed-1963-original",
                           "all-fiscal-and-nonfiscal-operations-of-the-1963-act", "fact-specific-fiscal-application",
                           "complete-citation-date-text"]}


def generate(report):
    bindings, statements = {}, []

    def cert(binding, proposition):
        name = sha256(json_bytes(binding)).hexdigest()
        if name in bindings:
            raise ValueError("Duplicate phased-amendment evidence")
        bindings[name] = binding
        statements.append(f"theorem cert_{name} :\n  {proposition} := rfl\n#print axioms cert_{name}")

    def coord(coordinate):
        return f"⟨{coordinate[0]}, {coordinate[1]}, {coordinate[2]}⟩"

    def some_date(day):
        return f"some {date_key(day)}" if day else "none"

    def select(address, budget):
        subject = f"(some {str(budget).lower()})" if budget is not None else "none"
        return f"commencement {dates} {express} {coord(address)} {subject}"

    def number_of(record):
        return int(record["number"].rsplit("第", 1)[1][:-1])

    scope = {"publication": report["amending_act"]["publication"]}
    calendar = report["schedule"]
    phases = [date_key(phase["date"]) for phase in calendar["branches"]]
    dates = f"⟨{phases[0]}, {phases[1]}, {phases[2]}⟩"
    express = lean_list(calendar["express"], coord)
    finding = report["opening_number_finding"]
    intended, printed = (number_of(finding[field]) for field in ("intended", "printed"))
    cert({**scope, "kind": "printed-law-number-conflicts-with-independent-catalogue", "finding": finding},
         f"conflictingNumbers {printed} {intended} {printed} = true")
    cert({**scope, "kind": "three-distinct-ordered-commencement-phases", "source": calendar["source"]},
         f"({phases[0]} < {phases[1]} && {phases[1]} < {phases[2]}) = true")
    fragment = report["article_two"]
    for edit in fragment["edits"]:
        basis = {**scope, "source": fragment["source"], "span": [edit["start"], edit["end"]]}
        if edit["first"] != edit["last"]:
            coordinates = lean_list(edit["coordinates"], coord)
            cert({**basis, "kind": "inclusive-item-span"},
                 f"itemSpan {edit['article']} {edit['paragraph']} {edit['first']} {edit['last']} = {coordinates}")
        for target in edit["targets"]:
            selection = select(target["coordinate"], edit["review"]["budget"])
            binding = {**basis, "coordinate": target["coordinate"], "review": edit["review"]}
            cert({**binding, "kind": "select-commencement-at-item-granularity"},
                 f"{selection} = {some_date(target['date'])}")
            if target["date"]:
                day = date.fromisoformat(target["date"])
                before = date_key((day - timedelta(days=1)).isoformat())
                after = date_key(day.isoformat())
                old, new = lean_string(edit["old"]), lean_string(edit["new"])
                cert({**binding, "kind": "quoted-fragment-before-commencement"},
                     f"operandAt {before} ({selection}) {old} {new} = some {old}")
                cert({**binding, "kind": "quoted-fragment-on-commencement"},
                     f"operandAt {after} ({selection}) {old} {new} = some {new}")
    finance = report["finance"]
    year = finance["first_fiscal_year"]
    whole = select(finance["coordinate"], True)
    cert({**scope, "kind": "budget-commencement", "source": finance["heading"]},
         f"{whole} = {some_date(finance['commencement'])}")
    start_of_year = date_key(finance["first_fiscal_year_start"])
    cert({**scope, "kind": "first-budget-year-begins-after-the-edit-commences", "source": finance["fiscal_year_rule"]},
         f"(fiscalYearStart {year} == {start_of_year} && {date_key(finance['commencement'])} < {start_of_year}) = true")
    cert({**scope, "kind": "prior-fiscal-year-and-first-covered-fiscal-year", "source": calendar["application"]},
         f"(! appliesToFiscalYear {year} {year - 1} && appliesToFiscalYear {year} {year}) = true")
    for row in report["intervening_amendments"]:
        for shared in row["same_addresses"]:
            observed = date_key(row["schedule"]["general"]["latest"])
            term = date_key(shared["earlier_publication_edit_commencement"])
            addresses = lean_list(row["addresses"], coord)
            cert({**scope, "kind": "intervening-commencement-at-the-same-coordinate", "intervening": row["publication"],
                  "coordinate": shared["coordinate"], "source": row["opening"]},
                 f"(({addresses} : List Coordinate).contains {coord(shared['coordinate'])} && {observed} < {term}) = true")
    header = ("import JPVerify.PhasedAmendment\nopen JPVerify.PhasedAmendment\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "previous", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    payloads = {name: getattr(args, name).read_bytes() for name in ("historical", "previous", "review")}
    report = evaluate(args.data, *(json.loads(payload) for payload in payloads.values()), offline=args.offline)
    report["inputs"] = {name: sha256(payload).hexdigest() for name, payload in payloads.items()}
    raw, (source, bindings) = json_bytes(report), generate(report)
    kernel_paths = ("lean-toolchain", "JPVerify/PhasedAmendment.lean", "JPVerify/CommencementSchedule.lean")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest() for path in kernel_paths}})
    outputs = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("The phased-amendment evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "PhasedAmendmentCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
