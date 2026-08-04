from app.services.history import storage


def test_save_and_get_run(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_history.db")
    storage.init_db()

    response = {
        "reports": {
            "iso27001": {"compliance_score_percent": 61.8},
            "dpdp": {"compliance_score_percent": 9.1},
        },
        "llm_provider_used": "ollama",
    }
    run_id = storage.save_run("policy.txt", "iso27001,dpdp", "ollama", "embeddings", response)

    stored = storage.get_run(run_id)
    assert stored is not None
    assert stored["filename"] == "policy.txt"
    assert stored["iso_compliance_score"] == 61.8
    assert stored["dpdp_compliance_score"] == 9.1
    assert stored["report_json"]["llm_provider_used"] == "ollama"


def test_save_run_without_dpdp_leaves_dpdp_score_null(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_history.db")
    storage.init_db()

    response = {"reports": {"iso27001": {"compliance_score_percent": 40.0}}}
    run_id = storage.save_run("iso_only.txt", "iso27001", "ollama", "tfidf", response)

    stored = storage.get_run(run_id)
    assert stored["iso_compliance_score"] == 40.0
    assert stored["dpdp_compliance_score"] is None


def test_list_runs_orders_newest_first(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_history.db")
    storage.init_db()

    storage.save_run("first.txt", "iso27001", "ollama", "tfidf", {"reports": {}})
    storage.save_run("second.txt", "iso27001", "ollama", "tfidf", {"reports": {}})

    runs = storage.list_runs()
    assert [r["filename"] for r in runs] == ["second.txt", "first.txt"]


def test_list_runs_respects_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_history.db")
    storage.init_db()

    for i in range(5):
        storage.save_run(f"doc{i}.txt", "iso27001", "ollama", "tfidf", {"reports": {}})

    assert len(storage.list_runs(limit=2)) == 2


def test_get_run_returns_none_for_missing_id(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_history.db")
    storage.init_db()
    assert storage.get_run(9999) is None
