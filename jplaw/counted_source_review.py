"""Adjudicate local shortages against official publication layers."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .audit import independent
from .counted_reference_witness import FINDINGS as PARAGRAPH_FINDINGS, amendment_replay, projection
from .dated_enactment import xml_record
from .enactments import house_document
from .legacy_egov import captures
from .legacy_location import project as legacy_project
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.CountedSourceReviewCertificates"
STATUS = "counted-relative-insufficient-siblings"
POSTWAR = {"revision": "327AC0000000120_19520428_000000000000000",
           "sha256": "20e066dd6f98eb3fd2689ecbb24433938a48a7b9b64ecab9d0417ddaff926c1c"}
AMAMI = {"revision": "328CO0000000402_19640825_339CO0000000277",
         "sha256": "c40b859bb8fe6eb6cbf7221a7129f21e5e4baa3644e0e0a9e89d82a83cca6d5f"}
METI = [
    {"revision": "413M60000400001_20170401_429M60000400035",
     "sha256": "071d7dab9e86dd0b5becdf034fc287034f5b6123f961f8f1b0a18b58e99f2fdd"},
    {"revision": "413M60000400001_20260805_508M60000400066",
     "sha256": "6d260b2a2b0bc4ed968724f4f4a691a31573be2363460eef5ceda178f5e5f85a"},
]
AMAMI_CATALOGUE = "https://www.digital.archives.go.jp/api/iiif/676829/manifest.json"
HOUSE_1952 = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/01319520428120.htm"
HOUSE_1952_SHA256 = "d3e2be12f7115e9a0ed110c76cf2a46bd6507c55d03589b31cfd8b6b13279846"
METI_WINDOW = {"from": "20150601", "through": "20161231", "captures": [
    {"timestamp": "20150630013547", "sha256": "a4816ce5610bc56656cb0333f159b6bd3d916b65cd392c0671cf68915d65ecb9"},
    {"timestamp": "20161222002130", "sha256": "771c5c226972fe260a58457791dbced25a4b12813ec67655611470c2bdb91ba5"},
]}
METI_AUTHORITY = {"title": "経済産業省組織規則", "announcement": "平成13年1月6日経済産業省令第1号",
                  "promulgated": "2001-01-06"}
MAIN_ARTICLE = re.compile(r"/Law\[1\]/LawBody\[1\]/MainProvision\[1\]/Article\[(\d+)\]")
FIRST_PARAGRAPH = "/Law[1]/LawBody[1]/MainProvision[1]/Article[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
METI_SOURCE_PATH = ("/Law[1]/LawBody[1]/MainProvision[1]/Chapter[2]/Section[2]/Subsection[1]/Division[1]/"
                    "Article[10]/Paragraph[1]/Item[5]/ItemSentence[1]/Sentence[1]")
SUBSIDIES = PARAGRAPH_FINDINGS[0]
WITNESS_REPORT = Path("evidence/counted-reference-witnesses.json")
WITNESS_CERTIFICATES = Path("evidence/counted-reference-witness-certificates.json")


def citation_source(root, spec, ref, *, offline):
    raw, source = xml_record(root, spec, offline=offline)
    _, nodes, sentences = independent(raw)
    text = sentences[ref["path"]]
    start, end = ref["span"]
    if text[start:end] != ref["quote"]:
        raise ValueError("The independently retrieved XML does not repeat the same source span")
    return raw, source, nodes, text


def direct_articles(nodes):
    return [{"path": path, "number": int(node[1])} for path, node in nodes.items()
            if node[0] == "Article" and not any(node[2:]) and MAIN_ARTICLE.fullmatch(path)]


def postwar(root, ref, *, offline):
    _, api, nodes, text = citation_source(root, POSTWAR, ref, offline=offline)
    original, house = house_document(root, HOUSE_1952, offline=offline, expected=HOUSE_1952_SHA256,
                                     expanded_layout=True)
    anchors = ("CA00003", "CA00006", "CA00028", "CA00033")
    rows = [{"anchor": anchor, "text": original.paragraphs[original.at(anchor)][1]} for anchor in anchors]
    direct = [row["text"] for row in rows]
    if (not direct[0].startswith("第一条　引揚援護庁設置令") or not direct[1].startswith("第二条　死産の届出に関する規程")
            or direct[2] != "第三条　" + text or not direct[3].startswith("第四条　")
            or [row["number"] for row in direct_articles(nodes)] != [3, 4]):
        raise ValueError("The original and consolidated 1952 main provisions differ from the reviewed disposition")
    return {"reference": ref, "xml_source": api, "house_source": house, "house_articles": rows,
            "house_article_3_body": direct[2].removeprefix("第三条　"), "xml_article_3_body": text,
            "consolidated_articles": direct_articles(nodes), "original_target_numbers": [1, 2],
            "status": "source-projection-omits-original-amending-provisions", "legal_applicability": "unverified"}


def amami(root, ref, *, offline):
    _, api, nodes, text = citation_source(root, AMAMI, ref, offline=offline)
    if [row["number"] for row in direct_articles(nodes)] != [5, 6]:
        raise ValueError("The Amami consolidated main-provision boundary has changed")
    path = root / "counted-reference-review" / "amami-676829.json"
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(AMAMI_CATALOGUE, path, lambda p: json.loads(p.read_bytes()))
    manifest = path.read_bytes()
    body = json.loads(manifest)
    pages = body["sequences"][0]["canvases"]
    if "昭和二十八年・政令第四〇二号" not in body["label"] or len(pages) != 7:
        raise ValueError("The Archives catalogue no longer identifies the reviewed document")
    return {"reference": ref, "xml_source": api, "source_text": text, "consolidated_articles": direct_articles(nodes),
            "catalogue_record": {"url": AMAMI_CATALOGUE, "sha256": sha256(manifest).hexdigest(),
                                 "archive": path.relative_to(root).as_posix(), "title": body["label"], "pages": len(pages)},
            "status": "original-text-required-for-omitted-prefix", "legal_applicability": "unverified"}


def meti(root, ref, *, offline):
    raw, latest, _, text = citation_source(root, METI[1], ref, offline=offline)
    earliest, earliest_source = xml_record(root, METI[0], offline=offline)
    captures_by_date = []
    for raw_html, capture in captures(root, "/htmldata/H13/H13F15001000001.html", METI_WINDOW, offline=offline):
        visible = legacy_project(raw_html, METI_AUTHORITY, ["314", "", ""], inline_subitems=True)
        units = archive_article(visible, "314")
        general_affairs = legacy_project(raw_html, METI_AUTHORITY, ["307", "", ""], inline_subitems=True)
        captures_by_date.append({"source": capture, "printed_latest_amendment": visible["latest_amendment"],
                                 "units": units, "other_article_307": archive_article(general_affairs, "307")})

    def article_shape(rows):
        return [(part["address"], part["text"]) for part in rows]

    before, after = (view["units"] for view in captures_by_date)
    before_addresses = [["1"], *[["1", str(index)] for index in range(1, 7)]]
    after_addresses = before_addresses[:-1]
    if ([r["address"] for r in before] != before_addresses or [r["address"] for r in after] != after_addresses
            or [r["text"] for i, r in enumerate(before) if i != 3] != [r["text"] for r in after]
            or not text.startswith("前五号に掲げる事務のほか") or after[-1]["text"] != text
            or article_shape(after) != article_shape(xml_article(earliest, "314"))
            or article_shape(after) != article_shape(xml_article(raw, "314"))):
        raise ValueError("The observed removal and retained wording do not replay across METI editions")
    removed = before[3]
    previous_general, later_general = (view["other_article_307"] for view in captures_by_date)
    displayed_item, = [unit for unit in later_general if unit["address"] == ["1", "15"]]
    latest_item, = [unit for unit in xml_article(raw, "307") if unit["address"] == ["1", "15"]]
    if (any(unit["text"] == removed["text"] for unit in previous_general)
            or displayed_item["text"] != removed["text"] or latest_item["text"] != removed["text"]):
        raise ValueError("The removed Item 3 must be absent from the earlier Article 307 and appear in its later Item 15")
    return {"reference": ref, "historical_displays": captures_by_date, "earliest_xml_source": earliest_source,
            "latest_xml_source": latest, "removed_item": removed, "old_reference_item": before[-1],
            "new_reference_item": after[-1], "old_predecessor_items": [1, 2, 3, 4, 5],
            "new_predecessor_items": [1, 2, 3, 4], "required_predecessors": 5,
            "identical_text_in_article_307_item_15": {"later_display": displayed_item, "latest_xml": latest_item},
            "status": "displayed-item-removal-retains-previous-five-reference",
            "legal_applicability": "unverified"}


def subsidies(root, ref, *, offline):
    raw, api = xml_record(root, SUBSIDIES, offline=offline)
    observed = projection(raw, SUBSIDIES)
    citation = observed["citation"]
    if any(ref[key] != citation[key] for key in ("path", "span", "quote")):
        raise ValueError("The independently projected subsidy reference differs from the indexed span")
    replay = amendment_replay(root, observed, offline=offline)
    prior_bytes, manifest_bytes = WITNESS_REPORT.read_bytes(), WITNESS_CERTIFICATES.read_bytes()
    prior, manifest = json.loads(prior_bytes), json.loads(manifest_bytes)
    prior_hash = sha256(prior_bytes).hexdigest()
    if (manifest["report_sha256"] != prior_hash or prior["act_93_amendment_replay"] != replay
            or any(prior["observations"][0][key] != value for key, value in observed.items())):
        raise ValueError("The reproduced amendment differs from the retained witness")
    certificates = {key: binding for key, binding in manifest["bindings"].items()
                    if binding["revision"] == ref["revision"]}
    if (len(certificates) != 2 or any(binding["report_sha256"] != prior_hash for binding in certificates.values())
            or sum(binding.get("path") == ref["path"] and binding.get("span") == ref["span"]
                   for binding in certificates.values()) != 1
            or sum(binding.get("kind") == replay["status"] for binding in certificates.values()) != 1):
        raise ValueError("The retained certificates do not bind both the shortage and the amendment")
    return {"reference": ref, "xml_source": api, "status": replay["status"], "legal_applicability": "unverified",
            "preceding_local_paragraphs": observed["preceding_local_paragraphs"],
            "prior_witness": {"path": WITNESS_REPORT.as_posix(), "sha256": prior_hash,
                              "manifest": WITNESS_CERTIFICATES.as_posix(),
                              "manifest_sha256": sha256(manifest_bytes).hexdigest(),
                              "certificates": sorted(certificates)}}


def review(root, index, *, offline):
    rows = index["shortage_candidates"]
    keys = {(row["revision"], row["path"], tuple(row["span"])) for row in rows}
    if len(keys) != len(rows) or len(rows) != index["status_counts"].get(STATUS, 0):
        raise ValueError("The detailed shortage queue must cover each indexed candidate once")
    reviewers = {
        (POSTWAR["revision"], FIRST_PARAGRAPH, "前二条"): ("postwar", postwar),
        (AMAMI["revision"], FIRST_PARAGRAPH, "前四条"): ("amami", amami),
        (METI[1]["revision"], METI_SOURCE_PATH, "前五号"): ("meti", meti),
        (SUBSIDIES["revision"], SUBSIDIES["article"] + SUBSIDIES["source"], "前二項"): ("subsidies", subsidies),
    }
    reviewed, pending = {}, []
    for ref in rows:
        case = reviewers.get((ref["revision"], ref["path"], ref["quote"]))
        if case is None or case[0] in reviewed:
            pending.append(ref)
        else:
            name, inspect = case
            reviewed[name] = inspect(root, ref, offline=offline)
    if len(reviewed) != len(reviewers):
        raise ValueError("An established source disposition is missing from the shortage queue")
    return {
        **reviewed, "unreviewed_shortages": pending,
        "limitations": ["the 1952 original establishes the missing amending articles",
                        "the original Amami pages and the METI amending ordinance itself require review",
                        "the comparison encodes visible text and item positions, without deciding legal interpretation"]}


def generate(report):
    postwar, meti = report["postwar"], report["meti"]
    original = lean_list(postwar["original_target_numbers"], str)
    current = lean_list([part["number"] for part in postwar["consolidated_articles"]], str)
    law_text = lean_string(postwar["house_article_3_body"])
    xml_text = lean_string(postwar["xml_article_3_body"])
    old = lean_list(meti["old_predecessor_items"], str)
    new = lean_list(meti["new_predecessor_items"], str)
    old_text = lean_string(meti["old_reference_item"]["text"])
    new_text = lean_string(meti["new_reference_item"]["text"])
    required = meti["required_predecessors"]
    removed = lean_string(meti["removed_item"]["text"])
    transferred = lean_string(meti["identical_text_in_article_307_item_15"]["latest_xml"]["text"])
    statements = {
        "original-1952-amending-articles-absent-in-xml":
            (f"{law_text} = {xml_text} ∧ "
             f"({original} : List Nat).all (fun article => !({current} : List Nat).contains article) = true",
             "⟨rfl, rfl⟩"),
        "meti-retained-reference-has-fewer-preceding-items":
            (f"{old_text} = {new_text} ∧ "
             f"({old} : List Nat).length = {required} ∧ decide (({new} : List Nat).length < {required}) = true",
             "⟨rfl, rfl, rfl⟩"),
        "meti-removed-item-text-occurs-in-article-307": (f"{removed} = {transferred}", "rfl"),
    }
    fingerprint = sha256(json_bytes(report)).hexdigest()
    bindings, declarations = {}, []
    for kind, (proposition, proof) in statements.items():
        binding = {"kind": kind, "report_sha256": fingerprint}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\n\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("index-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    index = args.index_report.read_bytes()
    report = review(args.data, json.loads(index), offline=args.offline)
    report["index_report_sha256"] = sha256(index).hexdigest()
    lean, bindings = generate(report)
    raw = json_bytes(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": sha256(Path("lean-toolchain").read_bytes()).hexdigest()})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Publication-layer review differs from retained evidence")
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(bindings), "source-review certificates;",
          len(report["subsidies"]["prior_witness"]["certificates"]), "linked prior certificates;",
          len(report["unreviewed_shortages"]), "unreviewed shortages")


if __name__ == "__main__":
    main()
