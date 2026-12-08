"""Create or verify a manifest of exact acquired source bytes."""
from pathlib import Path
import argparse
import json

from .source import API, BULK, digest, json_bytes, write_atomic


def list_sources(root, asof):
    catalog = root / "api" / asof
    paths = [root / "bulk.zip", *catalog.glob("page-*.json"),
             catalog / "inventory.json", *(root / "api/text").glob("*.xml"),
             *(root / "api/history").glob("*.json")]
    return sorted(p for p in paths if p.is_file())


def make(root, asof):
    return {"api_base": API, "bulk_url": BULK, "asof": asof, "files": [
        {"path": str(p.relative_to(root)), "size_bytes": p.stat().st_size, "sha256": digest(p)}
        for p in list_sources(root, asof)
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--asof", required=True)
    parser.add_argument("--out", type=Path, default=Path("evidence/source-manifest.json"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    actual = make(args.data, args.asof)
    if args.verify:
        expected = json.loads(args.out.read_bytes())
        if actual != expected:
            raise SystemExit("Acquired source files differ from the snapshot manifest")
    else:
        write_atomic(args.out, json_bytes(actual))
    print(f"{len(actual['files'])} source files")


if __name__ == "__main__":
    main()
