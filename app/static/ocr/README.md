# Lectura del sticker en el celular (V155)

Copia local (sin depender de páginas externas) de:

- tesseract.js 5.1.1: `tesseract.min.js`, `worker.min.js` (Apache-2.0, ver `LICENSE-tesseract.js.md`)
- tesseract.js-core 5.1.1: `tesseract-core-simd-lstm.wasm.js` y `tesseract-core-lstm.wasm.js` (Apache-2.0, ver `LICENSE-tesseract.js-core`)
- datos de inglés de @tesseract.js-data/eng 1.0.0, `4.0.0_best_int/eng.traineddata.gz` (Apache-2.0): letras y números del sticker

Los usa `templates/_v155_escaneo.html` para leer LOTE, FP y FV de la foto del sticker en el mismo celular.
