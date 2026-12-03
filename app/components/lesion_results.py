from streamlit.components.v2 import component


mount_lesion_results = component(
    "cta_lesion_results",
    html="""
    <section class="findings" aria-labelledby="results-title">
      <header class="results-heading">
        <h2 id="results-title">Detection results</h2>
        <p class="result-count"></p>
      </header>
      <div class="risk" hidden>
        <h3>Size-based risk</h3>
        <div class="gauge" aria-hidden="true"><div class="gauge-needle"></div></div>
        <p class="risk-category" aria-live="polite"></p>
        <ul class="risk-legend">
          <li><strong>Low</strong><span>&lt; 3 mm</span></li>
          <li><strong>Medium</strong><span>3–7 mm</span></li>
          <li><strong>High</strong><span>&gt; 7 mm</span></li>
        </ul>
        <p class="risk-note">Based on maximum diameter only. No rupture probability is estimated.</p>
      </div>
      <p class="no-results" hidden>The model detected no aneurysm candidates at the current settings.</p>
      <div class="result-list" role="group" aria-label="Aneurysm candidates" hidden></div>
      <template class="result-template">
        <button type="button" class="finding" aria-pressed="false">
          <span class="finding-title"><strong></strong><span aria-hidden="true">↗</span></span>
          <span class="measurements">
            <span><small>Max diameter</small><span data-measure="max"></span></span>
            <span title="Mean of the three orthogonal spans of the segmented region"><small>Mean diameter</small><span data-measure="mean"></span></span>
            <span><small>Volume</small><span data-measure="volume"></span></span>
          </span>
        </button>
      </template>
    </section>
    """,
    css="""
    .findings {
      --line: color-mix(in srgb, currentColor 16%, transparent);
      --muted: var(--cta-panel-muted, #555f5c);
      --accent: var(--cta-panel-accent, #205b48);
      color: var(--cta-panel-ink, #242a28);
      background: var(--cta-panel-surface, #fff);
      border: 1px solid var(--line);
      border-radius: .75rem;
      padding: 1rem;
      font-size: .875rem;
    }
    .findings [hidden] { display: none; }
    h2, h3, p { margin: 0; }
    h2 { font-size: 1.125rem; line-height: 1.25; }
    h3 { font-size: .875rem; }
    .result-count, .no-results { color: var(--muted); margin-top: .375rem; }
    .risk { display: grid; gap: .5rem; border-block: 1px solid var(--line);
      margin-block: .8rem; padding-block: .75rem; text-align: center; }
    .gauge {
      --low: #25735d;
      --medium: #a7741b;
      --high: #aa4148;
      --hub-radius: .2rem;
      position: relative; width: min(100%, 10.25rem); aspect-ratio: 2; margin: .1rem auto 0;
      overflow: hidden;
    }
    .gauge::before {
      content: ""; position: absolute; inset: 0 0 auto; aspect-ratio: 1; border-radius: 50%;
      background: conic-gradient(from 270deg, var(--low) 0deg 59deg, transparent 59deg 61deg,
        var(--medium) 61deg 119deg, transparent 119deg 121deg, var(--high) 121deg 180deg, transparent 180deg);
      mask: radial-gradient(circle closest-side, transparent 75%, #000 76%);
    }
    .gauge-needle { position: absolute; bottom: var(--hub-radius); left: calc(50% - 1px); width: 2px;
      height: 66%; border-radius: 2px; background: currentColor; transform-origin: bottom center;
      transform: rotate(var(--angle, -60deg)); }
    .gauge::after { content: ""; position: absolute; bottom: 0; left: calc(50% - var(--hub-radius));
      width: calc(2 * var(--hub-radius)); height: calc(2 * var(--hub-radius)); border-radius: 50%; background: currentColor; }
    .risk-category { min-height: 1lh; font-weight: 650; }
    .risk-legend, .measurements { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .4rem; }
    .risk-legend { margin: .15rem 0 0; padding: 0; list-style: none; font-size: .75rem; }
    .risk-legend span, .risk-note, small { display: block; color: var(--muted); font-size: .7375rem; }
    .result-list { position: relative; display: grid; grid-auto-rows: max-content; gap: .55rem;
      overflow-y: auto; overscroll-behavior-y: contain; box-sizing: border-box; padding: 2px; margin: -2px; }
    .result-list[data-scrollable] { scrollbar-gutter: stable; }
    .finding { text-align: left; font: inherit; color: inherit; background: transparent;
      border: 1px solid var(--line); border-radius: .5rem; padding: .6rem; cursor: pointer; width: 100%; }
    .finding:hover { border-color: var(--accent); }
    .finding[aria-pressed="true"] { border-color: var(--accent);
      background: color-mix(in srgb, var(--accent) 10%, transparent); }
    .finding:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
    .finding-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: .45rem; }
    .measurements { font-variant-numeric: tabular-nums; }
    .measurements small { line-height: 1.15; margin-bottom: .15rem; }
    """,
    js="""
    export default function render({data, parentElement, setTriggerValue}) {
        const panel = parentElement.querySelector(".findings");
        const list = panel.querySelector(".result-list");
        const risk = panel.querySelector(".risk");
        const regions = data.regions;
        const count = regions.length;
        panel.querySelector(".result-count").textContent = count === 1 ? "1 aneurysm candidate" : `${count} aneurysm candidates`;
        panel.querySelector(".no-results").hidden = count > 0;
        risk.hidden = list.hidden = count === 0;
        list.toggleAttribute("data-scrollable", count > 3);
        if (count <= 3) list.style.removeProperty("max-block-size");
        if (!count) {
            list.replaceChildren();
            delete list.dataset.analysis;
            return;
        }

        if (list.dataset.analysis !== data.analysis) {
            const template = panel.querySelector("template");
            list.replaceChildren(...regions.map(region => {
                const card = template.content.firstElementChild.cloneNode(true);
                card.dataset.region = region.id;
                card.querySelector(".finding-title strong").textContent = `Aneurysm ${region.id}`;
                card.querySelector('[data-measure="max"]').textContent = `${region.max.toFixed(2)} mm`;
                card.querySelector('[data-measure="mean"]').textContent = `${region.mean.toFixed(2)} mm`;
                card.querySelector('[data-measure="volume"]').textContent = `${region.volume.toFixed(2)} mm³`;
                return card;
            }));
            list.dataset.analysis = data.analysis;
            list.scrollTop = 0;
        }

        let resize;
        if (count > 3) {
            const third = list.children[2];
            const fitThree = () => {
                const paddingBottom = parseFloat(getComputedStyle(list).paddingBottom);
                list.style.maxBlockSize = `${Math.ceil(third.offsetTop + third.offsetHeight + paddingBottom)}px`;
            };
            fitThree();
            resize = new ResizeObserver(fitThree);
            for (const card of [...list.children].slice(0, 3)) resize.observe(card);
        }

        let selected = data.selected;
        const select = selectedId => {
            const region = regions.find(item => item.id === selectedId);
            const [label, angle] = !region || region.max < 3 ? ["Low", -60] : region.max <= 7 ? ["Medium", 0] : ["High", 60];
            risk.querySelector(".gauge").style.setProperty("--angle", `${angle}deg`);
            risk.querySelector(".risk-category").textContent = region ? `Aneurysm ${region.id} · ${label}` : "";
            for (const button of list.children) {
                button.setAttribute("aria-pressed", String(Number(button.dataset.region) === selectedId));
            }
        };
        select(selected);
        const onClick = event => {
            const region = regions.find(item => item.id === Number(event.target.closest("button")?.dataset.region));
            if (!region) return;
            selected = selected === region.id ? null : region.id;
            select(selected);
            setTriggerValue("selected", {analysis: data.analysis, id: selected});
        };
        list.addEventListener("click", onClick);
        return () => {
            resize?.disconnect();
            list.removeEventListener("click", onClick);
        };
    }
    """,
)
