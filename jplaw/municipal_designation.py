"""Audit the municipal designation order, official census rows and a scoped Lean model."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_inventory import reconcile, xml_supplements
from .audit import independent
from .cite import number
from .dated_enactment import xml_record
from .local_government_history import LAW, PREFIX
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


ORDER = "331CO0000000254"
ORDER_NUMBER = "昭和31年政令第254号"
ORDER_XML = {"revision": "331CO0000000254_20120401_423CO0000000323",
             "sha256": "c1f5c38201e08191b826098861cec75abeb934ce975618b1705c0df0790ca147"}
ORDER_CATALOG_SHA = "9f5ae54f8694f1fb78621c000aac3bfd62c83fed36e469910dd8581edf903c8d"
DATASETS = [
    (2010, "000012777573", "e533d3abd5bc5b2d50abb39cd7abe714a1094dbb6b50e00a9086b512a154ea80",
     "都道府県・市区町村別主要統計表（平成22年）", 6),
    (2015, "000031594311", "d0dc1aa69753f01b49ef9cccc454fd7664cf8a32d0779421dbe89fd622268021",
     "都道府県・市区町村別主要統計表 - 第１面事項（平成27年）", 7),
]
NAMESPACE = "JPVerify.MunicipalDesignationCertificates"
LEADER = re.compile(r"政令で指定する人口(?P<threshold>[一二三四五六七八九十百千万億]+)以上の市"
                    r"（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の"
                    r"定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、"
                    r"政令で定めるところにより、処理することができる。")
POPULATION = "この法律における人口は、官報で公示された最近の国勢調査又はこれに準ずる全国的な人口調査の結果による人口による。"
DEFINITION = ("法律又はこれに基づく政令により都道府県、市町村又は特別区が処理することとされる事務のうち、"
              "国が本来果たすべき役割に係るものであつて、国においてその適正な処理を特に確保する必要があるものとして"
              "法律又はこれに基づく政令に特に定めるもの（以下「第一号法定受託事務」という。）")
ORDER_LEAD = "地方自治法第二百五十二条の十九第一項の指定都市を次のとおり指定する。"
HEADERS = ["都道府県コード", "都道府県・市区町村コード", "大都市圏", "都市圏", "都道府県庁所在市",
           "市などの別", "都道府県名", "都道府県・市区町村名", "人口総数（人）"]


def order_evidence(root, dates, *, offline):
    raw, xml = xml_record(root, ORDER_XML, offline=offline)
    if law_number_key(xml["law_number"]) != ORDER_NUMBER:
        raise ValueError("Order law number differs")
    _, _, sentences = independent(raw)
    base = PREFIX + "/Paragraph[1]"
    paths = {
        "designation": base + "/ParagraphSentence[1]/Sentence[1]",
        "names": base + "/List[1]/ListSentence[1]/Sentence[1]",
        "original_commencement": "/Law[1]/LawBody[1]/SupplProvision[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]",
    }
    supplements = xml_supplements(raw)
    latest = supplements[law_number_key(xml["amendment"])]
    paths["latest_commencement"] = latest["opening_sentences"][0]["path"]
    bindings = {key: {"path": path, "text": sentences[path]} for key, path in paths.items()}
    names = bindings["names"]["text"].split("　")
    if (bindings["designation"]["text"] != ORDER_LEAD or len(names) != len(set(names))
            or len(names) != 20 or any(not re.fullmatch(r"[一-龯ぁ-ヿ々]+市", name) for name in names)):
        raise ValueError("Unexpected designation list or statutory authority")
    latest_clause = re.fullmatch(r"この政令は、(.+日)から施行する。", bindings["latest_commencement"]["text"])
    original_clause = re.fullmatch(r"この政令は、地方自治法の一部を改正する法律（昭和三十一年法律第百四十七号。"
                                  r"附則第一項ただし書に係る部分を除く。）の施行の日（(.+日)）から施行する。",
                                  bindings["original_commencement"]["text"])
    if (latest_clause is None or announcement_date(latest_clause[1]) != xml["date"]
            or original_clause is None or announcement_date(original_clause[1]) != "1956-09-01"):
        raise ValueError("Order commencement clauses differ")

    url = f"{API}/law_revisions/{ORDER}"
    path = root / "api" / "history" / f"{ORDER}.json"
    def validate(candidate):
        if digest(candidate) != ORDER_CATALOG_SHA:
            raise ValueError("Designation order revision history hash differs")
    if not path.exists() and not offline:
        fetch(url, path, validate)
    validate(path)
    history = json.loads(path.read_bytes())
    revision, = history["revisions"]
    if (history["law_info"]["law_id"] != ORDER or revision["law_revision_id"] != xml["revision"]
            or revision["current_revision_status"] != "CurrentEnforced"
            or revision["amendment_enforcement_date"] != xml["date"] or revision["repeal_status"] != "None"):
        raise ValueError("Designation order revision metadata differs")
    catalogue, = lookup(root, ORDER_NUMBER, offline=offline)["matches"]
    rows, undated = reconcile(catalogue, supplements, max(dates))
    if (undated or any(r["inventory_status"] not in {"both", "ndl-only"} for r in rows)
            or any(e["promulgated"] is None or e["promulgated"] >= xml["date"] for e in catalogue["events"])
            or not all(xml["date"] <= day for day in dates)
            or max(rows, key=lambda row: row["earliest_label"])["law_number"] != law_number_key(xml["amendment"])):
        raise ValueError("Designation order has unmatched later, undated, or unsettled amendments")
    return {"xml": xml, "revision_catalog": {"url": url, "sha256": ORDER_CATALOG_SHA},
            "ndl_catalog": catalogue, "inventory": rows, "binding": bindings, "names": names,
            "query_dates_with_same_order_edition": dates}


def city_rows(rows):
    """Select cities from the original regional categories and exclude aggregate wards."""
    result, excluded, categories = [], [], Counter()
    codes = set()
    for coordinate, row in rows:
        _, code, _, _, _, kind, prefecture, name, population = row[:9]
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{5}", code) or code in codes:
            raise ValueError(f"Invalid or duplicate census code at row {coordinate}")
        codes.add(code)
        if kind not in {"a", "0", "1", "2", "3", 0, 1, 2, 3}:
            raise ValueError(f"Unknown census municipality category at row {coordinate}")
        kind = str(int(kind)) if isinstance(kind, float) else kind
        categories[str(kind)] += 1
        if kind not in {"1", "2"}:
            continue
        if not isinstance(population, (int, float)) or not float(population).is_integer() or population < 0:
            raise ValueError(f"Invalid census population at row {coordinate}")
        city = {"row": coordinate, "cells": [f"B{coordinate}", f"F{coordinate}", f"H{coordinate}", f"I{coordinate}"],
                "code": code, "category": kind, "prefecture": prefecture, "name": name, "population": int(population)}
        if (code, name, kind) == ("13100", "特別区部", "1"):
            excluded.append(city)
            continue
        if not name.endswith("市"):
            raise ValueError(f"Unexpected city at row {coordinate}")
        result.append(city)
    if len(excluded) != 1 or not result:
        raise ValueError("Missing census city or ward aggregate")
    return result, excluded, dict(categories)


def census(root, spec, threshold, order, *, offline):
    import xlrd

    year, identifier, checksum, sheet_name, header_row = spec
    url = f"https://www.e-stat.go.jp/stat-search/file-download?statInfId={identifier}&fileKind=0"
    path = root / "statistics" / "census" / f"{identifier}.xls"

    def validate(candidate):
        if digest(candidate) != checksum:
            raise ValueError(f"e-Stat workbook hash differs: {identifier}")

    if not path.exists() and not offline:
        fetch(url, path, validate)
    validate(path)
    with xlrd.open_workbook(path, on_demand=True) as workbook:
        sheet = workbook.sheet_by_name(sheet_name)
        if sheet.row_values(header_row - 1)[:9] != HEADERS or sheet.cell_value(0, 0) != (
                "平成22年国勢調査（総務省統計局）" if year == 2010 else "平成27国勢調査（総務省統計局）"):
            raise ValueError("Unexpected e-Stat census table headers")
        cities, excluded, areas = city_rows(
            (row + 1, sheet.row_values(row, end_colx=9)) for row in range(header_row + 4, sheet.nrows))
    name_counts = Counter(city["name"] for city in cities)
    if any(name_counts[name] != 1 for name in order):
        raise ValueError("An order name has no unique national census city match")
    for city in cities:
        city["order_named"] = city["name"] in order
        city["observed_meets_threshold"] = city["population"] >= threshold
    meet_without = [city["code"] for city in cities if city["observed_meets_threshold"] and not city["order_named"]]
    return {"source": {"url": url, "sha256": checksum, "archive": str(path.relative_to(root)), "sheet": sheet_name,
                       "header_row": header_row, "observation_date": f"{year}-10-01"},
            "cities": cities, "excluded_city_like_aggregates": excluded, "regional_category_counts": areas,
            "observed_at_threshold_without_order_designation": meet_without,
            "statutory_census_selection_as_of_each_citation": "unverified"}


def evaluate(root, history, *, offline):
    if history["law"] != LAW or history["citation_date_text_recovery"] != "unverified":
        raise ValueError("Unexpected statutory evidence")
    editions = history["editions"]
    leaders = {e["authority"]["text"] for e in editions}
    leader, = leaders
    rule = LEADER.fullmatch(leader)
    if (rule is None or any(e["population"]["text"] != POPULATION or e["definition"]["text"] != DEFINITION for e in editions)
            or history["text_evidence"]["reform"]["definition"]["text"] != "一　" + DEFINITION):
        raise ValueError("Unreviewed text for the threshold or census rule")
    threshold = int(number(rule["threshold"]))
    citations = [row for row in history["citations"] if row["address"] == ["252_19", "1", ""]]
    dates = sorted({row["asof"] for row in citations})
    order = order_evidence(root, dates, offline=offline)
    datasets = [census(root, spec, threshold, order["names"], offline=offline) for spec in DATASETS]
    return {"statute": LAW, "citations": citations, "statute_bindings": [
        {k: e[k] for k in ("xml", "authority", "definition", "population", "functions")} for e in editions],
        "entrusted_function_citations": [row for row in history["citations"] if row["address"] == ["2", "9", "1"]],
        "order": order, "threshold": threshold, "threshold_wording": rule["threshold"], "censuses": datasets,
        "enacted_forms": history["text_evidence"], "prepublication_observations": history["prepublication_observations"],
        "dated_item_changes": history["dated_item_changes"],
        "classification": "source observations and model counterexamples",
        "unverified": ["citation-date statutory text of all 19 categories",
                       "classification of a concrete function as Type I and citation-date definition text",
                       "the census legally applicable under Article 254 on each citation date",
                       "scope of special and transitional legislation",
                       "whether an actual function and its manner of exercise were provided by a separate order",
                       "the full effective dates and legal effect of each 2008 amendment"]}


def oracle(minimum, population, facts):
    fixed = None if population is None else population >= minimum
    return conjunction_oracle((*facts, fixed))


def conjunction_oracle(facts):
    worlds = product(*[(False, True) if value is None else (value,) for value in facts])
    verdicts = {all(world) for world in worlds}
    return verdicts.pop() if len(verdicts) == 1 else None


def model_worlds(threshold):
    for facts in product((False, True, None), repeat=5):
        for population in (None, threshold - 1, threshold, threshold + 1):
            yield population, facts, oracle(threshold, population, facts)


def generate(report):
    def verdict(value):
        return ".unknown" if value is None else ".yes" if value else ".no"

    def render(row):
        population, (city, designated, listed, competent, transferred), result = row
        facts = [verdict(city), "none" if population is None else f"some {population}",
                 *map(verdict, (designated, listed, competent, transferred))]
        return f"(⟨{', '.join(facts)}⟩, {verdict(result)})"

    threshold = report["threshold"]
    worlds = list(model_worlds(threshold))
    order = report["order"]
    definitions = [f"private def designated : List String := {lean_list(order['names'], lean_string)}"]
    statements, bindings = [], {}

    def certificate(binding, proposition, term="rfl"):
        identifier = sha256(json_bytes(binding)).hexdigest()
        if identifier in bindings:
            raise ValueError("Duplicate certificate binding")
        bindings[identifier] = binding
        statements.append(f"theorem cert_{identifier} :\n  {proposition} := {term}\n#print axioms cert_{identifier}")

    scope = {"statute": report["statute"], "paths": [e["authority"]["path"] for e in report["statute_bindings"]],
             "revisions": [e["xml"]["revision"] for e in report["statute_bindings"]], "minimum": threshold}
    certificate({**scope, "kind": "designation-necessary"},
                f"∀ city listed competent transferred population, "
                f"authority {threshold} ⟨city, population, .no, listed, competent, transferred⟩ = .no",
                f"designationRequired {threshold}")
    certificate({**scope, "kind": "function-transfer-necessary"},
                f"∀ city designated listed competent population, "
                f"authority {threshold} ⟨city, population, designated, listed, competent, .no⟩ = .no",
                f"transferRequired {threshold}")
    for batch, start in enumerate(range(0, len(worlds), 81)):
        name = f"worlds{batch}"
        definitions.append(f"private def {name} : List (Facts × Truth) := [\n  " +
                           ",\n  ".join(map(render, worlds[start:start + 81])) + "\n]")
        certificate({**scope, "kind": "complete-world-oracle", "start": start, "count": 81},
                    f"{name}.all (fun (facts, expected) => authority {threshold} facts == expected) = true")

    definition_paths = [{"revision": e["xml"]["revision"], "path": e["definition"]["path"]} for e in report["statute_bindings"]]
    entrusted = list(product((False, True, None), repeat=4))
    rows = [f"(⟨{', '.join(map(verdict, facts))}⟩, {verdict(conjunction_oracle(facts))})" for facts in entrusted]
    definitions.append("private def entrusted : List (EntrustedFunction × Truth) := [\n  " + ",\n  ".join(rows) + "\n]")
    certificate({"kind": "type-one-complete-world-oracle", "count": len(rows), "editions": definition_paths},
                "entrusted.all (fun (facts, expected) => typeOne facts == expected) = true")
    certificate({"kind": "type-one-specific-prescription-necessary", "editions": definition_paths},
                "∀ atLocalLevel national necessity, typeOne ⟨atLocalLevel, national, necessity, .no⟩ = .no", "specificPrescriptionRequired")

    for survey in report["censuses"]:
        selected = [row for row in survey["cities"] if row["code"] in survey["observed_at_threshold_without_order_designation"]]
        for row in selected:
            source = {"workbook": survey["source"]["sha256"], "cells": row["cells"], "order": order["xml"]["revision"],
                      "kind": "threshold-met-in-census-and-city-absent-from-order", "name": row["name"]}
            name = lean_string(row["name"])
            certificate(source, f"observedAboveWithoutDesignation {threshold} designated ({name}, {row['population']}) = true")

    text_evidence = report["enacted_forms"]
    prior = text_evidence["original"]
    reform = text_evidence["reform"]
    previous = prior["leader"]
    for edit in reform["leader_edits"]:
        chunks = previous.split(edit["old"])
        position = len(statements)
        definitions.append(f"private def chunks{position} : List String := {lean_list(chunks, lean_string)}")
        before = f"String.intercalate {lean_string(edit['old'])} chunks{position}"
        after = f"String.intercalate {lean_string(edit['new'])} chunks{position}"
        following = edit["new"].join(chunks)
        certificate({"kind": "literal-edit-boundaries", "original": prior["publication"]["sha256"],
                     "original_anchor": prior["provision"]["anchor"], "reform": reform["publication"]["sha256"],
                     "directive_anchor": reform["leader_directive"]["anchor"], "excerpt": edit["old"],
                     "occurrences": edit["count"]},
                    f"({before} == {lean_string(previous)}) && ({after} == {lean_string(following)}) = true")
        previous = following
    for edition in report["statute_bindings"]:
        certificate({"kind": "literal-leader-edit", "revision": edition["xml"]["revision"], "path": edition["authority"]["path"],
                     "original": prior["publication"]["sha256"], "original_anchor": prior["provision"]["anchor"],
                     "reform": reform["publication"]["sha256"], "directive_anchor": reform["leader_directive"]["anchor"]},
                    f"{lean_string(previous)} = {lean_string(edition['authority']['text'])}")
    for observation in report["prepublication_observations"]:
        published = date.fromisoformat(observation["promulgated"]).toordinal()
        stated = date.fromisoformat(observation["stated_general_date"]).toordinal()
        certificate({"kind": "stated-general-date-before-promulgation", "house": observation["house"]["sha256"],
                     "general_clause": observation["general_clause"]["anchor"],
                     "law_number": observation["law_number"]}, f"({stated} : Nat) < {published}", "by decide")
        targets = [observation["syntactic_article"]] if observation["syntactic_article"] is not None else []
        explicit = lean_list(targets, lambda key: lean_list(key, str))
        certificate({"kind": "reviewed-directive-outside-main-articles", "house": observation["house"]["sha256"],
                     "directive": observation["clauses"][1]["anchor"], "target": observation["syntactic_target"]},
                    f"let scope : JPVerify.ArticleTextHistory.Scope := ⟨{explicit}, []⟩; "
                    "scope.clear [2] && scope.clear [252, 19] = true")
    for change in report["dated_item_changes"]:
        day = date.fromisoformat(change["clause_date"]).toordinal()
        general = date.fromisoformat(change["general_date"]).toordinal()
        covered_dates = order["query_dates_with_same_order_edition"]
        checks = " ∧ ".join(f"({day} : Nat) ≤ {date.fromisoformat(cited).toordinal()}" for cited in covered_dates)
        endpoint = f"({day} : Nat) < {general}" if day < general else f"({day} : Nat) = {general}"
        certificate({"kind": "enacted-item-change-date-by-citation", "item": change["item"], "citation_dates": covered_dates,
                     "publication": change["publication"]["sha256"], "commencement_anchor": change["date_basis"]["anchor"]},
                    f"{endpoint} ∧ {checks}", "by decide")
        if change["inserted_text"] is not None:
            for edition, entry in zip(report["statute_bindings"], change["comparisons"], strict=True):
                certificate({"kind": "enacted-item-text-equality", "item": change["item"], "revision": edition["xml"]["revision"],
                             "path": entry["path"], "publication": change["publication"]["sha256"],
                             "anchor": change["clauses"][2]["anchor"]},
                            f"{lean_string(change['inserted_text'])} = {lean_string(entry['text'])}")
    header = ("import JPVerify.MunicipalDesignation\nimport JPVerify.ArticleTextHistory\nopen JPVerify.MunicipalDesignation\n"
              "open JPVerify.BondAdministration (Truth)\n" + f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n\n")
    source = header + "\n\n".join([*definitions, *statements]) + f"\n\nend {NAMESPACE}\n"
    return source.encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("historical", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    history = args.historical.read_bytes()
    report = evaluate(args.data, json.loads(history), offline=args.offline)
    report["historical_sha256"] = sha256(history).hexdigest()
    report["model_evaluation"] = {"designation_worlds": sum(1 for _ in model_worlds(report["threshold"])),
                                  "type_one_worlds": 3 ** 4,
                                  "oracle": "consensus-over-complete-boolean-assignments"}
    raw, (source, bindings) = json_bytes(report), generate(report)
    proof = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                        "predicate_sha256": digest(Path("JPVerify/MunicipalDesignation.lean")),
                        "namespace": NAMESPACE, "bindings": bindings})
    results = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, proof)]
    if args.verify and any(path.read_bytes() != content for path, content in results):
        raise ValueError("Municipal designation evidence or certificates differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "MunicipalDesignationCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for target, content in results:
            write_atomic(target, content)
    print(report["model_evaluation"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
