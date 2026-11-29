Third-party files served with the portal, so its pages need no CDN.
- bootstrap-5.1.3.min.css, bootstrap-5.1.3.bundle.min.js: npm bootstrap@5.1.3 (MIT, LICENSE-bootstrap.txt), the version
  salmobase uses; copied unchanged from salmo-snp.
- htmx-2.0.11.min.js: npm htmx.org@2.0.11 (0BSD, LICENSE-htmx.txt); copied unchanged from salmo-snp.
- regl-scatterplot-1.16.0.min.js: npm regl-scatterplot@1.16.0 (MIT, LICENSE-regl-scatterplot.txt) and its dependencies
  (regl, pub-sub-es, dom-2d-camera, camera-2d-simple, gl-matrix, regl-line and @flekschas/utils, MIT; earcut, ISC;
  their notices are at the end of the file), bundled by ../../../../js (npm ci && npm run build).
- comfortaa-v47-latin.woff2: the brand's font, salmobase's title font, as in salmo-snp (G, 2026-11-29): Comfortaa v47,
  its Latin variable woff2 (weights 300-700) as Google Fonts serves it (SIL Open Font License 1.1,
  LICENSE-comfortaa.txt); copied unchanged from salmo-snp; style.css names it.
To update a file, rebuild or replace it, rename it with the version, and change the templates and this list.

f5210fa3e7f0245a4c51eb7f280092c0ef99fdd28c45e17dab8cc5854fdf4fd3  bootstrap-5.1.3.bundle.min.js
d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717  htmx-2.0.11.min.js
d83d90098d0a2a75b465090aad07b125c7c058e25a2fde1cee4ed964a1763736  regl-scatterplot-1.16.0.min.js
62f74b1cf824a89f03554c638e719594c309b4d8a627a758928c0516fa7890ab  bootstrap-5.1.3.min.css
4c53d8e2a813441bf080c4c50f68d5d104f211063f16994cc79df3d40bce50b5  comfortaa-v47-latin.woff2
