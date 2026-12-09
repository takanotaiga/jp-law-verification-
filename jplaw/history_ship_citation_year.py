"""Audit the inconsistent ordinance number in Ship Structure Regulations Article 41."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .asof_probe import read_asof_body
from .dated_enactment import xml_record
from .history_cessation import catalog
from .history_lookup import date_candidates
from .ndl_history import get_json, law_number_key, linked_egov_ids, lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


SOURCE = "410M50000800016"
TARGET = "340M50000800036"
LITERAL = "338M50000800036"
SOURCE_TITLE = "船舶構造規則"
TARGET_TITLE = "船舶救命設備規則"
PRINTED = "昭和三十八年運輸省令第三十六号"
OFFICIAL = "昭和四十年運輸省令第三十六号"
TERM = "限定近海船"
ADDRESS = "第一条の二第七項"
QUOTE = PRINTED + "）" + ADDRESS
BASELINE = "9b525d460e35e44ab8efd6797540ef2a1b2d0e0e192d413f4c7a81f3e503bf14"
SPAN = (93, 117)
PATH = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[4]/Section[3]/Article[4]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
BASELINE_DATES = {"2019-12-16", "2023-01-01"}
SOURCES = (
    ("20140701_426M60000800062", "2a39ddd72d037a88b686f56f400133285366cf011a5bdd5d3d81e83d8fe7f4ee"),
    ("20191216_501M60000800047", "29258ef1a2ad44d6ec65705be671641c4d3121e5d01f3999ec7c53d7109decd7"),
    ("20230101_504M60000800041", "6ac8d0b794ebdc61e4b93b980fd30c9ac43857b6d8882f17a8554dacb63fca57"),
    ("20251224_507M60000800121", "a055363155c7102d480ab790140e7abe01a7ca40e900df878dc577f3ff6ce5fe"),
)
TARGET_DATES = {
    "2019-12-16": ("20170101_428M60000800084", "196ea6010fe20af472aa1f7f5865e27a8d44dd3656cd113eb4a865cf8d9e149c"),
    "2023-01-01": ("20170101_428M60000800084", "196ea6010fe20af472aa1f7f5865e27a8d44dd3656cd113eb4a865cf8d9e149c"),
    "2025-12-24": ("20241030_506M60000800094", "262f023358112a40df386f3fcb3d49161453ed7262687497656efb9570dcd8db"),
}
NAMESPACE = "JPVerify.ShipCitationYear"


def numbered_provision(raw, article, paragraph):
    result, = [row for row in xml_article(raw, article) if row["address"] == [paragraph]]
    return result


def cited_phrase(number):
    return f"{TARGET_TITLE}（{number}）{ADDRESS}の{TERM}をいう。"


def mismatch(source, target, comparator, canonical_number):
    left, right = SPAN
    if (source[left:right] != QUOTE or source.count(cited_phrase(PRINTED)) != 1
            or f"{TERM}（{cited_phrase(PRINTED)}次条において同じ。）" not in source
            or "告示で定める措置を講ずることにより" not in source
            or not target.startswith(f"この省令において「{TERM}」とは、")
            or not target.endswith("本邦の周辺の区域のみを航行するものをいう。")
            or comparator != f"この省令において「{TERM}」とは、{cited_phrase(canonical_number)}"
            or canonical_number != OFFICIAL):
        raise ValueError("The title, officially numbered target, defined term or source span differs")
    return {"printed": PRINTED, "official": canonical_number, "same_title": TARGET_TITLE,
            "term": TERM, "address": ["1_2", "7", ""], "changed_component": "promulgation-year",
            "candidate_quote": cited_phrase(canonical_number), "classification": "printed-law-number-mismatch"}


def histories(root, *, offline):
    expected = {
        SOURCE: "29e504c0f880ca8878eab9b5112975bdda94dd3461879aa19a2f0ad7e1344c40",
        TARGET: "e38f79d1cc7fa5fcc451bb5c11eb511f4769069b3986c1315cc4cd41f970c56e",
    }
    result = {}
    for law, pinned in expected.items():
        path = root / "api" / "history" / f"{law}.json"
        url = f"{API}/law_revisions/{law}?response_format=json"
        if not path.exists() and not offline:
            fetch(url, path)
        rows, observed = catalog(root, law)
        if observed != pinned:
            raise ValueError("The captured law's edition inventory differs")
        result[law] = (rows, {"url": url, "sha256": observed})
    return result


def ndl_identity(root, *, offline):
    query, title_source = get_json(root, "search/detail", {"fw": TARGET_TITLE, "fwc": "0"}, offline=offline)
    if title_source["sha256"] != "763748e21f39d8b5581322db6d5063e8e239c048daefa09fe7eb096acaff468a":
        raise ValueError("NDL title-search response differs")
    title_hit, = [row for row in query["data"] if row["subject"] == TARGET_TITLE]
    amendment, = [row for row in query["data"] if row["subject"] != TARGET_TITLE]
    correct = lookup(root, law_number_key(OFFICIAL), offline=offline)
    match, = correct["matches"]
    if (query["count"] != 2 or match["ndl_id"] != title_hit["law_id"] or match["ndl_id"] != "0000056592"
            or match["promulgated"] != "1965-05-19" or match["title"] != TARGET_TITLE
            or linked_egov_ids(match) != {TARGET} or amendment["type"] != "改正法令"
            or match["sources"]["detail"]["sha256"] != "cf6288b85cc0a60d17aa99d42f1c11fffe94c31caebd2c77ab35ce8ff2938582"):
        raise ValueError("Independent NDL title and correct-number matches disagree")
    wrong = []
    for label in (law_number_key(PRINTED), PRINTED):
        rows, source = get_json(root, "search/detail", {"fw": label, "fwc": "0"}, offline=offline)
        if rows["count"] != 0 or rows["data"] or source["sha256"] != "af1b386b93699b1f0d994a7fd8cf109b758552c5d3a54a73b93b784cc3288851":
            raise ValueError("The literal number query now has a different result")
        wrong.append({"query": label, "response": source, "count": 0})
    return {"title_query": title_source, "exact_title_hit": title_hit, "other_hit": amendment,
            "number_query": correct["search"], "number_match": {k: match[k] for k in
             ("title", "ndl_id", "announcement", "promulgated", "links", "sources")}, "literal_number_queries": wrong}


def literal_lookup(root, *, offline):
    url = f"{API}/law_revisions/{LITERAL}?response_format=json"
    path = root / "api" / "history" / f"{LITERAL}.ship-citation-rejected.json"
    if path.exists():
        raw = path.read_bytes()
    elif offline:
        raise ValueError("The literal number's HTTP rejection has not been archived")
    else:
        try:
            with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=30):
                raise ValueError("The literal number query did not return the archived HTTP rejection")
        except HTTPError as failure:
            with failure:
                if failure.code != 404:
                    raise
                raw = failure.read()
    if json.loads(raw) != {"code": "404001", "message": "取得結果が０件です。"}:
        raise ValueError("Unexpected response to the literal e-Gov identity")
    if not path.exists():
        write_atomic(path, raw)
    return {"id": LITERAL, "url": url, "status": 404, "response": json.loads(raw),
            "sha256": sha256(raw).hexdigest(), "archive": path.relative_to(root).as_posix()}


def source_bodies(root, catalogues, *, offline):
    source_catalogue = catalogues[SOURCE][0]
    expected = {f"{SOURCE}_{label}" for label, _ in SOURCES}
    if {row["law_revision_id"] for row in source_catalogue} != expected:
        raise ValueError("The observations do not cover all revisions of the pinned source catalogue")
    editions = []
    for label, checksum in SOURCES:
        version = f"{SOURCE}_{label}"
        raw, provenance = xml_record(root, {"revision": version, "sha256": checksum}, offline=offline)
        node = numbered_provision(raw, "41", "1")
        next_article = xml_article(raw, "42")
        fallback = f"（{TERM}及び沿海区域又は平水区域を航行区域とする船舶にあっては、告示で定める措置を講ずることにより）"
        selections = date_candidates(source_catalogue, date.fromisoformat(provenance["date"]))
        if (api_law(raw, version).findtext("LawBody/LawTitle") != SOURCE_TITLE or node["sentences"] != [PATH]
                or node["text"][slice(*SPAN)] != QUOTE or selections["latest_dated_candidates"] != [version]
                or [row["address"] for row in next_article] != [["1"], ["2"]]
                or fallback not in next_article[0]["text"] or not next_article[1]["text"].startswith("前項の規定は、")
                or not next_article[1]["text"].endswith("昇降口について準用する。")):
            raise ValueError("The audited source locator, span or dated source differs")
        editions.append({"source": provenance, "node": node, "date_candidates": selections, "cohort_citation":
                         provenance["date"] in BASELINE_DATES, "reference": {"path": PATH, "span": SPAN, "quote": QUOTE},
                         "next_article_using_definition": next_article})
    if len({row["node"]["text"] for row in editions}) != 1:
        raise ValueError("The cited sentence differs between pinned source editions")
    return editions


def target_bodies(root, catalogues, *, offline):
    rows = catalogues[TARGET][0]
    selected = []
    for day, (label, checksum) in TARGET_DATES.items():
        instant = date.fromisoformat(day)
        raw, revision, url = read_asof_body(root, TARGET, instant, offline=offline)
        legal = api_law(raw, revision)
        possible = date_candidates(rows, instant)
        if (revision != f"{TARGET}_{label}" or sha256(raw).hexdigest() != checksum
                or legal.findtext("LawBody/LawTitle") != TARGET_TITLE or legal.findtext("LawNum") != OFFICIAL
                or possible["latest_dated_candidates"] != [revision]):
            raise ValueError("The date-selected target identity or XML differs")
        selected.append({"date": day, "revision": revision, "url": url, "sha256": checksum, "target_number": legal.findtext("LawNum"),
                         "date_candidates": possible, "node": numbered_provision(raw, "1_2", "7")})
    if len({row["node"]["text"] for row in selected}) != 1:
        raise ValueError("The definition varies across selected target dates")
    return selected


def evaluate(root, *, offline):
    metadata = histories(root, offline=offline)
    official = ndl_identity(root, offline=offline)
    rejected = literal_lookup(root, offline=offline)
    sources = source_bodies(root, metadata, offline=offline)
    targets = target_bodies(root, metadata, offline=offline)
    precedent, provenance = xml_record(root, {"revision": "343M50000800033_20140101_425M60000800103",
                                              "sha256": "1df8822c33bb168219ea7f5466fb1d3095cca6595c68301391f05d7812c36f59"}, offline=offline)
    standard = numbered_provision(precedent, "28_2", "1")
    if api_law(precedent, provenance["revision"]).findtext("LawBody/LawTitle") != "満載喫水線規則":
        raise ValueError("The independent citation comes from a different law")
    result = mismatch(sources[0]["node"]["text"], targets[0]["node"]["text"], standard["text"], targets[0]["target_number"])
    return {"kind": "source-bound-law-number-conflict", "source_law": SOURCE, "target_law": TARGET,
            "source_input": {"gap_audit_sha256": BASELINE, "observations": len(BASELINE_DATES)},
            "finding_count": 1, "finding": result, "source_editions": sources, "target_dated_bodies": targets,
            "local_dependency": {"definition_at": ["41", "1"], "scope_marker": "次条において同じ。",
                                 "also_used_at": ["42", "1"], "paragraph_applying_42_1_by_reference": ["42", "2"]},
            "catalogues": {law: proof[1] for law, proof in metadata.items()}, "ndl_identity": official,
            "literal_egov_query": rejected, "independent_same_term_reference": {"source": provenance, "node": standard},
            "legal_applicability": "unverified",
            "limits": ["The mismatch is in official consolidated source editions, including the most recent version in the pinned source catalogue.",
                       "The original Gazette and first occurrence are unverified. A failed number search establishes absence from those responses.",
                       "The 2014 source edition predates the official as-of floor and its target date is outside this audit.",
                       "The proposed target is supported by identity, Article 1-2 paragraph 7, the defined term and an independent ordinance citation. No source text or resolver is silently changed.",
                       "The audit does not determine notice requirements, legislative intent, application to particular ships or legal consequences."]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "kind": report["kind"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    source = lean_list(report["source_editions"], lambda row: lean_string(row["node"]["text"]))
    occurrences = lean_list(report["source_editions"], lambda row: lean_string(row["reference"]["quote"]))
    target_numbers = lean_list(report["target_dated_bodies"], lambda row: lean_string(row["target_number"]))
    target = lean_string(report["finding"]["official"])
    printed = lean_string(report["finding"]["printed"])
    q = lean_string(QUOTE)
    offset, end = SPAN
    lean = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192
def sourceTexts : List String := {source}
def sourceQuotes : List String := {occurrences}
def officialNumbers : List String := {target_numbers}
def extractCitation (text : String) : List Char :=
  (text.toList.drop {offset}).take {end - offset}
theorem cert_{identifier} :
    sourceTexts.length = 4 ∧ sourceTexts.all (fun text => text == sourceTexts[0]!) = true ∧
    sourceQuotes = [{q}, {q}, {q}, {q}] ∧
    sourceTexts.map extractCitation = sourceQuotes.map String.toList ∧
    officialNumbers = [{target}, {target}, {target}] ∧
    ({printed} == {target}) = false :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_{identifier}
end {NAMESPACE}
"""
    return lean.encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, offline=args.offline)
    report = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(report).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((Path("evidence/history-ship-citation-year.json"), report),
             (Path("evidence/cases/ShipCitationYearCertificates.lean"), lean),
             (Path("evidence/history-ship-citation-year-certificates.json"), manifest))
    if args.verify and any(path.read_bytes() != data for path, data in files):
        raise ValueError("The replay differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, data in files:
            write_atomic(path, data)
    print("Lean checked one law-number discrepancy across four official source editions without axioms")


if __name__ == "__main__":
    main()
