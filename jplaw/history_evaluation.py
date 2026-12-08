"""Evaluate history-derived edition candidates against e-Gov's as-of response."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

from .asof_probe import inspect_response
from .history_lookup import date_candidates
from .source import API, LAW_ID, fetch, json_bytes, write_atomic


def evaluation_dates(history, count, through):
    days = set()
    for revision in history:
        value = revision.get("amendment_enforcement_date")
        if value and revision.get("current_revision_status") in {"CurrentEnforced", "PreviousEnforced"}:
            day = date.fromisoformat(value)
            if day <= through:
                days.add(day)
    ordered = sorted(days)
    if len(ordered) < 2:
        return ordered
    count = min(len(ordered), count)
    selected = {ordered[i * (len(ordered) - 1) // (count - 1)] for i in range(count)}
    # A date preceding the first available history record would test a different gap.
    return sorted(selected | {day - timedelta(days=1) for day in selected if day > ordered[0]})


def evaluate(root, law, count, through):
    raw_history = (root / "api/history" / f"{law}.json").read_bytes()
    metadata = json.loads(raw_history)
    if metadata["law_info"]["law_id"] != law:
        raise ValueError(f"Unexpected history catalog law: {law}")
    history = metadata["revisions"]
    rows = []
    for date_value in evaluation_dates(history, count, through):
        day = date_value.isoformat()
        url = f"{API}/law_data/{law}?asof={day}&response_format=xml"
        path = root / "api/asof-text" / law / f"{day}.xml"
        prediction = date_candidates(history, date_value)["latest_dated_candidates"]
        result = {"law": law, "date": day, "url": url, "local_candidates": prediction}
        try:
            if not path.exists():
                fetch(url, path, lambda p: inspect_response(p.read_bytes(), law))
            raw = path.read_bytes()
            official = inspect_response(raw, law)
            result.update(official_revision=official, response_sha256=sha256(raw).hexdigest(),
                          outcome=("outside-candidates" if official not in prediction
                                   else "exact" if len(prediction) == 1 else "among-candidates"))
        except HTTPError as exc:
            with exc:
                response = exc.read(2048).decode("utf-8", errors="replace")
            result.update(outcome="unavailable", http_status=exc.code, error_response=response)
        except (OSError, ValueError, ET.ParseError) as exc:
            result.update(outcome="unavailable", error=str(exc))
        rows.append(result)
    return {"law": law, "history_sha256": sha256(raw_history).hexdigest(), "observations": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--law", action="append", required=True)
    parser.add_argument("--through", type=date.fromisoformat, required=True)
    parser.add_argument("--boundaries", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.boundaries < 2 or any(not LAW_ID.fullmatch(law) for law in args.law):
        parser.error("Supply valid law IDs and at least two amendment boundaries")
    results = [evaluate(args.data, law, args.boundaries, args.through) for law in sorted(set(args.law))]
    write_atomic(args.output, json_bytes({"through": args.through.isoformat(),
                 "boundary_count_per_law": args.boundaries, "laws": results}))


if __name__ == "__main__":
    main()
