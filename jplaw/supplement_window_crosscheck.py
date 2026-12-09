"""Cross-check selected supplementary windows with independent source readers."""
import argparse
from collections import Counter
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
from xml.etree import ElementTree
from zipfile import ZipFile

from .source import digest, fetch, json_bytes, write_atomic


HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
KINDS = {
    "Article": ("平成11年法律第220号", "平成15年法律第61号", "令和5年法律第47号", "令和8年法律第46号"),
    "Paragraph": ("昭和39年法律第169号", "平成16年法律第146号", "昭和51年法律第54号"),
}
DIGITS = "〇一二三四五六七八九"
DIGIT_WIDTH = str.maketrans("０１２３４５６７８９", "0123456789")
HOUSE_PARAGRAPH = re.compile(
    r'<a\s+name\s*=\s*"([A-Z]{2}\d{5})"\s*>\s*</a>\s*<p(?:\s+[^>]*)?>(.*?)</p>',
    re.I | re.S,
)
TAG = re.compile(r"<[^>]+>")
COMPONENT = re.compile(r"([A-Za-z]+)\[([1-9]\d*)\]")
SHORT = "counted-relative-insufficient-siblings"
COMPLETE = "address-range-resolved"
GRADES = {"short": "visible-shortage-omits-original-targets",
          "shifted": "visible-window-differs-from-publication",
          "same": "visible-window-agrees-with-publication"}


def reference_key(row):
    return row["revision"], row["path"], tuple(row["span"])


def choose_rows(receipt, expected):
    """For each cohort and visible-XML status, take the lexically first locator."""
    fingerprint = sha256()
    selected = {}
    cohort_names = {name for names in KINDS.values() for name in names}
    for raw in receipt:
        fingerprint.update(raw)
        row = json.loads(raw)
        cohort = row["source_hint"]["law_number_key"]
        if cohort not in cohort_names:
            continue
        status = row["xml_observation"]["status"]
        if status not in {SHORT, COMPLETE}:
            raise ValueError(f"An unexpected XML status requires a separate review: {cohort}, {status}")
        key = (cohort, status)
        if key not in selected or reference_key(row) < reference_key(selected[key]):
            selected[key] = row
    if fingerprint.hexdigest() != expected or {cohort for cohort, _ in selected} != cohort_names:
        raise ValueError("Expected the entire pinned receipt and each of the seven review cohorts")
    return selected


def house_rows(raw, spec, kind):
    """Read explicit NAME-to-P tokens rather than consuming the production HTML parser."""
    text = raw.decode("cp932")
    tokens = [(match[1], unescape(TAG.sub("", match[2])).strip()) for match in HOUSE_PARAGRAPH.finditer(text)]
    anchors = [spec["supplement_anchor"], *spec[f"{kind.lower()}_anchors"]]
    positions = []
    for name in anchors:
        hits = [i for i, (anchor, _) in enumerate(tokens) if anchor == name]
        if len(hits) != 1:
            raise ValueError(f"Expected a unique explicitly anchored source paragraph: {name}")
        positions.append(hits[0])
    if positions != sorted(set(positions)) or "".join(tokens[positions[0]][1].split()) != "附則":
        raise ValueError("The printed range does not begin at the expected supplement heading")
    pattern = re.compile(rf"第([{DIGITS[1:]}])条\s+(.+)" if kind == "Article" else r"([1-9１-９])\s+(.+)", re.S)
    found = []
    for name, body in tokens[positions[0] + 1:positions[-1] + 1]:
        if name.startswith("DA") and (numbered := pattern.fullmatch(body)):
            numeral = DIGITS.index(numbered[1]) if kind == "Article" else int(numbered[1])
            found.append({"anchor": name, "number": numeral, "body": numbered[2]})
    if ([row["anchor"] for row in found] != anchors[1:]
            or [row["number"] for row in found] != list(range(1, len(anchors)))):
        raise ValueError("The newly parsed supplementary number sequence differs from the reviewed source scope")
    return found


def source_publication(root, spec, kind, *, offline):
    url = spec.get("url") or HOUSE + spec["house_path"]
    if not re.fullmatch(re.escape(HOUSE) + r"(?:housei|houritsu)/[a-z0-9]+\.htm", url):
        raise ValueError("Expected an official House enactment URL")
    archive = root / "ndl" / "house-enactments" / f"{sha256(url.encode()).hexdigest()}.html"

    def validate(path):
        if digest(path) != spec["sha256"]:
            raise ValueError(f"The House source bytes do not match: {url}")

    if not archive.exists():
        if offline:
            raise FileNotFoundError(archive)
        fetch(url, archive, validate)
    validate(archive)
    return {"url": url, "sha256": spec["sha256"], "archive": archive.relative_to(root).as_posix(),
            "heading_anchor": spec["supplement_anchor"], "numbered_openings": house_rows(archive.read_bytes(), spec, kind)}


def resolve_path(law, path):
    segments = path.strip("/").split("/")
    if segments[0] != "Law[1]":
        raise ValueError(f"Expected an absolute Law path: {path}")
    chain = [law]
    for segment in segments[1:]:
        match = COMPONENT.fullmatch(segment)
        if not match:
            raise ValueError(f"Unsupported path component: {segment}")
        children = chain[-1].findall(match[1])
        position = int(match[2]) - 1
        if position >= len(children):
            raise ValueError(f"XML path does not exist: {path}")
        chain.append(children[position])
    if any(node.attrib.get(name) in {"true", "1"} for node in chain for name in ("Delete", "Hide")):
        raise ValueError(f"Non-operative XML path: {path}")
    if any(node.tag in {"AmendProvision", "NewProvision"} for node in chain):
        raise ValueError(f"Amendment quotation is outside this comparison: {path}")
    return chain[-1]


def prose(element):
    return (element.text or "") + "".join((prose(child) if child.tag != "Rt" else "") + (child.tail or "")
                                            for child in element)


def printed_address(element, kind):
    number = int(element.attrib["Num"])
    heading = element.findtext("ArticleTitle" if kind == "Article" else "ParagraphNum") or ""
    heading = heading.strip()
    if not 0 < number < len(DIGITS):
        raise ValueError(f"Unsupported printed address: {number}")
    displayed_number = f"第{DIGITS[number]}条" if kind == "Article" else str(number)
    if heading and heading.translate(DIGIT_WIDTH) != displayed_number:
        raise ValueError(f"Visible heading differs from XML address: {heading}")
    return number, heading


def opening(law, path, kind):
    paragraph_path = path + ("/Paragraph[1]" if kind == "Article" else "")
    paragraph = resolve_path(law, paragraph_path)
    bodies = []
    for container_number, container in enumerate(paragraph.findall("ParagraphSentence"), 1):
        for number, _ in enumerate(container.findall("Sentence"), 1):
            sentence_path = f"{paragraph_path}/ParagraphSentence[{container_number}]/Sentence[{number}]"
            bodies.append(prose(resolve_path(law, sentence_path)))
    if not bodies:
        raise ValueError("The visible earlier unit does not have comparable introductory prose")
    return "".join(bodies)


def observe(raw, row, publication, kind):
    if b"<!DOCTYPE" in raw:
        raise ValueError("DTD is outside the official XML subset")
    tree = ElementTree.fromstring(raw)
    law = tree if tree.tag == "Law" else tree.find(".//Law")
    if law is None:
        raise ValueError("Missing Law node")
    scope = resolve_path(law, row["target_scope"])
    sentence = resolve_path(law, row["path"])
    start, end = row["span"]
    match = re.fullmatch(rf"前([{DIGITS[1:]}]){'条' if kind == 'Article' else '項'}", row["quote"])
    source_text = prose(sentence)
    if (scope.tag != "SupplProvision" or sentence.tag != "Sentence" or not match
            or scope.attrib.get("AmendLawNum") != row["supplement"]["amend_law_num"]
            or scope.attrib.get("Extract") != row["supplement"]["extract"]
            or not 0 <= start < end <= len(source_text)
            or source_text[start:end] != row["quote"] or source_text != row["source_sentence"]):
        raise ValueError("The XML source abbreviation, supplement or sentence differs from the receipt")
    units = scope.findall(kind)
    owner = resolve_path(law, row["owner"] if kind == "Paragraph" else row["owner"].rsplit("/", 1)[0])
    if owner not in units:
        raise ValueError("The reference owner is not a direct unit of the captured supplement")
    position = units.index(owner)
    owner_path = f"{row['target_scope']}/{kind}[{position + 1}]"
    source_prose_path = owner_path + ("/Paragraph[1]" if kind == "Article" else "") + "/ParagraphSentence[1]/Sentence[1]"
    if row["path"] != source_prose_path:
        raise ValueError("The indexed source is not the first sentence of the expected unit opening")
    house = publication["numbered_openings"]
    source_address, source_heading = printed_address(owner, kind)
    if (source_address != house[-1]["number"] or source_text != house[-1]["body"]
            or not source_text.startswith(row["quote"])):
        raise ValueError("The House opening and independent XML source prose or addresses do not match")
    count = DIGITS.index(match[1])
    if len(house) <= count:
        raise ValueError("The source publication has too few preceding printed units")
    expected = [entry["number"] for entry in house[-count - 1:-1]]
    preceding = []
    for ordinal, unit in enumerate(units[:position], 1):
        shown, heading = printed_address(unit, kind)
        if not 0 < shown < house[-1]["number"]:
            raise ValueError("An earlier displayed unit is not a preceding published number")
        path = f"{row['target_scope']}/{kind}[{ordinal}]"
        body = opening(law, path, kind)
        agrees = body == house[shown - 1]["body"]
        details = {"printed_number": shown, "printed_heading": heading, "path": path,
                   "opening_agrees_with_publication": agrees, "opening_sha256": sha256(body.encode()).hexdigest()}
        if not agrees:
            details["xml_opening"] = body
        preceding.append(details)
    numbers = [item["printed_number"] for item in preceding]
    if numbers != sorted(set(numbers)):
        raise ValueError("The XML predecessor numbering is repeated or reversed")
    window = preceding[-count:] if len(preceding) >= count else []
    observed = [unit["printed_number"] for unit in window]
    xml_observation = row["xml_observation"]
    if (xml_observation["status"] != (COMPLETE if window else SHORT)
            or xml_observation["paths"] != [item["path"] for item in window]):
        raise ValueError("The independent XML window does not match the held XML observation")
    comparison = "short" if not window else "same" if observed == expected else "shifted"
    return {"reference": {key: row[key] for key in ("revision", "path", "span", "quote", "source_sha256")},
            "amendment": row["source_hint"]["law_number_key"], "kind": kind,
            "supplement": {"path": row["target_scope"], "amend_law_num": scope.attrib.get("AmendLawNum"),
                           "extract": scope.attrib.get("Extract")},
            "source_address": {"printed_number": source_address, "printed_heading": source_heading,
                               "xml_ordinal": position + 1},
            "source_opening": source_text, "preceding_xml_units": preceding, "xml_window": observed,
            "publication_window": expected, "omitted_original_numbers": sorted(set(expected) - set(numbers)),
            "comparison": comparison, "legal_applicability": "unverified"}


def validate_other_receipts(report, receipts):
    selected = {reference_key(row["reference"]): row for row in report["observations"]}
    for file in receipts:
        with file.open("rb") as handle:
            for line in handle:
                row = json.loads(line)
                key = reference_key(row["reference"])
                if key not in selected:
                    continue
                separate = selected.pop(key)
                kind = separate["kind"].lower()
                if (GRADES[separate["comparison"]] != row["comparison"]
                        or separate["xml_window"] != row["visible_window_numbers"]
                        or separate["publication_window"] != row[f"original_target_{kind}s"]
                        or separate["omitted_original_numbers"] != row[f"omitted_original_target_{kind}s"]):
                    raise ValueError(f"The production and independent source projections differ: {key}")
    if selected:
        raise ValueError(f"{len(selected)} sampled references were missing from the production receipts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--receipt", type=Path, default=Path("data/counted-supplement.jsonl"))
    parser.add_argument("--census", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--report", type=Path, default=Path("evidence/supplement-window-crosscheck.json"))
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    census = json.loads(args.census.read_bytes())
    if digest(args.data / "bulk.zip") != census["bulk_sha256"]:
        raise ValueError("The markup cross-check requires the pinned bulk bundle")
    with args.receipt.open("rb") as incoming:
        selected = choose_rows(incoming, census["output_receipt_sha256"])
    results, publications = [], {}
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          ZipFile(args.data / "bulk.zip") as bulk):
        meta = dict(db.execute("SELECT key,value FROM run_metadata"))
        if not all(meta.get(key) == value for key, value in
                   {"index_ready": "1", "asof": census["asof"], "bulk_sha256": census["bulk_sha256"]}.items()):
            raise ValueError("The database is not the completed index of the pinned supplement census")
        for kind, names in KINDS.items():
            config = json.loads(Path(f"evidence/counted-supplement-{kind.lower()}-publication-cohorts.json").read_bytes())
            for name in names:
                publication = publications[name] = source_publication(args.data, config[name], kind, offline=args.offline)
                for (group, _), row in sorted(selected.items()):
                    if group != name:
                        continue
                    revision = row["revision"]
                    source, locator, checksum = db.execute(
                        "SELECT source,locator,sha256 FROM revision WHERE id=?", (revision,)).fetchone()
                    if source not in {"bulk", "api"} or not re.fullmatch(r"[A-Z0-9]{15}_\d{8}_[A-Z0-9]{15}", revision):
                        raise ValueError(f"Unsupported original XML source: {revision}")
                    raw = bulk.read(locator) if source == "bulk" else (args.data / "api" / "text" / f"{revision}.xml").read_bytes()
                    if sha256(raw).hexdigest() != checksum or checksum != row["source_sha256"]:
                        raise ValueError(f"Revision digest differs from the source and receipt: {revision}")
                    evidence = observe(raw, row, publication, kind)
                    law, edition = revision.split("_", 1)
                    results.append({**evidence, "xml_source": {"source": source, "locator": locator, "sha256": checksum,
                                                               "url": f"https://laws.e-gov.go.jp/law/{law}/{edition}"}})
    report = {"asof": census["asof"], "bulk_sha256": census["bulk_sha256"], "receipt_sha256": census["output_receipt_sha256"],
              "publications": publications, "observations": results, "counts": dict(Counter(row["comparison"] for row in results)),
              "selection": "Lexically earliest revision, path and span in each observed XML status of seven prespecified amendment cohorts.",
              "limitations": ["This is a targeted cross-check and does not estimate population error rates.",
                              "Prose comparisons cover only the direct introductory sentences.",
                              "Printed predecessor numbers, displayed positions, and the legal effect of the provisions are separate claims. Legal applicability is unverified."]}
    if args.compare:
        validate_other_receipts(report, [args.data / f"counted-supplement-{kind.lower()}-publication.jsonl" for kind in KINDS])
    output = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != output:
            raise ValueError("Independent window check differs from the retained result")
    else:
        write_atomic(args.report, output)
    print(len(results), "independent windows", report["counts"], flush=True)


if __name__ == "__main__":
    main()
