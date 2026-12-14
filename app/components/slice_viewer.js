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
        this.viewerDialog = new ViewerDialog(root);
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
        this.frames = new Map();
        this.direction = 0;
        this.positionTimer = null;
        this.slider.addEventListener("input", () => {
            const index = Number(this.slider.value);
            this.direction = Math.sign(index - this.index) || this.direction;
            this.index = index;
            this.updateSliderValue(this.index);
            this.schedulePaint();
        });
        this.slider.addEventListener("change", () => {
            clearTimeout(this.positionTimer);
            this.positionTimer = setTimeout(() => {
                if (this.index !== this.serverIndex) {
                    this.send("position", {context: this.data.context, index: this.index});
                }
            }, 120);
        });
        this.stage = root.querySelector(".stage");
        this.raster = root.querySelector("foreignObject");
        this.cta = root.querySelector(".cta");
        this.mask = root.querySelector(".mask");
        this.tooltip = root.querySelector(".tooltip");
        this.pixels = this.cta.getContext("2d", {willReadFrequently: true});
        this.maskPixels = this.mask.getContext("2d");
        this.stage.addEventListener("pointerdown", event => this.startDrag(event));
        this.stage.addEventListener("pointermove", event => this.movePointer(event));
        this.stage.addEventListener("pointerup", () => this.cancelDrag());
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
            switch (event.target.closest("[data-action]")?.dataset.action) {
                case "reset": this.reset(); break;
                case "in": this.zoom(.8); break;
                case "out": this.zoom(1.25); break;
                case "expand":
                    if (this.hasImage) this.viewerDialog.toggle(`Enlarged ${this.data.title} viewer`);
                    break;
            }
        });
    }

    update(data, send) {
        this.send = send;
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
            this.frames.clear();
            this.direction = 0;
            clearTimeout(this.positionTimer);
            this.maskColor = new Uint32Array(new Uint8Array([...data.maskColor, 255]).buffer)[0];
            delete this.host.dataset.ctaMaskRendered;
        }
        this.data = data;
        this.serverIndex = data.index;
        if (data.reply === this.waiting) this.waiting = null;
        const limit = Math.max(data.frames.length, Math.min(32, Math.floor(16 * 1024**2 / (data.width * data.height))));
        for (const frame of data.frames) {
            if (!this.frames.has(frame[0])) this.frames.set(frame[0], {frame, ready: null});
        }
        while (this.frames.size > limit) this.frames.delete(this.frames.keys().next().value);
        const size = data.shape[0] * data.shape[1] * data.shape[2];
        this.updateSource("volumeSource", data.volumeUrl, size);
        this.updateSource("maskSource", data.maskUrl, Math.ceil(size / 8));
        this.schedulePaint();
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
        const painted = this.paintedContext === data.context && this.paintedIndex === index;
        if (local) {
            if (!painted) {
                this.prepareCanvases(data);
                const visible = this.drawVolumeSlice(data, index, volume, mask);
                this.finishPaint(data, index, visible, true);
            }
            return;
        }
        const entry = this.frames.get(index);
        if (!entry) {
            this.requestFrames(index);
            return;
        }
        this.frames.delete(index);
        this.frames.set(index, entry);
        if (!painted) this.drawStreamedSlice(data, entry);
        if (this.direction) {
            for (let step = 1; step <= 3; step += 1) {
                const next = index + step * this.direction;
                if (next < 0 || next > data.maximum) break;
                const neighbor = this.frames.get(next);
                if (!neighbor) {
                    this.requestFrames(next);
                    break;
                }
                this.decodeFrame(neighbor);
            }
        }
    }

    requestFrames(index) {
        if (this.waiting !== null) return;
        this.waiting = ++this.sequence;
        this.send("slice_request", {context: this.data.context, index, direction: this.direction, id: this.waiting});
    }

    decodeFrame(entry) {
        const [, image, mask] = entry.frame;
        entry.ready ??= Promise.all([loadImage(image), loadImage(mask)]).catch(error => {
            console.error("Could not display CTA slice", error);
            return null;
        });
        return entry.ready;
    }

    async drawStreamedSlice(data, entry) {
        if (this.decoding === entry) return;
        this.decoding = entry;
        const [index] = entry.frame;
        try {
            const decoded = await this.decodeFrame(entry);
            if (!decoded || !this.root.isConnected || this.data.context !== data.context || this.index !== index ||
                (this.paintedLocally && this.paintedContext === data.context &&
                 this.paintedIndex === index)) return;
            const [image, mask] = decoded;
            this.prepareCanvases(data);
            this.pixels.drawImage(image, 0, 0);
            if (mask) {
                this.maskPixels.clearRect(0, 0, data.width, data.height);
                this.maskPixels.drawImage(mask, 0, 0);
            }
            this.finishPaint(data, index, Boolean(mask), false);
        } finally {
            if (this.decoding === entry) this.decoding = null;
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
        this.grayFrame = null;
        this.maskFrame = null;
    }

    drawVolumeSlice(data, index, voxels, mask) {
        if (!this.grayFrame) {
            this.grayFrame = this.pixels.createImageData(data.width, data.height);
        }
        if (mask && !this.maskFrame) {
            this.maskFrame = this.maskPixels.createImageData(data.width, data.height);
        }
        const grayColors = new Uint32Array(this.grayFrame.data.buffer);
        const maskColors = mask ? new Uint32Array(this.maskFrame.data.buffer) : null;
        // The display buffer uses Fortran order and the raster has an inverted row axis.
        const strides = [1, data.shape[0], data.shape[0] * data.shape[1]];
        const [xAxis, yAxis] = [0, 1, 2].filter(axis => axis !== data.axis);
        const xStep = strides[xAxis];
        const yStep = strides[yAxis];
        const {maskColor} = this;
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
        this.viewerDialog.dispose();
        cancelAnimationFrame(this.animation);
        clearTimeout(this.positionTimer);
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

    startDrag(event) {
        if (!this.view || event.button !== 0) return;
        const matrix = this.stage.getScreenCTM().inverse();
        this.drag = {id: event.pointerId, matrix, start: this.point(event, matrix), view: this.view};
        this.stage.setPointerCapture(event.pointerId);
        this.tooltip.hidden = true;
    }

    movePointer(event) {
        if (!this.hasImage) return;
        if (this.drag) {
            const {matrix, start, view} = this.drag;
            const p = this.point(event, matrix);
            this.setView(view.x + start.x - p.x, view.y + start.y - p.y, view.width, view.height);
            return;
        }
        const p = this.point(event);
        const x = Math.floor(p.x);
        const row = Math.floor(p.y);
        this.tooltip.hidden = x < 0 || row < 0 || x >= this.width || row >= this.height;
        if (!this.tooltip.hidden) {
            const bounds = this.stage.getBoundingClientRect();
            const value = this.pixels.getImageData(x, row, 1, 1).data[0] / 255;
            this.tooltip.textContent = `x: ${x}  y: ${this.height - 1 - row}  z: ${value.toFixed(3)}`;
            this.tooltip.style.left = Math.max(0, Math.min(bounds.width - 140, event.clientX - bounds.left + 12)) + "px";
            this.tooltip.style.top = Math.max(0, event.clientY - bounds.top - 25) + "px";
        }
    }

    cancelDrag() {
        const id = this.drag?.id;
        this.drag = null;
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
