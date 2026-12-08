"""Verify the old-edition source clauses used by a transitional basis model."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode

from .asof_probe import inspect_response
from .audit import independent
from .crossref_asof_audit import address_paths
from .source import API, LAW_ID, digest, fetch


def verify(binding, data):
    if digest(Path(binding["model"])) != binding["model_sha256"]:
        raise ValueError("Lean source hash differs from binding")
    source = binding["source"]
    law, day, revision = source["law"], source["date"], source["revision"]
    if not LAW_ID.fullmatch(law) or date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid source law or date")
    path = data / "api/asof-text" / law / f"{day}.xml"
    if not path.is_file():
        query = urlencode({"asof": day, "response_format": "xml"})
        url = f"{API}/law_data/{law}?{query}"
        fetch(url, path, lambda path: verify_raw(path.read_bytes(), source))
    raw = path.read_bytes()
    verify_raw(raw, source)
    _, nodes, sentences = independent(raw)
    for entry in binding["clauses"]:
        paths = address_paths(nodes, entry["address"])
        if len(paths) != 1 or not entry["sentence_path"].startswith(paths[0] + "/"):
            raise ValueError(f"Clause address mismatch: {entry['address']}")
        if sentences.get(entry["sentence_path"]) != entry["text"]:
            raise ValueError(f"Clause wording mismatch: {entry['address']}")


def verify_raw(raw, source):
    if sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("Prior edition response hash differs from binding")
    if inspect_response(raw, source["law"]) != source["revision"]:
        raise ValueError("Prior edition differs from binding")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binding", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    binding = json.loads(args.binding.read_bytes())
    verify(binding, args.data)
    print(f"Verified {len(binding['clauses'])} clauses in the prior edition")


if __name__ == "__main__":
    main()
