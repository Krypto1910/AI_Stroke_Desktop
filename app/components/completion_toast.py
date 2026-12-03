from streamlit.components.v2 import component


# Keep a fixed deadline even when the toast has hover or keyboard focus.
completion_toast = component(
    "cta_completion_toast",
    html="""
    <div class="completion-toast" hidden>
      <span role="status"></span>
      <button type="button" aria-label="Close notification"></button>
    </div>
    """,
    css="""
    .completion-toast {
      position: fixed;
      right: calc(.625rem + env(safe-area-inset-right, 0px));
      bottom: max(calc(1.5rem + env(safe-area-inset-bottom, 0px)),
                  var(--toast-heading-bottom, 4rem));
      z-index: 1100;
      display: flex;
      align-items: center;
      gap: .625rem;
      max-width: min(28rem, calc(100vw - 1.5rem));
      box-sizing: border-box;
      padding: .625rem .5rem .625rem .75rem;
      border: 1px solid #d6d6d6;
      border-inline-start: 3px solid light-dark(#205b48, #408266);
      border-radius: .5rem;
      background-color: var(--cta-notice-surface, #f9f7f1);
      color: #000;
      box-shadow: 0 6px 18px rgb(0 0 0 / 24%);
      font-size: .9375rem;
      font-weight: 500;
      line-height: 1.4;
    }
    .completion-toast[hidden] { display: none; }
    .completion-toast [role="status"] { flex: 1; overflow-wrap: anywhere; }
    button {
      position: relative;
      flex: none;
      width: 1.75rem;
      height: 1.75rem;
      padding: 0;
      border: 0;
      border-radius: .375rem;
      background: transparent;
      color: inherit;
      cursor: pointer;
      transition: background-color 140ms ease;
    }
    button::before,
    button::after {
      content: "";
      position: absolute;
      top: 50%;
      left: 50%;
      width: .75rem;
      height: 2px;
      border-radius: 2px;
      background: currentColor;
      transform: translate(-50%, -50%) rotate(45deg);
    }
    button::after { transform: translate(-50%, -50%) rotate(-45deg); }
    button:hover:enabled { background-color: #e8e5de; }
    button:focus-visible { outline: 2px solid currentColor; outline-offset: 1px; }
    """,
    js="""
    export default function ({data, parentElement}) {
        const toast = parentElement.querySelector(".completion-toast");
        const close = toast.querySelector("button");
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const fadeDuration = reduceMotion ? 0 : 260;
        const header = document.querySelector('[data-testid="stHeader"]');
        let exit;

        // Align once at display time, then keep the toast fixed in the viewport.
        const alignWithHeading = () => {
            const heading = document.querySelector(".st-key-lesion-results [data-heading-text]");
            if (heading) {
                const bounds = heading.getBoundingClientRect();
                const top = (bounds.top + bounds.bottom - toast.offsetHeight) / 2;
                const bottom = window.innerHeight - top - toast.offsetHeight;
                const headerBottom = header?.getBoundingClientRect().bottom ?? 0;
                const inset = parseFloat(getComputedStyle(toast).right);
                const fitsBesideHeading = bounds.right + 16 <= window.innerWidth - inset - toast.offsetWidth;
                if (fitsBesideHeading && top >= headerBottom + 8 && bounds.bottom <= window.innerHeight) {
                    toast.style.setProperty("--toast-heading-bottom", `${bottom}px`);
                    return;
                }
            }
            toast.style.removeProperty("--toast-heading-bottom");
        };
        toast.querySelector("[role=status]").textContent = data.message;
        close.disabled = false;
        toast.hidden = false;
        alignWithHeading();
        const enter = reduceMotion ? null : toast.animate([
            { opacity: .15, transform: "translateX(5rem)" },
            { opacity: 1, transform: "translateX(0)" },
        ], { duration: 420, easing: "cubic-bezier(.22, .8, .28, 1)" });

        const hide = () => {
            toast.hidden = true;
        };
        const dismiss = () => {
            window.clearTimeout(timer);
            if (toast.hidden || exit) return;
            close.disabled = true;
            if (reduceMotion) {
                hide();
                return;
            }
            exit = toast.animate(
                [{ opacity: getComputedStyle(toast).opacity }, { opacity: 0 }],
                { duration: fadeDuration, easing: "ease-out", fill: "forwards" },
            );
            exit.onfinish = hide;
        };
        const timer = window.setTimeout(dismiss, 5000 - fadeDuration);
        close.onclick = dismiss;
        return () => {
            window.clearTimeout(timer);
            close.onclick = null;
            enter?.cancel();
            exit?.cancel();
            hide();
        };
    }
    """,
)
