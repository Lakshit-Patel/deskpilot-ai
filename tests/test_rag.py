import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.rag.answer import answer_policy
from app.rag.index import Hit, chunks, retrieve, sync

ROOT = Path("data/policies")


def test_sections(tmp_path):
    path = tmp_path / "example.md"
    path.write_bytes((ROOT / "HR-01.md").read_bytes())
    annual, sick = chunks(tmp_path)
    assert annual.metadata["section"] == "Annual leave"
    assert sick.metadata["policy_id"] == "HR-01"
    assert sick.metadata["title"] == "Annual and sick leave"
    assert sick.metadata["source"] == "data/policies/example.md"
    assert annual.metadata["chunk_id"] != sick.metadata["chunk_id"]
    path.write_text(path.read_text().replace("20 days", "21 days"))
    updated, same = chunks(tmp_path)
    assert updated.metadata["chunk_id"] == annual.metadata["chunk_id"]
    assert updated.metadata["content_hash"] != annual.metadata["content_hash"]
    assert same == sick


def test_sync(tmp_path):
    store = Mock()
    embed = Mock(return_value=[[1.0], [2.0]])
    path = tmp_path / "policy.md"
    path.write_bytes((ROOT / "HR-01.md").read_bytes())
    store.get.return_value = {"ids": [], "metadatas": []}
    assert sync(store, tmp_path, embed) == 2
    saved = store.upsert.call_args.kwargs
    store.get.return_value = saved
    assert sync(store, tmp_path, embed) == 0
    embed.assert_called_once()
    path.unlink()
    sync(store, tmp_path, embed)
    store.delete.assert_called_once_with(ids=sorted(saved["ids"]))


def test_evidence():
    generate = Mock()
    empty = Mock()
    empty.count.return_value = 0
    assert retrieve(empty, generate, "leave?", 3, None) == []
    assert not answer_policy("leave?", [], generate).citations
    generate.assert_not_called()
    hit = Hit("Ten days.", {"chunk_id": "a"}, 0.1)
    for key, quote in [("b", "Ten days."), ("a", "Twenty days."), ("a", "Ten days.")]:
        generate.return_value = json.dumps([dict(id=key, quote=quote)])
        result = answer_policy("How long?", [hit], generate)
        assert bool(result.citations) == (key == "a" and quote == hit.text)


@pytest.mark.skipif(os.getenv("LIVE_RAG") != "1", reason="Requires live Gemini")
def test_live(tmp_path):
    import chromadb
    from dotenv import load_dotenv

    from app.rag.gemini import Gemini

    load_dotenv()
    api = Gemini()
    store = chromadb.PersistentClient(path=str(tmp_path)).get_or_create_collection(
        name="live-policy", embedding_function=None, configuration={"hnsw": {"space": "cosine"}},
    )
    assert sync(store, ROOT, api.embed) > 0
    assert sync(store, ROOT, api.embed) == 0
    question = "How many annual leave days do full-time employees get?"
    hits = retrieve(store, api.embed, question, 3, None)
    assert any(h.metadata["section"] == "Annual leave" for h in hits)
    result = answer_policy(question, hits, api.generate)
    assert result.citations and "20 days" in result.text
