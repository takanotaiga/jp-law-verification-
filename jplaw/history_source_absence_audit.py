"""Adjudicate absent addresses in the 809-revision historical-source run."""
import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from .asof_probe import read_asof_body
from .audit import independent
from .crossref_asof_audit import address_paths, main_unit_paths
from .enactments import house_document
from .history_text import read_history_body
from .source import API, REVISION, api_law, fetch, json_bytes, write_atomic


LOCAL = "322AC0000000067"
AGENCY = "415AC0000000118"
TAX = "325AC0000000226"
LOCAL_NUMBER = "昭和二十二年法律第六十七号"
TAX_NUMBER = "昭和二十五年法律第二百二十六号"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/21120230508019.htm"
HOUSE_HASH = "ab5a24091d9e5ea9e4259756628834d47184627cdf72392460c4afe75ffc808a"
DEFAULT_CROSSREFS = Path("data/history-backlog-source-grouped.json")
CANDIDATE_ERRORS = {"address-absent": 4, "main-provision-unavailable": 35}
OLD_CITATION = "第二百四十三条の二第二項"
NEW_CITATION = "第二百四十三条の二の七第二項"
FIELDS = ("law_revision_id", "law_title", "amendment_law_id", "amendment_law_num", "amendment_promulgate_date",
          "amendment_enforcement_date", "current_revision_status")
HOUSE_ANCHORS = ("CA00025", "DA00068", "DA00123", "DA00124")


def sha(raw):
    return sha256(raw).hexdigest()


def projection(raw, revision, expected=None):
    if expected and sha(raw) != expected:
        raise ValueError(f"Retained original XML differs from the dated candidate: {revision}")
    law = api_law(raw, revision)
    meta = ElementTree.fromstring(raw).find("revision_info")
    tags, nodes, texts = independent(raw, extra_kinds={"Sentence"})
    main = law.find("LawBody/MainProvision")
    properties = {field: meta.findtext(field) for field in FIELDS}
    properties["law_number"] = law.findtext("LawNum")
    properties["main_provision"] = {
        "present": main is not None,
        "direct_children": [n.tag for n in main] if main is not None else [],
        "structural_units": len(main_unit_paths(nodes)), "xml_article_elements": tags["Article"],
    }
    return properties, nodes, texts


def exact_body(root, revision, expected, *, offline):
    if not REVISION.fullmatch(revision) or not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError(f"Invalid official edition identifier or digest: {revision}")
    url = f"{API}/law_data/{revision}?response_format=xml"
    body = read_history_body(root, revision)
    if body is None:
        archive = root / "api" / "historical-text" / f"{revision}.xml"
        if offline:
            raise FileNotFoundError(archive)

        def validate(path):
            raw = path.read_bytes()
            if sha(raw) != expected:
                raise ValueError(f"Unexpected official source hash: {revision}")
            api_law(raw, revision)

        fetch(url, archive, validate)
        body = archive, archive.read_bytes()
    _, raw = body
    result = projection(raw, revision, expected)
    return {"revision": revision, "url": url, "sha256": expected, "metadata": result[0]}, result[1:]


def asof_body(root, law, day, *, offline):
    raw, revision, url = read_asof_body(root, law, day, offline=offline)
    metadata, nodes, texts = projection(raw, revision)
    return {"revision": revision, "asof": day.isoformat(), "url": url, "sha256": sha(raw),
            "metadata": metadata}, (nodes, texts)


def ancestry(nodes, path):
    parents = []
    while path:
        if path in nodes:
            kind, number, deleted, hidden, quoted = nodes[path]
            if deleted or hidden or quoted:
                raise ValueError(f"Non-operative or quoted address in original XML: {path}")
            if number or kind in {"MainProvision", "Sentence"}:
                parents.append({"kind": kind, "number": number, "path": path})
        path = path.rpartition("/")[0]
    return list(reversed(parents))


def unique_address(view, address):
    nodes, texts = view
    path, = address_paths(nodes, address)
    owner = path + ("/Paragraph[1]" if address[1] == "" else "")
    container = "ItemSentence" if address[2] else "ParagraphSentence"
    direct = re.compile(re.escape(owner) + rf"/{container}\[\d+\](?:/Column\[\d+\])?/Sentence\[\d+\]")
    openings = [{"path": child, "text": text} for child, text in texts.items() if direct.fullmatch(child)]
    if not openings:
        raise ValueError(f"No directly comparable wording at target address {address}")
    for row in openings:
        ancestry(nodes, row["path"])
    return {"address": address, "path": path, "ancestry": ancestry(nodes, path), "direct_sentences": openings}


def source_reference(root, row, law_number, *, offline):
    official, (nodes, texts) = exact_body(root, row["revision"], row["source_sha256"], offline=offline)
    start, stop = row["span"]
    text = texts[row["path"]]
    if not 0 <= start < stop <= len(text) or text[start:stop] != row["quote"] or not row["quote"].startswith(law_number):
        raise ValueError("The original source span does not establish the recorded issue number and words")
    return {"source": official, "path": row["path"], "span": row["span"], "quote": row["quote"], "source_text": text,
            "ancestry": ancestry(nodes, row["path"]), "address": row["address"]}


def catalogue(root, law, records):
    path = root / "api" / "history" / f"{law}.json"
    body = path.read_bytes()
    rows = json.loads(body)
    if rows["law_info"]["law_id"] != law:
        raise ValueError(f"Unexpected law catalogue identity: {law}")
    history = {row["law_revision_id"]: row for row in rows["revisions"]}
    for record in records:
        if any((history[record["revision"]].get(field) or "") != (record["metadata"].get(field) or "")
               for field in FIELDS):
            raise ValueError(f"History metadata does not confirm the dated XML revision: {record['revision']}")
    return {"url": f"{API}/law_revisions/{law}", "sha256": sha(body), "law_info": rows["law_info"],
            "revisions": [{key: history[record["revision"]].get(key) for key in FIELDS} for record in records]}


def local_event(root, row, *, offline):
    if row["law_candidates"] != [LOCAL] or tuple(row["address"]) != ("243_2_7", "2", ""):
        raise ValueError("The missing-address queue must target the reviewed Local Autonomy Act paragraph")
    citation = source_reference(root, row, LOCAL_NUMBER, offline=offline)
    event = date.fromisoformat(row["asof"])
    prior, later = event - timedelta(days=1), event + timedelta(days=1)
    document, house = house_document(root, HOUSE, offline=offline, expected=HOUSE_HASH, expanded_layout=True)
    printed = {anchor: document.paragraphs[document.at(anchor)][1] for anchor in HOUSE_ANCHORS}
    if (f"第二百四十三条の二を第二百四十三条の二の七とし" not in printed["CA00025"]
            or not printed["DA00068"].startswith("第一条　この法律は、令和六年四月一日から施行する。")
            or not printed["DA00123"].startswith("第十六条　地方独立行政法人法（平成十五年法律第百十八号）")
            or printed["DA00124"] != f"第十九条の二第五項中「{OLD_CITATION}」を「{NEW_CITATION}」に改める。"):
        raise ValueError("The printed renumbering, source amendment or commencement instruction differs")

    dates = [asof_body(root, LOCAL, day, offline=offline) for day in (prior, event, later)]
    sources = [asof_body(root, AGENCY, day, offline=offline) for day in (prior, event)]
    if sources[1][0]["sha256"] != citation["source"]["sha256"]:
        raise ValueError("On the source revision day, the date endpoint selects a different source body")
    source_article = tuple(part["number"] for part in citation["ancestry"] if part["kind"] in {"Article", "Paragraph"})
    if source_article != ("19_2", "5"):
        raise ValueError("The original source does not match the address in the amending instruction")
    source_readings = [unique_address(view, ["19_2", "5", ""]) for _, view in sources]
    original, revised = ["".join(q["text"] for q in result["direct_sentences"]) for result in source_readings]
    if original.count(OLD_CITATION) != 1 or original.replace(OLD_CITATION, NEW_CITATION) != revised:
        raise ValueError("The source provision does not repeat the enacted replacement")

    old, new = ("243_2", "2", ""), tuple(row["address"])
    readings = [unique_address(view, list(address)) for (_, view), address in zip(dates, (old, new, new), strict=True)]
    phrase = [item["text"] for item in readings[0]["direct_sentences"]]
    if (any(record["metadata"]["law_number"] != LOCAL_NUMBER for record, _ in dates)
            or address_paths(dates[0][1][0], new)
            or any(phrase != [s["text"] for s in body["direct_sentences"]] for body in readings[1:])):
        raise ValueError("The date-specific renumbering does not preserve the destination wording")
    observations = []
    for target in row["targets"]:
        official, view = exact_body(root, target["revision"], target["source_sha256"], offline=offline)
        remains = target["status"] == "address-absent"
        paths = address_paths(view[0], new)
        meta = official["metadata"]
        if (paths != target["paths"] or remains != (not paths) or target["status"] not in {"address-absent", "address-present"}
                or not meta["main_provision"]["structural_units"] or meta["law_number"] != LOCAL_NUMBER
                or meta["amendment_enforcement_date"] != event.isoformat()
                or remains != (meta["amendment_promulgate_date"] < citation["source"]["metadata"]["amendment_promulgate_date"])):
            raise ValueError(f"Candidate structure does not confirm the earlier finding: {target['revision']}")
        witness = unique_address(view, list(old if remains else new))
        if phrase != [s["text"] for s in witness["direct_sentences"]]:
            raise ValueError("The same-day candidate does not retain the reviewed liability-rule wording")
        observations.append({**official, "candidate_status": target["status"], "witness": witness,
                             "candidate_retains_pre_renumbering_address": remains})
    selected = [result for result in observations if result["revision"] == dates[1][0]["revision"]]
    if len(selected) != 1 or selected[0]["sha256"] != dates[1][0]["sha256"]:
        raise ValueError("The selected dated target must be one of the assessed same-day candidate bodies")
    return {"citation": citation, "house_amendment": {**house, "anchored_passages": printed},
            "source_catalogue": catalogue(root, AGENCY, [citation["source"]]),
            "target_catalogue": catalogue(root, LOCAL, observations),
            "source_asof": [{**item, "witness": witness} for (item, _), witness in zip(sources, source_readings, strict=True)],
            "target_asof": [{**item, "witness": witness} for (item, _), witness in zip(dates, readings, strict=True)],
            "same_day_candidates": observations,
            "status": "expressly-renumbered-target-missing-only-from-earlier-same-day-projections",
            "legal_applicability": "unverified"}


def tax_projection(root, rows, *, offline):
    plans = {(tuple(ref["law_candidates"]), ref["asof"]) for ref in rows}
    if plans != {((TAX,), "2017-04-01")}:
        raise ValueError("The main-unavailable queue must consist of one reviewed law and day")
    chosen, view = asof_body(root, TAX, date(2017, 4, 1), offline=offline)
    if chosen["metadata"]["law_number"] != TAX_NUMBER:
        raise ValueError("The official date-selected local tax body must reflect the cited law number")
    inventory, reviewed = {}, []
    for row in rows:
        cite = source_reference(root, row, TAX_NUMBER, offline=offline)
        target = next(candidate for candidate in row["targets"] if candidate["revision"] == chosen["revision"])
        witness = unique_address(view, row["address"])
        if target["status"] != "address-present" or target["paths"] != [witness["path"]] or target["source_sha256"] != chosen["sha256"]:
            raise ValueError("The date-selected local tax body does not replay the earlier address match")
        empties = [candidate for candidate in row["targets"] if candidate["status"] == "main-provision-unavailable"]
        for candidate in empties:
            if candidate["revision"] not in inventory:
                official, _ = exact_body(root, candidate["revision"], candidate["source_sha256"], offline=offline)
                main = official["metadata"]["main_provision"]
                if (official["metadata"]["law_number"] != TAX_NUMBER or not main["present"]
                        or main["direct_children"] or main["structural_units"] or main["xml_article_elements"]):
                    raise ValueError("The original candidate's principal portion is not an empty XML element")
                inventory[candidate["revision"]] = {**official, "candidate_status": candidate["status"]}
            if inventory[candidate["revision"]]["sha256"] != candidate["source_sha256"]:
                raise ValueError("One target revision has conflicting receipt hashes")
        reviewed.append({"citation": cite, "all_empty_candidate_revisions": [t["revision"] for t in empties],
                         "date_selected_witness": witness})
    empties = list(inventory.values())
    counts = Counter(tuple(r["address"]) for r in rows for t in r["targets"] if t["status"] == "main-provision-unavailable")
    return {"target_catalogue": catalogue(root, TAX, [chosen, *empties]), "date_selected_body": chosen,
            "empty_main_candidates": empties, "references": reviewed,
            "address_counts": [{"address": list(address), "candidate_pairs": number} for address, number in sorted(counts.items())],
            "status": "seven-revision-responses-have-empty-main-date-selected-body-has-referenced-addresses",
            "legal_applicability": "unverified"}


def evaluate(root, report_bytes, *, offline):
    report = json.loads(report_bytes)
    if report["revisions"] != 809 or len(report["references"]) != 25336:
        raise ValueError("Expected the complete pinned run of the 809 acquired source revisions")
    address, unavailable, counts = [], [], Counter()
    for row in report["references"]:
        affected = Counter(target["status"] for target in row["targets"] if target["status"] in CANDIDATE_ERRORS)
        counts.update(affected)
        if affected["address-absent"]:
            address.append(row)
        if affected["main-provision-unavailable"]:
            unavailable.append(row)
    if (counts != CANDIDATE_ERRORS or any(report["edition_results"][key] != number for key, number in CANDIDATE_ERRORS.items())
            or len(address) != 1 or len(unavailable) != 5):
        raise ValueError("The review must cover each source occurrence and candidate in the pinned queues")
    return {"historical_source_report_sha256": sha(report_bytes), "candidate_status_counts": dict(counts),
            "missing_address": local_event(root, address[0], offline=offline),
            "empty_main_revisions": tax_projection(root, unavailable, offline=offline),
            "limitations": ["An XML date response establishes the text returned by the service, not a ruling on applicability.",
                            "The published commencement and substitution are verified structurally. Other amendment effects and the application of transitional provisions are unverified.",
                            "An empty principal portion does not establish absence of an address from the operative legal text."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--crossrefs", type=Path, default=DEFAULT_CROSSREFS)
    parser.add_argument("--output", type=Path, default=Path("evidence/history-source-absences.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.crossrefs.read_bytes(), offline=args.offline)
    output = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("The retained historical-source audit differs from original-material replay")
    else:
        write_atomic(args.output, output)
    print(result["candidate_status_counts"], "structural or publication dispositions", flush=True)


if __name__ == "__main__":
    main()
