"""Mocked protocol regressions for truthful local inference measurements."""

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import psutil
import pytest
from fastapi.testclient import TestClient

from backend.brain import benchmark, cli_benchmark
from backend.brain.ollama import OllamaProvider


@pytest.fixture
def protocol(monkeypatch, tmp_path):
    state = SimpleNamespace(
        stream=[{"message": {"thinking": "internal"}}, {"message": {"content": ""}},
                {"message": {"content": "Several output tokens"}},
                {"message": {"content": " in just two chunks."}},
                {"done": True, "eval_count": 17, "eval_duration": 2_000_000_000}],
        requests=[], answers=["OK", '{"status":"ready"}', "Main aapki madad karta hoon."],
        status=200,
    )
    provider = OllamaProvider(base_url="http://ollama.test")
    monkeypatch.setattr(provider, "list_models", AsyncMock(return_value=[{"name": "installed"}]))
    real_client = httpx.AsyncClient

    def handle(request):
        payload = json.loads(request.content)
        state.requests.append(payload)
        if payload["stream"]:
            return httpx.Response(state.status, text="\n".join(json.dumps(frame) for frame in state.stream))
        content = "OK" if payload["options"]["num_predict"] == 1 else state.answers.pop(0)
        return httpx.Response(200, json={"message": {"content": content}, "done": True})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handle), **kwargs))
    monkeypatch.setattr(benchmark, "latest_benchmark_path", lambda: tmp_path / "local-runtime/benchmarks/latest_benchmark.json")
    monkeypatch.setattr(benchmark, "kill_switch", SimpleNamespace(is_halted=False))
    state.runner = benchmark.HardwareBenchmark(provider)
    return state


async def test_server_tokens_and_first_visible_text_not_chunk_count(protocol, monkeypatch):
    monkeypatch.setattr(benchmark, "time", SimpleNamespace(perf_counter=Mock(side_effect=[0, 1, 2, 5, 7])))
    result = await protocol.runner.run_benchmark("installed")
    assert result.total_tokens == 17  # There are only two visible chunks.
    assert result.tokens_per_sec == 8.5
    assert result.ttft_sec == 3  # Thinking/empty frames cannot start the timer.
    assert result.quality_score == 3
    saved = json.loads(benchmark.latest_benchmark_path().read_text())
    assert saved[0]["measurement_source"] == "ollama_eval_metrics"
    assert saved[0]["memory_measurement"] == "sampled_process_rss"
    assert not list(benchmark.latest_benchmark_path().parent.glob("*.tmp"))
    for request in protocol.requests:
        assert request["think"] is False
        assert request["options"]["num_gpu"] == 0
        assert 0 < request["options"]["num_predict"] <= 160


@pytest.mark.parametrize("stream", [
    [{"message": {"content": "incomplete"}}],
    [{"done": True, "eval_count": 1, "eval_duration": 1}],
    [{"message": {"content": "text"}}, {"done": True}],
    [{"message": {"content": "text"}}, {"done": True, "eval_count": 2, "eval_duration": 0}],
    [{"message": {"content": "text"}}, {"done": True, "eval_count": True, "eval_duration": 5}],
    [{"error": "model failed"}],
])
async def test_incomplete_or_missing_metrics_never_report_success(protocol, stream):
    benchmark.save_benchmarks([{"previous": "completed"}])
    original = benchmark.latest_benchmark_path().read_bytes()
    protocol.stream = stream
    with pytest.raises(RuntimeError, match="unavailable"):
        await protocol.runner.run_benchmark("installed")
    assert benchmark.latest_benchmark_path().read_bytes() == original


async def test_http_failure_is_not_benchmarked_as_zero(protocol):
    protocol.status = 503
    with pytest.raises(httpx.HTTPStatusError):
        await protocol.runner.run_benchmark("installed")
    assert not benchmark.latest_benchmark_path().exists()


async def test_unknown_model_is_not_substituted(protocol):
    with pytest.raises(ValueError, match="not installed"):
        await protocol.runner.run_benchmark("not-installed")
    assert protocol.requests == []


async def test_kill_switch_prevents_requests(protocol, monkeypatch):
    monkeypatch.setattr(benchmark, "kill_switch", SimpleNamespace(is_halted=True))
    with pytest.raises(RuntimeError, match="emergency stop"):
        await protocol.runner.run_benchmark("installed")
    assert protocol.requests == []


async def test_smoke_quality_does_not_accept_embedded_ok_or_wrapped_json(protocol):
    protocol.answers = ["NOT OK", 'Here is {"status":"ready"}', "The mainstream subject is software."]
    result = await protocol.runner.run_benchmark("installed")
    assert result.quality_score == 0


async def test_cli_unknown_target_does_not_benchmark_all_models(protocol, monkeypatch, capsys):
    provider = SimpleNamespace(is_reachable=AsyncMock(return_value=True),
                               list_models=AsyncMock(return_value=[{"name": "installed"}]))
    monkeypatch.setattr(cli_benchmark, "OllamaProvider", lambda: provider)
    monkeypatch.setattr(sys, "argv", ["benchmark", "not-installed"])
    with pytest.raises(SystemExit) as result:
        await cli_benchmark.run_cli()
    assert result.value.code == 1
    assert "no other model was tested" in capsys.readouterr().out
    assert protocol.requests == []


def test_rss_sample_includes_runner_descendants_once(monkeypatch):
    gib = 1024**3
    processes = [
        SimpleNamespace(pid=3, info={"ppid": 2, "name": "runner.exe", "memory_info": SimpleNamespace(rss=gib)}),
        SimpleNamespace(pid=2, info={"ppid": 1, "name": "worker.exe", "memory_info": SimpleNamespace(rss=gib)}),
        SimpleNamespace(pid=1, info={"ppid": 0, "name": "ollama.exe", "memory_info": SimpleNamespace(rss=gib)}),
        SimpleNamespace(pid=4, info={"ppid": 0, "name": "unrelated.exe", "memory_info": SimpleNamespace(rss=gib)}),
    ]
    monkeypatch.setattr(psutil, "process_iter", lambda fields: iter(processes))
    assert benchmark.HardwareBenchmark()._get_ollama_process_rss_gb() == 3


def test_latest_results_require_auth_and_read_completed_local_measurements(protocol):
    from backend.api.app import create_app
    from backend.core.config import get_settings

    benchmark.save_benchmarks([{"measurement_source": "ollama_eval_metrics", "total_tokens": 17}])
    client = TestClient(create_app())
    assert client.get("/brain/benchmark/latest").status_code == 401
    response = client.get("/brain/benchmark/latest", headers={"Authorization": f"Bearer {get_settings().security.session_token}"})
    assert response.status_code == 200
    assert response.json() == [{"measurement_source": "ollama_eval_metrics", "total_tokens": 17}]


def test_real_snapshot_endpoint_returns_integral_local_database():
    from backend.api.app import create_app
    from backend.core.config import get_settings

    client = TestClient(create_app())
    assert client.post("/system/backup", json={}).status_code == 401
    response = client.post("/system/backup", json={}, headers={"Authorization": f"Bearer {get_settings().security.session_token}"})
    assert response.status_code == 200
    path = Path(response.json()["backup_path"])
    assert path.is_relative_to(get_settings().paths.data_dir)
    assert path.is_file()
    with sqlite3.connect(str(path)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


async def test_same_second_snapshots_preserve_each_other(tmp_path, monkeypatch):
    from backend.storage import database

    monkeypatch.setattr(database, "datetime", SimpleNamespace(now=lambda zone: SimpleNamespace(strftime=lambda fmt: "20260101_000000")))
    store = database.DatabaseManager(tmp_path / "jarvis.db")
    await store.execute_query("CREATE TABLE snapshot_proof(value TEXT)")
    await store.execute_query("INSERT INTO snapshot_proof VALUES (?)", ("first",))
    first = await store.create_backup()
    before = first.read_bytes()
    await store.execute_query("INSERT INTO snapshot_proof VALUES (?)", ("second",))
    second = await store.create_backup()
    assert first != second
    assert first.read_bytes() == before
    with sqlite3.connect(str(first)) as old, sqlite3.connect(str(second)) as new:
        assert old.execute("SELECT COUNT(*) FROM snapshot_proof").fetchone()[0] == 1
        assert new.execute("SELECT COUNT(*) FROM snapshot_proof").fetchone()[0] == 2
