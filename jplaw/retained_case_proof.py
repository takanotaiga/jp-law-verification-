"""Recheck a published case's Lean module, source report fingerprint and certificate identities."""

import argparse
import json
from pathlib import Path
import re

from .prove import check
from .source import digest


def replay(manifest, report, module, namespace):
    receipt = json.loads(manifest.read_bytes())
    module_hashes = [receipt[key] for key in ("lean_sha256", "module_sha256") if key in receipt]
    if module_hashes != [digest(module)] or receipt["report_sha256"] != digest(report):
        raise ValueError(f"The retained module or case report has changed: {manifest}")
    if (receipt.get("namespace", namespace) != namespace
            or ("lean_toolchain_sha256" in receipt and receipt["lean_toolchain_sha256"] != digest(Path("lean-toolchain")))):
        raise ValueError(f"The recorded namespace or toolchain does not match: {manifest}")
    bindings = receipt["bindings"]
    identifiers = re.findall(rb"(?m)^theorem cert_([0-9a-f]{64})\s*:", module.read_bytes())
    if (not bindings or len(identifiers) != len(bindings) or len(identifiers) != receipt.get("certificates", len(bindings))
            or {item.decode() for item in identifiers} != bindings.keys()):
        raise ValueError(f"The published case claims differ from their bindings: {manifest}")
    valid, output = check(module, bindings, axiom_free=True, namespace=namespace)
    if not valid:
        raise ValueError(f"Lean replay failed for {module}:\n{output}")
    return len(bindings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("module", type=Path)
    parser.add_argument("namespace")
    args = parser.parse_args()
    checked = replay(args.manifest, args.report, args.module, args.namespace)
    print(f"Replayed {checked} axiom-free case certificates in {args.module}")


if __name__ == "__main__":
    main()
