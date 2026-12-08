"""Trace commencement references, delegated dates, and exceptional amendment clauses."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_calendar import archived_act, date_key, fixed_window
from .amendment_inventory import LEGAL_DATE
from .article_text_history import paragraph
from .cite import NUM, number
from .dated_enactment import xml_record
from .early_commencement import EXCEPTION, NUMBER, day_window, extract_schedule, potential_schedule
from .index import visible
from .local_government_definition import LAW, note_clauses, project_legacy, qualifier, read_clause, reaches
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.LinkedCommencementCertificates"
REFERENCE = re.compile(r"この法律は、([^、。]+?)(?:の)?施行の日から施行する。")
PUBLICATION_EXCEPTION = re.compile(
    rf"(?P<supp>附則)?第(?P<article>{NUM})条(?:(?P<restriction>中[^。]+の改正規定)|の規定)"
    r"は、公布の日から(?:施行する。|施行し、(?P<application>[^。]+から適用する。))"
)
ALIAS = re.compile(r"([^（）]+)（([^（）]+)。以下「([^」]+)」という。）")
PARENTHETICAL_DATE = re.compile(rf"この政令は、法(?:の)?施行の日（({LEGAL_DATE})）から施行する。")
ARCHIVE_URL = re.compile(r"https://www\.digital\.archives\.go\.jp/file/([0-9]+)")


def linked_clause(source, parent, publisher, alias_source):
    general, *rest = EXCEPTION.split(NUMBER.sub("", source["text"], count=1), maxsplit=1)
    ref = REFERENCE.fullmatch(general)
    if not ref:
        raise ValueError("Unsupported commencement reference")
    if alias_source:
        title = re.escape(parent["title"])
        matches = [m for m in ALIAS.finditer(alias_source["text"])
                   if m[1].endswith(parent["title"]) and law_number_key(m[2]) == parent["law_number"]]
        numbered = re.search(rf"{title}（([^（）]+)）", alias_source["text"])
        if not ((len(matches) == 1 and matches[0][3] == ref[1]) or
                (numbered and ref[1] == parent["title"] and law_number_key(numbered[1]) == parent["law_number"])):
            raise ValueError("The article does not establish the referenced statute's identity")
    elif ref[1] != parent["title"]:
        raise ValueError("The commencement reference names an unresolved alias")
    if not rest:
        return []
    exception = PUBLICATION_EXCEPTION.fullmatch(rest[0])
    if not exception:
        raise ValueError("Unresolved separately dated commencement exception")
    return [{
        "coordinate": ["supplement" if exception["supp"] else "main", "条", int(number(exception["article"]))],
        "partial": bool(exception["restriction"]), "selector": exception["restriction"],
        "window": fixed_window(publisher), "separate_application": exception["application"], "source": source,
    }]


def select(general, coordinate, exceptions):
    matches = [rule for rule in exceptions if rule["coordinate"] == list(coordinate)]
    if not matches:
        return general
    if len(matches) != 1 or matches[0]["partial"]:
        return None
    return matches[0]["window"]


def target_region(document, entry, spec):
    opening = paragraph(document, spec["start"])
    boundary = paragraph(document, spec["stop"])
    start, stop = opening["paragraph"] - 1, boundary["paragraph"] - 1
    coordinate = read_clause(document, start, opening)
    if (start + 1 >= stop or not qualifier(document, opening, start)
            or note_clauses(entry["record"]["ndl_event"]["note"]) != [coordinate]
            or not (read_clause(document, stop, boundary)[1] != "whole" or boundary["text"].startswith("（"))):
        raise ValueError("The numbered amendment region and the NDL coordinate differ")
    body = [paragraph(document, at) for at in range(start + 1, stop)]
    footprint = project_legacy(body)
    if not footprint["articles"] or reaches(footprint):
        raise ValueError("The amendment may reach Article 2 or has no projected scope")
    return {"opening": opening, "boundary": boundary, "coordinate": list(coordinate),
            "body": body, "articles": footprint["articles"], "ranges": footprint["ranges"]}


def scheduled_source(document, anchor):
    chosen, _ = potential_schedule(document)
    if chosen is None or document.at(anchor) != chosen[1]:
        raise ValueError("No unique general commencement clause at the identified anchor")
    return paragraph(document, anchor)


def catalogue(root, spec, *, offline):
    found = lookup(root, spec["law_number"], offline=offline)
    matches = found["matches"]
    if len(matches) != 1 or matches[0]["ndl_id"] != spec["id"] or not matches[0]["promulgated"]:
        raise ValueError("The National Diet Library did not identify the expected law")
    return matches[0]


def archive_manifest(root, spec, order, *, offline):
    archives = [link for link in order["links"] if ARCHIVE_URL.fullmatch(link["url"])]
    if len(archives) != 1:
        raise ValueError("The commencement order lacks a unique National Archives link")
    viewer = archives[0]["url"]
    identifier = ARCHIVE_URL.fullmatch(viewer)[1]
    url = f"https://www.digital.archives.go.jp/api/iiif/{identifier}/manifest.json"
    path = root / "national-archives" / f"{identifier}.json"

    def validate(candidate):
        raw = candidate.read_bytes()
        data = json.loads(raw)
        label = data["label"]
        declaration = re.search(rf"政令第({NUM})号$", label)
        if (sha256(raw).hexdigest() != spec["manifest_sha256"] or data["@id"] != url
                or not label.startswith(order["title"] + "・御署名原本・")
                or not declaration
                or int(number(declaration[1])) != int(spec["law_number"].split("第")[-1][:-1])):
            raise ValueError("The signed original catalogue manifest differs")
        return {"url": url, "viewer": viewer, "archive": str(path.relative_to(root)),
                "sha256": spec["manifest_sha256"], "title": label, "image_content_checked": False}

    if not path.exists():
        if offline:
            raise ValueError("The original order catalogue is missing from the offline archive")
        fetch(url, path, validate)
    return validate(path)


def order_date(root, law, calendar, bound, spec, *, offline):
    order = catalogue(root, spec, offline=offline)
    if order["title"] != law["title"] + "の施行期日を定める政令":
        raise ValueError("The title of the order does not designate the referenced law")
    manifest = archive_manifest(root, spec, order, offline=offline)
    xml, source = xml_record(root, spec["witness"], offline=offline)
    document = ET.fromstring(xml).find(".//Law")
    body = document.find("LawBody")
    title = visible(body.find("LawTitle"))
    if title != law["title"] + "施行令":
        raise ValueError("The corroborating decree is not the implementation order of the same law")
    supplement = body.find("SupplProvision")
    locations = [("", "./Paragraph[@Num='1']/ParagraphSentence/Sentence"),
                 ("/Article[1]", "./Article[@Num='1']/Paragraph[@Num='1']/ParagraphSentence/Sentence")]
    candidates = [(level, visible(sentence)) for level, path in locations for sentence in supplement.findall(path)]
    if len(candidates) != 1 or supplement.get("AmendLawNum") is not None:
        raise ValueError("The implementation decree lacks a unique original opening sentence")
    level, line = candidates[0]
    date_clause = PARENTHETICAL_DATE.fullmatch(line)
    if not date_clause:
        raise ValueError("The implementation order has no exact parent-law date")
    day = announcement_date(date_clause[1])
    if not day or not bound["earliest"] <= order["promulgated"] <= day <= bound["latest"]:
        raise ValueError("The witnessed date falls outside the chronological delegation bounds")
    return {"window": fixed_window(day), "statutory_window": bound, "authorizing_sentence": calendar,
            "order": {"id": order["ndl_id"], "law_number": spec["law_number"], "title": order["title"],
                      "promulgated": order["promulgated"], "catalogue": order["sources"], "manifest": manifest},
            "witness": {"xml": source, "title": title, "text": line,
                        "path": f"/Law[1]/LawBody[1]/SupplProvision[1]{level}/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"},
            "status": "date-corroborated-by-implementation-order"}


def parent_calendar(root, docs, spec, *, offline):
    parent_doc, parent = docs[spec["parent"]]
    source = scheduled_source(parent_doc, spec["parent_schedule"])
    if "order" not in spec:
        calendar = extract_schedule(parent_doc, parent["promulgated"])
        general = calendar["general"]
        if (calendar.get("reason") or calendar["exceptions"] or calendar["separate_application"]
                or general["earliest"] != general["latest"]):
            raise ValueError("The referenced law has no unqualified single general date")
        return {"window": general, "source": source, "status": "date-derived-from-promulgated-general-clause"}
    bridge_exception = None
    if "bridge" in spec:
        bridge_doc, bridge = docs[spec["bridge"]]
        parent_text = NUMBER.sub("", source["text"], count=1)
        if parent_text != "この法律は、別に法律で定める日から施行する。":
            raise ValueError("The original statute does not delegate commencement to another Act")
        bridge_text = paragraph(bridge_doc, spec["bridge_schedule"])
        match = re.fullmatch(
            rf"第一条　{re.escape(parent['title'])}（([^（）]+)。以下「([^」]+)」という。）は、"
            rf"([^。]+から施行する。)ただし、\2第({NUM})条の規定は、公布の日から施行する。",
            bridge_text["text"])
        if (not match or law_number_key(match[1]) != parent["law_number"]
                or bridge["promulgated"] != parent["promulgated"]):
            raise ValueError("The commencement bridge does not delegate the same law's general date")
        clause = "この法律は、" + match[3]
        bridge_exception = {"source": bridge_text, "coordinate": ["main", "条", int(number(match[4]))],
                            "window": fixed_window(parent["promulgated"])}
        schedule = bridge_text
    else:
        clause = NUMBER.sub("", source["text"], count=1)
        schedule = source
    bound, separate = day_window(clause, parent["promulgated"])
    if not bound or bound["kind"] != "statutory-deadline" or separate:
        raise ValueError("The delegated general date has no independently parseable bounds")
    refined = order_date(root, parent, schedule, bound, spec["order"], offline=offline)
    return {**refined, "source": source, "bridge_exception": bridge_exception}


def savings_clause(document, spec):
    source = paragraph(document, spec["start"])
    if (not re.fullmatch(rf"第{NUM}条　附則第({NUM})条第一項に規定する.+並びに同条第二項に規定する.+"
                         r"次の各号に掲げる法律の規定にかかわらず、なお従前の例による。", source["text"])):
        raise ValueError("The designated savings clause is missing")
    listed = []
    for at in range(source["paragraph"], len(document.paragraphs)):
        row = paragraph(document, at)
        item = re.fullmatch(rf"({NUM})　(.+)", row["text"])
        if item is None or re.fullmatch(r"[0-9０-９]+", item[1]):
            break
        if int(number(item[1])) != len(listed) + 1:
            raise ValueError("The savings clause has an incomplete list of statutes")
        listed.append(row)
    if sum(row["text"].endswith("　地方自治法") for row in listed) != 1:
        raise ValueError("The savings clause does not uniquely include the Local Autonomy Act")
    conditions = [paragraph(document, anchor) for anchor in spec["conditions"]]
    subject = re.search(rf"附則第({NUM})条第一項", source["text"])
    if (len(conditions) != 2 or not conditions[0]["text"].startswith(f"第{subject[1]}条　この法律の施行の際")
            or conditions[1]["paragraph"] != conditions[0]["paragraph"] + 1
            or not conditions[1]["text"].startswith("２　この法律の施行の際")):
        raise ValueError("The case predicates are not the referenced paragraphs of the same Act")
    return {"announcement": source, "conditions": conditions, "statutes": listed,
            "effect": "prior-law-when-either-predicate-applies",
            "fact_specific_application": "unverified"}


def reviewed_amendment(docs, targets, spec):
    doc, amending = docs[spec["by"]]
    _, amended = docs[spec["amended"]]
    start = doc.at(spec["start"])
    stop = doc.at(spec["stop"]) if spec["stop"] else len(doc.paragraphs)
    if stop <= start + 1:
        raise ValueError("A calendar amendment has an empty reviewed span")
    opening = paragraph(doc, start)
    title = re.escape(amended["title"])
    found = re.fullmatch(rf"(?:第{NUM}条|[0-9０-９]+)　{title}(?:（([^）]+)）)?の一部を次のように改正する。", opening["text"])
    if not found or (found[1] and law_number_key(found[1]) != amended["law_number"]):
        raise ValueError("The amendment publication changes a different legal instrument")
    body = [paragraph(doc, at) for at in range(start + 1, stop)]
    if sha256(json_bytes([opening, *body])).hexdigest() != spec["sha256"]:
        raise ValueError("The source of a reviewed calendar preservation claim differs")
    if (spec["amended"] not in targets or spec["calendar_paths"] != targets[spec["amended"]]
            or not spec["review"].strip()):
        raise ValueError("The reviewed claim does not cover this investigation's protected coordinates")
    return {"amending": amending, "amended": amended["id"], "opening": opening, "body": body,
            "next": paragraph(doc, stop) if stop < len(doc.paragraphs) else None, "review": spec["review"],
            "calendar_paths": spec["calendar_paths"], "span_sha256": spec["sha256"]}


def followup_census(root, docs, law_specs, case, parent_day, target, exceptions, *, offline):
    parent_anchor = case["parent_schedule"]
    targets = {case["parent"]: [parent_anchor], case["child"]: [case["child_schedule"], target["opening"]["anchor"]]}
    if "bridge" in case:
        targets[case["bridge"]] = [case["bridge_schedule"]]
    events, reviews = {}, {}
    for identifier in targets:
        index = catalogue(root, law_specs[identifier], offline=offline)
        entries = [event for event in index["events"] if not event["promulgated"] or event["promulgated"] <= parent_day]
        for event in entries:
            key = identifier, event["related_ndl_id"]
            if not event["promulgated"] or not key[1] or key in events:
                raise ValueError("The pre-commencement amendment catalogue is incomplete or ambiguous")
            events[key] = event
    for spec in case["amendments"]:
        key = spec["amended"], spec["by"]
        if key not in events or key in reviews:
            raise ValueError("The reviewed amendment does not have one matching pre-commencement catalogue event")
        review = reviewed_amendment(docs, targets, spec)
        if docs[spec["by"]][1]["promulgated"] != events[key]["promulgated"]:
            raise ValueError("The amendment publication and relation event disagree")
        review["catalogue_event"] = events[key]
        if spec["by"] == case["child"]:
            position = review["opening"]["paragraph"] - 1
            coordinate = read_clause(docs[spec["by"]][0], position, review["opening"])
            review["coordinate"] = list(coordinate)
            review["window"] = select(fixed_window(parent_day), coordinate, exceptions)
        reviews[key] = review
    if events.keys() != reviews.keys():
        raise ValueError("A pre-commencement catalogue event has not been checked")
    return list(reviews.values())


def evaluate(root, history, earlier, previous, recipe, *, offline):
    if any(report["law"] != LAW for report in (history, earlier, previous)):
        raise ValueError("Expected the Local Autonomy Act histories")
    entries = {entry["ndl_id"]: entry for entry in history["amendments"]}
    early = {row["id"]: row for row in earlier["records"]}
    priority = set(previous["priority_untouched_by_this_audit"])
    if not priority <= early.keys():
        raise ValueError("The early commencement evidence lacks the priority cohort")
    law_specs = {row["id"]: row for row in recipe["laws"]}
    if len(law_specs) != len(recipe["laws"]):
        raise ValueError("Duplicate legal identity in the review")
    docs = {identifier: archived_act(root, row, entries, offline=offline) for identifier, row in law_specs.items()}
    cases = {}
    for case in recipe["cases"]:
        identifier = case["child"]
        if identifier not in priority or identifier in cases or case["parent"] == identifier:
            raise ValueError("The linked commencement review does not identify a unique unsettled law")
        if case.get("bridge") in (identifier, case["parent"]):
            raise ValueError("The commencement bridge must be an independent enactment")
        doc, source = docs[identifier]
        parent = docs[case["parent"]][1]
        parent_evidence = parent_calendar(root, docs, case, offline=offline)
        earliest = parent_evidence["window"]["earliest"]
        if earliest < source["promulgated"]:
            raise ValueError("This audit requires a forward-only inherited date")
        schedule = scheduled_source(doc, case["child_schedule"])
        if schedule != early[identifier]["schedule"]["source"]:
            raise ValueError("The audited schedule differs from the prior evidence")
        alias = paragraph(doc, case["alias"]) if "alias" in case else None
        exceptions = linked_clause(schedule, parent, source["promulgated"], alias)
        footprint = target_region(doc, entries[identifier], case["target"])
        window = select(parent_evidence["window"], footprint["coordinate"], exceptions)
        if not window or window["latest"] >= earlier["definition"]["commencement"]:
            raise ValueError("The target has an unresolved exception or reaches the definition's commencement")
        followup = followup_census(root, docs, law_specs, case, parent_evidence["window"]["latest"], footprint,
                                   exceptions, offline=offline)
        savings = savings_clause(doc, case["savings"]) if "savings" in case else None
        cases[identifier] = {"source": source, "parent": parent, "parent_calendar": parent_evidence,
                             "bridge": docs[case["bridge"]][1] if "bridge" in case else None,
                             "schedule": schedule, "alias": alias, "exceptions": exceptions,
                             "resolved_window": window, "target": footprint, "followup_amendments": followup,
                             "savings_clause": savings}
    return {"law": LAW, "definition": earlier["definition"], "cases": cases,
            "counts": {"priority_input": len(priority), "dated": len(cases),
                       "pre_commencement_amendment_pairs": sum(len(row["followup_amendments"]) for row in cases.values()),
                       "original_order_not_reproduced": sum("order" in row["parent_calendar"] for row in cases.values()),
                       "prior_law_savings_clauses": sum(row["savings_clause"] is not None for row in cases.values())},
            "priority_remaining": sorted(priority - cases.keys()),
            "unverified": ["text-of-the-signed-delegated-orders", "historical-text-after-commencement",
                           "exhaustive-later-authority-search", "fact-specific-transitional-application",
                           "complete-citation-date-text"]}


def generate(report):
    bindings, statements = {}, []

    def cert(binding, proposition, proof="rfl"):
        key = sha256(json_bytes(binding)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate linked commencement evidence")
        bindings[key] = binding
        statements.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    def interval(window):
        return f"⟨{date_key(window['earliest'])}, {date_key(window['latest'])}⟩"

    def address(coordinate):
        area, unit, n = coordinate
        return f"⟨{str(area == 'supplement').lower()}, {str(unit == '項').lower()}, {n}⟩"

    def exception(row):
        return f"⟨{address(row['coordinate'])}, {str(row['partial']).lower()}, {interval(row['window'])}⟩"

    def select_date(calendar, rules, subject):
        selection = lean_list(rules, exception)
        return f"select {interval(calendar)} {address(subject)} {selection}"

    threshold = date_key(report["definition"]["commencement"])
    for case in report["cases"].values():
        calendar = case["parent_calendar"]
        general = calendar["window"]
        scope = {"child": case["source"]["publication"], "parent": case["parent"]["publication"]}
        if "order" in calendar:
            issuing = date_key(calendar["order"]["promulgated"])
            observed = date_key(general["earliest"])
            cert({**scope, "kind": "corroborating-date-within-delegated-window",
                  "authority": calendar["authorizing_sentence"], "order": calendar["order"]["manifest"],
                  "implementation_witness": calendar["witness"]},
                 f"corroboratedDate {interval(calendar['statutory_window'])} {issuing} {observed} = some {interval(general)}")
        if calendar.get("bridge_exception"):
            rule = {**calendar["bridge_exception"], "partial": False}
            selection = select_date(general, [rule], rule["coordinate"])
            cert({**scope, "kind": "bridge-preserves-earlier-selected-article-date", "source": rule["source"]},
                 f"{selection} = some {interval(rule['window'])}")
        issuer = date_key(case["source"]["promulgated"])
        cert({**scope, "kind": "forward-commencement-reference", "source": case["schedule"], "alias": case["alias"]},
             f"inherit {issuer} {interval(general)} = some {interval(general)}")
        target = case["target"]
        selection = select_date(general, case["exceptions"], target["coordinate"])
        cert({**scope, "kind": "date-selected-for-local-autonomy-act-amendment", "source": target["opening"],
              "calendar": case["schedule"]}, f"{selection} = some {interval(case['resolved_window'])}")
        cert({**scope, "kind": "selected-date-ends-before-definition"},
             f"JPVerify.EnactedCommencement.endsBefore {threshold} ({selection}) = true")
        articles = lean_list(target["articles"], lambda item: str(item[0]))
        ranges = lean_list(target["ranges"], lambda pair: f"({pair[0][0]}, {pair[1][0]})")
        cert({**scope, "kind": "direct-amendment-excludes-article-two",
              "source": target["opening"], "body_sha256": sha256(json_bytes(target["body"])).hexdigest()},
             f"JPVerify.AmendmentScope.reaches 2 {articles} {ranges} = false")
        for followup in case["followup_amendments"]:
            if "window" not in followup or followup["window"] is None:
                continue
            selection = select_date(general, case["exceptions"], followup["coordinate"])
            cert({**scope, "kind": "date-selected-for-amendment-of-referenced-act", "source": followup["opening"]},
                 f"{selection} = some {interval(followup['window'])}")
        if case["savings_clause"]:
            clause = case["savings_clause"]
            since = date_key(case["resolved_window"]["earliest"])
            source = clause["announcement"]
            cert({**scope, "kind": "savings-clause-preserves-prior-law-under-stated-facts", "source": source,
                  "conditions": clause["conditions"]},
                 f"∀ query, regime {since} query (some true) = Regime.prior", f"keeps_prior {since}")
            cert({**scope, "kind": "unresolved-facts-remain-unresolved-on-commencement", "source": source},
                 f"regime {since} {since} none = Regime.unresolved")
    header = ("import JPVerify.LinkedCommencement\nimport JPVerify.AmendmentScope\n"
              "open JPVerify.LinkedCommencement\n" f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "earlier", "previous", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    payloads = {name: getattr(args, name).read_bytes() for name in ("historical", "earlier", "previous", "review")}
    report = evaluate(args.data, *(json.loads(payload) for payload in payloads.values()), offline=args.offline)
    report["inputs"] = {name: sha256(payload).hexdigest() for name, payload in payloads.items()}
    raw, (source, bindings) = json_bytes(report), generate(report)
    kernel_paths = ("lean-toolchain", "JPVerify/LinkedCommencement.lean", "JPVerify/EnactedCommencement.lean",
                    "JPVerify/CommencementSchedule.lean", "JPVerify/AmendmentScope.lean")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest()
                                             for path in kernel_paths}})
    outputs = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("The linked commencement evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "LinkedCommencementCertificates.lean"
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
