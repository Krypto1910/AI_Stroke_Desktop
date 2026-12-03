# Three.js vendor asset

The CTA volume viewer loads `three.module.js` locally. The bundle contains the WebGL build of Three.js r180 and its OrbitControls add-on. Its MIT license is in `LICENSE.three.txt`.

To rebuild the bundle, install `three@0.180.0` and `esbuild@0.25.10` in a temporary npm project. Create this `entry.js` file in that project.

```javascript
import * as THREE from "three";
export { THREE };
export { OrbitControls } from "three/addons/controls/OrbitControls.js";
```

Run this command in the temporary project, then copy the output and the Three.js license into this directory.

```sh
npx esbuild entry.js --bundle --format=esm --minify --legal-comments=none --banner:js="/*! Three.js r180 and OrbitControls | MIT | See LICENSE.three.txt */" --outfile=three.module.js
```
