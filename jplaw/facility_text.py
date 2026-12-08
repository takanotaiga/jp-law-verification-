"""Reconstruct two historical Local Autonomy Act items against a reviewed enactment inventory."""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key, fixed_window
from .amendment_inventory import LEGAL_DATE, xml_supplements
from .article_text_history import address, paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .early_commencement import extract_schedule
from .linked_commencement import archive_manifest, catalogue
from .local_government_definition import LAW, bound_document, note_clauses, read_clause, source_paragraphs
from .ndl_history import announcement_date, law_number_key
from .prove import check, lean_list, lean_string
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.FacilityTextCertificates"
LOCAL_NUMBER = "昭和22年法律第67号"
OPENING = re.compile(
    rf"^(?:第{NUM}条　|[0-9０-９]+　)?"
    r"(?P<title>地方自治法(?:の一部を改正する法律)?|公職選挙法の施行及びこれに伴う関係法令の整理等に関する法律)"
    r"(?:（(?P<number>[^（）]+)）)?の一部を次のように改正する。$"
)
ARTICLE = rf"第{NUM}条(?:の{NUM})*"
RANGE = re.compile(rf"({ARTICLE})[^。、]*?(?:から|ないし|乃至)({ARTICLE})(?:まで)?")
ARTICLE_TWO = re.compile(r"第二条(?!の)")
GROUP = re.compile(rf"^(?:(?:地方自治法)?(?:本則|本文|全文|全条|各条)|第{NUM}[編章]|目次|附則中)")
ITEM_TEXT = re.compile(rf"({NUM})　(.+)")
PAIR = r"「([^「」]+)」を「([^「」]+)」に改め"
ELDERLY = re.compile(rf"第二条第三項第六号中「([^「」]+)」を削り、"
                     rf"「([^「」]+)」の下に「([^「」]+)」を加え、同条第五項第四号中{PAIR}る。")
DECLARED_DATE = re.compile(
    rf"この政令は、地方自治法の一部を改正する法律（([^（）]+)。附則第一項ただし書に係る部分を除く。"
    rf"）の施行の日（({LEGAL_DATE})）から施行する。")
ELDER_TITLE = "老人福祉法"
ELDER_NOTICE_DATE = re.compile(
    rf"{ELDER_TITLE}は、({LEGAL_DATE}法律第{NUM}号)をもつて公布され、"
    rf"これに伴う{ELDER_TITLE}の施行期日を定める政令\(([^()]+)\)"
    rf"{ELDER_TITLE}施行令\(([^()]+)\)及び{ELDER_TITLE}施行規則\([^()]+\)も、"
    rf"それぞれ制定公布され、({LEGAL_DATE})から施行されることとなつたが、")
ELDER_ORDER_DATE = re.compile(rf"この政令は、({LEGAL_DATE})から施行し、")
ELDER_ORDER_PATH = "/Law[1]/LawBody[1]/SupplProvision[1]/Article[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
COURT_INSERTION_DATE = re.compile(
    rf"({LEGAL_DATE})、法一三八条の四の規定が新設され（同日に公布され、同年({NUM}月{NUM}日)施行された。）、"
    r"執行機関の附属機関の設置には法律又は条例の定めが必要となったが、")
GENERAL_ORDER_DATE = re.compile(rf"この政令は、({LEGAL_DATE})から施行する。")


class NoticeParagraph(HTMLParser):
    """Read one identified paragraph of the ministry's notice publication."""

    def __init__(self, anchor, raw):
        super().__init__(convert_charrefs=True)
        self.anchor = anchor
        self.parts = None
        self.paragraphs = []
        self.feed(raw.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "p" and dict(attrs).get("id") == self.anchor:
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self.parts is not None:
            self.paragraphs.append("".join(self.parts).strip())
            self.parts = None


def digest(rows):
    return sha256(json_bytes(rows)).hexdigest()


def potential_markers(body):
    """Retain broad commands, Article 2 operands, and ranges that could contain Article 2."""
    for row in body:
        raw = row["text"]
        # Keep quoted section names and quoted addresses as review leads as well.
        if (ARTICLE_TWO.search(raw) or GROUP.match(raw) or
                any(address(span[1]) <= (2,) <= address(span[2]) for span in RANGE.finditer(raw))):
            yield row


def spans_for(document, entry, review, prior):
    named = set()
    spans = []
    noted = {tuple(coord) for coord in note_clauses(entry["record"]["ndl_event"]["note"])} if entry["record"]["ndl_event"] else set()
    for boundary in review["spans"]:
        lines, first, stop = source_paragraphs(document, boundary["start"], boundary["stop"])
        opening, *body = lines
        target = OPENING.fullmatch(opening["text"])
        if not target or not body or digest(lines) != boundary["sha256"]:
            raise ValueError("The reviewed amendment section is missing or differs")
        if opening["anchor"] in named:
            raise ValueError("The reviewed amendment section appears twice")
        named.add(opening["anchor"])
        declared = law_number_key(target["number"]) if target["number"] else None
        coordinate = read_clause(document, first, opening)
        role = boundary["role"]
        if role == "direct":
            if target["title"] != "地方自治法" or declared not in (None, LOCAL_NUMBER):
                mismatch = prior["opening_number_finding"]
                if (entry["ndl_id"] != prior["amending_act"]["id"] or mismatch["opening"] != opening
                        or declared != mismatch["printed"]["number"]):
                    raise ValueError("The reviewed direct amendment identifies another law")
        elif role == "earlier-amending-act":
            if target["title"] == "地方自治法" or declared != boundary.get("target_number"):
                raise ValueError("The intervening indirect amendment identifies another Act")
        else:
            raise ValueError("Unknown identity of an amending section")
        markers = list(potential_markers(body))
        if digest(markers) != boundary["markers_hash"]:
            raise ValueError("The Article 2 and broad-scope review markers differ")
        treatments = boundary["reviewed_markers"]
        if {m["anchor"] or str(m["paragraph"]) for m in markers} != treatments.keys():
            raise ValueError("A potential Article 2 operation still needs a scope decision")
        if role == "earlier-amending-act" and not boundary.get("indirect_reason"):
            raise ValueError("An indirect change needs an explicit link to its target legislation")
        spans.append({"opening": opening, "end": paragraph(document, stop) if stop < len(document.paragraphs) else None,
                      "sha256": boundary["sha256"], "role": role, "coordinate": list(coordinate),
                      "target_number": declared, "indirect_reason": boundary.get("indirect_reason"),
                      "body_paragraphs": len(body),
                      "markers": [{**row, "disposition": treatments[row["anchor"] or str(row["paragraph"])]}
                                  for row in markers]})
    detected = {anchor for i, (anchor, _) in enumerate(document.paragraphs)
                if OPENING.fullmatch(paragraph(document, i)["text"])}
    if named != detected:
        raise ValueError(f"An observed Local Autonomy Act amendment opening was missed: {detected - named}")
    coordinates = {tuple(section["coordinate"]) for section in spans}
    if noted and not noted <= coordinates:
        raise ValueError("The reviewed document omits a numbered amendment in the NDL catalogue")
    return spans


def item_baseline(document, spec, calendar):
    insertion = paragraph(document, spec["insertion"])
    target = spec["coordinate"]
    first_new = re.search(rf"(?:第二条第({NUM})項|同項)の次に次の({NUM})項を加える。$", insertion["text"])
    if not first_new:
        raise ValueError("The printed baseline does not insert the expected paragraphs")
    first_index = int(number(first_new[1])) if first_new[1] else 3
    if not first_index < target[1] <= first_index + int(number(first_new[2])):
        raise ValueError("The selected baseline paragraph is outside the inserted range")
    lead = paragraph(document, spec["lead"])
    item = paragraph(document, spec["item"])
    numbered = []
    for i in range(lead["paragraph"], item["paragraph"]):
        row = paragraph(document, i)
        match = ITEM_TEXT.fullmatch(row["text"])
        if not match or int(number(match[1])) != len(numbered) + 1:
            raise ValueError("The printed items are out of order")
        numbered.append(row)
    if len(numbered) != target[2] or lead["paragraph"] != insertion["paragraph"] + target[1] - first_index:
        raise ValueError("The printed item does not match the requested article coordinate")
    return {"coordinate": target, "opening": insertion, "paragraph": lead, "items_through_target": numbered,
            "text": ITEM_TEXT.fullmatch(item["text"])[2], "window": calendar["general"]}


def substitution(text, old, new, source):
    if not old or text.count(old) != 1:
        raise ValueError(f"The source edit has no unique operand at {source['anchor']}")
    left, _, right = text.partition(old)
    return {"left": left, "old": old, "new": new, "right": right, "source": source}, left + new + right


def specialized_edits(documents, spec, phases):
    """Read and cross-check the operations in each scope-changing amendment."""
    earlier = spec["earlier_change"]
    source = paragraph(documents[earlier["id"]], earlier["operation"])
    selected = re.findall(rf"同項第六号中{PAIR}", source["text"])
    if len(selected) != 1 or not source["text"].startswith("第二条第二項中"):
        raise ValueError("The 1952 operation is not the printed substitution to Article 2(3)(6)")
    elder = spec["elderly_change"]
    elderly_source = paragraph(documents[elder["id"]], elder["operation"])
    elder_ops = ELDERLY.fullmatch(elderly_source["text"])
    prior_review = phases["intervening_amendments"]
    if (not elder_ops or len(prior_review) != 1 or prior_review[0]["id"] != elder["id"]
            or elderly_source not in prior_review[0]["body"]):
        raise ValueError("The Elderly Welfare Act operations differ from prior evidence")
    phased_source = paragraph(documents[phases["amending_act"]["id"]], phases["article_two"]["source"]["anchor"])
    if phased_source != phases["article_two"]["source"]:
        raise ValueError("The last source operation differs from its independently reviewed phase")
    results = {
        (2, 3, 6): [(earlier["id"], source, *selected[0]),
                    (elder["id"], elderly_source, elder_ops[1], ""),
                    (elder["id"], elderly_source, elder_ops[2], elder_ops[2] + elder_ops[3])],
        (2, 5, 4): [(elder["id"], elderly_source, elder_ops[4], elder_ops[5])],
    }
    for edit in phases["article_two"]["edits"]:
        for target in edit["targets"]:
            coordinate = tuple(target["coordinate"])
            if coordinate in results:
                if not target["date"]:
                    raise ValueError("The final date at a selected coordinate is unresolved")
                results[coordinate].append((phases["amending_act"]["id"], phased_source, edit["old"], edit["new"]))
    return results


def local_order_comparison(root, document, entry, spec, *, offline):
    xml, origin = xml_record(root, spec["comparison"], offline=offline)
    if law_number_key(origin["law_number"]) != "昭和22年政令第16号":
        raise ValueError("The exact-date comparison is not the Local Autonomy Act Enforcement Order")
    comparison = xml_supplements(xml)[spec["comparison_supplement"]]
    line, = comparison["opening_sentences"]
    match = DECLARED_DATE.fullmatch(line["text"])
    if not match or law_number_key(match[1]) != entry["record"]["law_number"]:
        raise ValueError("The independently dated decree names another commencement")
    return {"day": announcement_date(match[2]), "xml": origin, "sentence": line,
            "law_number": comparison["law_number"]}


def mhlw_notice(root, spec, *, offline):
    if not re.fullmatch(r"00ta[0-9]{4}", spec["id"]) or not re.fullmatch(r"e[0-9]{9}", spec["anchor"]):
        raise ValueError("Invalid ministry notice identifier or paragraph anchor")
    url = f"https://www.mhlw.go.jp/web/t_doc?dataId={spec['id']}&dataType=1&pageNo=1"
    path = root / "mhlw" / f"{spec['id']}.html"

    def validate(candidate):
        raw = candidate.read_bytes()
        if sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("The ministry notice snapshot differs")
        paragraphs = NoticeParagraph(spec["anchor"], raw).paragraphs
        if len(paragraphs) != 1:
            raise ValueError("The ministry notice paragraph is missing or duplicated")
        return {**spec, "url": url, "archive": str(path.relative_to(root)), "text": paragraphs[0]}

    if not path.exists():
        if offline:
            raise ValueError("The ministry notice is missing from the offline archive")
        fetch(url, path, validate)
    return validate(path)


def elderly_order_comparison(root, document, entry, spec, *, offline):
    notice = mhlw_notice(root, spec["notice"], offline=offline)
    match = ELDER_NOTICE_DATE.match(notice["text"])
    xml, origin = xml_record(root, spec["comparison"], offline=offline)
    _, _, sentences = independent(xml)
    line = sentences.get(ELDER_ORDER_PATH, "")
    decree_date = ELDER_ORDER_DATE.match(line)
    if (not match or not decree_date or law_number_key(match[1]) != entry["record"]["law_number"]
            or announcement_date(match[1]) != entry["record"]["earliest_label"]
            or law_number_key(match[2]) != spec["order"]["law_number"]
            or law_number_key(match[3]) != law_number_key(origin["law_number"])):
        raise ValueError("The ministry notice does not identify the statute and both decrees")
    day = announcement_date(match[4])
    companion_day = announcement_date(decree_date[1])
    if day != companion_day:
        raise ValueError("The ministry notice disagrees with the implementation decree")
    return {"day": day, "companion_day": companion_day, "notice": notice, "xml": origin,
            "sentence": {"path": ELDER_ORDER_PATH, "text": line}}


def court_commencement(root, spec, *, offline):
    if not re.fullmatch(r"[0-9]+", spec["id"]) or type(spec["page"]) is not int or spec["page"] < 1:
        raise ValueError("Invalid court judgment locator")
    url = f"https://www.courts.go.jp/assets/hanrei/hanrei-pdf-{spec['id']}.pdf"
    path = root / "courts" / f"{spec['id']}.pdf"

    def validate(candidate):
        if sha256(candidate.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError("The court judgment snapshot differs")

    if not path.exists():
        if offline:
            raise ValueError("The court judgment is missing from the offline archive")
        fetch(url, path, validate)
    validate(path)
    page = str(spec["page"])
    try:
        extracted = run(["pdftotext", "-f", page, "-l", page, "-enc", "UTF-8", str(path), "-"],
                        check=True, capture_output=True, timeout=30).stdout.decode("utf-8")
    except FileNotFoundError as exc:
        raise ValueError("The court judgment text check requires pdftotext from Poppler") from exc
    matches = list(COURT_INSERTION_DATE.finditer(re.sub(r"\s+", "", extracted)))
    if len(matches) != 1:
        raise ValueError("The court's dated finding for the inserted article is missing or ambiguous")
    match = matches[0]
    year = match[1].split("年", 1)[0] + "年"
    origin = {**spec, "url": url, "archive": str(path.relative_to(root)), "normalized_excerpt": match[0]}
    return announcement_date(match[1]), announcement_date(year + match[2]), origin


def earlier_order_comparison(root, document, entry, spec, *, offline):
    issued, day, judgment = court_commencement(root, spec["court"], offline=offline)
    opening, inserted, effect = (paragraph(document, spec[key]) for key in ("chapter_insertion", "new_article", "new_paragraph"))
    if (issued != entry["record"]["earliest_label"]
            or entry["record"]["law_number"] != "昭和27年法律第306号"
            or opening["text"] != "第七章中「第一節」を「第二節」に改め、同章に第一節として次の一節を加える。"
            or inserted["paragraph"] != opening["paragraph"] + 6
            or not inserted["text"].startswith("第百三十八条の四　")
            or effect["paragraph"] != inserted["paragraph"] + 2
            or not effect["text"].startswith("普通地方公共団体は、法律又は条例の定めるところにより、執行機関の附属機関として")):
        raise ValueError("The court's dated provision does not match the original Act's insertion")
    xml, origin = xml_record(root, spec["comparison"], offline=offline)
    if law_number_key(origin["law_number"]) != "昭和22年政令第16号":
        raise ValueError("The 1952 comparison is not the Local Autonomy Act Enforcement Order")
    comparison = xml_supplements(xml)["昭和27年政令第345号"]
    line, application = comparison["opening_sentences"]
    if (comparison["dated_label"] != issued
            or application["text"] != "但し、第二百十条の六及び第二百十条の七の規定は、昭和二十七年度から適用する。"):
        raise ValueError("The companion decree's separate application clause differs")
    decree = GENERAL_ORDER_DATE.fullmatch(line["text"])
    companion_day = announcement_date(decree[1]) if decree else None
    if not companion_day or day != companion_day:
        raise ValueError("The court's finding disagrees with the companion 1952 decree")
    return {"day": day, "companion_day": companion_day, "judgment": judgment,
            "original_insertion": [opening, inserted, effect], "xml": origin, "sentence": line,
            "separate_application": application,
            "law_number": comparison["law_number"]}


def witnessed_general(root, bound, document, entry, spec, *, offline):
    order = catalogue(root, spec["order"], offline=offline)
    if "notice" in spec:
        title, compare = ELDER_TITLE, elderly_order_comparison
    elif "court" in spec:
        title, compare = "地方自治法の一部を改正する法律", earlier_order_comparison
    else:
        title, compare = "地方自治法の一部を改正する法律", local_order_comparison
    if order["title"] != title + "の施行期日を定める政令" or bound["kind"] != "statutory-deadline":
        raise ValueError("The selected order does not match a delegated general commencement")
    manifest = archive_manifest(root, spec["order"], order, offline=offline)
    comparison = compare(root, document, entry, spec, offline=offline)
    day = comparison["day"]
    if not day or not bound["earliest"] <= order["promulgated"] <= day <= bound["latest"]:
        raise ValueError("The corroborating date or setting order falls outside the statutory window")
    return {"window": fixed_window(day), "statutory_window": bound,
            "order": {"id": order["ndl_id"], "catalogue": order["sources"], "issued": order["promulgated"],
                      "manifest": manifest},
            "comparison": comparison}


def commencement_window(root, document, entry, review, *, offline):
    calendar = extract_schedule(document, entry["record"]["earliest_label"])
    window = calendar.get("general")
    if not window or calendar["source"]["anchor"] != review["schedule"]:
        raise ValueError("The selected commencement source or general window is missing")
    if review.get("unselected_proviso"):
        _, separator, exception = calendar["source"]["text"].partition("ただし、")
        if (not separator or exception != review["unselected_proviso"]
                or not exception.startswith("第二百四条第一項の次に一項を加える改正規定中薪炭手当に係る部分は、")):
            raise ValueError("The earlier exception is insufficiently excluded from Article 2")
    elif "reason" in calendar or calendar["exceptions"]:
        raise ValueError("The original commencement needs further branch review")
    if "witnessed_general" in review:
        precise = witnessed_general(root, window, document, entry, review["witnessed_general"], offline=offline)
        calendar["corroborated_general"] = precise
        calendar["general"] = precise["window"]
    return calendar


def text_as_of(item, day):
    """Return a known state only when the baseline and each earlier change are settled."""
    if day < item["baseline"]["window"]["latest"]:
        return None
    text = item["baseline"]["text"]
    for change in item["changes"]:
        window = change["window"]
        if day < window["earliest"]:
            break
        if day < window["latest"]:
            return None
        edit = change["edit"]
        if text != edit["left"] + edit["old"] + edit["right"]:
            raise ValueError("The expected full item differs before a substitution")
        text = edit["left"] + edit["new"] + edit["right"]
    return text


def replay_items(root, documents, inventory, review, phases, *, offline):
    selected = {item["id"]: item for item in [*review["baselines"], review["earlier_change"], review["elderly_change"]]}
    calendars = {identifier: commencement_window(root, documents[identifier], inventory[identifier], spec, offline=offline)
                 for identifier, spec in selected.items()}
    operations = specialized_edits(documents, review, phases)
    markers = [(identity, row) for identity, event in inventory.items() for span in event["reviewed_sections"]
               for row in span["markers"]]
    all_marked_operations = {(identity, row["anchor"]) for identity, row in markers
                             if row["disposition"] == "replayed-edit"}
    if all_marked_operations != {(identity, source["anchor"]) for rows in operations.values()
                                 for identity, source, _, _ in rows}:
        raise ValueError("The replay and source-scope decisions identify different changes")
    global_markers = {(identity, row["anchor"]) for identity, row in markers
                      if row["disposition"] == "general-substitution-checked-against-full-replayed-items"}
    if global_markers != {(scope["id"], scope["anchor"]) for scope in review["global_reviews"]}:
        raise ValueError("A whole-law substitution has no corresponding text check")
    baselines = []
    for spec in review["baselines"]:
        identity = spec["id"]
        initial = item_baseline(documents[identity], spec, calendars[identity])
        coordinate = tuple(initial["coordinate"])
        rows = []
        before = initial["text"]
        prior_event, latest = identity, initial["window"]["latest"]
        for event, source, old, new in operations[coordinate]:
            if event in calendars:
                window = calendars[event]["general"]
            else:
                candidates = [target["date"] for op in phases["article_two"]["edits"] for target in op["targets"]
                              if tuple(target["coordinate"]) == coordinate]
                if len(candidates) != 1 or event != phases["amending_act"]["id"]:
                    raise ValueError("The last operation has no matching reviewed commencement date")
                window = fixed_window(candidates[0])
            if event != prior_event and window["earliest"] <= latest:
                raise ValueError("The ordering of two laws on the same item is unresolved")
            edit, before = substitution(before, old, new, source)
            rows.append({"id": event, "source": inventory[event]["publication"], "window": window, "edit": edit})
            latest, prior_event = window["latest"], event
        item = {"baseline_source": inventory[identity]["publication"], "baseline_id": identity, "baseline": initial,
                "coordinate": initial["coordinate"], "changes": rows}
        for global_scope in review["global_reviews"]:
            event, anchor = global_scope["id"], global_scope["anchor"]
            broad = paragraph(documents[event], anchor)
            operands = re.fullmatch(r"本則（[^（）]+）中「([^」]+)」及び「([^」]+)」を「([^」]+)」に改める。", broad["text"])
            if not operands or len(global_scope["old_texts"]) != 2 or list(operands.groups()[:2]) != global_scope["old_texts"]:
                raise ValueError("The text-sensitive global replacement is unresolved")
            for state in (initial["text"], *(c["edit"]["left"] + c["edit"]["new"] + c["edit"]["right"] for c in rows)):
                if any(old in state for old in global_scope["old_texts"]):
                    raise ValueError("A general substitution may change a tracked historical item")
        baselines.append(item)
    return baselines, calendars


def evaluate(root, history, phases, spec, *, offline):
    if history["law"] != LAW or phases["law"] != LAW:
        raise ValueError("The historical inputs must describe the Local Autonomy Act")
    if spec["through"] != phases["schedule"]["branches"][-1]["date"]:
        raise ValueError("The scope of the analysis differs from the last known item commencement")
    cohort = [entry for entry in history["amendments"]
              if entry["record"]["earliest_label"] and spec["from"] <= entry["record"]["earliest_label"] <= spec["through"]]
    specs = {item["id"]: item for item in spec["scope_reviews"]}
    if {entry["ndl_id"] for entry in cohort} != specs.keys() or len(cohort) != len(spec["scope_reviews"]):
        raise ValueError("The publication inventory and reviewed enactments differ")
    documents, inventory = {}, {}
    for entry in cohort:
        identity = entry["ndl_id"]
        doc, _ = bound_document(root, entry, offline=offline)
        documents[identity] = doc
        inventory[identity] = {"publication": entry["house"], "record": entry["record"],
                               "reviewed_sections": spans_for(doc, entry, specs[identity], phases)}
    items, calendars = replay_items(root, documents, inventory, spec, phases, offline=offline)
    for item in items:
        results = []
        for day in spec["checkpoints"]:
            if not spec["from"] <= day <= spec["through"]:
                raise ValueError("A checkpoint is beyond the reviewed inventory")
            text = text_as_of(item, day)
            if text is None:
                state = ("before-tracked-lineage" if day < item["baseline"]["window"]["earliest"]
                         else "inside-statutory-window")
            else:
                state = "replayed-from-reviewed-publications"
            results.append({"day": day, "status": state, "text": text})
        item["checkpoints"] = results
    return {"law": LAW, "cohort_from": spec["from"], "cohort_through": spec["through"],
            "expected_publications": [entry["ndl_id"] for entry in cohort], "reviewed_publications": inventory,
            "commencement_sources": calendars, "items": items, "global_reviews": spec["global_reviews"],
            "counts": {"reviewed_publications": len(inventory),
                       "reviewed_sections": sum(len(row["reviewed_sections"]) for row in inventory.values()),
                       "replayed_item_changes": sum(len(item["changes"]) for item in items),
                       "reconstructed_checkpoints": sum(r["text"] is not None for item in items for r in item["checkpoints"])},
            "unverified_commencement": [key for key, calendar in calendars.items()
                                       if calendar["general"]["earliest"] != calendar["general"]["latest"]],
            "unverified": ["independent-contemporaneous-consolidated-edition", "setting-order-manuscript-text",
                           "all-other-paragraphs-and-items-of-article-two", "legal-applicability-to-individual-cases",
                           "complete-citation-date-text"]}


def generate(report):
    bindings, statements = {}, []

    def cert(binding, proposition):
        name = sha256(json_bytes(binding)).hexdigest()
        if name in bindings:
            raise ValueError("Duplicate facility-text certificate")
        bindings[name] = binding
        statements.append(f"theorem cert_{name} :\n  {proposition} := rfl\n#print axioms cert_{name}")

    def interval(window):
        return f"⟨{date_key(window['earliest'])}, {date_key(window['latest'])}⟩"

    def review(change):
        e, w = change["edit"], change["window"]
        operation = " ".join(lean_string(e[key]) for key in ("left", "old", "new", "right"))
        return (f"⟨{lean_string(change['id'])}, ⟨[], []⟩, "
                f"some ⟨{date_key(w['earliest'])}, {date_key(w['latest'])}, .substitute {operation}⟩⟩")

    expected = lean_list(sorted(report["expected_publications"]), lean_string)
    actual = lean_list(sorted(report["reviewed_publications"]), lean_string)
    cert({"kind": "reviewed-enactment-inventory", "sources": report["expected_publications"]},
         f"{actual} = {expected}")
    for _, calendar in sorted(report["commencement_sources"].items()):
        if "corroborated_general" not in calendar:
            continue
        refined = calendar["corroborated_general"]
        comparison = refined["comparison"]
        day = date_key(comparison["day"])
        promulgated = date_key(refined["order"]["issued"])
        checked = f"corroboratedDate {interval(refined['statutory_window'])} {promulgated} {day}"
        if "companion_day" in comparison:
            checked = f"(if {day} = {date_key(comparison['companion_day'])} then {checked} else none)"
        cert({"kind": "corroborating-commencement-within-statutory-window",
              "order": refined["order"], "comparison": comparison, "source": calendar["source"]},
             f"{checked} = some {interval(refined['window'])}")
    reviewed_scope = digest(report["reviewed_publications"])
    reviewed_dates = digest(report["commencement_sources"])
    for item in report["items"]:
        initial = item["baseline"]
        changes = lean_list(item["changes"], review)
        hashes = {row["id"]: row["source"]["sha256"] for row in item["changes"]}
        for result in item["checkpoints"]:
            expected_text = f"some (some {lean_string(result['text'])})" if result["text"] is not None else "none"
            cert({"kind": result["status"], "day": result["day"], "coordinate": item["coordinate"], "changes": hashes,
                  "baseline_source": item["baseline_source"], "checkpoint_origin": initial["items_through_target"][-1],
                  "source_scope_sha256": reviewed_scope, "commencement_sources_sha256": reviewed_dates},
                 f"scopedText {date_key(result['day'])} {interval(initial['window'])} {lean_string(initial['text'])}"
                 f" {changes} = {expected_text}")
    header = ("import JPVerify.FacilityText\nimport JPVerify.LinkedCommencement\n"
              "open JPVerify.FacilityText JPVerify.LinkedCommencement\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "phases", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    payloads = {name: getattr(args, name).read_bytes() for name in ("historical", "phases", "review")}
    report = evaluate(args.data, *(json.loads(payload) for payload in payloads.values()), offline=args.offline)
    report["inputs"] = {name: sha256(payload).hexdigest() for name, payload in payloads.items()}
    raw, (source, bindings) = json_bytes(report), generate(report)
    kernel_paths = ("lean-toolchain", "JPVerify/FacilityText.lean", "JPVerify/ArticleTextHistory.lean",
                    "JPVerify/CommencementSchedule.lean", "JPVerify/LinkedCommencement.lean",
                    "JPVerify/EnactedCommencement.lean")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest() for path in kernel_paths}})
    outputs = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("The reconstructed facility-item evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "FacilityTextCertificates.lean"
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
