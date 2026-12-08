"""Replay source-reviewed amendments to the first paragraphs of Japanese articles."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_graph import AMENDING_LEAD, NEXT_HEADING, printed
from .amendment_inventory import general_date, reconcile, xml_supplements
from .audit import independent
from .cite import NUM, number
from .dated_enactment import comparison_articles, xml_record
from .enactments import HOUSE_PATH, HOUSE_SITE, cohort, house_document
from .historical_stability import LIST_LEAD, LIST_ROW, groups_in, xml_divisions
from .history_target_refresh import verify_source_spans
from .ndl_history import announcement_date, get_json, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .replacement_baseline import catalogue_clauses
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.ArticleTextHistoryCertificates"
LABEL = rf"第{NUM}条(?:[のノ]{NUM})*"
ARTICLE = re.compile(LABEL)
UNIT = rf"(?:第{NUM}項)?(?:第{NUM}号)?"
RANGE = re.compile(rf"({LABEL}){UNIT}(?:から|乃至|ないし)({LABEL}){UNIT}(?:まで)?")
RELATIVE_RANGE = re.compile(rf"({LABEL}){UNIT}(?:から|乃至|ないし)(前(?:{NUM})?条|次(?:の{NUM})?条)")
HEADING = re.compile(rf"({LABEL})　(.+)")
FIRST_PARAGRAPH = re.compile(r"/Paragraph\[1\]/ParagraphSentence\[1\]/Sentence\[\d+\]")
SUBSTITUTION = re.compile(r"「([^」]+)」を「([^」]+)」に")
NUMBERED_ENTRY = re.compile(rf"({NUM})　(.+)（([^（）]+)）((?:附則|中)?第{NUM}.*)")


def address(label):
    return tuple(int(number(part)) for part in re.findall(NUM, label))


def position(document, locator):
    if isinstance(locator, str):
        return document.at(locator)
    if not isinstance(locator, int) or not 0 <= locator < len(document.paragraphs):
        raise ValueError(f"Invalid House paragraph locator {locator}")
    return locator


def paragraph(document, locator):
    index = position(document, locator)
    anchor, line = document.paragraphs[index]
    return {"anchor": anchor, "paragraph": index + 1, "text": printed(line)}


def load_publication(root, spec, ndl_id, *, offline, indexed_links=None):
    links = indexed_links
    index = None
    if links is None:
        source, index = get_json(root, "detail/relationUrl", {"lawId": ndl_id}, offline=offline)
        links = [row["disp_uri"] for row in source["relation_url_law_list"] if row["site_nm"] == HOUSE_SITE]
    expected = HOUSE_PATH.fullmatch(spec["url"])
    found = [HOUSE_PATH.fullmatch(url) for url in links]
    if not expected or not any(link and link[1] == expected[1] for link in found):
        raise ValueError(f"House publication is not indexed to {ndl_id}")
    doc, data = house_document(root, spec["url"], expected=spec["sha256"], offline=offline, expanded_layout=True)
    return doc, {**data, "ndl_link": index}


def amendment_block(document, spec, event, title, law_number):
    start = position(document, spec["start"])
    stop = position(document, spec["stop"]) if spec["stop"] is not None else len(document.paragraphs)
    if start + 1 >= stop:
        raise ValueError("Empty amendment block")
    opening = paragraph(document, start)
    boundary = paragraph(document, stop) if stop < len(document.paragraphs) else None
    in_supplement = any(printed(raw) == "附　則" for _, raw in document.paragraphs[:start])
    body = [paragraph(document, idx) for idx in range(start + 1, stop)]
    full_body = body
    if spec.get("kind") == "whole":
        if (opening["text"] != f"{title}（{law_number}）の一部を次のように改正する。" or in_supplement or
                not event["note"].endswith("〔第一次改正〕") or not boundary or boundary["text"] != "附　則"):
            raise ValueError("Unverified whole amendment publication")
        clause = None
    else:
        if boundary and not NEXT_HEADING.fullmatch(boundary["text"]):
            raise ValueError(f"Unexpected following amendment heading {boundary['text']}")
        if spec.get("kind") == "listed":
            lead = LIST_LEAD.fullmatch(opening["text"])
            entries = [(row, NUMBERED_ENTRY.fullmatch(row["text"])) for row in body]
            if (not lead or any(not entry or int(number(entry[1])) != i for i, (_, entry) in enumerate(entries, 1))):
                raise ValueError("Amendment list is incomplete")
            body = [{**row, "text": entry[4]} for row, entry in entries if entry[2] == title and
                    law_number_key(entry[3]) == law_number_key(law_number) and LIST_ROW.fullmatch(row["text"])]
            if [row["anchor"] for row in body] != [spec["listed"]]:
                raise ValueError("Amendment list targets a different legal identity")
        else:
            lead = AMENDING_LEAD.fullmatch(opening["text"])
            target = re.fullmatch(re.escape(title) + r"（([^（）]+)）", lead[2]) if lead else None
            if not target or law_number_key(target[1]) != law_number_key(law_number):
                witness = paragraph(document, spec["qualification"]) if "qualification" in spec else None
                if not (lead and lead[2] == title and witness and f"{title}（{law_number}）" in witness["text"]):
                    raise ValueError(f"Amendment opening does not identify {title}")
        clause = (in_supplement, int(number(lead[1])))
        if catalogue_clauses(event) != [clause]:
            raise ValueError("House and NDL clause numbers differ")
    return body, {"opening": opening, "following_heading": boundary, "clause": clause,
                  "source_block_sha256": sha256(json_bytes(full_body)).hexdigest(), "full_source_block": full_body}


def footprint(records, article, division):
    pairs = [(row["anchor"], row["text"]) for row in records]
    if groups_in(pairs):
        raise ValueError(f"Unreviewed division amendment in a replay reaching {division}")
    explicit, ranges = set(), set()
    for row in records:
        text = row["text"]
        explicit.update(address(match[0]) for match in ARTICLE.finditer(text))
        ranges.update((address(match[1]), address(match[2])) for match in RANGE.finditer(text))
        if any(address(match[1]) <= article for match in RELATIVE_RANGE.finditer(text)):
            raise ValueError(f"Unresolved relative article range at {row['anchor']}")
    if any(lo > hi for lo, hi in ranges):
        raise ValueError("Reversed article range")
    if article in explicit or any(lo <= article <= hi for lo, hi in ranges):
        raise ValueError(f"Unreviewed change or reference at Article {article}")
    return {"explicit": sorted(explicit), "ranges": sorted(ranges)}


def commencement(document, recipe, event, *, bound_clauses, linked=None):
    start = position(document, recipe["statement"])
    statement = paragraph(document, start)
    if (start < 2 or not statement["text"].startswith("第一条　") or
            printed(document.paragraphs[start - 1][1]) != "（施行期日）" or
            printed(document.paragraphs[start - 2][1]) != "附　則"):
        raise ValueError("The reviewed statement is not the general commencement provision")
    head, _, continuation = statement["text"].removeprefix("第一条　").partition("ただし、")
    window = general_date(head, event["promulgated"])
    if window is None:
        raise ValueError("Unrecognized commencement rule")
    exceptions = []
    successor = start + 1
    while successor < len(document.paragraphs) and re.match(rf"^{NUM}　", document.paragraphs[successor][1]):
        exceptions.append(paragraph(document, successor))
        successor += 1
    if bool(continuation) != bool(exceptions) or len(exceptions) != recipe.get("exceptions", 0):
        raise ValueError("Incomplete commencement exceptions")
    if bound_clauses:
        # These exceptions also use aliases such as 次条 or list a chapter as a whole.
        # Any such clause-level interpretation must bind the whole numbered exception group.
        if exceptions and sha256(json_bytes(exceptions)).hexdigest() != recipe.get("reviewed_exceptions_sha256"):
            raise ValueError("Reviewed commencement exclusions do not match the source")
        if exceptions and sorted(bound_clauses) != sorted(recipe.get("reviewed_general_clauses", [])):
            raise ValueError("General commencement scope lacks a clause review")
    if linked:
        if not window["earliest"] <= linked["date"] <= window["latest"]:
            raise ValueError("Same-act revision date falls outside the statutory commencement window")
        window = {"kind": "same-act-same-general-commencement", "earliest": linked["date"], "latest": linked["date"]}
    return {"source": statement, "exceptions": exceptions, "window": window, "cross_law_witness": linked}


def shared_commencement(document, recipe, event, sources):
    counterpart = sources[recipe["revision"]]
    xml = counterpart["source"]
    opening = paragraph(document, recipe["start"])
    directive = paragraph(document, recipe["directive"])
    lead = AMENDING_LEAD.fullmatch(opening["text"])
    match = SUBSTITUTION.search(directive["text"])
    target = re.fullmatch(r"(.+)（([^（）]+)）", lead[2]) if lead else None
    if (not lead or not target or int(number(lead[1])) != recipe["clause"] or
            law_number_key(target[2]) != law_number_key(xml["law_number"]) or
            law_number_key(event["announcement"]) != law_number_key(xml["amendment"]) or
            directive["paragraph"] != opening["paragraph"] + 1 or
            not directive["text"].startswith(recipe["article_label"] + "中") or
            address(recipe["article_label"]) != address(counterpart["article"]) or
            not match or match[2] not in counterpart["text"]):
        raise ValueError("Same-act edition does not attest the counterpart amendment directive")
    return {"date": xml["date"], "source": xml, "clause": recipe["clause"], "opening": opening,
            "directive": directive, "amended_text": counterpart["text"]}


def commencement_attestations(root, recipes, instrument, day, *, offline):
    attestations = []
    for recipe in recipes:
        raw, meta = xml_record(root, recipe["xml"], offline=offline)
        supplement = xml_supplements(raw)[law_number_key(recipe["supplement"])]
        path = recipe["path"]
        _, nodes, sentences = independent(raw)
        clause = sentences[path]
        match = re.fullmatch(rf"この政令は、{re.escape(instrument)}の施行の日（(.+日)）から施行する。", clause)
        paragraph_path = path.rsplit("/ParagraphSentence[1]", 1)[0]
        if (not path.startswith(supplement["path"] + "/") or nodes[paragraph_path] != ("Paragraph", "1", 0, 0, 0) or
                law_number_key(meta["law_number"]) != law_number_key(recipe["law_number"]) or
                not match or announcement_date(match[1]) != day):
            raise ValueError("Cabinet Order supplementary clause does not attest the same act and commencement date")
        attestations.append({"xml": meta, "supplement": supplement, "path": path, "clause": clause, "date": day})
    return attestations


def first_paragraph(document, locator, article):
    evidence = paragraph(document, locator)
    match = HEADING.fullmatch(evidence["text"])
    if match is None or address(match[1]) != article or not match[2].endswith("。"):
        raise ValueError("House first paragraph does not identify its article")
    return {**evidence, "first_paragraph": match[2]}


def apply_projection(body, recipe, previous, article):
    removed, changes = set(), []
    for row in recipe:
        source, = [part for part in body if (part["anchor"] == row["line"] if isinstance(row["line"], str)
                                            else part["paragraph"] == row["line"] + 1)]
        if source["paragraph"] in removed or sha256(source["text"].encode()).hexdigest() != row["sha256"]:
            raise ValueError("Reviewed scope projection differs from the official paragraph")
        removed.add(source["paragraph"])
        change = {"kind": row["kind"], "source": source, "review": row["review"]}
        if row["kind"] == "substitution":
            substitutions = SUBSTITUTION.findall(source["text"])
            old, new = substitutions[row.get("pair", 0)]
            if previous is None or previous.count(old) != 1:
                raise ValueError("Substitution does not match exactly once in the preceding paragraph")
            left, right = previous.split(old)
            change["after"] = left + new + right
            change["edit"] = {"left": left, "old": old, "new": new, "right": right}
        elif row["kind"] == "insertion":
            index = body.index(source)
            if index < 2:
                raise ValueError("Insertion directive precedes its first paragraph")
            lead = body[index - 2]
            match = HEADING.fullmatch(source["text"])
            if (previous is not None or not match or address(match[1]) != article or
                    lead["text"] != row["directive"] or not body[index - 1]["text"].startswith("（")):
                raise ValueError("Inserted paragraph is not adjacent to the reviewed insertion directive")
            change["after"] = match[2]
            change["directive"] = lead
            change["edit"] = {"insert": match[2]}
        elif row["kind"] != "separate":
            raise ValueError("Unknown reviewed amendment operation")
        changes.append(change)
    return [part for part in body if part["paragraph"] not in removed], changes


def audit(root, review, ndl, *, offline):
    law = review["law"]
    matches = [(catalogue, cite) for identity, catalogue, cite in cohort(ndl) if identity == law]
    catalogue = matches[0][0]
    citations = [cite for found, cite in matches if found == catalogue]
    title, law_number = catalogue["title"], review["law_number"]
    latest = lookup(root, law_number_key(law_number), offline=offline)
    if len(citations) != len(matches) or [row for row in latest["matches"] if row["ndl_id"] == catalogue["ndl_id"]] != [catalogue]:
        raise ValueError("Reference cohort and current NDL law identity differ")
    sources = {}
    for cite in citations:
        raw, source = xml_record(root, {"revision": cite["revision"], "sha256": cite["source_sha256"]}, offline=offline)
        _, nodes, sentences = independent(raw)
        if source["date"] != cite["asof"]:
            raise ValueError("Source revision differs from the citation date")
        sources[cite["revision"]] = {"source": source, "text": sentences[cite["path"]],
                                       "article": nodes[cite["path"].split("/Paragraph[", 1)[0]][1]}
    verify_source_spans(root, citations, explicit_addresses=True)
    watched = sorted({cite["address"][0] for cite in citations})
    if set(watched) != review["articles"].keys() or any(c["address"][1:] not in (["1", ""], ["", ""]) for c in citations):
        raise ValueError("Citation goes beyond the reviewed first paragraphs or whole articles")
    comparison, dates, editions, divisions, supplementary = {}, set(), {}, {}, {}
    for spec in review["comparisons"]:
        raw, meta = xml_record(root, spec, offline=offline)
        if meta["revision"].split("_")[0] != law or law_number_key(meta["law_number"]) != law_number_key(law_number):
            raise ValueError("Incorrect e-Gov comparator identity")
        _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
        comparison[meta["revision"]] = comparison_articles(nodes, sentences, watched)
        divisions[meta["revision"]] = {a: xml_divisions(nodes, a) for a in watched}
        dates.add(meta["date"])
        editions[meta["revision"]] = meta
        for key, value in xml_supplements(raw).items():
            supplementary.setdefault(key, {})[meta["revision"]] = value
    comparison_day, = dates
    if len(editions) < 2 or len(editions) != len(review["comparisons"]) or any(
            item != next(iter(divisions.values())) for item in divisions.values()):
        raise ValueError("Comparator editions are not independent revisions with the same article divisions")
    inventory, unknown = reconcile(catalogue, {key: next(iter(entries.values())) for key, entries in supplementary.items()},
                                   comparison_day)
    events = {r["ndl_event"]["related_ndl_id"]: r["ndl_event"] for r in inventory if r["ndl_event"]}
    specs = {s["ndl_id"]: s for s in review["amendments"]}
    if (unknown or len(inventory) != len(events) or events.keys() != specs.keys() or len(specs) != len(review["amendments"]) or
            {r["law_number"] for r in inventory if r["inventory_status"] == "ndl-only"} != set(review["reviewed_ndl_only"])):
        raise ValueError("Amendment review does not reconcile the complete comparison inventory")
    original, publication = load_publication(root, review["original"], catalogue["ndl_id"], offline=offline,
                                              indexed_links=[row["url"] for row in catalogue["links"] if row["site"] == HOUSE_SITE])
    onset = commencement(original, review["original"]["commencement"], catalogue, bound_clauses=[])
    commenced = onset["window"]["latest"]
    initials, articles = {}, {}
    for key, definition in review["articles"].items():
        article = address(key)
        if definition is None:
            if any(match and address(match[1]) == article for _, raw in original.paragraphs
                   if (match := HEADING.fullmatch(printed(raw)))):
                raise ValueError("Later-inserted article already appears in the original publication")
            entry = None
        else:
            entry = first_paragraph(original, definition, article)
        initials[key] = entry["first_paragraph"] if entry else None
        compare = {edition: rows[key] for edition, rows in comparison.items()}
        if any(rows[0]["address"] != [1, 0] or not all(FIRST_PARAGRAPH.search(p) for p in rows[0]["paths"]) for rows in compare.values()):
            raise ValueError("Comparator does not include an identifiable first paragraph")
        articles[key] = {"original": entry, "comparison": compare, "division": next(iter(divisions.values()))[key]}

    state, reviewed = initials.copy(), []
    for key, event in events.items():
        spec = specs[key]
        try:
            document, source = load_publication(root, spec, key, offline=offline)
            if event["relation"] != "改正":
                raise ValueError("Unsupported indirect amendment relation")
            body, region = amendment_block(document, spec, event, title, law_number)
            projected = {}
            moment = None
            if spec.get("projection", {}).keys() - articles.keys():
                raise ValueError("Scope review applies to an unselected article")
            if "commencement" in spec:
                time = spec["commencement"]
                linked = shared_commencement(document, time["shared"], event, sources) if "shared" in time else None
                if linked:
                    linked["cabinet_order_attestations"] = commencement_attestations(
                        root, time["shared"]["cabinet_order_attestations"], source["page_title"], linked["date"], offline=offline)
                moment = commencement(document, time, event, bound_clauses=[region["clause"][1] if region["clause"] else 0]
                                      + ([time["shared"]["clause"]] if linked else []), linked=linked)
            for article in watched:
                residual, entries = apply_projection(body, spec.get("projection", {}).get(article, []), state[article], address(article))
                scope = footprint(residual, address(article), articles[article]["division"])
                changes = [entry for entry in entries if "after" in entry]
                change = None
                if changes:
                    if len(changes) != 1 or moment is None:
                        raise ValueError("Text changes require a unique date-grounded operation per unit")
                    change = {"before": state[article], "after": changes[0]["after"], "edit": changes[0]["edit"],
                              **moment["window"]}
                    state[article] = change["after"]
                projected[article] = {"residual_scope": scope, "reviewed_projection": entries, "change": change}
        except (ValueError, KeyError) as error:
            raise ValueError(f"Amendment {key}: {error}") from error
        reviewed.append({**region, "publication": source, "event": event, "timing": moment, "articles": projected})

    results = []
    for cite in citations:
        key, paragraph_no, _ = cite["address"]
        compared = articles[key]["comparison"]
        changes = [row["articles"][key]["change"] for row in reviewed if row["articles"][key]["change"]]
        if (not commenced <= cite["asof"] <= comparison_day or
                any(left["latest"] >= right["earliest"] for left, right in zip(changes, changes[1:])) or
                any(change["earliest"] <= cite["asof"] < change["latest"] for change in changes)):
            raise ValueError("Historical text is not determinate at the citation date")
        completed = [change["after"] for change in changes if change["latest"] <= cite["asof"]]
        reconstructed = completed[-1] if completed else initials[key]
        if not paragraph_no and any(len(units) != 1 for units in compared.values()):
            raise ValueError("An article citation is wider than the reconstructed first paragraph")
        if reconstructed is None or any(units[0]["text"] != reconstructed for units in compared.values()):
            raise ValueError(f"Historical replay disagrees with the e-Gov comparators at Article {key}")
        results.append({"citation": cite, "status": "unit-reconstructed-from-reviewed-dated-amendments", "text": reconstructed})
    return {"law": law, "ndl_index": catalogue["sources"], "commencement": onset, "original": publication,
            "comparison_date": comparison_day, "comparison_editions": editions, "supplementary_sources": supplementary,
            "citation_sources": sources, "articles": articles, "inventory": inventory, "reviews": reviewed,
            "results": results, "legal_applicability": "unverified"}


def generate(report):
    definitions, proofs, bindings = [], [], {}

    def optional(value):
        return "none" if value is None else f"some {lean_string(value)}"

    def numerals(parts):
        return lean_list(parts, str)

    def day(stamp):
        return stamp.replace("-", "")

    def review_term(row, key):
        unit = row["articles"][key]
        scope = unit["residual_scope"]
        explicit = lean_list(scope["explicit"], numerals)
        ranges = lean_list(scope["ranges"], lambda bounds: f"({numerals(bounds[0])}, {numerals(bounds[1])})")
        change = unit["change"]
        effect = "none"
        if change is not None:
            edit = change["edit"]
            term = (f".insert {lean_string(edit['insert'])}" if "insert" in edit else
                    ".substitute " + " ".join(lean_string(edit[prop]) for prop in ("left", "old", "new", "right")))
            effect = f"some ⟨{day(change['earliest'])}, {day(change['latest'])}, {term}⟩"
        return f"⟨{lean_string(row['event']['related_ndl_id'])}, ⟨{explicit}, {ranges}⟩, {effect}⟩"

    def add(binding, proposition, proof):
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        proofs.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    inventory = [row["ndl_event"]["related_ndl_id"] for row in report["inventory"]]
    definitions.append(f"private def expectedInventory : List String := {lean_list(inventory, lean_string)}")
    for article, entry in report["articles"].items():
        original = entry["original"]
        initial = optional(original["first_paragraph"] if original else None)
        terms = ",\n  ".join(review_term(row, article) for row in report["reviews"])
        definitions.append(f"private def reviews_{article} : List Review := [\n  {terms}\n]")
        definitions.append(f"private def initial_{article} : Option String := {initial}")
        if original is None:
            insertions = [row["articles"][article]["change"] for row in report["reviews"] if row["articles"][article]["change"]]
            if not insertions or insertions[0]["before"] is not None:
                raise ValueError("The recovered article requires a checked insertion")
            preceding = (date.fromisoformat(insertions[0]["earliest"]) - timedelta(days=1)).isoformat()
            add({"kind": "before-insertion", "article": article, "date": preceding},
                f"asOf {day(preceding)} initial_{article} reviews_{article} = some none", "rfl")
    commenced = day(report["commencement"]["window"]["latest"])
    for result in report["results"]:
        cite = result["citation"]
        article = cite["address"][0]
        comparison = report["articles"][article]["comparison"]
        add({"kind": "reconstructed-historical-citation", "citation": [cite["revision"], cite["path"], cite["span"]],
             "address": cite["address"], "comparators": list(comparison)},
            f"Recovered expectedInventory {numerals(address(article))} reviews_{article} initial_{article} "
            f"{commenced} {day(cite['asof'])} {day(report['comparison_date'])}\n  {lean_string(result['text'])}",
            "⟨rfl, rfl, by decide, by decide, rfl, rfl⟩")
        first, second = [units[0]["text"] for units in comparison.values()]
        add({"kind": "same-day-source-agreement", "article": article, "comparators": list(comparison)},
            f"{lean_string(first)} = {lean_string(second)}", "rfl")
    source = ("import JPVerify.ArticleTextHistory\nopen JPVerify.ArticleTextHistory\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n"
              + "\n\n".join(definitions + proofs) + f"\n\nend {NAMESPACE}\n").encode()
    return source, bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    inputs = {"review": args.review.read_bytes(), "ndl": args.ndl_report.read_bytes()}
    report = audit(args.data, json.loads(inputs["review"]), json.loads(inputs["ndl"]), offline=args.offline)
    report["inputs"] = {name: sha256(raw).hexdigest() for name, raw in inputs.items()}
    raw, (source, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/ArticleTextHistory.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Historical text replay artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ArticleTextHistoryCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(report['results'])} reconstructed historical citations; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
