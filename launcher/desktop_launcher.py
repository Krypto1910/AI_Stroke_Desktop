from __future__ import annotations

import atexit
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request


APP_NAME = "AI Stroke"


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative


def user_log_path() -> Path:
    base = Path(os.getenv("LOCALAPPDATA", Path.home() / ".ai_stroke")) / "AI_Stroke" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    return base / "launcher.log"


def free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_server(url: str, process: subprocess.Popen, timeout: float = 45.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        return_code = process.poll()
        if return_code is not None:
            raise RuntimeError(f"Streamlit stopped with exit code {return_code}.")
        try:
            with urllib.request.urlopen(url, timeout=0.5) as response:
                if response.status < 500:
                    return
        except Exception:
            time.sleep(0.15)
    raise TimeoutError("Streamlit did not become ready before the timeout.")


class StreamlitServer:
    def __init__(self, port: int | None = None):
        self.port = port or free_local_port()
        self.process: subprocess.Popen | None = None
        self.log_handle = None
        self.upload_directory = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> str:
        if self.process and self.process.poll() is None:
            return self.url
        log_file = user_log_path()
        self.log_handle = log_file.open("a", encoding="utf-8")
        common = [
            "--global.developmentMode=false",
            "--server.address=127.0.0.1", f"--server.port={self.port}",
            "--server.headless=true", "--server.fileWatcherType=none",
            "--server.maxUploadSize=500",
            "--browser.gatherUsageStats=false", "--server.enableCORS=true",
            "--server.enableXsrfProtection=true",
        ]
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--streamlit-child", *common]
        else:
            command = [sys.executable, "-m", "streamlit", "run", str(resource_path("app/main.py")), *common]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.upload_directory = TemporaryDirectory(prefix="ai_stroke_uploads_", ignore_cleanup_errors=True)
        child_env = dict(os.environ, AI_STROKE_UPLOAD_DIR=self.upload_directory.name)
        self.process = subprocess.Popen(
            command, stdout=self.log_handle, stderr=subprocess.STDOUT,
            cwd=str(resource_path(".")), creationflags=creationflags, env=child_env,
        )
        wait_for_server(self.url, self.process)
        return self.url

    def stop(self) -> None:
        process = self.process
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        self.process = None
        if self.upload_directory is not None:
            self.upload_directory.cleanup()
            self.upload_directory = None
        if self.log_handle:
            self.log_handle.close()
            self.log_handle = None


def _run_streamlit_child() -> None:
    from streamlit.web.cli import main as streamlit_cli

    streamlit_cli.main(
        args=["run", str(resource_path("app/main.py")), *sys.argv[2:]],
        prog_name="streamlit",
        standalone_mode=False,
    )


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--analysis-worker":
        from app.state.analysis_worker import worker_main

        worker_main(sys.argv[2])
        return 0
    if "--streamlit-child" in sys.argv:
        _run_streamlit_child()
        return 0
    logging.basicConfig(filename=user_log_path(), level=logging.INFO)
    server = StreamlitServer()
    atexit.register(server.stop)
    try:
        url = server.start()
        if sys.platform == "win32" and not getattr(sys, "frozen", False):
            # This Chromium switch is for local development with WebView2.
            os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--force-high-performance-gpu")
        import webview
        window = webview.create_window(APP_NAME, url, width=1440, height=920, min_size=(1000, 700),
                                       maximized=True)
        window.events.closed += server.stop
        webview.start(debug=False, private_mode=True)
        return 0
    except Exception:
        logging.exception("Application startup failed")
        return 1
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
