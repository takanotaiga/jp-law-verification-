"""Reconstruct the dated Penal Code Article 4-2 and its separately amended savings clause."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import xml_supplements
from .article_text_history import ARTICLE, RANGE, address, first_paragraph, LABEL, paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .dependency_scope import candidate_scope, reaches, replacement_pairs
from .early_commencement import day_window, NUMBER
from .enactments import cohort
from .historical_stability import groups_in
from .history_target_refresh import verify_source_spans
from .legacy_location import display_parts
from .local_government_definition import legal_area, note_clauses
from .ndl_history import law_number_key
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import article_selectors, identity, interval, ORDINAL, pinned_rows, QUALIFIED
from .source import json_bytes, write_atomic
from .treaty_commencement import witness


LAW = "140AC0000000045"
TITLE = "刑法"
LAW_NUMBER = "明治40年法律第45号"
TARGET = (4, 2)
FIRST_ENACTMENT = "昭和62年法律第52号"
NAMESPACE = "JPVerify.PenalProvisionHistoryCertificates"
RECOVERED = "whole-article-reconstructed-from-treaty-linked-enactments"
TOPIC = "刑法等の一部を改正する法律"
MODERNIZATION = "平成7年法律第91号"
GENEVA = "平成16年法律第115号"
INSERTION = "第四条の次に次の一条を加える。"
INSERTION_SELECTOR = "第一条中刑法第四条の次に一条を加える改正規定"
TERM = "が日本国について効力を生ずる日から施行する。"


def region(document, spec):
    rows, boundary = pinned_rows(document, spec)
    if len(rows) < 2:
        raise ValueError("A reviewed amending clause has no legislative body")
    return {"opening": rows[0], "boundary": boundary, "sha256": spec["sha256"]}, rows[1:]


def statute_clause(document, spec, event, *, title=TITLE, law_number=LAW_NUMBER, separately_reviewed=False):
    source, body = region(document, spec)
    opening = source["opening"]
    lead = re.fullmatch(
        rf"(?:第({NUM})条　)?{re.escape(title)}(?:（([^（）]+)）)?の一部を次のように改正する。", opening["text"]
    )
    if lead is None:
        raise ValueError("The reviewed amendment opens another legal instrument")
    area = legal_area(document, opening["paragraph"] - 1)
    expected = [("supplement", "条", 3)] if separately_reviewed else note_clauses(event["note"])
    if lead[1] is None:
        if expected or area != "main" or opening["anchor"] != "CA00002" or not re.search(r"次改正〕$", event["note"]):
            raise ValueError("Unnumbered amendment is not the indexed standalone statute")
        clause = (area, "whole", 0)
    else:
        clause = (area, "条", int(number(lead[1])))
        if expected != [clause]:
            raise ValueError("The published and indexed amending clauses differ")
    if lead[2] is None:
        context = paragraph(document, spec["identity_citation"])
        if not re.search(rf"{re.escape(title)}（([^（）]+)）", context["text"]):
            raise ValueError("An unqualified amendment opener lacks a numbered citation")
        cited = re.findall(rf"{re.escape(title)}（([^（）]+)）", context["text"])
        if [law_number_key(n) for n in cited] != [law_number]:
            raise ValueError("The context names another law")
        source["identity_citation"] = context
    elif law_number_key(lead[2]) != law_number:
        raise ValueError("The amendment names another law number")
    return {**source, "clause": clause}, body


def source_list(document, spec, event):
    source, body = region(document, spec)
    opening = source["opening"]
    operative = re.fullmatch(rf"第({NUM})条　次に掲げる法令の規定中.+。", opening["text"])
    if not operative or note_clauses(event["note"]) != [
        (legal_area(document, opening["paragraph"] - 1), "条", int(number(operative[1])))
    ]:
        raise ValueError("The amending list differs from the indexed clause")
    selected = []
    for index, part in enumerate(body, 1):
        item = ORDINAL.fullmatch(part["text"])
        if item is None or int(number(item[1])) != index:
            raise ValueError("The amending list is not consecutively numbered")
        item = QUALIFIED.fullmatch(item[2])
        if item is None:
            raise ValueError("The amending list has an unqualified instrument")
        if item[1] == TITLE:
            if law_number_key(item[2]) != LAW_NUMBER:
                raise ValueError("The amending list names another Penal Code")
            article_selectors(item[3])
            selected.append({**part, "selector": item[3]})
    entry, = selected
    return {**source, "selected_row": entry}, [{**entry, "text": entry["selector"]}]


def direct_residue(rows, *, target=TARGET):
    groups = groups_in([(row["anchor"], row["text"]) for row in rows], whole_replacements=True)
    for group in groups:
        divisions = [index for _, index in group["path"]]
        if divisions == [1] or divisions[:2] == [1, 1]:
            raise ValueError(f"Unreviewed change to the containing chapter at {group['anchor']}")
    numbered = re.compile(rf"^({LABEL})　.+")
    insertion = re.compile(rf"^({LABEL})の次に次の一条を加える。")
    operands_only, single_insertions = [], []
    for index, row in enumerate(rows):
        if match := numbered.fullmatch(row["text"]):
            operands_only.append({**row, "text": match[1]})
        elif match := insertion.fullmatch(row["text"]):
            next_index = index + 1
            if next_index < len(rows) and re.fullmatch(r"（[^（）]+）", rows[next_index]["text"]):
                next_index += 1
            if next_index >= len(rows) or not (inserted := numbered.fullmatch(rows[next_index]["text"])):
                raise ValueError("An additional single-article insertion lacks an adjacent printed number")
            prior = address(match[1])
            new = address(inserted[1])
            if new <= prior or prior[0] != new[0]:
                raise ValueError("A new article does not identify a verified suffix of its predecessor")
            operands_only.append({**row, "text": match[1]})
            single_insertions.append({"instruction": row, "label": inserted[1], "article": new})
        else:
            operands_only.append(row)
    scope, operands = candidate_scope(operands_only)
    for group in groups:
        operation = group["operation"]
        mentions = {address(match[0]) for match in ARTICLE.finditer(operation)}
        intervals = {(address(match[1]), address(match[2])) for match in RANGE.finditer(operation)}
        scope["main"]["articles"] = sorted(set(scope["main"]["articles"]) | mentions)
        scope["main"]["ranges"] = sorted(set(scope["main"]["ranges"]) | intervals)
    if reaches(scope, "main", target):
        raise ValueError(f"Residual direct amendment may reach Penal Code Article {target}")
    return {"scope": scope["main"], "divisions": groups, "operands": operands, "single_insertions": single_insertions}


def finite_change(rows, document, spec, state):
    change = spec["change"]
    operation = paragraph(document, change["instruction"])
    i = rows.index(operation)
    if change["kind"] == "insert":
        if state is not None or operation["text"] != INSERTION:
            raise ValueError("Article 4-2 is not inserted under the expected predecessor")
        unit = paragraph(document, change["new_article"])
        article = re.fullmatch(rf"({LABEL})　(.+)", unit["text"])
        if (i + 2 >= len(rows) or rows[i + 1] != unit or not article or address(article[1]) != TARGET
                or not re.match(rf"^第{NUM}条", rows[i + 2]["text"])):
            raise ValueError("The new article is not a single paragraph immediately after the insertion command")
        return {"instruction": operation, "new_article": unit, "insert": article[2]}, article[2], rows[:i] + rows[i + 2:]
    if state is None:
        raise ValueError("Article revision has no verified predecessor")
    if change["kind"] == "chapter-replacement":
        j = rows.index(paragraph(document, change["boundary"]))
        edited = paragraph(document, change["new_article"])
        inside = rows[i + 1:j]
        if (operation["text"] != "第一編第一章を次のように改める。" or
                not inside or inside[0]["text"] != "第一章　通則" or edited not in inside or
                rows[inside.index(edited) + i + 2]["text"] != "（外国判決の効力）" or
                not re.match(r"第九条から第.+条までを次のように改める。", rows[j]["text"])):
            raise ValueError("The chapter replacement does not delimit the full new Article 4-2")
        after = first_paragraph(document, change["new_article"], TARGET)["first_paragraph"]
        result = {"instruction": operation, "new_article": edited, "replacement_boundary": rows[j],
                  "left": "", "old": state, "new": after, "right": ""}
        return result, after, rows[:i] + rows[j:]
    match = re.fullmatch(rf"({LABEL})中「([^」]+)」を「([^」]+)」に改める。", operation["text"])
    if change["kind"] != "substitute" or not match or address(match[1]) != TARGET or state.count(match[2]) != 1:
        raise ValueError("The substitution does not bind exactly one occurrence in Article 4-2")
    left, right = state.split(match[2])
    return {"instruction": operation, "left": left, "old": match[2], "new": match[3], "right": right}, \
        left + match[3] + right, rows[:i] + rows[i + 1:]


def general_date(document, spec, event, xml):
    source = paragraph(document, spec["commencement"])
    clause = NUMBER.sub("", source["text"], count=1).split("ただし、", 1)[0]
    window = interval(day_window(clause, event["promulgated"])[0])
    if not window or window[0] != window[1] or xml["opening_sentences"][0]["text"] != clause:
        raise ValueError("The published fixed commencement and the consolidated supplement differ")
    return {"date": window[0], "source": source, "xml": xml["opening_sentences"][0]}


def insert_date(root, document, spec, event, xml, *, offline):
    source = paragraph(document, spec["commencement"])
    main, sep, exception = NUMBER.sub("", source["text"], count=1).partition("ただし、")
    affected, predicate, ending = exception.partition("は、")
    if (not sep or not predicate or not affected.startswith(INSERTION_SELECTOR + "、") or not ending.endswith(TERM)
            or [p["text"] for p in xml["opening_sentences"]] != [main, "ただし、" + exception]):
        raise ValueError("The printed date exception does not govern the insertion of Article 4-2")
    names = ending.removesuffix(TERM).split("又は")
    if len(names) != 2 or len(spec["treaties"]) != 2:
        raise ValueError("The commencement clause does not name exactly two alternative treaties")
    sources = [witness(root, recipe, name, offline=offline) for recipe, name in zip(spec["treaties"], names, strict=True)]
    primary = [t["series"]["effect"] for t in sources]
    online = [t["register"]["effect"] for t in sources]
    if any(item < event["promulgated"] for item in primary + online):
        raise ValueError("A treaty date interpretation precedes the promulgated insertion")
    return {"date": min(primary), "register_alternative": min(online), "source": source, "xml": xml["opening_sentences"],
            "witnesses": sources, "disagreements": sum(t["effect_disagrees"] for t in sources)}


def revised_savings(document, spec, event, xml, old):
    review, body = statute_clause(document, spec, event, title=TOPIC, law_number=FIRST_ENACTMENT,
                                 separately_reviewed=spec["law_number"] == MODERNIZATION)
    instruction, = body
    if not instruction["text"].startswith("附則第二項中"):
        raise ValueError("The indirect amendment may reach text outside the 1987 applicability paragraph")
    text = instruction["text"].removeprefix("附則第二項中")
    operations = []
    if text.startswith("「改正後の」を削り、"):
        text = text.removeprefix("「改正後の」を削り、")
        substitutions, ending = replacement_pairs(text)
        if ending != "改める。":
            raise ValueError("Unsupported orthographic replacement of the savings clause")
        operations = [("改正後の", ""), *substitutions]
    else:
        inserted = re.fullmatch(r"「([^」]+)」の下に「([^」]+)」を加える。", text)
        if not inserted:
            raise ValueError("Unsupported addition to the 1987 applicability paragraph")
        operations = [(inserted[1], inserted[1] + inserted[2])]
    edits = []
    for prior, replacement in operations:
        count = old.count(prior)
        if not count or spec["law_number"] == GENEVA and count != 1:
            raise ValueError("A savings clause edit has an ambiguous source operand")
        offset = 0
        for _ in range(count):
            at = old.index(prior, offset)
            left, right = old[:at], old[at + len(prior):]
            edits.append({"left": left, "old": prior, "new": replacement, "right": right})
            old = left + replacement + right
            offset = at + len(replacement)
    if spec["law_number"] == GENEVA:
        expected = "ただし、附則第三条の規定は、公布の日から起算して二十日を経過した日から施行する。"
        statement = paragraph(document, spec["commencement"])
        if not statement["text"].endswith(expected) or xml["opening_sentences"][1]["text"] != expected:
            raise ValueError("The Geneva Conventions savings change is governed by another effective date")
        term = expected.removeprefix("ただし、附則第三条の規定は、")
        start = interval(day_window(f"この法律は、{term}", event["promulgated"])[0])
        if not start or start[0] != start[1]:
            raise ValueError("The amendment to the savings clause lacks a fixed commencement date")
        dated = {"date": start[0], "source": statement, "xml": xml["opening_sentences"][1]}
    else:
        dated = general_date(document, spec, event, xml)
    return old, {**review, "instruction": instruction, "edits": edits, "commencement": dated}


def compact_capture(row, key):
    capture, = [c for c in row["observations"] if c["source"]["timestamp"] == row["selected"][key]]
    content, = display_parts(capture["projection"])
    if content[0] != ("item", "第四条の二") or capture["projection"]["printed_uncommenced"]:
        raise ValueError("Legacy capture does not exhibit a stable whole main article")
    return {"source": capture["source"], "day": capture["day_jst"],
            "anchor": capture["projection"]["article_anchor"], "text": content[1]}


def evaluate(root, ndl, captures, spec, *, offline):
    row, = [r for r in captures["comparisons"] if r["law"] == LAW and r["citation"]["address"] == ["4_2", "", ""]]
    citation = row["citation"]
    authority, = [a for law, a, cite in cohort(ndl) if law == LAW and cite == citation]
    _, cite_source = xml_record(root, {"revision": citation["revision"], "sha256": citation["source_sha256"]},
                                offline=offline)
    citation_audit = {"source": cite_source, **verify_source_spans(root, [citation], explicit_addresses=True)}
    before, after = [compact_capture(row, key) for key in ("before", "after")]
    if (row["status"] != "bracketing-displays-agree" or
            not before["day"] < citation["asof"] <= after["day"] or
            row["catalogue"]["promulgated_in_bracket_or_undated"]):
        raise ValueError("No closed historical bracket for the citation date")
    events = [e for e in authority["events"] if e["promulgated"] is None
              or spec["starting_publication"] <= e["promulgated"] <= after["day"]]
    recipes = spec["amendments"]
    if [e["related_ndl_id"] for e in events] != [r["house"]["ndl_id"] for r in recipes]:
        raise ValueError("The review does not cover the complete indexed amendment interval")

    raw, source = xml_record(root, spec["comparison"], offline=offline)
    if source["revision"].split("_")[0] != LAW or source["date"] <= after["day"]:
        raise ValueError("The independent consolidated edition is not the expected later Penal Code")
    supplements = xml_supplements(raw)
    comparator_numbers = {num for num, part in supplements.items()
                          if part["dated_label"] and spec["starting_publication"] <= part["dated_label"] <= after["day"]}
    if comparator_numbers != {recipe["law_number"] for recipe in recipes}:
        raise ValueError("The independent e-Gov supplementary inventory and NDL interval differ")
    _, nodes, sentences = independent(raw)
    article, = [p for p, node in nodes.items() if "/MainProvision[1]/" in p and node == ("Article", "4_2", 0, 0, 0)]
    xml_path, = [p for p in sentences if p.startswith(article + "/")]
    if not xml_path.endswith("/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"):
        raise ValueError("Comparison contains an unexpected article structure")

    state, savings, onset = None, None, None
    reviews, transitions, used_dates = [], [], []
    for event, recipe in zip(events, recipes, strict=True):
        number_ = recipe["law_number"]
        historical_title = recipe.get("publication_title")
        if historical_title and f"〔{historical_title}附則" not in event["note"]:
            raise ValueError("Historical title is not attested by the NDL amendment notation")
        document, publication, record = identity(root, number_, recipe["house"], offline,
                                                 publication_title=historical_title)
        relation = "改正附則への改正" if recipe["kind"] == "savings" else "改正"
        if record["promulgated"] != event["promulgated"] or event["relation"] != relation:
            raise ValueError("The enactment identity or promulgation does not match the target amendment index")
        supplement = supplements[number_]
        change, dated = None, None
        if recipe["kind"] == "savings":
            if savings is None:
                raise ValueError("An indirect amendment precedes the original applicability clause")
            savings, transition = revised_savings(document, recipe, event, supplement, savings)
            transitions.append({"law_number": number_, **transition})
            provenance = {"indirect": transition}
            residual = direct_residue([])
        else:
            if recipe["kind"] == "list":
                provenance, body = source_list(document, recipe, event)
            else:
                provenance, body = statute_clause(document, recipe, event)
            if "change" in recipe:
                change, state, body = finite_change(body, document, recipe, state)
                if number_ == FIRST_ENACTMENT:
                    onset = dated = insert_date(root, document, spec["insertion"], event, supplement, offline=offline)
                    original_savings = paragraph(document, spec["insertion"]["savings"])
                    savings = NUMBER.sub("", original_savings["text"], count=1)
                    if not savings.startswith("改正後の刑法第四条ノ二の規定") or not savings.endswith("に限り適用する。"):
                        raise ValueError("Missing applicability clause of the enacted treaty amendment")
                else:
                    dated = general_date(document, recipe, event, supplement)
                used_dates.append(dated["date"])
            residual = direct_residue(body)
            if number_ == MODERNIZATION:
                operator = recipe["indirect_review"]
                savings, transition = revised_savings(document, operator, event, supplement, savings)
                transitions.append({"law_number": number_, **transition})
        reviews.append({"law_number": number_, "publication": publication, "ndl_event": event, "provenance": provenance,
                        "residual": residual, "change": change, "commencement": dated,
                        "comparison_supplement": supplement})
    if not onset or not used_dates or sorted(set(used_dates)) != used_dates or used_dates[-1] >= before["day"]:
        raise ValueError("The complete reconstructed changes are not strictly ordered before both captures")
    if state != before["text"] or state != after["text"] or state != sentences[xml_path]:
        raise ValueError("Replayed Article 4-2 disagrees with an archive display or the independent XML")
    transition_root = supplements[FIRST_ENACTMENT]["path"] + "/Paragraph[2]/"
    transition_path, = [p for p in sentences if p.startswith(transition_root)]
    if savings != sentences[transition_path]:
        raise ValueError("The 1987 applicability clause replay differs from the independently parsed e-Gov text")
    return {"law": LAW, "citation": citation, "status": RECOVERED, "legal_applicability": "unverified",
            "catalogue": row["catalogue"], "citation_audit": citation_audit, "before": before, "after": after, "amendments": reviews,
            "inventory": {"later_xml_amendments": sorted(comparator_numbers),
                          "ndl_amendments": [e["related_ndl_id"] for e in events]},
            "treaty_commencement": onset, "text": state, "savings": {"original": original_savings,
                "rewrites": transitions, "text": savings, "xml_path": transition_path, "xml_text": sentences[transition_path]},
            "comparison": {"edition": source, "path": xml_path, "text": sentences[xml_path]},
            "assumptions": ["complete-within-pinned-ndl-and-egov-supplement-inventories",
                            "treaty-series-deposit-notice-controls-the-primary-encoded-date",
                            "online-register-retained-as-a-conflicting-input-scenario",
                            "no-individual-legal-applicability-determination"]}


def generate(report):
    def nums(values):
        return lean_list(values, str)

    def operands(scope):
        articles = lean_list(scope["articles"], nums)
        ranges = lean_list(scope["ranges"], lambda p: f"({nums(p[0])}, {nums(p[1])})")
        return f"⟨{articles}, {ranges}⟩"

    def edit_term(edit):
        if "insert" in edit:
            return ".insert " + lean_string(edit["insert"])
        return ".substitute " + " ".join(lean_string(edit[key]) for key in ("left", "old", "new", "right"))

    def review_term(review, alternative=False):
        publication = lean_string(review["publication"]["sha256"])
        scope = operands(review["residual"]["scope"])
        change = review["change"]
        if change is None:
            term = "none"
        else:
            commencement = review["commencement"]
            moment = commencement["register_alternative"] if alternative and "register_alternative" in commencement else commencement["date"]
            fixed = date_key(moment)
            term = f"(some ⟨{fixed}, {fixed}, {edit_term(change)}⟩)"
        return f"⟨{publication}, {scope}, {term}⟩"

    syntax = lean_list(report["amendments"], review_term)
    alternative = lean_list(report["amendments"], lambda row: review_term(row, alternative=True))
    transition = lean_list([edit for change in report["savings"]["rewrites"] for edit in change["edits"]], edit_term)
    xml = report["comparison"]
    dates = report["treaty_commencement"]
    treaty_sources = dates["witnesses"]
    primary = [date_key(t["series"]["effect"]) for t in treaty_sources]
    online = [date_key(t["register"]["effect"]) for t in treaty_sources]
    joined_primary = date_key(dates["date"])
    joined_online = date_key(dates["register_alternative"])
    target = nums(TARGET)
    before, after = report["before"], report["after"]
    cite = date_key(report["citation"]["asof"])
    before_day, after_day = (date_key(row["day"]) for row in (before, after))
    printing = lean_string(report["text"])
    inserted = lean_string(next(r["change"]["insert"] for r in report["amendments"]
                                if r["change"] and "insert" in r["change"]))
    names = lean_list([r["publication"]["sha256"] for r in report["amendments"]], lean_string)
    declarations, bindings = [], {}

    def certificate(kind, proposition, proof):
        binding = {"kind": kind, "law": report["law"], "citation": report["citation"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        name = sha256(json_bytes(binding)).hexdigest()
        bindings[name] = binding
        declarations.append(f"theorem cert_{name} :\n  {proposition} := {proof}\n#print axioms cert_{name}")

    certificate("treaty-dates-and-register-discrepancy",
                f"min {primary[0]} {primary[1]} = {joined_primary} ∧\n  "
                f"min {online[0]} {online[1]} = {joined_online} ∧\n  "
                f"decide ({joined_online} < {joined_primary}) = true ∧\n  "
                f"([{primary[0]}, {primary[1]}].zip [{online[0]}, {online[1]}]).countP "
                f"(fun row => row.1 != row.2) = {dates['disagreements']} ∧\n  "
                f"asOf {joined_online} none reviews = some none ∧\n  "
                f"asOf {joined_online} none registerScenario = some (some {inserted})",
                "⟨rfl, rfl, rfl, rfl, rfl, rfl⟩")
    certificate("main-article-replay",
                f"Recovered inventory {target} reviews none {joined_primary} {cite} "
                f"{date_key(xml['edition']['date'])} {lean_string(xml['text'])}",
                "⟨rfl, rfl, by decide, by decide, rfl, rfl⟩")
    certificate("archived-witnesses-and-alternative-treaty-input",
                f"decide ({before_day} < {cite} ∧ {cite} ≤ {after_day}) = true ∧\n  "
                f"asOf {before_day} none reviews = some (some {lean_string(before['text'])}) ∧\n  "
                f"asOf {after_day} none reviews = some (some {lean_string(after['text'])}) ∧\n  "
                f"asOf {cite} none registerScenario = some (some {printing})",
                "⟨rfl, rfl, rfl, rfl⟩")
    clause = report["savings"]
    calendar = [date_key(r["commencement"]["date"]) for r in clause["rewrites"]]
    certificate("indirect-applicability-clause-replay",
                f"decide ({joined_primary} < {calendar[0]} ∧ {calendar[0]} < {calendar[1]} ∧ {calendar[1]} ≤ {cite}) = true ∧\n  "
                f"List.foldlM (fun text edit => Edit.execute edit text) (some {lean_string(NUMBER.sub('', clause['original']['text'], count=1))}) "
                f"savingsEdits = some (some {lean_string(clause['xml_text'])})",
                "⟨rfl, rfl⟩")
    head = f"""import JPVerify.ArticleTextHistory

namespace {NAMESPACE}
open ArticleTextHistory
set_option maxRecDepth 8192

private def inventory : List String := {names}
private def reviews : List Review := {syntax}
private def registerScenario : List Review := {alternative}
private def savingsEdits : List Edit := {transition}

"""
    return (head + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for option in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in inputs.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({
        "report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
        "namespace": NAMESPACE, "bindings": bindings,
        "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest()
                          for name in ("lean-toolchain", "JPVerify/ArticleTextHistory.lean")},
    })
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("Penal Code history evidence differs")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(f"{len(report['amendments'])} indexed amendments, {len(report['savings']['rewrites'])} indirect changes, "
          f"{report['treaty_commencement']['disagreements']} treaty date discrepancy, {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
