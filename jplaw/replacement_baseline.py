"""Check historical paragraph slices anchored to a later enacted insertion."""
import argparse
from collections import defaultdict
from calendar import monthrange
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_graph import NEXT_HEADING, numbered_footprint, printed
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactment_replay import load_document, parse_printed_article
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .ndl_history import law_number_key, lookup
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.ReplacementBaselineCertificates"
CLAUSES = re.compile(rf"(附則)?({NUM}(?:・{NUM})*)条による改正〕$")
LEAD = re.compile(rf"第({NUM})条　(.+)の一部を次のように改正する。")
LIST_LEAD = re.compile(rf"第({NUM})条　次に掲げる法律の規定中「.+」を「.+」に改める。")
LISTED = re.compile(rf"{NUM}　(.+)（([^（）]+)）(第{NUM}条.+)")
NESTED_EDIT = re.compile(
    rf"第({NUM})条第({NUM})項第({NUM})号中「([^」]+)」を「([^」]+)」に改め、"
    r"同号[イロハニホヘト]中「[^」]+」を「[^」]+」に、「[^」]+」を「[^」]+」に改める。"
)
COMMENCEMENT = re.compile(rf"第一条　この法律は、公布の日から起算して({NUM})月を超えない"
                         r"範囲内において政令で定める日から施行する。")
CHAPTER_ADDITION = re.compile(
    rf"第({NUM})章を第({NUM})章とし、同章の次に次の一章を加える。"
)
CHAPTER_HEADING = re.compile(rf"^第({NUM})章　")
SECTION_HEADING = re.compile(rf"^第({NUM})節　")


def numeral(text):
    return int(number(text))


def catalogue_clauses(event):
    match = CLAUSES.search(event["note"])
    if match is None:
        raise ValueError(f"Unparsed NDL amendment clauses: {event['note']}")
    clauses = [(bool(match[1]), numeral(n)) for n in match[2].split("・")]
    if len(set(clauses)) != len(clauses):
        raise ValueError("Duplicate NDL amendment clause")
    return clauses


def text_at(document, anchor):
    return printed(document.paragraphs[document.at(anchor)][1])


def commencement_bound(promulgated, statement):
    match = COMMENCEMENT.fullmatch(statement)
    if match is None:
        raise ValueError("Unsupported commencement clause or unreviewed exception")
    start = date.fromisoformat(promulgated)
    year, month = divmod(start.year * 12 + start.month - 1 + numeral(match[1]), 12)
    return date(year, month + 1, min(start.day, monthrange(year, month + 1)[1])).isoformat()


def qualification(document, anchor, title, num, alias):
    text = text_at(document, anchor)
    match = re.search(re.escape(title) + r"（([^。；）]+)(?:。([^）]+))?）", text)
    if not match or law_number_key(match[1]) != law_number_key(num):
        raise ValueError(f"Source does not qualify the amendment target at {anchor}")
    if alias != title and f"「{alias}」という。" not in (match[2] or ""):
        raise ValueError(f"Source does not define the amendment alias at {anchor}")
    return [anchor, match[0]]


def region(document, spec, event, target_title, target_number):
    first = document.at(spec["start"])
    last = document.at(spec["stop"]) if spec["stop"] else len(document.paragraphs)
    if first + 1 >= last:
        raise ValueError("Incomplete amendment block")
    following = document.paragraphs[last] if spec["stop"] else None
    if following and not NEXT_HEADING.fullmatch(printed(following[1])):
        heading = printed(following[1])
        if not (re.fullmatch(r"[CD]B\d+", following[0] or "") and re.fullmatch(r"（[^（）]+）", heading)
                and heading == spec.get("reviewed_following_heading")):
            raise ValueError("Amendment block ends inside an instruction")
    block = [(anchor, printed(raw)) for anchor, raw in document.paragraphs[first:last]]
    supplemental = any(printed(t) == "附　則" for _, t in document.paragraphs[:first])
    clause = supplemental, spec["clause"]
    if clause not in catalogue_clauses(event):
        raise ValueError("Amendment clause differs from the NDL note")
    opening = block[0][1]
    witness = None
    if spec.get("listed"):
        lead = LIST_LEAD.fullmatch(opening)
        entries = [LISTED.fullmatch(line) for _, line in block[1:]]
        if any(entry is None for entry in entries):
            raise ValueError("Incomplete listed-target instruction")
        chosen = [
            (anchor, entry[3]) for (anchor, _), entry in zip(block[1:], entries, strict=True)
            if entry[1] == target_title and law_number_key(entry[2]) == law_number_key(target_number)
        ]
        if [anchor for anchor, _ in chosen] != [spec["listed"]]:
            raise ValueError("Listed law number or title differs")
        body = chosen
    else:
        lead = LEAD.fullmatch(opening)
        if lead is None:
            raise ValueError(f"Unsupported enactment instruction: {opening}")
        named = re.fullmatch(re.escape(target_title) + r"（(.+)）", lead[2])
        if not (named and law_number_key(named[1]) == law_number_key(target_number)):
            if not spec.get("qualification"):
                raise ValueError(f"Missing qualified amendment target: {opening}")
            witness = qualification(document, spec["qualification"], target_title, target_number, lead[2])
        body = block[1:]
    if not lead or numeral(lead[1]) != clause[1]:
        raise ValueError(f"Amendment clause number differs at {spec['start']}: {opening}")
    return clause, body, {
        "clause": list(clause), "publication_id": event["related_ndl_id"],
        "target_ndl_id": spec["target_ndl_id"], "source_opening": block[0], "following_heading": following,
        "block_paragraphs": len(block), "block_sha256": sha256(json_bytes(block)).hexdigest(),
        "qualification": witness, "listed_source": dict(block).get(spec.get("listed")),
    }


def projection(block, watch, spec):
    # Explicitly bind any candidate excluded by review to the complete official line.
    exclusions = {row["sha256"]: row for row in spec.get("other_law_spans", [])}
    if len(exclusions) != len(spec.get("other_law_spans", [])):
        raise ValueError("Duplicate reviewed exclusion")
    seen = defaultdict(int)
    accepted, removed, edits = [], [], []
    for anchor, line in block:
        if anchor and anchor == spec.get("paragraph_edit"):
            match = NESTED_EDIT.fullmatch(line)
            if match is None or numeral(match[1]) != watch[0]:
                raise ValueError("Unsupported paragraph-local amendment")
            edits.append({"anchor": anchor, "line": line, "address": list(map(numeral, match.group(1, 2, 3))),
                          "old": match[4], "new": match[5]})
            continue
        key = sha256(line.encode()).hexdigest()
        if key not in exclusions:
            accepted.append((anchor, line))
            continue
        row = exclusions[key]
        if (row["anchor"] != anchor or not row["scope"] or
                not numbered_footprint([(anchor, line)], []).reaches(watch[0])):
            raise ValueError("Unbound reviewed other-law span")
        seen[key] += 1
        removed.append({"anchor": anchor, "text": line, "sha256": key, "scope": row["scope"]})
    if any(seen[k] != row["count"] for k, row in exclusions.items()):
        raise ValueError("Reviewed other-law span occurrence differs")
    if spec.get("paragraph_edit") and len(edits) != 1:
        raise ValueError("Missing paragraph-local amendment")
    footprint = numbered_footprint(accepted, [])
    if footprint.reaches(watch[0]) or any(
            edit["address"][0] == watch[0] and watch[1] in (0, edit["address"][1]) for edit in edits):
        raise ValueError("An amendment may affect the watched provision")
    return {"protected": list(watch), "candidate_articles": list(footprint.articles),
            "candidate_ranges": [list(span) for span in footprint.ranges], "paragraph_edits": edits,
            "other_law_spans": removed}


def comparison_units(raw, article, paragraph, control):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    path, = [path for path, node in nodes.items() if "/MainProvision[1]/" in path
             and node == ("Article", str(article), 0, 0, 0)]
    paragraph_path = f"{path}/Paragraph[{paragraph}]"
    prefix = paragraph_path + "/"
    if nodes[paragraph_path][:2] != ("Paragraph", str(paragraph)):
        raise ValueError("Unexpected comparison paragraph numbering")
    primary = []
    for p, text in sentences.items():
        if p.startswith(prefix):
            m = re.fullmatch(r"ParagraphSentence\[1\]/Sentence\[(\d+)\]", p[len(prefix):])
            if m is None or int(m[1]) != len(primary) + 1 or any(nodes[p][2:]):
                raise ValueError("Unsupported comparison shape for the recovered paragraph")
            primary.append([p, text])
    if not primary:
        raise ValueError("No comparison sentence")
    cp, ci = control
    item_path = f"{path}/Paragraph[{cp}]/Item[{ci}]"
    if (nodes[f"{path}/Paragraph[{cp}]"][:2] != ("Paragraph", str(cp)) or
            nodes[item_path][:2] != ("Item", str(ci))):
        raise ValueError("Unexpected comparison control numbering")
    control_path = f"{item_path}/ItemSentence[1]/Sentence[1]"
    return primary, (control_path, sentences[control_path])


def insertion(document, spec, body, article, paragraph):
    start = document.at(spec["directive"])
    chapter = document.at(spec["chapter"])
    section = document.at(spec["section"])
    first = document.at(spec["paragraph"])
    stop = document.at(spec["paragraph_stop"])
    directive = text_at(document, spec["directive"])
    chapter_text = text_at(document, spec["chapter"])
    match = CHAPTER_ADDITION.fullmatch(directive)
    chapter_number = CHAPTER_HEADING.match(chapter_text)
    body_anchors = {anchor for anchor, _ in body}
    next_chapter = next((i for i in range(chapter + 1, len(document.paragraphs))
                         if CHAPTER_HEADING.match(printed(document.paragraphs[i][1]))), len(document.paragraphs))
    sections = [i for i in range(chapter + 1, first)
                if SECTION_HEADING.match(printed(document.paragraphs[i][1]))]
    if (match is None or numeral(match[2]) != numeral(match[1]) + 1 or
            chapter_number is None or numeral(chapter_number[1]) != numeral(match[2]) + 1 or
            not start + 1 == chapter < section < first < stop <= next_chapter or
            not sections or sections[-1] != section or
            not all(spec[k] in body_anchors for k in ("directive", "chapter", "section", "paragraph", "paragraph_stop"))):
        raise ValueError("Article is not bound to the enacted chapter insertion")
    original = parse_printed_article(document.section(spec["paragraph"], spec["paragraph_stop"]), article)
    unit = original[article, paragraph, 0]
    if len(original) != 1:
        raise ValueError("Reviewed historical insertion must isolate one paragraph")
    return {"directive": [spec["directive"], directive], "chapter": [spec["chapter"], chapter_text],
            "section": [spec["section"], text_at(document, spec["section"])], "paragraph": unit}


def audit(root, review, ndl, *, offline):
    ((catalog, citation),) = [(catalog, ref) for law, catalog, ref in cohort(ndl)
                              if law == review["law"]]
    article, paragraph = review["address"]
    if (catalog["ndl_id"] != review["ndl_id"] or
            law_number_key(catalog["announcement"]) != law_number_key(review["law_number"]) or
            citation["address"] != [str(article), str(paragraph), ""]):
        raise ValueError("Unexpected historical citation or law identity")
    current_index = lookup(root, law_number_key(review["law_number"]), offline=offline)
    if [row for row in current_index["matches"] if row["ndl_id"] == catalog["ndl_id"]] != [catalog]:
        raise ValueError("Archived NDL index differs from the cited inventory")
    raw, comparison = xml_record(root, review["comparison"], offline=offline)
    if (comparison["revision"].split("_", 1)[0] != review["law"] or
            law_number_key(comparison["law_number"]) != law_number_key(review["law_number"])):
        raise ValueError("Comparison XML identifies another law")
    _, citation_xml = xml_record(root, {"revision": citation["revision"], "sha256": citation["source_sha256"]},
                                 offline=offline)
    if citation_xml["date"] != citation["asof"]:
        raise ValueError("Citation date differs from citing XML")
    verify_source_spans(root, [citation], explicit_addresses=True)

    events = [event for event in catalog["events"]
              if not event["promulgated"] or event["promulgated"] <= comparison["date"]]
    keyed = {event["related_ndl_id"]: event for event in events}
    baseline_id = review["insertion"]["publication_id"]
    if (len(keyed) != len(events) or set(keyed) != review["publications"].keys() or
            any(not event["promulgated"] for event in events)):
        raise ValueError("Reviewed publications do not cover every dated NDL event")
    baseline_day = keyed[baseline_id]["promulgated"]
    if any(event["promulgated"] < baseline_day for event in events):
        raise ValueError("Earlier amendment could have a deferred effect")
    documents = {}
    for key, spec in review["publications"].items():
        event = keyed[key]
        law_num = re.search(r"法律第(\d+)号$", law_number_key(event["announcement"]))
        if not law_num or not spec["url"].endswith(event["promulgated"].replace("-", "") +
                                                  f"{int(law_num[1]):03d}.htm"):
            raise ValueError(f"House URL differs from official publication number or date: {key}")
        documents[key] = load_document(root, spec, offline=offline)

    configs = {(row["publication_id"], row["clause"]): row for row in review["regions"]}
    if len(configs) != len(review["regions"]):
        raise ValueError("Duplicate reviewed amendment clause")
    expected = {(key, clause) for key, event in keyed.items() for _, clause in catalogue_clauses(event)}
    if configs.keys() != expected:
        raise ValueError("Reviewed regions do not cover every NDL amendment clause")

    scope_checks = []
    base = None
    for (key, _), row in sorted(configs.items(), key=lambda item: (keyed[item[0][0]]["promulgated"], item[0])):
        target_id = row["target_ndl_id"]
        event = keyed[key]
        if target_id == catalog["ndl_id"]:
            if event["relation"] != "改正":
                raise ValueError("Unexpected direct amendment relation")
            title, num = catalog["title"], catalog["announcement"]
            watched = [(None, (article, paragraph))]
        else:
            if (target_id not in keyed or key == target_id or
                    keyed[target_id]["promulgated"] >= event["promulgated"]):
                raise ValueError("Unknown or unordered indirect amendment target")
            title, num = documents[target_id][0].title.strip(), keyed[target_id]["announcement"]
            watched = [(list(clause), (clause[1], 0)) for clause in catalogue_clauses(keyed[target_id])]
        doc, _ = documents[key]
        clause, body, record = region(doc, row, event, title, num)
        record["catalog_event"] = event
        if key == baseline_id:
            if base is not None or target_id != catalog["ndl_id"] or clause[0]:
                raise ValueError("Unexpected insertion amendment target")
            base = {**record, **insertion(doc, review["insertion"], body, article, paragraph)}
        else:
            if not row["scope_review"]:
                raise ValueError("Missing amendment scope review")
            for target_clause, watch in watched:
                try:
                    candidate = projection(body, watch, row)
                except ValueError as error:
                    raise ValueError(f"{key}:{row['start']} {error}") from error
                scope_checks.append({**record, **candidate, "target_clause": target_clause,
                                     "scope_review": row["scope_review"]})

    anchor = review["insertion"]["commencement"]
    baseline_document = documents[baseline_id][0]
    declaration = text_at(baseline_document, anchor)
    if not any(printed(line) == "附　則" for _, line in baseline_document.paragraphs[:baseline_document.at(anchor)]):
        raise ValueError("Commencement declaration is outside supplementary provisions")
    bound = commencement_bound(baseline_day, declaration)
    comparison_text, (control_path, control_text) = comparison_units(raw, article, paragraph, review["control"]["address"])
    combined = "".join(text for _, text in comparison_text)
    if base["paragraph"]["text"] != combined or not bound <= citation["asof"] <= comparison["date"]:
        raise ValueError("Inserted paragraph differs from comparator or is outside the date window")

    edits = [edit for row in scope_checks for edit in row["paragraph_edits"]]
    control, = edits
    source_anchor = review["control"]["before"]
    before = text_at(baseline_document, source_anchor)
    marker, separator, before = before.partition("　")
    cp, ci = review["control"]["address"]
    if (source_anchor not in {a for a, _ in baseline_document.section(
            review["insertion"]["paragraph"], review["control"]["article_stop"])} or
            not separator or numeral(marker) != ci or control["address"] != [article, cp, ci] or
            before.count(control["old"]) != 1 or control["old"] == control["new"]):
        raise ValueError("Original changed-item control is unbound")
    left, right = before.split(control["old"])
    if left + control["new"] + right != control_text:
        raise ValueError("Known changed item differs from independent comparison XML")
    return {
        "law": review["law"], "ndl_id": catalog["ndl_id"], "status": "paragraph-slice-reconstructed",
        "address": review["address"], "citation": citation, "citation_xml": citation_xml, "ndl_index": catalog["sources"],
        "publications": {key: source for key, (_, source) in documents.items()},
        "insertion": base, "commencement_clause": [anchor, declaration], "commenced_by": bound,
        "scope_checks": scope_checks, "comparison_xml": comparison, "comparison_sentences": comparison_text,
        "control": {**control, "original_anchor": source_anchor, "comparison_path": control_path,
                    "left": left, "right": right, "before": before, "after": control_text},
        "text": combined, "legal_applicability": "unverified",
    }


def generate(report):
    statements, bindings = [], {}

    def add(binding, proposition, proof):
        identifier = sha256(json_bytes(binding)).hexdigest()
        statements.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n#print axioms cert_{identifier}")
        bindings[identifier] = binding

    def pair(span):
        return f"({span[0]}, {span[1]})"

    def edit_pair(edit):
        article, paragraph, _ = edit["address"]
        return f"({article}, some {paragraph})"

    def day(iso):
        return iso.replace("-", "")

    for row in report["scope_checks"]:
        binding = {"kind": "scope-separation", "publication_id": row["publication_id"],
                   "opening_anchor": row["source_opening"][0], "target_ndl_id": row["target_ndl_id"],
                   "target_clause": row["target_clause"],
                   "source_block_sha256": row["block_sha256"]}
        articles = lean_list(row["candidate_articles"], str)
        ranges = lean_list(row["candidate_ranges"], pair)
        edits = lean_list(row["paragraph_edits"], edit_pair)
        add(binding, f"clear {pair(row['protected'])} {articles} {ranges} {edits} = true", "rfl")

    ref = report["citation"]
    observed = lean_string("".join(text for _, text in report["comparison_sentences"]))
    published = lean_string(report["insertion"]["paragraph"]["text"])
    binding = {"kind": "historical-paragraph", "law": report["law"], "address": report["address"],
               "source": [ref["revision"], ref["path"], ref["span"]],
               "comparison": [report["comparison_xml"]["revision"], [p for p, _ in report["comparison_sentences"]]]}
    add(binding, f"recovered {day(report['commenced_by'])} {day(ref['asof'])} "
        f"{day(report['comparison_xml']['date'])} {published} {observed}", "⟨by decide, by decide, rfl⟩")

    control = report["control"]
    binding = {"kind": "changed-item-control", "amendment_anchor": control["anchor"],
               "original_anchor": control["original_anchor"], "comparison_path": control["comparison_path"]}
    left, old, new, right, before, after = [lean_string(control[k])
                                            for k in ("left", "old", "new", "right", "before", "after")]
    add(binding, f"{left} ++ {old} ++ {right} = {before} ∧ {left} ++ {new} ++ {right} = {after} "
        f"∧ {before} ≠ {after}", "⟨rfl, rfl, by decide⟩")
    header = ("import JPVerify.ReplacementBaseline\nopen JPVerify.ReplacementBaseline\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n")
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {"review": args.review.read_bytes(), "ndl_report": args.ndl_report.read_bytes()}
    report = audit(args.data, *(json.loads(raw) for raw in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in inputs.items()}
    raw = json_bytes(report)
    source, bindings = generate(report)
    manifest = json_bytes({
        "report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
        "predicates": {name: digest(Path(f"JPVerify/{name}.lean"))
                       for name in ("AmendmentScope", "ReplacementBaseline")},
        "namespace": NAMESPACE, "bindings": bindings,
    })
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Replacement baseline artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ReplacementBaselineCertificates.lean"
        path.write_bytes(source)
        ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"1 recovered historical citation; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
