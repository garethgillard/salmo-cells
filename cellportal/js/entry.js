// The portal's one bundled library: regl-scatterplot (MIT, Fritz Lekschas) and its dependencies, as an ES module.
// Rebuild: npm ci && npm run build (writes ../cellportal/static/cellportal/vendor/regl-scatterplot-1.16.0.min.js).
export { default as createScatterplot } from "regl-scatterplot";
