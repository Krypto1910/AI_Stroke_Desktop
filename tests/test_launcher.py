import subprocess
import sys
from unittest.mock import Mock, patch

import pytest
from streamlit.web import cli

from launcher.desktop_launcher import (
    StreamlitServer,
    _run_streamlit_child,
    configure_webview_downloads,
    free_local_port,
    wait_for_server,
)


def test_free_port_is_valid():
    assert 0 < free_local_port() < 65536


def test_webview_downloads_are_enabled():
    webview = Mock()
    webview.settings = {"ALLOW_DOWNLOADS": False}
    configure_webview_downloads(webview)
    assert webview.settings["ALLOW_DOWNLOADS"] is True


def test_stop_terminates_child():
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = None
    server = StreamlitServer()
    server.process = process
    server.stop()
    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=8)


def test_wait_server_detects_stopped_child():
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = 2
    with pytest.raises(RuntimeError):
        wait_for_server("http://127.0.0.1:1", process, timeout=0.1)


def test_packaged_streamlit_child_parses_server_options(monkeypatch):
    monkeypatch.setattr(sys, "argv", [
        "AI_Stroke.exe", "--streamlit-child",
        "--global.developmentMode=false",
        "--server.address=127.0.0.1", "--server.port=43210", "--server.headless=true",
    ])
    run = Mock()
    monkeypatch.setattr(cli, "_main_run", run)

    _run_streamlit_child()

    options = run.call_args.kwargs["flag_options"]
    assert options["global_developmentMode"] is False
    assert options["server_address"] == "127.0.0.1"
    assert options["server_port"] == 43210
    assert options["server_headless"] is True
