"""Compile an explicitly reviewed finite norm model to a replayable Lean theorem."""
from datetime import date
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sqlite3

from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic

MODES = {"obligation", "prohibition", "permission", "right", "power"}


def day(text):
    return date.fromisoformat(text).toordinal()


def integer(value):
    if type(value) is not int:
        raise ValueError("Expected a JSON integer")
    return f"({value})"


def condition(value, atom_names, quantities):
    if value == ["truth"]:
        return ".truth"
    if not isinstance(value, list) or not value:
        raise ValueError("Invalid condition")
    op, *args = value
    if op == "atom" and len(args) == 1 and args[0] in atom_names:
        return f"(.atom {lean_string(args[0])})"
    if op == "bound" and len(args) == 3 and args[0] in quantities:
        return f"(.bound {lean_string(args[0])} {integer(args[1])} {integer(args[2])})"
    if op == "not" and len(args) == 1:
        return f"(.negate {condition(args[0], atom_names, quantities)})"
    if op in {"and", "or"} and len(args) == 2:
        ctor = "both" if op == "and" else "either"
        left, right = (condition(arg, atom_names, quantities) for arg in args)
        return f"(.{ctor} {left} {right})"
    raise ValueError(f"Unsupported condition: {value}")


def norm_source(ir, db):
    if not ir["assumptions"] or not ir["reviewer"] or not ir["domain_description"]:
        raise ValueError("The finite domain, assumptions and interpretation reviewer are required")
    names, numbers = set(ir["atoms"]), set(ir["quantities"])
    if len(names) != len(ir["atoms"]) or len(numbers) != len(ir["quantities"]):
        raise ValueError("Duplicate domain symbol")
    norms = ir["norms"]
    norm_ids = [entry["id"] for entry in norms]
    if not norms or len(set(norm_ids)) != len(norm_ids):
        raise ValueError("A nonempty priority ordering of distinct norms is required")
    asof = ir["asof"]
    day(asof)

    def check_source(ref):
        row = db.execute("SELECT s.text,r.sha256,s.active,s.quoted FROM sentence AS s "
                         "JOIN revision AS r ON r.id=s.revision WHERE s.revision=? AND s.path=?",
                         (ref["revision"], ref["path"])).fetchone()
        if row is None:
            raise ValueError(f"Unavailable source {ref}")
        text, digest, active, quoted = row
        start, end = ref["span"]
        if (not active or quoted or digest != ref["sha256"] or type(start) is not int
                or type(end) is not int or not 0 <= start < end <= len(text)
                or text[start:end] != ref["quote"]):
            raise ValueError(f"Source mismatch {ref}")

    def render_norm(i, norm):
        if norm["mode"] not in MODES or not norm["interpretation"] or not norm["sources"]:
            raise ValueError("Each norm needs a supported mode, source and interpretation rationale")
        if not norm["actor"] or not norm["action"]:
            raise ValueError("Actor and action must be supplied")
        for ref in norm["sources"]:
            check_source(ref)
        if not set(norm["overrides"]) <= set(norm_ids[i+1:]):
            raise ValueError("Precedence edges must point to later rules in the priority ordering")
        if norm["overrides"] and not norm["precedence_rationale"]:
            raise ValueError("Overriding authority needs a rationale")
        start, end = day(norm["starts"]), day(norm["ends"])
        if start >= end:
            raise ValueError("Invalid norm effective window")
        guard = condition(norm["scope"], names, numbers)
        exceptions = lean_list(norm["exceptions"], lambda c: condition(c, names, numbers))
        n_id, actor, action = (lean_string(norm[k]) for k in ("id", "actor", "action"))
        precedence = lean_list(norm["overrides"], lean_string)
        return f"⟨{n_id}, {actor}, {action}, .{norm['mode']}, {start}, {end}, {guard}, {exceptions}, {precedence}⟩"

    def world(w):
        if not set(w["true_atoms"]) <= names or set(w["values"]) != numbers:
            raise ValueError("A world must assign every declared quantity and use only declared atoms")
        atoms = lean_list(w["true_atoms"], lean_string)
        values = lean_list(sorted(w["values"].items()),
                           lambda x: f"({lean_string(x[0])}, {integer(x[1])})")
        return f"⟨{atoms}, {values}, {day(w['day'])}⟩"

    rule_values = lean_list(enumerate(norms), lambda pair: render_norm(*pair))
    worlds = ir["worlds"]
    if not worlds:
        raise ValueError("No worlds supplied")
    world_values = lean_list(worlds, world)
    query = ir["query"]
    if query["kind"] == "contradictory":
        witness_index = query["world"]
        if type(witness_index) is not int or not 0 <= witness_index < len(worlds):
            raise ValueError("Invalid witness world")
        expr = f"contradictoryAt rules {world(worlds[witness_index])} = true"
    elif query["kind"] == "unreachable":
        if query["id"] not in norm_ids:
            raise ValueError("Unknown rule ID")
        expr = f"unreachable rules worlds {lean_string(query['id'])} = true"
    elif query["kind"] == "redundant":
        index = norm_ids.index(query["id"])
        expr = f"redundant rules worlds {render_norm(index, norms[index])} = true"
    else:
        raise ValueError("Unsupported query")
    identifier = sha256(json_bytes(ir)).hexdigest()
    return identifier, (
        f"import JPVerify.Core\nopen JPVerify\n"
        f"def rules : List Norm := {rule_values}\n"
        f"def worlds : List World := {world_values}\n"
        f"theorem cert_{identifier} : {expr} := by decide\n"
        f"#print axioms cert_{identifier}\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    ir = json.loads(args.model.read_bytes())
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        identifier, lean = norm_source(ir, db)
    write_atomic(args.out, lean.encode())
    ok, log = check(args.out, [identifier])
    print(log, end="")
    raise SystemExit(not ok)


if __name__ == "__main__":
    main()
