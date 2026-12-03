from pathlib import Path

from streamlit.components.v2 import component


mount_slice = component(
    "cta_slice_viewer",
    html="""
    <div class="slice-control">
      <label for="slice-position"></label>
      <div class="slice-slider">
        <input id="slice-position" type="range" min="0" step="1">
        <output for="slice-position" aria-hidden="true"></output>
      </div>
    </div>
    <div class="viewer">
      <svg class="stage" tabindex="0" preserveAspectRatio="xMidYMid meet">
        <foreignObject>
          <div class="slice-stack" xmlns="http://www.w3.org/1999/xhtml">
            <canvas class="cta"></canvas>
            <canvas class="mask" hidden></canvas>
          </div>
        </foreignObject>
      </svg>
      <div class="toolbar">
        <button data-action="box" title="Box zoom" aria-label="Box zoom" aria-pressed="false">□</button>
        <button data-action="in" title="Zoom in" aria-label="Zoom in">+</button>
        <button data-action="out" title="Zoom out" aria-label="Zoom out">−</button>
        <button data-action="reset" title="Reset view" aria-label="Reset view">⌂</button>
      </div>
      <div class="selection" hidden></div>
      <div class="tooltip" hidden></div>
    </div>
    """,
    css="""
    .slice-control {
      --slice-header: #30343b;
      --slice-progress: var(--cta-viewer-progress, #fff);
      --slice-track: var(--cta-viewer-slider-track, rgb(255 255 255 / 34%));
      display: grid;
      grid-template-columns: var(--cta-viewer-slider-label-width, 4.2rem) minmax(0, 1fr);
      align-items: center;
      gap: .5rem;
      height: var(--cta-slice-control-height, 2.25rem);
      box-sizing: border-box;
      padding-inline: .625rem;
      background: var(--slice-header);
      color: var(--cta-viewer-slider-ink, #fbf9f6);
      font-size: .8125rem;
    }
    .slice-control[data-plane="axial"] { --slice-header: light-dark(#6d242d, #c02e4f); }
    .slice-control[data-plane="coronal"] { --slice-header: light-dark(#1f513b, #007f59); }
    .slice-control[data-plane="sagittal"] { --slice-header: light-dark(#624a17, #976400); }
    .slice-slider { display: grid; grid-template-columns: minmax(0, 1fr) var(--cta-viewer-slider-value-width, 3ch);
      align-items: center; gap: .625rem; }
    output { font-variant-numeric: tabular-nums; text-align: end; }
    input[type="range"] {
      appearance: none;
      display: block;
      width: 100%;
      margin: 0;
      height: 1.25rem;
      background: transparent;
      cursor: pointer;
    }
    input[type="range"]::-webkit-slider-runnable-track {
      height: .25rem;
      border-radius: 1rem;
      background: linear-gradient(to right, var(--slice-progress) var(--slice-position, 0%),
        var(--slice-track) var(--slice-position, 0%));
    }
    input[type="range"]::-webkit-slider-thumb {
      appearance: none;
      width: .8rem;
      height: .8rem;
      margin-top: -.275rem;
      border-radius: 50%;
      background: var(--slice-progress);
    }
    input[type="range"]::-moz-range-track { height: .25rem; border-radius: 1rem; background: var(--slice-track); }
    input[type="range"]::-moz-range-progress { height: .25rem; border-radius: 1rem; background: var(--slice-progress); }
    input[type="range"]::-moz-range-thumb {
      width: .8rem;
      height: .8rem;
      border: none;
      border-radius: 50%;
      background: var(--slice-progress);
    }
    input[type="range"]:focus-visible { outline: 2px solid var(--cta-viewer-slider-ink, #fff); outline-offset: 2px; }
    .viewer { position: relative; height: var(--cta-viewer-height, 420px); overflow: hidden; background: #0c1117; }
    .stage { display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
    .stage:active { cursor: grabbing; }
    .stage.box { cursor: crosshair; }
    .stage foreignObject { pointer-events: none; }
    .slice-stack { position: relative; width: 100%; height: 100%; }
    .slice-stack canvas { position: absolute; inset: 0; width: 100%; height: 100%; image-rendering: pixelated; }
    .mask { opacity: var(--cta-mask-opacity, .45); pointer-events: none; }
    .mask[hidden] { display: none; }
    .toolbar { position: absolute; top: 4px; right: 4px; display: flex; opacity: 0; }
    .viewer:hover .toolbar, .viewer:focus-within .toolbar { opacity: 1; }
    button { border: 1px solid #8c99aa; border-radius: 2px; background: #18212d; color: #fff;
      cursor: pointer; font: 16px/22px sans-serif; width: 26px; padding: 0; }
    button:hover { background: #344458; }
    button[aria-pressed="true"] { background: #465b72; border-color: #fff; }
    button:focus-visible { outline: 2px solid #fff; outline-offset: -3px; }
    .tooltip { position: absolute; pointer-events: none; padding: 4px 7px; color: #fff;
      background: #0c1117dd; font: 12px sans-serif; white-space: nowrap; }
    .selection { position: absolute; pointer-events: none; border: 1px solid #eef3fa;
      background: #eef3fa26; }
    """,
    js=Path(__file__).with_name("slice_viewer.js").read_text(encoding="utf-8"),
)
