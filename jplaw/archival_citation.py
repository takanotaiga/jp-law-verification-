"""Check scoped Gazette transcriptions and their links to e-Gov citations."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .audit import independent
from .cite import ERA, NUM, Titles, citations, number
from .historical_repeal_refs import latest_law
from .ndl_history import law_number_key
from .prove import check, lean_list, lean_string
from .source import LAW_ID, digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.ArchivalCitationCertificates"
IMAGE_URL = re.compile(r"https://dl\.ndl\.go\.jp/api/iiif/([0-9]+)/R([0-9]{7})/full/full/0/default\.jpg")
YEAR = re.compile(rf"{ERA}(?:元|{NUM})年")
FORM_GLYPHS = str.maketrans("收證拂", "収証払")
TRANSITION_GLYPHS = str.maketrans("條藏廳國繼號續變關滿效從發爲拂收證", "条蔵庁国継号続変関満効従発為払収証")


def heading_number(heading):
    match = re.fullmatch(rf"第({NUM})[條条]", heading)
    if match is None:
        raise ValueError(f"Unsupported Gazette article heading: {heading}")
    return number(match[1])


def image_archive(root, key, metadata, *, offline):
    match = IMAGE_URL.fullmatch(metadata["url"])
    if (match is None or key != f"{match[1]}-{int(match[2])}"
            or not re.fullmatch(r"[0-9a-f]{64}", metadata["sha256"])):
        raise ValueError(f"Invalid Gazette image identity: {key}")
    path = root / "ndl" / "gazette" / f"{key}-{metadata['sha256']}.jpg"

    def validate(file):
        if digest(file) != metadata["sha256"]:
            raise ValueError(f"Gazette image hash mismatch: {key}")

    if path.exists():
        validate(path)
    elif offline:
        raise ValueError(f"Missing archived Gazette image: {path}")
    else:
        fetch(metadata["url"], path, validate)
    return {**metadata, "archive": str(path.relative_to(root))}


def check_regions(record, images, pid):
    if not record["text"] or not record["regions"]:
        raise ValueError("An archival excerpt requires text and image coordinates")
    for item in record["regions"]:
        key = item["image"]
        if key.split("-")[0] != pid:
            raise ValueError(f"Gazette region belongs to a different issue: {item}")
        width, height = images[key]["size"]
        x, y, w, h = item["xywh"]
        if min(x, y) < 0 or min(w, h, item["page"]) <= 0 or x + w > width or y + h > height:
            raise ValueError(f"Invalid Gazette region: {item}")


def check_transition(transcription, nodes, sentences):
    if heading_number(transcription["heading"]) != transcription["article"]:
        raise ValueError("Gazette transition heading mismatch")
    index, paragraph, sentence = transcription["xml_address"]
    path = f"/Law[1]/LawBody[1]/SupplProvision[1]/Article[{index}]"
    if nodes[path] != ("Article", transcription["article"], 0, 0, 0):
        raise ValueError(f"e-Gov transition heading mismatch: {path}")
    path += f"/Paragraph[{paragraph}]/ParagraphSentence[1]/Sentence[{sentence}]"
    actual = sentences[path]
    normalized = transcription["text"].translate(TRANSITION_GLYPHS)
    if normalized != actual:
        raise ValueError(f"Gazette and e-Gov transition texts differ at {path}: {normalized!r} != {actual!r}")
    return {"path": path, "sentence": actual}


def audit_targets(root, targets, assets, ndl_report, repeals, *, offline):
    index = {row["ndl_id"]: (entry["law_number"], row)
             for entry in ndl_report["entries"] for row in entry.get("matches", [])}
    repeals = {row["target_ndl_id"]: row for row in repeals["records"]}
    result = {}
    for identifier, record in targets.items():
        law_number, catalog = index[identifier]
        repeal = repeals[identifier]
        event = [event for event in catalog["events"] if event["relation"] == "廃止"]
        if (law_number_key(record["law_number"]) != law_number_key(law_number)
                or catalog["effect_status"] != "効力なし" or len(event) != 1
                or event[0]["related_ndl_id"] != repeal["repeal_act_ndl_id"]
                or record["repeal_act_ndl_id"] != repeal["repeal_act_ndl_id"]):
            raise ValueError(f"NDL Gazette and repeal metadata mismatch: {identifier}")
        publication, = [item["url"] for item in catalog["links"] if item["site"].endswith("『官報』")]
        match = re.fullmatch(r"https?://dl\.ndl\.go\.jp/info:ndljp/pid/([0-9]+)/([0-9]+)", publication)
        if match is None:
            raise ValueError(f"Unrecognized NDL Gazette catalog link: {publication}")
        pid, frame = match.groups()
        for article, provision in record["provisions"].items():
            if heading_number(provision["heading"]) != article or not provision["excerpts"]:
                raise ValueError(f"Invalid reviewed heading: {identifier} Article {article}")
            for excerpt in provision["excerpts"]:
                check_regions(excerpt, assets, pid)
                if any(int(region["image"].split("-")[1]) < int(frame) for region in excerpt["regions"]):
                    raise ValueError(f"Excerpt frame precedes publication start: {identifier} Article {article}")
        repeal_asset = IMAGE_URL.fullmatch(repeal["image_url"])
        repeal_key = f"{repeal_asset[1]}-{int(repeal_asset[2])}"
        if assets[repeal_key]["sha256"] != repeal["image_sha256"]:
            raise ValueError(f"Repeal image differs from prior audit: {identifier}")
        saved = {**record, "catalog_title": catalog["title"], "promulgated": catalog["promulgated"],
                 "recorded_catalog_events": catalog["events"], "publication_start_url": publication,
                 "declared_repealer_commencement": repeal["declared_commencement"]}
        xml_source = record.get("transition_xml")
        nodes, sentences = {}, {}
        if xml_source:
            if not LAW_ID.fullmatch(xml_source["law"]):
                raise ValueError(f"Invalid transition XML identity: {identifier}")
            metadata, sentences = latest_law(root, xml_source["law"], offline=offline)
            if metadata["sha256"] != xml_source["sha256"]:
                raise ValueError(f"Transition XML hash mismatch: {identifier}")
            saved["transition_xml"] = metadata
            _, nodes, _ = independent((root / metadata["archive"]).read_bytes())
        saved["transitions"] = []
        for row in record["transitions"]:
            check_regions(row, assets, repeal_asset[1])
            bound = {**row}
            if "xml_address" in row:
                bound["egov_match"] = check_transition(row, nodes, sentences)
            elif "heading" in row and heading_number(row["heading"]) != row["article"]:
                raise ValueError(f"Invalid transition heading: {identifier}")
            saved["transitions"].append(bound)
        result[identifier] = saved
    return result


def bind_law(text, cite, reviewed, law, previous):
    via, bridge = reviewed["via"], reviewed["bridge"]
    if via == "explicit":
        if bridge or cite.law != law or cite.inherited:
            raise ValueError(f"Explicit law number mismatch: {cite.quote}")
        return [cite.start, cite.end]
    if previous is None or cite.law or not cite.inherited:
        raise ValueError(f"Inherited citation has no supported antecedent: {cite.quote}")
    start = previous["span"][1]
    prior_law = previous["law_number"]
    if via == "continuation" and law == prior_law:
        expected = bridge
    elif via == "same-year":
        year = YEAR.match(law)
        prior_year = YEAR.match(prior_law)
        if not year or not prior_year or year[0] != prior_year[0]:
            raise ValueError(f"Relative year does not match antecedent: {cite.quote}")
        expected = bridge + "同年" + law[year.end():]
    else:
        raise ValueError(f"Unsupported citation antecedent: {cite.quote}")
    if text[start:cite.start] != expected:
        raise ValueError(f"Intervening citation text differs: {cite.quote}")
    return [previous["binding_span"][0], cite.end]


def audit_citations(root, source, targets, prior, *, offline):
    law = source["law"]
    if not LAW_ID.fullmatch(law):
        raise ValueError(f"Invalid source law identity: {law}")
    metadata, sentences = latest_law(root, law, offline=offline)
    if metadata != prior["current_sources"][law]:
        raise ValueError(f"Source edition differs from the archived review: {law}")
    raw = (root / metadata["archive"]).read_bytes()
    _, nodes, _ = independent(raw)
    found, explicit, consumed = [], set(), set()
    for section in source["sections"]:
        article = section["article"]
        path = f"/Law[1]/LawBody[1]/MainProvision[1]/Article[{section['position']}]"
        if article in consumed or nodes[path] != ("Article", article, 0, 0, 0):
            raise ValueError(f"Source article identity mismatch: {path}")
        consumed.add(article)
        path += "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
        text = sentences[path]
        parsed = [cite for cite in citations(text, Titles(())) if cite.article]
        if [cite.start for cite in parsed] != [row["start"] for row in section["citations"]]:
            raise ValueError(f"Citation inventory differs from the reviewed sentence: {path}")
        previous = None
        for cite, row in zip(parsed, section["citations"], strict=True):
            if cite.paragraph or cite.item or cite.supplement or cite.relative:
                raise ValueError(f"Only article-level citations are supported in this audit: {cite.quote}")
            target = targets[row["target"]]
            law_number = target["law_number"]
            binding_span = bind_law(text, cite, row, law_number, previous)
            if row["via"] == "explicit":
                explicit.add((path, cite.start, cite.end, row["target"]))
            after = row["after"]
            if not text.startswith(after, cite.end):
                raise ValueError(f"Source forms context differs from review: {path} offset {cite.end}")
            provision = target["provisions"][cite.article]
            forms = row["forms"]
            matched = [excerpt for excerpt in provision["excerpts"]
                       if all(form in excerpt["text"].translate(FORM_GLYPHS) for form in forms)]
            if not forms or not matched or any(not form or after.count(form) != 1 for form in forms):
                raise ValueError(f"Missing or ambiguous form evidence: {path} offset {cite.start}")
            previous = {"source_article": article, "source_path": path, "source_sentence": text,
                        "quote": cite.quote, "span": [cite.start, cite.end], "binding": row["via"],
                        "binding_span": binding_span, "binding_quote": text[slice(*binding_span)],
                        "source_excerpt": after, "source_excerpt_span": [cite.end, cite.end + len(after)],
                        "target_ndl_id": row["target"], "law_number": law_number,
                        "target_article": cite.article, "form_terms": forms, "gazette_excerpt": matched[0],
                        "gazette_matching_excerpt_count": len(matched)}
            found.append(previous)
    earlier = {(row["source"]["path"], *row["current_span"], row["target_ndl_id"])
               for row in prior["findings"] if row["current_span_matches"] and row["current_source_law"] == law}
    if explicit != earlier:
        raise ValueError("Explicit references differ from previous repeal audit")
    proven = {(row["target_ndl_id"], row["target_article"]) for row in found}
    reviewed = {(target, article) for target, value in targets.items() for article in value["provisions"]}
    if proven != reviewed:
        raise ValueError("The cited and transcribed provision inventories differ")
    return metadata, found


def evaluate(root, ledger, ndl_report, prior, repeals, *, offline):
    assets = {key: image_archive(root, key, metadata, offline=offline)
              for key, metadata in ledger["images"].items()}
    targets = audit_targets(root, ledger["targets"], assets, ndl_report, repeals, offline=offline)
    source, citations = audit_citations(root, ledger["source"], targets, prior, offline=offline)
    return {"source": source, "gazette_images": assets, "targets": targets, "citations": citations,
            "method": ledger["method"], "binding_counts": dict(Counter(row["binding"] for row in citations)),
            "transcribed_provisions": sum(len(row["provisions"]) for row in targets.values()),
            "transition_xml_matches": sum("egov_match" in clause for row in targets.values()
                                          for clause in row["transitions"]),
            "legal_applicability": "unverified"}


def witness(text, term):
    start = text.index(term)
    left = lean_string(text[:start])
    right = lean_string(text[start + len(term):])
    return f"⟨{left}.toList, {right}.toList, rfl⟩"


def generate(report):
    statements, bindings = [], {}
    for row in report["citations"]:
        archived = row["gazette_excerpt"]["text"]
        current, forms = row["source_excerpt"], row["form_terms"]
        identifier = sha256(json_bytes([report["source"]["revision"], row["source_path"], row["span"],
                                         row["target_ndl_id"], row["target_article"]])).hexdigest()
        arguments = f"{lean_string(current)} {lean_string(archived)} {lean_list(forms, lean_string)}"
        lines = [f"theorem cert_{identifier} : FormMatch {arguments} where",
                 "  nonempty := fun h => nomatch h", "  occurrences :="]
        normalized = archived.translate(FORM_GLYPHS)
        for term in forms:
            lines.append(f"    .cons {witness(current, term)} {witness(normalized, term)} <|")
        lines.extend(["    .nil", f"#print axioms cert_{identifier}"])
        statements.append("\n".join(lines))
        bindings[identifier] = {"source_path": row["source_path"], "span": row["span"],
                                "target_ndl_id": row["target_ndl_id"], "target_article": row["target_article"]}
    header = f"import JPVerify.ArchivalCitation\nopen JPVerify.ArchivalCitation\nnamespace {NAMESPACE}\n\n"
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("ledger", "ndl-report", "prior", "repeals", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true", help="compare artifacts byte for byte and replay Lean")
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ledger", "ndl_report", "prior", "repeals")}
    report = evaluate(args.data, *(json.loads(raw) for raw in inputs.values()), offline=args.offline)
    report["input_sha256"] = {key: sha256(raw).hexdigest() for key, raw in inputs.items()}
    source, bindings = generate(report)
    raw = json_bytes(report)
    if not bindings:
        raise ValueError("No archival citation certificates to check")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/ArchivalCitation.lean")),
                           "namespace": NAMESPACE, "certificates": len(bindings), "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != body for path, body in artifacts):
        raise ValueError("Archival citation artifacts differ from regenerated evidence")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "ArchivalCitationCertificates.lean"
        path.write_bytes(source)
        ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        for path, body in artifacts:
            write_atomic(path, body)
    print(report["binding_counts"], report["transcribed_provisions"], "provisions;",
          report["transition_xml_matches"], "transition sentences;", len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
