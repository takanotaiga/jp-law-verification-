"""Reconstruct the 2009 renumbering of the book-entry bond deposit provision."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import LEGAL_DATE, general_date, xml_supplements
from .article_replacement import linked_date
from .article_text_history import address, paragraph
from .cite import NUM, number
from .dated_enactment import xml_record
from .december_2014_historical_cohort import select_units
from .dependency_scope import qualified_opening
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .linked_commencement import catalogue
from .may_2015_historical_cohort import catalogue_clauses, relevant_events
from .ndl_history import announcement_date, law_number_key, lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import identity, pinned_rows
from .source import fetch, json_bytes, write_atomic


LAW = "413AC0000000075"
NUMBER = "平成13年法律第75号"
ORIGINAL = "社債等の振替に関する法律"
TITLE = "社債、株式等の振替に関する法律"
RAILWAY = "鉄道抵当法"
DAY = "2009-01-05"
FOUND = "numbered-bond-deposit-reconstructed-from-phased-renumbering"
NAMESPACE = "JPVerify.BondTransferHistoryCertificates"
REFORM = "平成14年法律第65号"
TRUST_BUSINESS = "平成16年法律第154号"
RENUMBER = "平成16年法律第88号"
COMPANY = "平成17年法律第87号"
TRUST = "平成18年法律第109号"
NOTICE = "https://www.fsa.go.jp/access/20/200811a.html"
PAIR = r"「([^「」]+)」を「([^「」]+)」に"
COMPANY_DIRECT = re.compile(
    r"第百二十九条第一項中「([^「」]+)」の下に「([^「」]+)」を加え、"
    rf"{PAIR}、{PAIR}改め、同条第三項中.+"
)
COMPANY_RELAY = re.compile(
    r"第一条のうち、社債等の振替に関する法律第百二十九条第一項の改正規定中"
    r"「([^「」]+)」に」の下に「、「([^「」]+)」を「([^「」]+)」に」を加え、"
    r"同条第三項の改正規定中.+、同条を(第[^「」]+条)とする改正規定中"
    r"「(第[^「」]+条)」を「(第[^「」]+条)」に改める。"
)
RENUMBER_DIRECT = re.compile(
    r"第百二十九条の見出しを「([^「」]+)」に改め、同条第一項中"
    rf"{PAIR}改め、「([^「」]+)」を削り、{PAIR}改め、"
    r"同条第二項中.+、同条を(第[^「」]+条)とする。"
)
ITEM_BRIDGE = re.compile(rf"第二百七十八条第一項中{PAIR}改める。")


def literal_edit(old, new, count=1):
    return {"old": old, "new": new, "count": count}


def rewrite(text, edits):
    for edit in edits:
        if not edit["old"] or edit["count"] <= 0 or text.count(edit["old"]) != edit["count"]:
            raise ValueError(f"Unexpected number of amendment operands: {edit['old']}")
        text = text.replace(edit["old"], edit["new"])
    return text


def clause_region(document, spec, title, ordinal, number_=None):
    rows, boundary = pinned_rows(document, spec)
    opening = rows[0]
    if number_:
        actual = qualified_opening(opening, title, number_)
    else:
        lead = re.fullmatch(rf"第({NUM})条　{re.escape(title)}の一部を次のように改正する。", opening["text"])
        actual = int(number(lead[1])) if lead else None
    if actual != ordinal or len(rows) == 1:
        raise ValueError("An amendment region names a different statute or coordinate")
    return {"opening": opening, "boundary": boundary, "rows": len(rows), "sha256": spec["sha256"]}, rows[1:]


def select_anchor(rows, key):
    row, = [v for v in rows if v["anchor"] == key]
    return row


def parsed_address(label):
    result = address(label)
    if len(result) != 1:
        raise ValueError("Expected a main article number without a suffix")
    return result[0]


def archived(root, authority, destination, window, *, offline):
    records = []
    for raw, source in captures(root, statute_path(LAW), window, offline=offline):
        projection = project(raw, authority, (str(destination), "1", ""))
        unit, = archive_article(projection, str(destination))
        if unit["address"] != ["1"]:
            raise ValueError("Legacy display is not the first paragraph of the requested article")
        day = capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat()
        records.append({"source": source, "day": day, "unit": unit, "latest_amendment": projection["latest_amendment"],
                        "pending": projection["printed_uncommenced"]})
    return records


def main_notice(root, spec, parent, *, offline):
    path = root / "fsa" / (sha256(NOTICE.encode()).hexdigest() + ".html")
    phrase = re.compile(
        rf"株券電子化制度を規定した「{re.escape(parent['title'])}」（([^（）]+)）の施行期日を、"
        rf"({LEGAL_DATE})とする政令（([^（）]+)）が({NUM})月({NUM})日に公布されました。"
    )

    def read(candidate):
        raw = candidate.read_bytes()
        if sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("The regulator's published notice differs from its pinned bytes")
        paragraphs = [unescape(text) for text in re.findall(r"<p[^>]*>([^<>]*)</p>", raw.decode("utf-8"))]
        (statement, parsed), = [(text, m) for text in paragraphs if (m := phrase.fullmatch(text))]
        order = catalogue(root, spec["order"], offline=offline)
        day = announcement_date(parsed[2])
        published = order["promulgated"]
        if (law_number_key(parsed[1]) != RENUMBER or law_number_key(parsed[3]) != spec["order"]["law_number"]
                or order["title"] != parent["title"] + "の施行期日を定める政令" or not day
                or not published.endswith(f"-{int(number(parsed[4])):02}-{int(number(parsed[5])):02}")):
            raise ValueError("The regulator's text and setting-order catalogue disagree")
        return {"date": day, "url": NOTICE + "#toku01", "sha256": spec["sha256"], "statement": statement,
                "order": {"ndl_id": order["ndl_id"], "title": order["title"], "published": published,
                          "sources": order["sources"]}}

    if not path.exists():
        if offline:
            raise ValueError("The pinned FSA commencement notice is absent")
        fetch(NOTICE, path, read)
    return read(path)


def implementing_dates(root, spec, *, offline):
    raw, source = xml_record(root, spec, offline=offline)
    sections = xml_supplements(raw)
    dates = {}
    for key, command, open_text in (
            ("company", "平成18年政令第174号", "この政令は、会社法の施行の日"),
            ("late_trust", "平成22年政令第4号", "この政令は、信託法の施行に伴う関係法律の整備等に関する法律附則第三号に掲げる規定の施行の日")):
        section = sections[command]
        sentence, = section["opening_sentences"]
        parsed = re.fullmatch(rf"{re.escape(open_text)}（({LEGAL_DATE})）から施行する。", sentence["text"])
        day = announcement_date(parsed[1]) if parsed else None
        if not day or not section["dated_label"] <= day <= source["date"]:
            raise ValueError("An implementing order fails to attest the dates in its commencement provision")
        dates[key] = {"date": day, "source": source, "clause": section}
    return dates

PROTECTED = re.compile(r"第(?:百二十九条|三百条|二百七十八条)(?!の)")
TRUST_DIRECT = re.compile(
    rf"第百二十九条第一項及び第三項、.+の規定中{PAIR}改める。"
)
EXPECTED_NONOPERATIVE = {
    "reform-supplement", "post-direct", "post-reform", "post-renumber", "bank-direct", "markets-direct",
    "markets-reform", "markets-renumber", "markets-post", "crime-renumber", "commerce-direct", "later-direct",
}


def review_publications(root, specs, events, *, offline):
    all_reviews, operations, docs, evidence = {}, {}, {}, {}
    for name, spec in specs.items():
        doc, source, record = identity(root, name, spec["house"], offline)
        if name in events and record["ndl_id"] != events[name]["related_ndl_id"]:
            raise ValueError("A publication differs from the target's amendment catalogue")
        docs[name] = doc
        evidence[name] = {**source, "ndl_id": record["ndl_id"], "published": record["promulgated"], "title": record["title"]}
        all_reviews[name] = {}
        for label, block in spec["blocks"].items():
            region, rows = clause_region(doc, block, block["title"], block["ordinal"], block["number"])
            risk = [row for row in rows if PROTECTED.search(row["text"])]
            if [[row["anchor"], row["paragraph"]] for row in risk] != block["sensitive_rows"]:
                raise ValueError(f"Unreviewed references to protected legal numbers in {label}")
            chosen = [select_anchor(rows, anchor) for anchor in block["operations"]]
            if label in EXPECTED_NONOPERATIVE and (
                    risk or any(re.match(r"^(?:本則|この法律|第[一二三四五六七八九十]+章)(?:を|中)", row["text"])
                                for row in rows)):
                raise ValueError(f"The reviewed disjoint region can change the protected article: {label}")
            all_reviews[name][label] = {**region, "target": block["title"], "ordinal": block["ordinal"],
                                        "protected_mentions": risk, "selected_directives": chosen}
            operations[label] = chosen
    return all_reviews, operations, docs, evidence


def scheduled_days(root, specs, docs, evidence, *, offline):
    implementing = implementing_dates(root, specs["implementing_order"], offline=offline)
    trust = linked_date(root, specs["trust_date"], offline=offline)
    company_calendar = [paragraph(docs[COMPANY], a) for a in ("DA19686", "DA19687", "DA19688", "DA19689")]
    trust_calendar = [paragraph(docs[TRUST], a) for a in ("DA01613", "DA01614", "DA01615", "DA01616")]
    main_calendar = paragraph(docs[RENUMBER], "DA01749")
    override = [paragraph(docs[COMPANY], a) for a in ("CA14072", "CA14073")]
    main = main_notice(root, specs["main_notice"], evidence[RENUMBER], offline=offline)

    if (not company_calendar[0]["text"].startswith("この法律は、会社法の施行の日から施行する。ただし、")
            or company_calendar[1]["text"] != "一　第二百四十二条の規定　この法律の公布の日"
            or any("第二百三十五条" in row["text"] for row in company_calendar[1:])
            or not trust_calendar[0]["text"].startswith("この法律は、新信託法の施行の日から施行する。ただし、")
            or any("第六十条" in row["text"] or "第七十条" in row["text"] for row in trust_calendar[1:])
            or trust_calendar[3]["text"] != "三　第六十一条の規定　公布の日から起算して五年を超えない範囲内において政令で定める日"
            or not main_calendar["text"].startswith("第一条　この法律は、公布の日から起算して五年を超えない範囲内において政令で定める日")
            or [row["text"] for row in override] != ["附則第一条ただし書を次のように改める。",
                "ただし、附則第三十四条第七項から第十六項までの規定は、会社法（平成十七年法律第八十六号）の施行の日から施行する。"]):
        raise ValueError("The publication clauses do not separate the main, indirect and delayed amendments")

    for key, order_key, title in (
            ("company", "company_order", "会社法の施行期日を定める政令"),
            ("late_trust", "delayed_order", evidence[TRUST]["title"] + "の一部の施行期日を定める政令")):
        order = catalogue(root, specs[order_key], offline=offline)
        if order["title"] != title or order["promulgated"] > implementing[key]["date"]:
            raise ValueError("The setting order does not identify the linked effective date")
        implementing[key]["setting_order"] = {"id": order["ndl_id"], "title": title,
                                               "published": order["promulgated"], "sources": order["sources"]}
    main_range = general_date(main_calendar["text"].removeprefix("第一条　"), evidence[RENUMBER]["published"])
    phase_text = trust_calendar[3]["text"].removeprefix("三　第六十一条の規定　")
    late_range = general_date(f"この法律は、{phase_text}から施行する。", evidence[TRUST]["published"])
    for witness, bounds in ((main, main_range), (implementing["late_trust"], late_range)):
        if not bounds or not bounds["earliest"] <= witness["date"] <= bounds["latest"]:
            raise ValueError("An established effective date exceeds its enacted statutory deadline")
        witness["statutory_bound"] = bounds
    return {**implementing, "trust": trust, "renumber": main, "company_rules": company_calendar,
            "trust_rules": trust_calendar, "renumber_rule": main_calendar, "renumber_rule_override": override,
            "relay_company_date": evidence[COMPANY]["published"], "relay_trust_date": trust["date"]}


def derive(operations):
    original, = operations["reform"]
    title, rename, parent = operations["renumber"]
    live, = operations["company-direct"]
    relay, railway_relay = operations["company-relay"]
    prior_trust, = operations["earlier-trust"]
    trust, = operations["trust-direct"]
    later, = operations["trust-delayed"]
    railway, = operations["railway-source"]

    direct = COMPANY_DIRECT.fullmatch(live["text"])
    indirect = COMPANY_RELAY.fullmatch(relay["text"])
    move = RENUMBER_DIRECT.fullmatch(parent["text"])
    old_trust = re.match(rf"第百二十九条第一項中{PAIR}改め、同条の次に次の一条を加える。$", prior_trust["text"])
    expanded = TRUST_DIRECT.fullmatch(trust["text"])
    delayed = ITEM_BRIDGE.fullmatch(later["text"])
    rail_selector = re.fullmatch(rf"第五十一条第一項中{PAIR}、{PAIR}、{PAIR}改める。", railway["text"])
    rail_change = re.fullmatch(rf"附則第四十五条及び第四十六条中{PAIR}改める。", railway_relay["text"])
    printed = re.fullmatch(r"第百二十九条　(.+)", original["text"])
    if not all((direct, indirect, move, old_trust, expanded, delayed, rail_selector, rail_change, printed)):
        raise ValueError("At least one binding source clause uses an unknown edit syntax")
    if title["text"] != "題名を次のように改める。" or rename["text"] != TITLE:
        raise ValueError("The new title is not authorized by the original amendment")
    article = parsed_address(move[7])
    final = parsed_address(indirect[6])
    range_prefix = re.match(rf"第{NUM}条", indirect[2])
    if (move[6] != indirect[1] or move[1] != "（振替債の供託）"
            or article != parsed_address(indirect[4]) or article != parsed_address(indirect[5])
            or not range_prefix or not indirect[3].startswith(range_prefix[0])
            or (indirect[2].removeprefix(range_prefix[0]), indirect[3].removeprefix(range_prefix[0])) != expanded.groups()
            or rail_selector[3] != "第百二十九条第一項" or rail_selector[4] != rail_change[1]
            or parsed_address(rail_change[2].removesuffix("第一項")) != final
            or rail_selector[1] != ORIGINAL or rail_selector[2] != TITLE or rail_selector[6] != move[6]):
        raise ValueError("The two legal numbering paths or the earlier range expansion disagree")
    return {"enacted_text": printed[1], "earlier_trust": literal_edit(*old_trust.groups()),
            "company_edits": [literal_edit(direct[1], direct[1] + direct[2]), literal_edit(direct[3], direct[4]),
                              literal_edit(direct[5], direct[6], 2)],
            "trust_edits": [literal_edit(*expanded.groups(), 2)],
            "renumber_edits": [literal_edit(move[2], move[3]), literal_edit(move[4], ""), literal_edit(move[5], move[6], 2)],
            "late_edits": [literal_edit(*delayed.groups())],
            "renumber": [129, article, final], "source_address": [51, 1], "source_numbered_citation": rail_change[2],
            "nested_range_edit": literal_edit(indirect[2], indirect[3], 2)}


def evaluate(root, ndl, legacy, recipe, *, offline):
    citation, authority = next((citation, authority) for law, authority, citation in cohort(ndl)
                               if law == LAW and citation["asof"] == DAY)
    if citation["address"] != ["278", "1", ""]:
        raise ValueError("Unexpected target for the historical railway citation")
    relevant, = [r for r in legacy["comparisons"] if r["law"] == LAW and r["citation"] == citation]
    if relevant["selected"]["before"] is not None or relevant["status"] != "one-sided":
        raise ValueError("Unexpected archive state for the newly numbered deposit clause")
    late_origin, = [row["source"] for row in relevant["observations"] if row["source"]["timestamp"] == relevant["selected"]["after"]]
    late_window = {**capture_window(DAY), "captures": [{k: late_origin[k] for k in ("timestamp", "sha256")}]}
    early, stale, middle = archived(root, {**authority, "title": ORIGINAL}, 129, recipe["older_captures"], offline=offline)
    recent, = archived(root, authority, 278, late_window, offline=offline)
    if recent["source"] != late_origin:
        raise ValueError("The newer archived projection differs from the previously bound source")

    window = {"before": {"day": early["day"], "notices": early["pending"] + stale["pending"] + middle["pending"]},
              "after": {"day": recent["day"], "notices": recent["pending"]}}
    refreshed, = lookup(root, NUMBER, offline=offline)["matches"]
    events = relevant_events(refreshed, window)
    if (refreshed["ndl_id"] != authority["ndl_id"] or events != relevant_events(authority, window)
            or events.keys() != recipe["publications"].keys() - {TRUST_BUSINESS}):
        raise ValueError("The current amendment inventory no longer matches the reviewed historical window")
    prior, = [row for row in refreshed["events"] if law_number_key(row["announcement"]) == TRUST_BUSINESS]
    if prior["promulgated"] >= early["day"] or prior not in authority["events"]:
        raise ValueError("The historical trust-business amendment is outside the starting interval")
    reviewed_events = {**events, TRUST_BUSINESS: prior}
    reviews, operations, docs, evidence = review_publications(root, recipe["publications"], reviewed_events, offline=offline)
    for law, event in reviewed_events.items():
        expected = set(catalogue_clauses(event))
        observed = {("supplement" if r["opening"]["anchor"].startswith("DA") else "main", "条", r["ordinal"])
                    for r in reviews[law].values()}
        if not expected <= observed:
            raise ValueError(f"A numbered National Diet Library amendment is unreviewed: {law}")

    dates = scheduled_days(root, recipe, docs, evidence, offline=offline)
    edits = derive(operations)
    raw, source = xml_record(root, recipe["source"], offline=offline)
    rail, = select_units(xml_article(raw, "51"), {"address": ["51", "1", ""]})
    matched = verify_source_spans(root, [citation], explicit_addresses=True)
    if (source["revision"] != citation["revision"] or source["sha256"] != citation["source_sha256"]
            or citation["path"] not in rail["sentences"] or f"{TITLE}（平成十三年法律第七十五号）{edits['source_numbered_citation']}" not in rail["text"]):
        raise ValueError("The railway amendment does not match the citation's numbered source")

    after_raw, comparison = xml_record(root, recipe["comparison"], offline=offline)
    later, = select_units(xml_article(after_raw, "278"), citation)
    facts = [early["day"], dates["company"]["date"], dates["trust"]["date"], middle["day"],
             dates["renumber"]["date"], recent["day"], dates["late_trust"]["date"], comparison["date"]]
    if facts != sorted(set(facts)) or dates["renumber"]["date"] != citation["asof"] or comparison["revision"].split("_")[0] != LAW:
        raise ValueError("The witnesses and phased changes no longer bound the day of the citation")
    if not dates["relay_company_date"] < dates["company"]["date"] or not (
            dates["relay_trust_date"] == dates["trust"]["date"] < dates["renumber"]["date"]):
        raise ValueError("The modifications to the future amendment are outside its pre-commencement interval")

    before = rewrite(edits["enacted_text"], [edits["earlier_trust"]])
    if before != early["unit"]["text"] or stale["unit"]["text"] != before or not (
            dates["company"]["date"] < stale["day"] < middle["day"]):
        raise ValueError("The original enacted text and trust-business change do not reproduce the earliest archive")
    update = rewrite(before, edits["company_edits"])
    longer = rewrite(update, edits["trust_edits"])
    overlap = edits["nested_range_edit"]
    if longer != rewrite(update, [overlap]) or longer != middle["unit"]["text"]:
        raise ValueError("The later direct and updated future expansion do not reproduce the transition witness")
    current = rewrite(longer, edits["renumber_edits"])
    if current != recent["unit"]["text"] or rewrite(current, edits["late_edits"]) != later["text"]:
        raise ValueError("The renumbered day text and delayed amendment do not reproduce both official projections")
    batches = [{"effective": dates[key]["date"], "from": a, "paragraph": 1, "to": b, "edits": edits[ops]} for key, a, b, ops in (
        ("company", 129, 129, "company_edits"), ("trust", 129, 129, "trust_edits"),
        ("renumber", 129, edits["renumber"][2], "renumber_edits"), ("late_trust", 278, 278, "late_edits"))]
    return {"law": LAW, "citation": citation, "citation_source": {"edition": source, "unit": rail, "audit": matched},
            "catalogue": {"sources": refreshed["sources"], "events": events, "earlier_trust_business_event": prior},
            "publications": evidence, "review": reviews,
            "legacy": {"earliest": early, "post-commencement-stale-text": stale, "middle": middle, "after": recent}, "timing": dates,
            "edits": edits, "history": batches, "asof": {"article": 278, "paragraph": 1, "text": current},
            "comparison": {"edition": comparison, "unit": later}, "status": FOUND, "legal_applicability": "unverified",
            "assumptions": ["the pinned official publications and archive evidence close the reviewed interval",
                            "the regulator's publication establishes the date while the setting-order Gazette image is unavailable",
                            "an already applied identical substitution requires the earlier source and exact before/after agreement",
                            "historical numbered wording does not decide transitional applicability to an individual deposit"]}


def generate(report):
    edits = report["edits"]
    witnesses = report["legacy"]
    early = witnesses["earliest"]["unit"]["text"]
    middle = witnesses["middle"]["unit"]["text"]
    archived = witnesses["after"]["unit"]["text"]
    late = report["comparison"]
    stale = witnesses["post-commencement-stale-text"]
    citation_day = date.fromisoformat(report["citation"]["asof"])
    day = date_key(citation_day.isoformat())
    previous_day = date_key((citation_day - timedelta(days=1)).isoformat())

    def chars(text):
        return f"{lean_string(text)}.toList"

    def unit(article, paragraph, text):
        return f"(⟨{article}, {paragraph}, {chars(text)}⟩ : Paragraph)"

    def edit(row):
        return f"⟨{chars(row['old'])}, {chars(row['new'])}, {row['count']}⟩"

    def batch(row):
        return (f"⟨{date_key(row['effective'])}, {row['from']}, {row['paragraph']}, {row['to']}, "
                f"{lean_list(row['edits'], edit)}⟩")

    first_number, intermediate_number, final_number = edits["renumber"]
    history = lean_list(report["history"], batch)
    first = unit(first_number, 1, early)
    same_old = unit(first_number, 1, middle)
    newer = unit(final_number, 1, archived)
    current = report["asof"]
    claimed = unit(current["article"], current["paragraph"], current["text"])
    late_number = int(late["unit"]["address"][0])
    timing = report["timing"]
    as_of = f"replayThrough {day} {first} history"
    trust = edits["trust_edits"][0]
    relay = edits["nested_range_edit"]
    source = edits["source_numbered_citation"]
    target = report["citation"]["address"]
    terms = {
        "official-source-and-early-archive":
            f"Substitution.apply ({edit(edits['earlier_trust'])}) {chars(edits['enacted_text'])} = some {chars(early)}",
        "range-overlap-attested-by-both-publications":
            f"(let state := replayThrough {date_key(timing['company']['date'])} {first} history;\n"
            f"    (state.bind (fun p => ({edit(trust)} : Substitution).apply p.text),\n"
            f"      state.bind (fun p => ({edit(relay)} : Substitution).apply p.text))) =\n"
            f"    (some {chars(middle)}, some {chars(middle)})",
        "before-renumbering-and-day-of-citation":
            f"(replayThrough {previous_day} {first} history, {as_of}) = (some {same_old}, some {claimed})",
        "citation-day-and-post-commencement-archive":
            f"(replayThrough {date_key(witnesses['after']['day'])} {first} history, {as_of}) = "
            f"(some {newer}, some {newer})",
        "later-xml-accounts-for-the-delayed-change":
            f"({as_of}, replayThrough {date_key(late['edition']['date'])} {first} history) = "
            f"(some {newer}, some {unit(final_number, late_number, late['unit']['text'])})",
        "stale-display-is-earlier-text":
            f"({chars(stale['unit']['text'])} == {chars(early)}, "
            f"replayThrough {date_key(stale['day'])} {first} history == "
            f"some {unit(first_number, 1, stale['unit']['text'])}) = (true, false)",
        "numbered-railway-citation-matches-renumbering":
            f"({first_number}, {intermediate_number}, {final_number}, {int(target[0])}, {int(target[1])}, {lean_string(source)})"
            " = (129, 300, 278, 278, 1, \"第二百七十八条第一項\")",
    }
    header = f"""import JPVerify.NumberedTextReplay

namespace {NAMESPACE}
open NumberedTextReplay
set_option maxRecDepth 32768
set_option maxHeartbeats 0

private def history : List Amendment := {history}
"""
    statements, bindings = [], {}
    digest = sha256(json_bytes(report)).hexdigest()
    for kind, proposition in terms.items():
        binding = {"kind": kind, "law": LAW, "citation": report["citation"], "report_sha256": digest}
        name = sha256(json_bytes(binding)).hexdigest()
        bindings[name] = binding
        statements.append(f"theorem cert_{name} :\n  {proposition} := rfl\n#print axioms cert_{name}")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=Path("data"), type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    for option in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in inputs.items()}
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "kernel_inputs": {
                               name: sha256(Path(name).read_bytes()).hexdigest()
                               for name in ("lean-toolchain", "JPVerify/NumberedTextReplay.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != expected for path, expected in artifacts):
        raise ValueError("Bond transfer history artifacts differ from the source replay")
    with TemporaryDirectory() as tmp:
        proof = Path(tmp) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, timeout=160, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, data in artifacts:
            write_atomic(path, data)
    print(report["status"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
