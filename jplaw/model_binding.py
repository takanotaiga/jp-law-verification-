"""Verify a reviewed model's source and code fingerprints against raw XML."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .audit import independent
from .source import api_law, digest


def verify(binding, raw, model):
    source = binding["source"]
    if sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("Source XML hash differs from binding")
    if digest(model) != binding["model_sha256"]:
        raise ValueError("Lean source hash differs from binding")
    _, _, sentences = independent(raw)
    sentence = sentences.get(source["path"])
    if sentence != source["sentence"]:
        raise ValueError("Sentence differs from binding")
    scope = re.match(r"^/Law\[1\]/LawBody\[1\]/SupplProvision\[(\d+)\]/", source["path"])
    if scope is None or int(scope[1]) < 1:
        raise ValueError("Binding requires a supplementary provision")
    xml = api_law(raw, source["revision"]) if source["type"] == "api" else ET.fromstring(raw)
    supplements = xml.findall("LawBody/SupplProvision")
    if int(scope[1]) > len(supplements):
        raise ValueError("Supplementary provision not found")
    if supplements[int(scope[1]) - 1].get("AmendLawNum") != source["amendment"]:
        raise ValueError("Amendment identity differs from binding")
    for role, annotation in binding["phrases"].items():
        start, end = annotation["span"]
        if not 0 <= start < end <= len(sentence) or sentence[start:end] != annotation["quote"]:
            raise ValueError(f"Source phrase differs from binding: {role}")


def verify_file(binding_path, data, database):
    binding = json.loads(binding_path.read_bytes())
    source = binding["source"]
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?",
                         (source["revision"],)).fetchone()
    if row != (source["type"], source["locator"], source["sha256"]):
        raise ValueError("Source identity differs from the corpus index")
    if source["type"] == "bulk":
        with ZipFile(data / "bulk.zip") as archive:
            raw = archive.read(source["locator"])
    elif source["type"] == "api":
        raw = (data / "api/text" / f"{source['revision']}.xml").read_bytes()
    else:
        raise ValueError("Unknown source type")
    verify(binding, raw, Path(binding["model"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binding", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    args = parser.parse_args()
    verify_file(args.binding, args.data, args.db)
    print("Verified model source, supplementary provision and phrase offsets")


if __name__ == "__main__":
    main()
