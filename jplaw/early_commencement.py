"""Extract enacted commencement clauses and audit separately dated amendment provisions."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_graph import printed
from .amendment_inventory import LEGAL_DATE, PrepublicationCommencement
from .article_text_history import load_publication, paragraph
from .cite import NUM, number
from .local_government_commencement import census_general
from .local_government_definition import (
    LAW, bound_document, historical_footprint, note_clauses, qualifier, reaches, read_clause,
)
from .ndl_history import law_number_key, lookup
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


SUPPLEMENT = re.compile(r"附[ 　]*則")
NAMESPACE = "JPVerify.EarlyCommencementCertificates"
HEADING = re.compile(r"（(?:施行期日|施行の日|施行期日等|施行の期日|施行期日及び適用区分)）")
NUMBER = re.compile(rf"^第{NUM}条(?:の{NUM})*　|^[0-9０-９]+　")
LAW_START = re.compile(r"^(?:この法律|本法律|本法|本法令)")
EXCEPTION = re.compile(r"(?:ただし|但し|但シ)[、，]?")
LIST_INTRO = re.compile(r"^次の各号に掲げる規定は、(?:当該|それぞれの|それぞれ当該)各号に定める日から施行する。$")
LIST_DAY = re.compile(rf"^({NUM})　(.+)　([^　]+)$")
NUMBERED_ITEM = re.compile(rf"^({NUM})　")
PURE_TERM = re.compile(rf"{LEGAL_DATE}|(?:この法律)?公布の日|(?:この法律)?公布の日から.+")
LINKED_TERM = re.compile(r"[^。]+（[^）]+）(?:附則[^。]+)?の施行の日")
CLAUSE_SELECTOR = rf"(?:この法律)?(?:附則)?第{NUM}(?:条(?:の{NUM})*|項)"
UNAMBIGUOUS = re.compile(rf"^(?:{CLAUSE_SELECTOR})(?:(?:、|及び|並びに|から|乃至)(?:{CLAUSE_SELECTOR}))*"
                         r"(?:まで)?の規定$")
ARTICLE = re.compile(rf"(?P<affix>附則)?第(?P<num>{NUM})(?P<unit>条|項)(?P<suffix>(?:の{NUM})*)")
OTHER_SCHEDULE = re.compile(rf"(?:第{NUM}(?:条|項)|この法律|本法).{{0,110}}(?:定める日|{LEGAL_DATE})から(?:、?これを)?施行する。")
INLINE_SEPARATOR = re.compile(r"から(?:、?これを)?施行する。$|から、")


def potential_schedule(document):
    """Select a commencement opener immediately inside a printed supplement."""
    candidates = []
    for at, (anchor, raw) in enumerate(document.paragraphs[:-1]):
        if document.paragraph_cells[at] is not None or not SUPPLEMENT.fullmatch(printed(raw)):
            continue
        if anchor and not anchor.startswith("DA"):
            continue
        start = at + 1
        if HEADING.fullmatch(paragraph(document, start)["text"]):
            start += 1
        if start >= len(document.paragraphs):
            continue
        line = paragraph(document, start)["text"]
        body = NUMBER.sub("", line, count=1)
        if LAW_START.match(body) and ("施行" in body or "施行" in paragraph(document, start - 1)["text"]):
            candidates.append((at, start))
    if len(candidates) != 1:
        return None, candidates
    return candidates[0], candidates


def day_window(text, day):
    # Orthography varies across the contemporary House reproductions.
    text = text.replace("施行スル", "施行する").replace("から、これを", "からこれを")
    text = text.replace("からこれを施行する", "から施行する").replace("から、施行する", "から施行する")
    text = text.replace("本法ハ公布ノ日ヨリ之ヲ施行ス。", "本法ハ公布ノ日ヨリ之ヲ施行ス")
    text = text.replace("から施行スル。", "から施行する。")
    if text.startswith("この法律の施行期日は、"):
        text = "この法律は、" + text.removeprefix("この法律の施行期日は、")
    text = text.replace("日（以下「施行日」という。）から", "日から")
    text = re.sub(r"範囲内において、各規定につき、", "範囲内において", text)
    # Bring the contemporary explanatory wording into the existing deadline grammar.
    if text.startswith("この法律は、公布の日から起算して"):
        text = text.replace("こえない期間内で", "こえない範囲内において")
    try:
        return census_general([text], day)
    except PrepublicationCommencement:
        return None, None


def phase_date(term, day):
    term = term.removesuffix("。")
    if not PURE_TERM.fullmatch(term):
        return None
    return day_window(f"この法律は、{term}から施行する。", day)[0]


def parse_list(document, start, day):
    rules = []
    for at in range(start, len(document.paragraphs)):
        row = paragraph(document, at)
        ordinal = NUMBERED_ITEM.match(row["text"])
        if ordinal is None:
            break
        match = LIST_DAY.fullmatch(outer_text(row["text"]))
        if match is None or int(number(match[1])) != len(rules) + 1:
            raise ValueError(f"Cannot identify the consecutive commencement exception at {row['anchor']}")
        selector = row["text"][match.start(2):match.end(2)]
        term = row["text"][match.start(3):match.end(3)]
        rules.append({"number": len(rules) + 1, "source": row,
                      "selector": selector, "date_clause": term, "window": phase_date(term, day)})
    if not rules:
        raise ValueError("The commencement clause delegates to a missing numbered list")
    return rules


def outer_text(text):
    """Replace delimited contents while retaining source character offsets."""
    delimiters = {"（": "）", "「": "」", "『": "』"}
    stack, result = [], []
    for char in text:
        if char in delimiters:
            stack.append(delimiters[char])
        elif char in delimiters.values():
            if not stack or stack.pop() != char:
                raise ValueError("Unbalanced delimiters in inline commencement proviso")
            result.append("□")
            continue
        result.append("□" if stack else char)
    if stack:
        raise ValueError("Unbalanced delimiters in inline commencement proviso")
    return "".join(result)


def inline_rule(proviso, source, day):
    outside = outer_text(proviso)
    clauses, begin = [], 0
    for ending in INLINE_SEPARATOR.finditer(outside):
        choices = []
        before = outside[begin:ending.start()]
        for particle in re.finditer(r"は[、，]?", before):
            selector = proviso[begin:begin + particle.start()]
            term = proviso[begin + particle.end():ending.start()]
            if selector and (PURE_TERM.fullmatch(term) or LINKED_TERM.fullmatch(term)):
                window = phase_date(term, day)
                if window is not None or LINKED_TERM.fullmatch(term):
                    choices.append((selector, term, window))
        if len(choices) != 1:
            raise ValueError("The inline proviso needs a human-bounded separation of selector and date")
        selector, term, window = choices[0]
        clauses.append({"number": len(clauses) + 1, "source": source, "selector": selector,
                        "date_clause": term, "window": window})
        begin = ending.end()
    if not clauses or begin != len(proviso) or not outside.endswith("施行する。"):
        raise ValueError("The inline commencement proviso has an unsupported closing phrase")
    return clauses


def extract_schedule(document, day):
    chosen, candidates = potential_schedule(document)
    if chosen is None:
        return {"reason": "missing-or-ambiguous-house-schedule", "candidates": candidates}
    marker, start = chosen
    source = paragraph(document, start)
    main = NUMBER.sub("", source["text"], count=1)
    split = EXCEPTION.split(main, maxsplit=1)
    general, application = day_window(split[0], day)
    explicit = {"marker": paragraph(document, marker), "source": source, "general": general,
                "separate_application": application, "exceptions": []}
    if general is None:
        explicit["reason"] = "unsupported-or-prepublication-general-window"
        return explicit
    try:
        if len(split) == 2 and LIST_INTRO.fullmatch(split[1]):
            explicit["exceptions"] = parse_list(document, start + 1, day)
        elif len(split) == 2:
            explicit["exceptions"] = inline_rule(split[1], source, day)
    except ValueError as exc:
        explicit["reason"] = str(exc)
        return explicit
    after = max([start, *(row["source"]["paragraph"] - 1 for row in explicit["exceptions"])]) + 1
    if after < len(document.paragraphs) and EXCEPTION.match(paragraph(document, after)["text"]):
        explicit["reason"] = "additional-inline-proviso-paragraph"
    # Detect additional separately expressed commencement clauses in the
    # supplementary text. They are not assigned to the general calendar.
    extra = [paragraph(document, i) for i in range(after, len(document.paragraphs))
             if document.paragraph_cells[i] is None and
             (HEADING.fullmatch(printed(document.paragraphs[i][1])) or
              OTHER_SCHEDULE.match(NUMBER.sub("", printed(document.paragraphs[i][1]), count=1)))]
    if extra:
        explicit["additional_candidates"] = extra
        explicit.setdefault("reason", "additional-commencement-conditions")
    return explicit


def selector_membership(raw, coordinate, *, continuing_numbers=False):
    """Resolve a restricted homogeneous list of whole article or paragraph operands."""
    limited = re.fullmatch(rf"({CLAUSE_SELECTOR})（.+を除く。）の規定", raw)
    if limited:
        overlap = selector_membership(limited[1] + "の規定", coordinate, continuing_numbers=continuing_numbers)
        return False if overlap is False else None
    if UNAMBIGUOUS.fullmatch(raw) is None:
        return None
    matches = list(ARTICLE.finditer(raw))
    area = "supplement" if matches[0]["affix"] else "main"
    if any((match["affix"] and area != "supplement") or match["unit"] != matches[0]["unit"] for match in matches):
        return None
    if matches[0]["unit"] != coordinate[1]:
        return False
    if area == "main" and matches[0]["unit"] == "項":
        return None
    article = (coordinate[2],)
    spans, numbers = [], []
    for index, match in enumerate(matches):
        nums = (int(number(match["num"])), *(int(number(suffix)) for suffix in match["suffix"].split("の") if suffix))
        numbers.append(nums)
        if index:
            separator = raw[matches[index - 1].end():match.start()]
            if separator in ("から", "乃至"):
                if numbers[index - 1] > nums or not raw[match.end():].startswith("まで"):
                    return None
                spans.append((numbers[index - 1], nums))
    if raw.count("まで") != len(spans):
        return None
    matches_number = article in numbers or any(lo <= article <= hi for lo, hi in spans)
    if continuing_numbers and area == "main":
        return None if matches_number else False
    return area == coordinate[0] and matches_number


def target_openings(document, record):
    """Bind all direct numbered Local Autonomy Act openings to the catalogue clauses."""
    event = record["record"]["ndl_event"]
    if not event or event["relation"] != "改正":
        return []
    expected = note_clauses(event["note"])
    if not expected or len(set(expected)) != len(expected):
        return []
    choices = []
    for index in range(len(document.paragraphs)):
        if document.paragraph_cells[index] is not None:
            continue
        opening = paragraph(document, index)
        if not qualifier(document, opening, index):
            continue
        clause = read_clause(document, index, opening)
        if clause[1] == "whole":
            continue
        choices.append({"coordinate": clause, "source": opening})
    if sorted(choice["coordinate"] for choice in choices) != sorted(expected):
        return []
    return choices


def selected_window(general, assessments):
    if any(rule["applies"] is None for rule in assessments):
        return None
    matched = [rule["window"] for rule in assessments if rule["applies"]]
    return general if not matched else matched[0] if len(matched) == 1 else None


def resolve_date_witness(root, row, spec, *, offline):
    """Bind an otherwise unknown linked date to the named original House provision."""
    number_key = spec["law_number"]
    found = lookup(root, number_key, offline=offline)
    matches = [candidate for candidate in found["matches"] if candidate["ndl_id"] == spec["id"]
               and candidate["title"] == spec["title"]]
    if len(matches) != 1 or row["window"] is not None:
        raise ValueError("Linked date law identity differs or the date is already known")
    title, subject, linked = spec["title"], spec["subject"], matches[0]
    marker = re.fullmatch(rf"{re.escape(title)}（([^）]+)）附則第一条に規定する"
                          rf"{re.escape(subject)}の施行の日", row["date_clause"])
    if marker is None or law_number_key(marker[1]) != number_key:
        raise ValueError("The date rule names a different parent statute or commencement clause")
    doc, publication = load_publication(root, spec["publication"], spec["id"], offline=offline)
    schedule = extract_schedule(doc, linked["promulgated"])
    if schedule.get("reason") or schedule["source"]["anchor"] != spec["paragraph"]:
        raise ValueError("The witness is not the named Article 1 commencement clause")
    label = f"（以下「{subject}」という。）"
    candidates = [exception for exception in schedule["exceptions"] if exception["selector"].endswith(label)]
    if len(candidates) != 1 or not candidates[0]["window"]:
        raise ValueError("The linked provision does not uniquely date the named subject")
    date_rule = candidates[0]
    return {**row, "window": date_rule["window"], "witness": {
        "publication": publication, "catalogue": linked["sources"], "law_number": number_key,
        "subject": subject, "source": schedule["source"], "dated_rule": date_rule}}


def assess_openings(document, row, schedule, review):
    if "reason" in schedule:
        return []
    result = []
    if review and sorted(item["number"] for item in review["selectors"]) != [
        item["number"] for item in schedule["exceptions"]
    ]:
        raise ValueError("The selector review must cover the entire original exception list")
    first_article = re.match(rf"^第({NUM})条　", schedule["source"]["text"])
    continuing = first_article is not None and int(number(first_article[1])) > 1
    for opening in target_openings(document, row):
        location = opening["coordinate"]
        decisions = []
        for entry in schedule["exceptions"]:
            applies = selector_membership(entry["selector"], location, continuing_numbers=continuing)
            audit = None
            if review and list(location) == review["coordinate"]:
                selected = [mark for mark in review["selectors"] if mark["number"] == entry["number"]]
                if len(selected) != 1:
                    raise ValueError("A reviewed selector does not cover each enacted exception exactly once")
                audit = selected[0]
                if sha256(entry["source"]["text"].encode()).hexdigest() != audit["sha256"]:
                    raise ValueError("The reviewed exception differs from the archived House paragraph")
                if applies is not None and audit["applies"] != applies:
                    raise ValueError("The reviewed selector contradicts the exact whole-clause grammar")
                applies = audit["applies"]
            decisions.append({"number": entry["number"], "applies": applies, "window": entry["window"],
                              **({"review": audit} if audit else {})})
        result.append({**opening, "rules": decisions, "window": selected_window(schedule["general"], decisions)})
    if review and [list(opening["coordinate"]) for opening in result].count(review["coordinate"]) != 1:
        raise ValueError("The reviewed exception is not bound to a unique target amendment opening")
    return result


def examine(root, rows, target_day, reviews, *, offline):
    if set(reviews) - {row["ndl_id"] for row in rows}:
        raise ValueError("A selector review is outside the early enactment inventory")
    records = []
    for row in rows:
        identifier = row["ndl_id"]
        case = row["record"]
        document, _ = bound_document(root, row, offline=offline)
        schedule = extract_schedule(document, case["earliest_label"])
        review = reviews.get(identifier, {})
        if review.get("witnesses"):
            rules = schedule.get("exceptions", [])
            if "reason" in schedule or set(review["witnesses"]) - {str(rule["number"]) for rule in rules}:
                raise ValueError("A linked date witness has no uniquely identified source rule")
            schedule["exceptions"] = [
                resolve_date_witness(root, rule, review["witnesses"][str(rule["number"])], offline=offline)
                if str(rule["number"]) in review["witnesses"] else rule for rule in rules
            ]
        windows = [schedule.get("general"), *(entry["window"] for entry in schedule.get("exceptions", []))]
        bound = "reason" not in schedule and all(w and w["earliest"] <= w["latest"] < target_day for w in windows)
        selectors = review if "selectors" in review else None
        openings = assess_openings(document, row, schedule, selectors)
        if selectors and (not openings or not any(entry["window"] for entry in openings)):
            raise ValueError(f"A reviewed target schedule remains unresolved for {identifier}")
        for opening in openings:
            window = opening["window"]
            opening["ends_before_definition"] = bool(window and window["earliest"] <= window["latest"] < target_day)
        try:
            scope = historical_footprint(document, row, None)
            projection = {"articles": scope["articles"], "ranges": scope["ranges"], "status": "projected",
                          "reaches_article_2": reaches(scope),
                          "openings": [block["opening"] for block in scope["blocks"]],
                          "amendment_sha256": sha256(json_bytes(scope["blocks"])).hexdigest()}
        except ValueError as exc:
            projection = {"status": "unverified", "reason": str(exc)}
        records.append({"id": identifier, "law_number": case["law_number"], "publication": row["house"],
                        "promulgated": case["earliest_label"], "schedule": schedule,
                        "all_own_scheduled_windows_end_before_definition": bound, "target_openings": openings,
                        "target_footprint": projection})
    counts = Counter()
    for record in records:
        schedule = record["schedule"]
        counts.update(["source-schedule-found" if "source" in schedule else "source-schedule-unidentified"])
        if record["all_own_scheduled_windows_end_before_definition"]:
            counts.update(["enacted-window-bound"])
        if record["target_openings"] and all(entry["window"] for entry in record["target_openings"]):
            counts.update(["all-direct-target-clauses-dated"])
        if record["target_footprint"]["status"] == "projected":
            counts.update(["direct-amendment-footprint-projected"])
    return records, dict(counts)


def evaluate(root, history, earlier, reviews, *, offline):
    if (history["law"] != LAW or earlier["law"] != LAW or
            "complete-citation-date-text" not in earlier["unverified"]):
        raise ValueError("This audit requires the unfinished Local Autonomy Act definition history")
    inventory = {row["id"]: row for row in earlier["screen"] if row["id"] not in earlier["findings"]}
    eligible = [row for row in history["amendments"] if row["ndl_id"] in inventory]
    if (set(inventory) != {row["ndl_id"] for row in eligible} or len(inventory) != len(eligible)
            or any(row["record"]["earliest_label"] != inventory[row["ndl_id"]]["promulgated"] for row in eligible)):
        raise ValueError("The earlier inquiry and source chronology disagree")
    target = earlier["definition"]
    records, counts = examine(root, eligible, target["commencement"], reviews, offline=offline)
    comparisons = Counter()
    for record in records:
        house = record["schedule"].get("general")
        egov = inventory[record["id"]]["general_window"]
        status = "comparison-unavailable"
        if house and egov:
            same = all(house[key] == egov[key] for key in ("earliest", "latest"))
            status = "same-date-bounds" if same else "different-date-bounds"
        record["comparison"] = {"case": status, "egov_general_window": egov}
        comparisons[status] += 1
    return {"law": LAW, "definition": target, "records": records, "counts": counts,
            "general_window_comparison": dict(comparisons),
            "proof_scope": "Dates in each reproduced promulgation and verified opening coordinates",
            "unverified": ["later-changes-to-commencement", "retrospective-and-transitional-applicability",
                           "complete-citation-date-text"]}


def generate(report):
    bindings, statements = {}, []

    def cert(binding, proposition):
        key = sha256(json_bytes(binding)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate commencement proof binding")
        bindings[key] = binding
        statements.append(f"theorem cert_{key} :\n  {proposition} := rfl\n#print axioms cert_{key}")

    def interval(window):
        if window is None:
            return "none"
        start = date.fromisoformat(window["earliest"]).toordinal()
        stop = date.fromisoformat(window["latest"]).toordinal()
        return f"(some ⟨{start}, {stop}⟩)"

    def rule(entry):
        applies = entry.get("applies")
        decision = "none" if applies is None else f"(some {str(applies).lower()})"
        return f"⟨{decision}, {interval(entry['window'])}⟩"

    day = date.fromisoformat(report["definition"]["commencement"]).toordinal()
    for record in report["records"]:
        source = {"id": record["id"], "publication_sha256": record["publication"]["sha256"]}
        schedule = record["schedule"]
        if record["all_own_scheduled_windows_end_before_definition"]:
            general, exceptions = interval(schedule["general"]), lean_list(schedule["exceptions"], rule)
            cert({**source, "kind": "all-enacted-date-branches-end-before-definition", "opener": schedule["source"]},
                 f"boundsEveryBranch {day} {general} {exceptions} = true")
        for opening in record["target_openings"]:
            if opening["window"] is None:
                continue
            general, exceptions = interval(schedule["general"]), lean_list(opening["rules"], rule)
            binding = {**source, "kind": "select-promulgated-amendment-window", "opening": opening["source"],
                       "coordinate": opening["coordinate"]}
            cert(binding, f"resolve {general} {exceptions} = {interval(opening['window'])}")
            if any(entry.get("review") for entry in opening["rules"]):
                before = str(opening["ends_before_definition"]).lower()
                cert({**binding, "kind": "reviewed-target-window-relative-to-definition"},
                     f"endsBefore {day} (resolve {general} {exceptions}) = {before}")
    header = ("import JPVerify.EnactedCommencement\n"
              "open JPVerify.EnactedCommencement\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "earlier", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    names = ("historical", "earlier", "review")
    payloads = {name: getattr(args, name).read_bytes() for name in names}
    report = evaluate(args.data, *(json.loads(payloads[name]) for name in names), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in payloads.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    kernel_sources = ("lean-toolchain", "JPVerify/CommencementSchedule.lean", "JPVerify/EnactedCommencement.lean")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest()
                                             for name in kernel_sources}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The earlier commencement evidence differs")
    with TemporaryDirectory() as directory:
        goal = Path(directory) / "EarlyCommencementCertificates.lean"
        goal.write_bytes(lean)
        valid, log = check(goal, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, value in artifacts:
            write_atomic(path, value)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
