"""Generate and independently replay plain Lean source certificates."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import re
import subprocess

from .index import database
from .cite import LAW_ONLY, legal_address_node
from .source import digest, write_atomic, json_bytes


def lean_string(value):
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid string in formal evidence")
    return json.dumps(value, ensure_ascii=False)


def lean_list(values, render):
    return "[" + ", ".join(render(x) for x in values) + "]"


def theorem(db, identifier, revision, path, evidence):
    kind, *data = evidence["claim"]
    if kind == "different":
        left, right = (lean_list(x, lean_string) for x in data)
        return f"({left} : Address) ≠ {right}", None
    if kind == "duplicate":
        first, second = map(lean_string, evidence["paths"][:2])
        address = lean_list(data[0], lean_string)
        return f"duplicateAddress {address} {address} {first} {second}", None
    if kind == "descending":
        left, right = (lean_list(x, str) for x in data)
        return f"descending {left} {right}", None
    if kind == "empty-interval":
        lower, upper = map(int, data)
        return f"¬ ∃ value : Int, ({lower}) ≤ value ∧ value ≤ ({upper})", None
    if kind == "absent":
        target, = data
        target_rev, scope = evidence["target_revision"], evidence["target_scope"]
        key = (target_rev, scope)
        return f"absentArticle {article_code(target[1])} index_{index_key(key)} = true", key
    raise ValueError(f"Unknown claim in {identifier}: {kind}")


def index_key(key):
    return sha256(json_bytes(key)).hexdigest()[:24]


def article_code(number):
    return int.from_bytes(b"\x01" + number.encode(), "big")


HEADER = """import JPVerify.Core
open JPVerify
set_option maxRecDepth 8000
set_option maxHeartbeats 3000000

def absentArticle (target : Nat) (index : List Nat) : Bool :=
  !index.contains target

"""


def shard_source(db, findings):
    indexes, declarations, seen = {}, [], {}
    for identifier, revision, path, evidence in findings:
        expression, key = theorem(db, identifier, revision, path, evidence)
        if key is not None and key not in indexes:
            numbers = [num for path, num in db.execute(
                "SELECT path,num FROM node WHERE revision=? AND scope=? AND kind='Article' "
                "AND quoted=0 AND num<>'' ORDER BY path", key)
                if legal_address_node(path, key[1], "Article")]
            if not numbers and "/MainProvision[" in key[1]:
                body = db.execute("SELECT path,kind FROM node WHERE revision=? AND scope=? "
                                  "AND kind IN ('Article','Paragraph') AND quoted=0", key)
                if not any(legal_address_node(path, key[1], kind) for path, kind in body):
                    raise ValueError(f"Cannot certify absence in an unavailable main provision: {key[0]}")
            codes = sorted({article_code(num) for num in numbers})
            indexes[key] = f"private def index_{index_key(key)} : List Nat := {lean_list(codes, str)}"
        proof = "emptyInterval_sound (by decide)" if evidence["claim"][0] == "empty-interval" else "by decide"
        if key is not None:
            prior = seen.setdefault(expression, identifier)
            if identifier != prior:
                proof = f"cert_{prior}"
        declarations.append(f"theorem cert_{identifier} : {expression} := {proof}\n#print axioms cert_{identifier}")
    return HEADER + "\n".join([*indexes.values(), *declarations]) + "\n"


def check(path, expected, timeout=120, *, axiom_free=False, namespace=None):
    env = dict(os.environ)
    env["LEAN_PATH"] = str(Path(".lake/build/lib/lean").resolve())
    command = ["lean", "-t", "0", "-j", "1", "-DwarningAsError=true", str(path)]
    try:
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"Lean replay exceeded {timeout}s"
    accepted = (r"does not depend on any axioms" if axiom_free else
                r"(?:does not depend on any axioms|depends on axioms: \[propext\])")
    prefix = re.escape(namespace + ".") if namespace else ""
    valid = set(re.findall(r"'" + prefix + r"cert_([0-9a-f]{64})' " + accepted, result.stdout))
    return result.returncode == 0 and valid == set(expected), result.stdout


def checked_shard(job):
    path, ids, fingerprint = job
    stamp = path.with_suffix(".verified.json")
    if stamp.exists() and json.loads(stamp.read_bytes()) == fingerprint:
        return path, ids, True, ""
    ok, output = check(path, ids)
    if ok:
        write_atomic(stamp, json_bytes(fingerprint))
    write_atomic(path.with_suffix(".log"), output.encode())
    return path, ids, ok, output


def run(db_path, dest, workers, shard_size, replay, all_citation_claims):
    if workers < 1 or shard_size < 1:
        raise ValueError("Positive worker and shard counts required")
    db = database(db_path)
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or meta.get("analysis_ready") != "1":
        raise ValueError("Analysis is incomplete")
    dest.mkdir(parents=True, exist_ok=True)
    lean_prefix = Path(subprocess.check_output(["lean", "--print-prefix"], text=True).strip())
    fingerprints = {
        "lean_binary": digest(lean_prefix / "bin/lean"),
        "core_olean": digest(Path(".lake/build/lib/lean/JPVerify/Core.olean")),
        "core": digest(Path("JPVerify/Core.lean")),
        "toolchain": subprocess.check_output(["lean", "--version"], text=True).strip(),
        "analysis": meta["analysis_sha256"],
        "verifier": digest(Path(__file__)),
    }
    pending, deferred = [], []
    for identifier, revision, path, data in db.execute("SELECT id,revision,path,evidence FROM finding ORDER BY id"):
        decoded = json.loads(data)
        if "claim" not in decoded:
            continue
        if decoded["claim"][0] == "absent" and not all_citation_claims:
            quote = decoded["quote"]
            if not (LAW_ONLY.match(quote) or quote.startswith("この")):
                deferred.append(identifier)
                continue
        pending.append((identifier, revision, path, decoded))

    # Group by index identity to avoid repeating long article indexes across shards.
    pending.sort(key=lambda r: (r[3].get("target_revision", ""), r[3].get("target_scope", ""), r[0]))
    jobs = []
    for offset in range(0, len(pending), shard_size):
        chunk = pending[offset:offset + shard_size]
        ids = [row[0] for row in chunk]
        source = shard_source(db, chunk).encode()
        fingerprint = dict(fingerprints, module=sha256(source).hexdigest(), findings=ids)
        path = dest / f"Cert_{offset // shard_size:05d}_{fingerprint['module'][:16]}.lean"
        if not path.exists() or digest(path) != fingerprint["module"]:
            write_atomic(path, source)
        if replay:
            path.with_suffix(".verified.json").unlink(missing_ok=True)
        jobs.append((path, ids, fingerprint))

    print(f"Checking {len(pending)} propositions in {len(jobs)} Lean modules", flush=True)
    failures, modules = [], []
    with db:
        db.execute("UPDATE finding SET certificate='' WHERE certificate<>''")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for path, ids, ok, output in pool.map(checked_shard, jobs):
            modules.append({"module": path.name, "sha256": digest(path), "findings": ids, "verified": ok})
            if ok:
                with db:
                    db.executemany("UPDATE finding SET certificate=? WHERE id=?", ((path.name, x) for x in ids))
            else:
                failures.extend(ids)
                print(f"Failed: {path.name} ({len(ids)} claims)", flush=True)
    write_atomic(dest / "manifest.json", json_bytes(dict(fingerprints, attempted=len(pending),
                 passed=len(pending)-len(failures), failed=failures, modules=modules,
                 deferred_title_only=len(deferred), deferred_title_only_ids=deferred)))
    print(f"Proof replay: {len(pending)-len(failures)}/{len(pending)}", flush=True)
    db.close()
    return bool(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--out", type=Path, default=Path("data/certificates"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--shard-size", type=int, default=32)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--all-citation-claims", action="store_true",
                        help="Also certify missing indexes for lower-confidence title-only interpretations")
    args = parser.parse_args()
    raise SystemExit(run(args.db, args.out, args.workers, args.shard_size, args.replay, args.all_citation_claims))


if __name__ == "__main__":
    main()
