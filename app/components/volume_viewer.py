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
        <label class="volume-roi"><input id="display-roi" type="checkbox" role="switch" disabled> Display ROI</label>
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
      background: var(--cta-viewer-slider-background, #20553f);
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
    .volume-frame { position: relative; overflow: hidden; container-type: inline-size; background: #0c1117; }
    .volume-stage { height: var(--cta-viewer-height, 420px); }
    canvas { display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
    canvas:active { cursor: grabbing; }
    .volume-focus { position: absolute; top: 0; left: 0; width: 1.25rem; height: 1.25rem;
      pointer-events: none; border: 2px solid #fff; border-radius: 50%; box-shadow: 0 0 0 1px #151515; }
    .volume-status { position: absolute; inset: 0; display: grid; place-items: center; padding: 1rem;
      text-align: center; color: #eef3fa; pointer-events: none; }
    .volume-status[hidden] { display: none; }
    .volume-roi { position: absolute; top: 4px; left: 4px; display: flex; gap: .35rem;
      align-items: center; height: 24px; padding-inline: .4rem; white-space: nowrap;
      background: transparent; color: #fff; font-size: .69rem; }
    .volume-roi input { appearance: none; margin: 0; width: 1.375rem; height: .75rem; padding: 1px;
      border: 1px solid #fff; border-radius: 1rem; cursor: pointer; }
    .volume-roi input::before { content: ""; display: block; width: .5rem; height: .5rem;
      border-radius: 50%; background: #fff; }
    .volume-roi input:checked { background: #fff; }
    .volume-roi input:checked::before { background: #18212d; transform: translateX(.625rem); }
    .volume-roi input:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
    .toolbar { position: absolute; top: 4px; right: 4px; display: flex; }
    .volume-frame :is(.toolbar, .volume-roi) { opacity: 0; pointer-events: none; }
    .volume-frame:hover :is(.toolbar, .volume-roi),
    .volume-frame :is(.toolbar, .volume-roi):has(:focus-visible) { opacity: 1; pointer-events: auto; }
    .volume-frame:hover .volume-roi:has(:disabled) { opacity: .55; }
    button { border: 1px solid #8c99aa; border-radius: 2px; background: transparent; color: #fff;
      text-shadow: 0 1px 3px #000;
      cursor: pointer; font: 16px/22px sans-serif; width: 26px; padding: 0; }
    button:hover { border-color: #fff; }
    button[aria-pressed="true"] { border-color: #fff; box-shadow: inset 0 -2px #fff; }
    button:focus-visible { outline: 2px solid #fff; outline-offset: -3px; }
    @container (max-width: 13rem) {
      .volume-roi { gap: .25rem; padding-inline: .25rem; font-size: .625rem; }
      .toolbar button { width: 22px; }
    }
    """,
    js=Path(__file__).with_name("volume_viewer.js").read_text(encoding="utf-8"),
)


mount_mask_controls = component(
    "cta_mask_controls",
    html="""
    <div class="mask-controls" role="group" aria-label="Mask">
      <label class="viewer-switch"><input id="show-mask" type="checkbox" role="switch"> Show mask</label>
      <div class="opacity-setting">
        <label for="mask-opacity">Opacity</label>
        <input id="mask-opacity" type="range" min="0" max="1" step="0.01">
        <output for="mask-opacity" aria-hidden="true"></output>
      </div>
    </div>
    """,
    css="""
    .mask-controls {
      display: grid; grid-template-rows: repeat(2, minmax(1.125rem, auto));
      gap: .55rem; padding: .75rem 1rem; border-radius: .75rem;
      font-size: .8125rem; color: var(--cta-panel-ink, #242a28);
      --slider-track: color-mix(in srgb, currentColor 25%, transparent);
      --mask-accent: var(--cta-panel-accent, #205b48);
      border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
      background: var(--cta-panel-surface, #fff);
    }
    .viewer-switch { display: flex; gap: .5rem; align-items: center; white-space: nowrap; font-weight: 600; }
    .viewer-switch input { appearance: none; margin: 0; width: 1.75rem; height: 1rem;
      padding: .125rem; border-radius: 1rem; background: var(--slider-track); color: inherit; cursor: pointer; }
    .viewer-switch input::before { content: ""; display: block; width: .75rem; height: .75rem;
      border-radius: 50%; background: currentColor; }
    .viewer-switch input:checked { background: var(--mask-accent); }
    .viewer-switch input:checked::before { transform: translateX(.75rem);
      background: #fff; }
    .viewer-switch:has(:disabled) { opacity: .5; }
    .opacity-setting { display: grid; grid-template-columns: auto minmax(0, 1fr) 4ch;
      align-items: center; gap: .5rem; }
    #mask-opacity { appearance: none; width: 100%; height: 1.125rem; margin: 0; min-width: 0;
      background: transparent; cursor: pointer; }
    #mask-opacity::-webkit-slider-runnable-track { height: 4px; border-radius: 1rem;
      background: linear-gradient(to right, var(--mask-accent) var(--opacity-position, 45%),
        var(--slider-track) var(--opacity-position, 45%)); }
    #mask-opacity::-webkit-slider-thumb { appearance: none; width: .75rem; height: .75rem;
      margin-top: calc(2px - .375rem); border-radius: 50%; background: var(--mask-accent); }
    #mask-opacity::-moz-range-track { height: 4px; border-radius: 1rem; background: var(--slider-track); }
    #mask-opacity::-moz-range-progress { height: 4px; border-radius: 1rem; background: var(--mask-accent); }
    #mask-opacity::-moz-range-thumb { width: .75rem; height: .75rem; border: 0;
      border-radius: 50%; background: var(--mask-accent); }
    .mask-controls input:focus-visible { outline: 2px solid var(--mask-accent); outline-offset: 2px; }
    .mask-controls input:disabled { opacity: .5; cursor: default; }
    output { text-align: end; font-variant-numeric: tabular-nums; }
    """,
    js="""
    const owners = new WeakMap();

    export default function render({data, parentElement, setTriggerValue}) {
        const controls = parentElement.querySelector(".mask-controls");
        const workspace = controls.getRootNode().host.closest(".st-key-cta-workspace");
        const show = controls.querySelector("#show-mask");
        const opacity = controls.querySelector("#mask-opacity");
        const output = controls.querySelector("output");
        const events = new AbortController();
        const settings = `${data.volume}:${data.show}:${data.opacity}`;
        if (controls.dataset.settings !== settings) {
            show.checked = data.show;
            opacity.value = data.opacity;
            controls.dataset.settings = settings;
        }
        owners.set(workspace, controls);
        const paint = () => {
            const value = Number(opacity.value).toFixed(2);
            output.value = value;
            opacity.disabled = !show.checked;
            opacity.style.setProperty("--opacity-position", `${100 * Number(value)}%`);
            workspace.style.setProperty("--cta-mask-opacity", show.checked ? value : "0");
            workspace.dispatchEvent(new Event("cta-viewer-settings-change"));
        };
        const commit = () => {
            paint();
            setTriggerValue("settings", {volume: data.volume, show: show.checked, opacity: Number(opacity.value)});
        };
        opacity.addEventListener("input", paint, {signal: events.signal});
        opacity.addEventListener("change", commit, {signal: events.signal});
        show.addEventListener("change", commit, {signal: events.signal});
        paint();
        return () => {
            events.abort();
            queueMicrotask(() => {
                if (!controls.isConnected && owners.get(workspace) === controls) {
                    owners.delete(workspace);
                    workspace.style.removeProperty("--cta-mask-opacity");
                    workspace.dispatchEvent(new Event("cta-viewer-settings-change"));
                }
            });
        };
    }
    """,
)
