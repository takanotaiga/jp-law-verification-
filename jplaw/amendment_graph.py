"""Bind a reviewed amendment graph to parliamentary source blocks and test scope separation."""
from dataclasses import dataclass
import re

from .cite import NUM, number
from .ndl_history import law_number_key


ARTICLE = re.compile(rf"第({NUM})条(?:の{NUM})*")
ARTICLE_RANGE = re.compile(rf"第({NUM})条(?:の{NUM})*から第({NUM})条(?:の{NUM})*まで")
EVENT_CLAUSE = re.compile(rf"(附則)?({NUM})条による改正")
AMENDING_LEAD = re.compile(rf"第({NUM})条　(.+)の一部を次のように改正する。")
NEXT_HEADING = re.compile(r"（(?:.+の一部改正|.+経過措置|政令への委任)）")


@dataclass(frozen=True)
class Footprint:
    articles: tuple[int, ...]
    ranges: tuple[tuple[int, int], ...]

    def reaches(self, article):
        return article in self.articles or any(lo <= article <= hi for lo, hi in self.ranges)


def printed(text):
    return text.replace("\r", "").replace("\n", "")


def numbered_footprint(block, references):
    exceptions = {(anchor, article): (clause, kind) for anchor, article, clause, kind in references}
    if len(exceptions) != len(references):
        raise ValueError("Duplicate reviewed references")
    consumed, articles, ranges = set(), set(), set()
    for anchor, text in block:
        line = printed(text)
        known = {}
        for match in ARTICLE.finditer(line):
            article = int(number(match[1]))
            key = anchor, article
            if key in exceptions:
                phrase, kind = exceptions[key]
                if key not in known:
                    positions = [index for index in range(len(line)) if line.startswith(phrase, index)]
                    if len(positions) != 1 or len(list(ARTICLE.finditer(phrase))) != 1:
                        raise ValueError(f"Non-unique reviewed reference at {anchor}")
                    known[key] = positions[0], positions[0] + len(phrase)
                start, stop = known[key]
                if start <= match.start() < stop:
                    prefix = line[:match.start()]
                    quoted = prefix.count("「") > prefix.count("」")
                    reference = bool(re.match(r"^[０-９]+　", line) and phrase.endswith("の持分"))
                    if not ((kind == "quotation" and quoted) or (kind == "reference" and reference)):
                        raise ValueError(f"Amendment instruction cannot be excluded as a reference at {anchor}")
                    consumed.add(key)
                    continue
            articles.add(article)
        for match in ARTICLE_RANGE.finditer(line):
            lo, hi = (int(number(value)) for value in match.groups())
            if lo > hi:
                raise ValueError(f"Reversed candidate article range at {anchor}")
            ranges.add((lo, hi))
    if consumed != exceptions.keys():
        raise ValueError("A reviewed reference is absent from its amendment block")
    return Footprint(tuple(sorted(articles)), tuple(sorted(ranges)))


def clause_number(event):
    matches = EVENT_CLAUSE.findall(event["note"])
    if len(matches) != 1:
        raise ValueError(f"No single amendment clause in NDL record {event['related_ndl_id']}")
    supplement, article = matches[0]
    return bool(supplement), int(number(article))


def review_graph(review, catalog, comparison_day, documents):
    config = {row["ndl_id"]: row for row in review["events"]}
    eligible = [event for event in catalog["events"]
                if event["promulgated"] is None or event["promulgated"] <= comparison_day]
    events = {event["related_ndl_id"]: event for event in eligible}
    if (len(config) != len(review["events"]) or config.keys() != events.keys()
            or len(eligible) != len(events) or any(not event["promulgated"] for event in events.values())):
        raise ValueError("Amendment graph does not cover the dated catalog")
    root = catalog["ndl_id"]
    watched = tuple(sorted(int(a) for a in review["articles"]))
    output = []
    for key, event in sorted(events.items(), key=lambda kv: (kv[1]["promulgated"], kv[0])):
        row = config[key]
        document, _ = documents[key]
        via = row["target_ndl_id"]
        direct = via == root
        expected_relation = "改正" if direct else "改正附則への改正"
        if (event["relation"] != expected_relation or key == via
                or (not direct and (via not in events or events[via]["promulgated"] > event["promulgated"]))):
            raise ValueError(f"Invalid amendment graph edge: {key} → {via}")
        trail = {key}
        ancestor = via
        while ancestor != root:
            if ancestor in trail or ancestor not in config:
                raise ValueError(f"Amendment graph edge does not reach its source law: {key}")
            trail.add(ancestor)
            ancestor = config[ancestor]["target_ndl_id"]

        first = document.at(row["start"])
        last = document.at(row["stop"]) if row["stop"] else len(document.paragraphs)
        if first + 1 >= last:
            raise ValueError(f"No complete amendment instruction: {key}")
        following = document.paragraphs[last] if row["stop"] else None
        if following and not NEXT_HEADING.fullmatch(printed(following[1])):
            raise ValueError(f"Amendment block ends inside an instruction: {key}")
        block = document.paragraphs[first:last]
        target_title = catalog["title"] if direct else documents[via][0].title.strip()
        target_number = review["law_number"] if direct else events[via]["announcement"]
        opening = AMENDING_LEAD.fullmatch(printed(block[0][1]))
        in_supplement = any(anchor and printed(text) == "附　則" for anchor, text in document.paragraphs[:first])
        if opening is None or (in_supplement, int(number(opening[1]))) != clause_number(event):
            raise ValueError(f"NDL and House amendment clause numbers differ: {key}")
        title_and_number = opening[2]
        named_target = re.fullmatch(re.escape(target_title) + r"（(.+)）", title_and_number)
        qualified = named_target is not None and law_number_key(named_target[1]) == law_number_key(target_number)
        if title_and_number == target_title and row.get("qualification"):
            anchor, phrase = row["qualification"]
            actual = printed(document.paragraphs[document.at(anchor)][1])
            cited_name = re.fullmatch(re.escape(target_title) + r"（(.+)）", phrase)
            qualified = (cited_name is not None and law_number_key(cited_name[1]) == law_number_key(target_number)
                         and actual.count(phrase) == 1)
        if not qualified or not row["scope_review"]:
            raise ValueError(f"Amendment target or scope differs: {key}")

        protected = watched if direct else (clause_number(events[via])[1],)
        footprint = numbered_footprint(block[1:], row.get("references", []))
        overlaps = [article for article in protected if footprint.reaches(article)]
        if overlaps:
            raise ValueError(f"Amendment may reach protected clauses {overlaps}: {key}")
        output.append({
            "catalog_event": event, "target_ndl_id": via, "target_title": target_title, "source_block": block,
            "following_heading": following,
            "scope_review": row["scope_review"], "qualification": row.get("qualification"),
            "references": row.get("references", []), "protected_articles": list(protected),
            "candidate_articles": list(footprint.articles), "candidate_ranges": [list(span) for span in footprint.ranges],
        })
    return output
