"""Reconstruct the 2005 Civil Execution Act deposit paragraph at its change boundary."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import LEGAL_DATE, xml_supplements
from .article_text_history import ARTICLE, address
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .dependency_scope import qualified_opening, reaches, textual_edits
from .early_commencement import extract_schedule, selector_membership
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import direct_scope, event_clauses, identity, interval, pinned_rows
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.CivilExecutionDepositHistoryCertificates"
RECOVERED = "paragraph-reconstructed-under-reviewed-dated-deposit-amendment"
LAW = "354AC0000000004"
LAW_NUMBER = "昭和54年法律第4号"
TITLE = "民事執行法"
TARGET = (156,)
ACT = "平成16年法律第152号"
INTERMEDIARY = "平成16年法律第88号"
INDIRECT = "平成16年法律第165号"
SETTING_ORDER = "平成16年政令第418号"
IMPLEMENTING_ORDER = "平成16年政令第419号"
SOURCE_LAW = "明治26年勅令第261号"
APPENDIX_AREA = "supplement"
CATALOGUE_START = "2002-01-01"
TRANSITION_ARTICLES = (3, 8, 9, 10)
INSERTION = re.compile(
    r'第百五十六条第一項中「([^」]+)」の下に「([^」]+)」を加え、'
    r'同条第二項中「([^」]+)」の下に「([^」]+)」を加える。'
)


def observations(root, authority, bracket, later, *, offline):
    if bracket["status"] != "bracketing-displays-agree" or set(bracket["selected"]) != {"before", "after"}:
        raise ValueError("A verified two-sided legacy comparison is required")
    selected = bracket["selected"]
    prior = {row["source"]["timestamp"]: row for row in bracket["observations"] if row["source"]["timestamp"] in selected.values()}
    stamps = (*selected.values(), later["timestamp"])
    if len(set(stamps)) != 3 or len(prior) != 2:
        raise ValueError("Three distinct display timestamps are required")
    window = {**capture_window(bracket["citation"]["asof"]), "captures": [
        *({"timestamp": stamp, "sha256": row["source"]["sha256"]} for stamp, row in prior.items()), later]}
    views = {}
    for raw, source in captures(root, statute_path(LAW), window, offline=offline):
        stamp = source["timestamp"]
        day = capture_time(stamp).astimezone(JAPAN).date().isoformat()
        first, second = [project(raw, authority, ["156", str(n), ""]) for n in (1, 2)]
        if any(p["status"] != "observed" or len(p["units"]) != 1 or p["units"][0]["children"]
               for p in (first, second)):
            raise ValueError("Deposit text must be two independently addressable legacy paragraphs")
        if stamp in prior and prior[stamp] != {"source": source, "day_jst": day, "projection": first}:
            raise ValueError("Legacy citation projection differs from its archived bytes")
        views[stamp] = {"source": source, "day": day, "paragraphs": [first["units"][0], second["units"][0]],
                        "printed_uncommenced": first["printed_uncommenced"], "latest_amendment": first["latest_amendment"]}
    return {side: views[stamp] for side, stamp in {**selected, "later": later["timestamp"]}.items()}


def xml_article(nodes, sentences, root, article):
    route = re.compile(r"(?:/(?:Part|Chapter|Section|Subsection|Division)\[\d+\])*/Article\[\d+\]")
    matches = [path for path, node in nodes.items() if path.startswith(root + "/") and
               route.fullmatch(path.removeprefix(root)) and node == ("Article", str(article), 0, 0, 0)]
    article_path, = matches
    groups = {}
    for path, text in sentences.items():
        match = re.fullmatch(r"/Paragraph\[(\d+)\]/ParagraphSentence\[1\]/Sentence\[\d+\]",
                             path.removeprefix(article_path))
        if match:
            paragraph = int(match[1])
            if nodes[article_path + f"/Paragraph[{paragraph}]"][:2] != ("Paragraph", str(paragraph)):
                raise ValueError("Unexpected source paragraph numbering")
            groups.setdefault(paragraph, []).append({"path": path, "text": text})
    return {n: {"number": n, "sentences": rows, "text": "".join(row["text"] for row in rows)}
            for n, rows in groups.items()}


def main_scope(document, spec, coordinate):
    rows, boundary = pinned_rows(document, spec["region"])
    expected_prefix = "DA" if coordinate[0] == APPENDIX_AREA else "CA"
    if not rows[0]["anchor"].startswith(expected_prefix) or qualified_opening(rows[0], TITLE, LAW_NUMBER) != coordinate[2]:
        raise ValueError("Direct amendment does not identify the catalogue clause and target statute")
    if not boundary or not (boundary["text"].startswith("（") or boundary["text"] == "附　則"):
        raise ValueError("Incomplete direct amendment block")
    return rows, boundary


def bounded_residue(rows):
    positions = {row["anchor"]: i for i, row in enumerate(rows) if row["anchor"]}
    heading, operation, new_subdivision, new_division, following = (
        positions[a] for a in ("CA00234", "CA00239", "CA00240", "CA00309", "CA00320"))
    if (not 0 < heading < operation < new_subdivision < new_division < following or
            [row["text"] for row in rows[heading:heading + 2]] != [
                "第二章第二節第四款中第百四十三条の前に次の目名を付する。", "第一目　債権執行等"] or
            [row["text"] for row in rows[new_subdivision:new_subdivision + 2]] != [
                "第二章第二節第四款中第百六十七条の次に次の一目を加える。", "第二目　少額訴訟債権執行"] or
            [row["text"] for row in rows[new_division:new_division + 2]] != [
                "第二章第二節に次の一款を加える。", "第五款　扶養義務等に係る金銭債権についての強制執行の特例"]):
        raise ValueError("Operative boundaries of the division changes differ")
    insertions = (rows[new_subdivision + 2:new_division], rows[new_division + 2:following])
    actual = [address(match[0]) for group in insertions for row in group if (match := ARTICLE.match(row["text"]))]
    if actual != [(167, n) for n in range(2, 17)]:
        raise ValueError("The inserted subdivisions contain a different sequence of new articles")
    # Article 167-14 applies parts of the existing division by reference. Its text
    # belongs to the new article. It does not rewrite the cited paragraphs.
    remaining = rows[1:heading] + rows[heading + 2:operation] + rows[operation + 1:new_subdivision] + rows[following:]
    result = direct_scope(remaining, {})
    if result["scope"] is None or reaches(result["scope"], "main", TARGET):
        raise ValueError(f"Unresolved residue in the primary amendment: {result.get('reason')}")
    return {**result, "instruction": rows[operation], "heading_operation": rows[heading:heading + 2],
            "inserted_article_numbers": actual, "insertion_openings": [rows[new_subdivision], rows[new_division]],
            "small_claims_reference": rows[new_division - 1]}


def indirect_scope(document, spec, coordinate, record):
    rows, boundary = pinned_rows(document, spec["region"])
    title = record["title"]
    if coordinate != (APPENDIX_AREA, "条", 4) or qualified_opening(rows[0], title, INTERMEDIARY) != 4:
        raise ValueError("Indirect enactment does not identify the intermediary statute")
    match = re.fullmatch(
        rf"附則第({NUM})条を附則第({NUM})条とし、附則第({NUM})条を附則第({NUM})条とし、"
        rf"附則第({NUM})条を附則第({NUM})条とし、附則第({NUM})条の次に次の一条を加える。", rows[1]["text"])
    if not match or len(rows) != 5:
        raise ValueError("Unsupported intermediary renumbering and insertion")
    operands = [int(number(n)) for n in match.groups()]
    base = operands[-1]
    if operands[:-1] != [base + 3, base + 4, base + 2, base + 3, base + 1, base + 2]:
        raise ValueError("Intermediary supplementary renumbering is not consecutive")
    if (qualified_opening(rows[3], "日本郵政公社による証券投資信託の受益証券の募集の取扱い等のための日本郵政公社の業務の特例等に関する法律", INDIRECT) != base + 1 or
            boundary is None or not boundary["text"].startswith("（")):
        raise ValueError("The newly inserted intermediary article scope is not established")
    schedule, next_heading = pinned_rows(document, spec["schedule"])
    early = re.search(r"ただし、(附則第四条及び第五条の規定)は、公布の日から施行する。$", schedule[0]["text"])
    if len(schedule) != 1 or not early or selector_membership(early[1], coordinate) is not True:
        raise ValueError("Intermediary changes are not isolated as a publication-day operation")
    return {"source": rows, "boundary": boundary, "unaffected_intermediary_clause": 93,
            "insertion_after": base, "renumbering": list(zip(operands[:-1:2], operands[1:-1:2])),
            "schedule": schedule, "schedule_boundary": next_heading}


def amendments(root, authority, spec, first, later, *, offline):
    refreshed = lookup(root, LAW_NUMBER, offline=offline)
    current, = refreshed["matches"]
    if current["ndl_id"] != authority["ndl_id"] or spec["catalogue_start"] != CATALOGUE_START:
        raise ValueError("Unexpected historical catalogue identity or lower bound")

    def inventory(row):
        return [event for event in row["events"] if event["promulgated"] and CATALOGUE_START <= event["promulgated"] <= later]

    events = inventory(current)
    if events != inventory(authority):
        raise ValueError("The National Diet Library catalogue window has changed")
    keyed = {law_number_key(event["announcement"]): event for event in events}
    if len(events) != len(keyed) or keyed.keys() != spec["events"].keys():
        raise ValueError("Incomplete or duplicated direct and indirect amendments in the catalogue window")
    reviewed, documents = [], {}
    for law, event in keyed.items():
        review = spec["events"][law]
        doc, source, record = identity(root, law, review["house"], offline)
        if event["promulgated"] != record["promulgated"]:
            raise ValueError("Publication day differs between catalogue and enactment")
        _, clauses = event_clauses(current, {"ndl_id": record["ndl_id"]})
        coordinate, = clauses
        documents[law] = doc, record
        row = {"number": law, "event": event, "clause": coordinate, "publication": source, "catalogue": record["sources"]}
        if law == INDIRECT and event["relation"] == "改正附則への改正":
            intermediary = documents[INTERMEDIARY][1]
            row["indirect"] = indirect_scope(doc, review, coordinate, intermediary)
        elif law == "平成15年法律第134号":
            schedule, boundary = pinned_rows(doc, review["region"])
            published = extract_schedule(doc, event["promulgated"])
            if (event["relation"] != "改正" or published.get("reason") or published["exceptions"] or
                    schedule != [published["source"]] or published["general"]["latest"] >= first):
                raise ValueError("Pre-bracket amendment may still affect the observed starting text")
            published_block = main_scope(doc, {"region": review["amendment_block"]}, coordinate)
            row["prebaseline"] = {"schedule": published, "boundary": boundary, "opening": published_block[0][0]}
        elif event["relation"] == "改正":
            rows, boundary = main_scope(doc, review, coordinate)
            result = bounded_residue(rows) if law == ACT else direct_scope(rows[1:], {})
            if result["scope"] is None or reaches(result["scope"], "main", TARGET):
                raise ValueError(f"Unresolved or overlapping Article 156 amendment scope: {law}")
            row["direct"] = {**result, "opening": rows[0], "boundary": boundary, "block_sha256": review["region"]["sha256"]}
        else:
            raise ValueError(f"Unrecognized relation in the reviewed catalogue window: {event}")
        reviewed.append(row)
    indirect, = [row["indirect"] for row in reviewed if row["number"] == INDIRECT]
    bound, = [row for row in reviewed if row["number"] == INTERMEDIARY]
    clause = bound["clause"]
    if clause != (APPENDIX_AREA, "条", indirect["unaffected_intermediary_clause"]) or clause[2] > indirect["insertion_after"]:
        raise ValueError("Indirect amendment overlaps the clause supplying the direct Civil Execution Act change")
    return {"from": CATALOGUE_START, "through": later, "catalogue_sources": current["sources"],
            "catalogue_search": refreshed["search"], "events": reviewed}, documents[ACT]


def implemented_day(root, source_xml, citation, spec, title, *, offline):
    revision, nodes, sentences, supplements = source_xml
    witness = supplements[IMPLEMENTING_ORDER]
    path = witness["path"] + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
    text = sentences[path]
    match = re.fullmatch(rf"この政令は、{re.escape(title)}（以下「改正法」という。）の施行の日（({LEGAL_DATE})）から施行する。", text)
    if (not match or revision["revision"] != citation["revision"] or revision["sha256"] != citation["source_sha256"] or
            law_number_key(revision["law_number"]) != SOURCE_LAW or law_number_key(revision["amendment"]) != IMPLEMENTING_ORDER or
            nodes[witness["path"]][0] != "SupplProvision"):
        raise ValueError("Citation source does not independently identify the Act's general commencement")
    day = announcement_date(match[1])
    orders = lookup(root, SETTING_ORDER, offline=offline)
    order, = orders["matches"]
    if (day is None or order["ndl_id"] != spec["order_ndl_id"] or
            order["title"] != title + "の施行期日を定める政令" or day != revision["date"] or order["promulgated"] > day):
        raise ValueError("Commencement order identity or stated date differs from citation-source XML")
    return {"date": day, "source_revision": revision, "path": path, "text": text,
            "setting_order": {"number": SETTING_ORDER, "ndl_id": order["ndl_id"], "title": order["title"],
                              "catalogue": order["sources"], "search": orders["search"]}}


def source_edition(root, spec, *, offline, extra_kinds=()):
    raw, revision = xml_record(root, spec, offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds=extra_kinds)
    return revision, nodes, sentences, xml_supplements(raw)


def amendment_schedule(document, record, recipe, day, comparison):
    actual = extract_schedule(document, record["promulgated"])
    rows, boundary = pinned_rows(document, recipe["schedule"])
    exceptions = actual["exceptions"]
    targets = [re.fullmatch(rf"附則第({NUM})条の規定(?:中[^。]+の改正規定)?", row["selector"]) for row in exceptions]
    if (actual.get("reason") or actual["separate_application"] or rows != [actual["source"], *(r["source"] for r in exceptions)] or
            len(targets) != 2 or not all(targets)):
        raise ValueError("Unresolved commencement exceptions to the operative statute")
    target_numbers = [int(number(match[1])) for match in targets]
    official = comparison[3][ACT]
    general = actual["source"]["text"].split("　", 1)[1].partition("ただし、")[0]
    window = interval(actual["general"])
    if (target_numbers != [28, 37] or not window[0] <= day <= window[1] or
            [row["text"] for row in official["opening_sentences"]] != [general]):
        raise ValueError("General commencement or linked supplementary scope differs from the dated evidence")
    return {"published": actual, "boundary": boundary, "window": window,
            "exception_articles": target_numbers, "xml_extract": official}


def transition(document, spec, comparison):
    rows, boundary = pinned_rows(document, spec["transition"])
    names = ["DA00332", "DA00344", "DA00348", "DA00352"]
    starts = {row["anchor"]: i for i, row in enumerate(rows) if row["anchor"]}
    paths = comparison[3][ACT]["path"]
    matched = {}
    after = ["DB00333", "DB00347", "DB00351", None]
    for article, start, stop in zip(TRANSITION_ARTICLES, names, after, strict=True):
        official = xml_article(comparison[1], comparison[2], paths, article)
        original = rows[starts[start]:starts[stop] if stop else len(rows)]
        cut = re.compile(rf"^第{NUM}条　|^[２-９]　")
        if [cut.sub("", row["text"], count=1) for row in original] != [p["text"] for p in official.values()]:
            raise ValueError("Civil execution transition text differs between the House original and the e-Gov extract")
        matched[str(article)] = {"original": original, "comparison": list(official.values())}
    first = matched["3"]["comparison"][0]["text"]
    rule = re.fullmatch(
        r"この法律による改正後の民事訴訟法、非訟事件手続法及び民事執行法の規定（罰則を除く。）は、"
        r"この附則に特別の定めがある場合を除き、この法律の施行前に生じた事項にも適用する。"
        r"ただし、この法律による改正前のこれらの法律の規定により生じた効力を妨げない。", first)
    if not rule:
        raise ValueError("The conservative transition model requires the exact general rule and savings proviso")
    return {"supplementary_article": 3, "rules": matched, "boundary": boundary,
            "modeled": "conditional-general-rule-and-separate-former-effect-preservation",
            "unsupported": ["selection-of-special-transitional-rule", "establishment-of-former-effect",
                            "characterization-as-penalty", "case-facts-and-legal-applicability"]}


def replay(views, comparison, amendment):
    instruction = INSERTION.fullmatch(amendment["direct"]["instruction"]["text"])
    if not instruction:
        raise ValueError("Unsupported changes to the two numbered deposit paragraphs")
    official = xml_article(comparison[1], comparison[2], "/Law[1]/LawBody[1]/MainProvision[1]", 156)
    results = []
    words = list(zip(instruction.groups()[::2], instruction.groups()[1::2], strict=True))
    for n, ((old, addition), before, stale, later) in enumerate(zip(
            words, *(views[side]["paragraphs"] for side in ("before", "after", "later")), strict=True), 1):
        new, edits = textual_edits(before["text"], [(old, old + addition)])
        if not (before["text"] == stale["text"] != new == later["text"] == official[n]["text"]):
            raise ValueError("Article 156 amendment replay differs from the contemporaneous and later observations")
        results.append({"article": 156, "paragraph": n, "before": before, "stale": stale, "later": later,
                        "comparison": official[n], "edits": edits, "reconstructed": new})
    return results


def evaluate(root, ndl, legacy, spec, *, offline):
    bracket, = [row for row in legacy["comparisons"] if row["law"] == LAW and row["citation"]["address"] == ["156", "1", ""]]
    citation = bracket["citation"]
    authority, = [record for law, record, cite in cohort(ndl) if law == LAW and cite == citation]
    source = source_edition(root, spec["source_edition"], offline=offline)
    source_audit = verify_source_spans(root, [citation], explicit_addresses=True)
    views = observations(root, authority, bracket, spec["later_capture"], offline=offline)
    before, stale, later = (views[side]["day"] for side in ("before", "after", "later"))
    if not before < citation["asof"] <= stale < later:
        raise ValueError("Invalid chronological order of the older, stale and updated displays")
    notices = {side: [row["law_number"] for row in capture["printed_uncommenced"]] for side, capture in views.items()}
    inventory, (doc, record) = amendments(root, authority, spec, before, later, offline=offline)
    laws = {event["number"] for event in inventory["events"]}
    published_during_bracket = [event for event in inventory["events"] if before <= event["event"]["promulgated"] <= later]
    if (published_during_bracket or any(set(values) - laws for values in notices.values()) or
            notices["before"] != notices["after"] or ACT not in notices["after"] or ACT in notices["later"] or
            any(law_number_key(view["latest_amendment"]) not in laws for view in views.values())):
        raise ValueError("Unexpected legacy notices or enactments within the capture bracket")
    calendar = implemented_day(root, source, citation, spec, record["title"], offline=offline)
    amended = source_edition(root, spec["comparison"], offline=offline)
    if law_number_key(amended[0]["law_number"]) != LAW_NUMBER or not before < calendar["date"] == citation["asof"] <= stale < later <= amended[0]["date"]:
        raise ValueError("The comparator or the citation does not align with the operative date")
    recipe = spec["events"][ACT]
    schedule = amendment_schedule(doc, record, recipe, calendar["date"], amended)
    change, = [row for row in inventory["events"] if row["number"] == ACT]
    changes = replay(views, amended, change)
    return {"law": LAW, "citation": citation, "citation_audit": source_audit, "status": RECOVERED,
            "catalogue": inventory, "displays": views, "observed_notices": notices,
            "commencement": calendar, "schedule": schedule, "comparison": amended[0],
            "changes": changes, "transition": transition(doc, recipe, amended),
            "display_discrepancy": {"day": stale, "change_day": calendar["date"],
                                    "paragraphs": [row["paragraph"] for row in changes]},
            "legal_applicability": "unverified", "assumptions": [
                "older operative amendments reflected in the March archive, subject to the checked visible pending notices",
                "reviewed NDL catalogue window and covered clause boundaries are complete for the date reconstruction",
                "Japanese civil calendar dates; no sub-day ordering is inferred",
                "later 2016 XML used only to corroborate the June 2005 text and the reproduced supplementary extracts",
                "former-law effect and the choice of a special rule are evidence supplied to the conditional model"]}


def generate(report):
    def nums(values):
        return lean_list(values, str)

    def scope(value):
        articles = lean_list(value["articles"], nums)
        ranges = lean_list(value["ranges"], lambda span: f"({nums(span[0])}, {nums(span[1])})")
        return f"⟨{articles}, {ranges}⟩"

    declarations, bindings = [], {}

    def certificate(kind, terms):
        binding = {"kind": kind, "law": report["law"], "citation": report["citation"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        proof = "⟨" + ", ".join("rfl" for _ in terms) + "⟩" if len(terms) > 1 else "rfl"
        declarations.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{key}")

    direct = [row["direct"]["scope"]["main"] for row in report["catalogue"]["events"] if "direct" in row]
    indirect, = [row["indirect"] for row in report["catalogue"]["events"] if "indirect" in row]
    primary, = [row["direct"] for row in report["catalogue"]["events"] if row["number"] == ACT]
    certificate("amendment-residue-excludes-deposit-paragraphs", [
        f"List.all {lean_list(direct, scope)} (fun (s : Scope) => s.clear [156]) = true",
        f"({lean_list(primary['inserted_article_numbers'], nums)} : List (List Nat)) = (List.range 15).map (fun n => [167, n + 2])",
        f"decide ({indirect['unaffected_intermediary_clause']} ≤ {indirect['insertion_after']}) = true",
        f"({nums(report['schedule']['exception_articles'])} : List Nat) = [28, 37]"])
    before, stale, later = (date_key(report["displays"][side]["day"]) for side in ("before", "after", "later"))
    change, citation = (date_key(d) for d in (report["commencement"]["date"], report["citation"]["asof"]))
    lower, upper = map(date_key, report["schedule"]["window"])
    certificate("commencement-and-archive-bracket", [
        f"decide ({lower} ≤ {change} ∧ {change} ≤ {upper}) = true",
        f"decide ({before} < {change} ∧ {change} = {citation} ∧ {citation} ≤ {stale} ∧ {stale} < {later}) = true"])
    for row in report["changes"]:
        past, stale_text, later_text, xml, reconstructed = map(lean_string, (
            row["before"]["text"], row["stale"]["text"], row["later"]["text"], row["comparison"]["text"], row["reconstructed"]))
        edit, = row["edits"]
        args = " ".join(lean_string(edit[k]) for k in ("left", "old", "new", "right"))
        certificate(f"paragraph-{row['paragraph']}-replay-and-stale-display", [
            f"Edit.execute (Edit.substitute {args}) (some {past}) = some (some {reconstructed})",
            f"{past} = {stale_text}", f"({stale_text} == {reconstructed}) = false",
            f"{reconstructed} = {later_text}", f"{reconstructed} = {xml}"])
    law_text = report["transition"]["rules"]["3"]
    original, = law_text["original"]
    comparator, = law_text["comparison"]
    certificate("transition-clause-transcription", [
        f"{lean_string(original['text'].split('　', 1)[1])} = {lean_string(comparator['text'])}"])
    certificate("conditional-savings-does-not-require-exclusive-applicability", [
        "assessment .established .excluded .excluded .established = (.established, .established)",
        "assessment .established .excluded .unknown .established = (.unknown, .established)",
        "assessment .established .excluded .established .unknown = (.excluded, .unknown)",
        "assessment .established .established .excluded .excluded = (.excluded, .excluded)"])
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CivilExecutionTransition\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory CivilExecutionTransition\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 1000000\n\n")
    return (header + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    sources = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in sources.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in sources.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                               "lean-toolchain", "JPVerify/ArticleTextHistory.lean", "JPVerify/CivilExecutionTransition.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("Civil Execution Act deposit history evidence differs")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(f"{LAW} Article 156(1) on {report['citation']['asof']}; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
