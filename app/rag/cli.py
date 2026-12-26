import argparse
import json
import math
import os
from dataclasses import asdict
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from .answer import answer_policy
from .gemini import Gemini, setting
from .index import digest, retrieve, sync

ROOT = Path("data/policies")
QUESTIONS = Path("data/questions.json")


def open_index(api: Gemini):
    path = Path(setting("CHROMA_PATH"))
    name = "policies-" + digest(api.embedding)[:16]
    collection = chromadb.PersistentClient(path=str(path)).get_or_create_collection(
        name=name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}},
    )
    return collection, path / (name + ".json")


def fingerprint(collection) -> str:
    rows = collection.get(include=["metadatas"])
    return digest(str(sorted((m["chunk_id"], m["content_hash"]) for m in rows["metadatas"])))


def evaluate(collection, api: Gemini, k: int) -> float | None:
    positives, negatives = [], []
    total = 0
    for case in json.loads(QUESTIONS.read_text(encoding="utf8")):
        hits = retrieve(collection, api.embed, case["question"], k, None)
        print(case["question"], [(h.metadata["policy_id"], h.metadata["section"],
                                   h.distance) for h in hits])
        if case["policy_id"] is None:
            negatives.append(hits[0].distance)
        else:
            total += 1
            for hit in hits:
                if all(hit.metadata[field] == case[field] for field in ("policy_id", "section")):
                    positives.append(hit.distance)
                    break
    print(f"Raw hit@{k}: {len(positives)}/{total}")
    accepted = [d for d in positives if d < min(negatives)]
    print(f"Filtered hits: {len(accepted)}/{total}, closest negative: {min(negatives)}")
    return (max(accepted) + min(negatives)) / 2 if accepted else None


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["ingest", "evaluate", "retrieve", "ask"])
    parser.add_argument("question", nargs="?")
    parser.add_argument("-k", type=int, default=int(os.getenv("RAG_TOP_K", "3")))
    args = parser.parse_args()
    api = Gemini()
    collection, calibration = open_index(api)
    if args.command == "ingest":
        print("Upserts:", sync(collection, ROOT, api.embed))
        return
    if not collection.count():
        print("No indexed evidence. Run ingest.")
        return
    version = fingerprint(collection)
    if args.command == "evaluate":
        threshold = evaluate(collection, api, args.k)
        calibration.write_text(json.dumps([version, threshold]), encoding="utf8")
        print("Maximum cosine distance:", threshold)
        return
    if not args.question:
        parser.error("Supply a question")
    saved, limit = json.loads(calibration.read_text()) if calibration.exists() else (None, None)
    if saved != version or limit is None or not math.isfinite(limit):
        raise ValueError("Run evaluate on this corpus. Calibration needs separable examples.")
    hits = retrieve(collection, api.embed, args.question, args.k, limit)
    if args.command == "retrieve":
        print(json.dumps([asdict(hit) for hit in hits], indent=2))
    else:
        print(json.dumps(asdict(answer_policy(args.question, hits, api.generate)), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from None
    except Exception:
        raise SystemExit("Policy operation failed. Check Chroma storage and dependencies.") from None
