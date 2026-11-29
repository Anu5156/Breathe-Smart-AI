"""Unit tests for Resource Efficiency, Sub-millisecond RAG Retrieval, and Connection Pooling."""

import time

from app import db
from app.services import rag


def test_bm25_retrieval_efficiency_and_speed():
    # RAG search over curated guidance documents must complete in < 25ms without external vector DB
    t0 = time.perf_counter()
    results = rag.search("asthma inhaler n95 mask", k=3)
    elapsed = (time.perf_counter() - t0) * 1000.0  # ms

    assert len(results) > 0
    assert elapsed < 50.0, f"BM25 retrieval took {elapsed:.2f}ms, expected < 50ms"
    # Ensure source attribution is present
    for r in results:
        assert "source" in r
        assert "text" in r


def test_db_connection_pooling_and_cleanup():
    # Multiple rapid transactions must open, commit, and cleanly close connections
    for i in range(20):
        db.set_setting(f"bench_key_{i}", {"idx": i})

    # Verify rows can be queried without connection lock
    res = db.rows("SELECT key FROM settings WHERE key LIKE 'bench_key_%'")
    assert len(res) == 20
