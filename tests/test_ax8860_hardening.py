"""Regression tests for AX8860 runtime hardening, leak fixes, and WebUI safety."""
from __future__ import annotations

import asyncio
import json
import socket
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf

from voxweft import db
from voxweft.runtime import ax8860, orchestrator, server


class _FakeRawSocket:
    def __init__(self) -> None:
        self.shutdown_calls: list[int] = []
        self.closed = False

    def shutdown(self, how: int) -> None:
        self.shutdown_calls.append(how)

    def close(self) -> None:
        self.closed = True


class _FakeRawStream:
    def __init__(self, sock: _FakeRawSocket) -> None:
        self._fp = SimpleNamespace(raw=SimpleNamespace(_sock=sock))
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _FakeTTSResponse:
    def __init__(self, chunks: list[bytes]) -> None:
        self.status_code = 200
        self.headers = {"Content-Type": "audio/pcm; rate=48000"}
        self.sock = _FakeRawSocket()
        self.raw = _FakeRawStream(self.sock)
        self.closed = False
        self._chunks = chunks

    def iter_content(self, chunk_size: int = 19200):
        del chunk_size
        for chunk in self._chunks:
            if self.closed:
                break
            yield chunk

    def close(self) -> None:
        self.closed = True


def test_tts_stream_abort_shuts_down_socket_and_stops_iteration(monkeypatch) -> None:
    pcm = (np.zeros(9600, dtype=np.int16)).tobytes()
    fake_resp = _FakeTTSResponse([pcm, pcm, pcm])
    monkeypatch.setattr(ax8860.requests, "post", lambda *a, **kw: fake_resp)

    stream = ax8860.synthesize_stream("hello world")
    first = next(stream)
    assert isinstance(first, np.ndarray)
    assert len(first) == 9600

    stream.abort()
    assert fake_resp.sock.shutdown_calls == [socket.SHUT_RDWR]
    assert fake_resp.raw.closed is True
    assert fake_resp.closed is True
    assert list(stream) == []


def test_reference_voice_rejects_traversal_returns_copy_and_bounds_cache(
    monkeypatch, tmp_path: Path
) -> None:
    manifest = {}
    for idx in range(4):
        vid = f"voice_{idx}"
        manifest[vid] = {"text": f"sample {idx}"}
        sf.write(tmp_path / f"{vid}.wav", np.zeros(1600, dtype=np.float32), 16000)
    (tmp_path / "voices.json").write_text(json.dumps(manifest), encoding="utf-8")

    monkeypatch.setattr(ax8860, "AX_VOICE_DIR", tmp_path)
    monkeypatch.setattr(ax8860, "_VOICE_CACHE", {})
    monkeypatch.setattr(ax8860, "_VOICE_REQUEST_COUNT", {})
    monkeypatch.setattr(ax8860, "_VOICE_CACHE_MAX", 2)

    assert ax8860._reference_voice("../etc/passwd") == {}
    assert ax8860._reference_voice("voice/0") == {}

    first = ax8860._reference_voice("voice_0")
    assert first["ref_text"] == "sample 0"
    first["ref_text"] = "mutated"
    assert ax8860._reference_voice("voice_0")["ref_text"] == "sample 0"

    ax8860._reference_voice("voice_1")
    ax8860._reference_voice("voice_2")
    assert len(ax8860._VOICE_CACHE) == 2
    assert "voice_0" not in ax8860._VOICE_CACHE


def test_health_and_board_resources_close_http_responses(monkeypatch) -> None:
    closed: list[str] = []

    class _Resp:
        def __init__(self, url: str, payload: dict) -> None:
            self.url = url
            self.status_code = 200
            self.ok = True
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

        def close(self) -> None:
            closed.append(self.url)

    def _fake_get(url: str, timeout: float = 5.0):
        del timeout
        if url.endswith("/api/stats"):
            return _Resp(
                url,
                {
                    "mem": {"avail_kb": 4096 * 1024, "total_kb": 8192 * 1024, "used_kb": 4096 * 1024},
                    "cmm": {"used_kb": 1024 * 1024, "total_kb": 4096 * 1024},
                    "zones": [{"c": 52.5}],
                    "llama": {"process_count": 3, "rss_kb": 512 * 1024},
                },
            )
        return _Resp(url, {"data": [{"id": "demo-model"}]})

    monkeypatch.setattr(ax8860.requests, "get", _fake_get)
    info = ax8860.health()
    assert info["asr"]["ok"] is True
    assert info["translation"]["ok"] is True
    assert info["tts"]["ok"] is True
    assert info["resources"]["available"] is True
    assert info["resources"]["npu_temp_max_c"] == 52.5
    assert len(closed) == 4


def test_orchestrator_aclose_cancels_side_tasks_and_closes_segmenter() -> None:
    async def _run() -> None:
        async def _noop(_arg) -> None:
            return None

        orch = orchestrator.Orchestrator(
            mode="interpreter",
            src_lang="zh",
            tgt_lang="en",
            send_json=_noop,
            send_bytes=_noop,
            engines={},
            use_smart_turn=False,
        )
        cancelled = False

        async def _stuck() -> None:
            nonlocal cancelled
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                cancelled = True
                raise

        task = asyncio.create_task(_stuck())
        orch._side_tasks.add(task)
        await asyncio.sleep(0)
        gen_before = orch._gen
        await orch.aclose()
        assert cancelled is True
        assert orch._gen > gen_before
        assert orch.segmenter._dead is True
        assert not orch._side_tasks

    asyncio.run(_run())


def test_db_helpers_close_internal_connections(monkeypatch, tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    conn = sqlite3.connect(db_file)
    conn.executescript(db.SCHEMA)
    conn.execute("INSERT INTO intro VALUES ('zh', 1, '你好')")
    conn.commit()
    conn.close()

    opened: list[int] = []
    closed: list[int] = []
    real_connect = db.connect

    class _TrackedConn:
        def __init__(self, inner: sqlite3.Connection) -> None:
            self._inner = inner
            opened.append(id(self))

        def execute(self, *args, **kwargs):
            return self._inner.execute(*args, **kwargs)

        def close(self) -> None:
            closed.append(id(self))
            self._inner.close()

    monkeypatch.setattr(db, "connect", lambda *_a, **_kw: _TrackedConn(real_connect(db_file)))
    assert db.intro_lines("zh") == ["你好"]
    assert opened and opened == closed


def test_server_health_uses_short_ttl_cache(monkeypatch) -> None:
    calls = 0

    def _fake_health() -> dict:
        nonlocal calls
        calls += 1
        return {
            "asr": {"ok": True},
            "translation": {"ok": True},
            "tts": {"ok": True},
            "models": [],
            "endpoints": {},
            "resources": {"available": False},
        }

    monkeypatch.setattr(server, "AX_BACKEND", True)
    monkeypatch.setattr(server, "_HEALTH_CACHE_TTL", 10.0)
    monkeypatch.setattr(server, "_health_cache", {"expires_at": 0.0, "payload": None})
    monkeypatch.setattr(ax8860, "health", _fake_health)

    async def _run() -> tuple[dict, dict]:
        first = await server.health()
        second = await server.health()
        return json.loads(first.body), json.loads(second.body)

    first, second = asyncio.run(_run())
    assert first["ax8860"]["asr"]["ok"] is True
    assert second["ax8860"]["asr"]["ok"] is True
    assert calls == 1


def test_ax_web_html_hardening_guards() -> None:
    html = (
        Path(__file__).resolve().parents[1] / "voxweft" / "runtime" / "ax_web.html"
    ).read_text(encoding="utf-8")
    assert "$('modelGrid').innerHTML=" not in html
    assert "$('modelGrid').replaceChildren(...cards);" in html
    assert "const MAX_TURNS=200;" in html
    assert "if(healthInFlight) return;" in html
    assert "const evenBytes=Math.floor(buffer.byteLength/2)*2;" in html
    assert "const wasRecording=recording;" in html
    assert "if(wasRecording && ws?.readyState===1) setStage('asr');" in html
