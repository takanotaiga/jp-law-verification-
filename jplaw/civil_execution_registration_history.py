"""Verify Civil Execution Act Article 82 and review the delegated paper procedure."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import LEGAL_DATE
from .article_text_history import paragraph
from .cite import NUM, number
from .civil_execution_deposit_history import LAW, LAW_NUMBER, TITLE, main_scope, source_edition
from .dated_enactment import comparison_articles, text_matrix
from .dependency_scope import qualified_opening, reaches, replacement_pairs, textual_edits
from .early_commencement import extract_schedule, selector_membership
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import address_fields, project, statute_path
from .ndl_history import announcement_date, get_json, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import direct_scope, event_clauses, identity, pinned_rows
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.CivilExecutionRegistrationHistoryCertificates"
RECOVERED = "whole-article-stable-under-reviewed-registration-amendments"
TARGET = (82,)
DIGITAL = "平成16年法律第124号"
REGISTRATION = "平成16年法律第123号"
REGISTRATION_ORDER = "平成16年政令第379号"
COURT_RULE = "民事執行規則"
COURT_PDF = "https://www.courts.go.jp/assets/minjisikkoukisoku.pdf"
LINKED = "平成23年法律第53号"
CRIMINAL = "平成23年法律第74号"
COMPANIES = "平成17年法律第87号"
BOND = "平成16年法律第88号"


def load_display(root, authority, window, capture, *, offline):
    raw, source = next(captures(root, statute_path(LAW), {**window, "captures": [capture]}, offline=offline))
    projection = project(raw, authority, ["82", "", ""])
    if projection["status"] != "observed":
        raise ValueError("Archive does not expose the complete Article 82 tree")
    units = []
    for position, node in enumerate(projection["units"], 1):
        for item, child in enumerate([node, *node["children"]]):
            anchor, = child["anchors"]
            if (address_fields(anchor) != ("82", str(position), str(item) if item else "") or
                    (item and child["children"])):
                raise ValueError("Archive Article 82 paragraph or item anchor differs")
            units.append({"address": [position, item], "text": child["text"], "anchor": anchor})
    expected = [[1, 0], [1, 1], [1, 2], [1, 3], [2, 0], [3, 0], [4, 0]]
    if [u["address"] for u in units] != expected:
        raise ValueError("Archive Article 82 contains a different numbered tree")
    day = capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat()
    return {"source": source, "day_jst": day, "projection": projection}, units


def archive_views(root, authority, bracket, earlier, prior, *, offline):
    if bracket["status"] != "one-sided" or bracket["selected"]["before"] is not None:
        raise ValueError("The new bracket must extend the previously one-sided historical comparison")
    original, = [row for row in bracket["observations"] if row["source"]["timestamp"] == bracket["selected"]["after"]]
    capture = {key: original["source"][key] for key in ("timestamp", "sha256")}
    after, after_units = load_display(root, authority, capture_window(bracket["citation"]["asof"]), capture, offline=offline)
    before, before_units = load_display(root, authority, {"from": "20080101", "through": "20111231"}, earlier, offline=offline)
    if (after != original or not before["day_jst"] < bracket["citation"]["asof"] <= after["day_jst"] or
            before["projection"]["units"] != after["projection"]["units"] or
            before["projection"]["printed_uncommenced"] or
            [item["law_number"] for item in after["projection"]["printed_uncommenced"]] != [LINKED] or
            law_number_key(after["projection"]["latest_amendment"]) != CRIMINAL):
        raise ValueError("Legacy Article 82 bracket is incomplete or its notices have changed")
    display = {"before": {**before, "units": before_units}, "after": {**after, "units": after_units}}
    if prior["law"] != LAW or prior["citation"]["address"] != ["156", "1", ""]:
        raise ValueError("The 2005 acquisition evidence must come from the reviewed Civil Execution Act recovery")
    for key in ("before", "after", "later"):
        record = prior["displays"][key]
        capture = {k: record["source"][k] for k in ("timestamp", "sha256")}
        observed, units = load_display(root, authority, capture_window(prior["citation"]["asof"]), capture, offline=offline)
        if observed["source"] != record["source"] or observed["day_jst"] != record["day"]:
            raise ValueError("The 2005 archival witness differs from its independently verified source")
        display[key + "_2005"] = {**observed, "units": units}
    return display


def exclude_direct(document, recipe, coordinate):
    rows, boundary = main_scope(document, recipe, coordinate)
    review = direct_scope(rows[1:], {})
    if review["scope"] is None or reaches(review["scope"], "main", TARGET):
        raise ValueError("An intervening amendment may reach Article 82")
    return {**review, "opening": rows[0], "boundary": boundary, "clause": coordinate}


def company_chain(root, spec, indirect, *, offline):
    docs = {law: identity(root, law, spec[key]["house"], offline)
            for law, key in ((COMPANIES, "companies"), (BOND, "bond_parent"))}
    company_doc, company_src, company_rec = docs[COMPANIES]
    bond_doc, bond_src, bond_rec = docs[BOND]
    rows, boundary = pinned_rows(company_doc, spec["companies"]["amendment"])
    schedule, _ = pinned_rows(company_doc, spec["companies"]["schedule"])
    bond, bond_boundary = main_scope(bond_doc, spec["bond_parent"], ("supplement", "条", 93))
    clause = paragraph(company_doc, "CA14132")
    if (qualified_opening(indirect[0], company_rec["title"], COMPANIES) != 32 or
            qualified_opening(rows[0], bond_rec["title"], BOND) != 242 or clause not in rows or
            schedule[1]["text"] != "一　第二百四十二条の規定　この法律の公布の日" or
            not schedule[3]["text"].startswith("三　第百四十四条中組織的な犯罪の処罰及び犯罪収益の規制等に関する法律") or
            len(indirect) != 4 or not indirect[1]["text"].startswith("第百四十四条中組織的な犯罪の処罰及び犯罪収益の規制等に関する法律") or
            [row["text"] for row in indirect[2:]] != ["第百四十五条第二項を削る。", "附則第三号を削る。"]):
        raise ValueError("Unbounded indirect amendments to the enactment or its commencement exception")
    change = re.fullmatch(r'附則第八十三条、第八十四条、第九十一条及び第九十三条中「([^」]+)」を「([^」]+)」に改める。', clause["text"])
    if not change:
        raise ValueError("The reviewed parent change does not isolate the Civil Execution Act instruction")
    updated, edits = textual_edits(bond[1]["text"], [change.groups()])
    parent_scope = direct_scope([{**bond[1], "text": updated}], {})["scope"]
    if parent_scope is None or reaches(parent_scope, "main", TARGET):
        raise ValueError("The amended predecessor points to a different Civil Execution Act scope")
    return {"publication": company_src, "parent_publication": bond_src, "direct_clause": 242,
            "selected_supplementary_clause": 93, "modified_main_clauses": [144, 145],
            "removed_schedule_item": 3, "direct_schedule_item": 1, "schedule": schedule,
            "day_direct_clause_commenced": company_rec["promulgated"], "block_boundary": boundary,
            "directive": clause, "parent_before": bond, "parent_boundary": bond_boundary,
            "parent_after": updated, "parent_edits": edits, "parent_scope": parent_scope}


def later_amendments(root, authority, spec, views, *, offline):
    left, right = (views[key]["day_jst"] for key in ("before", "after"))
    refreshed = lookup(root, LAW_NUMBER, offline=offline)
    current, = refreshed["matches"]

    def dated_events(row):
        return {law_number_key(event["announcement"]): event for event in row["events"]
                if event["promulgated"] and left <= event["promulgated"] <= right}

    observed = dated_events(current)
    if (current["ndl_id"] != authority["ndl_id"] or observed != dated_events(authority) or
            set(observed) != {LINKED, CRIMINAL} or any(not event["promulgated"] for event in current["events"])):
        raise ValueError("Incomplete or amended official catalogue interval for Article 82")
    linked = spec["non_contentious"]
    doc, source, record = identity(root, LINKED, linked["house"], offline)
    event, clauses = event_clauses(current, {"ndl_id": record["ndl_id"]})
    coordinate, = clauses
    if coordinate != ("main", "条", 110) or event != observed[LINKED]:
        raise ValueError("Different non-contentious proceedings clause in the national catalogue")
    deferred = exclude_direct(doc, linked, coordinate)
    schedule, _ = pinned_rows(doc, linked["schedule"])
    alias, _ = pinned_rows(doc, linked["link"])
    initial, *_ = source_edition(root, spec["non_contentious_initial"], offline=offline)
    if (not schedule[0]["text"] == "この法律は、新非訟事件手続法の施行の日から施行する。" or
            not any("非訟事件手続法（平成二十三年法律第五十一号。以下「新非訟事件手続法」という。）" in r["text"] for r in alias) or
            not initial["revision"].endswith("_000000000000000") or law_number_key(initial["law_number"]) != "平成23年法律第51号" or
            not right < initial["date"]):
        raise ValueError("Linked commencement for the deferred act differs from the official original edition")
    deferred.update({"event": event, "publication": source, "schedule": schedule, "linked_statute": alias, "date_witness": initial})

    immediate = spec["criminal_procedure"]
    doc, source, record = identity(root, CRIMINAL, immediate["house"], offline)
    event, clauses = event_clauses(current, {"ndl_id": record["ndl_id"]})
    direct, indirect = clauses
    if (direct, indirect) != (("supplement", "条", 14), ("supplement", "条", 32)) or event != observed[CRIMINAL]:
        raise ValueError("Unexpected direct or indirect Criminal Procedure amendment coordinates")
    changed = exclude_direct(doc, {"region": immediate["direct"]}, direct)
    indirect_rows, boundary = pinned_rows(doc, immediate["indirect"])
    original, _ = pinned_rows(doc, immediate["schedule"])
    calendar = extract_schedule(doc, record["promulgated"])
    cases = calendar["exceptions"]
    if (calendar.get("reason") or len(cases) != 5 or original != [calendar["source"], *(row["source"] for row in cases)] or
            calendar["general"]["earliest"] != calendar["general"]["latest"]):
        raise ValueError("The second Act's commencement phase selection is uncertain")
    first = re.search(r"並びに(附則第十条から第十二条まで)及び(第十六条の規定)$", cases[0]["selector"])
    if not first:
        raise ValueError("Incomplete supplementary exceptions in the first phase selector")
    selectors = [first[1] + "の規定", "附則" + first[2], *(row["selector"] for row in cases[1:])]
    if any(selector_membership(selector, coordinate) is not False for selector in selectors for coordinate in clauses):
        raise ValueError("At least one direct or indirect change has a separately timed selector")
    return {"from": left, "through": right, "source": current["sources"], "events": observed,
            "non_contentious": deferred, "criminal_procedure": {
                "publication": source, "direct": changed, "indirect": indirect_rows, "indirect_boundary": boundary,
                "calendar": calendar, "date": calendar["general"]["earliest"], "selectors": selectors,
                "chain": company_chain(root, spec, indirect_rows, offline=offline)}}


def registration_sources(root, spec, *, offline):
    doc, source, _ = identity(root, REGISTRATION, spec["registration"]["house"], offline)
    commission, boundary_16 = pinned_rows(doc, spec["registration"]["commission"])
    means, boundary_18 = pinned_rows(doc, spec["registration"]["means"])
    revision, nodes, sentences, _ = source_edition(root, spec["registration_xml"], offline=offline, extra_kinds={"Sentence"})
    article16, article18 = comparison_articles(nodes, sentences, [16, 18]).values()
    chapter = re.fullmatch(r"２　.+及びこの章（(.+)を除く。）の規定は、官庁又は公署の嘱託による登記の手続について準用する。",
                           commission[1]["text"])
    if not chapter or law_number_key(revision["law_number"]) != REGISTRATION:
        raise ValueError("The original registration statute does not bind the procedural incorporation")
    original = [[row["text"].split("　", 1)[-1] for row in rows] for rows in (commission, means)]
    comparison = [[row["text"] for row in rows] for rows in (article16, article18)]
    if (original != comparison or
            not means[1]["text"].startswith("一　法務省令で定めるところにより電子情報処理組織") or
            not means[2]["text"].startswith("二　申請情報を記載した書面")):
        raise ValueError("Registration statute method differs from the independently parsed edition")
    exclusions = [int(number(m)) for m in re.findall(rf"第({NUM})条", chapter[1])]
    # The first exclusion is 'this article' (16); every numbered exclusion is after Article 18.
    if not chapter[1].startswith("この条、") or not exclusions or min(exclusions) <= 18:
        raise ValueError("Cannot establish from the enacted exclusions that Article 18 is imported")
    order, order_nodes, order_sentences, _ = source_edition(root, spec["registration_order_xml"], offline=offline, extra_kinds={"Sentence"})
    opening, = [row for p, row in order_sentences.items() if p.startswith("/Law[1]/LawBody[1]/SupplProvision[1]/Article[1]/")]
    day_phrase = re.fullmatch(rf"この政令は、法の施行の日（({LEGAL_DATE})）から施行する。", opening)
    order_articles = comparison_articles(order_nodes, order_sentences, [1, 16])
    alias = order_articles[1][0]
    paper, = [row for row in order_articles[16] if row["address"] == [4, 0]]
    if (law_number_key(order["law_number"]) != REGISTRATION_ORDER or not day_phrase or
            not alias["text"].startswith("この政令は、不動産登記法（以下「法」という。）の規定による") or
            not paper["text"].startswith("官庁又は公署が登記の嘱託をする場合における嘱託情報を記載した書面")):
        raise ValueError("The order must identify the linked effective date and recognize paper information")
    return {"publication": source, "commission": commission, "boundary_16": boundary_16,
            "means": means, "boundary_18": boundary_18, "comparison": revision, "comparison_16": article16,
            "comparison_18": article18, "excluded_article_numbers": [16, *exclusions], "order": order,
            "order_paper": paper, "order_commencement": opening, "order_law_alias": alias,
            "commencement": announcement_date(day_phrase[1])}


def historical_replay(root, prior, spec, views, registration, *, offline):
    doc, source, record = identity(root, DIGITAL, spec["digital_amendment"]["house"], offline)
    rows, boundary = main_scope(doc, spec["digital_amendment"], ("main", "条", 66))
    covered = [row for row in prior["catalogue"]["events"] if "direct" in row and
               reaches(row["direct"]["scope"], "main", TARGET)]
    identified, = covered
    if (identified["number"] != DIGITAL or identified["publication"] != source or
            identified["event"]["promulgated"] != record["promulgated"] or
            identified["direct"]["opening"] != rows[0] or identified["direct"]["boundary"] != boundary or
            identified["direct"]["block_sha256"] != spec["digital_amendment"]["region"]["sha256"]):
        raise ValueError("The 2005 inventory does not isolate the operative registration amendment")
    directive, = [row for row in rows[1:] if row["text"].startswith("第八十二条第二項中")]
    first, separator, second = directive["text"].removeprefix("第八十二条第二項中").partition("に改め、同条第三項中")
    if not separator:
        raise ValueError("The 2005 changes do not isolate the second and third paragraphs")
    schedule, next_heading = pinned_rows(doc, spec["digital_amendment"]["schedule"])
    exception = re.fullmatch(r"第一条　この法律は、新不動産登記法の施行の日から施行する。ただし、"
                             r"第三条のうち非訟事件手続法第百二十五条第一項の改正規定及び第十三条のうち"
                             r"抵当証券法第四十一条の改正規定中新不動産登記法第百二十七条の準用に係る部分は、.+。",
                             schedule[0]["text"])
    alias = paragraph(doc, spec["digital_amendment"]["alias"])
    if (len(schedule) != 1 or not exception or "不動産登記法（平成十六年法律第百二十三号。以下「新不動産登記法」という。）" not in alias["text"]):
        raise ValueError("The linked effective date must exclude both independent schedules from Article 66")
    past, stale, refreshed = (views[key + "_2005"] for key in ("before", "after", "later"))
    day = registration["commencement"]
    if not past["day_jst"] < day <= stale["day_jst"] < refreshed["day_jst"]:
        raise ValueError("The dated registration changes do not explain the early archive timeline")
    older, stale_text, newer = (text_matrix(view["units"]) for view in (past, stale, refreshed))
    if older != stale_text:
        raise ValueError("The older and stale archive texts differ before the replay")
    changes, reconstructed = [], [list(row) for row in older]
    for index, operation in ((2, first + "に改める。"), (3, second)):
        base = older[index - 1][0]
        pairs, residual = replacement_pairs(operation)
        if residual != "改める。":
            raise ValueError("The replay instruction contains unconsumed operations")
        result, edits = textual_edits(base, pairs)
        if result == base:
            raise ValueError("An alleged amendment leaves the target text unchanged")
        changes.append({"paragraph": index, "before": base, "after": result,
                        "stale": stale_text[index - 1][0], "later": newer[index - 1][0], "edits": edits})
        reconstructed[index - 1][0] = result
    if reconstructed != newer or newer != text_matrix(views["before"]["units"]):
        raise ValueError("Reconstruction must agree with the 2005 and 2009 observations of all seven numbered units")
    return {"publication": source, "directive": directive, "scope": identified, "schedule": schedule,
            "schedule_boundary": next_heading, "alias": alias, "day": day, "changes": changes,
            "stale_display": {"day": stale["day_jst"], "paragraphs": [r["paragraph"] for r in changes]}}


def court_rules(root, spec, *, offline):
    record, catalogue = get_json(root, "detail/lawDetail", {"lawId": spec["ndl_id"]}, offline=offline)
    detail, = record["data"]
    history, history_src = get_json(root, "detail/history", {"lawId": spec["ndl_id"]}, offline=offline)
    if (detail["law_nm"] != COURT_RULE or detail["law_id"] != spec["ndl_id"] or
            detail["law_no_str"] != "昭和54年最高裁規則第5号" or detail["type_div_nm"] != "司法機関の命令" or
            spec["url"] != COURT_PDF):
        raise ValueError("Judicial procedural rule differs from the selected official instrument")
    path = root / "courts" / (spec["sha256"] + ".pdf")

    def validate(file):
        raw = file.read_bytes()
        if not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("Court Rules PDF hash differs")
        return len(raw)

    if not path.exists():
        if offline:
            raise ValueError("Court Rules PDF is absent from the official-source cache")
        fetch(COURT_PDF, path, validate)
    size = validate(path)
    start, stop = map(str, spec["pages"])
    extracted = run(["pdftotext", "-layout", "-enc", "UTF-8", "-f", start, "-l", stop, str(path), "-"],
                    check=True, capture_output=True, timeout=30).stdout.decode("utf-8")
    heading = "（法第八十二条第二項の最高裁判所規則で定める申出の方式等）"
    opened = extracted.index(heading)
    annotation = "(平一〇最裁規五・追加、平一五最裁規二二・一部改正)"
    closed = extracted.index(annotation, opened)
    excerpt = extracted[opened:closed].strip()
    article = re.sub(r"\s+", "", excerpt.removeprefix(heading))
    shape = re.fullmatch(
        r"第五十八条の二(法第八十二条第二項の申出は、.+?)２(前項の書面には、.+?)"
        r"３(被指定者は、法第八十二条第二項の規定により嘱託書の交付を受けるに当たり、.+?)"
        r"４(被指定者は、嘱託書を登記所に提出したときは、.+。)", article)
    if not shape or not all(fragment in article for fragment in (
            "裁判所書記官に対し、指定を証する文書を提出しなければならない。",
            "裁判所書記官に対し、速やかにその旨を書面で届け出なければならない。")):
        raise ValueError("Court Rules do not match the reviewed, separately triggered paper duties")
    annotated_amendment = [row for row in history["data"] if row["announcement_disp"] == "平成15年11月12日最高裁判所規則第22号"]
    if len(annotated_amendment) != 1:
        raise ValueError("Court Rules last annotated change cannot be bound to the official index")
    return {"source": {**spec, "archive": str(path.relative_to(root)), "bytes": size},
            "catalogue": catalogue, "history": history_src, "history_records": len(history["data"]),
            "annotated_change": annotated_amendment[0], "annotation": annotation, "article": "58_2",
            "extract": excerpt, "paragraphs": list(shape.groups()),
            "historical_text": "unverified-from-consolidated-text-and-amendment-annotations",
            "interpretation_limits": ["case-specific-filing-eligibility", "actual-electronic-channel-availability",
                                     "other-procedural-duties", "historical-court-rule-applicability"]}


def evaluate(root, ndl, legacy, prior, spec, *, offline):
    bracket, = [row for row in legacy["comparisons"] if row["law"] == LAW and row["citation"]["address"] == ["82", "", ""]]
    citation = bracket["citation"]
    authority, = [record for law, record, cite in cohort(ndl) if law == LAW and cite == citation]
    xml_record, *_ = source_edition(root, spec["source_edition"], offline=offline)
    if xml_record["revision"] != citation["revision"] or xml_record["sha256"] != citation["source_sha256"]:
        raise ValueError("Factory Mortgage Act citation edition differs")
    audit = verify_source_spans(root, [citation], explicit_addresses=True)
    views = archive_views(root, authority, bracket, spec["older_capture"], prior, offline=offline)
    comparison, nodes, sentences, _ = source_edition(root, spec["comparison"], offline=offline, extra_kinds={"Sentence"})
    units = comparison_articles(nodes, sentences, [82])[82]
    matrix = text_matrix(views["before"]["units"])
    if (law_number_key(comparison["law_number"]) != LAW_NUMBER or matrix != text_matrix(units) or
            matrix != text_matrix(views["after"]["units"]) or len(matrix) != 4):
        raise ValueError("Independent XML comparison differs from the archive Article 82 hierarchy and text")
    amendments = later_amendments(root, authority, spec, views, offline=offline)
    if not citation["asof"] < amendments["criminal_procedure"]["date"] <= views["after"]["day_jst"]:
        raise ValueError("The 2011 general phase is expected between citation and later capture")
    registration = registration_sources(root, spec, offline=offline)
    replay = historical_replay(root, prior, spec, views, registration, offline=offline)
    court = court_rules(root, spec["court_pdf"], offline=offline)
    if "最高裁判所規則で定めるところにより" not in matrix[1][0] or "嘱託情報を提供" not in matrix[1][0]:
        raise ValueError("Cannot bind the court rule to the recovered delegation and information obligation")
    return {"law": LAW, "status": RECOVERED, "citation": citation, "citation_audit": audit,
            "legal_applicability": "unverified", "displays": views, "comparison": {"edition": comparison, "units": units},
            "amendments": amendments, "registration": registration, "digital_replay": replay, "court_rules": court,
            "assessment": {"status": "conditional-paper-compatibility-witness", "legal_conflict": "unverified",
                           "unverified": ["historical-court-rule-text", "individual-case-applicability", "scope-of-electronic-authorization"],
                           "basis": ["article-82(2)-provision-of-information-and-delegation",
                                     "real-property-registration-act-articles-16-and-18",
                                     "court-rules-article-58-2(3)-and-(4)"]},
            "assumptions": ["completeness of the NDL bracket and listed pending notices",
                            "the 2005 comparison uses the previously reviewed publication inventory",
                            "paper registration can carry the required commission information when legal channel conditions hold",
                            "formal findings concern the encoded paper-specific duties, with other rules and facts left open"]}


def generate(report):
    def nats(values):
        return lean_list(values, str)

    def scope(value):
        articles = lean_list(value["articles"], nats)
        ranges = lean_list(value["ranges"], lambda span: f"({nats(span[0])}, {nats(span[1])})")
        return f"⟨{articles}, {ranges}⟩"

    declarations, bindings = [], {}

    def certificate(kind, terms, proof=None):
        binding = {"kind": kind, "law": report["law"], "citation": report["citation"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        if proof is None:
            proof = "⟨" + ", ".join("rfl" for _ in terms) + "⟩" if len(terms) > 1 else "rfl"
        declarations.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{key}")

    amendments = report["amendments"]
    criminal = amendments["criminal_procedure"]
    deferred = amendments["non_contentious"]
    chain = criminal["chain"]
    date = date_key(report["citation"]["asof"])
    before, after = (date_key(report["displays"][side]["day_jst"]) for side in ("before", "after"))
    commenced, pending = date_key(criminal["date"]), date_key(deferred["date_witness"]["date"])
    catalogue_scope = [criminal["direct"]["scope"]["main"], deferred["scope"]["main"], chain["parent_scope"]["main"]]
    certificate("scope-and-ordered-commencement-in-2011-bracket", [
        f"decide ({before} < {date} ∧ {date} < {commenced} ∧ {commenced} ≤ {after} ∧ {after} < {pending}) = true",
        f"List.all {lean_list(catalogue_scope, scope)} (fun (s : Scope) => s.clear [82]) = true",
        f"({nats(chain['modified_main_clauses'])} : List Nat).contains {chain['direct_clause']} = false",
        f"({chain['removed_schedule_item']} == {chain['direct_schedule_item']}) = false"])
    sections = [report["displays"][side]["units"] for side in ("before", "after", "later_2005")]

    def matrix(units):
        return lean_list(text_matrix(units), lambda paragraph: lean_list(paragraph, lean_string))

    reference = matrix(report["comparison"]["units"])
    certificate("full-numbered-article-compared-across-witnesses", [
        f"({matrix(section)} : List (List String)) = {reference}"
        for section in sections])
    replay = report["digital_replay"]
    day, stale = date_key(replay["day"]), date_key(replay["stale_display"]["day"])
    for change in replay["changes"]:
        def edit(row):
            args = " ".join(lean_string(row[k]) for k in ("left", "old", "new", "right"))
            return f"Edit.substitute {args}"

        edits = lean_list(change["edits"], edit)
        old, new, displayed, later = map(lean_string, (change[k] for k in ("before", "after", "stale", "later")))
        certificate(f"replay-and-stale-display-of-paragraph-{change['paragraph']}", [
            f"List.foldlM (fun x e => Edit.execute e x) (some {old}) {edits} = some (some {new})",
            f"{displayed} = {old}", f"({displayed} == {new}) = false", f"{later} = {new}",
            f"decide ({day} ≤ {stale}) = true"])
    registration = report["registration"]
    certificate("paper-information-and-incorporated-registration-methods", [
        f"({nats(registration['excluded_article_numbers'])} : List Nat).contains 18 = false",
        *[f"{lean_string(original['text'].split('　', 1)[-1])} = {lean_string(xml['text'])}"
          for original, xml in zip(registration["means"], registration["comparison_18"], strict=True)]])
    _, _, receipt_rule, submission_rule = report["court_rules"]["paragraphs"]
    checks = [(receipt_rule, "嘱託書の交付を受けるに当たり"),
              (receipt_rule, "指定を証する文書を提出しなければならない"),
              (submission_rule, "嘱託書を登記所に提出したとき"),
              (submission_rule, "速やかにその旨を書面で届け出なければならない")]
    occurrence = []
    for text, phrase in checks:
        prefix, _, suffix = text.partition(phrase)
        occurrence.append(f"{lean_string(text)} = {lean_string(prefix)} ++ {lean_string(phrase)} ++ {lean_string(suffix)}")
    certificate("distinct-paper-conditions-in-the-consolidated-rule", occurrence)
    certificate("paper-witness-for-the-encoded-duties", [
        "∃ filing : Filing, filing.channel = .paper ∧ compatible filing = true"],
        "⟨paperWitness, rfl, rfl⟩")
    certificate("separate-paper-events-and-channel-requirements", [
        "compatible ⟨.paper, true, true, false, true, true, true, false⟩ = false",
        "compatible ⟨.paper, true, true, false, true, false, false, false⟩ = false",
        "compatible ⟨.electronic, true, true, false, false, false, false, false⟩ = false",
        "compatible ⟨.electronic, true, false, true, false, false, false, false⟩ = true"])
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.RegistrationCommission\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory RegistrationCommission\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 1000000\n\n")
    return (header + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "deposit-replay", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    sources = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "deposit_replay", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in sources.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in sources.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                               "lean-toolchain", "JPVerify/ArticleTextHistory.lean", "JPVerify/RegistrationCommission.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("Civil Execution Act registration history evidence differs")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(f"{LAW} Article 82 on {report['citation']['asof']}; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
