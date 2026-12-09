"""Audit the cross-law reference to the former Agricultural Mechanization Promotion Act."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from .asof_probe import read_asof_body
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactment_replay import replay
from .enactments import house_document
from .history_cessation import catalog
from .history_lookup import date_candidates
from .ndl_history import announcement_date, get_json
from .numbered_article import ARTICLE_PATH, xml_article
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.AgriculturalMechanizationRepeal"
FORMER = "328AC1000000252"
TAX = "325AC0000000226"
RESEARCH = "411AC0000000192"
ORDINANCE = "325CO0000000245"
REPEAL = "429AC0000000019"
TAX_AMENDMENT = "430AC0000000003"
ORDINANCE_AMENDMENT = "430CO0000000125"
ORDINANCE_NDL = "0000144985"
TITLE = "農業機械化促進法"
LAW_NUMBER = "昭和二十八年法律第二百五十二号"
REPEAL_TITLE = TITLE + "を廃止する等の法律"
REPEAL_NUMBER = "平成二十九年法律第十九号"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
REPEAL_HOUSE = ("19320170421019.htm", "c5e89c4766bbbf0f4a118f6b8303788c89bb24064346221e37af4ab4957c11b3")
TAX_HOUSE = ("19620180331003.htm", "1f25e693709d75859f2f629f6e459d45da82cb305c34ce40eeb4ddce282eca26")
BEFORE = "2018-03-31"
BOUNDARY = "2018-04-01"
FORMER_REVISION = "328AC1000000252_20170421_429AC0000000019"
FORMER_HASH = "e8b5ad72e3e20bb6711b493544e4adf8b3edef78391f49bed794c3a64ee1bafc"
BOUNDARY_RESPONSES = {
    FORMER: (
        (FORMER_REVISION, FORMER_HASH),
        ("328AC1000000252_20180401_429AC0000000019", "95414c72acd39ce354129fafc7b5b16aad0035bedcdedec8a41c36f603ff4cd6"),
    ),
    TAX: (
        ("325AC0000000226_20180101_429AC0000000002", "5faf9130bfe21055488e60eb5bc0d36f94f0334fc1d4d7b7e8ac67f921d0bec0"),
        ("325AC0000000226_20180401_430AC0000000003", "271c352d6350355343e3d1327f545dac68807bb3e21d5c31c8b622688257d418"),
    ),
    RESEARCH: (
        ("411AC0000000192_20170421_429AC0000000019", "3a89dea0cabbb3416758fa51252ee30bc35a5d8a5188046aaab32036e03e2c3f"),
        ("411AC0000000192_20180401_429AC0000000019", "f72084a1a61d3018dd01d811fcc5128529bc0d4668725c5ff8ccb6c68802a1a3"),
    ),
    ORDINANCE: (
        ("325CO0000000245_20180126_430CO0000000009", "8729e65cba3e0e3965c3ceecf01fcece5d696fc14781fde765db4597428e7520"),
        ("325CO0000000245_20180401_430CO0000000125", "35ffe8c92f96f326b930b65b77c57226ce3b14f6e6f19ba112507cfee1c008ae"),
        ("325CO0000000245_20240401_506CO0000000136", "b0d4e023696a9b82b0f4070db9d52adf53b09b1876b031d25421f976dd8282e9"),
    ),
}
TAX_LOCATION = ("73_4", "1", "32")
TAX_EFFECTIVE = "第一条　この法律は、平成三十年四月一日から施行する。ただし、次の各号に掲げる規定は、当該各号に定める日から施行する。"
TAX_APPLICATION = (
    "第十五条　新法の規定中不動産取得税に関する部分は、施行日以後の不動産の取得に対して課すべき不動産取得税について適用し、"
    "施行日前の不動産の取得に対して課する不動産取得税については、なお従前の例による。"
)
ORDINANCE_AUTHORITY = "内閣は、地方税法（昭和二十五年法律第二百二十六号）の規定に基き、この政令を制定する。"
ORDINANCE_HEAD = "法第七十三条の四第一項第三十二号に規定する"
ORDINANCE_END = "は、これらの業務の用に供する不動産のうち次に掲げるもの以外のものとする。"
ORDINANCE_EXCLUSIONS = ["事務所の用に供する不動産", "宿舎の用に供する不動産"]
RANGE = re.compile(
    rf"{REPEAL_TITLE}（{REPEAL_NUMBER}）第一条の規定による廃止前の{TITLE}（{LAW_NUMBER}）"
    rf"第({NUM})条第({NUM})項第({NUM})号及び第({NUM})号から第({NUM})号まで"
)
RESEARCH_EDITS = re.compile(
    r"第十四条第一項第一号中「(?P<anchor>[^」]+)」の下に「(?P<insert>[^」]+)」を加え、"
    r"「(?P<remove>[^」]+)」を削り、同条第二項を削り、同条第三項中「(?P<p3_old>[^」]+)」を「(?P<p3_new>[^」]+)」に改め、"
    r"同項を同条第二項とし、同条第四項中「(?P<p4_old>[^」]+)」を「(?P<p4_new>[^」]+)」に改め、"
    r"同項を同条第三項とし、同条第五項中「(?P<p5_old>[^」]+)」を「(?P<p5_new>[^」]+)」に改め、同項を同条第四項とする。"
)


def read_house(root, spec, *, offline):
    return house_document(root, HOUSE + spec[0], expected=spec[1], offline=offline, expanded_layout=True)


def anchor(document, identifier):
    return document.paragraphs[document.at(identifier)]


def publications(root, *, offline):
    repeal, repeal_source = read_house(root, REPEAL_HOUSE, offline=offline)
    tax, tax_source = read_house(root, TAX_HOUSE, offline=offline)
    repeal_article = anchor(repeal, "CA00003")
    repeal_commencement = anchor(repeal, "DA00018")
    repeal_savings = [anchor(repeal, key) for key in ("DA00020", "DA00022", "DA00024")]
    date_clause = re.fullmatch(
        r"第一条　この法律は、(平成三十年四月一日)から施行する。ただし、附則第四条の規定は、公布の日から施行する。",
        repeal_commencement[1])
    if (repeal_article[1] != f"第一条　{TITLE}（{LAW_NUMBER}）は、廃止する。"
            or repeal.paragraphs[0][1] != "法律第十九号（平二九・四・二一）"
            or repeal_source["page_title"] != REPEAL_TITLE or date_clause is None
            or not repeal_savings[0][1].startswith(f"第二条　第一条の規定による廃止前の{TITLE}第十六条第一項第二号の規定により行われた出資")
            or not repeal_savings[0][1].endswith("なお従前の例による。")):
        raise ValueError("The enacted repeal, its date clause, or its published savings do not match")
    repeal_day = announcement_date(date_clause[1])
    research_anchor = anchor(repeal, "CA00008")
    research_heading = anchor(repeal, "CA00005")
    if (not research_heading[1].startswith("第二条　国立研究開発法人農業・食品産業技術総合研究機構法（平成十一年法律第百九十二号）")
            or RESEARCH_EDITS.fullmatch(research_anchor[1]) is None):
        raise ValueError("The published research Act edits do not match the reviewed scope")
    tax_anchor = anchor(tax, "CA00040")
    _, marker, local_directive = tax_anchor[1].partition("同項第三十二号中")
    substitution = re.fullmatch(r"「(.+?)」を「(.+?)」に、「(.+?)」を「(.+?)」に改める。", local_directive)
    date_rows = tax.section("DA00702", "DB00718")
    exceptions = date_rows[1:]
    competing = [row for row in exceptions if "第七十三条の四" in row[1]]
    application = anchor(tax, "DA00794")
    if (tax.paragraphs[0][1] != "法律第三号（平三〇・三・三一）"
            or anchor(tax, "CA00003")[1] != "第一条　地方税法（昭和二十五年法律第二百二十六号）の一部を次のように改正する。"
            or not tax_anchor[1].startswith("第七十三条の四第一項第九号中") or not marker or substitution is None
            or date_rows[0][1] != TAX_EFFECTIVE or len(exceptions) != 15
            or len(competing) != 1 or not competing[0][1].startswith("十四　第一条中地方税法第七十三条の四第一項第二十一号の改正規定")
            or application[1] != TAX_APPLICATION):
        raise ValueError("The tax substitution, targeted exception, or application clause does not match")
    return {
        "repeal": {"source": repeal_source, "directive": repeal_article, "commencement": repeal_commencement,
                   "effective_date": repeal_day, "savings": repeal_savings,
                   "research_act_heading": research_heading, "research_act_directive": research_anchor},
        "tax": {"source": tax_source, "directive": tax_anchor, "effective_date": repeal_day,
                "commencement_clauses": date_rows, "same_article_exception": competing[0],
                "application": application, "replacements": [list(substitution.groups()[i:i + 2]) for i in (0, 2)]},
    }


def target_addresses(text):
    match, = RANGE.finditer(text)
    article, paragraph, singleton, first, last = (int(number(token)) for token in match.groups())
    if (article, paragraph) != (16, 1) or not 0 < singleton < first <= last <= 100:
        raise ValueError("Unsupported selected range in the former-law reference")
    prefix = [str(article), str(paragraph)]
    return {"span": list(match.span()), "quote": match[0], "singleton": singleton, "range": [first, last],
            "addresses": [[*prefix, str(item)] for item in (singleton, *range(first, last + 1))]}


def tax_item(raw):
    article, paragraph, item = TAX_LOCATION
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    base, = [path for path, info in nodes.items() if info == ("Article", article, 0, 0, 0) and ARTICLE_PATH.fullmatch(path)]
    para, = [path for path, info in nodes.items() if info == ("Paragraph", paragraph, 0, 0, 0)
             and path.rsplit("/", 1)[0] == base]
    owner, = [path for path, info in nodes.items() if info == ("Item", item, 0, 0, 0)
              and path.rsplit("/", 1)[0] == para]
    sentence_path, = [path for path in sentences if re.fullmatch(re.escape(owner) + r"/ItemSentence\[1\]/Sentence\[1\]", path)
                      and not any(nodes[path][2:])]
    return {"address": list(TAX_LOCATION), "owner_path": owner, "sentence_path": sentence_path, "text": sentences[sentence_path]}


def exact_xml(root, spec, *, offline):
    raw, source = xml_record(root, spec, offline=offline)
    return raw, {key: value for key, value in source.items() if key != "archive"}


def dated_xml(root, law, *, offline, dates=(BEFORE, BOUNDARY)):
    for (day, (expected, checksum)) in zip(dates, BOUNDARY_RESPONSES[law], strict=True):
        raw, revision, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
        if revision != expected or sha256(raw).hexdigest() != checksum:
            raise ValueError("The archived as-of response does not match the pinned law and day")
        meta = ET.fromstring(raw).find("revision_info")
        labels = {key: meta.findtext(key) or None for key in ("amendment_enforcement_date", "amendment_law_id",
                                                            "current_revision_status", "repeal_status", "repeal_date")}
        yield raw, {"revision": revision, "sha256": checksum, "url": url, "date": day, "labels": labels}


def former_editions(root, history_hash, published, selected, *, offline):
    url = f"{API}/law_revisions/{FORMER}?response_format=json"
    path = root / "api" / "history" / f"{FORMER}.json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, checksum = catalog(root, FORMER)
    day = date.fromisoformat(published["effective_date"])
    decision = date_candidates(rows, day - timedelta(days=1))
    on_day, = [r for r in rows if r["repeal_date"] == day.isoformat() and r["current_revision_status"] == "Repeal"]
    if (checksum != history_hash or day.isoformat() != BOUNDARY
            or decision["latest_dated_candidates"] != [FORMER_REVISION] or on_day["amendment_law_id"] != REPEAL):
        raise ValueError("Promulgated repeal and the official predecessor metadata do not align")
    exact, exact_source = exact_xml(root, {"revision": FORMER_REVISION, "sha256": FORMER_HASH}, offline=offline)
    observations = [{**source, "article": xml_article(raw, "16")}
                    for raw, source in dated_xml(root, FORMER, offline=offline)]
    items = [row for row in xml_article(exact, "16") if len(row["address"]) == 2 and row["address"][0] == "1"]
    found = [row for row in items if ["16", *row["address"]] in selected["addresses"]]
    if (observations[0]["sha256"] != exact_source["sha256"] or observations[0]["labels"]["repeal_status"] != "None"
            or observations[1]["revision"] != on_day["law_revision_id"]
            or observations[1]["labels"]["repeal_status"] != "Repeal"
            or observations[1]["labels"]["repeal_date"] != day.isoformat()
            or observations[0]["article"] != observations[1]["article"]
            or [["16", *row["address"]] for row in found] != selected["addresses"]):
        raise ValueError("Former-law address resolution or repeal metadata does not reproduce")
    saved, = [row for row in items if row["address"] == ["1", "2"]]
    if saved in found:
        raise ValueError("The cited tax exclusion unexpectedly contains the separately saved contribution clause")
    return {"history": {"url": url, "sha256": checksum, "selection": decision, "repeal": on_day},
            "exact_edition": exact_source, "asof_responses": observations, "selected_items": found,
            "article_16_item_2_in_savings": saved,
            "ordinary_application_on_repeal_date": "repealed", "explicit_former_reference": "source-bound-addresses"}


def research_replay(root, publication, *, offline):
    before, after = [(xml_article(raw, "14"), source) for raw, source in dated_xml(root, RESEARCH, offline=offline)]
    change = RESEARCH_EDITS.fullmatch(publication["research_act_directive"][1]).groupdict()
    patches = [(("1", "1"), change["anchor"], change["anchor"] + change["insert"]),
               (("1", "1"), change["remove"], "")]
    patches.extend(((n,), change[f"p{n}_old"], change[f"p{n}_new"]) for n in ("3", "4", "5"))
    units = {tuple(row["address"]): row for row in before[0]}
    texts, edits = replay(units, {"H29/19 Art 2": patches})
    new_paras = {"1": "1", "3": "2", "4": "3", "5": "4"}
    projected = [{"address": [new_paras[path[0]], *path[1:]], "text": text}
                 for path, text in texts.items() if path[0] in new_paras]
    observed = [{key: row[key] for key in ("address", "text")} for row in after[0]]
    if projected != observed or after[1]["labels"]["amendment_law_id"] != REPEAL:
        raise ValueError("The complete Art 14 projection does not reproduce the post-commencement XML")
    return {"before": {"source": before[1], "article": before[0]}, "after": {"source": after[1], "article": after[0]},
            "edits": edits, "deleted_paragraph": "2", "paragraphs_renumbered": [["3", "2"], ["4", "3"], ["5", "4"]],
            "projected": projected}


def ordinance_scope(root, prior, amended, current, selected, *, offline):
    views = []
    days = (BEFORE, BOUNDARY, current["source"]["date"])
    for (raw, source), tax in zip(dated_xml(root, ORDINANCE, offline=offline, dates=days),
                                  (prior, amended, current), strict=True):
        law = api_law(raw, source["revision"])
        authority = law.findtext("LawBody/EnactStatement")
        article = xml_article(raw, "37_9_5")
        recital, office, housing = article
        host_scope = tax["text"].replace("以下この号において", "以下この条において")
        if (authority != ORDINANCE_AUTHORITY or [row["address"] for row in article] != [["1"], ["1", "1"], ["1", "2"]]
                or recital["text"] != ORDINANCE_HEAD + host_scope + ORDINANCE_END
                or [office["text"], housing["text"]] != ORDINANCE_EXCLUSIONS):
            raise ValueError("The enabling statute, delegated business phrase, or property exclusions do not match")
        views.append({"source": source, "article": article, "authority": authority, "host_phrase": host_scope})
    before, after, recent = views
    adopted = target_addresses(after["article"][0]["text"])
    if (RANGE.search(before["article"][0]["text"]) is not None or adopted["addresses"] != selected["addresses"]
            or after["article"] != recent["article"] or after["source"]["labels"]["amendment_law_id"] != ORDINANCE_AMENDMENT):
        raise ValueError("The delegated edition did not adopt the same post-repeal reference")
    detail, order_source = get_json(root, "detail/lawDetail", {"lawId": ORDINANCE_NDL}, offline=offline)
    row, = detail["data"]
    if (row["law_id"] != ORDINANCE_NDL or row["announcement_disp"] != "平成30年3月31日政令第125号"
            or row["law_nm"] != "地方税法施行令等の一部を改正する政令"):
        raise ValueError("The NDL catalogue does not identify the ordinance amendment")
    return {"address": "37_9_5", "views": views, "statutory_delegation": "不動産で政令で定めるもの",
            "incorporated_former_range": adopted, "heading_prefix": ORDINANCE_HEAD, "operative_suffix": ORDINANCE_END,
            "excluded_property": [after["article"][1], after["article"][2]],
            "amendment_catalogue": {**order_source, "announcement": row["announcement_disp"], "title": row["law_nm"]},
            "limits": ["Consolidated official revisions establish the delegated change. Original amendment instructions are unverified.",
                       "The formal rule uses the printed disjunction of eligible business classes and the two property exclusions.",
                       "Business use and office or housing status remain facts to be established."]}


def evaluate(root, baseline_bytes, *, offline):
    baseline = json.loads(baseline_bytes)
    match, = [row for row in baseline["changed_references"] if row["reference"]["law_candidates"] == [FORMER]]
    ref = match["reference"]
    raw, source = exact_xml(root, {"revision": ref["revision"], "sha256": ref["source_sha256"]}, offline=offline)
    current = tax_item(raw)
    left, right = ref["span"]
    temporal = ref["temporal_qualifier"]
    start, stop = temporal["span"]
    if (ref["status"] != "pre-cessation-context-unresolved" or ref["targets"] or current["sentence_path"] != ref["path"]
            or current["text"] != match["source_sentence"] or current["text"][left:right] != ref["quote"]
            or stop != left or current["text"][start:stop] != temporal["quote"]):
        raise ValueError("The adopted source span or its cessation qualifier does not match the pinned audit")
    adopted = target_addresses(current["text"])
    pub = publications(root, offline=offline)
    prior, amended = [{**tax_item(raw), "source": source} for raw, source in dated_xml(root, TAX, offline=offline)]
    substitutions = [(TAX_LOCATION, old, new) for old, new in pub["tax"]["replacements"]]
    changed, edits = replay({TAX_LOCATION: prior}, {"H30/3 Art 1": substitutions})
    if (changed[TAX_LOCATION] != amended["text"] or amended["text"] != current["text"]
            or amended["source"]["labels"]["amendment_law_id"] != TAX_AMENDMENT
            or RANGE.search(prior["text"]) is not None):
        raise ValueError("Published tax changes do not reproduce the amended and 2024 provision text")
    current["source"] = source
    return {
        "parent_audit_sha256": sha256(baseline_bytes).hexdigest(), "source_reference": ref,
        "current_tax_item": current, "range": adopted, "publications": pub,
        "former_targets": former_editions(root, match["target_history_sha256"], pub["repeal"], adopted, offline=offline),
        "tax_replay": {"before": prior, "amended": amended, "substitutions": edits, "replayed_text": changed[TAX_LOCATION]},
        "research_act_replay": research_replay(root, pub["repeal"], offline=offline),
        "delegated_ordinance": ordinance_scope(root, prior, amended, current, adopted, offline=offline),
        "legal_applicability": "unverified",
        "limits": ["The tax carve-out refers to four former business categories and is not a statement of general continuing effect.",
                   "The acquisition-date rule is limited to the enacted real estate acquisition tax clause.",
                   "Eligibility depends on which asset and business are involved, delegated rules and applicable facts."],
    }


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    bounds = report["range"]
    low, high = bounds["range"]
    items = lean_list(report["former_targets"]["selected_items"], lambda item: item["address"][-1])
    groups = report["former_targets"]["asof_responses"]
    texts = [lean_list(view["article"], lambda item: lean_string(item["text"])) for view in groups]
    tax = report["tax_replay"]
    first, last = tax["substitutions"]

    def edit_source(edit, key):
        return "(" + " ++ ".join(lean_string(edit[field]) for field in ("before", key, "after")) + ")"

    old, new, current = (lean_string(row["text"]) for row in (tax["before"], tax["amended"], report["current_tax_item"]))
    research = report["research_act_replay"]
    research_texts = [lean_list(view, lambda item: f'({lean_list(item["address"], str)}, {lean_string(item["text"])})')
                      for view in (research["projected"], research["after"]["article"])]
    ordinance = report["delegated_ordinance"]
    scope_texts = [lean_string(view["article"][0]["text"]) for view in ordinance["views"]]
    recreated = ["(" + " ++ ".join(lean_string(part) for part in
                   (ordinance["heading_prefix"], view["host_phrase"], ordinance["operative_suffix"])) + ")"
                 for view in ordinance["views"]]
    exclusions = lean_list(ordinance["excluded_property"], lambda row: lean_string(row["text"]))
    expected_exclusions = lean_list(ORDINANCE_EXCLUSIONS, lean_string)
    before = int(groups[0]["date"].replace("-", ""))
    repeal = int(report["publications"]["repeal"]["effective_date"].replace("-", ""))
    tax_effective = int(report["publications"]["tax"]["effective_date"].replace("-", ""))
    claims = {
        "former-range": (f"({items} : List Nat) = {bounds['singleton']} :: (List.range {high - low + 1}).map (fun n => n + {low})", "rfl"),
        "same-body-at-repeal-boundary": (f"({texts[0]} : List String) = {texts[1]}", "rfl"),
        "tax-text-replay": (f'{old} = {edit_source(first, "old")} ∧\n  {edit_source(first, "new")} = {edit_source(last, "old")} ∧\n'
                            f'  {edit_source(last, "new")} = {new} ∧\n  {new} = {current}', "⟨rfl, rfl, rfl, rfl⟩"),
        "research-act-edition-replay": (f"({research_texts[0]} : List (List Nat × String)) = {research_texts[1]}", "rfl"),
        "acquisition-boundary": (
            f"decide ({before} < {tax_effective}) = true ∧ decide ({repeal} < {tax_effective}) = false",
            "⟨rfl, rfl⟩"),
        "delegated-reference-and-property-conditions": (
            " ∧\n  ".join(f"{observed} = {projection}" for observed, projection in zip(scope_texts, recreated, strict=True))
            + f" ∧\n  ({exclusions} : List String) = {expected_exclusions} ∧\n"
            "  (∀ businessUse housing, delegatedProperty businessUse true housing = false) ∧\n"
            "  (∀ businessUse office, delegatedProperty businessUse office true = false) ∧\n"
            "  delegatedProperty true false false = true ∧\n"
            "  eligibleBusiness true true false false = false ∧\n"
            "  eligibleBusiness true true true false = true",
            "by\n  refine ⟨rfl, rfl, rfl, rfl, ?_, ?_, rfl, rfl, rfl⟩\n"
            "  · intro businessUse housing\n    cases businessUse <;> rfl\n"
            "  · intro businessUse office\n    cases businessUse <;> cases office <;> rfl"),
    }
    parts, bindings = [], {}
    for topic, (statement, proof) in claims.items():
        binding = {"report_sha256": fingerprint, "claim": topic}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        parts.append(f"theorem cert_{key} :\n  {statement} := {proof}\n#print axioms cert_{key}")
    model = """def delegatedProperty (businessUse office housing : Bool) : Bool :=
  businessUse && !office && !housing

def eligibleBusiness (firstResearchItem formerBusiness otherResearchItems otherResearchParagraphs : Bool) : Bool :=
  (firstResearchItem && !formerBusiness) || otherResearchItems || otherResearchParagraphs

"""
    return (f"namespace {NAMESPACE}\n\nset_option maxRecDepth 4096\n\n" + model + "\n\n".join(parts)
            + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=Path("evidence/history-source-context-audit.json"))
    parser.add_argument("--output", type=Path, default=Path("evidence/agricultural-mechanization-repeal.json"))
    parser.add_argument("--lean-output", type=Path, default=Path("evidence/cases/AgriculturalMechanizationRepeal.lean"))
    parser.add_argument("--proof-manifest", type=Path, default=Path("evidence/agricultural-mechanization-certificates.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, args.baseline.read_bytes(), offline=args.offline)
    lean, bindings = generate(report)
    raw = json_bytes(report)
    manifest = json_bytes({"bindings": bindings, "namespace": NAMESPACE, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Replayed audit differs from retained evidence")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(report["former_targets"]["selected_items"]), "former-law targets;", len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
