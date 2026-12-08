"""Bind unresolved e-Gov citations to the National Diet Library law index."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit

from .cite import ERA, LAW_ONLY, normalized_law_number
from .history_target_refresh import verify_source_spans
from .source import LAW_ID, fetch, json_bytes, write_atomic


NDL = "https://hourei.ndl.go.jp/law/api/v1"
ERAS = {"明治": 1867, "大正": 1911, "昭和": 1925, "平成": 1988, "令和": 2018}
PROMULGATION_DATE = re.compile(rf"^(?P<era>{ERA})(?P<year>\d+)年(?P<month>\d+)月(?P<day>\d+)日")


def law_number_key(text):
    cleaned = normalized_law_number(text.strip().strip("（）()"))
    cleaned = re.sub(rf"^({ERA})元年", r"\g<1>1年", cleaned)
    return re.sub(r"^(.*?年)\d+月\d+日", r"\g<1>", cleaned)


def announcement_date(text):
    if not text:
        return None
    match = PROMULGATION_DATE.match(normalized_law_number(text).replace("元年", "1年", 1))
    if not match:
        return None
    year = ERAS[match["era"]] + int(match["year"])
    # These era dates use the Gregorian calendar only from 1873 onwards.
    if year < 1873:
        return None
    return date(year, int(match["month"]), int(match["day"])).isoformat()


def get_json(root, route, params, *, offline):
    url = f"{NDL}/{route}?{urlencode(params)}"
    path = root / "api" / "ndl-index" / f"{sha256(url.encode()).hexdigest()}.json"

    def parse(candidate):
        raw = candidate.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError(f"Unexpected NDL response at {url}")
        return data, sha256(raw).hexdigest()

    if not path.exists():
        if offline:
            raise ValueError(f"No archived NDL response for {url}")
        fetch(url, path, parse)
    data, digest = parse(path)
    return data, {"url": url, "sha256": digest, "archive": str(path.relative_to(root))}


def lookup(root, law_number, *, offline):
    search, search_source = get_json(root, "search/detail", {"fw": law_number, "fwc": "0"}, offline=offline)
    returned = search["data"] or []
    ids = sorted({row["law_id"] for row in returned if row["law_id"]
                  and row["announcement"] and law_number_key(row["announcement"]) == law_number})
    evidence = {"search": search_source, "search_count": search["count"], "returned_count": len(returned)}
    if search["count"] != len(returned):
        return {**evidence, "status": "search-incomplete"}
    matches = []
    for identifier in ids:
        if not re.fullmatch(r"[0-9]{10}", identifier):
            raise ValueError(f"Unexpected NDL law number: {identifier}")
        params = {"lawId": identifier}
        details, source = get_json(root, "detail/lawDetail", params, offline=offline)
        if len(details["data"]) != 1:
            raise ValueError(f"Expected a single NDL law record: {identifier}")
        row, = details["data"]
        numbers = {law_number_key(value) for value in (row["law_no_str"], row["announcement_disp"]) if value}
        if row["law_id"] != identifier or law_number not in numbers:
            raise ValueError(f"NDL detail differs from the matched law number: {identifier}")
        history, history_source = get_json(root, "detail/history", params, offline=offline)
        links, link_source = get_json(root, "detail/relationUrl", params, offline=offline)
        events = [{"announcement": event["announcement_disp"],
                   "promulgated": announcement_date(event["announcement_disp"]),
                   "related_ndl_id": event["revice_law_id"], "relation": event["recognize_aspect"],
                   "note": event["recognize_sentence"]} for event in history["data"]]
        urls = [{"site": link["site_nm"], "url": link["disp_uri"]}
                for link in links["relation_url_law_list"] if link["disp_uri"]]
        matches.append({"ndl_id": identifier, "title": row["law_nm"], "effect_status": row["effect_div_nm"],
                        "announcement": row["announcement_disp"],
                        "promulgated": announcement_date(row["enact_promulgate_dt"]), "events": events,
                        "links": urls, "sources": {"detail": source, "history": history_source, "links": link_source}})
    return {**evidence, "status": "index-records-matched" if matches else "no-exact-index-record", "matches": matches}


def linked_egov_ids(match):
    paths = [urlsplit(link["url"]) for link in match["links"]]
    return {path.path.split("/")[2] for path in paths if path.netloc == "laws.e-gov.go.jp"
            and path.path.startswith("/law/") and LAW_ID.fullmatch(path.path.split("/")[2])}


def evaluate(root, baseline, *, offline):
    cases = defaultdict(list)
    refs = [ref for ref in baseline["references"] if ref["status"] in {"edition-unavailable", "law-unavailable"}]
    source_audit = verify_source_spans(root, refs, explicit_addresses=True)
    catalogs = {}
    for ref in refs:
        law_number = LAW_ONLY.match(ref["quote"])
        if law_number is None:
            raise ValueError(f"No explicit law number in citation: {ref['quote']}")
        key = law_number_key(law_number[0])
        cases[key].append(ref)
        for law in ref["law_candidates"]:
            if not LAW_ID.fullmatch(law):
                raise ValueError(f"Invalid e-Gov law identity: {law}")
            if law not in catalogs:
                raw = (root / "api" / "history" / f"{law}.json").read_bytes()
                catalog = json.loads(raw)
                info = catalog["law_info"]
                if info["law_id"] != law or law_number_key(info["law_num"]) != key:
                    raise ValueError(f"e-Gov catalog identity differs: {law}")
                catalogs[law] = (info["promulgation_date"], {row["law_title"] for row in catalog["revisions"]},
                                 sha256(raw).hexdigest())

    def process(law_number):
        try:
            result = lookup(root, law_number, offline=offline)
        except (OSError, ValueError) as exc:
            return {"law_number": law_number, "status": "index-retrieval-failed", "error": str(exc),
                    "references": [{"source": ref, "status": "index-retrieval-failed"} for ref in cases[law_number]]}
        rows = []
        for ref in cases[law_number]:
            choices = result.get("matches", [])
            method = "law-number"
            laws = ref["law_candidates"]
            if len(laws) == 1:
                law, = laws
                exact = [match for match in choices if linked_egov_ids(match) == {law}]
                method = "egov-link"
                if exact:
                    choices = exact
                else:
                    promulgated, titles, _ = catalogs[law]
                    choices = [match for match in choices
                               if match["promulgated"] == promulgated and match["title"] in titles]
                    method = "law-number-promulgation-date-title"
            row = {"source": ref, "ndl_candidates": [match["ndl_id"] for match in choices]}
            if len(choices) == 1:
                selected, = choices
                events = selected["events"]
                before = [event for event in events if event["promulgated"] and event["promulgated"] <= ref["asof"]]
                row.update(status="linked-catalog-record", binding_method=method, dated_events_by_query=len(before),
                           undated_events=sum(event["promulgated"] is None for event in events))
            else:
                row["status"] = "ambiguous-catalog-record" if choices else "catalog-identity-unverified"
            rows.append(row)
        return {"law_number": law_number, **result, "references": rows}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(process, sorted(cases)))
    statuses = Counter(row["status"] for entry in results for row in entry["references"])
    return {"law_numbers": len(cases), "citations": sum(map(len, cases.values())), "index_statuses": dict(statuses),
            "failed_law_lookups": sum(entry["status"] == "index-retrieval-failed" for entry in results),
            "source_audit": source_audit, "egov_catalog_sha256": {k: value[2] for k, value in catalogs.items()},
            "entries": results, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    raw = args.baseline.read_bytes()
    result = evaluate(args.data, json.loads(raw), offline=args.offline)
    result["baseline_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["law_numbers"], result["citations"], result["index_statuses"], result["failed_law_lookups"])
    return bool(result["failed_law_lookups"])


if __name__ == "__main__":
    raise SystemExit(main())
