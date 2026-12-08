"""Reconstruct and certify reviewed historical article texts with dated amendments."""
import argparse
from calendar import monthrange
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

from .amendment_graph import numbered_footprint, printed, review_graph
from .audit import independent
from .cite import NUM, number
from .enactment_replay import ARTICLE, PARAGRAPH, load_document, parse_printed_article, revision_day
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .ndl_history import announcement_date, law_number_key
from .prove import check, lean_list, lean_string
from .source import API, REVISION, api_law, digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.DatedAmendmentCertificates"
UNIT_PATH = re.compile(r"/Paragraph\[(\d+)\](/Item\[(\d+)\])?/(Item|Paragraph)Sentence\[1\]"
                       r"(?:/Column\[(\d+)\])?/Sentence\[(\d+)\]")
WINDOW = re.compile(rf"１　この法律は、公布の日から起算して({NUM})年(?:({NUM})月)?"
                    r"を超えない範囲内において政令で定める日から施行する。")
SUBSTITUTE = re.compile(fr"{ARTICLE}{PARAGRAPH}中「([^」]+)」を「([^」]+)」に改める。")
INSERT = re.compile(fr"{ARTICLE}中{PARAGRAPH}を{PARAGRAPH}とし、{PARAGRAPH}から{PARAGRAPH}"
                    fr"までを一項ずつ繰り下げ、{PARAGRAPH}の次に次の一項を加える。")
DIET_SOURCE = re.compile(r"https://www\.sangiin\.go\.jp/japanese/joho1/kousei/gian/\d+/(?:meisai|pdf)/[a-z0-9]+\.(?:htm|pdf)")
BILL_AMENDMENT = re.compile(
    r"信託法案の一部を次のように修正する。"
    r"附則第三項の見出しを削り、同項の前に見出しとして「（受益者の定めのない信託に関する経過措置）」を付し、"
    r"同項中「([^」]+)」を「([^」]+)」に改め、附則に次の一項を加える。４([^\r\n]+)"
)


def xml_record(root, spec, *, offline):
    revision = spec["revision"]
    if not REVISION.fullmatch(revision):
        raise ValueError(f"Invalid historical edition: {revision}")
    url = f"{API}/law_data/{revision}?response_format=xml"
    path = root / "api" / "historical-text" / f"{revision}.xml"

    def validate(raw):
        law = api_law(raw, revision)
        if sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError(f"XML hash differs: {revision}")
        date_text = ET.fromstring(raw).findtext("revision_info/amendment_enforcement_date")
        if date_text != revision_day(revision):
            raise ValueError(f"XML metadata date differs: {revision}")
        return law

    body = read_history_body(root, revision)
    if body is None:
        if offline:
            raise ValueError(f"Missing historical edition: {revision}")
        fetch(url, path, lambda candidate: validate(candidate.read_bytes()))
        body = path, path.read_bytes()
    _, raw = body
    law = validate(raw)
    metadata = ET.fromstring(raw).find("revision_info")
    return raw, {**spec, "url": url, "archive": str(path.relative_to(root)),
                 "date": revision_day(revision), "law_number": law.findtext("LawNum"),
                 "amendment": metadata.findtext("amendment_law_num")}


def date_witness(root, spec, *, offline):
    _, data = xml_record(root, spec["xml"], offline=offline)
    mode = spec["mode"]
    if mode == "original" and data["revision"].endswith("_000000000000000"):
        observed = data["law_number"]
    elif mode == "amendment":
        observed = data["amendment"]
    else:
        raise ValueError("Unexpected date witness")
    if law_number_key(observed) != law_number_key(spec["act_number"]):
        raise ValueError(f"Date witness identifies a different enactment: {data['revision']}")
    return {**data, "mode": mode}


def chronological_bound(promulgated, clause):
    match = WINDOW.fullmatch(clause)
    if match is None:
        raise ValueError("Unsupported original commencement clause")
    onset = date.fromisoformat(promulgated)
    months = (onset.year + int(number(match[1]))) * 12 + onset.month - 1
    months += int(number(match[2])) if match[2] else 0
    year, month = divmod(months, 12)
    month += 1
    return date(year, month, min(onset.day, monthrange(year, month)[1])).isoformat()


def commencement_evidence(root, review, catalog, clause, articles, *, offline):
    spec = review.get("commencement_qualifier")
    if spec is None:
        return chronological_bound(catalog["promulgated"], clause), None
    general, marker, exception = printed(clause).partition("ただし、")
    if (not general.startswith("第一条　") or not marker or exception != spec["exception"]
            or any(numbered_footprint([(None, exception)], []).reaches(a) for a in articles)):
        raise ValueError("An original commencement exception may apply to a protected article")
    upper = chronological_bound(catalog["promulgated"], "１　" + general.removeprefix("第一条　"))
    raw, source = xml_record(root, spec["order"], offline=offline)
    _, _, sentences = independent(raw)
    alias = sentences[spec["alias_path"]]
    statement = sentences[spec["commencement_path"]]
    observed = re.fullmatch(r"この政令は、法の施行の日（(.+日)）から施行する。", statement)
    if (f"{catalog['title']}（以下「法」という。）" not in alias or observed is None
            or law_number_key(source["law_number"]) != law_number_key(spec["order_number"])):
        raise ValueError("Commencement witness does not identify the reviewed law")
    reported = announcement_date(observed[1])
    if reported is None or not catalog["promulgated"] <= reported <= upper:
        raise ValueError("Reported commencement date is outside the statutory interval")
    return upper, {"xml": source, "alias_path": spec["alias_path"], "alias_sentence": alias,
                   "commencement_path": spec["commencement_path"], "commencement_sentence": statement,
                   "reported_date": reported, "statutory_upper_bound": upper, "exception": exception}


def original_articles(doc, selected):
    found = {}
    for key, (start, stop) in selected.items():
        article = int(key)
        units = parse_printed_article(doc.section(start, stop), article)
        found[article] = [{"address": [paragraph, item], **unit}
                          for (_, paragraph, item), unit in units.items()]
    return found


def diet_source(root, spec, *, offline):
    url = spec["url"]
    if not DIET_SOURCE.fullmatch(url):
        raise ValueError(f"Invalid parliamentary source URL: {url}")
    path = root / "ndl" / "sangiin" / f"{sha256(url.encode()).hexdigest()}{Path(url).suffix}"

    def validate(file):
        if digest(file) != spec["sha256"]:
            raise ValueError(f"Parliamentary source hash differs: {url}")

    if not path.exists():
        if offline:
            raise ValueError(f"Missing parliamentary source: {url}")
        fetch(url, path, validate)
    validate(path)
    return path, {**spec, "archive": str(path.relative_to(root))}


def bill_correction(root, spec, document, sentences, *, offline):
    overview, overview_source = diet_source(root, spec["overview"], offline=offline)
    pdf, pdf_source = diet_source(root, spec["pdf"], offline=offline)
    summary = overview.read_text(encoding="utf-8")
    approved_links = re.findall(r'href="([^"]+)"[^>]*>\s*衆議院法務委員会の修正案（165回・可決）', summary)
    if [urljoin(overview_source["url"], link) for link in approved_links] != [pdf_source["url"]]:
        raise ValueError("The legislative history no longer identifies the approved amendment PDF")
    encoded = subprocess.run(["pdftotext", "-raw", str(pdf), "-"], check=True,
                             capture_output=True, timeout=30).stdout.decode()
    instruction = "".join(encoded.split())
    match = BILL_AMENDMENT.search(instruction)
    if match is None:
        raise ValueError("The approved amendment instruction differs")
    old, new, addition = match.groups()
    original = []
    for position, anchor in enumerate(spec["original_anchors"], 1):
        line = document.paragraphs[document.at(anchor)][1]
        marker, _, body = line.partition("　")
        if int(marker) != position or not body:
            raise ValueError(f"Unidentified supplementary paragraph: {anchor}")
        original.append(body)
    if original[2].count(old) != 1:
        raise ValueError("The bill text does not contain a unique correction span")
    before, after = original[2].split(old)
    amended = [*original[:2], before + new + after, addition]
    lookup = "/Law[1]/LawBody[1]/SupplProvision[1]/Paragraph"
    paths = [f"{lookup}[{n}]/ParagraphSentence[1]/Sentence[1]" for n in range(1, 5)]
    if amended != [sentences[path] for path in paths]:
        raise ValueError("Approved bill amendment differs from the e-Gov supplementary text")
    return {"sources": [overview_source, pdf_source], "instruction": match[0],
            "original_anchors": spec["original_anchors"], "original": original, "comparison_paths": paths,
            "amended": amended, "substitution": {"left": before, "old": old, "new": new, "right": after},
            "added_paragraph": addition}


def comparison_articles(nodes, sentences, selected):
    output = {}
    for article in selected:
        path, = [path for path, node in nodes.items() if "/MainProvision[1]/" in path
                 and node == ("Article", str(article), 0, 0, 0)]
        unit_parts = defaultdict(lambda: defaultdict(list))
        for source_path, sentence in sentences.items():
            if not source_path.startswith(path + "/"):
                continue
            match = UNIT_PATH.fullmatch(source_path[len(path):])
            if match is None or any(nodes[source_path][2:]):
                raise ValueError(f"Unsupported e-Gov provision shape: {source_path}")
            paragraph, item_path, item, kind, column, serial = match.groups()
            if (kind == "Item") != bool(item_path):
                raise ValueError(f"Wrong sentence container: {source_path}")
            base = f"{path}/Paragraph[{paragraph}]"
            if nodes[base][:2] != ("Paragraph", paragraph) or (
                    item and nodes[base + item_path][:2] != ("Item", item)):
                raise ValueError(f"Unexpected numbering at {source_path}")
            unit_parts[(int(paragraph), int(item or 0))][int(column or 0)].append(
                (int(serial), source_path, sentence))

        output[article] = []
        for address, columns in sorted(unit_parts.items()):
            if list(columns) not in ([0], list(range(1, len(columns) + 1))):
                raise ValueError(f"Unexpected e-Gov column numbering: {address}")
            if any([n for n, _, _ in sentences] != list(range(1, len(sentences) + 1))
                   for sentences in columns.values()):
                raise ValueError(f"Unexpected e-Gov sentence numbering: {address}")
            text = "　".join("".join(t for _, _, t in sentences) for sentences in columns.values())
            output[article].append({"address": list(address), "text": text,
                                    "paths": [p for sentences in columns.values() for _, p, _ in sentences]})
    return output


def text_matrix(units):
    paragraphs = []
    for row in units:
        p, item = row["address"]
        if p == len(paragraphs) + 1 and item == 0:
            paragraphs.append([row["text"]])
        elif paragraphs and p == len(paragraphs) and item == len(paragraphs[-1]):
            paragraphs[-1].append(row["text"])
        else:
            raise ValueError(f"Missing or duplicate provision address: {row['address']}")
    return paragraphs


def operation(lines, article_numbers, day):
    anchors, texts = zip(*lines, strict=True)
    text = texts[0]
    match = SUBSTITUTE.fullmatch(text)
    if match and len(lines) == 1:
        a, p, old, new = match.groups()
        result = {"kind": "substitute", "article": int(number(a)), "paragraph": int(number(p)),
                  "old": old, "new": new}
    else:
        match = INSERT.fullmatch(text)
        if match is None or len(lines) != 2:
            raise ValueError(f"Unsupported scoped amendment instruction: {text}")
        a, end, new_last, first, last, after = map(lambda x: int(number(x)), match.groups())
        marker, divider, body = texts[1].partition("　")
        if not divider or not marker or not body or not marker.isdecimal():
            raise ValueError("Missing inserted paragraph number")
        if (last != end - 1 or new_last != end + 1 or first != after + 1
                or int(marker) != after + 1 or not 0 < after < last):
            raise ValueError(f"Inconsistent renumbering: {text}")
        result = {"kind": "insert-after", "article": a, "paragraph": after, "old_last": end, "text": body}
    if result["article"] not in article_numbers:
        raise ValueError(f"Scoped operation outside the reviewed articles: {text}")
    return {**result, "day": day, "anchors": list(anchors)}


def replay(original, entries, day):
    current = [list(paragraph) for paragraph in original]
    for entry in entries:
        if entry["day"] > day:
            continue
        index = entry["paragraph"]
        if entry["kind"] == "insert-after":
            if len(current) != entry["old_last"] or not 0 < index < len(current):
                raise ValueError("Pre-amendment paragraph inventory differs")
            current.insert(index, [entry["text"]])
        elif entry["kind"] == "substitute":
            text = current[index - 1][0]
            if text.count(entry["old"]) != 1:
                raise ValueError("Substitution does not address a unique span")
            left, right = text.split(entry["old"])
            if (left, right) != (entry["left"], entry["right"]):
                raise ValueError("Substitution context differs at the effective date")
            current[index - 1][0] = left + entry["new"] + right
        else:
            raise ValueError(f"Unexpected amendment operation: {entry['kind']}")
    return current


def reviewed_events(review, catalog, comparison_day, documents, witnesses, original):
    reviewed = {row["ndl_id"]: row for row in review["events"]}
    events = [event for event in catalog["events"]
              if not event["promulgated"] or event["promulgated"] <= comparison_day]
    if (len(events) != len(review["events"])
            or {event["related_ndl_id"] for event in events} != reviewed.keys()
            or any(not event["promulgated"] for event in events)):
        raise ValueError("Reviewed amendments do not cover the NDL inventory")
    evidence, operations = [], defaultdict(list)
    for event in sorted(events, key=lambda row: row["promulgated"]):
        key = event["related_ndl_id"]
        row = reviewed[key]
        document, _ = documents[key]
        block = document.section(row["start"], row["stop"])
        lead = block[0][1]
        if row.get("listed"):
            target = [text for anchor, text in block[1:] if anchor == row["listed"]]
            valid = lead.endswith("に改める。") and target == [
                f"二　{catalog['title']}（{review['law_number']}）第二百四十七条"]
        elif row.get("indirect"):
            alias = document.paragraphs[document.at(row["indirect"])][1]
            valid = ("平成十八年法律第五十号。第三号及び附則第三十五条において"
                     "「一般社団・財団法人法等整備法」という。" in alias) and (
                         lead == "第三十五条　一般社団・財団法人法等整備法の一部を次のように改正する。")
        else:
            number_text = row.get("printed_law_number", review["law_number"])
            valid = bool(re.fullmatch(fr"{ARTICLE}　{re.escape(catalog['title'])}（{re.escape(number_text)}）"
                                      r"の一部を次のように改正する。", lead))
        if not row["scope"] or not valid:
            raise ValueError(f"Invalid reviewed amendment block: {key}")
        patches = []
        detail = {"catalog_event": event, "scope_review": row["scope"], "source_block": block}
        if "transition" in row:
            detail["transition"] = document.section(*row["transition"])
        if row.get("patch"):
            anchor, statement = row["commencement"]
            commencement = document.paragraphs[document.at(anchor)][1]
            if not commencement.startswith(statement):
                raise ValueError("House commencement clause differs")
            expected = witnesses[row["when"]]["law_number" if witnesses[row["when"]]["mode"] == "original"
                                               else "amendment"]
            if law_number_key(expected) != law_number_key(row["date_act"]):
                raise ValueError("Commencement clause points to a different date witness")
            day = witnesses[row["when"]]["date"]
            if not event["promulgated"] <= day <= comparison_day:
                raise ValueError("Invalid effective date for scoped amendment")
            detail.update(date=day, date_witness=row["when"], commencement=[anchor, commencement])
            by_anchor = dict(block[1:])
            for patch in row["patch"]:
                patches.append(operation([(anchor, by_anchor[anchor]) for anchor in patch], original, day))
            for entry in patches:
                operations[entry["article"]].append({**entry, "amendment_ndl_id": key})
        evidence.append(detail)

    for article, entries in operations.items():
        entries.sort(key=lambda row: row["day"])
        records_by_day = defaultdict(set)
        for entry in entries:
            records_by_day[entry["day"]].add(entry["amendment_ndl_id"])
        if any(len(records) > 1 for records in records_by_day.values()):
            raise ValueError(f"No reviewed order for same-day amendments to Article {article}")
        executed = []
        for row in entries:
            if row["kind"] == "substitute":
                current = replay(original[article], executed, row["day"])
                text = current[row["paragraph"] - 1][0]
                if text.count(row["old"]) != 1:
                    raise ValueError("Substitution does not address a unique span")
                row["left"], row["right"] = text.split(row["old"])
            executed.append(row)
    return evidence, operations


def audit_law(root, review, cases, documents, witnesses, *, offline):
    catalog = cases[0][0]
    if any(other != catalog or other["ndl_id"] != review["ndl_id"] for other, _ in cases):
        raise ValueError("Unexpected NDL law identity")
    if review["comparison"]["revision"].split("_", 1)[0] != review["law"]:
        raise ValueError("Comparison edition identifies a different law")
    refs = [ref for _, ref in cases]
    if any(revision_day(ref["revision"]) != ref["asof"] for ref in refs):
        raise ValueError("Citation date differs from source revision")
    revisions = {ref["revision"]: ref["source_sha256"] for ref in refs}
    for revision, checksum in revisions.items():
        xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
    verify_source_spans(root, refs, explicit_addresses=True)
    doc, _ = documents[review["ndl_id"]]
    original = original_articles(doc, review["articles"])
    matrices = {a: text_matrix(units) for a, units in original.items()}
    anchor = review["commencement_anchor"]
    original_commencement = doc.paragraphs[doc.at(anchor)]
    bound, commencement = commencement_evidence(root, review, catalog, original_commencement[1], original,
                                                offline=offline)
    raw, comparison = xml_record(root, review["comparison"], offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    if law_number_key(comparison["law_number"]) != law_number_key(review["law_number"]):
        raise ValueError("Comparison law number differs")
    later = comparison_articles(nodes, sentences, original)
    graph = bool(review.get("amendment_graph"))
    if graph:
        events = review_graph(review, catalog, comparison["date"], documents)
        operations = defaultdict(list)
    else:
        events, operations = reviewed_events(review, catalog, comparison["date"], documents, witnesses, matrices)
    articles = []
    for a in original:
        expected = text_matrix(later[a])
        if replay(matrices[a], operations[a], comparison["date"]) != expected:
            raise ValueError(f"Replay differs from the independent XML for Article {a}")
        articles.append({"article": a, "original": original[a], "operations": operations[a], "comparison": later[a]})

    def at(day, address):
        if not bound <= day <= comparison["date"]:
            raise ValueError(f"Date outside the evidence window: {day}")
        a, p, i = address
        if p < 1:
            raise ValueError("Invalid paragraph number")
        return replay(matrices[a], operations[a], day)[p - 1][i]

    results = []
    for ref in refs:
        a, p, i = ref["address"]
        address = [int(a), int(p or 1), int(i or 0)]
        results.append({"citation": ref, "address": address, "text": at(ref["asof"], address),
                        "article_level": not p, "status": "article-slice-reconstructed"})
    controls = []
    for row in review["controls"]:
        text = at(row["day"], row["address"])
        expected_from = row["expected_from"]
        a, p, i = row["address"]
        if expected_from is None:
            inserts = [op for op in operations[a] if op["kind"] == "insert-after" and op["paragraph"] + 1 == p]
            if len(inserts) != 1 or i or text != inserts[0]["text"]:
                raise ValueError("Inserted paragraph control disagrees with reviewed source")
        else:
            original_a, original_p, original_item = expected_from
            if text != matrices[original_a][original_p - 1][original_item]:
                raise ValueError("Renumbered control differs from the original unit")
        controls.append({**row, "text": text})
    result = {"law": review["law"], "ndl_id": review["ndl_id"], "commencement_clause": original_commencement,
            "commenced_by": bound, "comparison_xml": comparison, "articles": articles,
            "catalog_amendments": events, "results": results, "controls": controls}
    if "bill_correction" in review:
        result["bill_correction"] = bill_correction(root, review["bill_correction"], doc, sentences, offline=offline)
    if graph:
        result["amendment_graph"] = True
    if commencement is not None:
        result["commencement_witness"] = commencement
    return result


def audit(root, review, ndl, *, offline):
    publications = {key: load_document(root, spec, offline=offline)
                    for key, spec in review["publications"].items()}
    witnesses = {key: date_witness(root, spec, offline=offline) for key, spec in review["date_witnesses"].items()}
    grouped = defaultdict(list)
    for law, catalog, ref in cohort(ndl):
        grouped[law].append((catalog, ref))
    results = []
    for law in review["laws"]:
        results.append(audit_law(root, law, grouped[law["law"]], publications, witnesses, offline=offline))
    return {"publications": {key: source for key, (_, source) in publications.items()},
            "date_witnesses": witnesses, "laws": results, "legal_applicability": "unverified"}


def generate(report):
    statements, bindings = [], {}

    def literal(units):
        return lean_list(text_matrix(units), lambda p: lean_list(p, lean_string))

    def day(iso):
        return iso.replace("-", "")

    def op(row):
        p = row["paragraph"]
        if row["kind"] == "substitute":
            payload = f".substitute {p} 0 " + " ".join(lean_string(row[k]) for k in ("left", "old", "new", "right"))
        else:
            payload = f".insertAfter {p} {row['old_last']} {lean_string(row['text'])}"
        return f"⟨{day(row['day'])}, {payload}⟩"

    for law in report["laws"]:
        def values(a):
            suffix = f"{law['law']}_{a}"
            return f"base_{suffix}", f"ops_{suffix}"

        for article in law["articles"]:
            a = article["article"]
            start, steps = values(a)
            identifier = sha256(json_bytes([law["comparison_xml"]["revision"], a])).hexdigest()
            statements.extend([f"private def {start} := article {literal(article['original'])}",
                               f"private def {steps} : List DatedOperation := {lean_list(article['operations'], op)}",
                               f"theorem cert_{identifier} : asOf {day(law['comparison_xml']['date'])} {start} {steps}"
                               f" = some (article {literal(article['comparison'])}) := rfl\n"
                               f"#print axioms cert_{identifier}"])
            bindings[identifier] = {"law": law["law"], "article": a, "kind": "full-article-comparison"}

        for row in law["results"] + law["controls"]:
            cite = row.get("citation")
            date_text = cite["asof"] if cite else row["day"]
            a, p, item = row["address"]
            start, steps = values(a)
            bind = {"law": law["law"], "address": row["address"], "day": date_text,
                    "kind": "citation" if cite else "effective-date-control"}
            if cite:
                bind["source"] = [cite["revision"], cite["path"], cite["span"]]
            identifier = sha256(json_bytes(bind)).hexdigest()
            expr = (f"RecoveredUnit {day(law['commenced_by'])} {day(date_text)} {start} {steps}"
                    f" {p} {item} {lean_string(row['text'])}")
            statements.append(f"theorem cert_{identifier} : {expr} := ⟨by decide, rfl⟩\n#print axioms cert_{identifier}")
            bindings[identifier] = bind
        if corrected := law.get("bill_correction"):
            bind = {"law": law["law"], "kind": "approved-bill-amendment", "source_paths": corrected["comparison_paths"]}
            identifier = sha256(json_bytes(bind)).hexdigest()
            prior = lean_list(corrected["original"], lambda text: lean_list([text], lean_string))
            after = lean_list(corrected["amended"], lambda text: lean_list([text], lean_string))
            quoted = " ".join(lean_string(corrected["substitution"][key]) for key in ("left", "old", "new", "right"))
            addition = lean_string(corrected["added_paragraph"])
            statements.append(f"theorem cert_{identifier} :\n"
                              f"    (execute (article {prior}) (.substitute 3 0 {quoted})).bind "
                              f"(fun text => execute text (.insertAfter 3 3 {addition}))\n"
                              f"    = some (article {after}) := rfl\n#print axioms cert_{identifier}")
            bindings[identifier] = bind
        if law.get("amendment_graph"):
            for row in law["catalog_amendments"]:
                event = row["catalog_event"]
                bind = {"law": law["law"], "kind": "scope-separation", "amendment_ndl_id": event["related_ndl_id"],
                        "target_ndl_id": row["target_ndl_id"], "protected_articles": row["protected_articles"],
                        "opening_anchor": row["source_block"][0][0]}
                identifier = sha256(json_bytes(bind)).hexdigest()
                watch = lean_list(row["protected_articles"], str)
                fields = lean_list(row["candidate_articles"], str)
                ranges = lean_list(row["candidate_ranges"], lambda span: f"({span[0]}, {span[1]})")
                statements.append(f"theorem cert_{identifier} :\n"
                                  f"  JPVerify.AmendmentScope.separate {watch} {fields} {ranges} = true := rfl\n"
                                  f"#print axioms cert_{identifier}")
                bindings[identifier] = bind
    graph_import = "import JPVerify.AmendmentScope\n" if any(law.get("amendment_graph") for law in report["laws"]) else ""
    header = (f"import JPVerify.DatedAmendment\n{graph_import}open JPVerify.DatedAmendment\nnamespace {NAMESPACE}\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 4000000\n\n")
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
    source, bindings = generate(report)
    raw = json_bytes(report)
    manifest_data = {"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/DatedAmendment.lean")),
                           "namespace": NAMESPACE, "bindings": bindings}
    if any(law.get("amendment_graph") for law in report["laws"]):
        manifest_data["scope_predicate_sha256"] = digest(Path("JPVerify/AmendmentScope.lean"))
    manifest = json_bytes(manifest_data)
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Replay artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "DatedAmendmentCertificates.lean"
        path.write_bytes(source)
        ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(sum(len(law["results"]) for law in report["laws"]), "historical citations;",
          len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
