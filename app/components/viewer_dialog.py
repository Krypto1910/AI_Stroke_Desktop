from pathlib import Path


VIEWER_DIALOG_JS = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")


def viewer_toolbar(*, disabled: bool = False) -> str:
    disabled_attr = " disabled" if disabled else ""
    return f"""
    <div class="toolbar">
      <button data-action="reset" type="button" title="Reset view" aria-label="Reset view"{disabled_attr}>⌂</button>
      <button data-action="in" type="button" title="Zoom in" aria-label="Zoom in"{disabled_attr}>+</button>
      <button data-action="out" type="button" title="Zoom out" aria-label="Zoom out"{disabled_attr}>−</button>
      <button data-action="expand" type="button" title="Enlarge viewer" aria-label="Enlarge viewer"
              aria-haspopup="dialog" aria-expanded="false"{disabled_attr}>
        <svg class="viewer-enlarge-icon" viewBox="0 0 16 16" aria-hidden="true">
          <path d="M6 2H2v4m8-4h4v4m0 4v4h-4m-4 0H2v-4"/>
        </svg>
        <svg class="viewer-restore-icon" viewBox="0 0 16 16" aria-hidden="true">
          <path d="M2 6h4V2m8 4h-4V2m4 8h-4v4m-8-4h4v4"/>
        </svg>
      </button>
    </div>
    """


def viewer_markup(content: str) -> str:
    return f"""
    <div class="viewer-shell">
      <div class="viewer-content">{content}</div>
      <dialog class="viewer-dialog" aria-label="Enlarged CTA viewer"></dialog>
    </div>
    """


VIEWER_DIALOG_CSS = """
    button[data-action="expand"] svg {
      display: block; width: 15px; height: 15px; margin: auto; fill: none;
      stroke: currentColor; stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round;
    }
    button[data-action="expand"][aria-expanded="false"] .viewer-restore-icon,
    button[data-action="expand"][aria-expanded="true"] .viewer-enlarge-icon { display: none; }
    .viewer-dialog {
      box-sizing: border-box; width: min(84vw, 80rem); height: min(82dvh, calc(100dvh - 5rem));
      max-width: none; max-height: none;
      margin: auto; padding: 0; border: 1px solid #6e7b82; border-radius: .625rem;
      background: #0c1117; color: #fff; overflow: hidden;
    }
    .viewer-dialog::backdrop { background: rgb(0 0 0 / 66%); }
    .viewer-dialog :is(.viewer-content, .volume-viewer) { height: 100%; display: flex; flex-direction: column; }
    .viewer-dialog .viewer-content { border-radius: inherit; overflow: hidden; }
    .viewer-dialog :is(.slice-control, .volume-control) { flex: none; }
    .viewer-dialog :is(.viewer, .volume-frame) { flex: 1; min-height: 0; }
    .viewer-dialog .volume-stage { height: 100%; }
"""
