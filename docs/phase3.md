# Synthetic policy search

Run from the repository root in Git Bash with Python 3.12, uv and the existing
environment. Set GOOGLE_API_KEY privately in .env and use the existing Gemini
models and CHROMA_PATH. Use a dedicated ignored local directory for Chroma.
RAG_TOP_K defaults to 3. The Phase 2 integration suite requires its running services.

```bash
uv run --locked python -m pytest -q tests/test_rag.py
uv run --locked python -m app.rag.cli ingest
uv run --locked python -m app.rag.cli evaluate -k 3
uv run --locked python -m app.rag.cli retrieve "How do I report a stolen laptop?" -k 3
uv run --locked python -m app.rag.cli ask "How many days can I work remotely?"
uv run --locked python -m app.rag.cli ask "What is the cafeteria subsidy?"
LIVE_RAG=1 uv run --locked python -m pytest -q tests/test_rag.py
docker compose up -d --wait
uv run --locked python -m pytest -q
```

Only top-level HR and IT Markdown policies in data/policies are indexed.
Follow the example header and use unique second-level headings. Keep one
topic per section. Long sections split every 1400 characters, potentially
mid-sentence. Run ingestion after edits or deletions, then evaluate again.
Use one writer and finish synchronization before serving reads. Retry a failed
sync to reconcile partial writes. Changing embedding models selects another
collection. Live commands send policy text or questions to Gemini and incur API usage.

Evaluation prints cosine distances and counts expected policy and section pairs
in the first k results across eight positives. It chooses the midpoint between
the largest correct distance strictly below the nearest negative and that
negative. With no separation it disables answers. Calibration is tied to indexed
content and model. These ten examples measure in-sample performance only.
Review missed sections and expand the fixture before relying on the cutoff.

Pass filtered hits from retrieve to answer_policy. Each citation corresponds
to one excerpt in order. Exact matches verify provenance but cannot guarantee
relevance, completeness or resistance to prompt injection. The live test uses
an isolated temporary collection and checks raw retrieval and generation.
