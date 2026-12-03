function loadImage(src) {
    if (!src) return Promise.resolve(null);
    const image = new Image();
    image.src = src;
    return image.decode().then(() => image);
}

const sources = new Map();
const grayscale = new Uint32Array(256);
const grayChannels = new Uint8Array(grayscale.buffer);
for (let value = 0; value < grayscale.length; value += 1) {
    grayChannels.fill(value, value * 4, value * 4 + 3);
    grayChannels[value * 4 + 3] = 255;
}

async function loadVolume(url, size, signal) {
    const response = await fetch(url, {cache: "no-store", signal});
    if (!response.ok) throw Error(`CTA display data request failed (${response.status})`);
    const reader = response.body.pipeThrough(new DecompressionStream("gzip")).getReader();
    const bytes = new Uint8Array(size);
    let offset = 0;
    try {
        for (;;) {
            const {done, value} = await reader.read();
            if (done) break;
            bytes.set(value, offset);
            offset += value.length;
        }
    } finally {
        reader.releaseLock();
    }
    if (offset !== size) throw Error("Incomplete CTA display buffer");
    return bytes;
}

function retainSource(url, size) {
    if (!url || typeof DecompressionStream === "undefined") return null;
    let source = sources.get(url);
    if (!source) {
        source = {url, users: 0, controller: new AbortController(), bytes: null};
        source.ready = loadVolume(url, size, source.controller.signal).then(bytes => {
            source.bytes = bytes;
        }).catch(error => {
            if (error.name !== "AbortError") console.warn("Using streamed CTA slices", error);
            source.controller.abort();
        });
        sources.set(url, source);
    }
    source.users += 1;
    return source;
}

function releaseSource(source) {
    if (source && --source.users === 0) {
        sources.delete(source.url);
        source.controller.abort();
    }
}

class SliceViewer {
    constructor(root) {
        this.root = root;
        const shadow = root.getRootNode();
        this.host = shadow.host;
        this.sliderControl = shadow.querySelector(".slice-control");
        this.slider = shadow.querySelector("#slice-position");
        this.sliderLabel = this.sliderControl.querySelector("label");
        this.sliderValue = this.sliderControl.querySelector("output");
        this.volumeSource = null;
        this.maskSource = null;
        this.sequence = 0;
        this.waiting = null;
        this.animation = null;
        this.slider.addEventListener("input", () => {
            this.index = Number(this.slider.value);
            this.updateSliderValue(this.index);
            this.schedulePaint();
        });
        this.slider.addEventListener("change", () => {
            if (this.index !== this.serverIndex) {
                this.send("position", {context: this.data.context, index: this.index});
            }
        });
        this.stage = root.querySelector(".stage");
        this.raster = root.querySelector("foreignObject");
        this.cta = root.querySelector(".cta");
        this.mask = root.querySelector(".mask");
        this.tooltip = root.querySelector(".tooltip");
        this.selection = root.querySelector(".selection");
        this.boxButton = root.querySelector('[data-action="box"]');
        this.pixels = this.cta.getContext("2d", {willReadFrequently: true});
        this.maskPixels = this.mask.getContext("2d");
        this.stage.addEventListener("pointerdown", event => this.startDrag(event));
        this.stage.addEventListener("pointermove", event => this.movePointer(event));
        this.stage.addEventListener("pointerup", event => this.endDrag(event));
        this.stage.addEventListener("pointercancel", () => this.cancelDrag());
        this.stage.addEventListener("pointerleave", () => { this.tooltip.hidden = true; });
        this.stage.addEventListener("dblclick", () => this.reset());
        this.root.addEventListener("wheel", event => {
            if (!this.hasImage || event.deltaY === 0) return;
            event.preventDefault();
            this.zoom(Math.exp(Math.max(-200, Math.min(200, event.deltaY)) * .002), this.point(event));
        }, {passive: false});
        this.stage.addEventListener("keydown", event => this.keyDown(event));
        root.querySelector(".toolbar").addEventListener("click", event => {
            switch (event.target.dataset.action) {
                case "reset": this.reset(); break;
                case "in": this.zoom(.8); break;
                case "out": this.zoom(1.25); break;
                case "box": this.toggleBox(); break;
            }
        });
    }

    update(data, send) {
        this.send = send;
        const focusChanged = data.focusRegion && this.data && data.navigation !== this.data.navigation;
        if (!this.data || data.volume !== this.data.volume || data.navigation !== this.data.navigation) {
            this.index = data.index;
            this.sliderLabel.textContent = data.title;
            this.sliderControl.dataset.plane = data.title.toLowerCase();
            this.slider.max = data.maximum;
            this.slider.value = data.index;
            this.updateSliderValue(data.index);
        }
        if (data.context !== this.data?.context) {
            this.waiting = null;
            this.maskColor = new Uint32Array(new Uint8Array([...data.maskColor, 255]).buffer)[0];
            delete this.host.dataset.ctaMaskRendered;
        }
        this.data = data;
        this.serverIndex = data.index;
        if (data.reply === this.waiting) this.waiting = null;
        const size = data.shape[0] * data.shape[1] * data.shape[2];
        this.updateSource("volumeSource", data.volumeUrl, size);
        this.updateSource("maskSource", data.maskUrl, Math.ceil(size / 8));
        this.schedulePaint();
        if (focusChanged) {
            const review = this.host.closest(".st-key-cta-review-layout");
            const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            review?.scrollIntoView({block: "start", inline: "nearest", behavior: reduceMotion ? "instant" : "smooth"});
        }
    }

    updateSource(name, url, size) {
        if ((this[name]?.url ?? null) === url) return;
        releaseSource(this[name]);
        this[name] = retainSource(url, size);
        this[name]?.ready.then(() => this.schedulePaint());
    }

    updateSliderValue(index) {
        this.sliderValue.textContent = index;
        const percent = this.slider.max > 0 ? 100 * index / this.slider.max : 0;
        this.slider.parentElement.style.setProperty("--slice-position", `${percent}%`);
    }

    schedulePaint() {
        if (this.animation !== null || !this.root.isConnected) return;
        this.animation = requestAnimationFrame(() => {
            this.animation = null;
            this.drawSelectedSlice();
        });
    }

    drawSelectedSlice() {
        if (!this.root.isConnected) return;
        const data = this.data;
        const index = this.index;
        const volume = this.volumeSource?.bytes;
        const mask = data.hasMask ? this.maskSource?.bytes : null;
        const local = Boolean(volume && (!data.hasMask || mask));
        if (this.paintedContext === data.context && this.paintedIndex === index &&
            (!local || this.paintedLocally)) return;
        if (local) {
            this.prepareCanvases(data);
            const visible = this.drawVolumeSlice(data, index, volume, mask);
            this.finishPaint(data, index, visible, true);
            return;
        }
        if (data.frame[0] === index) {
            this.drawStreamedSlice(data);
        } else if (this.waiting === null) {
            this.waiting = ++this.sequence;
            this.send("slice_request", {context: data.context, index, id: this.waiting});
        }
    }

    async drawStreamedSlice(data) {
        if (this.decoding === data.frame) return;
        this.decoding = data.frame;
        const [index, imageSource, maskSource] = data.frame;
        try {
            const [image, mask] = await Promise.all([loadImage(imageSource), loadImage(maskSource)]);
            if (!this.root.isConnected || this.data.context !== data.context || this.index !== index ||
                (this.paintedLocally && this.paintedContext === data.context &&
                 this.paintedIndex === index)) return;
            this.prepareCanvases(data);
            this.pixels.drawImage(image, 0, 0);
            if (mask) {
                this.maskPixels.clearRect(0, 0, data.width, data.height);
                this.maskPixels.drawImage(mask, 0, 0);
            }
            this.finishPaint(data, index, Boolean(mask), false);
        } catch (error) {
            console.error("Could not display CTA slice", error);
        } finally {
            if (this.decoding === data.frame) this.decoding = null;
        }
    }

    prepareCanvases(data) {
        if (this.width === data.width && this.height === data.height) return;
        this.width = data.width;
        this.height = data.height;
        for (const canvas of [this.cta, this.mask]) {
            canvas.width = data.width;
            canvas.height = data.height;
        }
        this.raster.setAttribute("width", data.width);
        this.raster.setAttribute("height", data.height);
        this.grayFrame = this.pixels.createImageData(data.width, data.height);
        this.maskFrame = this.maskPixels.createImageData(data.width, data.height);
        this.grayColors = new Uint32Array(this.grayFrame.data.buffer);
        this.maskColors = new Uint32Array(this.maskFrame.data.buffer);
    }

    drawVolumeSlice(data, index, voxels, mask) {
        // The display buffer uses Fortran order and the raster has an inverted row axis.
        const strides = [1, data.shape[0], data.shape[0] * data.shape[1]];
        const [xAxis, yAxis] = [0, 1, 2].filter(axis => axis !== data.axis);
        const xStep = strides[xAxis];
        const yStep = strides[yAxis];
        const {grayColors, maskColors, maskColor} = this;
        let rowStart = index * strides[data.axis] + (data.height - 1) * yStep;
        let pixel = 0;
        let showOverlay = 0;
        for (let row = 0; row < data.height; row += 1, rowStart -= yStep) {
            let voxel = rowStart;
            for (let col = 0; col < data.width; col += 1, voxel += xStep, pixel += 1) {
                grayColors[pixel] = grayscale[voxels[voxel]];
                if (mask) {
                    const visible = (mask[voxel >>> 3] >> (voxel & 7)) & 1;
                    maskColors[pixel] = visible ? maskColor : 0;
                    showOverlay |= visible;
                }
            }
        }
        this.pixels.putImageData(this.grayFrame, 0, 0);
        if (showOverlay) this.maskPixels.putImageData(this.maskFrame, 0, 0);
        return Boolean(showOverlay);
    }

    finishPaint(data, index, showOverlay, local) {
        const resetView = data.volume !== this.volume;
        this.volume = data.volume;
        this.hasImage = true;
        this.mask.hidden = !showOverlay;
        this.paintedContext = data.context;
        this.paintedIndex = index;
        this.paintedLocally = local;
        this.stage.setAttribute("aria-label", `${data.title} CTA slice ${index}`);
        this.stage.dataset.index = index;
        if (resetView) this.host.dataset.ctaSliceVolume = data.volume;
        if (showOverlay && data.analysis) this.host.dataset.ctaMaskRendered = data.analysis;
        this.tooltip.hidden = true;
        if (resetView) {
            this.cancelDrag();
            this.reset();
        }
    }

    dispose() {
        cancelAnimationFrame(this.animation);
        releaseSource(this.volumeSource);
        releaseSource(this.maskSource);
        this.volumeSource = this.maskSource = null;
    }

    setView(x, y, width, height) {
        this.view = {x, y, width, height};
        this.stage.setAttribute("viewBox", [x, y, width, height].join(" "));
    }

    reset() {
        if (this.hasImage) this.setView(0, 0, this.width, this.height);
    }

    point(event, matrix = this.stage.getScreenCTM().inverse()) {
        return new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix);
    }

    zoom(factor, anchor) {
        if (!this.view) return;
        const {x, y, width, height} = this.view;
        factor = Math.max(this.width / (64 * width), Math.min(factor, 4 * this.width / width));
        anchor ??= {x: x + width / 2, y: y + height / 2};
        this.setView(anchor.x + (x - anchor.x) * factor, anchor.y + (y - anchor.y) * factor,
            width * factor, height * factor);
    }

    keyDown(event) {
        if (!this.view) return;
        const {x, y, width, height} = this.view;
        switch (event.key) {
            case "+": case "=": this.zoom(.8); break;
            case "-": this.zoom(1.25); break;
            case "Home": this.reset(); break;
            case "ArrowLeft": this.setView(x - width * .1, y, width, height); break;
            case "ArrowRight": this.setView(x + width * .1, y, width, height); break;
            case "ArrowUp": this.setView(x, y - height * .1, width, height); break;
            case "ArrowDown": this.setView(x, y + height * .1, width, height); break;
            default: return;
        }
        event.preventDefault();
    }

    toggleBox() {
        this.cancelDrag();
        this.box = this.stage.classList.toggle("box");
        this.boxButton.setAttribute("aria-pressed", String(this.box));
    }

    startDrag(event) {
        if (!this.view || event.button !== 0) return;
        const matrix = this.stage.getScreenCTM().inverse();
        this.drag = {id: event.pointerId, matrix, start: this.point(event, matrix),
            view: this.view, clientX: event.clientX, clientY: event.clientY};
        this.stage.setPointerCapture(event.pointerId);
        this.tooltip.hidden = true;
    }

    movePointer(event) {
        if (!this.hasImage) return;
        const bounds = this.stage.getBoundingClientRect();
        if (this.drag) {
            const {matrix, start, view, clientX, clientY} = this.drag;
            const p = this.point(event, matrix);
            if (this.box) {
                Object.assign(this.selection.style, {
                    left: Math.min(clientX, event.clientX) - bounds.left + "px",
                    top: Math.min(clientY, event.clientY) - bounds.top + "px",
                    width: Math.abs(clientX - event.clientX) + "px",
                    height: Math.abs(clientY - event.clientY) + "px",
                });
                this.selection.hidden = false;
            } else {
                this.setView(view.x + start.x - p.x, view.y + start.y - p.y, view.width, view.height);
            }
            return;
        }
        const p = this.point(event);
        const x = Math.floor(p.x);
        const row = Math.floor(p.y);
        this.tooltip.hidden = x < 0 || row < 0 || x >= this.width || row >= this.height;
        if (!this.tooltip.hidden) {
            const value = this.pixels.getImageData(x, row, 1, 1).data[0] / 255;
            this.tooltip.textContent = `x: ${x}  y: ${this.height - 1 - row}  z: ${value.toFixed(3)}`;
            this.tooltip.style.left = Math.max(0, Math.min(bounds.width - 140, event.clientX - bounds.left + 12)) + "px";
            this.tooltip.style.top = Math.max(0, event.clientY - bounds.top - 25) + "px";
        }
    }

    endDrag(event) {
        if (this.drag && this.box) {
            const {start, matrix, clientX, clientY} = this.drag;
            if (Math.abs(event.clientX - clientX) > 5 && Math.abs(event.clientY - clientY) > 5) {
                const p = this.point(event, matrix);
                this.setView(Math.min(p.x, start.x), Math.min(p.y, start.y),
                    Math.abs(p.x - start.x), Math.abs(p.y - start.y));
            }
        }
        this.cancelDrag();
    }

    cancelDrag() {
        const id = this.drag?.id;
        this.drag = null;
        this.selection.hidden = true;
        if (id !== undefined && this.stage.hasPointerCapture(id)) this.stage.releasePointerCapture(id);
    }
}

const viewers = new WeakMap();

export default function render({data, parentElement, setTriggerValue}) {
    const element = parentElement.querySelector(".viewer");
    let viewer = viewers.get(parentElement);
    if (viewer?.root !== element) {
        viewer?.dispose();
        viewer = new SliceViewer(element);
        viewers.set(parentElement, viewer);
    }
    viewer.update(data, setTriggerValue);
    return () => {
        if (!element.isConnected) viewer.dispose();
    };
}
