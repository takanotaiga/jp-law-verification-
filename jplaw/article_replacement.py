"""Compare a chapter replacement with a later edition and check reviewed amendment scopes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_graph import NEXT_HEADING, numbered_footprint, printed
from .amendment_inventory import audit as inventory_audit
from .audit import independent
from .cite import NUM, number
from .dated_enactment import comparison_articles, text_matrix, xml_record
from .enactment_replay import parse_printed_article
from .enactments import cohort, house_document
from .history_target_refresh import verify_source_spans
from .ndl_history import announcement_date, law_number_key, lookup
from .predecessor_scope import predecessor_checks
from .prove import check, lean_list, lean_string
from .replacement_baseline import catalogue_clauses, qualification, text_at
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.ArticleReplacementCertificates"
AMENDMENT = re.compile(rf"第({NUM})条　([^（]+)(?:（([^（）]+)）)?の一部を次のように改正する。")
SUPPLEMENT_PARAGRAPH = re.compile(rf"({NUM})　([^（]+)（([^（）]+)）の一部を次のように改正する。")
OLD_ARTICLE_RANGE = re.compile(rf"第({NUM})条(?:ノ{NUM})*乃至第({NUM})条(?:ノ{NUM})*")


def source_block(document, spec, title, law_num, clause):
    first = document.at(spec["start"])
    last = document.at(spec["stop"]) if spec.get("stop") else len(document.paragraphs)
    if first + 1 >= last:
        raise ValueError("Incomplete source block")
    opening = text_at(document, spec["start"])
    match = (SUPPLEMENT_PARAGRAPH if spec.get("paragraph") else AMENDMENT).fullmatch(opening)
    if not match or int(number(match[1])) != clause:
        raise ValueError(f"Unexpected amendment clause at {spec['start']}")
    if match[2] not in {title, title.replace("担保付", "担保附")}:
        raise ValueError("Amendment instrument differs from the expected law title")
    witness = None
    if match[3]:
        if law_number_key(match[3]) != law_number_key(law_num):
            raise ValueError("Amendment instrument differs from the expected law number")
    elif spec.get("qualification"):
        witness = qualification(document, spec["qualification"], match[2], law_num, match[2])
    else:
        raise ValueError("An unqualified legal name needs a source witness")
    supplement = any(printed(line) == "附　則" for _, line in document.paragraphs[:first])
    if supplement != spec.get("supplement", False):
        raise ValueError("Source amendment is in another structural division")
    following = document.paragraphs[last] if spec.get("stop") else None
    if following and not NEXT_HEADING.fullmatch(printed(following[1])):
        raise ValueError("Amendment block ends inside an instruction")
    body = [(a, printed(t)) for a, t in document.paragraphs[first + 1:last]]
    return {"opening": [spec["start"], opening], "following": following, "body": body,
            "qualification": witness, "clause": clause, "supplement": supplement}


def assert_date_link(document, spec, law_name, watched):
    start = document.at(spec["commencement"])
    first = printed(document.paragraphs[start][1])
    if first != f"この法律は、{law_name}の施行の日から施行する。ただし、次の各号に掲げる規定は、当該各号に定める日から施行する。":
        raise ValueError("Unexpected commencement link or exception form")
    if not any(printed(t) == "附　則" for _, t in document.paragraphs[:start]):
        raise ValueError("Commencement link is outside supplementary provisions")
    exceptions = []
    for ordinal, (a, text) in enumerate(document.paragraphs[start + 1:], 1):
        line = printed(text)
        indexed = re.match(rf"^({NUM})　", line)
        if indexed:
            if int(number(indexed[1])) != ordinal:
                raise ValueError("Unordered commencement exception list")
            exceptions.append([a, line])
        elif start + ordinal != len(document.paragraphs) - 1 or not re.fullmatch(r"（.+大臣署名）", line):
            raise ValueError("Unreviewed material follows commencement exceptions")
    if not exceptions or numbered_footprint(exceptions, []).reaches(watched):
        raise ValueError("A commencement exception may affect the amended clause")
    return {"general_clause": [spec["commencement"], first], "exception_clauses": exceptions}


def linked_date(root, spec, *, offline):
    raw, seal = xml_record(root, spec["xml"], offline=offline)
    if law_number_key(seal["law_number"]) != law_number_key(spec["law_number"]):
        raise ValueError("Date source identifies another law")
    _, _, sentences = independent(raw)
    statement = sentences[spec["commencement_path"]]
    if seal["revision"].endswith("_000000000000000"):
        law = spec["names_law"]
        named = sentences[spec["qualification_path"]]
        if f"{law}（{spec['target_law_number']}）" not in named or (
                statement != f"この府令は、{law}の施行の日から施行する。"):
            raise ValueError("Original ordinance does not attest the named law's date")
    else:
        law = spec["names_law"]
        named = None
        actual = re.fullmatch(rf"この政令は、{re.escape(law)}の施行の日（(.+日)）から施行する。", statement)
        if actual is None or announcement_date(actual[1]) != seal["date"]:
            raise ValueError("Cabinet order statement and revision date differ")
    return {"source": seal, "date": seal["date"], "commencement_path": spec["commencement_path"],
            "statement": statement, "qualification_path": spec.get("qualification_path"), "qualification": named}


def scopes(body, protected):
    normalized = [(a, text.replace("條", "条")) for a, text in body]
    footprint = numbered_footprint(normalized, [])
    old_ranges = {(int(number(m[1])), int(number(m[2]))) for _, text in normalized
                  for m in OLD_ARTICLE_RANGE.finditer(text)}
    if any(lo > hi for lo, hi in old_ranges):
        raise ValueError("Reversed historical article range")
    ranges = sorted(set(footprint.ranges) | old_ranges)
    if footprint.reaches(protected) or any(lo <= protected <= hi for lo, hi in old_ranges):
        raise ValueError(f"Explicit amendment range may reach Article {protected}")
    if any(re.match(rf"^(?:本則[中をヲ]|附則[中をヲ]|第{NUM}[章節款][中をヲ]|(?:この法律|本法)[中をヲ])", t)
           for _, t in normalized):
        raise ValueError("Unscoped chapter or whole-law edit")
    return {"protected_article": protected, "candidate_articles": list(footprint.articles),
            "candidate_ranges": [list(pair) for pair in ranges]}


def indirect_scope(src, parent, parent_block, mechanism, article):
    if mechanism == "supplement-paragraph-deletion":
        match = re.fullmatch(
                rf"附則第({NUM})項から第({NUM})項までを削り、附則第一項の見出し及び項番号を削る。",
                src["body"][0][1]) if len(src["body"]) == 1 else None
        if (match is None or not parent_block["supplement"] or
                not int(number(match[1])) <= parent_block["clause"] <= int(number(match[2]))):
            raise ValueError("Unsupported repeal of a prior amendment instruction")
        projected = parent_block["body"]
        watched = article
    elif mechanism == "disjoint-supplementary-articles":
        projected = [(a, t) for a, t in src["body"] if "附則" in t]
        if (not parent_block["supplement"] or not projected or
                any(not t.startswith("附則第") for _, t in projected) or
                projected != src["body"][-len(projected):]):
            raise ValueError("Amendment does not identify a separable supplementary block")
        watched = parent_block["clause"]
    elif mechanism == "disjoint-parent-articles":
        projected = src["body"]
        watched = parent_block["clause"]
    else:
        raise ValueError("Unknown mechanism for indirect amendment scope")
    return {"mechanism": mechanism, "parent": parent, "parent_block": parent_block,
            **scopes(projected, watched)}


def reviewed_predecessors(ledger, before, closed):
    predecessors = {r["law_number"]: r for r in ledger["records"] if r["earliest_label"] < before}
    if not closed.keys() <= predecessors.keys():
        raise ValueError("Reviewed predecessor is missing from the union")
    return [{"law_number": key, "state": closed.get(key, "needs-amendment-scope-or-effective-date"),
             "inventory_status": r["inventory_status"]} for key, r in predecessors.items()]


def audit(root, ndl, spec, *, offline, legacy_report=None, predecessor_review=None):
    ledger = inventory_audit(root, ndl, spec, offline=offline)
    ((catalogue, cite),) = [(c, r) for law, c, r in cohort(ndl) if law == ledger["law"]]
    address = spec["address"]
    article, paragraph = address
    if cite["address"] != [str(article), str(paragraph), ""]:
        raise ValueError("Citation does not identify the reviewed provision")
    raw, comparator = xml_record(root, spec["comparison"], offline=offline)
    _, citing = xml_record(root, {"revision": cite["revision"], "sha256": cite["source_sha256"]}, offline=offline)
    if citing["date"] != cite["asof"]:
        raise ValueError("Citation date differs from citing XML")
    verify_source_spans(root, [cite], explicit_addresses=True)
    root_number = catalogue["announcement"]
    root_title = catalogue["title"]
    events = {row["related_ndl_id"]: row for row in catalogue["events"]
              if row["promulgated"] and row["promulgated"] <= comparator["date"]}

    documents = {}
    for key, publication in spec["publications"].items():
        law_num = law_number_key(publication["law_number"])
        record, = [m for m in lookup(root, law_num, offline=offline)["matches"] if m["ndl_id"] == key]
        doc, source = house_document(root, publication["url"], expected=publication["sha256"], offline=offline,
                                     expanded_layout=True)
        if source["url"].replace("https://", "http://", 1) not in {
                link["url"].replace("https://", "http://", 1) for link in record["links"]}:
            raise ValueError(f"House source is not linked to its NDL act: {key}")
        if key in events and law_num != law_number_key(events[key]["announcement"]):
            raise ValueError(f"Related act number differs: {key}")
        documents[key] = (doc, {**source, "law_number": law_num, "ndl_links_source": record["sources"]["links"]})

    base_spec = spec["replacement"]
    old_spec = spec["earlier_replacement"]
    base_key, old_key = base_spec["publication"], old_spec["publication"]
    base_doc, old_doc = documents[base_key][0], documents[old_key][0]
    baseline, prior = [source_block(doc, row, root_title, root_number, row["clause"])
                       for doc, row in [(base_doc, base_spec), (old_doc, old_spec)]]
    base_lines, old_lines = dict(baseline["body"]), dict(prior["body"])
    if (base_lines[base_spec["directive"]] != "第一章を次のように改める。" or
            base_lines[base_spec["chapter"]] != "第一章　総則" or
            old_lines[old_spec["directive"]] != "第二条を次のように改める。"):
        raise ValueError("Unsupported enacted chapter or article replacement")
    first = base_doc.at(base_spec["first"])
    if not base_doc.at(base_spec["directive"]) + 1 == base_doc.at(base_spec["chapter"]) < first:
        raise ValueError("Article is outside the replaced chapter")
    base_units = parse_printed_article(base_doc.section(base_spec["first"], base_spec["last"]), article)
    if any(unit["anchor"] not in base_lines for unit in base_units.values()):
        raise ValueError("Replacement text is outside its authored block")
    old_texts = old_doc.section(old_spec["first"], old_spec["last"])
    if (not old_doc.at(old_spec["directive"]) + 1 == old_doc.at(old_spec["first"])
            or any(a not in old_lines for a, _ in old_texts)):
        raise ValueError("Earlier text is outside its authored replacement")
    old_head, separator, old_first = printed(old_texts[0][1]).partition("　")
    if not separator or old_head != "第二条":
        raise ValueError("Earlier replacement article number differs")
    earlier = [old_first] + [printed(t) for _, t in old_texts[1:]]
    original = [{"address": [p, i], **record} for (_, p, i), record in base_units.items()]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    comparison = comparison_articles(nodes, sentences, [article])[article]
    current = text_matrix(original)
    if current != text_matrix(comparison) or earlier[0] == current[0][0]:
        raise ValueError("Replacement comparison or unequal historical control failed")
    transition = spec["transition"]
    saved = parse_printed_article(base_doc.section(transition["start"], transition["stop"]), transition["article"])
    preexisting = saved[transition["article"], 2, 0]
    if f"施行日前に旧{root_title}第二条第一項に規定する信託契約" not in preexisting["text"]:
        raise ValueError("Transition article does not name the former target provision")

    company = linked_date(root, spec["company_date"], offline=offline)
    trust = linked_date(root, spec["trust_date"], offline=offline)
    alias = text_at(base_doc, base_spec["commencement_alias"])
    if "信託法（平成十八年法律第百八号。以下「新信託法」という。）" not in alias:
        raise ValueError("Replacement schedule uses an unbound name")
    dates = {
        "earlier": {**company, **assert_date_link(old_doc, old_spec, "会社法", old_spec["clause"])},
        "replacement": {**trust, **assert_date_link(base_doc, base_spec, "新信託法", base_spec["clause"]),
                        "alias": [base_spec["commencement_alias"], alias]},
    }
    if not events[old_key]["promulgated"] <= company["date"] < trust["date"] <= cite["asof"] <= comparator["date"]:
        raise ValueError("The effective dates do not support the observed replacement interval")

    protected = {}
    for row in spec["parents"]:
        key = row["publication"]
        expected = row["clause"]
        protected[key] = source_block(documents[key][0], row, root_title, root_number, expected)
    tail = []
    covered = {(base_key, baseline["supplement"], baseline["clause"])}
    extra_predecessor = spec["indirect_discrepancy"]
    for row in [*spec["followups"], extra_predecessor]:
        key, parent = row["publication"], row.get("parent")
        parent_block = protected.get(parent)
        target = documents[parent][0].title.strip() if parent else root_title
        target_num = documents[parent][1]["law_number"] if parent else root_number
        if parent:
            # Some historical House pages use the Gazette number rather than the statutory title in HTML TITLE.
            target = row["parent_title"]
        block = source_block(documents[key][0], row, target, target_num, row["clause"])
        if row is not extra_predecessor:
            covered.add((key, block["supplement"], block["clause"]))
        if parent:
            scope = indirect_scope(block, parent, parent_block, row["mechanism"], article)
        else:
            scope = scopes(block["body"], article)
        tail.append({"publication": key, "block": block, "scope": scope})

    expected = {(key, supplemental, n) for key, event in events.items()
                if event["promulgated"] >= events[base_key]["promulgated"]
                for supplemental, n in catalogue_clauses(event)}
    if covered != expected or ledger["undated_ndl_events"] or any(
            r["inventory_status"] == "egov-only" and r["earliest_label"] >= events[base_key]["promulgated"]
            for r in ledger["records"]):
        raise ValueError("The replacement and follow-ups do not cover the documented recent inventory")
    if not any(r["law_number"] == documents[extra_predecessor["publication"]][1]["law_number"]
               and r["inventory_status"] == "egov-only" for r in ledger["records"]):
        raise ValueError("Reviewed inventory discrepancy is not present")

    closed = {documents[old_key][1]["law_number"]: "effective-before-replacement",
              documents[extra_predecessor["publication"]][1]["law_number"]: "disjoint-parent-amendment"}
    earlier_checks = {}
    if predecessor_review is not None:
        if legacy_report is None or sha256(legacy_report).hexdigest() != predecessor_review["legacy_report_sha256"]:
            raise ValueError("Predecessor review is tied to a different publication inventory")
        indexed = json.loads(legacy_report)
        if indexed["law"] != ledger["law"] or indexed["before"] != events[base_key]["promulgated"]:
            raise ValueError("Predecessor inventory has the wrong law or cutoff")
        earlier_checks = predecessor_checks(root, predecessor_review, indexed, ledger, law_number_key(root_number),
                                           article, trust["date"], scopes, offline=offline)
        if closed.keys() & earlier_checks.keys():
            raise ValueError("Predecessor would be counted twice")
        closed.update({k: evidence["state"] for k, evidence in earlier_checks.items()})
    predecessors = reviewed_predecessors(ledger, events[base_key]["promulgated"], closed)
    complete = not any(row["state"].startswith("needs-") for row in predecessors)
    if complete:
        earlier_checks[documents[old_key][1]["law_number"]] = {"temporal": {"latest": company["date"]}}
        earlier_checks[documents[extra_predecessor["publication"]][1]["law_number"]] = {"scopes": [tail[-1]["scope"]]}
    status = "article-reconstructed-under-reviewed-inventory" if complete else "replacement-compared-pending-predecessor-review"
    return {"law": ledger["law"], "citation": cite, "citing_xml": citing, "comparison_xml": comparator,
            "status": status, "address": address,
            "earlier_replacement": {"texts": earlier, "anchors": [a for a, _ in old_texts], "opening": prior["opening"]},
            "replacement": {"opening": baseline["opening"], "directive": base_spec["directive"], "units": original},
            "transition": {"article": transition["article"], "scope": "case-specific-applicability-unverified",
                           "units": [{"address": [p, item], **unit} for (_, p, item), unit in saved.items()]},
            "comparison": comparison, "commencement": dates, "followups": tail, "predecessors": predecessors,
            "predecessor_evidence": earlier_checks,
            "publications": {key: pub for key, (_, pub) in documents.items()}, "legal_applicability": "unverified"}


def generate(report):
    templates, bindings = [], {}

    def add(binding, statement, proof):
        identifier = sha256(json_bytes(binding)).hexdigest()
        templates.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
        bindings[identifier] = binding

    def quantum(units):
        return lean_list(text_matrix(units), lambda p: lean_list(p, lean_string))

    def day(iso):
        return iso.replace("-", "")

    def scope_literal(scope):
        articles = lean_list(scope["candidate_articles"], str)
        ranges = lean_list(scope["candidate_ranges"], lambda s: f"({s[0]}, {s[1]})")
        return f"⟨{scope['protected_article']}, {articles}, {ranges}⟩"

    for row in report["followups"]:
        scope = row["scope"]
        if "protected_article" not in scope:
            continue
        bind = {"kind": "scope-separation", "amendment": row["publication"], "block": row["block"]["opening"][0],
                "target_article": scope["protected_article"], "parent": scope.get("parent")}
        articles = lean_list(scope["candidate_articles"], str)
        ranges = lean_list(scope["candidate_ranges"], lambda s: f"({s[0]}, {s[1]})")
        add(bind, f"separate [{scope['protected_article']}] {articles} {ranges} = true", "rfl")

    cite = report["citation"]
    comparison = report["comparison_xml"]
    earlier = report["commencement"]["earlier"]
    later = report["commencement"]["replacement"]
    bind = {"kind": "chapter-replacement-comparison", "law": report["law"], "address": report["address"],
            "prior_date_source": earlier["source"]["revision"], "replacement_date_source": later["source"]["revision"],
            "citation": [cite["revision"], cite["path"], cite["span"]], "comparison": comparison["revision"]}
    add(bind, f"{day(earlier['date'])} < {day(later['date'])} ∧ {day(later['date'])} ≤ {day(cite['asof'])} "
        f"∧ {day(cite['asof'])} ≤ {day(comparison['date'])} ∧ "
        f"({quantum(report['replacement']['units'])} : List (List String)) = {quantum(report['comparison'])}",
        "⟨by decide, by decide, by decide, rfl⟩")
    published = report["replacement"]["units"][0]["text"]
    prior = report["earlier_replacement"]["texts"][0]
    add({"kind": "unequal-earlier-text", "law": report["law"], "article": report["address"][0]},
        f"{lean_string(prior)} ≠ {lean_string(published)}", "by decide")

    if report["status"] == "article-reconstructed-under-reviewed-inventory":
        inventory = [row["law_number"] for row in report["predecessors"]]
        expected = lean_list(inventory, lean_string)
        reviewed = []
        for key in inventory:
            facts = report["predecessor_evidence"][key]
            if "temporal" in facts:
                review = f".before {day(facts['temporal']['latest'])}"
            else:
                review = f".disjoint {lean_list(facts['scopes'], scope_literal)}"
            reviewed.append(f"({lean_string(key)}, {review})")
        followups = lean_list([row["scope"] for row in report["followups"]], scope_literal)
        bind = {"kind": "recovered-article-from-reconciled-inventory", "law": report["law"],
                "address": report["address"], "predecessors": inventory,
                "source": [cite["revision"], cite["path"], cite["span"]], "comparison": comparison["revision"]}
        add(bind, f"JPVerify.ReplacementTimeline.Recovered {expected} {lean_list(reviewed, str)} {followups}\n"
            f"  {day(later['date'])} {day(cite['asof'])} {day(comparison['date'])}\n"
            f"  {quantum(report['replacement']['units'])} {quantum(report['comparison'])}",
            "⟨rfl, rfl, by decide, by decide, rfl⟩")

    header = ("import JPVerify.ReplacementTimeline\nopen JPVerify.AmendmentScope\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n")
    return (header + "\n\n".join(templates) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--legacy-report", type=Path)
    parser.add_argument("--predecessor-review", type=Path)
    args = parser.parse_args()
    inputs = {"review": args.review.read_bytes(), "ndl_report": args.ndl_report.read_bytes()}
    if bool(args.legacy_report) != bool(args.predecessor_review):
        parser.error("The publication inventory and predecessor review are used together")
    if args.legacy_report:
        inputs.update(legacy=args.legacy_report.read_bytes(), predecessors=args.predecessor_review.read_bytes())
    prior = json.loads(inputs["predecessors"]) if "predecessors" in inputs else None
    report = audit(args.data, json.loads(inputs["ndl_report"]), json.loads(inputs["review"]), offline=args.offline,
                   legacy_report=inputs.get("legacy"), predecessor_review=prior)
    report["inputs"] = {name: sha256(raw).hexdigest() for name, raw in inputs.items()}
    raw = json_bytes(report)
    source, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "scope_predicate_sha256": digest(Path("JPVerify/AmendmentScope.lean")),
                           "timeline_predicate_sha256": digest(Path("JPVerify/ReplacementTimeline.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Reviewed article replacement evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ArticleReplacementCertificates.lean"
        path.write_bytes(source)
        okay, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not okay:
            raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    unresolved = sum(row["state"].startswith("needs-") for row in report["predecessors"])
    print(f"{len(report['replacement']['units'])} compared paragraphs; {len(bindings)} axiom-free certificates; "
          f"{unresolved} predecessor records require review")


if __name__ == "__main__":
    main()
