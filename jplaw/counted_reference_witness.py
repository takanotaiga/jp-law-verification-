"""Replay two printed predecessor shortages against official XML editions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .citation_probability import SENTENCES
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import house_document
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.CountedReferenceWitnessCertificates"
FOLLOW = re.compile(rf"前({NUM})項")
PARAGRAPH = re.compile(r"/Paragraph\[([1-9]\d*)\]")
FINDINGS = (
    {
        "revision": "356AC0000000093_19860515_361AC0000000048",
        "sha256": "34d272b1eaa6d9022629f7d6580beff7da79b7c46f123d77181132973b73be1e",
        "bulk_sha256": "ed31ed3b8eb24e000058855b151755cb753e772a119eaaf148b34d427b05959d",
        "article": "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[6]/Article[1]",
        "source": "/Paragraph[2]/ParagraphSentence[1]/Sentence[1]",
        "number": "14",
    },
    {
        "revision": "405M50000400070_20260324_508M60000400018",
        "sha256": "72cf3d72faf6aa806f81ce7dfaa4b23c83c7397b2d2cc38629c83260d0b300df",
        "bulk_sha256": "6c526a195545571ec0046fce77f638a26c80d95b5bb05054d18fbd86d9820f77",
        "article": "/Law[1]/LawBody[1]/SupplProvision[1]/Chapter[7]/Article[4]",
        "source": "/Paragraph[1]/Item[4]/ItemSentence[1]/Sentence[1]",
        "number": "31",
    },
)
HOUSE_BASE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/"
HOUSE_ENACTMENTS = {
    "1981": ("09519811204093.htm", "b8955bbb49c3d4119158ced053fbddfd7340a044cb165fd0bed4e7f96bb91006"),
    "1985": ("10219850518037.htm", "233e1f2a1e932bcf07548e24e4ecf923df10549f4c7db80078c080189e7a8989"),
    "1986": ("10419860515048.htm", "3aecb61e3b26dfaf930a4b9aa092ac726aa5fe3cb26cec24f26bda8d4981aaea"),
}
RENUMBER = re.compile(
    rf"第十四条中第({NUM})項を削り、第({NUM})項を第({NUM})項とし、第({NUM})項を第({NUM})項とし、"
    rf"第({NUM})項を削り、同条第({NUM})項中「前各項」を「前三項」に改め、同項を同条第({NUM})項とする。"
)


def projection(raw, spec):
    article = spec["article"]
    source_path = article + spec["source"]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    if (nodes.get(article) != ("Article", spec["number"], 0, 0, 0)
            or nodes.get(source_path, (None,))[0] != "Sentence" or any(nodes[source_path][2:])):
        raise ValueError("The source and containing article must be active and unquoted")
    paragraphs = []
    for path, node in nodes.items():
        match = PARAGRAPH.fullmatch(path.removeprefix(article))
        if match and node[0] == "Paragraph":
            if any(node[2:]):
                raise ValueError("A deleted, hidden or quoted paragraph requires review")
            paragraphs.append({"position": int(match[1]), "number": node[1], "path": path})
    if ([p["position"] for p in paragraphs] != list(range(1, len(paragraphs) + 1))
            or [p["number"] for p in paragraphs] != [str(p["position"]) for p in paragraphs]):
        raise ValueError("This witness requires unambiguous consecutive paragraphs")
    paragraph_path = article + "/" + spec["source"].split("/", 2)[1]
    paragraph, = [row for row in paragraphs if row["path"] == paragraph_path]
    text = sentences[source_path]
    cited, = list(FOLLOW.finditer(text))
    required = int(number(cited[1]))
    preceding = [row["path"] for row in paragraphs if row["position"] < paragraph["position"]]
    if len(preceding) >= required:
        raise ValueError("The printed predecessor requirement is satisfied")
    return {"article": {"number": spec["number"], "path": article},
            "paragraphs": paragraphs, "containing_paragraph": paragraph, "preceding_local_paragraphs": preceding,
            "citation": {"text": text, "quote": cited[0], "span": list(cited.span()), "path": source_path,
                         "required_predecessors": required}}


def quoted_before(text, start):
    closing = {"「": "」", "『": "』"}
    stack = []
    for char in text[:start]:
        if char in closing:
            stack.append(closing[char])
        elif stack and char == stack[-1]:
            stack.pop()
    return bool(stack)


def discover(database, bulk_hash):
    metadata = dict(database.execute("SELECT key,value FROM run_metadata"))
    if metadata.get("index_ready") != "1" or metadata["bulk_sha256"] != bulk_hash:
        raise ValueError("Counted reference discovery requires the pinned complete index")
    statement = SENTENCES.replace("s.revision, s.path, s.text", "s.revision, s.path, s.text, s.owner, s.paragraph")
    statement = statement.replace("ORDER BY", "AND instr(s.text, '前') > 0 AND instr(s.text, '項') > 0 ORDER BY")
    counts = Counter()
    candidates = []
    for revision, path, sentence, owner, para in database.execute(statement):
        for citation in FOLLOW.finditer(sentence):
            if not re.fullmatch(r"[1-9][0-9]*", para):
                counts["unassessed-paragraph-number"] += 1
            elif int(para) > int(number(citation[1])):
                counts["enough-printed-predecessor-numbers"] += 1
            elif quoted_before(sentence, citation.start()):
                counts["inline-quotation-requires-reading-context"] += 1
            elif "/Table" in path or not owner.rsplit("/", 1)[-1].startswith(("Paragraph[", "Item[")):
                counts["table-or-other-layout-requires-context"] += 1
            else:
                counts["ordinary-local-candidate"] += 1
                candidates.append({"revision": revision, "path": path, "span": list(citation.span())})
    return {"asof": metadata["asof"], "counts": dict(counts), "candidates": candidates}


def amendment_replay(root, observation, *, offline):
    documents = {year: house_document(root, HOUSE_BASE + page, expected=checksum, offline=offline, expanded_layout=True)
                 for year, (page, checksum) in HOUSE_ENACTMENTS.items()}
    original, original_source = documents["1981"]
    amendment, amendment_source = documents["1985"]
    later, later_source = documents["1986"]

    def row(document, anchor):
        return {"anchor": anchor, "text": document.paragraphs[document.at(anchor)][1]}

    old_paragraphs = [row(original, key) for key in ("CA00075", "CA00078", "CA00079", "CA00080", "CA00081", "CA00082")]
    labels = ("第十四条　", "２　", "３　", "４　", "５　", "６　")
    if any(not part["text"].startswith(label) for part, label in zip(old_paragraphs, labels, strict=True)):
        raise ValueError("Original Article 14 paragraph boundaries differ from the review")
    original_text = old_paragraphs[2]["text"].removeprefix("３　")
    displayed_text = observation["citation"]["text"]
    if original_text != displayed_text or len(list(FOLLOW.finditer(original_text))) != 1:
        raise ValueError("The full moved paragraph differs between the original and later display")
    amend_scope = row(amendment, "CA00107")
    instruction = row(amendment, "CA00117")
    parsed = RENUMBER.fullmatch(instruction["text"])
    if (not amend_scope["text"].startswith("第十一条　")
            or "（昭和五十六年法律第九十三号）の一部を次のように改正する。" not in amend_scope["text"]
            or not parsed or not amendment.at(amend_scope["anchor"]) < amendment.at(instruction["anchor"])):
        raise ValueError("The original numbered amendment instruction differs")
    deleted_one, old, new, old_next, new_next, deleted_two, old_last, new_last = (int(number(v)) for v in parsed.groups())
    moves = [[old, new], [old_next, new_next], [old_last, new_last]]
    if [deleted_one, deleted_two] != [2, 5] or moves != [[3, 2], [4, 3], [6, 4]]:
        raise ValueError("The original deletion and renumbering instruction differs")
    commencement = row(amendment, "DA00371")
    if commencement["text"] != "１　この法律は、公布の日から施行する。":
        raise ValueError("The published general commencement provision differs")
    confirmation_scope = row(later, "DA00087")
    confirmation = row(later, "DA00088")
    if ("（昭和五十六年法律第九十三号）の一部を次のように改正する。" not in confirmation_scope["text"]
            or not confirmation["text"].startswith("別表第一及び別表第二中") or "第十四条" in confirmation["text"]):
        raise ValueError("The 1986 amendment block no longer matches the reviewed appendices-only change")
    return {"original": {"source": original_source, "paragraphs": old_paragraphs, "body_of_paragraph_3": original_text},
            "amendment": {"source": amendment_source, "scope": amend_scope, "instruction": instruction,
                          "removed_paragraphs": [deleted_one, deleted_two], "renumbered_paragraphs": moves,
                          "general_commencement": commencement},
            "following_amendment": {"source": later_source, "scope": confirmation_scope, "instruction": confirmation},
            "later_body_of_paragraph_2": displayed_text,
            "status": "verbatim-reference-retained-after-deletion-and-renumbering"}


def project(root, database, bulk_hash, *, offline):
    bulk_path = root / "bulk.zip"
    if digest(bulk_path) != bulk_hash:
        raise ValueError("The source bundle differs from the pinned baseline")
    discovery = discover(database, bulk_hash)
    rows = []
    with ZipFile(bulk_path) as bundle:
        for spec in FINDINGS:
            revision = spec["revision"]
            member = f"{revision}/{revision}.xml"
            raw = bundle.read(member)
            if sha256(raw).hexdigest() != spec["bulk_sha256"]:
                raise ValueError("The bulk source member has changed")
            observed = projection(raw, spec)
            api, record = xml_record(root, {"revision": revision, "sha256": spec["sha256"]}, offline=offline)
            if projection(api, spec) != observed:
                raise ValueError("The official API and bulk member disagree at the source article")
            rows.append({**observed, "api_source": record, "bulk_source": {"member": member, "sha256": spec["bulk_sha256"]},
                         "status": "insufficient-predecessors-in-containing-article",
                         "legal_applicability": "unverified"})
    observed_keys = {(r["api_source"]["revision"], r["citation"]["path"], tuple(r["citation"]["span"])) for r in rows}
    if observed_keys != {(r["revision"], r["path"], tuple(r["span"])) for r in discovery["candidates"]}:
        raise ValueError("The reproducible lexical screen has candidates outside the reviewed source set")
    return {"bulk_sha256": bulk_hash, "screen": discovery, "observations": rows,
            "act_93_amendment_replay": amendment_replay(root, rows[0], offline=offline),
            "assumptions": ["read the ordinary local relative phrase relative to its containing article",
                            "source events and the legal effect of any special construction remain open",
                            "these two derivative XML distributions do not replace the original promulgated text"]}


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    bindings, parts = {}, []
    for row in report["observations"]:
        binding = {"report_sha256": fingerprint, "revision": row["api_source"]["revision"],
                   "path": row["citation"]["path"], "span": row["citation"]["span"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        positions = lean_list(row["paragraphs"], lambda p: str(p["position"]))
        current = row["containing_paragraph"]["position"]
        expected = row["citation"]["required_predecessors"]
        parts.append(f"""theorem cert_{identifier} :
  decide ((({positions} : List Nat).filter (fun position => decide (position < {current}))).length < {expected}) = true := rfl
#print axioms cert_{identifier}""")
    replay = report["act_93_amendment_replay"]
    binding = {"report_sha256": fingerprint, "kind": replay["status"],
               "revision": report["observations"][0]["api_source"]["revision"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    bindings[identifier] = binding
    pairs = lean_list(replay["amendment"]["renumbered_paragraphs"], lambda pair: f"({pair[0]}, {pair[1]})")
    original = lean_string(replay["original"]["body_of_paragraph_3"])
    later = lean_string(replay["later_body_of_paragraph_2"])
    parts.append(f"""theorem cert_{identifier} :
  (3, 2) ∈ ({pairs} : List (Nat × Nat)) ∧ {original} = {later} := ⟨List.Mem.head _, rfl⟩
#print axioms cert_{identifier}""")
    return (f"namespace {NAMESPACE}\n\n" + "\n\n".join(parts) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    for name in ("baseline-metrics", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    baseline = args.baseline_metrics.read_bytes()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as database:
        report = project(args.data, database, json.loads(baseline)["bulk_sha256"], offline=args.offline)
    report["baseline_metrics_sha256"] = sha256(baseline).hexdigest()
    lean, bindings = generate(report)
    raw = json_bytes(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": sha256(Path("lean-toolchain").read_bytes()).hexdigest()})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("Counted citation observations differ from official source replay")
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(bindings), "independently replayed predecessor-shortage certificates")


if __name__ == "__main__":
    main()
