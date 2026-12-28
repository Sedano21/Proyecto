/* V94 (01-dic-2026): regla general de fotos: sin límite de cantidad.
   - En todo campo de archivos con «multiple», cada vez que se elige o se toma una foto se AGREGA a las anteriores
     (en el celular, al volver a tocar el campo no se pierden las fotos ya tomadas).
   - Las fotos grandes se reducen en el mismo celular (lado mayor 1920 px, JPEG) antes de enviarlas, para que se puedan
     subir muchas fotos juntas sin pasar el tamaño máximo del envío. Los PDF y videos no se tocan. */
(function () {
  if (!window.DataTransfer || !window.FileReader) return;
  var LADO = 1280, CALIDAD = 0.7, UMBRAL = 300 * 1024;  // V264/V367: fotos livianas (suben rápido con datos móviles)
  function reducir(file) {
    /* V312: «se quedó en el loading al subir su foto de término»: si el celular no termina de reducir la foto en 6 s
       (o falla), se usa la foto original; nunca se queda esperando */
    var hecho = false;
    return new Promise(function (ok0) {
      function ok(x) { if (!hecho) { hecho = true; ok0(x); } }
      setTimeout(function () { ok(file); }, 8000);
      try {
      if (!/^image\/(jpeg|png|webp)$/i.test(file.type) || file.size < UMBRAL) return ok(file);
      function aBlob(c) {
        c.toBlob(function (b) {
          if (!b || b.size >= file.size) return ok(file);
          ok(new File([b], file.name.replace(/\.(png|webp)$/i, '.jpg'), {type: 'image/jpeg', lastModified: Date.now()}));
        }, 'image/jpeg', CALIDAD);
      }
      /* V367: «demora en cargar al enviar al líder»: el celular achica la foto con su método rápido (createImageBitmap);
         antes, en celulares lentos, a los 6 s se mandaba la foto original (varios MB) y la subida con datos demoraba */
      /* V383: «se demora en subir las imágenes (montacarguista y otras)»: la foto se decodifica YA achicada (más rápido
         y con menos memoria en celulares sencillos); si el método rápido no responde en 2,5 s se usa el otro (antes se
         esperaban 8 s y se mandaba la foto original de varios MB por datos móviles) */
      var via = '';
      function lentoUnaVez() { if (!via) { via = 'lento'; lento(); } }
      if (window.createImageBitmap) {
        setTimeout(lentoUnaVez, 2500);
        var conTam;
        try { conTam = createImageBitmap(file, {resizeWidth: LADO, resizeQuality: 'medium'}); }
        catch (e1) { conTam = createImageBitmap(file); }
        conTam.then(function (bm) {
          if (via) { if (bm.close) bm.close(); return; }
          via = 'rapido';
          var esc = Math.min(1, LADO / Math.max(bm.width, bm.height));
          var c = document.createElement('canvas');
          c.width = Math.round(bm.width * esc); c.height = Math.round(bm.height * esc);
          c.getContext('2d').drawImage(bm, 0, 0, c.width, c.height);
          if (bm.close) bm.close();
          aBlob(c);
        }, function () { lentoUnaVez(); });
        return;
      }
      lentoUnaVez();
      function lento() {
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
      }
      } catch (e) { ok(file); }
    });
  }
  var acumulado = new WeakMap();
  /* V293: «toman su primera foto y luego se elimina solita cuando se apaga la pantalla»: el celular puede recargar la
     página (al apagar la pantalla o al abrir la cámara) y se perdía la foto. Cada foto elegida se guarda en el mismo
     celular (IndexedDB) y, si la página se recarga, vuelve a ponerse sola en su casilla. Se borra al enviar el
     formulario o a las 12 horas. */
  var BD = null, HORAS = 12;
  function bd() {
    if (BD) return BD;
    BD = new Promise(function (ok) {
      try { var r = indexedDB.open('cp-fotos', 1);
        r.onupgradeneeded = function () { r.result.createObjectStore('f'); };
        r.onsuccess = function () { ok(r.result); }; r.onerror = function () { ok(null); };
      } catch (x) { ok(null); } });
    return BD; }
  function clave(inp) {
    if (!inp.form) return null;
    var forms = [].slice.call(document.forms), campos = [].slice.call(inp.form.querySelectorAll('input[type=file]'));
    return location.pathname + location.search + '|' + (inp.id || ('f' + forms.indexOf(inp.form) + ':' + (inp.name || '') + ':' + campos.indexOf(inp)));
  }
  function guardarFotos(inp) {
    var k = clave(inp); if (!k) return;
    var fs = [].slice.call(inp.files || []);
    bd().then(function (db) { if (!db) return;
      try { var st = db.transaction('f', 'readwrite').objectStore('f');
        if (fs.length) st.put({ts: Date.now(), files: fs.map(function (f) { return {b: f, n: f.name, t: f.type}; })}, k); else st.delete(k);
      } catch (x) {} });
  }
  function olvidarFotos(form) {
    var ks = [].map.call(form.querySelectorAll('input[type=file]'), clave).filter(Boolean); if (!ks.length) return;
    bd().then(function (db) { if (!db) return; try { var st = db.transaction('f', 'readwrite').objectStore('f'); ks.forEach(function (k) { st.delete(k); }); } catch (x) {} });
  }
  function recuperar() {
    var ins = [].slice.call(document.querySelectorAll('form input[type=file]')); if (!ins.length) return;
    bd().then(function (db) { if (!db) return;
      ins.forEach(function (inp) { var k = clave(inp); if (!k || (inp.files && inp.files.length)) return;
        try { var r = db.transaction('f').objectStore('f').get(k);
          r.onsuccess = function () { var v = r.result; if (!v) return;
            if (Date.now() - v.ts > HORAS * 3600e3) { try { db.transaction('f', 'readwrite').objectStore('f').delete(k); } catch (x) {} return; }
            var dt = new DataTransfer();
            v.files.forEach(function (x) { dt.items.add(new File([x.b], x.n, {type: x.t})); });
            inp.files = dt.files; if (inp.multiple) acumulado.set(inp, [].slice.call(dt.files));
            inp.dataset.v94ocupado = '1';  /* que el aviso de cambio no la vuelva a procesar */
            inp.dispatchEvent(new Event('change', {bubbles: true}));
            delete inp.dataset.v94ocupado;
            var a = document.createElement('span'); a.className = 'v293-rec small'; a.textContent = ' ✔ Tu foto sigue guardada (' + dt.files.length + ').';
            inp.insertAdjacentElement('afterend', a);
          }; } catch (x) {} }); });
  }
  if (window.indexedDB) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', recuperar); else recuperar();
  }
  document.addEventListener('change', function (e) {
    var inp = e.target;
    if (!inp || inp.type !== 'file' || inp.dataset.v94ocupado) return;
    var nuevos = Array.prototype.slice.call(inp.files || []);
    if (!nuevos.length) return;
    inp.dataset.v94ocupado = '1';
    inp.dataset.v94desde = String(Date.now());
    function libre() { delete inp.dataset.v94ocupado; delete inp.dataset.v94desde; }
    Promise.all(nuevos.map(reducir)).then(function (listos) {
      var dt = new DataTransfer();
      if (inp.multiple) (acumulado.get(inp) || []).forEach(function (f) { dt.items.add(f); });
      listos.forEach(function (f) { dt.items.add(f); });
      inp.files = dt.files;
      guardarFotos(inp);
      if (inp.multiple) {
        acumulado.set(inp, Array.prototype.slice.call(dt.files));
        var aviso = inp.nextElementSibling && inp.nextElementSibling.classList && inp.nextElementSibling.classList.contains('v94-n')
          ? inp.nextElementSibling : null;
        if (!aviso) { aviso = document.createElement('span'); aviso.className = 'v94-n small muted'; inp.insertAdjacentElement('afterend', aviso); }
        aviso.textContent = ' ' + dt.files.length + ' archivo(s) listo(s). Toque de nuevo para agregar más.';
      }
    }).then(libre, libre);  /* V312: sin «finally» (algunos Android antiguos no lo tienen y la foto quedaba «en proceso») */
  }, true);
  /* V264: si se pulsa «Guardar» mientras el celular aún reduce la foto, se espera a que termine (antes se subía la foto
     original, muy pesada, y el guardado demoraba mucho) */
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!(f instanceof HTMLFormElement)) return;
    /* V312: como máximo 8 s de espera; luego se envía igual (la foto que haya) */
    var ocupado = [].some.call(f.querySelectorAll('input[type=file]'), function (i) {
      return i.dataset.v94ocupado && (Date.now() - (+i.dataset.v94desde || 0)) < 10000; });
    if (!ocupado) { olvidarFotos(f); return; }
    e.preventDefault(); e.stopImmediatePropagation();
    var quien = e.submitter || null;
    setTimeout(function () { if (f.requestSubmit) f.requestSubmit(quien); else f.submit(); }, 250);
  }, true);
})();
