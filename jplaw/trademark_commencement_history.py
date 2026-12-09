"""Recover Trademark Act Article 29 while separating the traced TPP commencement phases."""
import argparse
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import xml_supplements
from .article_text_history import ARTICLE, address, paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .dependency_scope import replacement_pairs, textual_edits
from .early_commencement import LIST_INTRO, NUMBER, day_window, selector_membership
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import display_parts, project, statute_path
from .ndl_history import law_number_key, lookup
from .penal_article_two_history import numbered_clause
from .penal_provision_history import direct_residue
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import ORDINAL, day_status, event_clauses, identity, interval, pinned_rows
from .source import json_bytes, write_atomic
from .treaty_commencement import cache_source, written_date, MONTHS


NAMESPACE = "JPVerify.TrademarkCommencementHistoryCertificates"
RECOVERED = "whole-article-stable-under-reviewed-phased-commencement"
LAW = "334AC0000000127"
TITLE = "商標法"
LAW_NUMBER = "昭和34年法律第127号"
TPP_ACT = "平成28年法律第108号"
PRIVACY = "平成28年法律第51号"
ADAPTATION = "平成30年法律第70号"
TPP = "環太平洋パートナーシップ協定"
CPTPP = "環太平洋パートナーシップに関する包括的及び先進的な協定"
TARGET = (29,)
EARLY_PROVISION = (26, 3, 1)
LATE_PROVISIONS = [(38, 4, 0), (50, 1, 0), (70, 1, 0)]
PRIVACY_PROVISION = (72, 4, 0)
CUSTOMS = "https://www.customs.go.jp/kyotsu/kokusai/news/TPP_Siryou.pdf"
DEPOSITARY = ("https://www.mfat.govt.nz/en/trade/free-trade-agreements/"
             "free-trade-agreements-in-force/cptpp/cptpp-overview")
OFFICIAL_SCOPE = re.compile(rf"第三条中商標法({ARTICLE.pattern})(第{NUM}項)(第{NUM}号)の改正規定及び第十条の規定")
ORDINAL_COLUMN = re.compile(rf"^({NUM})　(.+)　([^　]+)$")


def extract_captures(root, authority, bracket, *, offline):
    records = {rec["source"]["timestamp"]: rec for rec in bracket["observations"]
               if rec["source"]["timestamp"] in bracket["selected"].values()}
    if bracket["status"] != "bracketing-displays-agree" or len(records) != 2:
        raise ValueError("Trademark citation does not have a complete archive bracket")
    window = {**capture_window(bracket["citation"]["asof"]), "captures": [
        {"timestamp": stamp, "sha256": row["source"]["sha256"]} for stamp, row in records.items()
    ]}
    views = {}
    for raw, source in captures(root, statute_path(LAW), window, offline=offline):
        stamp = source["timestamp"]
        record = records[stamp]
        date = capture_time(stamp).astimezone(JAPAN).date().isoformat()
        result = project(raw, authority, ["29", "", ""])
        if (source != record["source"] or date != record["day_jst"] or result != record["projection"] or
                result["status"] != "observed" or [n["law_number"] for n in result["printed_uncommenced"]] != [PRIVACY]):
            raise ValueError("Archive display or deferred-amendment notice differs from the pinned input")
        article, = display_parts(result)
        if article[0] != ("item", "第二十九条"):
            raise ValueError("The selected archive does not contain a whole one-paragraph article")
        views[stamp] = {"source": source, "date": date, "anchor": result["article_anchor"], "article": article[1],
                        "printed_uncommenced": result["printed_uncommenced"],
                        "early_target": archived_unit(raw, authority, EARLY_PROVISION),
                        "predecessor_38": archived_unit(raw, authority, (38, 4, 0))}
    return [views[bracket["selected"][side]] for side in ("before", "after")]


def archived_unit(raw, authority, coordinate):
    a, p, i = coordinate
    value = project(raw, authority, [str(a), str(p), str(i) if i else ""])
    if value["status"] != "observed":
        raise ValueError(f"Archive lacks a required before-state provision: {coordinate}")
    parts = display_parts(value)
    if len(parts) != 1:
        raise ValueError("A textual replacement requires a single archived content unit")
    _, text = parts[0]
    unit, = value["units"]
    anchor, = unit["anchors"]
    return {"coordinate": coordinate, "original_text": text, "text": text.replace("\r", "").replace("\n", ""),
            "anchor": anchor}


def load_edition(root, spec, *, offline):
    xml, source = xml_record(root, spec, offline=offline)
    if source["revision"].split("_")[0] != LAW or law_number_key(source["law_number"]) != LAW_NUMBER:
        raise ValueError("The e-Gov comparator is another statutory instrument")
    _, nodes, sentences = independent(xml)
    return source, nodes, sentences, xml_supplements(xml)


def unit(edition, coord, *, whole_article=False):
    _, nodes, sentences, _ = edition
    a, p, item = coord
    article, = [path for path, node in nodes.items() if "/MainProvision[1]/" in path
                and node == ("Article", str(a), 0, 0, 0)]
    base = article + f"/Paragraph[{p}]"
    if nodes.get(base, ())[:2] != ("Paragraph", str(p)):
        raise ValueError(f"Comparator lacks the expected paragraph at Article {a}({p})")
    if item:
        base += f"/Item[{item}]"
        if nodes.get(base, ())[:2] != ("Item", str(item)):
            raise ValueError("Comparator lacks the exact numbered item")
    parts = [{"path": path, "text": value} for path, value in sentences.items()
             if path.startswith(base + ("/ItemSentence[" if item else "/ParagraphSentence["))]
    if not parts:
        raise ValueError("Comparator provision contains no independently parsed sentences")
    if whole_article and {row["path"] for row in parts} != {path for path in sentences if path.startswith(article + "/")}:
        raise ValueError("Comparator contains additional text outside the selected article paragraph")
    return {"coordinate": coord, "path": base, "sentences": parts, "text": "".join(v["text"] for v in parts)}


def supplement_first(edition, law):
    _, _, sentences, supplements = edition
    source = supplements[law]
    prefix = source["path"] + "/Article[1]/Paragraph[1]/"
    return source, {path.removeprefix(prefix): text for path, text in sentences.items() if path.startswith(prefix)}


def enacted_schedule(document, spec, day, earlier):
    rows, boundary = pinned_rows(document, spec)
    if len(rows) != 4:
        raise ValueError("Expected the original three exceptions to the general TPP initialization")
    main, sep, intro = NUMBER.sub("", rows[0]["text"], count=1).partition("ただし、")
    expr = (
        f"この法律は、{TPP}が日本国について効力を生ずる日"
        "（第三号において「発効日」という。）から施行する。"
    )
    if not sep or main != expr or not LIST_INTRO.fullmatch(intro):
        raise ValueError("The observed effective-date syntax is not the enacted TPP schedule")
    supplement, xml = supplement_first(earlier, TPP_ACT)
    if [item["text"] for item in supplement["opening_sentences"]] != [main, sep + intro]:
        raise ValueError("Early comparator does not reproduce the original general commencement clause")
    cases = []
    for ordinal, row in enumerate(rows[1:], 1):
        match = ORDINAL_COLUMN.fullmatch(row["text"])
        if not match or int(number(match[1])) != ordinal:
            raise ValueError("Nonconsecutive original phase selectors")
        case = {"ordinal": ordinal, "selector": match[2], "term": match[3], "source": row}
        if ordinal < 3:
            paths = [f"Item[{ordinal}]/ItemSentence[1]/Column[{i}]/Sentence[1]" for i in (1, 2)]
            if [xml[p] for p in paths] != [match[2], match[3]]:
                raise ValueError("The House exception differs from the independently read early comparator")
            case["comparison_paths"] = [supplement["path"] + "/Article[1]/Paragraph[1]/" + p for p in paths]
        cases.append(case)
    early = OFFICIAL_SCOPE.fullmatch(cases[1]["selector"])
    if not early or cases[0]["selector"] != "附則第九条の規定" or not (
        cases[2]["selector"].startswith("第四条中関税暫定措置法") and cases[2]["term"] == "発効日の前日"
    ):
        raise ValueError("The projected early provision is not isolated from the other two exceptions")
    coordinates = (*address(early[1]), *(int(number(re.search(NUM, v)[0])) for v in early.groups()[1:]))
    if coordinates != EARLY_PROVISION:
        raise ValueError("The second exception targets another Trademark Act provision")
    bound = interval(day_window(f"この法律は、{cases[1]['term']}から施行する。", day)[0])
    if not bound:
        raise ValueError("Could not parse the early implementation deadline")
    return {"source": rows, "boundary": boundary, "general": main, "exceptions": cases,
            "early_operation": coordinates, "early_window": bound, "comparison_supplement": supplement}


def adaptation(document, spec, original, amended_edition, record):
    rows, boundary = pinned_rows(document, spec["region"])
    clause = paragraph(document, spec["directive"])
    i = rows.index(clause)
    direct = re.fullmatch(r"附則第一条中「([^」]+)」を「([^」]+)」に改め、同条に次の二号を加える。", clause["text"])
    start = rows[0]["text"]
    law_name = f"{TPP}の締結に伴う関係法律の整備に関する法律"
    opening = re.fullmatch(rf"{law_name}（([^）]+)）の一部を次のように改正する。", start)
    if not opening or law_number_key(opening[1]) != TPP_ACT or not direct or direct.groups() != (TPP, CPTPP):
        raise ValueError("The successor act does not authorize the observed treaty identity substitution")
    added = rows[i + 1:i + 3]
    for ordinal, row in enumerate(added, 4):
        item = ORDINAL_COLUMN.fullmatch(row["text"])
        if (not item or int(number(item[1])) != ordinal or (TPP + "が日本国について効力を生ずる日") not in item[3]
                or "商標法" in item[2]):
            raise ValueError("The added original-TPP clauses are not isolated from the trademark branch")
    if any(re.match(r"^(?:この法律|本則|全部|各条|第三条|商標法)", part["text"]) for part in rows[1:]):
        raise ValueError("The adaptation could independently change the original trademark amending article")
    schedule, stopping = pinned_rows(document, spec["schedule"])
    if NUMBER.sub("", schedule[0]["text"], count=1) != "この法律は、公布の日から施行する。ただし、次の各号に掲げる規定は、当該各号に定める日から施行する。":
        raise ValueError("The adaptation does not have the reviewed promulgation-date rule")
    if len(schedule) != 3 or not schedule[1]["text"].startswith("一　次条及び附則第三条の規定　") or not (
            schedule[2]["text"].startswith("二　附則第四条及び第五条の規定　")):
        raise ValueError("An adaptation exception may select the main text's change to the treaty condition")
    updated, edits = textual_edits(original["general"], [direct.groups()])
    supplement, xml = supplement_first(amended_edition, TPP_ACT)
    if xml["ParagraphSentence[1]/Sentence[1]"] != updated:
        raise ValueError("Replayed CPTPP substitution disagrees with the final e-Gov supplement")
    for i, key in enumerate(("selector", "term"), 1):
        if xml[f"Item[2]/ItemSentence[1]/Column[{i}]/Sentence[1]"] != original["exceptions"][1][key]:
            raise ValueError("The later edition changed the early Trademark Act exception")
    return {"directive": clause, "opening": rows[0], "boundary": boundary,
            "added_non_trademark_exceptions": added, "general": updated, "edits": edits,
            "date": record["promulgated"], "schedule": schedule, "schedule_boundary": stopping,
            "comparison": supplement["opening_sentences"][0]}


def treaty_date(spec, root, *, offline):
    def customs(path):
        if sha256(path.read_bytes()).hexdigest() != spec["customs_sha256"]:
            raise ValueError("Japan Customs CPTPP PDF hash differs")
        try:
            raw = run(["pdftotext", "-layout", "-f", "2", "-l", "3", "-enc", "UTF-8", str(path), "-"],
                      capture_output=True, check=True, timeout=30).stdout.decode("utf-8")
        except FileNotFoundError as exc:
            raise ValueError("The CPTPP authority check requires Poppler pdftotext") from exc
        date_match, = re.finditer(r"^\s*TPPは、(\d{4})年(\d{1,2})月(\d{1,2})日に発効\s*$", raw, re.M)
        if CPTPP not in raw or "日本 ７(月６日" not in raw or "CPTPP協定第３条" not in raw:
            raise ValueError("Customs PDF does not identify Japan among the initial CPTPP signatories")
        y, m, d = map(int, date_match.groups())
        return f"{y:04d}-{m:02d}-{d:02d}", date_match[0].strip()

    def depositary(path):
        paragraphs = [unescape(value) for value in re.findall(r"<p[^>]*>([^<>]*)</p>", path.read_text(encoding="utf-8"))]
        direct, = [p for p in paragraphs if re.fullmatch(
            r"The CPTPP was signed by Trade Ministers on .+, in Chile, and entered into force on [0-9]+ [A-Za-z]+ [0-9]{4}\.", p)]
        dated = direct[direct.index("entered into force on ") + len("entered into force on "):].removesuffix(".")
        return written_date(dated, MONTHS), direct

    path, (day, line) = cache_source(root, CUSTOMS, ".pdf", customs, offline=offline)
    web, (second, other) = cache_source(root, DEPOSITARY, ".html", depositary, offline=offline)
    if day != second:
        raise ValueError("Japan Customs and the depositary disagree on the CPTPP entry date")
    return {"date": day, "customs": {"url": CUSTOMS, "archive": str(path.relative_to(root)), "excerpt": line,
                                    "sha256": spec["customs_sha256"], "pages": [2, 3]},
            "depositary": {"url": DEPOSITARY, "archive": str(web.relative_to(root)), "excerpt": other,
                          "projection_sha256": sha256(other.encode()).hexdigest()}}


def order_catalogue(root, spec, title, observed_date, *, offline):
    record, = lookup(root, spec["number"], offline=offline)["matches"]
    if (record["ndl_id"] != spec["ndl_id"] or record["title"] != title or
            not record["promulgated"] or record["promulgated"] > observed_date):
        raise ValueError("The indexed setting order differs from its corroborated commencement source")
    return {"number": spec["number"], "id": record["ndl_id"], "title": record["title"],
            "promulgated": record["promulgated"], "sources": record["sources"]}


def verify_change(before, after, operands, instruction):
    replayed, edits = textual_edits(before["text"], operands)
    if replayed != after["text"]:
        raise ValueError(f"Replayed amendment differs from the later e-Gov provision at {after['coordinate']}")
    return {"instruction": instruction, "before": before, "after": after, "edits": edits}


def early_change(first, original, early):
    matched = re.fullmatch(
        r"第二十六条第三項第一号中「([^」]+)」の下に「([^」]+)」を加え、「([^」]+)」を「([^」]+)」に改める。",
        first["text"],
    )
    if not matched:
        raise ValueError("The early amendment does not bind the selected paragraph and item")
    kept, appended, a, b = matched.groups()
    return verify_change(original, early, [(kept, kept + appended), (a, b)], first)


def later_changes(rows, earlier, later):
    renumber, inserted, delete, append = rows
    substituted = renumber["text"].removeprefix("第三十八条第四項中")
    terms, remainder = replacement_pairs(substituted)
    if (substituted == renumber["text"] or remainder != "改め、同項を同条第五項とし、同条第三項の次に次の一項を加える。"):
        raise ValueError("Article 38 renumbering or insertion command differs")
    old = unit(earlier, (38, 4, 0))
    changed = verify_change(old, unit(later, (38, 5, 0)), terms, renumber)
    body = NUMBER.sub("", inserted["text"], count=1)
    if not inserted["text"].startswith("４　") or body != unit(later, (38, 4, 0))["text"]:
        raise ValueError("The inserted fourth paragraph does not match the enacted full paragraph")
    old_delete = re.fullmatch(r"第五十条第一項中「([^」]+)」を削る。", delete["text"])
    new_append = re.fullmatch(r"第七十条第一項中「([^」]+)」の下に「([^」]+)」を加える。", append["text"])
    if not old_delete or not new_append:
        raise ValueError("A general-commencement operation has an unsupported deletion or insertion")
    old_reference, added = new_append.groups()
    return {"renumbered_paragraph": changed, "inserted_paragraph": {"source": inserted, "text": body,
                    "later": unit(later, (38, 4, 0))},
            "other": [verify_change(unit(earlier, (50, 1, 0)), unit(later, (50, 1, 0)),
                                    [(old_delete[1], "")], delete),
                      verify_change(unit(earlier, (70, 1, 0)), unit(later, (70, 1, 0)),
                                    [(old_reference, old_reference + added)], append)]}


def privacy(root, authority, spec, earlier, privacy_edition, *, offline):
    document, publication, record = identity(root, PRIVACY, spec["house"], offline)
    event, coordinates = event_clauses(authority, {"ndl_id": record["ndl_id"]})
    rows, boundary = pinned_rows(document, spec["region"])
    operation = re.fullmatch(rf"第({NUM})条　次に掲げる法律の規定中「([^」]+)」を「([^」]+)」に改める。", rows[0]["text"])
    if not operation or coordinates != [("supplement", "条", int(number(operation[1])))]:
        raise ValueError("The law list cannot be identified as the indexed privacy amendment")
    identified = []
    for ordinal, row in enumerate(rows[1:], 1):
        candidate = ORDINAL.fullmatch(row["text"])
        if not candidate or int(number(candidate[1])) != ordinal:
            raise ValueError("The privacy law list is incomplete or misnumbered")
        match = re.fullmatch(r"商標法（([^）]+)）(第七十二条第四項)", candidate[2])
        if match and law_number_key(match[1]) == LAW_NUMBER:
            identified.append(row)
        elif candidate[2].startswith(TITLE):
            raise ValueError("A competing Trademark Act selector appears in the list")
    chosen, = identified
    scope = direct_residue([{**chosen, "text": "第七十二条第四項"}], target=TARGET)
    schedule, stopping = pinned_rows(document, spec["schedule"])
    line, = schedule
    general, sep, proviso = NUMBER.sub("", line["text"], count=1).partition("ただし、")
    selector, end, term = proviso.partition("は、")
    if (not sep or not end or term != "公布の日から施行する。" or
            selector_membership(selector, coordinates[0], continuing_numbers=True) is not False):
        raise ValueError("The day-of-publication exception may reach the deferred trademark amendment")
    late = privacy_edition[0]["date"]
    window = interval(day_window(general, record["promulgated"])[0])
    supplement, _ = supplement_first(privacy_edition, PRIVACY)
    if (not window or not window[0] <= late <= window[1] or PRIVACY in earlier[3] or
            [r["text"] for r in supplement["opening_sentences"]] != [general, sep + proviso] or
            law_number_key(privacy_edition[0]["amendment"]) != PRIVACY):
        raise ValueError("The identified privacy commencement conflicts with the original clause or comparators")
    changed = verify_change(unit(earlier, PRIVACY_PROVISION), unit(privacy_edition, PRIVACY_PROVISION),
                            [operation.groups()[1:]], rows[0])
    return {"publication": publication, "ndl_event": event, "clause": coordinates[0], "directive": rows[0],
            "chosen_law": chosen, "source_boundary": boundary, **scope, "date": late,
            "schedule": line, "schedule_boundary": stopping, "exception_selector": selector,
            "delegated_window": window, "comparison_supplement": supplement, "change": changed,
            "setting_order_catalogue": order_catalogue(root, spec["order"],
                record["title"] + "の施行期日を定める政令", late, offline=offline)}


def evaluate(root, ndl, legacy, spec, *, offline):
    row, = [r for r in legacy["comparisons"] if r["law"] == LAW and r["citation"]["address"] == ["29", "", ""]]
    cite = row["citation"]
    authority, = [a for law, a, c in cohort(ndl) if law == LAW and c == cite]
    _, source = xml_record(root, {"revision": cite["revision"], "sha256": cite["source_sha256"]}, offline=offline)
    citation_audit = {"source": source, **verify_source_spans(root, [cite], explicit_addresses=True)}
    before, after = extract_captures(root, authority, row, offline=offline)
    days = (before["date"], cite["asof"], after["date"])
    if not days[0] < days[1] <= days[2] or before["article"] != after["article"]:
        raise ValueError("The recorded article does not match on both sides of the citation date")

    early, following, final = [load_edition(root, spec["comparisons"][k], offline=offline)
                               for k in ("early", "privacy", "cptpp")]
    early_date, privacy_date, final_date = [e[0]["date"] for e in (early, following, final)]
    if not days[1] < early_date <= days[2] < privacy_date < final_date or any(
            law_number_key(e[0]["amendment"]) != TPP_ACT for e in (early, final)):
        raise ValueError("e-Gov edition identities and dates do not match the phased audit")
    comparisons = [{"edition": e[0], "article": unit(e, (29, 1, 0), whole_article=True)}
                   for e in (early, following, final)]
    if any(c["article"]["text"] != before["article"] for c in comparisons):
        raise ValueError("An independent e-Gov comparator disagrees with the archived Trademark Act Article 29")

    tpp_doc, tpp_source, tpp_record = identity(root, TPP_ACT, spec["tpp"]["house"], offline)
    event, clauses = event_clauses(authority, {"ndl_id": tpp_record["ndl_id"]})
    inventory = [e for e in authority["events"] if e["promulgated"] is None or days[0] <= e["promulgated"] <= days[2]]
    if inventory != [event] or row["catalogue"]["promulgated_in_bracket_or_undated"] != inventory:
        raise ValueError("Unreviewed NDL publications fall within the archive bracket")
    clause, body = numbered_clause(tpp_doc, spec["tpp"]["region"], title=TITLE, legal_number=LAW_NUMBER)
    if [tuple(clause["coordinate"])] != clauses or len(body) != 5:
        raise ValueError("Incomplete scope review of the original treaty implementation amendment")
    schedule = enacted_schedule(tpp_doc, spec["tpp"]["schedule"], tpp_record["promulgated"], early)
    if not schedule["early_window"][0] <= early_date <= schedule["early_window"][1]:
        raise ValueError("Early e-Gov date falls outside the delegated two-month window")
    schedule["setting_order_catalogue"] = order_catalogue(root, spec["tpp"]["order"],
        tpp_record["title"] + "の一部の施行期日を定める政令", early_date, offline=offline)
    adapt_doc, adapt_source, adapt_record = identity(root, ADAPTATION, spec["adaptation"]["house"], offline)
    rewritten = adaptation(adapt_doc, spec["adaptation"], schedule, final, adapt_record)
    entry = treaty_date(spec["treaty"], root, offline=offline)
    if entry["date"] != final_date or not days[2] < rewritten["date"] <= entry["date"]:
        raise ValueError("CPTPP commencement does not match the later e-Gov comparator or successor act")
    separate = {"early": direct_residue(body[:1], target=TARGET), "general": direct_residue(body[1:], target=TARGET)}
    if before["early_target"]["text"] != after["early_target"]["text"]:
        # The old service retained the same presentation at both observation times.
        raise ValueError("The pinpoint early-phase predecessor is not stable in the archived displays")
    early_unit = unit(early, EARLY_PROVISION)
    confirmed_early = early_change(body[0], before["early_target"], early_unit)
    if after["early_target"]["text"] == early_unit["text"]:
        raise ValueError("The late capture no longer exhibits the archived early-phase display discrepancy")
    discrepancy = {"kind": "legacy-display-retains-pre-commencement-wording",
                   "date": days[2], "coordinate": EARLY_PROVISION, "source": after["source"],
                   "displayed": after["early_target"], "phase_date": early_date, "egov": early[0],
                   "observed_amended_unit": early_unit}
    if any(unit(e, EARLY_PROVISION)["text"] != early_unit["text"] for e in (following, final)):
        raise ValueError("The specialized early provision did not remain in the subsequent comparator texts")
    old = unit(early, (38, 4, 0))
    if old["text"] != before["predecessor_38"]["text"] or old["text"] != after["predecessor_38"]["text"]:
        raise ValueError("The early comparison already incorporates the later damages amendment")
    for coord in LATE_PROVISIONS:
        if unit(early, coord)["text"] != unit(following, coord)["text"]:
            raise ValueError("The privacy comparator already incorporates a later trademark change")
    pending = privacy(root, authority, spec["privacy"], early, following, offline=offline)
    if pending["date"] != privacy_date:
        raise ValueError("The deferred occurrence does not match the privacy edition")
    phases = [(name, date) for name, date in (("early", early_date), ("privacy", privacy_date), ("general", final_date))]
    states = {name: [day_status(date_, [date] * 2) for date_ in days] for name, date in phases}
    if states != {"early": ["pending", "pending", "commenced"], "privacy": ["pending"] * 3, "general": ["pending"] * 3}:
        raise ValueError("The three branches do not admit the reviewed status assertions")
    return {"law": LAW, "citation": cite, "status": RECOVERED, "legal_applicability": "unverified",
            "citation_audit": citation_audit, "catalogue": row["catalogue"], "before": before, "after": after,
            "comparison_editions": comparisons, "privacy_amendment": pending,
            "implementation": {"publication": tpp_source, "ndl_event": event, "clause": clause,
                "scopes": separate, "schedule": schedule, "early": confirmed_early, "later": later_changes(body[1:], early, final)},
            "successor": {"publication": adapt_source, **rewritten}, "treaty": entry,
            "phase_dates": dict(phases), "phase_statuses": states, "display_discrepancies": [discrepancy],
            "assumptions": ["complete-within-the-reviewed-ndl-publication-bracket-and-printed-deferred-candidates",
                            "later-comparators-corroborate-specific-texts-and-phases",
                            "archive-html-layout-line-breaks-removed-only-for-provision-content-comparison",
                            "no-classification-of-unlisted-amendments-or-individual-applicability"]}


def generate(report):
    def nums(values):
        return lean_list(values, str)

    def as_scope(scope):
        entries = lean_list(scope["articles"], nums)
        ranges = lean_list(scope["ranges"], lambda q: f"({nums(q[0])}, {nums(q[1])})")
        return f"⟨{entries}, {ranges}⟩"

    def substitutions(change):
        def edit(row):
            fields = " ".join(lean_string(row[k]) for k in ("left", "old", "new", "right"))
            return f"Edit.substitute {fields}"
        operators = lean_list(change["edits"], edit)
        before = lean_string(change["before"]["text"])
        after = lean_string(change["after"]["text"])
        return f"List.foldlM (fun text edit => Edit.execute edit text) (some {before}) {operators} = some (some {after})"

    declarations, bindings = [], {}

    def cert(kind, terms):
        binding = {"kind": kind, "law": report["law"], "citation": report["citation"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        proof = "⟨" + ", ".join("rfl" for _ in terms) + "⟩" if len(terms) > 1 else "rfl"
        declarations.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{key}")

    impl = report["implementation"]
    before, cite, after = [date_key(d) for d in (report["before"]["date"], report["citation"]["asof"], report["after"]["date"])]
    text = lean_string(report["before"]["article"])
    outcomes = [f"decide ({before} < {cite} ∧ {cite} ≤ {after}) = true",
                f"{text} = {lean_string(report['after']['article'])}"]
    outcomes.extend(f"{text} = {lean_string(e['article']['text'])}" for e in report["comparison_editions"])
    scopes = [*impl["scopes"].values(), report["privacy_amendment"]]
    outcomes.append(f"List.all {lean_list([x['scope'] for x in scopes], as_scope)} (fun (s : Scope) => s.clear [29]) = true")
    cert("unchanged-article-29-and-separate-amending-scopes", outcomes)

    phases = report["phase_dates"]
    statuses = []
    for phase in ("early", "privacy", "general"):
        date = date_key(phases[phase])
        statuses.extend(f"CommencementSchedule.status {d} (some ⟨{date}, {date}⟩) = .{status}"
                        for d, status in zip((before, cite, after), report["phase_statuses"][phase], strict=True))
    lower, upper = map(date_key, impl["schedule"]["early_window"])
    early_date = date_key(phases["early"])
    correction, final = date_key(report["successor"]["date"]), date_key(phases["general"])
    statuses.append(f"decide ({lower} ≤ {early_date} ∧ {early_date} ≤ {upper} ∧ {after} < {correction} ∧ {correction} ≤ {final}) = true")
    cert("three-distinct-commencement-phases", statuses)

    early = impl["early"]
    old_after = lean_string(report["after"]["early_target"]["text"])
    changed = lean_string(early["after"]["text"])
    cert("early-item-replay-and-stale-archived-display", [
        substitutions(early), f"decide ({early_date} ≤ {after}) = true", f"({old_after} == {changed}) = false"])
    cert("privacy-cross-reference-shift", [substitutions(report["privacy_amendment"]["change"])])
    later = impl["later"]
    inserted = later["inserted_paragraph"]
    cert("general-phase-amendments-and-paragraph-renumbering", [
        substitutions(later["renumbered_paragraph"]),
        f"{later['renumbered_paragraph']['before']['coordinate'][1]} + 1 = {later['renumbered_paragraph']['after']['coordinate'][1]}",
        f"Edit.execute (Edit.insert {lean_string(inserted['text'])}) none = some (some {lean_string(inserted['later']['text'])})",
        *(substitutions(item) for item in later["other"]),
    ])
    successor = report["successor"]
    cert("replacement-of-the-treaty-condition", [substitutions({
        "before": {"text": impl["schedule"]["general"]}, "after": successor["comparison"], "edits": successor["edits"]})])
    head = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\n\n"
            f"namespace {NAMESPACE}\nopen ArticleTextHistory\nset_option maxRecDepth 8192\n"
            "set_option maxHeartbeats 1000000\n\n")
    return (head + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in inputs.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in
                               ("lean-toolchain", "JPVerify/ArticleTextHistory.lean", "JPVerify/CommencementSchedule.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("Trademark Act commencement history evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(f"{report['law']} Article 29 on {report['citation']['asof']}, "
          f"{len(bindings)} axiom-free certificates; phase dates {report['phase_dates']}")


if __name__ == "__main__":
    main()
