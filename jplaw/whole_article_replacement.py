"""Recover complete historical articles from an enacted replacement and reviewed amendment scopes."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_graph import NEXT_HEADING, printed
from .amendment_inventory import LEGAL_DATE, add_months, audit as amendment_inventory, general_date
from .archival_citation import check_regions
from .article_text_history import commencement, commencement_attestations, load_publication, paragraph, position
from .audit import independent
from .cite import NUM, number
from .dated_enactment import comparison_articles, text_matrix, xml_record
from .enactment_replay import parse_printed_article
from .enactments import GAZETTE_SITE, HOUSE_SITE, cohort
from .historical_stability import scoped, xml_divisions
from .history_target_refresh import verify_source_spans
from .ndl_history import announcement_date, get_json, law_number_key, lookup
from .predecessor_scope import reviewed_images
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.WholeArticleReplacementCertificates"
PART_REPLACEMENT = re.compile(rf"第({NUM})編から第({NUM})編までを次のように改める。")
ORDINAL = re.compile(rf"^(?:第{NUM}条|{NUM})[ 　]")
NUMBERED_OPENING = re.compile(rf"^(?:第({NUM})条|({NUM}))[ 　]")
INDEXED_CLAUSES = re.compile(rf"(附則)?({NUM}(?:・{NUM})*)([条項])による改正〕$")
ELAPSED = re.compile(rf"この法律は、公布の日から起算して({NUM})(日|月|年)を経過した日から施行する。")
NUMBERED_EXCEPTION = re.compile(rf"^({NUM})　.+　(.+)$")
SCHEDULE = "次の各号に掲げる規定は、当該各号に定める日から施行する。"
EDICT_DAY = re.compile(rf"({LEGAL_DATE})ヨリ之ヲ施行ス$")
PUBLICATION_MARK = re.compile(r"本法ハ公布ノ日ヨリ之ヲ施行ス")
DEFAULT_RULE = re.compile(rf"法律ハ公布ノ日ヨリ起算シ滿({NUM})日ヲ經テ之ヲ施行ス")
TEXT_STATUS = "whole-article-reconstructed-from-reviewed-replacement"


def date_bound(statement, published):
    phrase = statement.removeprefix("この法律の公布の日")
    if phrase != statement:
        statement = "この法律は、公布の日" + phrase
    statement = statement.replace("から、これを施行する。", "から施行する。")
    statement = statement.replace("この法律公布の日", "公布の日")
    recognized = general_date(statement, published)
    if recognized:
        return recognized["latest"]
    elapsed = ELAPSED.fullmatch(statement)
    if elapsed:
        start = date.fromisoformat(published)
        amount = int(number(elapsed[1]))
        elapsed_end = start + timedelta(days=amount) if elapsed[2] == "日" else add_months(
            start, amount * (12 if elapsed[2] == "年" else 1))
        return (elapsed_end + timedelta(days=1)).isoformat()
    return None


def house_bound(document, spec, event):
    src = paragraph(document, spec["line"])
    following = src["paragraph"] - 1
    if not any(printed(t) == "附　則" for _, t in document.paragraphs[:following]):
        raise ValueError("Effective-date clause is outside the supplementary provisions")
    head, _, exception = ORDINAL.sub("", src["text"]).replace("但し、", "ただし、").partition("ただし、")
    if following + 1 < len(document.paragraphs) and re.match(r"^(?:ただし|但し|但、)",
                                                            printed(document.paragraphs[following + 1][1])):
        raise ValueError("Detached effective-date proviso requires a reviewed projection")
    issued = event["promulgated"]
    latest = date_bound(head, issued)
    if latest is None:
        raise ValueError(f"Unsupported general effective date: {head}")
    entries = []
    if exception in (SCHEDULE, SCHEDULE.replace("当該", "それぞれ当該")):
        for i, (_, raw) in enumerate(document.paragraphs[following + 1:], following + 1):
            match = NUMBERED_EXCEPTION.fullmatch(printed(raw))
            if not match:
                if re.match(rf"^{NUM}　", raw):
                    raise ValueError("Unparsed effective-date exception")
                break
            if int(number(match[1])) != len(entries) + 1:
                raise ValueError("Nonconsecutive effective-date exception")
            clause = match[2]
            if not clause.endswith("。"):
                clause = clause + "から施行する。"
            bound = date_bound("この法律は、" + clause, issued)
            if not bound:
                raise ValueError(f"Unbounded effective-date exception: {match[2]}")
            entries.append({**paragraph(document, i), "latest": bound})
        if not entries:
            raise ValueError("The effective-date exception list is empty")
    elif exception:
        condition, sep, clause = exception.rpartition("は、")
        bound = date_bound("この法律は、" + clause.removeprefix("この法律の"), issued) if sep else None
        if bound is None or not condition:
            raise ValueError(f"Unbounded effective-date proviso: {exception}")
        entries.append({"condition": condition, "clause": clause, "latest": bound})
    return max([latest] + [entry["latest"] for entry in entries]), {"clause": src, "exceptions": entries}


def gazette_read(root, spec, ndl_id, *, offline):
    images = reviewed_images(root, spec["images"], offline=offline)
    pid, = {key.split("-", 1)[0] for key in images}
    check_regions(spec, images, pid)
    routes, link = get_json(root, "detail/relationUrl", {"lawId": ndl_id}, offline=offline)
    urls = [row["disp_uri"] for row in routes["relation_url_law_list"] if row["site_nm"] == GAZETTE_SITE]
    if not any(re.search(rf"/pid/{pid}(?:/|$)", url) for url in urls):
        raise ValueError("Gazette issue is not linked to the instrument")
    if any(int(r["image"].split("-")[1]) != r["page"] for r in spec["regions"]):
        raise ValueError("Gazette frame and review coordinates differ")
    return {"images": images, "index_link": link, "regions": spec["regions"], "transcription": spec["text"]}


def archival_predecessor(root, spec, event, articles, *, offline):
    witness_id = spec.get("edict", {}).get("ndl_id", event["related_ndl_id"])
    material = gazette_read(root, spec, witness_id, offline=offline)
    text = material["transcription"]
    if spec["kind"] == "gazette-default":
        source = gazette_read(root, spec["default_rule"], spec["default_rule"]["ndl_id"], offline=offline)
        law_no = law_number_key(spec["default_rule"]["law_number"])
        authority = lookup(root, law_no, offline=offline)
        rule, = [a for a in authority["matches"] if a["ndl_id"] == spec["default_rule"]["ndl_id"]]
        default = DEFAULT_RULE.search(source["transcription"])
        if (rule["title"] != "法例" or default is None or "施行" in text or "附則" in text or
                f"法律第{spec['ordinal']}號" not in text or not text.endswith("得ス")):
            raise ValueError("Gazette transcription does not establish a complete act governed by the default rule")
        latest = (date.fromisoformat(event["promulgated"]) + timedelta(days=int(number(default[1])) + 1)).isoformat()
        return {"latest": latest, "basis": "general-statutory-default", "gazette": material,
                "default_rule": {**source, "authority": rule["sources"]}}
    if spec["kind"] == "gazette-edict":
        record, src = get_json(root, "detail/lawDetail", {"lawId": witness_id}, offline=offline)
        edict, = record["data"]
        match = EDICT_DAY.search(text)
        expected = spec["edict"]
        if (not match or "施行期日" not in edict["law_nm"] or law_number_key(edict["law_no_str"]) != expected["number"] or
                expected["subject_witness"] not in text):
            raise ValueError("Gazette edict does not establish the act and its effective date")
        return {"latest": announcement_date(match[1]), "basis": "gazette-edict", "gazette": material,
                "edict": {"source": src, "record": edict["law_nm"], "number": expected["number"]}}
    if spec["kind"] == "gazette-publication" and PUBLICATION_MARK.search(text):
        return {"latest": event["promulgated"], "basis": "gazette-publication", "gazette": material}
    if spec["kind"] == "gazette-separate" and not set(articles).intersection(spec["articles"]):
        ranges = spec.get("ranges", [])
        if any(lo <= article <= hi for lo, hi in ranges for article in articles):
            raise ValueError("Archived amendment range reaches a watched article")
        return {"scopes": [{"watch": articles, "candidate_articles": spec["articles"], "candidate_ranges": ranges}],
                "basis": "reviewed-gazette-amendment-scope", "gazette": material}
    raise ValueError("Unsupported archival predecessor evidence")


def bounded_block(document, block, *, legal_number):
    first, stop = position(document, block["start"]), position(document, block["stop"]) if block["stop"] is not None else len(document.paragraphs)
    opening = paragraph(document, first)
    ending = paragraph(document, stop) if stop < len(document.paragraphs) else None
    observed = opening["text"].replace(" ", "　")
    if first + 1 >= stop or observed != block["opening"]:
        raise ValueError("Amendment opening or following legal heading differs")
    if ending:
        text = ending["text"]
        if text != block["following"] or not (NEXT_HEADING.fullmatch(text) or text == "附　則" or
                                             text.endswith("の一部を次のように改正する。")):
            raise ValueError("Amendment opening or following legal heading differs")
    if legal_number and legal_number not in observed:
        raise ValueError("Amendment block does not identify its target number")
    rows = [(a, printed(t)) for a, t in document.paragraphs[first + 1:stop]]
    return {"opening": opening, "following": ending, "body": rows}


def scoped_blocks(document, spec, articles, paths, law_number):
    blocks, scopes = [], []
    for block in spec["blocks"]:
        data = bounded_block(document, block, legal_number=law_number if block.get("qualified") else None)
        verified = dict(block.get("projection", []))
        for anchor, text in verified.items():
            if sum(a == anchor and sha256(t.encode()).hexdigest() == text for a, t in data["body"]) != 1:
                raise ValueError("Reviewed scope projection differs from official text")
        residual = [(a, t) for a, t in data["body"] if a not in verified]
        parent_scope = None
        if block.get("supplement_only"):
            if not all(re.match(r"^(?:附則|第.+条　削除)", t) for _, t in residual):
                raise ValueError("Dependency edit exceeds its reviewed supplementary scope")
            scope = scoped([], articles, paths)
        elif "parent_articles" in block:
            parent_scope = scoped(residual, block["parent_articles"], [])
            scope = scoped([], articles, paths)
        else:
            scope = scoped(residual, articles, paths)
        blocks.append({**data, "projected": [row for row in data["body"] if row[0] in verified],
                       "projection_review": block.get("review"), "parent_scope": parent_scope})
        scopes.extend([scope, parent_scope] if parent_scope else [scope])
    return {"scopes": scopes, "blocks": blocks}


def verify_indexed_scope(document, blocks, event):
    declared = INDEXED_CLAUSES.search(event["note"])
    if declared is None:
        if not event["note"].endswith("次改正〕") or len(blocks) != 1:
            raise ValueError("Unrecognized indexed amendment scope")
        return
    expected = {(bool(declared[1]), int(number(n)), declared[3]) for n in declared[2].split("・")}
    selected = []
    for block in blocks:
        start = position(document, block["start"])
        match = NUMBERED_OPENING.match(printed(document.paragraphs[start][1]))
        supplemental = any(printed(t) == "附　則" for _, t in document.paragraphs[:start])
        if not match:
            raise ValueError("Scoped amendment has no numbered opening")
        selected.append((supplemental, int(number(match[1] or match[2])), "条" if match[1] else "項"))
    if len(selected) != len(expected) or set(selected) != expected:
        raise ValueError("Scoped amendment clauses differ from the NDL index")


def body_after_replacement(root, spec, row, law_title, law_number, watched, paths, *, offline):
    event = row["ndl_event"]
    identifier = spec["ndl_id"]
    if event and event["related_ndl_id"] != identifier:
        raise ValueError("Amendment publication differs from the reconciled inventory")
    if event is None:
        candidates = lookup(root, row["law_number"], offline=offline)
        if [a["ndl_id"] for a in candidates["matches"]] != [identifier]:
            raise ValueError("e-Gov-only record could not be bound to an NDL legal instrument")
    document, source = load_publication(root, spec, identifier, offline=offline)
    if spec["kind"] == "historical-date":
        latest, timing = house_bound(document, spec, event)
        return {"latest": latest, "publication": source, "timing": timing, "basis": "bounded-house-effect"}
    if spec["kind"] == "scope":
        if event:
            verify_indexed_scope(document, spec["blocks"], event)
        return {**scoped_blocks(document, spec, watched, paths, law_number), "publication": source,
                "basis": "reviewed-numbered-scope"}
    raise ValueError(f"Unrecognized `{law_title}` amendment review kind")


def dated_by_constitution(root, spec, entry, *, offline):
    leading = entry["egov_supplement"]["opening_sentences"]
    if [row["text"] for row in leading] != ["この法律は、日本国憲法施行の日から、これを施行する。"]:
        raise ValueError("Referenced commencement is not linked by the supplementary provision")
    raw, source = xml_record(root, spec["xml"], offline=offline)
    _, nodes, sentences = independent(raw)
    path = spec["path"]
    if (not source["revision"].startswith("321CONSTITUTION_") or
            nodes[path.split("/Paragraph[", 1)[0]] != ("Article", "100", 0, 0, 0) or
            sentences[path] != "この憲法は、公布の日から起算して六箇月を経過した日から、これを施行する。"):
        raise ValueError("The referenced edition does not establish Constitution Article 100")
    return {"latest": source["date"], "basis": "constitutional-commencement", "dependent_clause": leading[0],
            "witness": {"source": source, "path": path, "text": sentences[path]}}


def baseline(root, spec, entry, law_title, law_number, *, offline):
    event = entry["ndl_event"]
    if (not event or event["relation"] != "改正" or event["related_ndl_id"] != spec["ndl_id"] or
            not event["note"].endswith("次改正〕")):
        raise ValueError("Baseline is not a separately indexed amending act")
    document, source = load_publication(root, spec, spec["ndl_id"], offline=offline)
    target, directive = (paragraph(document, spec[key]) for key in ("target", "directive"))
    replacement = PART_REPLACEMENT.fullmatch(directive["text"])
    first = position(document, spec["directive"])
    end = position(document, spec["following_part"])
    if (target["text"] != f"{law_title}（{law_number}）の一部を次のように改正する。" or not replacement or
            not re.match(rf"^第{NUM}編", printed(document.paragraphs[end][1])) or not first < end):
        raise ValueError("Replacement does not bind the expected law and parts")
    begin, stop = (int(number(n)) for n in replacement.groups())
    after_part = int(number(re.match(rf"^第({NUM})編", printed(document.paragraphs[end][1]))[1]))
    if after_part != stop + 1:
        raise ValueError("Replacement does not run to the next division")
    timing = commencement(document, spec["commencement"], event, bound_clauses=[])
    day = spec["commencement"]["day"]
    if not timing["window"]["earliest"] <= day <= timing["window"]["latest"]:
        raise ValueError("Attested date is outside the statutory commencement window")
    timing["attestations"] = commencement_attestations(root, spec["commencement"]["sources"], source["page_title"], day,
                                                         offline=offline)
    transition_first, transition_stop = [position(document, locator) for locator in spec["transition"]]
    if not end < transition_first < transition_stop or not printed(document.paragraphs[transition_stop][1]).startswith("（"):
        raise ValueError("Transitional source region is incomplete")
    transition = [paragraph(document, locator) for locator in range(transition_first, transition_stop)]
    units = {}
    for key, record in spec["articles"].items():
        start = position(document, record["start"])
        last = position(document, record["stop"])
        part = position(document, record["part"])
        title = printed(document.paragraphs[part][1])
        match = re.fullmatch(rf"第({NUM})編　[^（]+", title)
        if (not first < part < start < last <= end or not match or not begin <= int(number(match[1])) <= stop or
                any(re.fullmatch(rf"第{NUM}編　[^（]+", printed(t)) for _, t in document.paragraphs[part + 1:start])):
            raise ValueError("Article is outside the replaced main-provision part")
        source_text = [(a, printed(t)) for a, t in document.paragraphs[start:last]]
        parsed = parse_printed_article(source_text, int(key))
        units[key] = {"units": [{"address": [p, item], **unit} for (_, p, item), unit in parsed.items()],
                      "part": [0, int(number(match[1]))], "boundary": paragraph(document, last)}
    renumbering = None
    if "renumbering" in spec:
        review = spec["renumbering"]
        law = paragraph(document, review["opening"])
        operation = paragraph(document, review["operation"])
        match = re.fullmatch(rf"第({NUM})条中「第({NUM})条」を「第({NUM})条」に改める。", operation["text"])
        if (law["text"] != "第五条　民法施行法（明治三十一年法律第十一号）の一部を次のように改正する。" or
                operation["paragraph"] != law["paragraph"] + 1 or not match or str(number(match[2])) not in units):
            raise ValueError("Renumbered reference is outside the reviewed replacement")
        renumbering = {"referencing_law": law, "operation": operation, "referencing_article": int(number(match[1])),
                       "old_article": int(number(match[2])), "new_article": int(number(match[3]))}
    return {"publication": source, "target": target, "directive": directive, "parts": [begin, stop], "date": day,
            "commencement": timing, "transition": transition, "articles": units, "renumbered_reference": renumbering}


def audit(root, spec, ndl, *, offline):
    inventory = amendment_inventory(root, ndl, spec, offline=offline)
    law = inventory["law"]
    matches = [(catalogue, cite) for key, catalogue, cite in cohort(ndl) if key == law]
    catalogue = matches[0][0]
    title, law_number = catalogue["title"], spec["law_number"]
    cites = [cite for selected, cite in matches if selected == catalogue]
    if any(cite["address"][1:] != ["", ""] for cite in cites) or len(cites) != len(matches):
        raise ValueError("Whole-article replacement cohort includes an unsupported citation address")
    watched = sorted({int(cite["address"][0]) for cite in cites})
    if set(watched) != {int(a) for a in spec["baseline"]["articles"]}:
        raise ValueError("Reviewed articles differ from the historical citation cohort")
    citing = {}
    for cite in cites:
        _, source = xml_record(root, {"revision": cite["revision"], "sha256": cite["source_sha256"]}, offline=offline)
        if source["date"] != cite["asof"]:
            raise ValueError("Citation differs from the citing revision date")
        citing[source["revision"]] = source
    verify_source_spans(root, cites, explicit_addresses=True)
    raw, _ = xml_record(root, spec["comparison"], offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    paths = [xml_divisions(nodes, article) for article in watched]
    after = comparison_articles(nodes, sentences, watched)
    work = spec["reviews"]
    initial_key = spec["baseline"]["law_number"]
    initial_row, = [entry for entry in inventory["records"] if entry["law_number"] == initial_key]
    if (inventory["undated_ndl_events"] or any(row["labels_disagree"] for row in inventory["records"]) or
            work.keys() != {r["law_number"] for r in inventory["records"] if r["law_number"] != initial_key}):
        raise ValueError("Reviewed evidence does not cover the reconciled predecessor and follow-up inventory")
    recovered = baseline(root, spec["baseline"], initial_row, title, law_number, offline=offline)
    reviewed = []
    for row in inventory["records"]:
        key = row["law_number"]
        if key == initial_key:
            continue
        reviewed_spec = work[key]
        try:
            if reviewed_spec["kind"].startswith("gazette-"):
                if row["ndl_event"] is None:
                    raise ValueError("Archival predecessor lacks an indexed edition")
                evidence = archival_predecessor(root, reviewed_spec, row["ndl_event"], watched, offline=offline)
            elif reviewed_spec["kind"] == "constitutional-date":
                evidence = dated_by_constitution(root, reviewed_spec, row, offline=offline)
            else:
                evidence = body_after_replacement(root, reviewed_spec, row, title, law_number, watched, paths,
                                                  offline=offline)
            if "latest" in evidence and not row["earliest_label"] <= evidence["latest"] < recovered["date"]:
                raise ValueError("Predecessor is not bounded strictly before replacement")
        except (ValueError, KeyError) as error:
            raise ValueError(f"Amendment {key}: {error}") from error
        reviewed.append({"law_number": key, **evidence})
    for article, path in zip(watched, paths, strict=True):
        item = recovered["articles"][str(article)]
        if not path or path[0] != item["part"] or text_matrix(item["units"]) != text_matrix(after[article]):
            raise ValueError(f"Replacement differs from comparator at Article {article}")
        item["comparison"] = after[article]
    results = [{"citation": cite, "status": TEXT_STATUS, "units": recovered["articles"][cite["address"][0]]["units"]}
               for cite in cites]
    return {"law": law, "inventory": inventory, "baseline": recovered, "baseline_law_number": initial_key,
            "citation_sources": citing, "reviews": reviewed, "results": results, "legal_applicability": "unverified"}


def generate(report):
    def nat_day(day):
        return day.replace("-", "")

    def matrix(rows):
        return lean_list(text_matrix(rows), lambda row: lean_list(row, lean_string))

    def clearance(record):
        if "latest" in record:
            return f".before {nat_day(record['latest'])}"
        terms = []
        for scope in record["scopes"]:
            articles = lean_list(scope["candidate_articles"], str)
            ranges = lean_list(scope["candidate_ranges"], lambda pair: f"({pair[0]}, {pair[1]})")
            terms.extend(f"⟨{target}, {articles}, {ranges}⟩" for target in scope["watch"])
        return ".disjoint " + lean_list(terms, str)

    ids = [row["law_number"] for row in report["inventory"]["records"] if row["law_number"] != report["baseline_law_number"]]
    reviewed = [f"({lean_string(row['law_number'])}, {clearance(row)})" for row in report["reviews"]]
    header = ("import JPVerify.ReplacementTimeline\nopen JPVerify.ReplacementTimeline\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n"
              f"private def expected : List String := {lean_list(ids, lean_string)}\n"
              "private def reviewed : List (String × Clearance) := [\n  " + ",\n  ".join(reviewed) + "\n]\n\n")
    statements, bindings = [], {}
    for result in report["results"]:
        cite = result["citation"]
        key = cite["address"][0]
        binding = {"kind": TEXT_STATUS, "law": report["law"], "address": cite["address"],
                   "source": [cite["revision"], cite["path"], cite["span"]],
                   "comparison": report["inventory"]["comparator"]["revision"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        start, day, end = (nat_day(value) for value in (report["baseline"]["date"], cite["asof"],
                                                         report["inventory"]["comparator"]["date"]))
        published = matrix(result["units"])
        compared = matrix(report["baseline"]["articles"][key]["comparison"])
        statements.append(f"theorem cert_{identifier} :\n  Recovered expected reviewed [] {start} {day} {end}\n"
                          f"  {published}\n  {compared} :=\n"
                          f"  ⟨rfl, rfl, by decide, by decide, rfl⟩\n#print axioms cert_{identifier}")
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
    report = audit(args.data, json.loads(inputs["review"]), json.loads(inputs["ndl"]), offline=args.offline)
    report["inputs"] = {label: sha256(raw).hexdigest() for label, raw in inputs.items()}
    raw, (source, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/ReplacementTimeline.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Whole article replacement artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "WholeArticleReplacementCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(report['results'])} reconstructed whole articles; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
