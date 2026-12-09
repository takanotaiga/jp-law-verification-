"""Classify six exact-address absences in the fixed national history spread."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from .asof_probe import asof_urls, inspect_response, read_asof_body
from .audit import independent
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_national_empty_main import xml_to_wire_tree
from .history_source_absence_audit import ancestry, exact_body, projection, source_reference, unique_address
from .history_text import read_history_body
from .source import API, api_law, fetch, json_bytes, write_atomic


BASELINE = Path("data/history-national-first-spread-crossrefs.json")
EVIDENCE = Path("evidence/history-national-first-spread-absence-adjudication.json")
EDUCATION_ATTEMPTS = Path("evidence/history-national-first-spread-education-attempts.json")
COMPANY_CASE = Path("evidence/historical-company-act-replay.json")
BASELINE_HASH = "15d365a00c25522be9f80d90e99999e89543c03a6733f851c46a2f3af875ed54"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
TAX = "327AC1000000005"
COMMERCE = "132AC0000000048"
EDUCATION = "333AC0000000116"
COMPENSATION = "322AC0000000050"
NUMBER = {TAX: "昭和二十七年法律第五号", COMMERCE: "明治三十二年法律第四十八号",
          EDUCATION: "昭和三十三年法律第百十六号", COMPENSATION: "昭和二十二年法律第五十号"}
FISHING_NEW = "325M50010000095_20201221_502M60000200083"
EDUCATION_NEW = "333AC0000000116_20260401_508AC0000000007"
EDUCATION_SELECTED = "333AC0000000116_20170401_429AC0000000005"
EDUCATION_XML_SHA = "24a65ccd8033c0a8f3a4877ac522426008db54e61a8913281de5999581ea3835"
EDUCATION_JSON_SHA = "dafb6313b6f41aa47f4656d158cb27bbe8d5f2594aa5e2499b52132e1646446f"
COMP_SUPP = "/Law[1]/LawBody[1]/SupplProvision[1]"
COMP_ALT = "322AC0000000050_20160401_427AC0000000017"


def fingerprint(raw):
    return sha256(raw).hexdigest()


def publication(data, page, digest, anchors):
    document, source = house_document(data, HOUSE + page + ".htm", offline=True, expected=digest, expanded_layout=True)
    return {"source": source, "paragraphs": {a: document.paragraphs[document.at(a)][1] for a in anchors}}


def bulk_projection(data, revision, digest):
    member = f"{revision}/{revision}.xml"
    with ZipFile(data / "bulk.zip") as zip_file:
        raw = zip_file.read(member)
    if fingerprint(raw) != digest:
        raise ValueError(f"Unexpected official bulk member {revision}")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    return {"revision": revision, "member": member, "sha256": digest}, (nodes, sentences)


def alternative(data, law, day, expected):
    raw, revision, url = read_asof_body(data, law, date.fromisoformat(day), offline=True)
    if fingerprint(raw) != expected:
        raise ValueError("Official dated target differs from the retained exact revision")
    metadata, nodes, sentences = projection(raw, revision)
    return {"asof": day, "revision": revision, "sha256": expected, "url": url, "metadata": metadata}, (nodes, sentences)


def context_witness(view, case):
    nodes, texts = view
    source_path = case["path"]
    other_path = source_path.replace("/Column[1]/Sentence[1]", "/Column[2]/Sentence[1]")
    first = texts[source_path]
    second = texts[other_path]
    return {"first_path": source_path, "second_path": other_path, "first": first, "second": second,
            "second_ancestry": ancestry(nodes, other_path)}


def asset_case(data, source, absent):
    original = publication(data, "houritsu/01319520314005",
                           "bc87327069db400e561a9d85caf0b7459a20135d9bac2c04098d7c4eded615f0",
                           ("CA00011", "CA00012", "CA00014"))
    depreciation = publication(data, "houritsu/02619570331026",
                               "497bf0163fe44fce66fec82c4881f0b5b4e2cf99443edd0796a2575f69c2622c",
                               ("DA00525", "DA00555", "DA00605", "DA00606", "DA00607"))
    early = publication(data, "houritsu/04619640331024",
                        "7025db70b37f44737d747c5762c13fe82840a7a8befecd56c867f02826914551",
                        ("DA00337", "DA00404", "DA00405", "DA00406"))
    later = publication(data, "houritsu/07719760331005",
                        "0f6e4468d97349bba0de97c72fc3cee374de987049b86f8eff8cf187061e1e07",
                        ("DA00169", "DA00170", "DA00171", "DA00172", "DA00173", "DA00297", "DA00298", "DA00299"))
    if (not original["paragraphs"]["CA00011"].startswith("第四条　")
            or "減価償却費" not in original["paragraphs"]["CA00012"]
            or not all("企業合理化促進法第四条" in depreciation["paragraphs"][anchor]
                       and depreciation["paragraphs"][anchor].endswith("なお従前の例による。")
                       for anchor in ("DA00525", "DA00555"))
            or early["paragraphs"]["DA00406"] != "第四条　削除"
            or later["paragraphs"]["DA00299"] != "第四条及び第五条　削除"
            or not early["paragraphs"]["DA00337"].endswith("昭和三十九年四月一日から施行する。")
            or any(part not in source["source_text"] for part in ("適用を受ける資産", "その取得の日以後再評価日の前日", "償却の額"))):
        raise ValueError("Published deletion or the source's lookback context is not established")
    return {"disposition": "published-historical-deletion-with-traceable-source-lookback",
            "observed_absence": absent, "publications": [original, depreciation, early, later],
            "limitation": ("The 2008 effective-date query precedes the e-Gov as-of range. The source uses historical "
                           "acquisition and depreciation facts. The precise historical version applicable to an asset "
                           "and the intervening amendment chain remain unverified.")}


def commerce_case(data, ref, exact_source, absent, company):
    reform = publication(data, "housei/16220050726087",
                         "1418e20943c72fe9b1965319cb980cdd7097466b7e50c0e1c6334ef59289382b",
                         ("CA00005", "CA00008", "CA00017", "CA00199", "CA00348", "DA19686"))
    amendments = reform["paragraphs"]
    commenced = company["commencement"]["source"]
    order, (_, sentences) = exact_body(data, commenced["source"]["revision"], commenced["source"]["sha256"], offline=True)
    if (amendments["CA00199"] != "第六十四条　商法の一部を次のように改正する。"
            or amendments["CA00348"] != "第三十三条から第五百条まで　削除"
            or amendments["CA00008"] != "三　有限会社法（昭和十三年法律第七十四号）"
            or "次に掲げる法律は、廃止する。" not in amendments["CA00005"]
            or "会社法の施行の日から施行する" not in amendments["DA19686"]
            or sentences[commenced["commencement_path"]] != commenced["statement"]
            or "会社法の施行の日（平成十八年五月一日）" not in commenced["statement"]):
        raise ValueError("The old Commercial Code range or commencement did not replay")
    modern, view = bulk_projection(data, FISHING_NEW, "47d569c6e0c9f0156af8998c87ac1cca1e9abfe4ef6ffe6ccbe4ca3fa4c20505")
    old_context, new_context = context_witness(exact_source, ref), context_witness(view, ref)
    compared = ("first_path", "second_path", "first", "second")
    if (any(old_context[field] != new_context[field] for field in compared)
            or old_context["second_ancestry"][:-1] != new_context["second_ancestry"][:-1]
            or "第五十三条の合名会社及び合資会社" not in old_context["first"]
            or old_context["second"] != "社員" or "有限会社法" not in old_context["first"]):
        raise ValueError("The original and later fisheries organization rows do not match")
    chosen, (nodes, _) = alternative(data, COMMERCE, "2017-04-01", absent[0]["target_sha256"])
    if chosen["revision"] != absent[0]["revision"] or address_paths(nodes, tuple(ref["address"])):
        raise ValueError("The separately dated Commercial Code XML does not corroborate the exact absence")
    return {"disposition": "published-deletion-with-persisting-organizational-citation-candidate",
            "observed_absence": absent, "publication": reform,
            "commencement_witness": {"source": order, "path": commenced["commencement_path"],
                                     "text": commenced["statement"], "date": "2006-05-01"},
            "original_source_context": old_context, "later_source": {**modern, "context": new_context},
            "adjacent_date_target": chosen,
            "limitation": ("The 2016 citation date precedes the e-Gov as-of range. The legacy entity transition in "
                           "the reform and the current legal effect of the unchanged source provision require legal review.")}


def normal_wire_tree(node, removed):
    """Drop only whitespace-only JSON text nodes and retain order and attributes."""
    if (not isinstance(node, dict) or set(node) != {"tag", "attr", "children"}
            or not isinstance(node["tag"], str) or not isinstance(node["attr"], dict)
            or not isinstance(node["children"], list)):
        raise ValueError("Unsupported JSON legal-tree node")
    children = []
    for child in node["children"]:
        if not isinstance(child, str):
            children.append(normal_wire_tree(child, removed))
        elif child.strip():
            children.append(child)
        else:
            removed.append(child)
    return {**node, "children": children}


def education_tree_match(body, exact_xml):
    if (body["law_info"]["law_id"] != EDUCATION
            or body["revision_info"]["law_revision_id"] != EDUCATION_SELECTED
            or inspect_response(exact_xml, EDUCATION) != EDUCATION_SELECTED):
        raise ValueError("The date-selected JSON and exact XML must identify the same education edition")
    xml_tree = xml_to_wire_tree(api_law(exact_xml, EDUCATION_SELECTED))
    removed = []
    if normal_wire_tree(body["law_full_text"], removed) != xml_tree:
        raise ValueError("The ordered legal trees differ outside whitespace-only text nodes")
    return {"tree_sha256": fingerprint(json_bytes(xml_tree)), "json_whitespace_only_nodes": len(removed)}


def education_recovery(data, ref, *, offline):
    canonical, alternate = asof_urls(EDUCATION, ref["asof"])
    endpoint = f"{API}/law_data/{EDUCATION}"
    exact = f"{API}/law_data/{EDUCATION_SELECTED}"
    responses = (
        ("education-asof", f"{endpoint}?asof={ref['asof']}&response_format=json", EDUCATION_JSON_SHA),
        ("education-after", f"{endpoint}?asof=2017-04-02&response_format=json", EDUCATION_JSON_SHA),
        ("education-exact-json", exact + "?response_format=json", EDUCATION_JSON_SHA),
        ("education-asof-xml", canonical, EDUCATION_XML_SHA),
        ("education-asof-xml-alternate", alternate, EDUCATION_XML_SHA),
        ("education-exact-xml", exact + "?response_format=xml", EDUCATION_XML_SHA),
    )
    receipts, archives = {}, {}
    for name, url, expected in responses:
        archive = data / "api" / "national-first-spread-absence" / (name + "-raw")
        if not archive.exists():
            if offline:
                raise FileNotFoundError(archive)
            fetch(url, archive, lambda saved: validate_response(saved.read_bytes(), expected))
        archives[name] = validate_response(archive.read_bytes(), expected)
        receipts[name] = {"url": url, "sha256": expected, "http_status": 200,
                          "representation": "xml" if expected == EDUCATION_XML_SHA else "json",
                          "archive": str(archive.relative_to(data)), "revision": EDUCATION_SELECTED}
    exact_xml = archives["education-exact-xml"]
    body = json.loads(archives["education-asof"])
    if ([archives[k] for k in ("education-after", "education-exact-json")] != [archives["education-asof"]] * 2
            or [archives[k] for k in ("education-asof-xml", "education-asof-xml-alternate")] != [exact_xml] * 2):
        raise ValueError("Date-selected and exact bodies identify different representations")
    comparison = education_tree_match(body, exact_xml)
    metadata, nodes, sentences = projection(exact_xml, EDUCATION_SELECTED)
    if (metadata["law_number"] != NUMBER[EDUCATION] or metadata["amendment_enforcement_date"] != ref["asof"]
            or not any(t["revision"] == EDUCATION_SELECTED and t["status"] == "body-unavailable" for t in ref["targets"])):
        raise ValueError("The now available date-selected edition is not the original missing candidate")
    return {"revision": EDUCATION_SELECTED, "asof": ref["asof"], "responses": receipts,
            "ordered_tree_comparison": comparison,
            "target_witness": unique_address((nodes, sentences), ("11", "1", "8"))}


def validate_response(raw, expected):
    if fingerprint(raw) != expected:
        raise ValueError("Retained official education response differs from the accepted bytes")
    return raw


def education_case(data, ref, absent, targets, attempt_raw, *, offline):
    reform = publication(data, "housei/19320170331005",
                         "0bdf380a68ec3019ccce0089459cb0d643995b3cb797ae6a005a9ba57b389a64",
                         ("CA00004", "CA00011", "CA00012", "CA00013", "DA00064", "DA00074", "DA00075"))
    clauses = reform["paragraphs"]
    if (clauses["CA00011"] != "第十一条第一項中第六号を第八号とし、第五号を第七号とし、第四号の次に次の二号を加える。"
            or clauses["DA00075"] != "第十七条第六号中「第十一条第一項第六号」を「第十一条第一項第八号」に改める。"
            or clauses["DA00064"] != "第一条　この法律は、平成二十九年四月一日から施行する。"
            or not ref["quote"].endswith("第十一条第一項第八号")):
        raise ValueError("The simultaneous citation and target renumbering are unverified")
    present = unique_address(targets[absent[0]["revision"]], ("11", "1", "6"))
    modern, nodes = bulk_projection(data, EDUCATION_NEW, "fe7d3846c83d9e8c56fa44460cb2c8910a2a2a1d5ed544436632e6641d7a1f98")
    later = unique_address(nodes, ("11", "1", "8"))
    if (len(present["direct_sentences"]), len(later["direct_sentences"])) != (1, 1) or (
            present["direct_sentences"][0]["text"] != later["direct_sentences"][0]["text"]):
        raise ValueError("Later eighth item's wording differs from the exact prior sixth item")
    attempts = json.loads(attempt_raw)
    expected_urls = asof_urls(EDUCATION, "2017-04-01")
    if tuple(a["url"] for a in attempts) != expected_urls or any(
            not t["attempts"] or any(a["shape"] != "html-doctype" for a in t["attempts"]) for t in attempts):
        raise ValueError("Invalid education date-response diagnostic receipt")
    recovered = education_recovery(data, ref, offline=offline)
    if recovered["target_witness"]["direct_sentences"] != later["direct_sentences"]:
        raise ValueError("The same-day target wording or exact path differs from the later witnessed item")
    return {"disposition": "published-same-day-renumbering-confirmed-in-date-selected-xml-and-json",
            "observed_absence": absent, "publication": reform,
            "pre_renumbering_item": present, "later_bulk_item": {**modern, "witness": later},
            "date_selected_target": recovered,
            "date_query_diagnostics_sha256": fingerprint(attempt_raw), "date_query_diagnostics": attempts,
            "previously_unavailable_candidate": EDUCATION_SELECTED,
            "limitation": ("The prior XML requests returned HTML and are retained. Subsequent XML and JSON "
                           "requests independently selected the same revision. Individual applicability remains unverified.")}


def supplement_witness(raw, revision, view):
    law = api_law(raw, revision)
    supplement = law.find("LawBody/SupplProvision")
    nodes, sentences = view
    articles = [path for path, node in nodes.items() if node == ("Article", "59", 0, 0, 0)]
    article, = articles
    path = article + "/Paragraph[3]"
    sentence = path + "/ParagraphSentence[1]/Sentence[1]"
    if (article.rsplit("/", 1)[0] != COMP_SUPP or supplement.get("AmendLawNum") is not None
            or supplement.get("Extract") != "true" or supplement.findtext("SupplProvisionLabel") != "附　則"
            or nodes[path] != ("Paragraph", "3", 0, 0, 0) or "障害補償年金" not in sentences[sentence]):
        raise ValueError("No unique supplementary benefit provision in the exact XML")
    return {"path": path, "sentence_path": sentence, "text": sentences[sentence],
            "original_supplement": COMP_SUPP, "original_label": "附　則", "extract": True, "amending_law_number": None}


def compensation_case(data, ref, source_view, absent, targets):
    context = context_witness(source_view, ref)
    if context["second"] != "同項に規定する障害補償年金":
        raise ValueError("The adjacent source column no longer identifies the matched benefit")
    witnesses = []
    for target in absent:
        revision = target["revision"]
        body = read_history_body(data, revision)
        if body is None or fingerprint(body[1]) != target["target_sha256"]:
            raise ValueError("Retained compensation XML differs from the scan")
        witnesses.append({"revision": revision, **supplement_witness(body[1], revision, targets[revision])})
    selected, = [t for t in absent if t["revision"] == COMP_ALT]
    chosen, (nodes, _) = alternative(data, COMPENSATION, ref["asof"], selected["target_sha256"])
    if chosen["revision"] != COMP_ALT or address_paths(nodes, tuple(ref["address"])):
        raise ValueError("The date-selected body does not preserve the supplementary distinction")
    if len({(r["path"], r["text"]) for r in witnesses}) != 1:
        raise ValueError("The supplementary provision differs across the exact same-day candidates")
    return {"disposition": "main-only-absence-original-supplement-has-cited-benefit",
            "observed_absence": absent, "source_columns": context,
            "supplementary_witnesses": witnesses, "date_selected": chosen,
            "limitation": "The original supplementary extract supports the structurally scoped reading. Individual applicability remains unverified."}


def evaluate(data, baseline, attempt_raw, company, *, offline=True):
    if fingerprint(baseline) != BASELINE_HASH:
        raise ValueError("The fixed national-spread scan differs")
    report = json.loads(baseline)
    selected = [r for r in report["references"] if any(t["status"] == "address-absent" for t in r["targets"])]
    if len(selected) != 4:
        raise ValueError("Unexpected size of the national-spread absence queue")
    cases = []
    for ref in selected:
        law, = ref["law_candidates"]
        cite = source_reference(data, ref, NUMBER[law], offline=True)
        if cite["source"]["metadata"]["amendment_enforcement_date"] != ref["asof"]:
            raise ValueError("The exact source XML reports a different amendment date")
        _, source_view = exact_body(data, ref["revision"], ref["source_sha256"], offline=True)
        absent, targets = [], {}
        for row in ref["targets"]:
            if row["status"] != "address-absent":
                continue
            target, view = exact_body(data, row["revision"], row["source_sha256"], offline=True)
            if (not target["metadata"]["main_provision"]["structural_units"]
                    or target["metadata"]["law_number"] != NUMBER[law]
                    or address_paths(view[0], tuple(ref["address"])) or row["paths"]):
                raise ValueError("Exact target has no comparable main provision or the scanner absence differs")
            absent.append({"revision": row["revision"], "target_sha256": row["source_sha256"], "status": row["status"],
                           "url": target["url"], "main_provision_checked": True})
            targets[row["revision"]] = view
        if law == TAX:
            result = asset_case(data, cite, absent)
        elif law == COMMERCE:
            result = commerce_case(data, ref, source_view, absent, company)
        elif law == EDUCATION:
            result = education_case(data, ref, absent, targets, attempt_raw, offline=offline)
        else:
            result = compensation_case(data, ref, source_view, absent, targets)
        cases.append({"asof": ref["asof"], "target_law": law, "citation": cite, **result})
    if sum(len(row["observed_absence"]) for row in cases) != 6 or len({row["target_law"] for row in cases}) != 4:
        raise ValueError("The adjudication does not exactly cover the four-site, six-pair queue")
    return {"baseline_sha256": BASELINE_HASH, "reviewed_pairs": 6, "reviewed_sites": 4,
            "cases": cases, "positive_legal_defects": 0, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--fetch-education", action="store_true",
                        help="Retrieve missing accepted education replies and verify their pinned bytes")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.baseline.read_bytes(), EDUCATION_ATTEMPTS.read_bytes(),
                      json.loads(COMPANY_CASE.read_bytes()), offline=not args.fetch_education)
    encoded = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("Stored adjudication differs from official-source replay")
    else:
        write_atomic(args.output, encoded)
    print(result["reviewed_pairs"], "candidate pairs", result["reviewed_sites"], "citation sites")


if __name__ == "__main__":
    main()
