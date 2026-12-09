"""Audit two Article 30-7(4) citations with one missing same-day target edition."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory

from .amendment_graph import printed
from .audit import independent
from .dated_enactment import xml_record
from .enactments import house_document
from .history_cessation import catalog
from .history_insurance_collateral_rollout import asof, exact_failure
from .history_target_refresh import verify_source_spans
from .ndl_history import lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


DAY = "2026-06-01"
LAW = "342AC0000000081"
ARTICLE = "30_7"
MISSING = f"{LAW}_20260601_504AC0000000096"
AMENDMENTS = ("504AC0000000096", "507AC0000000038", "507AC0000000066")
TITLE = "住民基本台帳法"
LAW_NUMBER = "昭和四十二年法律第八十一号"
QUOTE = f"{LAW_NUMBER}）第三十条の七第四項"
TERM = "機構保存本人確認情報"
CATALOGUE_HASH = "3e9acffb89f33887206a365dc746e971fc52f226e299c70c16ffdfb8cc7ed268"
RETRY = Path("evidence/history-national-first-target-priority-retry.json")
BATCH = Path("evidence/history-national-first-target-priority-batch.json")
INPUTS = {RETRY: "813daec941a72a3ff028588d9fd687994b27053f2920e3a8b93fa35f309fc63a",
          BATCH: "d2ff8ecdc3a65623b0a968ce20f331f785b073da1cc18b352ba950092762a87b"}
SOURCE_SPECS = {
    "215M10000008036": {"older_sha": "397e83586da69da8d346e5b8669254c2944469454310746df77e4a5b42e694b2",
                        "day_sha": "42cb00450ddca7cf3c0fec902c61720eb8de2549c148806208b1c0d2f988176b",
                        "article": "24", "address": ["1", "9"], "span": [71, 94], "tail": "の提供を受けることができるときを除く。）"},
    "315M10000100005": {"older_sha": "755532538d587e443dd9ca4986b4b5c0036021b9ca279dcd061bf31254d35b2d",
                        "day_sha": "0d3852927a44dc5eb162811be64cc0832c43c16cb4530c7882614554edd333d4",
                        "article": "12", "address": ["1"], "span": [102, 125], "tail": "の提供を受けることができるときは、この限りでない。）。"},
}
EXACT = {
    "507AC0000000038": "6c869845073124abee164be8161b61249f43e9b184f5cd439b277e62d3136b06",
    "507AC0000000066": "e97c158ce8459436f01e8ab01532b8bd0e196186250954bdde348a72341beb4e",
}
ASOF = {
    "2026-05-31": ("20260527_507AC0000000046", "6b291ea78e084700c212b4294428a97e9ecc0e0d1c79fd98f739c92b7424e923"),
    DAY: ("20260601_507AC0000000066", EXACT["507AC0000000066"]),
    "2026-06-02": ("20260601_507AC0000000066", EXACT["507AC0000000066"]),
    "2026-06-14": ("20260614_506AC0000000059", "4770d52834243ca6b196a7abaabdb8ded80a42e18b6e0b62f44fa3edb5dca8da"),
}
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
PUBLICATIONS = {
    "act96": ("21020221209096.htm", "6307c9dc991a060c958d237a679574e106782d7419d5fa9f0656bb24874eab6c"),
    "act38": ("21720250523038.htm", "7e9442c216accadd40d577086e967d3a9dae1b66cd286b5f177aed130f54f6ef"),
    "act66": ("21720250613066.htm", "8e1a276a5c4081f56f7dd97b8ed695697fed7cc60f513421c5e6006cfe07f601"),
}
MHLW_NOTICE = "https://www.mhlw.go.jp/content/10900000/001706819.pdf"
MHLW_SHA = "533bb89af69422c12f0ba52be1a1584ab59b56aba7e4da16e1adc5b1984be0cc"
MHLW_NOTICE_NUMBER = "感発0601第２号"
MHLW_NOTICE_DATE = "令和８年６月１日"
NAMESPACE = "JPVerify.ResidentRegisterSameDay"
REPORT = Path("evidence/history-resident-register-same-day.json")
MANIFEST = Path("evidence/history-resident-register-same-day-certificates.json")
LEAN = Path("evidence/cases/ResidentRegisterSameDayCertificates.lean")


def authority_record(root, number, identifier, *, offline):
    document = lookup(root, number, offline=offline)
    match, = document["matches"]
    if match["ndl_id"] != identifier:
        raise ValueError("The National Diet Library authority identity differs")
    return {"search": document["search"], **match}


def schedule_directives(document, start, stop, title, expected, *, inserted=()):
    first, last = map(document.at, (start, stop))
    if first >= last or document.paragraphs[first][1] != title:
        raise ValueError("The printed amending clause is outside its expected section")
    directives, supplied_cells, inserted_labels = [], 0, []
    for (anchor, text), coords in zip(document.paragraphs[first + 1:last], document.paragraph_cells[first + 1:last], strict=True):
        if coords is not None:
            supplied_cells += 1
            continue
        if anchor in inserted:
            inserted_labels.append(anchor)
            if re.match(r"(?:一(?:の二)?|十七の二)　", text) is None:
                raise ValueError("Unexpected printed schedule insertion label")
            continue
        match = re.match(r"別表第([一二三四五])", printed(text))
        if not match or not anchor:
            raise ValueError(f"The amendment instruction is not directed to an identified schedule: {anchor}")
        directives.append([anchor, match[1]])
    if len(directives) != expected or inserted_labels != list(inserted):
        raise ValueError("The reviewed schedule amendment inventory differs")
    return {"start": start, "stop": stop, "title": title, "directives": directives, "table_cells": supplied_cells,
            "inserted_numbered_rows": inserted_labels}


def ministry_commencement(root, *, offline):
    path = root / "official/mhlw" / (sha256(MHLW_NOTICE.encode()).hexdigest() + ".pdf")

    def verify(candidate):
        if digest(candidate) != MHLW_SHA:
            raise ValueError("The date-specific MHLW implementation notice differs")

    if not path.exists():
        if offline:
            raise ValueError("The pinned MHLW implementation notice is absent")
        fetch(MHLW_NOTICE, path, verify)
    verify(path)
    extraction = run(["pdftotext", "-f", "1", "-l", "1", "-layout", str(path), "-"], check=True,
                     capture_output=True, timeout=30).stdout.decode()
    text = "".join(extraction.split())
    title, separator, remainder = text.partition("法律の一部の施行について")
    paragraph, stop, _ = remainder.partition("については、本日から施行されることとなったところである。")
    if (not separator or not stop or not title.startswith(MHLW_NOTICE_NUMBER + MHLW_NOTICE_DATE)
            or "（令和４年法律第96号。以下「改正法」という。）第６条による改正後" not in paragraph
            or not paragraph.endswith("（令和８年厚生労働省令第53号。以下「整備省令」という。）")):
        raise ValueError("The official June notice does not tie both reviewed provisions to the same date")
    return {"url": MHLW_NOTICE, "sha256": MHLW_SHA, "archive": path.relative_to(root).as_posix(), "page": 1,
            "notice_number": MHLW_NOTICE_NUMBER, "printed_date": MHLW_NOTICE_DATE, "date": DAY,
            "statement_without_layout_whitespace": paragraph + stop}


def publications(root, *, offline):
    docs = {key: house_document(root, HOUSE + name, expected=checksum, offline=offline, expanded_layout=True)
            for key, (name, checksum) in PUBLICATIONS.items()}
    act96, p96 = docs["act96"]
    act38, p38 = docs["act38"]
    act66, p66 = docs["act66"]
    full_title = f"{TITLE}（{LAW_NUMBER}）の一部を次のように改正する。"
    shortcuts = f"{TITLE}の一部を次のように改正する。"
    changes96 = [schedule_directives(act96, "DA01053", "DA01058", "第三十一条　" + shortcuts, 4),
                 schedule_directives(act96, "DA01058", "DB01063", "第三十二条　" + shortcuts, 3)]
    adjust96 = act96.section("DA01064", "DB01066")
    commence96 = act96.paragraphs[act96.at("DA00969")]
    if (not commence96[1].startswith("四　第六条及び第七条の規定") or "附則第三十二条及び第三十三条の規定" not in commence96[1]
            or not commence96[1].endswith("公布の日から起算して三年六月を超えない範囲内において政令で定める日")
            or len(adjust96) != 2 or "住民基本台帳法別表第一" not in adjust96[0][1] or "同表中" not in adjust96[1][1]
            or "第三十条の七" in "".join(row[1] for row in adjust96)):
        raise ValueError("Act 96 commencement carve-out or schedule adjustment scope differs")
    changes38 = schedule_directives(act38, "CA00057", "DA00102", "第二条　" + full_title, 23,
                                    inserted=("CA00097", "CA00098", "CA00100"))
    adjust38 = act38.section("DA00106", "DB00108")
    if len(adjust38) != 2 or "改正後の住民基本台帳法別表第一の規定の適用" not in adjust38[1][1]:
        raise ValueError("Act 38's application adjustment differs")
    changes66 = schedule_directives(act66, "DA00241", "DB00243", "第四条　" + full_title, 1)
    return {"act96": {"source": p96, "schedule_regions": changes96, "adjustment": adjust96, "commencement_exception": commence96},
            "act38": {"source": p38, "schedule_regions": [changes38], "adjustment": adjust38,
                      "commencement": act38.paragraphs[act38.at("DA00104")]},
            "act66": {"source": p66, "schedule_regions": [changes66], "commencement": act66.paragraphs[act66.at("DA00232")]},
            "act96_commencement_notice": ministry_commencement(root, offline=offline),
            "act96_commencement_order_index": authority_record(root, "令和7年政令第397号", "0000169456", offline=offline),
            "ministry_order_53_index": authority_record(root, "令和8年厚生労働省令第53号", "0000170760", offline=offline)}


def referenced_sentence(raw, revision, spec):
    _, _, sentences = independent(raw)
    matches = [(path, text) for path, text in sentences.items() if "/MainProvision[1]/" in path and QUOTE in text]
    (path, text), = matches
    unit, = [u for u in xml_article(raw, spec["article"]) if u["address"] == spec["address"]]
    left, right = spec["span"]
    context = f"{TERM}（{TITLE}（{QUOTE}に規定する{TERM}をいう。以下同じ。）" + spec["tail"]
    if unit["sentences"][:1] != [path] or not unit["text"].startswith(text) or text[left:right] != QUOTE or not text.endswith(context):
        raise ValueError(f"The source's explicit definition reference or exemption context differs: {revision}")
    return {"path": path, "text": text, "span": [left, right], "quote": QUOTE, "article": spec["article"],
            "address": spec["address"], "exception_context": context, "complete_numbered_unit": unit}


def source_sites(root, *, offline):
    out, refs = [], []
    for source_law, spec in SOURCE_SPECS.items():
        revision = f"{source_law}_20260601_508M60000100053"
        raw, exact = xml_record(root, {"revision": revision, "sha256": spec["day_sha"]}, offline=offline)
        now, now_xml = asof(root, source_law, date.fromisoformat(DAY), offline=offline)
        previous, old_xml = asof(root, source_law, date(2026, 5, 31), offline=offline)
        if (exact["date"] != DAY or exact["amendment"] != "令和八年厚生労働省令第五十三号"
                or now["revision"] != revision or now_xml != raw or now["sha256"] != spec["day_sha"]
                or previous["revision"] != f"{source_law}_20260401_508M60000100054" or previous["sha256"] != spec["older_sha"]):
            raise ValueError("The regulation's pinned before/after date endpoint revisions differ")
        site = referenced_sentence(now_xml, revision, spec)
        before = referenced_sentence(old_xml, previous["revision"], spec)
        if before != site:
            raise ValueError("The reference differs between May 31 and June 1")
        refs.append({k: site[k] for k in ("path", "span", "quote")} |
                    {"revision": revision, "source_sha256": spec["day_sha"], "address": [ARTICLE, "4", ""]})
        out.append({"exact_source": exact, "older_asof": previous, "current_asof": now, "site": site, "older_site": before})
    verify_source_spans(root, refs, explicit_addresses=True)
    return out


def target_projection(raw):
    return xml_article(raw, ARTICLE)


def resolve_target(root, *, offline):
    url = f"{API}/law_revisions/{LAW}?response_format=json"
    path = root / "api" / "history" / f"{LAW}.json"
    if not path.exists() and not offline:
        fetch(url, path)
    records, checksum = catalog(root, LAW)
    rows = [row for row in records if row["amendment_enforcement_date"] == DAY]
    expected = {f"{LAW}_20260601_{act}" for act in AMENDMENTS}
    if (checksum != CATALOGUE_HASH or {r["law_revision_id"] for r in rows} != expected or len(rows) != len(expected)
            or any(r["law_title"] != TITLE or r["current_revision_status"] != "PreviousEnforced"
                   or r["amendment_law_id"] != r["law_revision_id"].rsplit("_", 1)[1] for r in rows)):
        raise ValueError("The Resident Register same-day catalogue differs")
    siblings = []
    for act, checksum in EXACT.items():
        raw, source = xml_record(root, {"revision": f"{LAW}_20260601_{act}", "sha256": checksum}, offline=offline)
        siblings.append({"receipt": source, "article": target_projection(raw)})
    dates = []
    for day, (suffix, expected_hash) in ASOF.items():
        source, raw = asof(root, LAW, date.fromisoformat(day), offline=offline)
        if (source["revision"], source["sha256"]) != (f"{LAW}_{suffix}", expected_hash):
            raise ValueError("The pinned date-specific target reply differs")
        dates.append({"receipt": source, "article": target_projection(raw)})
    original = dates[0]["article"]
    matches = [row for row in dates + siblings if row["article"] == original]
    if len(matches) != len(dates) + len(siblings):
        raise ValueError("Article 30-7 differs across the independent source controls")
    definition, = [u for u in original if u["address"] == ["4"]]
    if f"（以下「{TERM}」という。）" not in definition["text"] or "前項の規定" not in definition["text"]:
        raise ValueError("The observed Article 30-7(4) lacks the expected definition")
    return {"catalogue": {"url": url, "sha256": CATALOGUE_HASH, "same_day": rows}, "missing_revision": MISSING,
            "missing_exact_receipts": [exact_failure(root, MISSING, fmt, offline=offline) for fmt in ("xml", "json")],
            "exact_siblings": siblings, "date_selected": dates, "definition": definition}


def evaluate(root, *, offline):
    selected = {}
    for file, checksum in INPUTS.items():
        raw = file.read_bytes()
        if sha256(raw).hexdigest() != checksum:
            raise ValueError("The pinned target-first acquisition evidence differs")
        failures = [r for r in json.loads(raw) if "error" in r]
        selected[file] = [r for r in failures if r["revision"] == MISSING]
        if file == RETRY and selected[file] != failures:
            raise ValueError("The repeat target acquisition contains a different unresolved cohort")
    if selected[BATCH] != selected[RETRY] or len(selected[RETRY]) != 1 or selected[RETRY][0]["error"] != "HTTP Error 404: Not Found":
        raise ValueError("The repeated failed exact request is missing from the fixed acquisition")
    return {"status": "same-day-official-selected-address-present-exact-candidate-unavailable", "asof": DAY,
            "inputs": {p.as_posix(): h for p, h in INPUTS.items()}, "batch_exact_failure": selected[RETRY][0],
            "publications": publications(root, offline=offline), "sources": source_sites(root, offline=offline),
            "target": resolve_target(root, offline=offline), "legal_applicability": "unverified",
            "limits": ["Both quoted clauses refer to the definition for a local exception and are present before and after the recorded Ministry Order 53 date.",
                       "The unavailable Act 96 exact body remains unavailable. Date-selected and two independent same-day exact XML receipts establish the observed address and wording.",
                       "Reviewed amendments target schedules of the Resident Register Act. Consequences for separately authorised information provision and individual situations are unverified.",
                       "The Ministry's June 1 notice dates Act 96 Article 6 and Ministry Order 53. House commencement item 4 assigns Article 6 and supplementary Articles 32 and 33 the same commencement date. The Cabinet Order 397 body was unavailable from the tested e-Gov endpoint."]}


def generate(report):
    ids = {}
    for kind in ("before-and-after-source-spans", "independent-target-address-and-wording"):
        b = {"kind": kind, "report_sha256": sha256(json_bytes(report)).hexdigest()}
        ids[sha256(json_bytes(b)).hexdigest()] = b
    source_id, target_id = ids
    target = report["target"]

    def source(row):
        left, right = row["site"]["span"]
        return (f"⟨{lean_string(row['site']['text'])}, {lean_string(row['older_site']['text'])}, "
                f"{left}, {right}, {lean_string(row['site']['quote'])}⟩")

    def article(row):
        return lean_list(row["article"], lambda unit: f"({lean_list(unit['address'], lean_string)}, {lean_string(unit['text'])})")

    observations = target["date_selected"] + target["exact_siblings"]
    return f"""namespace {NAMESPACE}
set_option maxRecDepth 8192

private structure SourceSpan where
  text : String
  earlier : String
  start : Nat
  stop : Nat
  quote : String

private def sameSpan (r : SourceSpan) : Bool :=
  (r.text == r.earlier) && (((r.text.toList.drop r.start).take (r.stop - r.start)) == r.quote.toList)

theorem cert_{source_id} :
  ({lean_list(report['sources'], source)} : List SourceSpan).all sameSpan = true := rfl
#print axioms cert_{source_id}

private def original : List (List String × String) := {article(observations[0])}

theorem cert_{target_id} :
  ({lean_list(observations, article)} : List (List (List String × String))).all (· == original) = true ∧
  original[3]? = some (["4"], {lean_string(target['definition']['text'])}) := ⟨rfl, rfl⟩
#print axioms cert_{target_id}

end {NAMESPACE}
""".encode(), ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, offline=args.offline)
    raw = json_bytes(report)
    proof, ids = generate(report)
    manifest = json_bytes({"bindings": ids, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(proof).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artefacts = ((REPORT, raw), (LEAN, proof), (MANIFEST, manifest))
    if args.verify and any(path.read_bytes() != data for path, data in artefacts):
        raise ValueError("The Resident Register replay differs from the retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / LEAN.name
        path.write_bytes(proof)
        valid, log = check(path, ids, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(log)
    if not args.verify:
        for path, content in artefacts:
            write_atomic(path, content)
    print("Two source spans, six matching address observations, one unavailable exact version and two axiom-free Lean certificates")


if __name__ == "__main__":
    main()
