let THREE;
let OrbitControls;

const roiColor = 0xffffff;
const maxSamples = 768;
const defaultThreshold = 140;
const defaultViewportFill = 1.2;
const transferSize = 3072;
// CT-AAA RGB and scalar opacity from 3D Slicer's VolumeRendering/Resources/presets.xml.
const ctAaa = [
    [-3024, 0, 0, 0, 0],
    [143.556, 0.615686, 0.356863, 0.184314, 0],
    [166.222, 0.882353, 0.603922, 0.290196, 0.686275],
    [214.389, 1, 1, 1, 0.696078],
    [419.736, 1, 0.937033, 0.954531, 0.833333],
    [3071, 0.827451, 0.658824, 1, 0.803922],
];
const vertexShader = `
    precision highp float;
    uniform mat4 modelViewMatrix;
    uniform mat4 projectionMatrix;
    in vec3 position;
    out vec3 texturePosition;
    void main() {
        texturePosition = position + 0.5;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
`;
const fragmentShader = `
    precision highp float;
    precision highp sampler3D;
    uniform sampler3D cta;
    uniform sampler3D mask;
    uniform sampler2D transfer;
    uniform vec3 cameraInTexture;
    uniform vec3 dimensions;
    uniform vec3 cropMin;
    uniform vec3 cropMax;
    uniform vec3 maskMin;
    uniform vec3 maskMax;
    uniform vec3 maskColor;
    uniform mat3 textureToMillimetres;
    uniform mat3 gradientToWorld;
    uniform float maskOpacity;
    uniform vec2 intensityRange;
    uniform float densityThreshold;
    in vec3 texturePosition;
    out vec4 pixel;

    vec2 intersectBox(vec3 low, vec3 high, vec3 safeRay) {
        vec3 a = (low - cameraInTexture) / safeRay;
        vec3 b = (high - cameraInTexture) / safeRay;
        vec3 entry = min(a, b);
        vec3 exitPoint = max(a, b);
        return vec2(max(entry.x, max(entry.y, entry.z)), min(exitPoint.x, min(exitPoint.y, exitPoint.z)));
    }

    float readCta(vec3 p) {
        vec2 bytes = texture(cta, p).rg;
        // Split 16-bit values into two normalized bytes for WebGL 2 linear interpolation.
        return (bytes.x + 256.0 * bytes.y) / 257.0;
    }

    vec3 illuminate(vec3 color, vec3 p, vec3 view) {
        vec3 stride = 1.0 / dimensions;
        vec3 dx = vec3(stride.x, 0.0, 0.0);
        vec3 dy = vec3(0.0, stride.y, 0.0);
        vec3 dz = vec3(0.0, 0.0, stride.z);
        vec3 gradient = vec3(readCta(p + dx) - readCta(p - dx),
            readCta(p + dy) - readCta(p - dy), readCta(p + dz) - readCta(p - dz));
        vec3 normal = gradientToWorld * (gradient * dimensions);
        float magnitude = length(normal);
        float light = magnitude > 1e-6 ? abs(dot(normal / magnitude, view)) : 0.0;
        // CT-AAA uses ambient 0.1, diffuse 0.9, specular 0.2 and specular power 10.
        return color * (0.1 + 0.9 * light) + vec3(0.2 * pow(light, 10.0));
    }

    void main() {
        vec3 ray = normalize(texturePosition - cameraInTexture);
        vec3 safeRay = mix(ray, vec3(1e-6), lessThan(abs(ray), vec3(1e-6)));
        vec2 volumeSpan = intersectBox(cropMin, cropMax, safeRay);
        float nearPoint = max(0.0, volumeSpan.x);
        float farPoint = volumeSpan.y;
        if (farPoint <= nearPoint) discard;

        vec2 maskSpan = vec2(1.0, 0.0);
        if (maskOpacity > 0.0) maskSpan = intersectBox(maskMin, maskMax, safeRay);
        maskSpan = vec2(max(nearPoint, maskSpan.x), min(farPoint, maskSpan.y));

        float rayLength = farPoint - nearPoint;
        float count = clamp(ceil(rayLength * length(ray * dimensions) / 0.55), 1.0, ${maxSamples}.0);
        float stepSize = rayLength / count;
        float stepMM = stepSize * length(textureToMillimetres * ray);
        vec3 view = normalize(-(textureToMillimetres * ray));
        float transferShift = max(0.0, ${defaultThreshold}.0 - densityThreshold);
        float rayDepth = nearPoint + stepSize * 0.5;
        vec3 samplePoint = cameraInTexture + rayDepth * ray;
        vec3 accumulatedColor = vec3(0.0);
        float alpha = 0.0;
        bool hitMask = false;
        for (int sampleIndex = 0; sampleIndex < ${maxSamples}; ++sampleIndex) {
            if (float(sampleIndex) >= count) break;
            if (alpha < 0.985) {
                float density = mix(intensityRange.x, intensityRange.y, readCta(samplePoint));
                if (density > densityThreshold) {
                    float intensity = clamp(density + transferShift, 0.0, ${transferSize - 1}.0);
                    vec4 mapped = texture(transfer, vec2((intensity + 0.5) / ${transferSize}.0, 0.5));
                    float weight = (1.0 - alpha) * (1.0 - pow(1.0 - mapped.a, stepMM));
                    vec3 tint = mapped.rgb;
                    if (weight > 0.0) tint = illuminate(tint, samplePoint, view);
                    accumulatedColor += weight * tint;
                    alpha += weight;
                }
            }
            // A foreground voxel must not hide a detected region farther along this ray.
            if (!hitMask && rayDepth >= maskSpan.x && rayDepth <= maskSpan.y) {
                hitMask = texture(mask, samplePoint).r > 0.0;
            }
            if (alpha >= 0.985 && (hitMask || rayDepth >= maskSpan.y || maskSpan.x > maskSpan.y)) break;
            rayDepth += stepSize;
            samplePoint += stepSize * ray;
        }
        float overlay = hitMask ? maskOpacity : 0.0;
        pixel = vec4(mix(accumulatedColor, maskColor, overlay), mix(alpha, 1.0, overlay));
    }
`;

async function readTexture(url, size, signal, filter, channels) {
    const response = await fetch(url, {cache: "no-store", signal});
    if (!response.ok || !response.body) throw Error("3D data is unavailable");
    const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
    const bytes = new Uint8Array(size[0] * size[1] * size[2] * channels);
    let offset = 0;
    for await (const chunk of stream) {
        bytes.set(chunk, offset);
        offset += chunk.length;
    }
    if (offset !== bytes.length) throw Error("Incomplete 3D data");
    return createTexture(bytes, size, filter, channels);
}

function createTexture(bytes, size, filter, channels = 1) {
    const texture = new THREE.Data3DTexture(bytes, ...size);
    texture.format = channels === 2 ? THREE.RGFormat : THREE.RedFormat;
    texture.minFilter = filter;
    texture.magFilter = filter;
    texture.needsUpdate = true;
    return texture;
}

function createCtAaaTransfer() {
    const bytes = new Uint8Array(transferSize * 4);
    let first = 0;
    for (let intensity = 0; intensity < transferSize; intensity += 1) {
        while (intensity > ctAaa[first + 1][0]) first += 1;
        const low = ctAaa[first];
        const high = ctAaa[first + 1];
        const fraction = (intensity - low[0]) / (high[0] - low[0]);
        for (let channel = 0; channel < 4; channel += 1) {
            bytes[4 * intensity + channel] = Math.round(
                255 * THREE.MathUtils.lerp(low[channel + 1], high[channel + 1], fraction));
        }
    }
    const transfer = new THREE.DataTexture(bytes, transferSize, 1);
    transfer.minFilter = THREE.LinearFilter;
    transfer.magFilter = THREE.LinearFilter;
    transfer.needsUpdate = true;
    return transfer;
}

function occupiedBounds(texture) {
    const {data, width, height, depth} = texture.image;
    const low = new THREE.Vector3(width, height, depth);
    const high = new THREE.Vector3();
    const plane = width * height;
    for (let index = 0; index < data.length; index += 1) {
        if (!data[index]) continue;
        const x = index % width;
        const y = Math.floor(index / width) % height;
        const z = Math.floor(index / plane);
        low.set(Math.min(low.x, x), Math.min(low.y, y), Math.min(low.z, z));
        high.set(Math.max(high.x, x + 1), Math.max(high.y, y + 1), Math.max(high.z, z + 1));
    }
    if (low.x >= high.x) return null;
    const dimensions = new THREE.Vector3(width, height, depth);
    return {low: low.divide(dimensions), high: high.divide(dimensions)};
}

function volumeTransform(data) {
    const [x, y, z] = data.shape;
    const matrix = new THREE.Matrix4().set(...data.affine.flat());
    const voxelToWorld = new THREE.Matrix4().makeScale(x, y, z);
    voxelToWorld.setPosition((x - 1) / 2, (y - 1) / 2, (z - 1) / 2);
    // Place the volume center at the scene origin while preserving its full affine basis.
    return matrix.multiply(voxelToWorld).setPosition(0, 0, 0);
}

class VolumeViewer {
    constructor(root) {
        this.root = root;
        this.host = root.getRootNode().host ?? root;
        this.stage = root.querySelector(".volume-stage");
        this.status = root.querySelector(".volume-status");
        this.focusMarker = root.querySelector(".volume-focus");
        this.threshold = root.querySelector("#volume-threshold");
        this.thresholdValue = root.querySelector(".volume-density output");
        this.toolbar = root.querySelector(".toolbar");
        this.boxButton = this.toolbar.querySelector('[data-action="box"]');
        this.events = new AbortController();
        this.frame = 0;
        this.enabled = true;
        this.maskOpacity = 0.45;
        this.viewport = new THREE.Vector2();
        this.raycaster = new THREE.Raycaster();
        this.cropMin = new THREE.Vector3(0, 0, 0);
        this.cropMax = new THREE.Vector3(1, 1, 1);
        this.inverse = new THREE.Matrix4();
        this.setStatus("Loading 3D CTA…");
        try {
            this.renderer = new THREE.WebGLRenderer({alpha: true, powerPreference: "high-performance"});
        } catch {
            this.disableViewer("WebGL 2 is unavailable. You can still use the slice views.");
            return;
        }

        this.scene = new THREE.Scene();
        this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 10000);
        // NIfTI world coordinates use the superior direction for +Z.
        this.camera.up.set(0, 0, 1);
        this.canvas = this.renderer.domElement;
        this.canvas.style.visibility = "hidden";
        this.canvas.tabIndex = 0;
        this.canvas.setAttribute("aria-label", "3D CTA. Drag to orbit, Shift-drag to pan, Ctrl-drag to rotate on one axis, and scroll to zoom.");
        this.stage.append(this.canvas);

        this.controls = new OrbitControls(this.camera, this.canvas);
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.2;
        this.controls.listenToKeyEvents(this.canvas);
        this.controls.addEventListener("change", () => this.requestFrame());

        this.emptyTexture = createTexture(new Uint8Array(1), [1, 1, 1], THREE.NearestFilter);
        this.transferTexture = createCtAaaTransfer();
        this.geometry = new THREE.BoxGeometry(1, 1, 1);
        this.material = new THREE.RawShaderMaterial({
            glslVersion: THREE.GLSL3, vertexShader, fragmentShader, side: THREE.BackSide,
            transparent: true, premultipliedAlpha: true, depthWrite: false,
            uniforms: {
                cta: {value: this.emptyTexture}, mask: {value: this.emptyTexture},
                transfer: {value: this.transferTexture},
                cameraInTexture: {value: new THREE.Vector3()}, dimensions: {value: new THREE.Vector3()},
                cropMin: {value: this.cropMin}, cropMax: {value: this.cropMax},
                maskMin: {value: new THREE.Vector3()}, maskMax: {value: new THREE.Vector3(1, 1, 1)},
                textureToMillimetres: {value: new THREE.Matrix3()},
                gradientToWorld: {value: new THREE.Matrix3()},
                maskColor: {value: new THREE.Vector3(1, 0.137, 0.137)}, maskOpacity: {value: 0},
                intensityRange: {value: new THREE.Vector2(-180, 3071)},
                densityThreshold: {value: Number(this.threshold.value)},
            },
        });
        this.volume = new THREE.Mesh(this.geometry, this.material);
        this.volume.matrixAutoUpdate = false;
        this.volume.visible = false;
        this.scene.add(this.volume);

        this.roiObjects = new THREE.Group();
        this.roiObjects.visible = false;
        const edges = new THREE.EdgesGeometry(this.geometry);
        const lineMaterial = new THREE.LineBasicMaterial({color: roiColor, depthTest: false,
            depthWrite: false, transparent: true});
        this.outline = new THREE.LineSegments(edges, lineMaterial);
        this.outline.matrixAutoUpdate = false;
        this.outline.renderOrder = 1;
        this.roiObjects.add(this.outline);
        this.handleGeometry = new THREE.SphereGeometry(1, 12, 8);
        this.handleMaterial = new THREE.MeshBasicMaterial({color: roiColor, depthTest: false,
            depthWrite: false, transparent: true});
        this.handles = Array.from({length: 8}, (_, index) => {
            const handle = new THREE.Mesh(this.handleGeometry, this.handleMaterial);
            handle.userData.corner = index;
            handle.renderOrder = 2;
            this.roiObjects.add(handle);
            return handle;
        });
        this.scene.add(this.roiObjects);

        this.selection = document.createElement("div");
        this.selection.hidden = true;
        this.selection.setAttribute("aria-hidden", "true");
        Object.assign(this.selection.style, {
            position: "absolute", pointerEvents: "none", border: "1px solid #eef3fa",
            background: "#eef3fa26", boxSizing: "border-box",
        });
        this.stage.append(this.selection);
        this.installEvents();
        this.resize = new ResizeObserver(() => this.requestFrame());
        this.resize.observe(this.stage);
        this.workspace = this.host.closest(".st-key-cta-workspace");
        this.workspace?.addEventListener("cta-viewer-settings-change", () => this.readSettings(),
            {signal: this.events.signal});
    }

    installEvents() {
        const {signal} = this.events;
        this.threshold.addEventListener("input", () => {
            this.updateThreshold();
            this.requestFrame();
        }, {signal});
        this.toolbar.addEventListener("click", event => {
            switch (event.target.closest("[data-action]")?.dataset.action) {
                case "box": this.toggleBox(); break;
                case "in": this.zoom(0.8); break;
                case "out": this.zoom(1.25); break;
                case "reset": this.resetView(); break;
            }
        }, {signal});
        this.canvas.addEventListener("pointerdown", event => this.startDrag(event), {signal, capture: true});
        this.canvas.addEventListener("pointermove", event => this.moveDrag(event), {signal});
        this.canvas.addEventListener("pointerup", event => this.endDrag(event, true), {signal});
        this.canvas.addEventListener("pointercancel", event => this.endDrag(event, false), {signal});
        this.canvas.addEventListener("lostpointercapture", event => this.endDrag(event, false), {signal});
        this.canvas.addEventListener("dblclick", () => this.resetView(), {signal});
        this.canvas.addEventListener("keydown", event => {
            if (event.key === "Home") this.resetView();
            else if (event.key === "+" || event.key === "=") this.zoom(0.8);
            else if (event.key === "-") this.zoom(1.25);
            else if (event.key === "Escape" && this.box) this.toggleBox();
            else return;
            event.preventDefault();
        }, {signal});
        this.canvas.addEventListener("webglcontextlost", event => {
            event.preventDefault();
            this.contextLost = true;
            this.reportLoading();
        }, {signal});
        this.canvas.addEventListener("webglcontextrestored", () => {
            this.contextLost = false;
            this.reportLoading();
            this.requestFrame();
        }, {signal});
    }

    setStatus(message) {
        if (this.status.textContent !== message) this.status.textContent = message;
        this.status.hidden = !message;
    }

    disableViewer(message) {
        this.threshold.disabled = true;
        this.toolbar.querySelectorAll("button").forEach(button => { button.disabled = true; });
        this.setStatus(message);
    }

    reportLoading() {
        if (this.enabled && this.ctaTexture && this.maskTexture && this.maskBounds && this.data?.analysis) {
            this.host.dataset.ctaMaskRendered = this.data.analysis;
        } else {
            delete this.host.dataset.ctaMaskRendered;
        }
        if (!this.enabled) {
            this.disableViewer("3D rendering is off.");
            return;
        }
        if (this.contextLost) {
            this.disableViewer("3D graphics context lost. You can still use the slice views.");
            return;
        }
        if (this.ctaError || !this.data?.volumeUrl) {
            this.disableViewer("3D preview is unavailable. You can still use the slice views.");
            return;
        }
        const ready = Boolean(this.ctaTexture);
        this.threshold.disabled = !ready;
        this.toolbar.querySelectorAll("button").forEach(button => { button.disabled = !ready; });
        if (!ready) this.setStatus("Loading 3D CTA…");
        else if (this.maskError) this.setStatus("3D mask is unavailable. Use the slice views to inspect the mask.");
        else this.setStatus("");
    }

    readSettings() {
        const settings = this.workspace?.dataset;
        const current = settings?.ctaSettingsVolume === String(this.data?.volume);
        const enabled = current ? settings.ctaRender3d !== "false" : this.data?.enabled !== false;
        if (enabled !== this.enabled) {
            this.enabled = enabled;
            this.controls.enabled = enabled;
            if (!enabled) {
                cancelAnimationFrame(this.frame);
                this.frame = 0;
                this.canvas.style.visibility = "hidden";
                this.focusMarker.hidden = true;
            }
            this.reportLoading();
            this.requestFrame();
        }
        this.readMaskOpacity();
        this.readRoiVisibility(current && settings.ctaDisplayRoi === "true");
    }

    readMaskOpacity() {
        const cssValue = Number.parseFloat(getComputedStyle(this.root).getPropertyValue("--cta-mask-opacity"));
        const opacity = Number.isNaN(cssValue) ? 0.45 : THREE.MathUtils.clamp(cssValue, 0, 1);
        if (this.maskOpacity !== opacity) {
            this.maskOpacity = opacity;
            this.requestFrame();
        }
    }

    readRoiVisibility(visible) {
        if (this.roiObjects.visible === visible) return;
        if (!visible && this.radius) this.resetCrop();
        this.roiObjects.visible = visible;
        this.requestFrame();
    }

    updateThreshold() {
        const value = Number(this.threshold.value);
        const minimum = Number(this.threshold.min);
        const progress = 100 * (value - minimum) / (Number(this.threshold.max) - minimum);
        this.threshold.style.setProperty("--volume-threshold-position", `${progress}%`);
        this.thresholdValue.value = this.threshold.value;
        this.material.uniforms.densityThreshold.value = value;
    }

    update(data) {
        if (!this.renderer || this.disposed) return;
        const previous = this.data;
        this.data = data;
        const changed = data.volume !== previous?.volume || data.volumeUrl !== previous?.volumeUrl;
        if (changed) {
            this.ctaError = !data.volumeUrl || !data.shape || !data.affine ||
                Math.max(...data.shape) > this.renderer.getContext().getParameter(this.renderer.getContext().MAX_3D_TEXTURE_SIZE) ||
                typeof DecompressionStream === "undefined";
            if (!this.ctaError) {
                this.volume.matrix.copy(volumeTransform(data));
                this.volume.matrixWorldNeedsUpdate = true;
                this.inverse.copy(this.volume.matrix).invert();
                const basis = this.material.uniforms.textureToMillimetres.value;
                basis.setFromMatrix4(this.volume.matrix);
                this.material.uniforms.gradientToWorld.value.getNormalMatrix(this.volume.matrix);
                this.material.uniforms.dimensions.value.fromArray(data.shape);
                this.material.uniforms.intensityRange.value.fromArray(data.intensityRange);
                // Fit the affine-transformed bounds to the requested fraction of the viewport height.
                this.radius = 0;
                this.frontFitDistance = 0;
                const verticalSlope = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) * defaultViewportFill;
                for (const x of [-0.5, 0.5]) {
                    for (const y of [-0.5, 0.5]) {
                        for (const z of [-0.5, 0.5]) {
                            const corner = new THREE.Vector3(x, y, z).applyMatrix4(this.volume.matrix);
                            this.radius = Math.max(this.radius, corner.length());
                            this.frontFitDistance = Math.max(this.frontFitDistance,
                                corner.y + Math.abs(corner.z) / verticalSlope);
                        }
                    }
                }
                this.threshold.value = this.threshold.defaultValue;
                this.updateThreshold();
                this.resetCrop();
                this.resetView();
            }
            this.loadTexture("cta", this.ctaError ? null : data.volumeUrl, THREE.LinearFilter);
        }
        if (changed || data.analysis !== previous?.analysis || data.maskUrl !== previous?.maskUrl) {
            this.maskError = Boolean(data.hasMask && !data.maskUrl);
            this.loadTexture("mask", this.ctaError ? null : data.maskUrl, THREE.NearestFilter);
        }
        if (!this.ctaError && data.target && (changed || data.navigation !== previous?.navigation)) {
            const point = new THREE.Vector3().fromArray(data.target)
                .addScalar(0.5).divide(this.material.uniforms.dimensions.value);
            if (["x", "y", "z"].some(axis => point[axis] < this.cropMin[axis] || point[axis] > this.cropMax[axis])) {
                this.resetCrop();
            }
            this.focusPoint = point.addScalar(-0.5).applyMatrix4(this.volume.matrix);
            this.centerOn(this.focusPoint);
            this.requestFrame();
        } else if (!data.target || this.ctaError) {
            this.focusPoint = null;
            this.focusMarker.hidden = true;
        }
        this.material.uniforms.maskColor.value.fromArray(data.maskColor ?? [255, 35, 35]).multiplyScalar(1 / 255);
        this.readSettings();
        this.reportLoading();
    }

    loadTexture(kind, url, filter) {
        const requestKey = `${kind}Request`;
        const textureKey = `${kind}Texture`;
        this[requestKey]?.abort();
        this[textureKey]?.dispose();
        this[textureKey] = null;
        this.material.uniforms[kind].value = this.emptyTexture;
        if (kind === "cta") this.volume.visible = false;
        if (!url) {
            this.requestFrame();
            return;
        }
        const request = new AbortController();
        this[requestKey] = request;
        readTexture(url, this.data.shape, request.signal, filter, kind === "cta" ? 2 : 1).then(texture => {
            if (request.signal.aborted || this.disposed) {
                texture.dispose();
                return;
            }
            this[textureKey] = texture;
            this.material.uniforms[kind].value = texture;
            if (kind === "cta") {
                this.volume.visible = true;
            } else {
                this.maskBounds = occupiedBounds(texture);
                if (this.maskBounds) {
                    this.material.uniforms.maskMin.value.copy(this.maskBounds.low);
                    this.material.uniforms.maskMax.value.copy(this.maskBounds.high);
                }
            }
            this.reportLoading();
            this.requestFrame();
        }).catch(error => {
            if (request.signal.aborted || this.disposed) return;
            console.warn(`Unable to load 3D ${kind} texture`, error);
            this[`${kind}Error`] = true;
            this.reportLoading();
        });
    }

    requestFrame() {
        if (this.enabled && !this.frame && !this.contextLost && !this.disposed) {
            this.frame = requestAnimationFrame(() => this.render());
        }
    }

    render() {
        this.frame = 0;
        if (!this.enabled || this.contextLost || this.disposed) return;
        const {clientWidth: width, clientHeight: height} = this.stage;
        if (!width || !height) return;
        const ratio = Math.min(1.25, window.devicePixelRatio, Math.sqrt(850000 / (width * height)));
        const changedSize = this.viewport.x !== width || this.viewport.y !== height;
        if (this.renderer.getPixelRatio() !== ratio) this.renderer.setPixelRatio(ratio);
        if (changedSize) {
            this.viewport.set(width, height);
            this.renderer.setSize(width, height, false);
            this.camera.aspect = width / height;
            this.camera.updateProjectionMatrix();
        }
        if (this.ctaTexture) {
            this.applyDrag();
            this.controls.update();
            const uniforms = this.material.uniforms;
            uniforms.cameraInTexture.value.copy(this.camera.position).applyMatrix4(this.inverse).addScalar(0.5);
            uniforms.maskOpacity.value = this.maskTexture && this.maskBounds ? this.maskOpacity : 0;
        }
        this.renderer.render(this.scene, this.camera);
        if (this.ctaTexture) this.canvas.style.visibility = "visible";
        if (this.ctaTexture && this.focusPoint) {
            const point = this.focusPoint.clone().project(this.camera);
            this.focusMarker.hidden = Math.abs(point.x) > 1 || Math.abs(point.y) > 1 || Math.abs(point.z) > 1;
            if (!this.focusMarker.hidden) {
                this.focusMarker.style.transform =
                    `translate(${(point.x + 1) * width / 2}px, ${(1 - point.y) * height / 2}px) translate(-50%, -50%)`;
            }
        }
    }

    resetView() {
        if (!this.radius) return;
        const distance = this.frontFitDistance;
        this.controls.target.set(0, 0, 0);
        // NIfTI world coordinates place anterior at +Y and superior at +Z.
        this.camera.position.set(0, distance, 0);
        this.controls.minDistance = this.radius * 0.12;
        this.controls.maxDistance = Math.max(distance * 2, this.radius * 12);
        this.camera.near = Math.max(0.01, this.radius * 0.001);
        this.camera.far = this.controls.maxDistance * 4;
        this.camera.updateProjectionMatrix();
        this.controls.update();
        this.requestFrame();
    }

    zoom(factor) {
        const delta = this.camera.position.clone().sub(this.controls.target);
        const distance = THREE.MathUtils.clamp(delta.length() * factor, this.controls.minDistance,
            this.controls.maxDistance);
        this.camera.position.copy(this.controls.target).add(delta.setLength(distance));
        this.requestFrame();
    }

    centerOn(target) {
        this.camera.position.add(target.clone().sub(this.controls.target));
        this.controls.target.copy(target);
        this.controls.update();
    }

    resetCrop() {
        this.cropMin.set(0, 0, 0);
        this.cropMax.set(1, 1, 1);
        this.updateCropObjects();
    }

    updateCropObjects() {
        const center = this.cropMin.clone().add(this.cropMax).multiplyScalar(0.5).addScalar(-0.5);
        const span = this.cropMax.clone().sub(this.cropMin);
        const box = new THREE.Matrix4().makeScale(span.x, span.y, span.z).setPosition(center);
        this.outline.matrix.multiplyMatrices(this.volume.matrix, box);
        this.outline.matrixWorldNeedsUpdate = true;
        for (const handle of this.handles) {
            for (let axis = 0; axis < 3; axis += 1) {
                const upper = (handle.userData.corner & (1 << axis)) !== 0;
                const bound = upper ? this.cropMax : this.cropMin;
                handle.position.setComponent(axis, bound.getComponent(axis) - 0.5);
            }
            handle.position.applyMatrix4(this.volume.matrix);
            handle.scale.setScalar(this.radius * 0.035);
        }
    }

    toggleBox() {
        this.box = !this.box;
        this.boxButton.setAttribute("aria-pressed", String(this.box));
        this.canvas.style.cursor = this.box ? "crosshair" : "";
    }

    screenPoint(event) {
        const bounds = this.canvas.getBoundingClientRect();
        return new THREE.Vector2(
            THREE.MathUtils.clamp(event.clientX - bounds.left, 0, bounds.width),
            THREE.MathUtils.clamp(event.clientY - bounds.top, 0, bounds.height),
        );
    }

    pointerRay(point) {
        const width = this.canvas.clientWidth;
        const height = this.canvas.clientHeight;
        this.raycaster.setFromCamera(new THREE.Vector2(point.x * 2 / width - 1, 1 - point.y * 2 / height),
            this.camera);
        return this.raycaster.ray;
    }

    startDrag(event) {
        if (this.drag || event.button !== 0 || !this.ctaTexture) return;
        const point = this.screenPoint(event);
        const drag = {id: event.pointerId, point, previous: point};
        if (event.ctrlKey || event.shiftKey) {
            drag.mode = event.ctrlKey ? "rotate" : "pan";
            // Finish any inertia from a previous orbit before locking this gesture.
            this.controls.enableDamping = false;
            this.controls.update();
            this.controls.enableDamping = true;
        } else {
            const ray = this.pointerRay(point);
            const hit = this.roiObjects.visible && this.raycaster.intersectObjects(this.handles, false)[0];
            if (hit) {
                const normal = this.camera.getWorldDirection(new THREE.Vector3());
                drag.mode = "roi";
                drag.corner = hit.object.userData.corner;
                drag.bounds = [this.cropMin.clone(), this.cropMax.clone()];
                drag.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, hit.point);
                drag.origin = hit.point.clone().applyMatrix4(this.inverse);
            } else if (this.box) {
                drag.mode = "box";
            } else return;
        }
        this.drag = drag;
        event.preventDefault();
        event.stopImmediatePropagation();
        this.canvas.focus({preventScroll: true});
        this.controls.enabled = false;
        this.canvas.setPointerCapture(event.pointerId);
        this.requestFrame();
    }

    moveDrag(event) {
        const drag = this.drag;
        if (drag?.id !== event.pointerId) return;
        const point = this.screenPoint(event);
        if (drag.mode === "rotate" && !drag.axis) {
            const motion = point.clone().sub(drag.point);
            if (motion.lengthSq() < 16) return;
            drag.axis = Math.abs(motion.x) >= Math.abs(motion.y) ? "x" : "y";
        }
        drag.pending = point;
        this.requestFrame();
    }

    applyDrag() {
        const drag = this.drag;
        const point = drag?.pending;
        if (!point) return;
        drag.pending = null;
        if (drag.mode === "box") {
            this.selection.hidden = false;
            Object.assign(this.selection.style, {
                left: `${Math.min(point.x, drag.point.x)}px`, top: `${Math.min(point.y, drag.point.y)}px`,
                width: `${Math.abs(point.x - drag.point.x)}px`, height: `${Math.abs(point.y - drag.point.y)}px`,
            });
        } else if (drag.mode === "roi") {
            this.moveCropCorner(drag, point);
        } else if (drag.mode === "pan") {
            this.panVolume(point.clone().sub(drag.previous));
            drag.previous = point;
        } else {
            this.rotateVolume(drag, point);
        }
    }

    moveCropCorner(drag, point) {
        const intersection = this.pointerRay(point).intersectPlane(drag.plane, new THREE.Vector3());
        if (!intersection) return;
        const delta = intersection.applyMatrix4(this.inverse).sub(drag.origin);
        const [startMin, startMax] = drag.bounds;
        for (let axis = 0; axis < 3; axis += 1) {
            const upper = Boolean(drag.corner & (1 << axis));
            const start = (upper ? startMax : startMin).getComponent(axis);
            const minimum = 1 / this.data.shape[axis];
            const low = upper ? startMin.getComponent(axis) + minimum : 0;
            const high = upper ? 1 : startMax.getComponent(axis) - minimum;
            (upper ? this.cropMax : this.cropMin).setComponent(axis,
                THREE.MathUtils.clamp(start + delta.getComponent(axis), low, high));
        }
        this.updateCropObjects();
    }

    panVolume(delta) {
        const distance = this.camera.position.distanceTo(this.controls.target);
        const scale = 2 * distance * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) / this.canvas.clientHeight;
        const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0);
        const up = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 1);
        const target = this.controls.target.clone().addScaledVector(right, -delta.x * scale)
            .addScaledVector(up, delta.y * scale);
        this.centerOn(target);
    }

    rotateVolume(drag, point) {
        const motion = point[drag.axis] - drag.previous[drag.axis];
        const angle = -2 * Math.PI * motion / this.canvas.clientHeight;
        const offset = this.camera.position.clone().sub(this.controls.target);
        if (drag.axis === "x") {
            offset.applyAxisAngle(this.camera.up, angle);
        } else {
            const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0);
            const polar = offset.angleTo(this.camera.up);
            offset.applyAxisAngle(right, THREE.MathUtils.clamp(angle, 0.001 - polar, Math.PI - 0.001 - polar));
        }
        this.camera.position.copy(this.controls.target).add(offset);
        this.controls.update();
        drag.previous = point;
    }

    endDrag(event, commit) {
        const drag = this.drag;
        if (drag?.id !== event.pointerId) return;
        this.applyDrag();
        this.drag = null;
        this.controls.enabled = true;
        this.selection.hidden = true;
        if (this.canvas.hasPointerCapture(event.pointerId)) this.canvas.releasePointerCapture(event.pointerId);
        if (commit && drag.mode === "box") {
            const end = this.screenPoint(event);
            const width = Math.abs(end.x - drag.point.x);
            const height = Math.abs(end.y - drag.point.y);
            if (width > 5 && height > 5) {
                const normal = this.camera.getWorldDirection(new THREE.Vector3());
                const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, this.controls.target);
                const ray = this.pointerRay(end.add(drag.point).multiplyScalar(0.5));
                const center = ray.intersectPlane(plane, new THREE.Vector3());
                if (center) this.centerOn(center);
                this.zoom(Math.max(width / this.canvas.clientWidth, height / this.canvas.clientHeight));
            }
        }
        this.requestFrame();
    }

    dispose() {
        if (this.disposed) return;
        this.disposed = true;
        delete this.host.dataset.ctaMaskRendered;
        this.events.abort();
        this.ctaRequest?.abort();
        this.maskRequest?.abort();
        this.resize?.disconnect();
        cancelAnimationFrame(this.frame);
        if (!this.renderer) return;
        this.controls.dispose();
        this.geometry.dispose();
        this.material.dispose();
        this.outline.geometry.dispose();
        this.outline.material.dispose();
        this.handleGeometry.dispose();
        this.handleMaterial.dispose();
        this.ctaTexture?.dispose();
        this.maskTexture?.dispose();
        this.emptyTexture.dispose();
        this.transferTexture.dispose();
        this.renderer.dispose();
        this.renderer.forceContextLoss();
        this.canvas.remove();
        this.selection.remove();
    }
}

const viewers = new WeakMap();

async function waitForSlices(root, volume, signal) {
    const review = root.getRootNode().host?.closest(".st-key-cta-review-layout");
    if (!review) return;
    await new Promise(resolve => {
        const finish = () => {
            clearTimeout(timeout);
            observer.disconnect();
            signal.removeEventListener("abort", finish);
            resolve();
        };
        const check = () => {
            const visible = [...review.querySelectorAll("[data-cta-slice-volume]")]
                .filter(slice => slice.dataset.ctaSliceVolume === String(volume));
            if (visible.length >= 3) finish();
        };
        const observer = new MutationObserver(check);
        const timeout = setTimeout(finish, 2000);
        signal.addEventListener("abort", finish, {once: true});
        observer.observe(review, {childList: true, subtree: true, attributeFilter: ["data-cta-slice-volume"]});
        check();
    });
    if (!signal.aborted) await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
}

export default function render({data, parentElement}) {
    const root = parentElement.querySelector(".volume-viewer");
    let mount = viewers.get(parentElement);
    if (mount?.root !== root || mount.data.volume !== data.volume) {
        mount?.waiting.abort();
        mount?.viewer?.dispose();
        mount = {root, data, waiting: new AbortController()};
        viewers.set(parentElement, mount);
        const current = mount;
        const isCurrent = () => root.isConnected && viewers.get(parentElement) === current;
        (async () => {
            if (!data.libraryUrl) throw Error("The Three.js bundle is missing");
            await waitForSlices(root, data.volume, current.waiting.signal);
            if (!isCurrent()) return;
            const library = await import(new URL(data.libraryUrl, location.href).href);
            if (!isCurrent()) return;
            ({THREE, OrbitControls} = library);
            current.viewer = new VolumeViewer(root);
            current.viewer.update(current.data);
        })().catch(error => {
            if (!isCurrent()) return;
            console.warn("Unable to initialize the 3D CTA viewer", error);
            current.viewer?.dispose();
            const status = root.querySelector(".volume-status");
            status.textContent = "3D preview is unavailable. You can still use the slice views.";
            status.hidden = false;
        });
    } else {
        mount.data = data;
        mount.viewer?.update(data);
    }
    return () => queueMicrotask(() => {
        if (root.isConnected) return;
        mount.waiting.abort();
        mount.viewer?.dispose();
        if (viewers.get(parentElement) === mount) viewers.delete(parentElement);
    });
}
