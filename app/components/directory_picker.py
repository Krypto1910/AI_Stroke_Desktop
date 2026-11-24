from pathlib import Path


def pick_directory(current_directory: str) -> str:
    """Open a local folder chooser and return an empty string on cancellation."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise RuntimeError("Folder browsing is unavailable. Enter the export path manually.") from exc

    initial = Path(current_directory).expanduser() if current_directory.strip() else Path.home()
    while not initial.is_dir() and initial != initial.parent:
        initial = initial.parent

    try:
        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            return filedialog.askdirectory(
                parent=root,
                title="Choose export directory",
                initialdir=str(initial if initial.is_dir() else Path.home()),
                mustexist=True,
            )
        finally:
            root.destroy()
    except tk.TclError as exc:
        raise RuntimeError("Could not open the folder picker. Enter the export path manually.") from exc
