"""Replay five historical employment-mediation references against official sources."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .asof_probe import inspect_response
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_lookup import cessation_at, date_candidates
from .history_source_absence_audit import catalogue, projection, sha, source_reference, unique_address
from .ndl_history import announcement_date
from .source import API, fetch, json_bytes, write_atomic


TARGET = "335AC0000000123"
TARGET_NO = "昭和三十五年法律第百二十三号"
TARGET_TITLE = "障害者の雇用の促進等に関する法律"
SOURCE = "343AC1000000089"
SOURCE_NO = "昭和四十三年法律第八十九号"
SOURCE_TITLE = "社会保険労務士法"
ADDRESS = ("74_7", "1", "")
CITE = TARGET_NO + "）第七十四条の七第一項"
INSERTED = f"{TARGET_TITLE}（{CITE}、"
PATH = ("/Law[1]/LawBody[1]/MainProvision[1]/Chapter[1]/Article[3]"
        "/Paragraph[1]/Item[4]/ItemSentence[1]/Sentence[1]")
SPAN = (88, 113)
SOURCE_REVISIONS = (
    ("20160401_425AC0000000046", "35afceb149298087c0a62e23934bf4020210ea272687064b0a16cdea40da614e"),
    ("20160401_426AC0000000069", "97a2bbd64812e6176bc8f16b63288fdd19e57048e2edc18c6917e41199912989"),
    ("20160401_427AC0000000017", "92678a00512e128e7c8229c110e05caaf4205a8c80e0cb836466d9b05bb862b3"),
    ("20160401_427AC0000000064", "220965d39ae805aae3107636cc35267367bdc21d380b13c0a725bb424027da6b"),
    ("20170531_429AC0000000041", "f1e116ae13a8fca0090a97ef7b10e25a3492ee18277649ef30d4b3ae4c1ef423"),
)
SAME_DAY = (
    ("20160401_425AC0000000046", "230a51e6e37a730503236a796c1f7cce134bbb4f2543592447ca122fe74ede86"),
    ("20160401_426AC0000000069", "580b0a3808d71e689d9552e34c48866e3eaf689ff0343adefe797240f2928bdf"),
    ("20160401_427AC0000000017", "f7c163ab436529cc0b7424f697f3891e84016d62be228416a0affec149dcf48f"),
)
ASOF = (
    ("2016-04-01", None, "e5425e1395f3a362aebfff0390b1e8cb7b396b2b3090f6cbaf5b6ec6c46c377d"),
    ("2017-04-01", *SAME_DAY[-1]),
    ("2017-05-31", *SAME_DAY[-1]),
    ("2017-06-02", "20170602_429AC0000000045", "74de65624acb75143c0369e43d69ae2da11419a9ec6a58271395f42bfd784d4a"),
    ("2018-04-01", "20180401_425AC0000000046", "c80419073c7ac27a59b58211fa49cbccb4ba98892d976c785f05236868c30631"),
)
CATALOGUE_SHA = "0612fc615e63e7094ad3a3680a16ff3a1375184b3378ada446d9aeb8507a2c0c"
HOUSE = "https://www.shugiin.go.jp/{}/itdb_housei.nsf/html/housei/{}.htm"
PUBLICATIONS = (
    ("平成25年法律第46号", "internet", "18320130619046",
     "4214fa26cf6c44a5ab785d0f6f1b92b6d419787ce4a0c6bdbb47834d974a3ccf",
     ("CA00056", "CA00057", "CA00066", "CA00067", "CA00068", "CA00069", "CA00071",
      "DA00087", "DA00089", "DB00092", "DA00093", "DA00099", "DA00100")),
    ("平成26年法律第67号", "internet", "18620140613067",
     "0e014f403a9a590dff9736bb98d6b3de3361b6b249a6d7f0a80ea54ac9943e9b",
     ("CA01155", "CA01158")),
    ("平成26年法律第69号", "Internet", "18620140613069",
     "6b42c295f68bc1a878643df6e4936309b02920364ac357adcb99e9d99d297e93",
     ("CA01286", "CA01287", "CA01288", "CA01289", "CA01290", "CA01336", "CA01337")),
    ("平成27年法律第17号", "internet", "18920150507017",
     "a62cd7915ba2eeeec81099bfa867fd787f97c778d43e9f7dcf110e1607f515b1",
     ("DA00186", "DA00187", "DA00200", "DA00201", "DA00202")),
    ("平成29年法律第45号", "internet", "19320170602045",
     "4895cef8bb4280d64382ce552bc651870b54037ce63b94305afe71c1b6feb5f9",
     ("CA00881", "CA00882", "CB00883", "CA00884")),
)
EVIDENCE = Path("evidence/employment-mediation-history.json")


def read_http_reply(path, url, expected, status, *, offline):
    def validate(raw):
        if sha(raw) != expected or b"<!DOCTYPE" in raw.upper():
            raise ValueError(f"Archived response differs from the official material: {url}")
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        if status == 200:
            fetch(url, path, lambda candidate: validate(candidate.read_bytes()))
        else:
            try:
                with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=90):
                    raise ValueError(f"The historical date restriction did not replay: {url}")
            except HTTPError as error:
                with error:
                    if error.code != status:
                        raise
                    write_atomic(path, validate(error.read()))
    return validate(path.read_bytes())


def source_case(root, spec, *, offline):
    suffix, digest = spec
    record = source_reference(root, {"revision": f"{SOURCE}_{suffix}", "source_sha256": digest,
                                     "path": PATH, "span": list(SPAN), "quote": CITE,
                                     "address": list(ADDRESS)}, TARGET_NO, offline=offline)
    meta = record["source"]["metadata"]
    ancestry = {node["kind"]: node["number"] for node in record["ancestry"]}
    if (meta["law_number"] != SOURCE_NO or meta["law_title"] != SOURCE_TITLE
            or tuple(ancestry.get(k) for k in ("Article", "Paragraph", "Item")) != ("2", "1", "1_4")
            or "並びに" + INSERTED not in record["source_text"]):
        raise ValueError("The operative citing clause differs from the published insertion")
    return {**record, "asof": meta["amendment_enforcement_date"], "legal_applicability": "unverified"}


def inspect_target(raw, revision):
    if inspect_response(raw, TARGET) != revision:
        raise ValueError("Target API selected a different official revision")
    metadata, nodes, texts = projection(raw, revision)
    if (metadata["law_number"] != TARGET_NO or metadata["law_title"] != TARGET_TITLE
            or not metadata["main_provision"]["structural_units"]):
        raise ValueError("Target XML has no comparable principal portion")
    # Retain elsewhere-numbered, hidden, or quoted occurrences separately from active main paths.
    all_articles = [{"path": path, "deleted": bool(flags[0]), "hidden": bool(flags[1]),
                     "quoted": bool(flags[2])}
                    for path, (kind, number, *flags) in nodes.items() if kind == "Article" and number == ADDRESS[0]]
    article_paths = address_paths(nodes, (ADDRESS[0], "", ""))
    paths = address_paths(nodes, ADDRESS)
    if (article_paths or all_articles) and len(paths) != 1:
        raise ValueError("An ambiguous or nonoperative numbered article requires separate classification")
    witness = unique_address((nodes, texts), ADDRESS) if paths else None
    return {"revision": revision, "metadata": metadata, "article_occurrences": all_articles,
            "principal_article_paths": article_paths, "paths": paths, "target_witness": witness,
            "status": "address-present" if paths else "address-absent"}


def target_replies(root, *, offline):
    cache = root / "api/employment-mediation"
    exact, dates = [], []
    for suffix, digest in SAME_DAY:
        revision = f"{TARGET}_{suffix}"
        url = f"{API}/law_data/{revision}?response_format=xml"
        path = cache / f"{revision}.xml"
        raw = read_http_reply(path, url, digest, 200, offline=offline)
        exact.append({**inspect_target(raw, revision), "url": url, "sha256": digest,
                      "archive": str(path.relative_to(root)), "http_status": 200})
    for day, suffix, digest in ASOF:
        url = f"{API}/law_data/{TARGET}?asof={day}&response_format=xml"
        path = cache / f"asof-{day}.xml"
        status = 400 if suffix is None else 200
        raw = read_http_reply(path, url, digest, status, offline=offline)
        if suffix:
            witness = inspect_target(raw, f"{TARGET}_{suffix}")
        else:
            error = ElementTree.fromstring(raw)
            code, message = error.findtext("code"), error.findtext("message")
            if (error.tag, code, message) != ("ErrorInfo", "400044", "法令の時点（asof）には2017-04-01以降を指定してください。"):
                raise ValueError("Date failure does not establish the official API's minimum date")
            witness = {"status": "date-outside-api-range", "code": code, "message": message}
        dates.append({**witness, "asof": day, "url": url, "sha256": digest,
                      "archive": str(path.relative_to(root)), "http_status": status})
    return exact, dates


def publications(root, *, offline):
    result = []
    for number, route, page, digest, anchors in PUBLICATIONS:
        document, source = house_document(root, HOUSE.format(route, page), expected=digest, offline=offline,
                                          expanded_layout=True)
        paragraphs = dict(document.paragraphs[document.at(anchor)] for anchor in anchors)
        result.append({"law_number": number, "source": source, "paragraphs": paragraphs})
    return result


def commencement(original):
    clause = original["DA00089"]
    provision, marker, when = clause.rpartition("　")
    if (original["CA00056"] != "第三章の次に次の一章を加える。"
            or not original["CA00068"].startswith("第七十四条の七　")
            or original["DA00099"] != f"第六条　{SOURCE_TITLE}（{SOURCE_NO}）の一部を次のように改正する。"
            or original["DA00100"] != f"第二条第一項第一号の四中「並びに」の下に「{INSERTED}」を加える。"
            or not original["DA00087"].endswith("当該各号に定める日から施行する。")
            or not marker or not provision.startswith("二　")
            or "第三章の次に一章を加える改正規定" not in provision
            or not provision.endswith("附則第三条、第六条及び第八条の規定")
            or announcement_date(when) != "2016-04-01"):
        raise ValueError("Published inclusion and commencement are not established")
    return {"source_insertion_anchor": "DA00100", "target_insertion_anchor": "CA00068",
            "commencement_anchor": "DA00089", "stated_commencement": announcement_date(when),
            "transition_anchor": "DA00093",
            "transition_observation": "The cited insertion is in Supplementary Article 6. Supplementary Article 3 separately preserves existing pending conciliation cases."}


def evaluate(root, *, offline):
    cases = [source_case(root, spec, offline=offline) for spec in SOURCE_REVISIONS]
    exact, dates = target_replies(root, offline=offline)
    path = root / "api" / "history" / f"{TARGET}.json"
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(f"{API}/law_revisions/{TARGET}?response_format=json", path)
    raw = path.read_bytes()
    if sha(raw) != CATALOGUE_SHA:
        raise ValueError("The official revision catalogue differs from the pinned material")
    history = json.loads(raw)["revisions"]
    candidate_ids = [r["revision"] for r in exact]
    grouped_dates = {}
    for case in cases:
        day = date.fromisoformat(case["asof"])
        candidates = date_candidates(history, day)["latest_dated_candidates"]
        if candidates != candidate_ids or cessation_at(history, day, candidates):
            raise ValueError("Unexpected same-day candidate inventory or cessation event")
        dated = next(r for r in dates if r["asof"] == case["asof"])
        result = "target-present-in-date-selected-body" if dated.get("paths") else "date-api-unavailable-candidates-disagree"
        case.update(same_day_candidates=candidates, missing_candidate=candidate_ids[0], disposition=result,
                    selected_revision=dated.get("revision"))
        grouped_dates[case["asof"]] = result

    print_sources = publications(root, offline=offline)
    original = print_sources[0]["paragraphs"]
    publication = commencement(original)
    paragraph = original["CA00068"].partition("　")[2]
    if [r["status"] for r in exact] != ["address-absent", "address-present", "address-present"]:
        raise ValueError("Expected one missing and two matching same-day revision candidates")
    for witness in [*exact[1:], *dates[1:]]:
        if [s["text"] for s in witness["target_witness"]["direct_sentences"]] != [paragraph]:
            raise ValueError("Official XML paragraph differs from the promulgated insertion")

    return {"target_catalogue": catalogue(root, TARGET, exact), "reviewed_references": cases,
            "matched_candidate_statuses": dict(Counter(row["status"] for row in exact)),
            "same_day_bodies": exact, "asof_responses": dates, "publications": print_sources,
            "published_commencement": publication, "dated_dispositions": grouped_dates,
            "positive_legal_defects": 0, "legal_applicability": "unverified",
            "limitations": ["The cause of divergence between same-day e-Gov revision bodies is undocumented here.",
                            "A successful date-selected body establishes the text selected by the API. Date selection for 2016-04-01 is beyond the documented service boundary.",
                            "The published commencement is a textual reconstruction. Individual transitional applicability and legal effect remain unverified."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, offline=args.offline)
    report = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != report:
            raise ValueError("The retained mediation report differs from official-source replay")
    else:
        write_atomic(args.output, report)
    print(len(result["reviewed_references"]), "references", result["matched_candidate_statuses"], flush=True)


if __name__ == "__main__":
    main()
