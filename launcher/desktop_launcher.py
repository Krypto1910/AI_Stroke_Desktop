from __future__ import annotations

import atexit
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
import urllib.request


APP_NAME = "AI Stroke"
MAIN_VIEW_READY = """(() => {
  if (location.hostname !== '127.0.0.1') return false;
  return new Promise(resolve => {
    const check = () => {
      const app = document.querySelector('[data-testid="stApp"]');
      const state = app?.dataset.testScriptState;
      if (state !== 'notRunning' && state !== 'compilationError') return;
      const notice = app.querySelector('#cta-information-title');
      const controls = app.querySelector('[data-testid="stFileUploader"]');
      const runButton = app.querySelector('.st-key-detection-action button');
      const error = app.querySelector('[data-testid="stException"], [data-testid="stAlertContentError"]');
      if (!(notice?.getClientRects().length && controls && runButton) && !error?.getClientRects().length) return;
      observer.disconnect();
      // Release the initial theme override so the theme menu can save changes.
      const url = new URL(location.href);
      url.searchParams.delete('embed_options');
      history.replaceState(history.state, '', url);
      document.fonts.ready.then(() => resolve(true));
    };
    const observer = new MutationObserver(check);
    observer.observe(document.body, {
      childList: true, subtree: true, attributes: true, attributeFilter: ['data-test-script-state']
    });
    check();
  });
})()"""


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative


def configure_webview_downloads(webview_module) -> None:
    """Enable browser-initiated downloads and the native Windows Save As dialog."""
    webview_module.settings["ALLOW_DOWNLOADS"] = True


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
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.05)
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

    @property
    def health_url(self) -> str:
        return f"{self.url}/_stcore/health"

    def start(self, *, wait: bool = True) -> str:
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
        if wait:
            wait_for_server(self.health_url, self.process)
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
        url = server.start(wait=False)
        process = server.process
        if sys.platform == "win32" and not getattr(sys, "frozen", False):
            # This Chromium switch is for local development with WebView2.
            os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--force-high-performance-gpu")
        import webview
        configure_webview_downloads(webview)
        window = webview.create_window(
            APP_NAME, width=1440, height=920, min_size=(1000, 700),
            maximized=True, hidden=True, background_color="#f2e9d8",
        )
        window.events.closed += server.stop
        ready = Event()
        startup_failed = False

        def watch_main_view() -> None:
            if not ready.is_set():
                window.evaluate_js(MAIN_VIEW_READY, lambda loaded: ready.set() if loaded is True else None)

        window.events.loaded += watch_main_view

        def open_app() -> None:
            nonlocal startup_failed
            try:
                wait_for_server(server.health_url, process)
                # Pick Light before Streamlit starts so the first page does not reload on a dark system.
                window.load_url(f"{url}?embed_options=light_theme&embed_options=hide_loading_screen")
                if not ready.wait(30):
                    raise TimeoutError("The AI Stroke interface did not finish loading.")
                window.show()
            except Exception:
                if not window.events.closed.is_set():
                    startup_failed = True
                    logging.exception("Application startup failed")
                    window.destroy()

        icon = resource_path("assets/AI_Stroke_Sagittal.ico")
        webview.start(open_app, debug=False, private_mode=True, icon=str(icon) if icon.is_file() else None)
        return int(startup_failed)
    except Exception:
        logging.exception("Application startup failed")
        return 1
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
