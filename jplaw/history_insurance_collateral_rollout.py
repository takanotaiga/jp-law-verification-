"""Audit the two missing 2026-05-25 insurance revisions and the enacted collateral amendment."""

import argparse
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from .amendment_graph import numbered_footprint
from .asof_probe import archive_asof, asof_urls, has_asof_archive, inspect_response, read_asof_body
from .dated_enactment import xml_record
from .enactments import house_document
from .history_cessation import catalog
from .ndl_history import lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


ACT = "506AC0000000052"
LATER_ACT = "508AC0000000031"
FIRST_DAY = date(2026, 5, 25)
DISPLAY_DAY = date(2026, 6, 5)
WINDOW = [FIRST_DAY + timedelta(days=i) for i in range((DISPLAY_DAY - FIRST_DAY).days)]
BASELINE = Path("evidence/history-national-first-unprioritized-batch.json")
RETRY = Path("evidence/history-national-first-unprioritized-retry.json")
INPUTS = {
    BASELINE: "466c3011b16be260f0c3893cc0dba735de0784bd94dd5e22afc202d675a45d86",
    RETRY: "6b453fcdf45fca59cf6d27f3976d1b326ad03fe366b6598df64ee401bca38b78",
}
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
ACT52_PAGE = ("21320240614052.htm", "bb48e140b6b2c3017b054e0f8755bd54e7b81a585d589261db23122127416c65")
ACT31_PAGE = ("22120260605031.htm", "631d995ad28b995196f3289d10968bc8c31c2812865f209aa4a870632a03c647")
FSA = "https://www.fsa.go.jp/news/r7/sonota/20260518/20260518.html"
FSA_HASH = "56922ecc7db30dc742a06455cedcf41a9e0547148ffff78e8aae011e8bc28892"
FSA_STATEMENT = "令和８年５月25日、「事業性融資の推進等に関する法律」が施行され、事業の将来性に基づく融資（事業性融資）を進めるにあたっての有用な選択肢である企業価値担保権が導入されます。"
ERRORS = {"xml": "fefd684fee5333e34334eb16224948faf42e89e6a246164cf62aaaebf99c02c6",
          "json": "5f8822968e4d74d1df85262fe2089a0391bcb525c5cf1def661028a21a172ead"}
NOT_FOUND_URL = "https://laws.e-gov.go.jp/sorry/404-notfound.html"
NOT_FOUND_HASH = "94c034233f798876c8b58d33665da2c71edae4b2d157166e33e543420fdb7f75"
COMPANY_VALUE = "企業価値担保権の実行手続の開始があったとき。"
AUCTION = "競売の開始があったとき。"
BODY_ORDER = ("5", "6")
SPECS = {
    "211AC0000000070": {
        "article": "172", "supplement": 28, "name": "健康保険法", "number": "大正十一年法律第七十号",
        "house": ("DA01356", "DB01359"), "later": (("CA00003", "CA00071"), ("CA00071", "CB00282"), ("DA00907", "DA00910")),
        "instruction": "第百七十二条中「すべて」を「全て」に改め、同条第一号中ホをヘとし、ニの次に次のように加える。",
        "catalogue": "ba51db98f706ec7892150f4c0a2e30b46207c68a8f12490e105733bd7dd1d90b",
        "start": ("20260401_507AC0000000087", "e618c5417a4c5defb1cc841b84efaeae043b4556af47557f59ec96b9486b9f53"),
        "end": "4ab2f0e6ef1d3a7bd0862ed9429b4342eceb0900181ec5cecd627430f368907e",
        "earlier": "2c9249718ed9f6d03e8a7ed4159d9ac8f226838e22a2a6f9fe5bfc22afbb6a9b",
    },
    "314AC0000000073": {
        "article": "131", "supplement": 29, "name": "船員保険法", "number": "昭和十四年法律第七十三号",
        "house": ("DA01360", "DB01363"), "later": (("CA00283", "CA00297"), ("CA00297", "CB00360")),
        "instruction": "第百三十一条第一項中「すべて」を「全て」に改め、同項第一号中ホをヘとし、ニの次に次のように加える。",
        "catalogue": "f90a6bf213c6c6b2f925a3fe3a4af51b91aa3131d5a25094b4ca33e2ec1f7077",
        "start": ("20260401_507AC0000000080", "8148ccb2b794d1ade26f7c94120fcfe3f1682ab3bebfbeb490db195b36014f19"),
        "end": "d331c9b344c15f7d746cda5dad02b464d70ee95ddf3bfdb0e97858baf15865bc",
        "earlier": "2cce165ab22166d8a575cfa69e0ba6524fb6ba6064c5f27ab60423ce7506670d",
    },
}
NAMESPACE = "JPVerify.InsuranceCollateralRollout"
REPORT = Path("evidence/history-insurance-collateral-rollout.json")
MANIFEST = Path("evidence/history-insurance-collateral-rollout-certificates.json")
LEAN = Path("evidence/cases/InsuranceCollateralRolloutCertificates.lean")


def exact_failure(root, revision, response_format, *, offline):
    uri = f"{API}/law_data/{revision}?response_format={response_format}"
    path = root / "api" / "historical-gap" / revision / f"exact-{response_format}.json"
    if path.exists():
        response = json.loads(path.read_bytes())
        raw = b64decode(response["raw_base64"], validate=True)
        if response["url"] != uri:
            raise ValueError("The exact revision error receipt differs")
        status, final = response["status"], response["final_url"]
    elif offline:
        raise ValueError(f"Missing exact-revision failure receipt: {revision} {response_format}")
    else:
        try:
            with urlopen(uri, timeout=30) as reply:
                status, final, raw = reply.status, reply.geturl(), reply.read()
        except HTTPError as error:
            with error:
                if error.code != 404:
                    raise
                status, final, raw = error.code, error.geturl(), error.read()
    checksum = sha256(raw).hexdigest()
    if (status, final, checksum) == (404, uri, ERRORS[response_format]):
        body = raw.decode()
        form = "structured-404004"
    elif (status, final, checksum) == (200, NOT_FOUND_URL, NOT_FOUND_HASH):
        body = "ご利用のページが見つかりません｜e-Gov"
        if f"<title>{body}</title>" not in raw.decode():
            raise ValueError("The official HTML error display has an unexpected title")
        form = "redirect-to-official-not-found-html"
    else:
        raise ValueError(f"The former failed exact revision now returned an unreviewed response: {uri} {status} {final}")
    if not path.exists():
        write_atomic(path, json_bytes({"url": uri, "status": status, "final_url": final, "raw_base64": b64encode(raw).decode("ascii")}))
    return {"url": uri, "status": status, "final_url": final, "response_format": response_format, "sha256": checksum,
            "archive": path.relative_to(root).as_posix(), "body": body, "form": form}


def official_sources(root, *, offline):
    publications = [house_document(root, HOUSE + name, expected=checksum, offline=offline, expanded_layout=True)
                    for name, checksum in (ACT52_PAGE, ACT31_PAGE)]
    notice = root / "official" / "fsa" / (sha256(FSA.encode()).hexdigest() + ".html")

    def verify(candidate):
        if digest(candidate) != FSA_HASH:
            raise ValueError("The official FSA commencement notice differs")
        text = candidate.read_text(encoding="utf-8")
        exact = [unescape(re.sub(r"<[^>]+>", "", value)).strip()
                 for value in re.findall(r"<p\b[^>]*>(.*?)</p>", text, re.DOTALL)]
        if exact.count(FSA_STATEMENT) != 1:
            raise ValueError("The FSA notice no longer names Act 52 and its commencement date")

    if not notice.exists():
        if offline:
            raise ValueError("Missing FSA commencement notice")
        fetch(FSA, notice, verify)
    verify(notice)
    order = lookup(root, "令和7年政令第242号", offline=offline)
    authority, = order["matches"]
    if (authority["ndl_id"] != "0000168688" or authority["promulgated"] != "2025-07-02"
            or authority["title"] != "事業性融資の推進等に関する法律の施行期日を定める政令"):
        raise ValueError("The National Diet Library commencement-order registration differs")
    enacted = publications[0][0]
    general = enacted.section("DA01288", "DB01291")
    if (len(general) != 3 or general[1][1] != "一　附則第四十八条の規定　公布の日"
            or not general[0][1].startswith("第一条　この法律は、公布の日から起算して二年六月を超えない範囲内において政令で定める日")
            or not general[2][1].startswith("二　附則第九条から第二十五条までの規定　")):
        raise ValueError("The Act 52 commencement exceptions differ")
    return publications, {"act_52": publications[0][1], "act_31": publications[1][1], "commencement_clause": general,
                          "fsa": {"url": FSA, "archive": notice.relative_to(root).as_posix(), "sha256": FSA_HASH,
                                  "statement": FSA_STATEMENT, "reported_day": FIRST_DAY.isoformat()},
                          "cabinet_order_index": {"lookup": order["search"], "identity": authority}}


def article_values(units):
    return [(row["address"], row["text"]) for row in units]


def printed_subitems(raw, revision, article, labels):
    law = api_law(raw, revision)
    owner, = [node for node in law.find("LawBody/MainProvision").iter("Article") if node.get("Num") == article]
    items = owner.findall("./Paragraph[@Num='1']/Item[@Num='1']/Subitem1")
    actual = [(node.get("Num"), node.findtext("Subitem1Title")) for node in items]
    if actual != list(zip(map(str, range(1, len(labels) + 1)), labels, strict=True)):
        raise ValueError("The physical XML labels do not match the ordered printed kana")
    return [label for _, label in actual]


def apply_published_change(units, directive, expected):
    if directive != expected:
        raise ValueError("Original amendment instruction differs")
    values = article_values(units)
    lead, = [text for addr, text in values if addr == ["1"]]
    prior, = [text for addr, text in values if addr == ["1", "1", BODY_ORDER[0]]]
    if (lead.count("すべて") != 1 or "全て" in lead or prior != AUCTION or any(text == COMPANY_VALUE for _, text in values)
            or any(addr == ["1", "1", BODY_ORDER[1]] for addr, _ in values)):
        raise ValueError("The XML starting article cannot receive the exact House instruction")
    updated = []
    for address, text in values:
        if address == ["1"]:
            updated.append((address, text.replace("すべて", "全て", 1)))
        elif address == ["1", "1", BODY_ORDER[0]]:
            updated.extend([(address, COMPANY_VALUE), (["1", "1", BODY_ORDER[1]], text)])
        else:
            updated.append((address, text))
    left, right = lead.split("すべて")
    return updated, {"lead_before_token": left, "lead_after_token": right, "inserted": COMPANY_VALUE, "moved": prior}


def asof(root, law, day, *, offline, recorded=None):
    when = day.isoformat()
    if recorded is not None:
        canonical, alternate = asof_urls(law, when)
        origin = recorded["url"]
        if (recorded["asof"] != when or origin not in (canonical, alternate)
                or not recorded["revision"].startswith(law + "_") or not re.fullmatch(r"[a-f0-9]{64}", recorded["sha256"])):
            raise ValueError(f"Invalid recorded official date-response receipt: {law} {when}")
        path = root / "api/asof-text" / law / f"{when}.xml"
        if origin == alternate and not offline and not has_asof_archive(path):
            def validated_response(candidate):
                raw = candidate.read_bytes()
                if (inspect_response(raw, law), sha256(raw).hexdigest()) != (recorded["revision"], recorded["sha256"]):
                    raise ValueError(f"Recorded official route returned a different edition or SHA-256: {law} {when}")
                return raw

            with TemporaryDirectory() as directory:
                target = Path(directory) / path.name
                fetch(origin, target, validated_response)
                archive_asof(path, validated_response(target), origin, canonical)

    raw, revision, origin = read_asof_body(root, law, day, offline=offline)
    receipt = {"revision": revision, "asof": when, "url": origin, "sha256": sha256(raw).hexdigest()}
    if recorded is not None and receipt != recorded:
        raise ValueError(f"Date-response provenance mismatch for {law} {when}: recorded {recorded['url']} "
                         f"({recorded['revision']}, {recorded['sha256']}), found {origin} ({revision}, {receipt['sha256']})")
    return receipt, raw


def reviewed_target(root, law, spec, docs, retry, *, offline, recorded=None):
    expected_id = f"{law}_20260525_{ACT}"
    url = f"{API}/law_revisions/{law}?response_format=json"
    path = root / "api" / "history" / f"{law}.json"
    if not path.exists() and not offline:
        fetch(url, path)
    records, checksum = catalog(root, law)
    named, = [row for row in records if row["law_revision_id"] == expected_id]
    if (checksum != spec["catalogue"] or named["current_revision_status"] != "PreviousEnforced"
            or named["amendment_law_id"] != ACT or named["amendment_enforcement_date"] != FIRST_DAY.isoformat()
            or retry["history_sha256"] != checksum):
        raise ValueError("The exact failed row differs from its authenticated catalogue identity")
    failures = [exact_failure(root, expected_id, kind, offline=offline) for kind in ERRORS]
    (original, _), (later, _) = docs
    block = original.section(*spec["house"])
    if (len(block) != 3 or f"{spec['name']}（{spec['number']}）の一部を次のように改正する。" not in block[0][1]
            or block[2][1] != "ホ　" + COMPANY_VALUE):
        raise ValueError("The House supplementary edit is outside its expected statutory scope")
    (first, old_raw) = asof(root, law, FIRST_DAY - timedelta(days=1), offline=offline)
    last, new_raw = asof(root, law, DISPLAY_DAY, offline=offline)
    if ((first["revision"], first["sha256"]) != (law + "_" + spec["start"][0], spec["start"][1])
            or (last["revision"], last["sha256"]) != (f"{law}_20260605_{LATER_ACT}", spec["end"])):
        raise ValueError("The pinned surrounding date endpoint revisions differ")
    if recorded is not None and [row["asof"] for row in recorded] != [day.isoformat() for day in WINDOW]:
        raise ValueError(f"The retained date-response window is incomplete or reordered: {law}")
    if recorded is None:
        recorded = [None] * len(WINDOW)
    with ThreadPoolExecutor(max_workers=4) as executor:
        window = list(executor.map(lambda day, row: asof(root, law, day, offline=offline, recorded=row)[0], WINDOW, recorded))
    if any((row["revision"], row["sha256"]) != (first["revision"], first["sha256"]) for row in window):
        raise ValueError("At least one window response differs from the old April body")
    old_units, new_units = xml_article(old_raw, spec["article"]), xml_article(new_raw, spec["article"])
    old_kana = printed_subitems(old_raw, first["revision"], spec["article"], "イロハニホ")
    new_kana = printed_subitems(new_raw, last["revision"], spec["article"], "イロハニホヘ")
    updated, transform = apply_published_change(old_units, block[1][1], spec["instruction"])
    if updated != article_values(new_units):
        raise ValueError("The complete later article differs from the independently applied 2024 edit")
    initial_raw, initial = xml_record(root, {"revision": f"{law}_20240614_{ACT}", "sha256": spec["earlier"]}, offline=offline)
    initial_units = xml_article(initial_raw, spec["article"])
    if article_values(initial_units) != article_values(old_units):
        raise ValueError("The publication-day comparison itself includes a different target article")
    scopes = []
    for start, stop in spec["later"]:
        section = later.section(start, stop)
        footprint = numbered_footprint(section[1:], [])
        if footprint.reaches(int(spec["article"])):
            raise ValueError("The 2026 Act's main amendment clause might reach the protected article")
        scopes.append({"start": start, "stop": stop, "heading": section[0][1], "paragraphs": len(section),
                       "candidate_articles": list(footprint.articles), "candidate_ranges": [list(pair) for pair in footprint.ranges]})
    return {"law": law, "article": spec["article"], "missing_revision": expected_id,
            "catalogue": {"url": url, "sha256": checksum, "row": named}, "exact_failures": failures, "batch_retry": retry,
            "house_supplement": spec["supplement"], "house_edit": block, "later_act_target_amendment_scopes": scopes,
            "publication_date_edition": {"source": initial, "article": initial_units},
            "old_control": {**first, "article": old_units, "numbered_item_1_labels": old_kana},
            "reported_window": window, "changed_control": {**last, "article": new_units, "numbered_item_1_labels": new_kana},
            "transform": transform,
            "status": "exact-body-unavailable-and-date-endpoint-retains-pre-amendment-article"}


def parent_schedule(root, *, offline):
    days = ("2024-06-14", "2026-05-24", "2026-05-25", "2027-12-05", "2028-06-13")
    ids = ("20240614_000000000000000", "20250606_507AC0000000057", "20260525_000000000000000",
           "20271205_507AC0000000057", "20280613_000000000000000")
    url = f"{API}/law_revisions/{ACT}?response_format=json"
    path = root / "api" / "history" / f"{ACT}.json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, checksum = catalog(root, ACT)
    if checksum != "7517f077ae4d2174905252ce6e59d0b50ee954b97b3c2e39621065af66d30e76":
        raise ValueError("The dated catalogue of the amending Act differs")
    by_revision = {row["law_revision_id"]: row for row in rows}
    observed = []
    for day, value in zip(days, ids, strict=True):
        provenance, raw = asof(root, ACT, date.fromisoformat(day), offline=offline)
        if provenance["revision"] != ACT + "_" + value:
            raise ValueError("Unexpected date-selected revision of the amending Act")
        body = api_law(raw, provenance["revision"])
        supplement = body.find("./LawBody/SupplProvision")
        articles = [int(a.attrib["Num"]) for a in supplement if a.tag == "Article"]
        if 28 in articles or 29 in articles:
            raise ValueError("The amending Act's date-selected supplementary projection now exposes the reviewed edits")
        scheduled = day > DISPLAY_DAY.isoformat()
        metadata = ET.fromstring(raw).find("revision_info")
        catalogue = by_revision[provenance["revision"]]
        status = metadata.findtext("current_revision_status")
        if status != catalogue["current_revision_status"] or (status == "UnEnforced") != scheduled:
            raise ValueError("The scheduled-stage classification disagrees with the dated edition metadata")
        observed.append({**provenance, "status": "scheduled-date-projection" if scheduled else "observed-at-queried-date",
                         "xml_current_revision_status": status, "xml_enforcement_date": metadata.findtext("amendment_enforcement_date"),
                         "catalogue_enforcement_date": catalogue["amendment_enforcement_date"], "first_supplement_article_numbers": articles})
    return {"catalogue": {"url": url, "sha256": checksum}, "observations": observed}


def evaluate(root, *, offline, recorded=None):
    sources = {}
    for path, expected in INPUTS.items():
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("The fixed unprioritized national acquisition inputs differ")
        sources[path] = {r["revision"]: r for r in json.loads(raw) if "error" in r}
    retry = sources[RETRY]
    missing = {f"{law}_20260525_{ACT}" for law in SPECS}
    if retry.keys() != missing or any(retry[r] != sources[BASELINE][r] or retry[r]["error"] != "HTTP Error 404: Not Found" for r in missing):
        raise ValueError("The first national retry's persistent failure cohort differs")
    docs, authority = official_sources(root, offline=offline)
    windows = {}
    if recorded is not None:
        windows = {target["law"]: target["reported_window"] for target in recorded["targets"]}
        if windows.keys() != SPECS.keys() or len(recorded["targets"]) != len(SPECS):
            raise ValueError("The retained date-response evidence does not bind both target laws uniquely")
    targets = [reviewed_target(root, law, spec, docs, retry[f"{law}_20260525_{ACT}"], offline=offline,
                               recorded=windows.get(law)) for law, spec in SPECS.items()]
    return {"inputs": {p.as_posix(): checksum for p, checksum in INPUTS.items()}, "authority": authority,
            "parent_schedule": parent_schedule(root, offline=offline), "targets": targets,
            "summary": {"exact_unavailable": len(targets), "lagging_date_responses": sum(len(t["reported_window"]) for t in targets),
                        "first_observed_changed_display": DISPLAY_DAY.isoformat(), "reported_commencement": FIRST_DAY.isoformat()},
            "legal_applicability": "unverified",
            "limits": ["The HTTP evidence concerns the exact named revisions and date-selected consolidated displays. The two missing full bodies remain unavailable.",
                       "The complete affected article can be replayed from the earlier law and the enacted instructions. The sources do not establish the edition or enforceability of every provision in the requested historical body.",
                       "The reviewed later Act amendment clauses for these laws exclude these article numbers. The published 2024 edits reproduce every unit of the June comparison articles.",
                       "The National Diet Library confirms the Cabinet Order identity. The documented date is drawn from the regulator's official commencement notice and the Act's own observed revision together with the promulgated general rule."]}


def generate(report):
    ids, sections = {}, []

    def unit(row):
        address = lean_list(row["address"], str)
        return f"({address}, {lean_string(row['text'])})"

    def hidden(row):
        return f"({row['asof'].replace('-', '')}, {lean_string(row['revision'])}, {lean_string(row['sha256'])})"

    for i, row in enumerate(report["targets"]):
        bind = {"kind": "exact-article-replay-and-old-date-response-equality", "law": row["law"],
                "report_sha256": sha256(json_bytes(report)).hexdigest()}
        identifier = sha256(json_bytes(bind)).hexdigest()
        ids[identifier] = bind
        before, after = (row[k] for k in ("old_control", "changed_control"))
        transform = row["transform"]
        left, right, news = (lean_string(transform[k]) for k in ("lead_before_token", "lead_after_token", "inserted"))
        start = report["summary"]["reported_commencement"].replace("-", "")
        end = report["summary"]["first_observed_changed_display"].replace("-", "")
        calendar = lean_list(WINDOW, lambda value: value.strftime("%Y%m%d"))
        sections.append(f"""
private def earlier{i} : List (List Nat × String) := {lean_list(before['article'], unit)}
private def changed{i} : List (List Nat × String) := {lean_list(after['article'], unit)}
private def window{i} : List (Nat × String × String) := {lean_list(row['reported_window'], hidden)}

theorem cert_{identifier} :
  replay {left} {right} {news} earlier{i} = changed{i} ∧
  window{i}.map Prod.fst = {calendar} ∧
  window{i}.all
    (fun entry => ({start} ≤ entry.1) && (entry.1 < {end}) &&
      (entry.2.1 == {lean_string(before['revision'])}) && (entry.2.2 == {lean_string(before['sha256'])})) = true :=
  ⟨rfl, rfl, rfl⟩
#print axioms cert_{identifier}
""")
    return (f"""namespace {NAMESPACE}
set_option maxRecDepth 8192

private def replay (left right newItem : String) (rows : List (List Nat × String)) : List (List Nat × String) :=
  rows.flatMap fun (address, text) =>
    if address == [1] && text == left ++ "すべて" ++ right then
      [([1], left ++ "全て" ++ right)]
    else if address == [1, 1, 5] then
      [([1, 1, 5], newItem), ([1, 1, 6], text)]
    else [(address, text)]
""" + "".join(sections) + f"\nend {NAMESPACE}\n").encode(), ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    retained = REPORT.read_bytes() if args.verify else None
    report = evaluate(args.data, offline=args.offline, recorded=json.loads(retained) if retained is not None else None)
    raw = json_bytes(report)
    proof, ids = generate(report)
    manifest = json_bytes({"bindings": ids, "report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(proof).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    outputs = ((REPORT, raw), (LEAN, proof), (MANIFEST, manifest))
    if args.verify and (retained != raw or any(path.read_bytes() != value for path, value in outputs[1:])):
        raise ValueError("The insurance rollout evidence differs from the retained output")
    with TemporaryDirectory() as directory:
        path = Path(directory) / LEAN.name
        path.write_bytes(proof)
        valid, log = check(path, ids, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(log)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print("Two exact variants unavailable, 22 older date responses, two exact affected-article replays and two axiom-free certificates")


if __name__ == "__main__":
    main()
