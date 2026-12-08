"""Lexical leads. These are observable spans and do not supply verified norms."""
from collections import defaultdict
import re

from .cite import NUM, number

MARKERS = {
    "obligation": r"しなければならない|しなければならぬ|すべきものとする|すべシ",
    "prohibition": r"してはならない|してはならぬ|することができない|スルコトヲ得ス",
    "permission-or-power": r"することができる|することを得る|スルコトヲ得",
    "right": r"権利を有する|権利がある|権利を保障",
    "exception": r"ただし|但し|この限りでない|を除く|にかかわらず|に拘らず",
    "applicability": r"場合に限り|に該当する場合|について適用|の規定を適用",
    "transitional": r"経過措置|なお従前の例|なおその効力|施行前|従前の例による",
    "delegation": r"(?:政令|内閣府令|省令|規則|府令|内閣官房令|主務省令|命令)で(?:定める|規定する)",
    "incorporation": r"準用する|読み替える|読み替えて",
    "amendment": r"次のように改正|次のように改める|の規定を削る",
}
SIGNAL = re.compile("|".join(f"(?P<{key.replace('-', '_')}>{value})" for key, value in MARKERS.items()))
DEFINITION = re.compile(r"「([^」]{1,100})」とは[、，]?(.{1,1800}?)をいう[。．]")
ALIASES = re.compile(r"以下[^。]{0,60}?「([^」]{1,100})」という[。．]")
QUOTES = re.compile(r"「([^」]{1,100})」")
INTERVAL = re.compile(
    rf"(?<![〇零一二三四五六七八九十百千万億壱弐参拾0-9０-９・.．,，])"
    rf"(?P<lower>{NUM})(?P<unit>人|個)"
    rf"(?P<lop>以上|を超え)(?:であって[、，]?|かつ[、，]?|、かつ[、，]?|であり[、，]?)?"
    rf"(?P<upper>{NUM})(?P=unit)(?P<hop>以下|未満)"
)


def signals(text):
    result = defaultdict(list)
    for match in SIGNAL.finditer(text):
        result[match.lastgroup.replace("_", "-")].append([match.start(), match.end(), match[0]])
    for match in DEFINITION.finditer(text):
        result["definition"].append([match.start(), match.end(), match[0], match[1], match[2]])
    for match in ALIASES.finditer(text):
        result["local-alias"].append([match.start(), match.end(), match[0], match[1]])
    for match in INTERVAL.finditer(text):
        lower = int(number(match["lower"])) + int(match["lop"] == "を超え")
        upper = int(number(match["upper"])) - int(match["hop"] == "未満")
        result["numeric-interval"].append([match.start(), match.end(), match[0], lower, upper])
    return result


def definition_leads(definitions):
    """Find scoped collisions and cycles of explicitly quoted term mentions."""
    for entries in definitions.values():
        by_term = defaultdict(list)
        for path, definition in entries:
            by_term[definition[3]].append((path, definition))
        graph = defaultdict(set)
        for term, values in by_term.items():
            bodies = {d[4] for _, d in values}
            if len(bodies) > 1:
                yield "definition-scope-review", values[0][0], {
                    "term": term, "entries": values,
                    "assumption": "The XML owner scope is a lexical grouping. Legal scope and priority require review."
                }
            for _, definition in values:
                graph[term].update(t for t in QUOTES.findall(definition[4]) if t in by_term)
        # Reachability per origin is bounded by the definitions found in a single XML scope.
        for term in sorted(graph):
            pending, visited = list(graph[term]), set()
            while pending:
                next_term = pending.pop()
                if next_term == term:
                    yield "definition-cycle-review", by_term[term][0][0], {
                        "term": term, "definitions": {k: by_term[k] for k in sorted(visited | {term})},
                        "edges": {k: sorted(graph[k]) for k in sorted(visited | {term})},
                        "assumption": "Quoted term occurrences are possible dependencies. The graph does not imply recursive legal definitions."
                    }
                    break
                if next_term not in visited:
                    visited.add(next_term)
                    pending.extend(sorted(graph[next_term] - visited))
