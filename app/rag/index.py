import re
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Callable


def digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class Chunk:
    text: str
    metadata: dict[str, str]


@dataclass(frozen=True)
class Hit(Chunk):
    distance: float


def chunks(root: Path) -> list[Chunk]:
    result = []
    seen = set()
    for path in sorted(root.glob("*.md")):
        header, *sections = re.split(r"(?m)^## ", path.read_text(encoding="utf8"))
        match = re.fullmatch(
            r"# (.+)\nPolicy ID: ((?:HR|IT)-\d+)\nEffective: (.+)\nSynthetic training policy",
            header.strip(),
        )
        if not match or not sections:
            raise ValueError(f"Invalid policy: {path.name}")
        title, policy_id, effective = match.groups()
        date.fromisoformat(effective)
        if policy_id in seen:
            raise ValueError("Duplicate policy ID")
        seen.add(policy_id)
        for block in sections:
            section, _, body = block.partition("\n")
            if not section.strip() or not body.strip():
                raise ValueError("Empty policy section")
            for number, start in enumerate(range(0, len(body.strip()), 1400)):
                key = digest(f"{policy_id}/{section}/{number}")
                text = f"{title} | {section} | Effective {effective}\n" + body.strip()[start:start+1400]
                result.append(Chunk(text, dict(
                    title=title, policy_id=policy_id, section=section,
                    source=f"data/policies/{path.name}", chunk_id=key,
                    content_hash=digest(text),
                )))
    if len({c.metadata["chunk_id"] for c in result}) != len(result):
        raise ValueError("Duplicate section heading")
    return result


def sync(collection, root: Path, embed: Callable) -> int:
    if not root.is_dir():
        raise ValueError("Missing policy directory")
    desired = {c.metadata["chunk_id"]: c for c in chunks(root)}
    old = collection.get(include=["metadatas"])
    existing = dict(zip(old["ids"], old["metadatas"], strict=True))
    changes = [c for key, c in desired.items() if existing.get(key) != c.metadata]
    for start in range(0, len(changes), 32):
        batch = changes[start:start+32]
        texts = [c.text for c in batch]
        collection.upsert(
            ids=[c.metadata["chunk_id"] for c in batch], documents=texts,
            metadatas=[c.metadata for c in batch], embeddings=embed(texts, "RETRIEVAL_DOCUMENT"),
        )
    stale = existing.keys() - desired.keys()
    if stale:
        collection.delete(ids=sorted(stale))
    return len(changes)


def retrieve(collection, embed: Callable, question: str, k: int,
             maximum: float | None) -> list[Hit]:
    if not question.strip() or not 1 <= k <= 50:
        raise ValueError("Provide a question and top-k between 1 and 50")
    count = collection.count()
    if not count:
        return []
    rows = collection.query(
        query_embeddings=embed([question], "RETRIEVAL_QUERY"),
        n_results=min(k, count), include=["documents", "metadatas", "distances"],
    )
    return [Hit(text, meta, distance) for text, meta, distance in zip(
        rows["documents"][0], rows["metadatas"][0], rows["distances"][0], strict=True
    ) if maximum is None or distance <= maximum]
