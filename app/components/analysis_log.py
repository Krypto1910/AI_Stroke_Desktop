from streamlit.components.v2 import component


mount_analysis_log = component(
    "cta_analysis_log",
    html="""
    <details class="analysis-log">
      <summary>Analysis log</summary>
      <div class="log-body">
        <pre tabindex="0" aria-label="Analysis log messages"></pre>
        <button type="button" class="copy-log" aria-label="Copy analysis log">Copy</button>
      </div>
    </details>
    """,
    css="""
    .analysis-log {
      color: var(--st-text-color);
      border: 1px solid color-mix(in srgb, currentColor 24%, transparent);
      border-radius: .5rem;
      overflow: hidden;
    }
    summary {
      display: flex; align-items: center; gap: .65rem;
      min-height: 2.375rem; padding-inline: 1rem;
      background: light-dark(var(--cta-notice-surface, #f9f7f1), #22211e);
      cursor: pointer; list-style: none; transition: background-color 90ms ease;
    }
    summary::-webkit-details-marker { display: none; }
    summary::before {
      content: ""; width: .4rem; height: .4rem; flex: none;
      border-right: 2px solid currentColor; border-bottom: 2px solid currentColor;
      transform: rotate(-45deg);
    }
    .analysis-log[open] summary {
      box-shadow: inset 0 -1px color-mix(in srgb, currentColor 24%, transparent);
    }
    .analysis-log[open] summary::before { transform: rotate(45deg); }
    summary:hover { background: light-dark(#efede5, #30322f); }
    summary:focus-visible, pre:focus-visible, button:focus-visible {
      outline: 2px solid var(--st-primary-color); outline-offset: -2px;
    }
    .log-body {
      position: relative; margin: .375rem 1rem; border-radius: .375rem;
      padding: .25rem 1rem; background: light-dark(#f5f1e8, #24231f);
    }
    pre {
      margin: 0; padding: 0; max-block-size: 3lh; overflow: auto;
      scrollbar-width: thin; scrollbar-gutter: stable;
      font: .875rem/1.6 var(--st-code-font, Consolas, monospace);
    }
    .analysis-log[data-active="true"] pre { block-size: 3lh; }
    .copy-log {
      position: absolute; top: .25rem; right: .6rem; opacity: 0;
      color: inherit; background: light-dark(#fff, #343632);
      border: 1px solid color-mix(in srgb, currentColor 24%, transparent);
      border-radius: .3rem; font: inherit; font-size: .75rem; cursor: pointer;
    }
    .log-body:hover .copy-log, .copy-log:focus-visible { opacity: 1; }
    @media (hover: none) { .copy-log { opacity: 1; } }
    @media (prefers-reduced-motion: reduce) { summary { transition: none; } }
    """,
    js="""
    export default function render({data, parentElement}) {
        const panel = parentElement.querySelector(".analysis-log");
        const log = panel.querySelector("pre");
        const copy = panel.querySelector(".copy-log");
        const first = !panel.hasAttribute("data-active");
        if (first) panel.open = data.expanded;
        const follow = first || !panel.open || log.scrollHeight - log.scrollTop - log.clientHeight <= 2;
        panel.dataset.active = String(data.active);
        if (!log.firstChild) log.append(document.createTextNode(data.text));
        else if (log.firstChild.data !== data.text) log.firstChild.data = data.text;
        const scrollToEnd = () => { if (panel.open) log.scrollTop = log.scrollHeight; };
        if (follow) scrollToEnd();
        const copyText = async () => {
            try {
                await navigator.clipboard.writeText(log.textContent);
                copy.textContent = "Copied";
            } catch {
                copy.textContent = "Copy failed";
            }
        };
        const resetCopy = () => { copy.textContent = "Copy"; };
        panel.addEventListener("toggle", scrollToEnd);
        copy.addEventListener("click", copyText);
        copy.addEventListener("pointerleave", resetCopy);
        copy.addEventListener("blur", resetCopy);
        return () => {
            panel.removeEventListener("toggle", scrollToEnd);
            copy.removeEventListener("click", copyText);
            copy.removeEventListener("pointerleave", resetCopy);
            copy.removeEventListener("blur", resetCopy);
        };
    }
    """,
)
