"""Software engineering unit tests for FastAPI modular services, security, rate limiting, RRF, and RAG evaluation."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.core.middleware import SlidingWindowRateLimiter
from api.core.security import require_admin
from api.main import create_app
from api.services import compare_article_maps, reciprocal_rank_fusion
from evaluation.evaluate import evaluate


def test_require_admin_enforces_configured_token(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    with pytest.raises(HTTPException) as disabled_exc:
        require_admin("any")
    assert disabled_exc.value.status_code == 503

    monkeypatch.setenv("ADMIN_TOKEN", "secret-editor-token-2026")
    with pytest.raises(HTTPException) as forbidden_exc:
        require_admin("wrong-token")
    assert forbidden_exc.value.status_code == 403

    # Valid constant-time token check passes without raising
    require_admin("secret-editor-token-2026")


def test_sliding_window_rate_limiter_enforces_quota():
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    ok1, rem1 = limiter.allow("127.0.0.1", max_requests=2)
    ok2, rem2 = limiter.allow("127.0.0.1", max_requests=2)
    ok3, retry_after = limiter.allow("127.0.0.1", max_requests=2)

    assert (ok1, rem1) == (True, 1)
    assert (ok2, rem2) == (True, 0)
    assert ok3 is False
    assert retry_after >= 1


def test_reciprocal_rank_fusion_combines_lexical_and_semantic_results():
    lex = [
        {"version_id": "v1", "title": "قانون العمل"},
        {"version_id": "v2", "title": "القانون المدني"},
    ]
    sem = [
        {"version_id": "v2", "title": "القانون المدني"},
        {"version_id": "v3", "title": "قانون الإثبات"},
    ]

    # Fallback when semantic is None
    only_lex, mode_lex = reciprocal_rank_fusion(lex, None, limit=5)
    assert mode_lex == "keyword_arabic_normalized"
    assert [x["version_id"] for x in only_lex] == ["v1", "v2"]

    # Hybrid RRF boosts v2 (present in both lists) to rank #1
    fused, mode_rrf = reciprocal_rank_fusion(lex, sem, limit=5)
    assert mode_rrf == "hybrid_rrf"
    assert fused[0]["version_id"] == "v2"
    assert len(fused) == 3


def test_compare_article_maps_orders_articles_numerically_not_ascii():
    old_articles = [
        {"article_number": "10", "content": "نص المادة العاشرة القديم"},
        {"article_number": "2", "content": "نص المادة الثانية الثابت"},
        {"article_number": "1", "content": "نص المادة الأولى"},
    ]
    new_articles = [
        {"article_number": "10", "content": "نص المادة العاشرة المعدل"},
        {"article_number": "2", "content": "نص المادة الثانية الثابت"},
        {"article_number": "3", "content": "مادة مستحدثة"},
    ]
    result = compare_article_maps(old_articles, new_articles)
    assert result["summary"] == {
        "added": 1,
        "missing_in_new_record": 1,
        "text_changed": 1,
        "unchanged": 1,
    }
    # Natural order: 1 (removed), 3 (added), 10 (changed) — not ['1', '10', '3']
    assert [c["article_number"] for c in result["article_changes"]] == ["1", "3", "10"]


def test_fastapi_health_and_security_headers_via_testclient():
    app = create_app()

    @contextmanager
    def fake_conn(autocommit: bool = False):
        yield MagicMock()

    @contextmanager
    def fake_cursor(conn):
        cur = MagicMock()
        cur.fetchone.return_value = {"ok": 1}
        yield cur

    with patch("api.main.connection", fake_conn), patch("api.main.dict_cursor", fake_cursor):
        client = TestClient(app)
        resp = client.get("/api/health", headers={"X-Request-ID": "req-test-001"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["database"] == "connected"
        assert resp.headers["X-Request-ID"] == "req-test-001"
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"


def test_rag_evaluator_scores_labeled_jsonl(tmp_path: Path):
    eval_file = tmp_path / "eval_sample.jsonl"
    rows = [
        {
            "expected_version_ids": ["v1"],
            "retrieved_version_ids": ["v1", "v2"],
            "expected_citations": ["S1"],
            "actual_citations": ["S1"],
            "answer_supported": True,
            "temporal_match": True,
            "expected_abstain": False,
            "actual_abstain": False,
        },
        {
            "expected_version_ids": [],
            "retrieved_version_ids": [],
            "expected_citations": [],
            "actual_citations": [],
            "answer_supported": True,
            "temporal_match": True,
            "expected_abstain": True,
            "actual_abstain": True,
        },
    ]
    eval_file.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    scores = evaluate(eval_file)
    assert scores["questions"] == 2
    assert scores["retrieval_hit_rate"] == 1.0
    assert scores["citation_precision"] == 1.0
    assert scores["abstention_accuracy"] == 1.0
