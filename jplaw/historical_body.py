"""Verify that same-day revision IDs can expose different main-body availability."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .asof_probe import read_asof_body
from .audit import independent
from .cite import CONSOLIDATED_CONTAINERS, Edition
from .crossref_asof_audit import MAIN, address_paths, main_unit_paths
from .history_text import read_history_body
from .index import parse
from .prove import check, lean_string
from .source import API, REVISION, api_law, digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalBodyCertificates"


def json_counts(document, law, revision, day):
    if (document["law_info"]["law_id"] != law
            or document["revision_info"]["law_revision_id"] != revision
            or document["revision_info"]["amendment_enforcement_date"] != day):
        raise ValueError(f"JSON edition identity mismatch: {revision}")

    def children(node, kind=None):
        return (child for child in node["children"] if isinstance(child, dict)
                and (kind is None or child["tag"] == kind))

    root = document["law_full_text"]
    if root["tag"] != "Law":
        raise ValueError("Expected JSON law element")
    body, = children(root, "LawBody")
    main, = children(body, "MainProvision")

    def units(node):
        return sum(1 if child["tag"] in {"Article", "Paragraph"} else units(child)
                   for child in children(node) if child["tag"] in CONSOLIDATED_CONTAINERS | {"Article", "Paragraph"})

    return len(list(children(main))), units(main)


def format_observation(root, law, revision, expected, *, offline):
    match = REVISION.fullmatch(revision)
    if not match or match[1] != law:
        raise ValueError(f"Invalid edition identity: {revision}")
    xml = read_history_body(root, revision)
    if xml is None:
        raise ValueError(f"Missing exact XML comparison edition: {revision}")
    _, raw = xml
    xml_hash = sha256(raw).hexdigest()
    if xml_hash != expected["sha256"]:
        raise ValueError(f"Exact XML hash mismatch: {revision}")
    law_element = api_law(raw, revision)
    main = law_element.find("LawBody/MainProvision")
    if main is None:
        raise ValueError(f"Missing XML main provision element: {revision}")
    first_level = len(main)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    count = len(main_unit_paths(nodes))
    header, indexed_nodes, _ = parse(raw, revision, "api", expected["url"], {})
    projected = Edition(row[1:] for row in indexed_nodes)
    if header[10] != xml_hash or projected.main_available != bool(count) or projected.main != MAIN:
        raise ValueError(f"Production and independent XML availability differ: {revision}")

    url = f"{API}/law_data/{revision}?response_format=json"
    path = root / "api" / "edition-format" / f"{revision}.json"

    def inspect(file):
        content = file.read_bytes()
        counts = json_counts(json.loads(content), law, revision, expected["date"])
        if counts != (first_level, count):
            raise ValueError(f"XML and JSON body structures differ: {revision}")
        return {"url": url, "archive": str(path.relative_to(root)), "sha256": sha256(content).hexdigest(),
                "bytes": len(content), "main_children": counts[0], "main_units": counts[1]}

    if not path.exists():
        if offline:
            raise ValueError(f"Missing exact JSON comparison edition: {revision}")
        fetch(url, path, inspect)
    observation = {"revision": revision, "date": expected["date"],
                   "status": "main-provision-available" if count else "main-provision-unavailable",
                   "xml": {"url": expected["url"], "sha256": xml_hash, "bytes": len(raw),
                           "main_children": first_level, "main_units": count},
                   "json": inspect(path)}
    return observation, nodes, sentences


def audit(root, bridge, *, offline):
    findings = []
    for law, evidence in bridge["laws"].items():
        alternatives = evidence["comparison_editions"]
        if not any(row["main_unit_count"] == 0 for row in alternatives.values()):
            continue
        dates = {row["date"] for row in alternatives.values()}
        if len(dates) != 1:
            raise ValueError("Expected a census of one comparison date per law")
        day, = dates
        snapshot, selected, url = read_asof_body(root, law, date.fromisoformat(day), offline=offline)
        observed = {revision: format_observation(root, law, revision, row, offline=offline)
                    for revision, row in alternatives.items()}
        if selected not in observed:
            raise ValueError(f"Date-specific response selected a different catalog edition: {law}")
        chosen, nodes, sentences = observed[selected]
        snapshot_hash = sha256(snapshot).hexdigest()
        if snapshot_hash != chosen["xml"]["sha256"] or not chosen["xml"]["main_units"]:
            raise ValueError(f"Date-specific and exact XML differ or both lack body: {law}")
        results = []
        for row in evidence["results"]:
            ref = row["citation"]
            paths = address_paths(nodes, ref["address"])
            results.append({"citation": ref, "paths_in_populated_edition": paths,
                            "sentences": [{"path": p, "text": t} for p, t in sentences.items()
                                          if not any(nodes[p][2:]) and any(p.startswith(path + "/") for path in paths)],
                            "query_text_status": "unverified"})
        findings.append({"law": law, "date": day, "asof": {"url": url, "revision": selected, "sha256": snapshot_hash,
                          "bytes": len(snapshot)},
                         "observations": {revision: row for revision, (row, _, _) in observed.items()},
                         "citations": results})
    return {"findings": findings, "legal_applicability": "unverified"}


def generate(report):
    statements, bindings = [], {}

    def encode(observation):
        return ("⟨" + ", ".join([lean_string(observation["revision"]), observation["date"].replace("-", ""),
                                 str(observation["xml"]["main_units"]),
                                 str(observation["json"]["main_units"])]) + "⟩")

    for finding in report["findings"]:
        populated = finding["observations"][finding["asof"]["revision"]]
        for row in finding["observations"].values():
            if row["xml"]["main_units"]:
                continue
            key = {"law": finding["law"], "date": finding["date"], "empty_xml": row["xml"]["sha256"],
                   "empty_json": row["json"]["sha256"], "control_xml": populated["xml"]["sha256"],
                   "control_json": populated["json"]["sha256"], "revision": row["revision"],
                   "control_revision": populated["revision"]}
            identifier = sha256(json_bytes(key)).hexdigest()
            statements.append(f"theorem cert_{identifier} : DifferentAvailability {encode(row)} {encode(populated)} :=\n"
                              f"  ⟨rfl, by decide, rfl, rfl, by decide, rfl⟩\n#print axioms cert_{identifier}")
            bindings[identifier] = key
    header = f"import JPVerify.HistoricalBody\nopen JPVerify.HistoricalBody\nnamespace {NAMESPACE}\n\n"
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("bridge", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    bridge = args.bridge.read_bytes()
    report = audit(args.data, json.loads(bridge), offline=args.offline)
    report["bridge_sha256"] = sha256(bridge).hexdigest()
    source, bindings = generate(report)
    if not bindings:
        raise ValueError("No body availability contrasts to certify")
    raw = json_bytes(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/HistoricalBody.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Body availability artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "HistoricalBodyCertificates.lean"
        path.write_bytes(source)
        ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(report["findings"]), "body availability findings;", len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
