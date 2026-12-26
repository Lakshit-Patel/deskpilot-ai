import json
from dataclasses import dataclass
from typing import Callable

from .index import Hit


@dataclass(frozen=True)
class Answer:
    text: str = "Insufficient policy evidence."
    citations: tuple[dict[str, str], ...] = ()


def answer_policy(question: str, hits: list[Hit], generate: Callable[[str], str]) -> Answer:
    """Pass distance-filtered hits from the policy index."""
    if not hits:
        return Answer()
    sources = {hit.metadata["chunk_id"]: hit for hit in hits}
    payload = json.dumps({"question": question, "sources": {
        key: hit.text for key, hit in sources.items()
    }})
    raw = generate(payload)
    try:
        items = json.loads(raw)
        if not isinstance(items, list) or not 1 <= len(items) <= 12:
            return Answer()
        lines, citations = [], []
        for item in items:
            hit = sources[item["id"]]
            quote = item["quote"]
            if (not isinstance(quote, str) or not quote.strip() or quote not in hit.text
                    or quote in lines or sum(map(len, lines)) + len(quote) > 4000):
                return Answer()
            lines.append(quote)
            citations.append(hit.metadata)
        return Answer("\n".join(lines), tuple(citations))
    except (ValueError, KeyError, TypeError):
        return Answer()
