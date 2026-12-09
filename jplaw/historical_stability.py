"""Prove stable enacted article text against a reconciled amendment inventory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_graph import NEXT_HEADING, numbered_footprint, printed
from .amendment_inventory import audit as audit_inventory, general_date
from .appendix_scope import annex_observation, annex_projection, inserted_scopes
from .article_replacement import linked_date
from .audit import independent
from .cite import NUM, number
from .dated_enactment import comparison_articles, text_matrix, xml_record
from .enactment_replay import parse_printed_article
from .enactments import HOUSE_PATH, HOUSE_SITE, cohort, house_document
from .history_target_refresh import verify_source_spans
from .ndl_history import announcement_date, get_json, law_number_key
from .prove import check, lean_list, lean_string
from .replacement_baseline import catalogue_clauses, region, text_at
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalStabilityCertificates"
LEVELS = "編章節款目"
XML_DIVISIONS = ("Part", "Chapter", "Section", "Subsection", "Division")
DIVISION = re.compile(rf"第({NUM})([{LEVELS}])")
HEADING = re.compile(rf"^第({NUM})([{LEVELS}])((?:の{NUM})*)　")
GROUP_TAIL = re.compile(
    rf"(?:の[{LEVELS}]名を次のように改める。|の(?:次|前)に次の{NUM}[{LEVELS}条]を加える。"
    rf"|中第{NUM}条(?:の{NUM})*の次に次の{NUM}[{LEVELS}条]を加える。)"
)
WHOLE_REPLACEMENT_PEERS = re.compile(rf"(及び|から)第({NUM})([{LEVELS}])(まで)?を次のように改める。")
HEADING_WITH_ARTICLES = re.compile(
    rf"の章名及び第{NUM}条(?:から第{NUM}条まで)?を次のように改める。")
LIST_REPLACEMENT = r"「[^」]+」を「[^」]+」に"
LIST_INSERTION = r"「[^」]+」の下に「[^」]+」を加え"
LIST_LEAD = re.compile(rf"第({NUM})条　次に掲げる法律の規定中"
                       rf"(?:(?:{LIST_REPLACEMENT}(?:改め)?|{LIST_INSERTION})、)*"
                       rf"(?:{LIST_REPLACEMENT}改め|{LIST_INSERTION})る。")
LIST_ROW = re.compile(rf"({NUM})　(.+)（([^（）]+)）((?:附則)?第{NUM}条.*)")
PARENT_SUPPLEMENT_EDIT = re.compile(rf"附則第{NUM}項及び第{NUM}項を削り、附則第{NUM}項の見出し及び項番号を削る。")


def nat(text):
    return int(number(text))


def commencement_witness(root, spec, historical_title, *, offline):
    if "alias_path" not in spec:
        return linked_date(root, spec, offline=offline)
    raw, source = xml_record(root, spec["xml"], offline=offline)
    _, _, sentences = independent(raw)
    alias = sentences[spec["alias_path"]]
    statement = sentences[spec["commencement_path"]]
    date = re.fullmatch(r"この政令は、法の施行の日（(.+日)）から施行する。", statement)
    if (law_number_key(source["law_number"]) != law_number_key(spec["law_number"]) or
            ET.fromstring(raw).findtext(".//Law/LawBody/LawTitle") != f"{historical_title}施行令" or
            not alias.startswith(f"{historical_title}（以下「法」という。）") or date is None):
        raise ValueError("Cabinet order does not attest commencement of the historical law")
    observed = announcement_date(date[1])
    if observed is None:
        raise ValueError("Undated commencement witness")
    return {"source": source, "statement": statement, "commencement_path": spec["commencement_path"],
            "qualification": alias, "qualification_path": spec["alias_path"], "date": observed}


def title_witness(root, spec, catalogue, historical_title, law_number, cutoff, *, offline):
    event, = [event for event in catalogue["events"] if event["related_ndl_id"] == spec["ndl_id"]]
    number_text = re.search(r"法律第(\d+)号$", law_number_key(event["announcement"]))
    if (event["relation"] != "改正" or not event["promulgated"] or event["promulgated"] <= cutoff or number_text is None or
            not re.search(r"法律一条・附則.+条による改正〕$", event["note"]) or
            not spec["url"].endswith(event["promulgated"].replace("-", "") + f"{int(number_text[1]):03d}.htm")):
        raise ValueError("Title amendment does not identify a later indexed publication")
    document, source = house_document(root, spec["url"], expected=spec["sha256"], offline=offline, expanded_layout=True)
    index = document.at(spec["opening"])
    lines = document.paragraphs[index:index + 3]
    expected = [f"第一条　{historical_title}（{law_number}）の一部を次のように改正する。",
                "題名を次のように改める。", catalogue["title"]]
    if [printed(text) for _, text in lines] != expected:
        raise ValueError("Title amendment does not establish the historical and indexed titles")
    return {"event": event, "publication": source, "statements": [list(row) for row in lines]}


def groups_in(block, *, whole_replacements=False):
    groups = []
    for anchor, text in block:
        first = DIVISION.match(text)
        if first:
            if HEADING.match(text) and not text.endswith("。"):
                continue
            path = []
            stop = 0
            while match := DIVISION.match(text, stop):
                path.append([LEVELS.index(match[2]), nat(match[1])])
                stop = match.end()
            tail = text[stop:]
            whole = whole_replacements and (tail == "を次のように改める。" or HEADING_WITH_ARTICLES.fullmatch(tail))
            peers = WHOLE_REPLACEMENT_PEERS.fullmatch(tail) if whole_replacements else None
            if [item[0] for item in path] != list(range(len(path))) or not (whole or peers or GROUP_TAIL.fullmatch(tail)):
                raise ValueError(f"Unclassified division amendment at {anchor}: {text[:120]}")
            group = {"anchor": anchor, "operation": text, "path": path}
            if peers:
                level, start = path[-1]
                other = nat(peers[2])
                if LEVELS.index(peers[3]) != level or other <= start or (peers[1] == "から") != bool(peers[4]):
                    raise ValueError(f"Unclassified sibling division scope at {anchor}")
                group["last_peer"] = [level, other]
                group["inclusive_peer_range"] = peers[1] == "から"
            groups.append(group)
        elif re.match(r"^(?:本則|附則|この法律|本法)(?:（[^）]+）)?[中をヲ]", text):
            raise ValueError(f"Unclassified law-wide amendment at {anchor}")
    return groups


def scoped(block, watched, paths):
    groups = groups_in(block)
    footprint = numbered_footprint(block, [])
    if any(footprint.reaches(a) for a in watched):
        raise ValueError("Explicit amendment may reach a watched article")
    if any(path[:len(group["path"])] == group["path"] for group in groups for path in paths):
        raise ValueError("Division amendment may reach a watched article")
    return {"watch": watched, "candidate_articles": list(footprint.articles),
            "candidate_ranges": [list(pair) for pair in footprint.ranges], "watched_divisions": paths,
            "group_operations": groups, "watched_supplement": None, "edited_supplement": None}


def original_divisions(document, main_anchor, articles):
    chain, snapshots = [], {}
    by_anchor = {bounds[0]: int(a) for a, bounds in articles.items()}
    start = document.at(main_anchor)
    for anchor, raw in document.paragraphs[start:]:
        text = printed(raw)
        if text == "附　則":
            break
        heading = HEADING.match(text)
        if heading:
            level = LEVELS.index(heading[2])
            chain = [entry for entry in chain if entry[0] < level]
            # Captured structure is ordinal-exact. An inserted, suffixed heading cannot inherit
            # the preceding path in the same structural division.
            chain.append([level, 0 if heading[3] else nat(heading[1])])
        if anchor in by_anchor:
            snapshots[by_anchor[anchor]] = chain.copy()
    if len(snapshots) != len(articles) or any(n == 0 for path in snapshots.values() for _, n in path):
        raise ValueError("Watched text is not in an identified House main-provision division")
    return snapshots


def xml_divisions(nodes, article):
    content, = [p for p, node in nodes.items() if p.startswith("/Law[1]/LawBody[1]/MainProvision[1]/")
                and node == ("Article", str(article), 0, 0, 0)]
    paths = []
    for ancestor in range(4, len(content.split("/"))):
        p = "/".join(content.split("/")[:ancestor])
        name, num, *flags = nodes[p]
        if name in XML_DIVISIONS:
            if any(flags) or not str(num).isdecimal():
                raise ValueError(f"Unexpected comparator division: {p}")
            paths.append([XML_DIVISIONS.index(name), int(num)])
    return paths


def specialist_block(document, config, event, title, law_number):
    body = document.section(config["start"], config["stop"])
    lead = printed(body[0][1])
    if config["kind"] == "whole-instrument":
        if lead != f"{title}（{law_number}）の一部を次のように改正する。":
            raise ValueError("Unexpected unnumbered amendment instruction")
        if not event["note"].endswith("〔第一次改正〕") or text_at(document, config["stop"]) != "附　則":
            raise ValueError("Unnumbered amendment has no verified ordinance boundary")
        chosen = body[1:]
        clause = None
    else:
        match = LIST_LEAD.fullmatch(lead)
        first = document.at(config["start"])
        supplemental = any(printed(t) == "附　則" for _, t in document.paragraphs[:first])
        stop = text_at(document, config["stop"])
        if (match is None or (supplemental, nat(match[1])) not in catalogue_clauses(event) or
                not (NEXT_HEADING.fullmatch(stop) or not supplemental and stop == "附　則")):
            raise ValueError("Unexpected multi-law amendment directive")
        entries = [(a, LIST_ROW.fullmatch(printed(t))) for a, t in body[1:]]
        if any(row is None or nat(row[1]) != index for index, (_, row) in enumerate(entries, 1)):
            raise ValueError("Multi-law amendment does not have a complete numbered list")
        chosen = [(a, row[4]) for a, row in entries
                  if row[2] == title and law_number_key(row[3]) == law_number_key(law_number)]
        if [a for a, _ in chosen] != [config["listed"]]:
            raise ValueError("Incorrect listed amendment target")
        clause = [supplemental, nat(match[1])]
    return clause, [(a, printed(t)) for a, t in chosen], {
        "source_opening": list(body[0]), "following_heading": [config["stop"], text_at(document, config["stop"])],
        "block_paragraphs": len(body), "block_sha256": sha256(json_bytes(body)).hexdigest(),
        "listed_source": dict(body).get(config.get("listed")),
    }


def review_amendments(review, catalogue, inventory, documents, watched, paths, historical_title):
    rows = {r["ndl_id"]: r for r in review["amendments"]}
    ndl_only = {r["law_number"] for r in inventory["records"] if r["inventory_status"] == "ndl-only"}
    if ndl_only != set(review.get("reviewed_ndl_only", [])):
        raise ValueError("Reconciled inventory contains a new or missing NDL-only amendment")
    events = {r["ndl_event"]["related_ndl_id"]: r["ndl_event"] for r in inventory["records"] if r["ndl_event"]}
    if (inventory["undated_ndl_events"] or len(inventory["records"]) != len(events) or
            len(rows) != len(review["amendments"]) or rows.keys() != events.keys()):
        raise ValueError("Reviewed sources do not cover the reconciled amendment inventory")
    insertion = review.get("inserted_amendments")
    placement = inserted_scopes(insertion, catalogue, events, documents, historical_title, review["law_number"],
                                watched) if insertion else None
    reviewed = []
    for key, event in events.items():
        row = rows[key]
        document = documents[key][0]
        target = row.get("parent")
        indirect = target is not None
        expected = "改正附則への改正" if indirect else "改正"
        if event["relation"] != expected:
            raise ValueError(f"Amendment has a mismatched NDL relation: {key}")
        if indirect:
            if (target not in events or rows[target].get("parent") or
                    events[target]["promulgated"] >= event["promulgated"]):
                raise ValueError("Unverified parent amendment")
            title = documents[target][0].title.strip()
            num = events[target]["announcement"]
        else:
            title, num = historical_title, review["law_number"]
        try:
            if placement and key in {insertion["carrier"], insertion["inserter"]}:
                body, annexes, record = placement
                clause = ["inserted-amendment-pair", 11] if key == insertion["carrier"] else [False, 18]
                scope = scoped([], watched, paths)
                scope["group_operations"] = annexes
            elif row.get("kind"):
                clause, body, record = specialist_block(document, row, event, title, num)
                scope = scoped(body, watched, paths)
            else:
                clause, body, record = region(document, {**row, "target_ndl_id": target or catalogue["ndl_id"]},
                                              event, title, num)
                if len(catalogue_clauses(event)) != 1:
                    raise ValueError("Several amendment clauses require separate review")
                if indirect:
                    supplemental, parent_number = catalogue_clauses(events[target])[0]
                    if row.get("supplement_only"):
                        if (supplemental or len(body) != 1 or not PARENT_SUPPLEMENT_EDIT.fullmatch(body[0][1])):
                            raise ValueError("Cannot separate an indirect supplementary change from its parent")
                        scope = {**scoped([], [], []), "watched_supplement": False, "edited_supplement": True}
                    else:
                        scope = scoped(body, [parent_number], [])
                elif row.get("annex_projection"):
                    main, annexes = annex_projection(document, row["start"], body, watched)
                    if not annexes:
                        raise ValueError("Reviewed annex operation was not present")
                    scope = scoped(main, watched, paths)
                    scope["group_operations"].extend(annexes)
                else:
                    scope = scoped(body, watched, paths)
        except ValueError as exc:
            raise ValueError(f"Amendment {key}: {exc}") from exc
        reviewed.append({**record, "publication_id": key, "clause": clause, "source_block": body,
                         "parent": target, "event": event, "scope": scope})
    return reviewed


def audit(root, ndl, review, *, offline):
    inventory = audit_inventory(root, ndl, review, offline=offline)
    law = inventory["law"]
    matches = [(catalogue, cite) for identifier, catalogue, cite in cohort(ndl) if identifier == law]
    if not matches or any(c != matches[0][0] for c, _ in matches):
        raise ValueError("Expected one historical law identity")
    catalogue = matches[0][0]
    citations = [cite for _, cite in matches]
    if (catalogue["ndl_id"] != review["ndl_id"] or law_number_key(catalogue["announcement"]) !=
            law_number_key(review["law_number"])):
        raise ValueError("Unexpected legal authority for historical citations")
    citation_sources = {}
    for cite in citations:
        revision = cite["revision"]
        if revision not in citation_sources:
            _, citation_sources[revision] = xml_record(root, {"revision": revision,
                                                              "sha256": cite["source_sha256"]}, offline=offline)
        if cite["asof"] != citation_sources[revision]["date"]:
            raise ValueError("Citation date differs from source revision")
    verify_source_spans(root, citations, explicit_addresses=True)

    raw, comparison = xml_record(root, review["comparison"], offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    original, original_source = house_document(root, review["original"]["url"],
                                               expected=review["original"]["sha256"], offline=offline,
                                               expanded_layout=True)
    if original_source["url"].replace("https://", "http://", 1) not in {
            row["url"].replace("https://", "http://", 1) for row in catalogue["links"]}:
        raise ValueError("Original House publication is not indexed to the law")
    historical_title = review.get("historical_title", catalogue["title"])
    if "historical_title" in review and (
            original.title.strip() != historical_title or ET.fromstring(raw).findtext(".//Law/LawBody/LawTitle") !=
            historical_title):
        raise ValueError("Original and comparator do not identify the reviewed historical title")
    statement = text_at(original, review["original"]["commencement"])
    if "ただし" in statement:
        raise ValueError("Original commencement cannot be scoped to the watched main provisions")
    window = general_date(statement.removeprefix("１　"), catalogue["promulgated"])
    if window is None:
        raise ValueError("Original commencement rule is unsupported")
    linked = commencement_witness(root, review["commencement_witness"], historical_title, offline=offline) if (
        "commencement_witness" in review) else {"date": window["latest"], "kind": "statutory-upper-bound"}
    if not window["earliest"] <= linked["date"] <= window["latest"] or any(
            not linked["date"] <= cite["asof"] <= comparison["date"] for cite in citations):
        raise ValueError("Citation falls outside the supported date interval")
    transition_evidence = [list(row) for row in original.section(*review["original"]["transition"])]

    documents = {}
    for row in review["amendments"]:
        event, = [r["ndl_event"] for r in inventory["records"] if r["ndl_event"] and
                  r["ndl_event"]["related_ndl_id"] == row["ndl_id"]]
        date_text = event["promulgated"].replace("-", "")
        number_text = re.search(r"法律第(\d+)号$", law_number_key(event["announcement"]))
        relation = None
        if not number_text or not row["url"].endswith(date_text + f"{int(number_text[1]):03d}.htm"):
            route, relation = get_json(root, "detail/relationUrl", {"lawId": row["ndl_id"]}, offline=offline)
            expected = HOUSE_PATH.fullmatch(row["url"])
            links = [HOUSE_PATH.fullmatch(r["disp_uri"]) for r in route["relation_url_law_list"]
                     if r["site_nm"] == HOUSE_SITE and r["disp_uri"]]
            if expected is None or not any(link and link[1] == expected[1] for link in links):
                raise ValueError("Amendment House publication number or date differs")
        document, source = house_document(root, row["url"], expected=row["sha256"], offline=offline,
                                          expanded_layout=True)
        if relation is not None:
            source["ndl_link"] = relation
        documents[row["ndl_id"]] = document, source
    watched = sorted({int(cite["address"][0]) for cite in citations})
    if set(watched) != {int(key) for key in review["articles"]}:
        raise ValueError("Reviewed article set differs from historical citations")
    paths = original_divisions(original, review["original"]["main"], review["articles"])
    after = comparison_articles(nodes, sentences, watched)
    articles = {}
    for article in watched:
        if paths[article] != xml_divisions(nodes, article):
            raise ValueError(f"House and e-Gov division paths differ for Article {article}")
        start, stop = review["articles"][str(article)]
        block = [(a, printed(t)) for a, t in original.section(start, stop)]
        base = [{"address": [p, i], **r} for (_, p, i), r in parse_printed_article(block, article).items()]
        if text_matrix(base) != text_matrix(after[article]):
            raise ValueError(f"Enacted text differs from comparison for Article {article}")
        articles[str(article)] = {"original": base, "comparison": after[article], "division": paths[article]}
    scoped_reviews = review_amendments(review, catalogue, inventory, documents, watched,
                                      [paths[a] for a in watched], historical_title)
    results = []
    for cite in citations:
        article, paragraph, item = cite["address"]
        values = articles[article]["original"]
        units = [row for row in values if not paragraph or row["address"] == [int(paragraph), int(item or "0")]]
        if not units or (paragraph and len(units) != 1) or (not paragraph and item):
            raise ValueError("Source cites an address outside the compared article")
        results.append({"citation": cite, "units": units, "status": "article-text-stable-under-reviewed-inventory"})

    report = {"law": law, "comparison_xml": comparison, "citation_sources": citation_sources,
            "original_publication": original_source, "inventory": inventory,
            "publications": {key: media for key, (_, media) in documents.items()},
            "commencement": {"source": linked, "clause": statement, "window": window},
            "transition": transition_evidence, "articles": articles, "scoped_reviews": scoped_reviews,
            "results": results, "legal_applicability": "unverified"}
    if "historical_title" in review:
        report["titles"] = {"historical": historical_title, "indexed": catalogue["title"],
                            "law_number": review["law_number"], "ndl_id": catalogue["ndl_id"]}
        if "title_amendment" in review:
            report["titles"]["amendment"] = title_witness(root, review["title_amendment"], catalogue, historical_title,
                                                        review["law_number"], comparison["date"], offline=offline)
    if "annex_comparisons" in review:
        report["publication_observations"] = [annex_observation(recipe, scoped_reviews, comparison, sentences)
                                              for recipe in review["annex_comparisons"]]
    return report


def generate(report):
    statements, bindings = [], {}

    def add(binding, statement, proof):
        identifier = sha256(json_bytes(binding)).hexdigest()
        statements.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
        bindings[identifier] = binding

    def division(groups):
        return lean_list(groups, lambda path: lean_list(path, lambda pair: f"({pair[0]}, {pair[1]})"))

    def scope_literal(scope):
        parts = [lean_list(scope[k], str) for k in ("watch", "candidate_articles")]
        parts.append(lean_list(scope["candidate_ranges"], lambda p: f"({p[0]}, {p[1]})"))
        parts.extend([division(scope["watched_divisions"]), division([g["path"] for g in scope["group_operations"]])])
        for key in ("watched_supplement", "edited_supplement"):
            parts.append("none" if scope[key] is None else f"some {str(scope[key]).lower()}")
        return "⟨" + ", ".join(parts) + "⟩"

    def matrix(units):
        return lean_list(text_matrix(units), lambda p: lean_list(p, lean_string))

    inventory = [row["ndl_event"]["related_ndl_id"] for row in report["inventory"]["records"]]
    terms = []
    for index, row in enumerate(report["scoped_reviews"], 1):
        key = row["publication_id"]
        symbol = f"scope_{index}"
        statements.append(f"private def {symbol} : Scope := {scope_literal(row['scope'])}")
        bind = {"kind": "scope-separation", "publication_id": key, "opening": row["source_opening"][0],
                "parent": row["parent"], "block_sha256": row["block_sha256"]}
        add(bind, f"{symbol}.clear = true", "rfl")
        terms.append(f"({lean_string(key)}, {symbol})")
    expected = lean_list(inventory, lean_string)
    statements.append(f"private def reviewed : List (String × Scope) := {lean_list(terms, str)}")
    start = report["commencement"]["source"]["date"].replace("-", "")
    end = report["comparison_xml"]["date"].replace("-", "")
    for result in report["results"]:
        cite = result["citation"]
        row = report["articles"][cite["address"][0]]
        bound = {"kind": "historical-citation-text", "law": report["law"], "address": cite["address"],
                 "source": [cite["revision"], cite["path"], cite["span"]],
                 "comparison": report["comparison_xml"]["revision"]}
        date_text = cite["asof"].replace("-", "")
        add(bound, f"Stable {expected} reviewed {start} {date_text} {end}\n"
            f"  {matrix(row['original'])} {matrix(row['comparison'])}", "⟨rfl, rfl, by decide, by decide, rfl⟩")

    header = ("import JPVerify.HistoricalStability\nopen JPVerify.HistoricalStability\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n")
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    inputs = {"review": args.review.read_bytes(), "ndl": args.ndl_report.read_bytes()}
    report = audit(args.data, json.loads(inputs["ndl"]), json.loads(inputs["review"]), offline=args.offline)
    report["inputs"] = {name: sha256(raw).hexdigest() for name, raw in inputs.items()}
    raw = json_bytes(report)
    source, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicates": {name: digest(Path(f"JPVerify/{name}.lean"))
                                          for name in ("AmendmentScope", "HistoricalStability")},
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Historical stability artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "HistoricalStabilityCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(report['results'])} historical citations; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
