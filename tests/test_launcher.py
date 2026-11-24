import subprocess
from unittest.mock import Mock, patch

from launcher.desktop_launcher import StreamlitServer, free_local_port, wait_for_server


def test_free_port_is_valid():
    assert 0 < free_local_port() < 65536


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


import pytest
