class ViewerDialog {
    constructor(viewer) {
        this.shell = viewer.closest(".viewer-shell");
        this.content = this.shell.querySelector(".viewer-content");
        this.dialog = this.shell.querySelector(".viewer-dialog");
        this.expandButton = viewer.querySelector('[data-action="expand"]');
        this.events = new AbortController();
        const {signal} = this.events;
        let pressedBackdrop = false;

        this.dialog.addEventListener("pointerdown", event => {
            pressedBackdrop = event.target === this.dialog;
        }, {signal});
        this.dialog.addEventListener("click", event => {
            if (pressedBackdrop && event.target === this.dialog) this.dialog.close();
            pressedBackdrop = false;
        }, {signal});
        this.dialog.addEventListener("close", () => {
            if (this.dialog.open) return;
            this.restore();
            this.expandButton.focus({preventScroll: true});
        }, {signal});
    }

    toggle(label) {
        if (this.dialog.open) {
            this.dialog.close();
            return;
        }
        if (!this.dialog.isConnected) return;
        // Move the live viewer, so the image, camera, controls and WebGL context are retained.
        this.shell.style.minHeight = `${this.content.getBoundingClientRect().height}px`;
        this.dialog.setAttribute("aria-label", label);
        this.dialog.append(this.content);
        this.dialog.showModal();
        this.setExpanded(true);
    }

    setExpanded(expanded) {
        const label = expanded ? "Restore viewer" : "Enlarge viewer";
        this.expandButton.title = label;
        this.expandButton.setAttribute("aria-label", label);
        this.expandButton.setAttribute("aria-expanded", String(expanded));
        if (expanded) this.expandButton.removeAttribute("aria-haspopup");
        else this.expandButton.setAttribute("aria-haspopup", "dialog");
    }

    restore() {
        this.shell.insertBefore(this.content, this.dialog);
        this.shell.style.removeProperty("min-height");
        this.setExpanded(false);
    }

    dispose() {
        this.events.abort();
        if (this.dialog.open) this.dialog.close();
        if (this.content.parentElement === this.dialog) this.restore();
    }
}
