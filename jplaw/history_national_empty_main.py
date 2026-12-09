"""Resolve the first national spread's empty exact-revision candidate pairs."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_cessation import catalog
from .history_lookup import date_candidates
from .history_source_absence_audit import exact_body, source_reference, unique_address
from .history_source_empty_main import EMPTY, GRANT, PRESENT, TAX, empty_shape, observed_date
from .history_text import read_history_body
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


RURAL = "405AC0000000072"
NUMBERS = {TAX: "昭和二十五年法律第二百二十六号", GRANT: "昭和二十五年法律第二百十一号",
           RURAL: "平成五年法律第七十二号"}
TITLES = {TAX: "地方税法", GRANT: "地方交付税法",
          RURAL: "特定農山村地域における農林業等の活性化のための基盤整備の促進に関する法律"}
DATES = "2017-04-01"
EARLY = "2016-04-20"
SCAN = Path("data/history-national-first-spread-crossrefs.json")
SCAN_SHA = "15d365a00c25522be9f80d90e99999e89543c03a6733f851c46a2f3af875ed54"
PRIOR = Path("evidence/history-source-empty-main-audit.json")
PRIOR_SHA = "fa719def433e56bafc55c110f199ad13bdf88461f76b31bd3c3c15e7e9c38be8"
REPORT = Path("evidence/history-national-first-spread-empty-main.json")
GRANT_JSON_SHA = "68206a9916aefc180e4ed6b338c1ca893785623db3774bc959ad16998f2a5be8"
FLOOR_SHA = "d472e4927daa662bf44847fdc1c6dae65847d0228b036a2002de57e2602312a4"
HOUSE = "https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/"
COMMENCEMENT = "第一条　この法律は、平成二十八年四月一日から施行する。ただし、次の各号に掲げる規定は、当該各号に定める日から施行する。"
FLOOR = {"code": "400044", "message": "法令の時点（asof）には2017-04-01以降を指定してください。"}
NAMESPACE = "JPVerify.NationalEmptyMain"
CLASS = {"direct-date-xml-address-present": 0, "direct-date-json-address-present": 1,
         "pre-api-floor-enacted-address-present-in-populated-candidate": 2}


def selection(scan):
    refs = [row for row in scan["references"] if any(t["status"] == EMPTY for t in row["targets"])]
    pairs = [(row["revision"], row["path"], tuple(row["span"]), t["revision"])
             for row in refs for t in row["targets"] if t["status"] == EMPTY]
    occurrences = {(row["revision"], row["path"], tuple(row["span"])) for row in refs}
    groups = {(tuple(row["law_candidates"]), row["asof"]) for row in refs}
    if (len(pairs) != 40 or len(set(pairs)) != len(pairs) or scan["edition_results"][EMPTY] != len(pairs)
            or len(refs) != 10 or len(occurrences) != len(refs)
            or groups != {((TAX,), DATES), ((GRANT,), DATES), ((RURAL,), DATES), ((RURAL,), EARLY)}):
        raise ValueError("The pinned spread does not contain the expected distinct empty-candidate pairs")
    if any(sum(t["status"] == PRESENT for t in row["targets"]) != 1
           or len({t["revision"] for t in row["targets"]}) != len(row["targets"])
           or any(t["status"] not in {EMPTY, PRESENT} for t in row["targets"])
           or any(t["status"] == EMPTY and t["paths"] for t in row["targets"]) for row in refs):
        raise ValueError("Each reviewed span requires empty candidates and one populated exact alternative")
    return refs


def xml_to_wire_tree(element):
    """Project XML to API JSON's ordered node model, dropping only blank string nodes."""
    children = [element.text] if element.text and element.text.strip() else []
    for child in element:
        children.append(xml_to_wire_tree(child))
        if child.tail and child.tail.strip():
            children.append(child.tail)
    return {"tag": element.tag, "attr": element.attrib, "children": children}


def json_date(root, law, day, checksum, *, offline, rejected=False):
    suffix = ".floor.json" if rejected else ".date.json"
    path = root / "api" / "asof-text" / law / f"{day}{suffix}"
    url = f"{API}/law_data/{law}?asof={day}&response_format=json"

    def validate(raw):
        if sha256(raw).hexdigest() != checksum:
            raise ValueError("The official JSON date response does not match the captured receipt")
        return json.loads(raw)

    if not path.exists() and not offline:
        if rejected:
            try:
                with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=30):
                    raise ValueError("The below-floor JSON date query returned success")
            except HTTPError as error:
                with error:
                    if error.code != 400:
                        raise
                    raw = error.read()
            if validate(raw) != FLOOR:
                raise ValueError("The date rejection does not identify the as-of floor")
            write_atomic(path, raw)
        else:
            fetch(url, path, lambda saved: validate(saved.read_bytes()))
    body = validate(path.read_bytes())
    if rejected and body != FLOOR:
        raise ValueError("The retained date rejection does not identify the as-of floor")
    return body, {"asof": day, "law": law, "url": url, "sha256": checksum,
                  "archive": path.relative_to(root).as_posix(), "http_status": 400 if rejected else 200}


def grant_date(root, candidate_docs, history, *, offline):
    data, evidence = json_date(root, GRANT, DATES, GRANT_JSON_SHA, offline=offline)
    revision = data["revision_info"]["law_revision_id"]
    exact = candidate_docs[revision]
    if data["law_info"]["law_id"] != GRANT or not exact["metadata"]["main_provision"]["structural_units"]:
        raise ValueError("The date-specific JSON did not select the populated listed law")
    _, raw = read_history_body(root, revision)
    projection = xml_to_wire_tree(api_law(raw, revision))
    if projection != data["law_full_text"]:
        raise ValueError("The ordered legal tree in the date-selected JSON differs from the exact XML")
    candidates = date_candidates(history, date.fromisoformat(DATES))["latest_dated_candidates"]
    if set(candidates) != set(candidate_docs):
        raise ValueError("The JSON target date catalogue differs")
    return {**evidence, "revision": revision, "exact_xml_sha256": exact["sha256"],
            "tree_sha256": sha256(json_bytes(projection)).hexdigest(),
            "comparison": "ordered-tags-attributes-and-nonblank-text-match-exact-xml",
            "latest_dated_candidates": candidates,
            "status": "official-asof-json-matches-populated-exact-xml"}


def rural_enactments(root, view, *, offline):
    first, doc50 = house_document(root, HOUSE + "18920150626050.htm", offline=offline, expanded_layout=True,
                                  expected="79f9258359417d8ee4980427a7c59734ff17d3be79526d2f056d7b9d4d83d980")
    second, doc63 = house_document(root, HOUSE + "18920150904063.htm", offline=offline, expanded_layout=True,
                                   expected="0229757ba1de6eaa44267b46909396ba05eab655128c6e187367ffb1a6e10976")
    older = first.section("CA00075", "CA00080")
    later = second.section("DA01177", "DB01183")
    older_dates = first.section("DA00199", "DB00205")
    later_dates = second.section("DA00819", "DB00823")
    transitional = second.section("DA01184", "DB01186")
    add = older[-2]
    renumber = later[1]
    if (older[0][1] != f"第九条　{TITLES[RURAL]}（{NUMBERS[RURAL]}）の一部を次のように改正する。"
            or later[0][1] != f"第八十六条　{TITLES[RURAL]}（{NUMBERS[RURAL]}）の一部を次のように改正する。"
            or add != ("CA00078", "第八条に次の一項を加える。")
            or renumber[0] != "DA01178" or "同項を同条第七項とし" not in renumber[1]
            or not renumber[1].endswith("第三項の次に次の二項を加える。")
            or older_dates[0][1] != COMMENCEMENT or later_dates[0][1] != COMMENCEMENT
            or f"第九条（{TITLES[RURAL]}第四条第八項の改正規定に限る。）" not in older_dates[1][1]
            or any(f"{TITLES[RURAL]}第八条" in entry[1] for entry in older_dates[1:])
            or any("第八十六条" in entry[1] for entry in later_dates[1:])
            or "施行日前にされた" not in transitional[0][1] or "都道府県機構の意見を聴かなければならない" not in transitional[1][1]):
        raise ValueError("The rural amendment scopes, default commencement or separate transition differ")
    enacted = (later[2], later[3])
    nodes = [unique_address(view, ["8", paragraph, ""]) for paragraph in ("4", "5", "7")]
    for (anchor, text), witness, prefix in zip(enacted, nodes[:2], ("４　", "５　"), strict=True):
        observed = "".join(line["text"] for line in witness["direct_sentences"])
        if not text.startswith(prefix) or text.removeprefix(prefix) != observed:
            raise ValueError(f"The primary promulgated paragraph differs from the exact populated XML: {anchor}")
    original = older[-1][1]
    if not original.startswith("６　"):
        raise ValueError("The predecessor directive does not supply Article 8 paragraph 6")
    projected = original.removeprefix("６　")
    edits = [("前三項", "第三項及び前項"), ("次項第一号", "第六項第一号"), ("第四項", "前項"),
             ("、前項中「都道府県知事」とあるのは「計画作成市町村」と、「について同項の承認をしよう」とあるのは「を定めよう」と", "")]
    for before, after in edits:
        clause = f"「{before}」を" + (f"「{after}」に" if after else "削り")
        if clause not in renumber[1] or projected.count(before) != 1:
            raise ValueError("An enacted paragraph rewrite cannot be replayed uniquely")
        projected = projected.replace(before, after, 1)
    if projected != "".join(line["text"] for line in nodes[2]["direct_sentences"]):
        raise ValueError("Enacted earlier paragraph 6 does not reproduce the renumbered paragraph 7")
    return {"commencement": "2016-04-01", "earlier_enactment": {"source": doc50, "directive": older, "dates": older_dates},
            "later_enactment": {"source": doc63, "directive": later, "dates": later_dates, "transition": transitional},
            "matched_rural_addresses": nodes, "renumbered_6_to_7_edits": edits}


def evaluate(root, raw_scan, *, offline):
    if sha256(raw_scan).hexdigest() != SCAN_SHA:
        raise ValueError("The first national spread scan differs from its pinned input")
    refs = selection(json.loads(raw_scan))
    histories, docs, bodies = {}, {}, {}
    for law in NUMBERS:
        path = root / "api/history" / f"{law}.json"
        url = f"{API}/law_revisions/{law}?response_format=json"
        if not path.exists() and not offline:
            fetch(url, path)
        histories[law] = catalog(root, law)
        docs[law] = {}
    citations = []
    for row in refs:
        law, = row["law_candidates"]
        day = date.fromisoformat(row["asof"])
        ranked = date_candidates(histories[law][0], day)["latest_dated_candidates"]
        if ranked != sorted(target["revision"] for target in row["targets"]):
            raise ValueError("The scan's candidate revisions differ from the target law catalogue")
        citation = source_reference(root, row, NUMBERS[law], offline=offline)
        if citation["source"]["metadata"]["amendment_enforcement_date"] != day.isoformat():
            raise ValueError("The source edition does not carry the reviewed date")
        empty = []
        for target in row["targets"]:
            edition = target["revision"]
            if edition not in docs[law]:
                document, view = exact_body(root, edition, target["source_sha256"], offline=offline)
                if document["metadata"]["law_number"] != NUMBERS[law] or document["metadata"]["law_title"] != TITLES[law]:
                    raise ValueError("The exact target edition differs in law identity")
                if target["status"] == EMPTY:
                    shape = empty_shape(root, document, view)
                    shape.pop("archive")
                elif document["metadata"]["main_provision"]["structural_units"]:
                    shape = {"status": "populated-exact-revision-xml"}
                else:
                    raise ValueError("The populated candidate may not have an empty main provision")
                docs[law][edition] = {**document, "physical_shape": shape}
                bodies[edition] = view
            document = docs[law][edition]
            if (document["sha256"] != target["source_sha256"]
                    or (target["status"] == EMPTY) != (document["physical_shape"]["status"] == "empty-main-and-supplement-xml")
                    or target["paths"] != address_paths(bodies[edition][0], row["address"])):
                raise ValueError("An exact candidate does not replay its archived address or identity")
            if target["status"] == EMPTY:
                empty.append(edition)
            else:
                available = {"revision": edition, "witness": unique_address(bodies[edition], row["address"])}
        citations.append({"law": law, "asof": row["asof"], "citation": citation, "empty_exact_revisions": empty,
                          "populated_exact_candidate": available})
    xml = {(law, DATES): observed_date(root, date.fromisoformat(DATES), law, docs[law], histories[law][0], offline=offline)
           for law in (TAX, RURAL)}
    date_observations = {**xml, (GRANT, DATES): grant_date(root, docs[GRANT], histories[GRANT][0], offline=offline)}
    rejected, floor = json_date(root, RURAL, EARLY, FLOOR_SHA, offline=offline, rejected=True)
    rural, = [row for row in citations if (row["law"], row["asof"]) == (RURAL, EARLY)]
    populated = rural["populated_exact_candidate"]["revision"]
    enactments = rural_enactments(root, bodies[populated], offline=offline)
    if (rural["citation"]["source_text"] != f"{TITLES[RURAL]}（{NUMBERS[RURAL]}）第八条第四項及び第五項"
            or enactments["commencement"] >= EARLY
            or populated != date_observations[RURAL, DATES]["revision"]):
        raise ValueError("The pre-floor rural reference or its same-edition comparison differs")
    dispositions, pair_dispositions = Counter(), Counter()
    for row in citations:
        key = row["law"], row["asof"]
        if key in date_observations:
            selected = date_observations[key]
            if selected["revision"] != row["populated_exact_candidate"]["revision"]:
                raise ValueError("A date-specific selector did not choose the verified address")
            tag = "direct-date-json-address-present" if row["law"] == GRANT else "direct-date-xml-address-present"
        else:
            tag = "pre-api-floor-enacted-address-present-in-populated-candidate"
        row["disposition"] = tag
        dispositions[tag] += 1
        pair_dispositions[tag] += len(row["empty_exact_revisions"])
    preceding = PRIOR.read_bytes()
    if sha256(preceding).hexdigest() != PRIOR_SHA:
        raise ValueError("Previous specialized empty-body evidence differs")
    earlier = json.loads(preceding)
    old_empty = {row["revision"]: row["sha256"] for row in earlier["exact_xmls"]
                 if row["physical_shape"]["status"] == "empty-main-and-supplement-xml"}
    new_empty = {row["revision"]: row["sha256"] for by_law in docs.values() for row in by_law.values()
                 if row["physical_shape"]["status"] == "empty-main-and-supplement-xml"}
    def occurrence_key(item):
        citation = item["citation"]
        return citation["source"]["revision"], citation["path"], tuple(citation["span"])

    overlap = {occurrence_key(item) for item in earlier["references"]} & {occurrence_key(item) for item in citations}
    if not old_empty.items() <= new_empty.items() or len(new_empty) != 9 or overlap:
        raise ValueError("The body and occurrence reuse counts differ from the reviewed cohort")
    return {"source_scan_sha256": SCAN_SHA, "source_occurrences": len(citations), "candidate_pairs": sum(pair_dispositions.values()),
            "distinct_empty_exact_bodies": len(new_empty), "distinct_populated_exact_bodies": sum(len(v) for v in docs.values()) - len(new_empty),
            "citation_dispositions": dict(dispositions), "candidate_pair_dispositions": dict(pair_dispositions),
            "catalogue_sha256": {law: value[1] for law, value in histories.items()},
            "exact_xmls": [record for values in docs.values() for record in values.values()],
            "official_same_date_selections": list(date_observations.values()),
            "pre_floor_rural": {"rejected_selector": {**floor, "body": rejected}, "primary_evidence": enactments},
            "prior_specialized_overlap": {"path": PRIOR.as_posix(), "sha256": PRIOR_SHA,
                                          "exact_empty_bodies_reused": len(old_empty), "source_occurrences_repeated": len(overlap)},
            "references": citations, "legal_applicability": "unverified",
            "limits": ["Empty exact responses have no legal text. The reviewed addresses have affirmative alternative evidence.",
                       "Local Allocation Tax was directly selected by the official date-specific JSON API. The legal trees were compared after excluding whitespace-only nodes; response envelopes and attachments were outside this comparison.",
                       "The 2016 citation has a matching populated exact XML body and promulgated paragraphs. The 2016 date selector rejects queries below its official floor.",
                       "The rules governing actual cases and transitional application remain unverified. No legal defect is inferred solely from an empty XML response."]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "kind": "encoded-empty-candidate-scope"}
    identifier = sha256(json_bytes(binding)).hexdigest()

    def render(row):
        citation = row["citation"]
        start, stop = citation["span"]
        witness = row["populated_exact_candidate"]["witness"]
        fields = [str(CLASS[row["disposition"]]), str(len(row["empty_exact_revisions"])), str(start), str(stop),
                  lean_string(citation["source_text"]), lean_string(citation["quote"]),
                  lean_list(citation["address"], lean_string), lean_list(witness["address"], lean_string)]
        return "⟨" + ", ".join(fields) + "⟩"

    numbers = [body["physical_shape"] for body in report["exact_xmls"]
               if body["physical_shape"]["status"] == "empty-main-and-supplement-xml"]
    shape = lean_list(numbers, lambda row: lean_list([row["main_children"], row["supplement_children"], row["xml_sentences"]], str))
    rural = report["pre_floor_rural"]["primary_evidence"]
    printed = lean_list(rural["later_enactment"]["directive"][2:4], lambda row: lean_string(row[1][2:]))
    compared = lean_list(rural["matched_rural_addresses"][:2],
                         lambda row: lean_string("".join(sentence["text"] for sentence in row["direct_sentences"])))
    source = f"""namespace {NAMESPACE}
set_option maxRecDepth 12000

structure Citation where
  selection : Nat
  emptyCandidates : Nat
  start : Nat
  stop : Nat
  sentence : String
  quote : String
  citedAddress : List String
  observedAddress : List String

def citations : List Citation := {lean_list(report["references"], render)}
def emptyShapes : List (List Nat) := {shape}
def primaryRuralText : List String := {printed}
def populatedRuralText : List String := {compared}

def pairsFor (selection : Nat) : Nat :=
  citations.foldl (fun total row => total + if row.selection == selection then row.emptyCandidates else 0) 0

theorem cert_{identifier} :
    citations.length = 10 ∧
    citations.all (fun row =>
      ((row.sentence.toList.drop row.start).take (row.stop - row.start) == row.quote.toList) &&
      row.citedAddress == row.observedAddress) = true ∧
    (pairsFor 0, pairsFor 1, pairsFor 2) = (36, 3, 1) ∧
    emptyShapes = List.replicate 9 [0, 0, 0] ∧
    primaryRuralText = populatedRuralText :=
  ⟨rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_{identifier}
end {NAMESPACE}
"""
    return source.encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--crossrefs", type=Path, default=SCAN)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.crossrefs.read_bytes(), offline=args.offline)
    payload = json_bytes(result)
    lean, bindings = generate(result)
    proof = json_bytes({"bindings": bindings, "report_sha256": sha256(payload).hexdigest(),
                        "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((REPORT, payload), (Path("evidence/cases/NationalEmptyMainCertificates.lean"), lean),
             (Path("evidence/history-national-first-spread-empty-main-certificates.json"), proof))
    if args.verify and any(path.read_bytes() != expected for path, expected in files):
        raise ValueError("The archived empty-main cohort differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, expected in files:
            write_atomic(path, expected)
    print(f"Replayed and certified {result['candidate_pairs']} empty candidate pairs across {result['source_occurrences']} citations")


if __name__ == "__main__":
    main()
