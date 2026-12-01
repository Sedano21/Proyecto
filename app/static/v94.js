/* V94 (01-dic-2026): regla general de fotos: sin límite de cantidad.
   - En todo campo de archivos con «multiple», cada vez que se elige o se toma una foto se AGREGA a las anteriores
     (en el celular, al volver a tocar el campo no se pierden las fotos ya tomadas).
   - Las fotos grandes se reducen en el mismo celular (lado mayor 1920 px, JPEG) antes de enviarlas, para que se puedan
     subir muchas fotos juntas sin pasar el tamaño máximo del envío. Los PDF y videos no se tocan. */
(function () {
  if (!window.DataTransfer || !window.FileReader) return;
  var LADO = 1920, CALIDAD = 0.82, UMBRAL = 1.2 * 1024 * 1024;
  function reducir(file) {
    return new Promise(function (ok) {
      if (!/^image\/(jpeg|png|webp)$/i.test(file.type) || file.size < UMBRAL) return ok(file);
      var img = new Image(), url = URL.createObjectURL(file);
      img.onload = function () {
        var esc = Math.min(1, LADO / Math.max(img.width, img.height));
        var c = document.createElement('canvas');
        c.width = Math.round(img.width * esc); c.height = Math.round(img.height * esc);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) {
          if (!b || b.size >= file.size) return ok(file);
          ok(new File([b], file.name.replace(/\.(png|webp)$/i, '.jpg'), {type: 'image/jpeg', lastModified: Date.now()}));
        }, 'image/jpeg', CALIDAD);
      };
      img.onerror = function () { URL.revokeObjectURL(url); ok(file); };
      img.src = url;
    });
  }
  var acumulado = new WeakMap();
  document.addEventListener('change', function (e) {
    var inp = e.target;
    if (!inp || inp.type !== 'file' || inp.dataset.v94ocupado) return;
    var nuevos = Array.prototype.slice.call(inp.files || []);
    if (!nuevos.length) return;
    inp.dataset.v94ocupado = '1';
    Promise.all(nuevos.map(reducir)).then(function (listos) {
      var dt = new DataTransfer();
      if (inp.multiple) (acumulado.get(inp) || []).forEach(function (f) { dt.items.add(f); });
      listos.forEach(function (f) { dt.items.add(f); });
      inp.files = dt.files;
      if (inp.multiple) {
        acumulado.set(inp, Array.prototype.slice.call(dt.files));
        var aviso = inp.nextElementSibling && inp.nextElementSibling.classList && inp.nextElementSibling.classList.contains('v94-n')
          ? inp.nextElementSibling : null;
        if (!aviso) { aviso = document.createElement('span'); aviso.className = 'v94-n small muted'; inp.insertAdjacentElement('afterend', aviso); }
        aviso.textContent = ' ' + dt.files.length + ' archivo(s) listo(s). Toque de nuevo para agregar más.';
      }
    }).finally(function () { delete inp.dataset.v94ocupado; });
  }, true);
})();
