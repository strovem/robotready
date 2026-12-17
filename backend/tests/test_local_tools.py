import socket
from types import SimpleNamespace

import pytest

from robotready.local import bind_local
from robotready.providers.vision.check import check, probe


def test_busy_port_preserves_existing_listener():
    with bind_local(0) as first, bind_local(first.getsockname()[1]) as second:
        assert first.getsockname() != second.getsockname()
        for listener in (first, second):
            assert listener.getsockname()[0] == "127.0.0.1"
            with socket.create_connection(listener.getsockname(), timeout=2):
                listener.accept()[0].close()


def test_public_mode_excludes_all_models(monkeypatch):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    assert [r["status"] for r in check()] == ["disabled"] * 3


@pytest.mark.parametrize("available,mock,expected", [
    (False, False, "unavailable"), (True, True, "failed"), (True, False, "ok"),
])
def test_probe_requires_real_inference(available, mock, expected):
    provider = SimpleNamespace(
        provider_name="fixture",
        status_info=lambda: dict(available=available, reason="missing", model_id="fixture",
                                 model_revision="v1"),
        analyze_image_bytes=lambda *args, **kwargs: SimpleNamespace(
            is_mock=mock, overlay_png="test", inference_time_ms=1),
    )
    assert probe(provider, b"")["status"] == expected


@pytest.mark.parametrize("code", [10013, 10048])
def test_windows_exclusive_port_fallback(monkeypatch, code):
    from unittest.mock import Mock
    sock = Mock()
    error = OSError()
    error.winerror = code
    sock.bind.side_effect = [error, None]
    monkeypatch.setattr(socket, "socket", lambda: sock)
    assert bind_local() is sock
    sock.bind.assert_called_with(("127.0.0.1", 0))
    sock.listen.assert_called_once()
