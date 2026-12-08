"""Replay the reviewed Postal Correspondence Act article from enacted texts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .audit import independent
from .cite import NUM, number
from .enactments import cohort, house_document
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .ndl_history import announcement_date
from .prove import check, lean_list, lean_string
from .source import API, REVISION, api_law, digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.EnactmentReplayCertificates"
ARTICLE = rf"第({NUM})条"
PARAGRAPH = rf"第({NUM})項"
ITEM = rf"第({NUM})号"
REPLACEMENT = r"中「([^」]+)」を「([^」]+)」に改め"
TWO_SCOPES = re.compile(fr"{ARTICLE}{PARAGRAPH}及び{ARTICLE}{REPLACEMENT}る。")
TWO_ITEMS = re.compile(fr"{ARTICLE}{PARAGRAPH}{ITEM}{REPLACEMENT}、同項{ITEM}{REPLACEMENT}る。")
PRINTED_ITEM = re.compile(rf"^({NUM})　(.+)$")


def revision_day(revision):
    if not REVISION.fullmatch(revision):
        raise ValueError(f"Invalid revision identity: {revision}")
    day = revision.split("_")[1]
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def load_document(root, config, *, offline):
    doc, metadata = house_document(root, config["url"], expected=config["sha256"], offline=offline)
    if doc.title.strip() != config["title"]:
        raise ValueError(f"House title differs from reviewed publication: {metadata['url']}")
    return doc, metadata


def parse_printed_article(section, article):
    units = {}
    paragraph, item = 0, 0
    for anchor, line in section:
        heading = re.fullmatch(fr"{ARTICLE}　(.+)", line)
        unit = PRINTED_ITEM.fullmatch(line)
        if heading and paragraph == 0 and number(heading[1]) == str(article):
            paragraph, text = 1, heading[2]
        elif unit:
            marker, text = unit.groups()
            if all(char in "０１２３４５６７８９0123456789" for char in marker):
                paragraph, item = int(number(marker)), 0
                if paragraph != max(key[1] for key in units) + 1:
                    raise ValueError(f"Discontinuous printed paragraph: {anchor}")
            else:
                printed = int(number(marker))
                if printed != item + 1:
                    raise ValueError(f"Discontinuous printed item: {anchor}")
                item = printed
        else:
            raise ValueError(f"Unsupported printed paragraph: {anchor}: {line}")
        key = (article, paragraph, item)
        if not anchor or key in units:
            raise ValueError(f"Ambiguous printed address: {key}")
        units[key] = {"anchor": anchor, "source": line, "text": text}
    return units


def substitutions(text):
    match = TWO_SCOPES.fullmatch(text)
    if match:
        article, para, other, old, new = match.groups()
        return [((int(number(article)), int(number(para)), 0), old, new),
                ((int(number(other)), 0, 0), old, new)]
    match = TWO_ITEMS.fullmatch(text)
    if match:
        article, para, first, old, new, second, old_second, new_second = match.groups()
        shared = int(number(article)), int(number(para))
        return [((*shared, int(number(first))), old, new),
                ((*shared, int(number(second))), old_second, new_second)]
    raise ValueError(f"Unsupported amendment instruction: {text}")


def compare_xml(root, config, article):
    revision = config["revision"]
    body = read_history_body(root, revision)
    if body is None:
        raise ValueError(f"Missing independent comparison XML: {revision}")
    _, raw = body
    api_law(raw, revision)
    if sha256(raw).hexdigest() != config["sha256"]:
        raise ValueError(f"Comparison XML hash mismatch: {revision}")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    article_path = config["path"]
    if nodes[article_path] != ("Article", str(article), 0, 0, 0):
        raise ValueError("Comparison article address differs")
    output = {}
    for path, sentence in sentences.items():
        if not path.startswith(article_path + "/"):
            continue
        tail = path[len(article_path):]
        match = re.fullmatch(r"/Paragraph\[(\d+)\](/Item\[(\d+)\])?/(?:Item|Paragraph)Sentence\[1\]/Sentence\[1\]",
                             tail)
        if match is None or any(nodes[path][2:]):
            raise ValueError(f"Unsupported comparison unit: {path}")
        paragraph, item_path, item = match.groups()
        base = f"{article_path}/Paragraph[{paragraph}]"
        if nodes[base][:2] != ("Paragraph", paragraph) or (item and nodes[base + item_path][:2] != ("Item", item)):
            raise ValueError(f"Comparison unit numbering differs: {path}")
        output[(article, int(paragraph), int(item or 0))] = {"path": path, "text": sentence}
    return output


def manifests(root, config, catalog, *, offline):
    records = {}
    groups = {}
    compare_date = revision_day(config["comparison"]["revision"])
    events = [event for event in catalog["events"]
              if event["promulgated"] is None or event["promulgated"] <= compare_date]
    if ({event["related_ndl_id"] for event in events} != config["amendments"].keys()
            or len(events) != len(config["amendments"])
            or any(not event["promulgated"] or event["relation"] != "改正" for event in events)):
        raise ValueError("Comparison timeline differs from the NDL amendment inventory")
    for event in sorted(events, key=lambda row: row["promulgated"]):
        identity = event["related_ndl_id"]
        review = config["amendments"][identity]
        doc, provenance = load_document(root, review, offline=offline)
        block = doc.section(review["start"], review["stop"])
        if not re.fullmatch(fr"{ARTICLE}　{re.escape(catalog['title'])}（{config['law_number']}）の一部を次のように改正する。",
                            block[0][1]):
            raise ValueError(f"Amendment target differs from the catalog: {identity}")
        article = config["article"]
        patches = [patch for anchor in review["patch"] for patch in substitutions(doc.paragraphs[doc.at(anchor)][1])]
        if not set(review["patch"]).issubset(anchor for anchor, _ in block[1:]):
            raise ValueError(f"Amendment instruction outside its reviewed block: {identity}")
        if not review.get("reviewed_scope") and set(review["patch"]) != {anchor for anchor, _ in block[1:]}:
            raise ValueError(f"Unreviewed clauses in amendment block: {identity}")
        group = {"event": event, "publication": provenance, "block": block,
                 "commencement": doc.paragraphs[doc.at(review["commencement_anchor"])],
                 "reviewed_scope": review.get("reviewed_scope"), "recorded_date": review.get("recorded_date")}
        if review.get("rebase"):
            start, next_line = review["rebase"], review["rebase_stop"]
            group["amends_prior_amendment"] = (doc.paragraphs[doc.at(start)], doc.paragraphs[doc.at(next_line)])
        records[identity] = group
        groups[identity] = [row for row in patches if row[0][0] == article]
        group["other_scoped_substitutions"] = [row for row in patches if row[0][0] != article]
    return compare_date, records, groups


def replay(units, scopes):
    current = {address: row["text"] for address, row in units.items()}
    edits = []
    for identity, patches in scopes.items():
        for address, old, new in patches:
            if address not in current:
                raise ValueError(f"Substitution address is outside the reconstructed units: {address}")
            text = current[address]
            if text.count(old) != 1:
                raise ValueError(f"Substitution target must occur once at {address}: {old}")
            before, after = text.split(old)
            current[address] = before + new + after
            edits.append({"address": list(address), "before": before, "old": old, "new": new, "after": after,
                          "amendment": identity})
    return current, edits


def audit(root, config, ndl_report, *, offline):
    cases = [(catalog, ref) for law, catalog, ref in cohort(ndl_report) if law == config["law"]]
    if not cases or any(catalog["ndl_id"] != config["ndl_id"] or catalog != cases[0][0] for catalog, _ in cases):
        raise ValueError("No consistent NDL bindings for the reviewed law")
    catalog = cases[0][0]
    refs = [ref for _, ref in cases]
    if any(revision_day(ref["revision"]) != ref["asof"] for ref in refs):
        raise ValueError("Citation date differs from the source revision")
    if config["comparison"]["revision"].split("_", 1)[0] != config["law"]:
        raise ValueError("Comparison revision belongs to a different law")
    verify_source_spans(root, refs, explicit_addresses=True)
    doc, original = load_document(root, config["original"], offline=offline)
    anchor = config["original"]["commencement_anchor"]
    commencement = doc.paragraphs[doc.at(anchor)][1]
    match = re.match(r"第一条　この法律は、(.+?日)から施行する。", commencement)
    if match is None or announcement_date(match[1]) != config["commencement"]:
        raise ValueError("Original commencement date differs from the reviewed date")
    section = doc.section(config["original"]["start"], config["original"]["stop"])
    article = config["article"]
    units = parse_printed_article(section, article)
    comparison_date, records, groups = manifests(root, config, catalog, offline=offline)
    privatization, source = load_document(root, config["privatization"], offline=offline)
    privatization_clause = privatization.paragraphs[privatization.at(config["privatization"]["commencement_anchor"])]
    match = re.match(r"第一条　この法律は、(.+?日)から施行する。", privatization_clause[1])
    dated = [row for row in records.values() if row["recorded_date"]]
    if (match is None or len(dated) != 1 or announcement_date(match[1]) != dated[0]["recorded_date"]
            or not dated[0]["commencement"][1].startswith("第一条　この法律は、郵政民営化法の施行の日から施行する。")):
        raise ValueError("The Article 2 amendment commencement chain differs")
    # Shape-changing edits in the reviewed blocks are outside Article 2.
    # An undated edit within the article must have been promulgated after every query.
    latest = max(ref["asof"] for ref in refs)
    if any(patches and records[key]["recorded_date"] is None and records[key]["event"]["promulgated"] <= latest
           for key, patches in groups.items()):
        raise ValueError("Unknown effective date for an Article 2 edit through a citation date")
    expected = compare_xml(root, config["comparison"], article)
    later, later_edits = replay(units, groups)
    if later != {address: row["text"] for address, row in expected.items()}:
        raise ValueError("Reconstructed article differs from the independent e-Gov XML edition")
    results = []
    for ref in refs:
        if not config["commencement"] <= ref["asof"] < comparison_date:
            raise ValueError(f"Citation date outside reviewed interval: {ref['asof']}")
        address = tuple(int(value or 0) for value in ref["address"])
        through_query = {key: patches for key, patches in groups.items()
                         if records[key]["recorded_date"] and records[key]["recorded_date"] <= ref["asof"]}
        recovered, edits = replay(units, through_query)
        results.append({"citation": ref, "address": list(address), "text": recovered[address],
                        "query_edits": edits, "original": units[address], "comparison": expected[address],
                        "status": "article-slice-reconstructed-from-reviewed-enactments"})
    controls = [{"address": list(address), "original": units[address], "comparison": expected[address],
                 "changed": units[address]["text"] != later[address]} for address in sorted(units)]
    return {"law": config["law"], "commencement": config["commencement"], "original_publication": original,
            "original_commencement_clause": [anchor, commencement],
            "comparison": {**config["comparison"], "date": comparison_date,
                           "url": f"{API}/law_data/{config['comparison']['revision']}?response_format=xml"},
            "privatization": {**source, "commencement_clause": privatization_clause},
            "amendments": records, "comparison_edits": later_edits, "comparison_units": controls, "results": results,
            "legal_applicability": "unverified"}


def generate(report):
    def day(iso):
        return iso.replace("-", "")

    def edit(row):
        return "⟨" + ", ".join([lean_list(row["address"], str),
                                 *(lean_string(row[key]) for key in ("before", "old", "new", "after"))]) + "⟩"

    after = lean_list(report["comparison_edits"], edit)
    statements = [f"private def compared : List Edit := {after}"]
    bindings = {}
    for row in report["results"]:
        citation = row["citation"]
        identifier = sha256(json_bytes([citation["revision"], citation["path"], citation["span"]])).hexdigest()
        args = " ".join([day(report["commencement"]), day(citation["asof"]), day(report["comparison"]["date"]),
                         lean_list(row["address"], str), lean_string(row["original"]["text"]), lean_string(row["text"]),
                         lean_string(row["comparison"]["text"]), lean_list(row["query_edits"], edit), "compared"])
        statements.append(f"theorem cert_{identifier} : VerifiedSlice {args} :=\n"
                          f"  ⟨by decide, by decide, rfl, rfl⟩\n#print axioms cert_{identifier}")
        bindings[identifier] = {"revision": citation["revision"], "path": citation["path"], "span": citation["span"],
                                "target_address": row["address"], "comparison_path": row["comparison"]["path"]}
    for row in report["comparison_units"]:
        if row["changed"]:
            address = lean_list(row["address"], str)
            identifier = sha256(json_bytes([report["comparison"]["revision"], row["address"]])).hexdigest()
            statements.append(f"theorem cert_{identifier} : replay {address} {lean_string(row['original']['text'])} "
                              f"compared = some {lean_string(row['comparison']['text'])}.toList := rfl\n"
                              f"#print axioms cert_{identifier}")
            bindings[identifier] = {"target_address": row["address"], "comparison_path": row["comparison"]["path"],
                                    "kind": "changed-comparison-unit"}
    header = f"import JPVerify.EnactmentReplay\nopen JPVerify.EnactmentReplay\nnamespace {NAMESPACE}\n\n"
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    review = args.review.read_bytes()
    ndl = args.ndl_report.read_bytes()
    report = audit(args.data, json.loads(review), json.loads(ndl), offline=args.offline)
    report["review_sha256"] = sha256(review).hexdigest()
    report["ndl_report_sha256"] = sha256(ndl).hexdigest()
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(lean).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/EnactmentReplay.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != data for path, data in artifacts):
        raise ValueError("Enactment replay artifacts differ")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "EnactmentReplayCertificates.lean"
        path.write_bytes(lean)
        ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        for path, data in artifacts:
            write_atomic(path, data)
    print(len(report["results"]), "citation texts,", len(report["comparison_units"]),
          "XML comparisons,", len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
