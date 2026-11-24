from streamlit.components.v2 import component


# Keep a fixed deadline even when the toast has hover or keyboard focus.
completion_toast = component(
    "cta_completion_toast",
    html="""
    <div class="completion-toast" hidden>
      <span role="status"></span>
      <button type="button" aria-label="Close notification">×</button>
    </div>
    """,
    css="""
    .completion-toast {
      position: fixed;
      top: calc(var(--toast-header-bottom, 3.75rem) + .75rem);
      right: var(--toast-content-inset, 1.25rem);
      z-index: 1100;
      display: flex;
      align-items: center;
      gap: .75rem;
      max-width: var(--toast-content-width, calc(100vw - 2.5rem));
      padding: .5rem .65rem .5rem .9rem;
      border: 1px solid light-dark(#86c99b, #3a8055);
      border-radius: .5rem;
      background: light-dark(#dff5e5, #163f2b);
      color: light-dark(#174b2d, #def7e6);
      box-shadow: 0 2px 12px rgb(0 0 0 / 15%);
    }
    .completion-toast[hidden] { display: none; }
    button {
      width: 1.75rem;
      height: 1.75rem;
      padding: 0;
      border: 0;
      border-radius: .25rem;
      background: transparent;
      color: inherit;
      cursor: pointer;
      font: 1.25rem/1 sans-serif;
    }
    button:hover { background: rgb(128 128 128 / 16%); }
    """,
    js="""
    export default function ({data, parentElement}) {
        const toast = parentElement.querySelector(".completion-toast");
        const close = toast.querySelector("button");
        const header = document.querySelector('[data-testid="stHeader"]');
        const content = document.querySelector('[data-testid="stMainBlockContainer"]');
        const positionToast = () => {
            if (header) {
                toast.style.setProperty("--toast-header-bottom", `${header.getBoundingClientRect().bottom}px`);
            }
            if (content) {
                const bounds = content.getBoundingClientRect();
                const style = getComputedStyle(content);
                const left = parseFloat(style.paddingLeft);
                const right = parseFloat(style.paddingRight);
                const inset = document.documentElement.clientWidth - bounds.right + right;
                toast.style.setProperty("--toast-content-inset", `${inset}px`);
                toast.style.setProperty("--toast-content-width", `${bounds.width - left - right}px`);
            }
        };
        const observer = new ResizeObserver(positionToast);
        if (header) observer.observe(header);
        if (content) observer.observe(content);
        window.addEventListener("resize", positionToast);
        const dismiss = () => {
            toast.hidden = true;
            observer.disconnect();
            window.removeEventListener("resize", positionToast);
        };
        toast.querySelector("[role=status]").textContent = data.message;
        positionToast();
        toast.hidden = false;
        const timer = window.setTimeout(dismiss, 5000);
        close.onclick = () => {
            window.clearTimeout(timer);
            dismiss();
        };
        return () => {
            window.clearTimeout(timer);
            dismiss();
        };
    }
    """,
)
