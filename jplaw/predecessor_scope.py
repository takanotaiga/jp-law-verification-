"""Bind reviewed pre-replacement scope and commencement evidence."""
from datetime import date
import json
import re

from .amendment_graph import NEXT_HEADING, printed
from .amendment_inventory import general_date
from .archival_citation import check_regions, image_archive
from .cite import ERA, NUM, number
from .enactments import gazette_manifest, house_document
from .ndl_history import announcement_date, get_json, law_number_key


TITLE = r"[担擔]保[付附]社債信託法"
OPENING = re.compile(rf"(第({NUM})[條条]|({NUM}))　({TITLE})(?:（([^）]+)）)?の一部を次のように改正する。")
CLAUSE = re.compile(rf"(附則)?({NUM}(?:・{NUM})*)(条|項)による改正〕$")
DATE = rf"{ERA}(?:元|{NUM})年{NUM}月{NUM}日"
DATE_RANGE = re.compile(rf"この法律は、({DATE})から同年({NUM})月({NUM})日までの範囲内において政令で定める日から施行する。")
OLD_EDICT = re.compile(rf"({ERA}{NUM}年法律第{NUM}號)ハ({DATE})ヨリ之ヲ施行ス")
LEGACY_HEADING = re.compile(r"（(?:.+の改正|施行期日)）")


def position(document, key):
    if isinstance(key, str):
        return document.at(key)
    if not 1 <= key <= len(document.paragraphs):
        raise ValueError(f"House paragraph ordinal out of range: {key}")
    return key - 1


def legal_line(document, key):
    ordinal = position(document, key)
    anchor, text = document.paragraphs[ordinal]
    return {"paragraph": ordinal + 1, "anchor": anchor, "text": printed(text)}


def scopes_in_record(event):
    match = CLAUSE.search(event["note"])
    if match is None:
        raise ValueError("The NDL catalogue lacks a numbered predecessor clause")
    return {(bool(match[1]), int(number(n)), match[3]) for n in match[2].split("・")}


def earlier_block(document, spec, catalogue_number, expected):
    first = position(document, spec["first"])
    stop = position(document, spec["stop"]) if spec.get("stop") else len(document.paragraphs)
    opening = legal_line(document, spec["first"])
    match = OPENING.fullmatch(opening["text"])
    if (match is None or first + 1 >= stop or
            (match[5] and law_number_key(match[5]) != catalogue_number)):
        raise ValueError(f"Invalid predecessor amendment opening: {opening}")
    if not match[5] and not any(re.search(TITLE + r"（明治三十八年法律第五十二号）", printed(t))
                               for _, t in document.paragraphs):
        raise ValueError("Unqualified predecessor target law")
    is_supplement = any(printed(t) == "附　則" for _, t in document.paragraphs[:first])
    clause = (is_supplement, int(number(match[2] or match[3])), "条" if match[2] else "項")
    if clause not in expected:
        raise ValueError(f"Predecessor amendment does not match the NDL clause: {opening}")
    following = legal_line(document, spec["stop"]) if stop < len(document.paragraphs) else None
    if following and not (NEXT_HEADING.fullmatch(following["text"]) or LEGACY_HEADING.fullmatch(following["text"])):
        raise ValueError(f"Predecessor block does not end at a legal heading: {following}")
    block = [(a, printed(t)) for a, t in document.paragraphs[first + 1:stop]]
    return clause, {"opening": opening, "following": following, "body": block}


def number_date_line(document, locator):
    line = legal_line(document, locator)
    statement = re.sub(rf"^(?:第{NUM}条|{NUM})　", "", line["text"])
    return line, statement


def max_commencement(root, document, rule, event, clause_numbers, *, offline):
    line, statement = number_date_line(document, rule["line"])
    if not any(printed(t) == "附　則" for _, t in document.paragraphs[:line["paragraph"] - 1]):
        raise ValueError("Predecessor commencement is outside supplementary provisions")
    recognized = general_date(statement, event["promulgated"])
    witness = None
    exceptions = []
    if rule["kind"] == "general":
        if recognized is None or "ただし" in statement:
            raise ValueError("Predecessor has no fully reviewed unqualified commencement rule")
        latest = recognized["latest"]
    elif rule["kind"] == "bounded-staged":
        if recognized is None or not statement.endswith("ただし、次の各号に掲げる規定は、当該各号に定める日から施行する。"):
            raise ValueError("Unsupported staged commencement heading")
        exclusions = re.search(rf"この法律（第({NUM})条及び第({NUM})条を除く。）", statement)
        if exclusions is None or {int(number(n)) for n in exclusions.groups()} & clause_numbers:
            raise ValueError("Amendment may be excluded from the staged commencement schedule")
        for i, (a, raw) in enumerate(document.paragraphs[line["paragraph"]:], line["paragraph"] + 1):
            text = printed(raw)
            match = re.fullmatch(rf"({NUM})　.+　({DATE}|公布の日)", text)
            if match is None:
                if not re.fullmatch(r"（.+）", text):
                    raise ValueError("Unsupported commencement exception")
                break
            if int(number(match[1])) != len(exceptions) + 1:
                raise ValueError("Unexpected commencement exception order")
            day = event["promulgated"] if match[2] == "公布の日" else announcement_date(match[2])
            exceptions.append({"paragraph": i, "anchor": a, "text": text, "date": day})
        if len(exceptions) != rule["exception_count"]:
            raise ValueError("Incomplete staged commencement schedule")
        latest = max(recognized["latest"], *(row["date"] for row in exceptions))
    elif rule["kind"] == "linked-calendar-window":
        label = f"{rule['linked_title']}（{rule['linked_number']}）"
        if statement != f"この法律は、{label}の施行の日から施行する。":
            raise ValueError("Historical commencement names a different source")
        linked, metadata = house_document(root, rule["url"], expected=rule["sha256"], offline=offline,
                                          expanded_layout=True)
        locator, text = number_date_line(linked, rule["linked_line"])
        m = DATE_RANGE.fullmatch(text)
        if m is None:
            raise ValueError("Missing linked statutory commencement window")
        first = date.fromisoformat(announcement_date(m[1]))
        last = date(first.year, int(number(m[2])), int(number(m[3])))
        if first > last:
            raise ValueError("Reversed statutory commencement window")
        latest = last.isoformat()
        witness = {"source": metadata, "line": locator, "earliest": first.isoformat(), "latest": latest}
    else:
        raise ValueError("Unknown predecessor commencement form")
    return {"mode": rule["kind"], "line": line, "exceptions": exceptions,
            "linked_witness": witness, "latest": latest}


def check_house(root, review, row, publication, number, article, replacement_day, scope, *, offline):
    doc, media = house_document(root, publication["url"], expected=publication["sha256"], offline=offline,
                                expanded_layout=True)
    expected = scopes_in_record(row["event"])
    checked = [earlier_block(doc, spec, number, expected) for spec in review["blocks"]]
    if {clause for clause, _ in checked} != expected or len(checked) != len(expected):
        raise ValueError("Predecessor source does not cover all NDL amendment clauses")
    blocks = [block for _, block in checked]
    if "effective" in review:
        temporal = max_commencement(root, doc, review["effective"], row["event"], {c[1] for c in expected},
                                    offline=offline)
        if not row["event"]["promulgated"] <= temporal["latest"] < replacement_day:
            raise ValueError("Predecessor amendment is not bounded before replacement")
        return {"state": "effective-before-replacement", "house": media, "blocks": blocks, "temporal": temporal}
    return {"state": "explicit-article-disjoint", "house": media, "blocks": blocks,
            "scopes": [scope(b["body"], article) for b in blocks]}


def reviewed_images(root, metadata, *, offline):
    resources = {}
    for key, item in metadata.items():
        archived = image_archive(root, key, item, offline=offline)
        manifest = gazette_manifest(root, f"https://dl.ndl.go.jp/pid/{key.replace('-', '/1/')}", offline=offline)
        decoded = json.loads((root / manifest["archive"]).read_bytes())
        canvas, = [c for s in decoded["sequences"] for c in s["canvases"] if c["@id"] == manifest["canvas"]]
        if [r["resource"]["@id"] for r in canvas["images"]] != [item["url"]]:
            raise ValueError("Image differs from the NDL issue manifest")
        if [canvas["width"], canvas["height"]] != item["size"]:
            raise ValueError("Image dimensions differ from the NDL manifest")
        resources[key] = {**archived, "manifest": manifest}
    return resources


def check_gazette(root, review, entry, source, article, replacement_day, scope, *, offline):
    resources = reviewed_images(root, review["images"], offline=offline)
    pid, = {key.split("-", 1)[0] for key in resources}
    check_regions(review, resources, pid)
    if any(int(r["image"].split("-")[1]) != r["page"] for r in review["regions"]):
        raise ValueError("Gazette excerpt and canvas frame differ")
    statement = review["text"]
    if review["mode"] == "fixed-by-edict":
        order = review["decree"]
        related, metadata = get_json(root, "detail/lawDetail", {"lawId": order["ndl_id"]}, offline=offline)
        decree, = related["data"]
        match = OLD_EDICT.fullmatch(statement)
        if (match is None or law_number_key(match[1].replace("號", "号")) != entry["law_number"] or
                "施行期日" not in decree["law_nm"] or law_number_key(decree["law_no_str"]) != order["number"]):
            raise ValueError("Gazette decree does not identify the predecessor act")
        links, relations = get_json(root, "detail/relationUrl", {"lawId": order["ndl_id"]}, offline=offline)
        if not any(f"/pid/{pid}/" in v["disp_uri"] for v in links["relation_url_law_list"] if v["disp_uri"]):
            raise ValueError("Gazette decree issue is not linked by the NDL")
        upper = announcement_date(match[2])
        temporal = {"latest": upper, "mode": review["mode"], "decree_source": metadata, "decree_links": relations}
    else:
        if not any(pub["canvas"].split("/")[-3] == pid for pub in source["gazette"]):
            raise ValueError("Gazette amendment is not in the NDL indexed issue")
        if review["mode"] == "on-publication":
            rule = general_date(statement, entry["earliest_label"])
            lines = entry["egov_supplement"]["opening_sentences"]
            if rule is None or rule["kind"] != "on-publication" or [r["text"] for r in lines] != [statement]:
                raise ValueError("Published commencement does not match the official consolidated text")
            temporal = {"latest": rule["latest"], "mode": review["mode"]}
        elif review["mode"] == "amendment-leads":
            commands = statement.splitlines()
            if not commands or any(not re.match(rf"^第{NUM}[條条]", cmd) for cmd in commands):
                raise ValueError("Reviewed Gazette scopes require numbered amendment targets")
            return {"state": "explicit-article-disjoint", "image_witness": resources,
                    "transcription": review, "scopes": [scope([(None, cmd) for cmd in commands], article)]}
        else:
            raise ValueError("Unknown Gazette predecessor witness")
    if not upper_bound_before(entry, temporal["latest"], replacement_day):
        raise ValueError("Gazette commencement is not bounded before the replacement")
    return {"state": "effective-before-replacement", "image_witness": resources,
            "transcription": review, "temporal": temporal}


def upper_bound_before(entry, latest, replacement_day):
    return latest is not None and entry["earliest_label"] <= latest < replacement_day


def predecessor_checks(root, spec, indexed, ledger, law_number, article, replacement_day, scope, *, offline):
    sources = {row["event"]["related_ndl_id"]: row for row in indexed["predecessor_events"]}
    union = {row["law_number"]: row for row in ledger["records"]}
    result = {}
    for key, review in spec["reviews"].items():
        source = sources[key]
        number_key = law_number_key(source["event"]["announcement"])
        entry = union[number_key]
        if source["event"] != entry["ndl_event"] or not entry["earliest_label"] < indexed["before"]:
            raise ValueError("Reviewed predecessor disagrees with the reconciled inventory")
        try:
            if "blocks" in review:
                house, = source["house"]
                evidence = check_house(root, review, source, house, law_number, article, replacement_day, scope,
                                       offline=offline)
            else:
                evidence = check_gazette(root, review, entry, source, article, replacement_day, scope, offline=offline)
        except ValueError as exc:
            raise ValueError(f"Predecessor {key}: {exc}") from exc
        result[number_key] = {"event": entry["ndl_event"], "relation_source": source["relation_source"], **evidence}
    return result
