from functools import cache
from pathlib import Path

from streamlit.components.v2 import component


@cache
def three_module_bytes():
    return (Path(__file__).parent / "vendor" / "three.module.js").read_bytes()


mount_volume = component(
    "cta_volume_viewer",
    html="""
    <section class="volume-viewer" aria-label="3D CTA volume">
      <div class="volume-control">
        <label for="volume-threshold" title="Adjust the CT-AAA density threshold.">Volume</label>
        <div class="volume-density">
          <input id="volume-threshold" type="range" min="-100" max="650" step="5" value="140"
                 aria-label="3D volume density threshold" disabled>
          <output for="volume-threshold" aria-hidden="true">140</output>
        </div>
      </div>
      <div class="volume-frame">
        <div class="volume-stage"></div>
        <div class="volume-focus" aria-hidden="true" hidden></div>
        <div class="volume-status" role="status">Loading 3D volume…</div>
        <div class="toolbar">
          <button data-action="box" type="button" title="Box zoom" aria-label="Box zoom" aria-pressed="false" disabled>□</button>
          <button data-action="in" type="button" title="Zoom in" aria-label="Zoom in" disabled>+</button>
          <button data-action="out" type="button" title="Zoom out" aria-label="Zoom out" disabled>−</button>
          <button data-action="reset" type="button" title="Reset view" aria-label="Reset view" disabled>⌂</button>
        </div>
      </div>
    </section>
    """,
    css="""
    .volume-control {
      --volume-progress: var(--cta-viewer-progress, #fff);
      --volume-track: var(--cta-viewer-slider-track, rgb(255 255 255 / 34%));
      display: grid;
      grid-template-columns: var(--cta-viewer-slider-label-width, 4.2rem) minmax(0, 1fr);
      align-items: center;
      gap: .5rem;
      height: var(--cta-slice-control-height, 2.25rem);
      box-sizing: border-box;
      padding-inline: .625rem;
      background: light-dark(#4c335f, #764cca);
      font-size: .8125rem;
      color: var(--cta-viewer-slider-ink, #fbf9f6);
    }
    .volume-density { display: grid; grid-template-columns: minmax(0, 1fr) var(--cta-viewer-slider-value-width, 3ch);
      align-items: center; gap: .625rem; }
    .volume-density input { appearance: none; display: block; width: 100%; min-width: 0; margin: 0; height: 1.25rem;
      background: transparent; cursor: pointer; }
    .volume-density input::-webkit-slider-runnable-track {
      height: .25rem;
      border-radius: 1rem;
      background: linear-gradient(to right, var(--volume-progress) var(--volume-threshold-position, 32%),
        var(--volume-track) var(--volume-threshold-position, 32%));
    }
    .volume-density input::-webkit-slider-thumb {
      appearance: none;
      width: .8rem;
      height: .8rem;
      margin-top: -.275rem;
      border-radius: 50%;
      background: var(--volume-progress);
    }
    .volume-density input::-moz-range-track { height: .25rem; border-radius: 1rem; background: var(--volume-track); }
    .volume-density input::-moz-range-progress { height: .25rem; border-radius: 1rem; background: var(--volume-progress); }
    .volume-density input::-moz-range-thumb {
      width: .8rem; height: .8rem; border: 0; border-radius: 50%; background: var(--volume-progress);
    }
    .volume-density output { justify-self: end; white-space: nowrap; font-variant-numeric: tabular-nums; }
    .volume-control input:disabled, button:disabled { cursor: default; opacity: .6; }
    .volume-control input:focus-visible { outline: 2px solid var(--cta-viewer-slider-ink, #fff); outline-offset: 2px; }
    .volume-frame { position: relative; overflow: hidden; background: #0c1117; }
    .volume-stage { height: var(--cta-viewer-height, 420px); }
    canvas { display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
    canvas:active { cursor: grabbing; }
    .volume-focus { position: absolute; top: 0; left: 0; width: 1.25rem; height: 1.25rem;
      pointer-events: none; border: 2px solid #fff; border-radius: 50%; box-shadow: 0 0 0 1px #151515; }
    .volume-status { position: absolute; inset: 0; display: grid; place-items: center; padding: 1rem;
      text-align: center; color: #eef3fa; pointer-events: none; }
    .volume-status[hidden] { display: none; }
    .toolbar { position: absolute; top: 4px; right: 4px; display: flex; opacity: 0; }
    .volume-frame:hover .toolbar, .volume-frame:focus-within .toolbar { opacity: 1; }
    @media (hover: none) { .toolbar { opacity: 1; } }
    button { border: 1px solid #8c99aa; border-radius: 2px; background: #18212d; color: #fff;
      cursor: pointer; font: 16px/22px sans-serif; width: 26px; padding: 0; }
    button:hover { background: #344458; }
    button[aria-pressed="true"] { background: #465b72; border-color: #fff; }
    button:focus-visible { outline: 2px solid #fff; outline-offset: -3px; }
    """,
    js=Path(__file__).with_name("volume_viewer.js").read_text(encoding="utf-8"),
)


mount_mask_controls = component(
    "cta_mask_controls",
    html="""
    <div class="mask-controls">
      <div class="viewer-settings-group" role="group" aria-label="Mask">
        <label class="viewer-switch"><input id="show-mask" type="checkbox" role="switch"> Show mask</label>
        <div class="opacity-setting">
          <label for="mask-opacity">Opacity</label>
          <input id="mask-opacity" type="range" min="0" max="1" step="0.01">
          <output for="mask-opacity" aria-hidden="true"></output>
        </div>
      </div>
      <div class="viewer-settings-group" role="group" aria-label="Volume">
        <label class="viewer-switch"><input id="render-3d" type="checkbox" role="switch"> 3D rendering</label>
        <label class="viewer-switch"><input id="display-roi" type="checkbox" role="switch" disabled> Display ROI</label>
      </div>
    </div>
    """,
    css="""
    .mask-controls {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: .75rem; font-size: .8125rem; color: var(--st-text-color);
      --slider-track: color-mix(in srgb, var(--st-text-color) 25%, transparent);
    }
    .viewer-settings-group {
      display: grid; grid-template-rows: repeat(2, minmax(1.125rem, auto));
      gap: .55rem; padding: .65rem .75rem; border-radius: .5rem;
      border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
      background: color-mix(in srgb, currentColor 4%, transparent);
    }
    .viewer-settings-group > .viewer-switch:first-child { font-weight: 600; }
    .viewer-switch { display: flex; gap: .5rem; align-items: center; white-space: nowrap; }
    .viewer-switch input { appearance: none; margin: 0; width: 1.75rem; height: 1rem;
      padding: .125rem; border-radius: 1rem; background: var(--slider-track); cursor: pointer; }
    .viewer-switch input::before { content: ""; display: block; width: .75rem; height: .75rem;
      border-radius: 50%; background: var(--st-text-color); }
    .viewer-switch input:checked { background: var(--st-primary-color); }
    .viewer-switch input:checked::before { transform: translateX(.75rem);
      background: var(--app-control-foreground, #fff); }
    .viewer-switch:has(:disabled) { opacity: .5; }
    .opacity-setting { display: grid; grid-template-columns: auto minmax(0, 1fr) 4ch;
      align-items: center; gap: .5rem; }
    #mask-opacity { appearance: none; width: 100%; height: 1.125rem; margin: 0; min-width: 0;
      background: transparent; cursor: pointer; }
    #mask-opacity::-webkit-slider-runnable-track { height: 4px; border-radius: 1rem;
      background: linear-gradient(to right, var(--st-primary-color) var(--opacity-position, 45%),
        var(--slider-track) var(--opacity-position, 45%)); }
    #mask-opacity::-webkit-slider-thumb { appearance: none; width: .75rem; height: .75rem;
      margin-top: calc(2px - .375rem); border-radius: 50%; background: var(--st-primary-color); }
    #mask-opacity::-moz-range-track { height: 4px; border-radius: 1rem; background: var(--slider-track); }
    #mask-opacity::-moz-range-progress { height: 4px; border-radius: 1rem; background: var(--st-primary-color); }
    #mask-opacity::-moz-range-thumb { width: .75rem; height: .75rem; border: 0;
      border-radius: 50%; background: var(--st-primary-color); }
    .mask-controls input:focus-visible { outline: 2px solid var(--st-primary-color); outline-offset: 2px; }
    .mask-controls input:disabled { opacity: .5; cursor: default; }
    output { text-align: end; font-variant-numeric: tabular-nums; }
    """,
    js="""
    const owners = new WeakMap();

    export default function render({data, parentElement, setTriggerValue}) {
        const controls = parentElement.querySelector(".mask-controls");
        const workspace = controls.getRootNode().host.closest(".st-key-cta-workspace");
        const show = controls.querySelector("#show-mask");
        const rendering = controls.querySelector("#render-3d");
        const roi = controls.querySelector("#display-roi");
        const opacity = controls.querySelector("#mask-opacity");
        const output = controls.querySelector("output");
        const events = new AbortController();
        const settings = `${data.volume}:${data.render3d}:${data.displayRoi}:${data.show}:${data.opacity}`;
        if (controls.dataset.settings !== settings) {
            show.checked = data.show;
            rendering.checked = Boolean(data.render3d);
            roi.checked = data.displayRoi;
            opacity.value = data.opacity;
            controls.dataset.settings = settings;
        }
        owners.set(workspace, controls);
        const paint = () => {
            const value = Number(opacity.value).toFixed(2);
            output.value = value;
            opacity.disabled = !show.checked;
            opacity.style.setProperty("--opacity-position", `${100 * Number(value)}%`);
            roi.disabled = !rendering.checked;
            workspace.dataset.ctaSettingsVolume = String(data.volume);
            workspace.dataset.ctaRender3d = String(rendering.checked);
            workspace.dataset.ctaDisplayRoi = String(roi.checked);
            workspace.style.setProperty("--cta-mask-opacity", show.checked ? value : "0");
            workspace.dispatchEvent(new Event("cta-viewer-settings-change"));
        };
        const commit = () => {
            paint();
            setTriggerValue("settings", {volume: data.volume, show: show.checked, opacity: Number(opacity.value),
                render3d: rendering.checked, displayRoi: roi.checked});
        };
        opacity.addEventListener("input", paint, {signal: events.signal});
        opacity.addEventListener("change", commit, {signal: events.signal});
        show.addEventListener("change", commit, {signal: events.signal});
        rendering.addEventListener("change", commit, {signal: events.signal});
        roi.addEventListener("change", commit, {signal: events.signal});
        paint();
        return () => {
            events.abort();
            queueMicrotask(() => {
                if (!controls.isConnected && owners.get(workspace) === controls) {
                    owners.delete(workspace);
                    workspace.style.removeProperty("--cta-mask-opacity");
                    delete workspace.dataset.ctaSettingsVolume;
                    delete workspace.dataset.ctaRender3d;
                    delete workspace.dataset.ctaDisplayRoi;
                    workspace.dispatchEvent(new Event("cta-viewer-settings-change"));
                }
            });
        };
    }
    """,
)
