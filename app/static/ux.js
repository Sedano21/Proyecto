/* Componentes de interfaz de la ronda UX (24-oct-2026): divulgación progresiva y formularios dinámicos.
   1. Ventanas (modal) y paneles laterales (drawer): <dialog class="modal|drawer" id="x"> + botón [data-open="x"].
   2. Asistente por pasos: <form class="wizard"> con secciones .wz-step; botones [data-next] / [data-prev].
   3. Tarjetas según cantidad: <input data-repeat="#destino" data-template="#plantilla"> crea solo N tarjetas.
   4. Horas en formato 12 h o 24 h: <input data-hora> valida y normaliza.
   5. Selector con búsqueda: <select data-search> agrega un filtro rápido encima de la lista.
   6. Validación en tiempo real del producto y el paquete (parte de producción): [data-product-info].
   7. Recarga periódica de un panel: [data-refresh="segundos"]. */
(function () {
  'use strict';
  function $all(sel, root) { return [].slice.call((root || document).querySelectorAll(sel)); }

  /* 1. modales y paneles laterales */
  document.addEventListener('click', function (e) {
    var op = e.target.closest('[data-open]');
    if (op) {
      var d = document.getElementById(op.getAttribute('data-open').replace(/^#/, ''));
      if (d && d.showModal) {
        e.preventDefault();
        Object.keys(op.dataset).forEach(function (k) {
          if (k.indexOf('set') === 0 && k.length > 3) {
            var name = k.slice(3).replace(/^[A-Z]/, function (c) { return c.toLowerCase(); }).replace(/[A-Z]/g, function (c) { return '_' + c.toLowerCase(); });
            $all('[name="' + name + '"]', d).forEach(function (el) { el.value = op.dataset[k]; });
            $all('[data-show="' + name + '"]', d).forEach(function (el) { el.textContent = op.dataset[k]; });
          }
        });
        d.showModal();
        var f = d.querySelector('input:not([type=hidden]),select,textarea'); if (f) try { f.focus(); } catch (err) {}
      }
      return;
    }
    var cl = e.target.closest('[data-close]');
    if (cl) { var dd = cl.closest('dialog'); if (dd) { e.preventDefault(); dd.close(); } }
  });
  $all('dialog.modal, dialog.drawer').forEach(function (d) {
    d.addEventListener('click', function (e) { if (e.target === d) d.close(); });
    if (d.hasAttribute('data-autoopen')) { try { d.showModal(); } catch (err) {} }
  });

  /* 2. asistente por pasos */
  $all('form.wizard').forEach(function (f) {
    var steps = $all('.wz-step', f), nav = f.querySelector('.steps'), i = 0;
    function show(n) {
      i = Math.max(0, Math.min(n, steps.length - 1));
      steps.forEach(function (s, k) { s.hidden = k !== i; });
      if (nav) $all('li', nav).forEach(function (li, k) { li.className = k < i ? 'done' : (k === i ? 'now' : ''); });
    }
    function valid(step) {
      var ok = true;
      $all('input,select,textarea', step).forEach(function (el) { if (ok && el.willValidate && !el.checkValidity()) { el.reportValidity(); ok = false; } });
      return ok;
    }
    f.addEventListener('click', function (e) {
      if (e.target.closest('[data-next]')) { e.preventDefault(); if (valid(steps[i])) show(i + 1); }
      if (e.target.closest('[data-prev]')) { e.preventDefault(); show(i - 1); }
    });
    var err = steps.findIndex ? steps.findIndex(function (s) { return s.querySelector('.invalid'); }) : -1;
    show(err > 0 ? err : 0);
  });

  /* 3. tarjetas según cantidad (sin filas vacías fijas) */
  $all('[data-repeat]').forEach(function (inp) {
    var box = document.querySelector(inp.getAttribute('data-repeat')),
        tpl = document.querySelector(inp.getAttribute('data-template')),
        max = parseInt(inp.getAttribute('data-max') || '50', 10);
    if (!box || !tpl) return;
    function render() {
      var n = Math.max(0, Math.min(parseInt(inp.value || '0', 10) || 0, max)), cur = box.children.length;
      for (var k = cur; k < n; k++) {
        var html = tpl.innerHTML.replace(/__N__/g, String(k + 1));
        var wrap = document.createElement('div'); wrap.innerHTML = html.trim();
        box.appendChild(wrap.firstElementChild);
      }
      while (box.children.length > n) box.removeChild(box.lastElementChild);
      var empty = document.querySelector(inp.getAttribute('data-empty') || '#none');
      if (empty) empty.hidden = n > 0;
      box.dispatchEvent(new Event('repeat'));
    }
    inp.addEventListener('input', render); render();
  });
  /* no repetir el mismo colaborador en dos tarjetas */
  document.addEventListener('change', function (e) {
    var sel = e.target.closest('select[data-unique]'); if (!sel) return;
    var grupo = sel.getAttribute('data-unique'), usados = {};
    $all('select[data-unique="' + grupo + '"]').forEach(function (s) { if (s.value) usados[s.value] = (usados[s.value] || 0) + 1; });
    $all('select[data-unique="' + grupo + '"]').forEach(function (s) {
      s.setCustomValidity(s.value && usados[s.value] > 1 ? 'Este colaborador ya está en otra tarjeta.' : '');
    });
  });

  /* 4. horas 12 h / 24 h */
  function parseHora(t) {
    t = String(t || '').trim().toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ');
    if (!t) return '';
    var m = t.match(/^(\d{1,2})(?::(\d{2}))?\s*(a ?m|p ?m)?$/);
    if (!m) return null;
    var h = +m[1], mi = +(m[2] || 0), suf = m[3] ? m[3].replace(' ', '') : '';
    if (suf) { if (h < 1 || h > 12) return null; h = (h === 12 ? 0 : h) + (suf === 'pm' ? 12 : 0); }
    if (h > 23 || mi > 59) return null;
    return (h < 10 ? '0' : '') + h + ':' + (mi < 10 ? '0' : '') + mi;
  }
  function fmtHora(hhmm, f12) {
    if (!hhmm || !f12) return hhmm;
    var h = +hhmm.slice(0, 2), m = hhmm.slice(3);
    return ((h % 12) || 12) + ':' + m + (h >= 12 ? ' pm' : ' am');
  }
  function checkHora(el) {
    var v = parseHora(el.value), f12 = (el.getAttribute('data-hora') || '') === '12H';
    if (v === null) { el.setCustomValidity(f12 ? 'Hora inválida (p. ej. 3:30 pm).' : 'Hora inválida (p. ej. 15:30).'); return; }
    el.setCustomValidity('');
    var min = el.getAttribute('data-min-hora'), ref = min && document.querySelector(min);
    var rv = ref ? parseHora(ref.value) : null;
    if (v && rv && v <= rv) el.setCustomValidity('La hora de fin debe ser mayor que la de inicio.');
    var fecha = el.getAttribute('data-fecha') && document.querySelector(el.getAttribute('data-fecha'));
    if (v && fecha && el.hasAttribute('data-no-pasada')) {
      var hoy = new Date(), iso = hoy.toISOString().slice(0, 10), ahora = (hoy.getHours() < 10 ? '0' : '') + hoy.getHours() + ':' + (hoy.getMinutes() < 10 ? '0' : '') + hoy.getMinutes();
      if (fecha.value === iso && v < ahora) el.setCustomValidity('La hora de fin no puede ser menor que la hora actual.');
    }
    if (v && document.activeElement !== el) el.value = fmtHora(v, f12);
  }
  document.addEventListener('input', function (e) { if (e.target.matches && e.target.matches('[data-hora]')) checkHora(e.target); });
  document.addEventListener('blur', function (e) { if (e.target.matches && e.target.matches('[data-hora]')) checkHora(e.target); }, true);

  /* 5. selector con búsqueda */
  /* V32: el buscador va al costado de la lista; elige la opción que mejor coincide con lo escrito (exacta, luego la que
     empieza igual, luego la que lo contiene) y la «X» del buscador limpia la elección y, en un filtro, vuelve a buscar */
  function norm(t) { return (t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim(); }
  $all('select[data-search]').forEach(function (sel) {
    var q = document.createElement('input');
    q.type = 'search'; q.placeholder = sel.getAttribute('data-search') || 'Buscar…'; q.className = 'select-search';
    q.setAttribute('aria-label', q.placeholder);
    var caja = document.createElement('div'); caja.className = 'sel-buscar';
    sel.parentNode.insertBefore(caja, sel); caja.appendChild(q); caja.appendChild(sel);
    var opts = $all('option', sel);
    function elegir() {
      var t = norm(q.value), exacta = null, empieza = null, contiene = null;
      opts.forEach(function (o) {
        var x = norm(o.text), ok = !o.value || !t || x.indexOf(t) >= 0;
        o.hidden = !ok;
        if (!o.value || !t) return;
        if (x === t && !exacta) exacta = o; else if (x.indexOf(t) === 0 && !empieza) empieza = o; else if (x.indexOf(t) >= 0 && !contiene) contiene = o;
      });
      var mejor = exacta || empieza || contiene;
      if (t && mejor) sel.value = mejor.value;
      if (!t) { var vacia = opts.filter(function (o) { return !o.value; })[0]; if (vacia) sel.value = ''; }
    }
    q.addEventListener('input', elegir);
    q.addEventListener('search', function () {  // Enter o la «X»
      elegir();
      var f = sel.form;
      if (f && (f.getAttribute('method') || 'get').toLowerCase() === 'get') { if (f.requestSubmit) f.requestSubmit(); else f.submit(); }
    });
    q.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); q.dispatchEvent(new Event('search')); } });
  });

  /* 6. validación en tiempo real del producto y el paquete */
  $all('form[data-product-info]').forEach(function (f) {
    var url = f.getAttribute('data-product-info'), out = f.querySelector('.live-check'), info = null;
    function v(n) { var el = f.querySelector('[name="' + n + '"]'); return el ? el.value : ''; }
    function set(n, val) { var el = f.querySelector('[name="' + n + '"]'); if (el && !el.value && val != null) el.value = val; }
    function check() {
      if (!out) return;
      var msgs = [], ok = [];
      var pres = parseFloat(v('presentacion_kg')), und = v('und_paquete'), ean = v('ean').trim();
      var linea = v('linea'), env = (f.getAttribute('data-envasado') || '').split(',').indexOf(linea) >= 0;
      if (info) {
        if (env && info.tipo && info.tipo !== 'PT') msgs.push('En envasado se registra producto terminado; ' + info.code + ' es ' + info.tipo + '.');
        if (env && info.presentacion_kg && pres && Math.abs(pres - info.presentacion_kg) > 1e-6) msgs.push('La presentación no corresponde: ' + info.code + ' es de ' + info.presentacion_kg + ' kg (maestro de artículos).');
        var nuevoBox = f.querySelector('[data-ean-nuevo]'), nuevo = f.querySelector('[name="ean_nuevo"]');
        var esCand = (info.candidatos || []).some(function (c) { return c.gtin === ean; });
        if (nuevoBox) nuevoBox.hidden = !(ean && info.gtins.indexOf(ean) < 0);
        if (ean) {
          if (info.gtins.indexOf(ean) >= 0) ok.push('EAN coincide con ' + info.code + '.');
          else if (nuevo && nuevo.checked) ok.push('Se añadirá el EAN ' + ean + ' a ' + info.code + ' en la tabla GS1.');
          else msgs.push((esCand ? 'El EAN ' + ean + ' está en GS1 sin código SAP' : (info.gtins.length ? 'El EAN no corresponde a ' + info.code : 'El EAN no está en la tabla GS1 ↔ SAP')) + ': marque «Añadir este EAN» si es el correcto.');
        }
      }
      if (und && (parseFloat(und) <= 0 || parseFloat(und) % 1 !== 0)) msgs.push('Las unidades por paquete deben ser un entero mayor que cero.');
      var sacos = parseFloat(v('sacos')), ps = parseFloat(v('peso_saco_kg')), saldo = parseFloat(v('saldo_mp_kg')) || 0;
      var kg = sacos && ps ? sacos * ps + saldo : parseFloat(v('peso_entrada_kg'));
      if (kg && pres) ok.push('Producción ideal: ' + Math.floor(kg / pres).toLocaleString('es-PE') + ' unidades' + (und ? ' (' + Math.floor(kg / pres / und).toLocaleString('es-PE') + ' paquetes)' : '') + ' con ' + kg.toLocaleString('es-PE') + ' kg.');
      out.innerHTML = '';
      msgs.forEach(function (m) { var p = document.createElement('div'); p.className = 'chk bad'; p.textContent = '✕ ' + m; out.appendChild(p); });
      ok.forEach(function (m) { var p = document.createElement('div'); p.className = 'chk good'; p.textContent = '✓ ' + m; out.appendChild(p); });
      var prod = f.querySelector('[name="product_code"]');
      if (prod) prod.setCustomValidity(msgs.length ? msgs[0] : '');
    }
    function load() {
      var code = (v('product_code') || '').split(' ')[0];
      if (!code) { info = null; check(); return; }
      fetch(url + '?code=' + encodeURIComponent(code), { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { info = j && j.code ? j : null; if (info && env()) set('presentacion_kg', info.presentacion_kg); v101(); v76(); check(); }).catch(function () {});
    }
    function env() { return (f.getAttribute('data-envasado') || '').split(',').indexOf(v('linea')) >= 0; }
    /* V101: los EAN del producto según la tabla GS1 (y los de GS1 aún sin código SAP que parecen de este producto) */
    function v101() {
      var inp = f.querySelector('[name="ean"]'); if (!inp || !info || !info.gtins_det) return;
      var dl = document.getElementById('eans-' + (f.id || 'f')) || document.createElement('datalist');
      dl.id = 'eans-' + (f.id || 'f'); if (!dl.parentNode) f.appendChild(dl);
      dl.innerHTML = '';
      info.gtins_det.concat(info.candidatos || []).forEach(function (x) { var o = document.createElement('option'); o.value = x.gtin; o.textContent = x.descripcion; dl.appendChild(o); });
      inp.setAttribute('list', dl.id);
      if (!inp.value && info.gtins_det.length === 1) inp.value = info.gtins_det[0].gtin;
    }
    /* V76: el EAN solo para PT; tipo del producto; MP o granel sugerido según la receta */
    function v76() {
      var pt = !info || info.usa_ean !== false;
      $all('[data-solo-pt]', f).forEach(function (x) { x.hidden = !pt; var i = x.querySelector('input'); if (i && !pt) i.value = ''; });
      $all('[data-tipo-producto]', f).forEach(function (x) { x.textContent = info ? (info.descripcion + ' · tipo ' + (info.tipo || '—')) : ''; });
      $all('[data-insumos]', f).forEach(function (x) {
        x.innerHTML = '';
        if (!info || !info.insumos || !info.insumos.length) { if (info) x.textContent = 'Sin lista de materiales: indique la MP o el granel.'; return; }
        x.appendChild(document.createTextNode('Según la receta: '));
        info.insumos.forEach(function (m) {
          var b = document.createElement('button'); b.type = 'button'; b.className = 'chip';
          b.textContent = m.code + ' · ' + m.descripcion + ' (' + m.cantidad + ' ' + (m.um || 'kg') + ' por unidad)';
          b.addEventListener('click', function () { var el = f.querySelector('[name="mp_codigo"]'); if (el) { el.value = m.code + ' · ' + m.descripcion; } });
          x.appendChild(b);
        });
        var mp = f.querySelector('[name="mp_codigo"]');
        if (mp && !mp.value && info.insumos.length === 1) mp.value = info.insumos[0].code + ' · ' + info.insumos[0].descripcion;
      });
    }
    f.addEventListener('change', function (e) { if (e.target.name === 'product_code' || e.target.name === 'linea') load(); else check(); });
    f.addEventListener('input', function (e) { if (e.target.name !== 'product_code') check(); });
    load();
  });

  /* cálculo en vivo al finalizar el parte: unidades, rendimiento y desmedro */
  $all('form[data-live-yield]').forEach(function (f) {
    var d = JSON.parse(f.getAttribute('data-live-yield')), out = f.querySelector('.live-check');
    function num(n) { return $all('[name="' + n + '"]', f).reduce(function (a, el) { return a + (parseFloat(el.value) || 0); }, 0); }
    function calc() {
      var entrada = d.entrada || 0, salida, msgs = [];
      if (d.tipo === 'ENVASADO') {
        var paq = num('pallet_cantidad'), sueltas = num('unidades_sueltas'), und = paq ? paq * (d.und || 1) + sueltas : num('unidades');
        if (d.und && sueltas >= d.und) msgs.push('Las unidades sueltas completan un paquete: regístrelo en el pallet.');
        salida = und * (d.pres || 0);
        msgs.unshift(und.toLocaleString('es-PE') + ' unidades');
      } else { salida = num('granel_kg') || num('pallet_cantidad'); }
      var rend = entrada ? 100 * salida / entrada : 0, desm = d.tipo === 'ENVASADO' ? 100 - rend : (entrada ? 100 * num('desmedro_kg') / entrada : 0);
      var txt = 'Rendimiento ' + rend.toFixed(1) + ' % · desmedro ' + Math.max(desm, 0).toFixed(1) + ' %';
      var bad = (d.min != null && rend < d.min) || (d.max != null && rend > d.max);
      out.innerHTML = '<div class="chk ' + (bad ? 'bad' : 'good') + '">' + (bad ? '✕ ' : '✓ ') + txt +
        (bad ? ' — fuera del rango ' + (d.min != null ? d.min : '…') + '–' + (d.max != null ? d.max : '…') + ' % (la liquidación se bloqueará)' : '') + '</div>' +
        msgs.map(function (m) { return '<div class="chk">' + m + '</div>'; }).join('');
    }
    f.addEventListener('input', calc); calc();
  });

  /* 8. firma en pantalla: <canvas data-signature="campo_oculto"> */
  $all('canvas[data-signature]').forEach(function (cv) {
    var form = cv.closest('form'), hid = form && form.querySelector('[name="' + cv.getAttribute('data-signature') + '"]');
    var ctx = cv.getContext('2d'), drawing = false, drawn = false;
    function size() { var r = cv.getBoundingClientRect(); if (r.width) { cv.width = r.width; cv.height = r.height; ctx.lineWidth = 2.2; ctx.lineCap = 'round'; ctx.strokeStyle = '#13201a'; } }
    function pt(e) { var r = cv.getBoundingClientRect(), t = e.touches ? e.touches[0] : e; return [t.clientX - r.left, t.clientY - r.top]; }
    function down(e) { if (!cv.width) size(); drawing = true; var p = pt(e); ctx.beginPath(); ctx.moveTo(p[0], p[1]); e.preventDefault(); }
    function move(e) { if (!drawing) return; var p = pt(e); ctx.lineTo(p[0], p[1]); ctx.stroke(); drawn = true; e.preventDefault(); }
    function up() { if (drawing && drawn && hid) { hid.value = cv.toDataURL('image/png'); hid.setCustomValidity(''); } drawing = false; }
    cv.addEventListener('mousedown', down); cv.addEventListener('mousemove', move); window.addEventListener('mouseup', up);
    cv.addEventListener('touchstart', down, { passive: false }); cv.addEventListener('touchmove', move, { passive: false }); cv.addEventListener('touchend', up);
    var clr = form && form.querySelector('[data-clear-signature]');
    if (clr) clr.addEventListener('click', function (e) { e.preventDefault(); ctx.clearRect(0, 0, cv.width, cv.height); drawn = false; if (hid) hid.value = ''; });
    var dlg = cv.closest('dialog');
    if (form) form.addEventListener('submit', function (e) {
      if (hid && !hid.value) { e.preventDefault(); alert('Falta la firma de quien recibe.'); }
    });
    new MutationObserver(function () { if (cv.offsetWidth && cv.width !== cv.offsetWidth) size(); }).observe(dlg || document.body, { attributes: true, subtree: true, attributeFilter: ['open', 'hidden'] });
  });

  /* 9. «Volver»: pila de pantallas visitadas en la pestaña (sin repetir la misma al guardar un formulario) */
  (function () {
    var KEY = 'cp-nav', here = location.pathname + location.search, pila = [];
    try { pila = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) { pila = []; }
    var back = document.querySelector('[data-back]');
    if (pila.length && pila[pila.length - 1] === here) { /* recarga o guardado en la misma pantalla */ }
    else if (pila.length > 1 && pila[pila.length - 2] === here && sessionStorage.getItem('cp-nav-back') === '1') { pila.pop(); }
    else { pila.push(here); }
    try { sessionStorage.removeItem('cp-nav-back'); sessionStorage.setItem(KEY, JSON.stringify(pila.slice(-30))); } catch (e) {}
    if (!back || pila.length < 2 || location.pathname === '/' ) return;
    var prev = pila[pila.length - 2];
    back.href = prev; back.hidden = false;
    back.addEventListener('click', function (e) {
      e.preventDefault();
      try { sessionStorage.setItem('cp-nav-back', '1'); } catch (err) {}
      location.href = prev;
    });
  })();

  /* 10. visor de documentos: la OC, guías, facturas y fotos se abren en una ventana con retorno, sin salir de la pantalla */
  (function () {
    var dlg = null;
    function viewer() {
      if (dlg) return dlg;
      dlg = document.createElement('dialog'); dlg.className = 'modal viewer';
      dlg.innerHTML = '<div class="dlg-head"><h3 class="v-title">Documento</h3><a class="btn sec small v-open" target="_blank" rel="noopener">Abrir en otra pestaña</a>' +
        '<button type="button" class="ibtn v-close" aria-label="Cerrar">✕</button></div><div class="v-body"></div>';
      document.body.appendChild(dlg);
      dlg.querySelector('.v-close').addEventListener('click', function () { dlg.close(); });
      dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
      dlg.addEventListener('close', function () { dlg.querySelector('.v-body').innerHTML = ''; });
      return dlg;
    }
    /* V152: «cuando suben varias fotos el sistema solo muestra una, cuando debe mostrar todas»: el visor pasa por todas
       las fotos del mismo grupo (‹ ›, flechas del teclado o deslizar) y dice cuál es de cuántas. */
    var IMG = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'heic', 'heif'];
    function extDe(u) { return (u.split('?')[0].split('.').pop() || '').toLowerCase(); }
    function grupoDe(a) {
      var c = a.closest('.galeria, .ev-list, .lq-fotos, .v133-fotos, .mr-fotos, td, li, figure, .card, section') || a.parentNode;
      var xs = Array.prototype.filter.call(c.querySelectorAll('a[href*="/evidencias/"]'), function (x) {
        return IMG.indexOf(extDe(x.getAttribute('href'))) >= 0;
      });
      var vistos = {}, out = [];
      xs.forEach(function (x) { var h = x.getAttribute('href'); if (!vistos[h]) { vistos[h] = 1; out.push(x); } });
      return out;
    }
    document.addEventListener('click', function (e) {
      var a = e.target.closest('a[href*="/evidencias/"]');
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey || a.hasAttribute('download')) return;
      e.preventDefault();
      var d = viewer(), url = a.getAttribute('href'), ext = extDe(url);
      var grupo = IMG.indexOf(ext) >= 0 ? grupoDe(a) : [], pos = Math.max(0, grupo.indexOf(a));
      if (grupo.length > 1 && pos < 0) pos = 0;
      d.querySelector('.v-title').textContent = (a.textContent || 'Documento').trim() || 'Documento';
      d.querySelector('.v-open').href = url;
      var body = d.querySelector('.v-body');
      if (IMG.indexOf(ext) >= 0) {  // V145: HEIC llega como JPEG
        var mostrar = function (k) {
          pos = (k + grupo.length) % (grupo.length || 1);
          var u = grupo.length ? grupo[pos].getAttribute('href') : url;
          body.innerHTML = '';
          var img = document.createElement('img'); img.src = u; img.alt = d.querySelector('.v-title').textContent;
          img.onerror = function () { body.insertAdjacentHTML('beforeend', '<p class="small">Esta foto está en un formato que el navegador no muestra (HEIC de iPhone). Use «Abrir en otra pestaña» para descargarla.</p>'); };
          body.appendChild(img);
          d.querySelector('.v-open').href = u;
          if (grupo.length > 1) {
            body.insertAdjacentHTML('beforeend', '<div class="v-nav"><button type="button" class="ibtn v-prev" aria-label="Foto anterior">‹</button>' +
              '<span class="v-cuenta">' + (pos + 1) + ' de ' + grupo.length + '</span><button type="button" class="ibtn v-next" aria-label="Foto siguiente">›</button></div>');
            body.querySelector('.v-prev').onclick = function () { mostrar(pos - 1); };
            body.querySelector('.v-next').onclick = function () { mostrar(pos + 1); };
          }
        };
        d.onkeydown = function (ev) {
          if (grupo.length < 2) return;
          if (ev.key === 'ArrowLeft') { ev.preventDefault(); mostrar(pos - 1); }
          if (ev.key === 'ArrowRight') { ev.preventDefault(); mostrar(pos + 1); }
        };
        var x0 = null;
        body.ontouchstart = function (ev) { x0 = ev.touches[0].clientX; };
        body.ontouchend = function (ev) {
          if (x0 === null || grupo.length < 2) return;
          var dx = ev.changedTouches[0].clientX - x0; x0 = null;
          if (Math.abs(dx) > 40) mostrar(pos + (dx < 0 ? 1 : -1));
        };
        mostrar(pos);
      } else if (ext === 'pdf') {
        var f = document.createElement('iframe'); f.src = url; f.title = 'Documento'; body.appendChild(f);
      } else {
        body.innerHTML = '<p class="small">Este tipo de archivo no se puede mostrar aquí. Use «Abrir en otra pestaña» para descargarlo.</p>';
      }
      d.showModal();
    });
  })();

  /* 11. borrador de la pantalla: si sale a otra pestaña (p. ej. la ficha del cliente) y vuelve, lo escrito sigue ahí */
  $all('form[data-borrador]').forEach(function (f) {
    var key = 'cp-borrador:' + location.pathname + ':' + (f.id || 'f');
    function campos() { return $all('input,select,textarea', f).filter(function (el) {
      var t = (el.type || '').toLowerCase(); return el.name && el.name !== '_csrf' && ['file', 'password', 'hidden', 'submit', 'button'].indexOf(t) < 0; }); }
    try {
      var raw = sessionStorage.getItem(key);
      if (raw && !document.querySelector('.flash.error')) {
        var st = JSON.parse(raw), cnt = {};
        var add = f.querySelector('[data-addrow]'), guard = 0;
        var falta = function () { return Object.keys(st).some(function (n) { return f.querySelectorAll('[name="' + n + '"]').length && f.querySelectorAll('[name="' + n + '"]').length < st[n].length; }); };
        while (add && falta() && guard++ < 100) add.click();
        campos().forEach(function (el) {
          var i = cnt[el.name] = (cnt[el.name] || 0); cnt[el.name]++;
          var v = (st[el.name] || [])[i]; if (v === undefined) return;
          if (el.type === 'checkbox' || el.type === 'radio') el.checked = v === true || v === el.value; else el.value = v;
        });
        var aviso = document.createElement('div'); aviso.className = 'flash info noprint';
        aviso.innerHTML = '<span>Recuperamos lo que estaba escribiendo. </span>';
        var b = document.createElement('button'); b.type = 'button'; b.className = 'small sec'; b.textContent = 'Empezar de nuevo';
        b.addEventListener('click', function () { try { sessionStorage.removeItem(key); } catch (e) {} location.reload(); });
        aviso.appendChild(b); f.parentNode.insertBefore(aviso, f);
      }
    } catch (e) {}
    var tm = null;
    function guardar() {
      var st = {};
      campos().forEach(function (el) { (st[el.name] = st[el.name] || []).push(el.type === 'checkbox' || el.type === 'radio' ? (el.checked ? el.value : false) : el.value); });
      try { sessionStorage.setItem(key, JSON.stringify(st)); } catch (e) {}
    }
    f.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(guardar, 400); });
    f.addEventListener('change', guardar);
    f.addEventListener('submit', function () { try { sessionStorage.removeItem(key); } catch (e) {} });
  });

  /* 12. filas dinámicas «+»: <button type="button" data-addrow="#tbody"> clona la última fila vacía;
     [data-delrow] dentro de la fila la quita (siempre queda una). */
  document.addEventListener('click', function (e) {
    var add = e.target.closest('[data-addrow]');
    if (add) {
      var box = document.querySelector(add.getAttribute('data-addrow')); if (!box) return;
      var filas = box.querySelectorAll(':scope > .dynrow'), ult = filas[filas.length - 1]; if (!ult) return;
      var max = parseInt(add.getAttribute('data-max'), 10) || 60; if (filas.length >= max) return;
      var n = ult.cloneNode(true);
      $all('input,select,textarea', n).forEach(function (el) {
        if (el.type === 'checkbox' || el.type === 'radio') el.checked = false;
        else if (el.tagName === 'SELECT') el.selectedIndex = 0; else if (el.type !== 'hidden' || el.hasAttribute('data-clear')) el.value = '';
        el.removeAttribute('required'); el.classList.remove('falta'); delete el.dataset.touched;
      });
      ult.parentNode.insertBefore(n, ult.nextSibling);
      var foco = n.querySelector('input:not([type=hidden]),select'); if (foco) foco.focus();
      box.dispatchEvent(new Event('change', { bubbles: true }));
      return;
    }
    var del = e.target.closest('[data-delrow]');
    if (del) {
      var fila = del.closest('.dynrow'), cont = fila && fila.parentNode;
      if (!fila || cont.querySelectorAll(':scope > .dynrow').length <= 1) return;
      fila.remove(); cont.dispatchEvent(new Event('change', { bubbles: true }));
    }
  });

  /* V67 (marcha blanca montacarguista): si falta un dato obligatorio, se dice CUÁL (p. ej. «Foto de validación en el
     destino») en un aviso visible, se resalta el campo y se lleva la pantalla hasta él. Antes solo salía «complete este
     campo» y no se entendía qué faltaba. */
  var avisoT = null;
  function nombreCampo(el) {
    var lab = el.id && document.querySelector('label[for="' + el.id + '"]');
    if (!lab) {
      var c = el.closest('label') || (el.parentElement && el.parentElement.querySelector('label'));
      var p = el.previousElementSibling;
      while (!c && p) { if (p.tagName === 'LABEL') c = p; p = p.previousElementSibling; }
      lab = c;
    }
    var t = (lab && lab.textContent) || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.name || 'un dato';
    return t.replace(/\s+/g, ' ').trim();
  }
  document.addEventListener('invalid', function (e) {
    var el = e.target; if (!el || !el.form) return;
    el.classList.add('falta');
    if (avisoT) return;  // un solo aviso por envío: el primer campo que falta
    var txt = (el.type === 'file' ? 'Falta adjuntar: ' : 'Falta completar: ') + nombreCampo(el) + '.';
    var box = document.getElementById('aviso-falta');
    if (!box) { box = document.createElement('div'); box.id = 'aviso-falta'; box.setAttribute('role', 'alert');
      box.style.cssText = 'position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:9999;max-width:92vw;background:#b42318;color:#fff;padding:10px 16px;border-radius:10px;box-shadow:0 4px 16px rgba(0,0,0,.25);font-weight:600';
      document.body.appendChild(box); }
    box.textContent = txt; box.hidden = false;
    try { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (x) {}
    avisoT = setTimeout(function () { avisoT = null; }, 400);
    setTimeout(function () { box.hidden = true; }, 6000);
  }, true);
  document.addEventListener('input', function (e) { if (e.target.classList) e.target.classList.remove('falta'); }, true);
  document.addEventListener('change', function (e) { if (e.target.classList) e.target.classList.remove('falta'); }, true);

  /* V70. listas de selección múltiple cómodas en el celular: cada <select multiple> se muestra como casillas grandes
     (con buscador si son muchas). El <select> sigue enviando lo mismo; las casillas solo lo marcan. */
  function casillas(sel) {
    if (sel.hasAttribute('data-plain') || sel.dataset.casillas) return;
    sel.dataset.casillas = '1';
    var box = document.createElement('div'); box.className = 'multi';
    var opts = Array.prototype.slice.call(sel.options);
    if (opts.length > 6) {
      var q = document.createElement('input'); q.type = 'search'; q.placeholder = 'Buscar…';
      q.setAttribute('aria-label', 'Buscar en la lista'); box.appendChild(q);
      q.addEventListener('input', function () {
        var t = q.value.trim().toLowerCase();
        $all('label', box).forEach(function (l) { l.hidden = t && l.textContent.toLowerCase().indexOf(t) < 0; });
      });
    }
    var lista = document.createElement('div'); lista.className = 'multi-lista'; box.appendChild(lista);
    opts.forEach(function (o) {
      var l = document.createElement('label'), c = document.createElement('input');
      c.type = 'checkbox'; c.checked = o.selected; c.disabled = o.disabled;
      c.addEventListener('change', function () { o.selected = c.checked; sel.dispatchEvent(new Event('change', { bubbles: true })); });
      l.appendChild(c); l.appendChild(document.createTextNode(' ' + o.textContent)); lista.appendChild(l);
    });
    sel.hidden = true; sel.style.display = 'none';
    sel.parentNode.insertBefore(box, sel.nextSibling);
  }
  $all('select[multiple]').forEach(casillas);
  document.addEventListener('toggle', function () { $all('select[multiple]').forEach(casillas); }, true);

  /* 7. recarga periódica */
  $all('[data-refresh]').forEach(function (el) {
    var s = parseInt(el.getAttribute('data-refresh'), 10) || 60;
    setInterval(function () {
      if (document.hidden || document.querySelector('dialog[open]') || el.querySelector('iframe:not([hidden]), details[open]')) return;
      /* V293: «toman su primera foto y luego se elimina solita»: la recarga reemplazaba el formulario y borraba la foto
         ya tomada. No se recarga mientras haya algo escrito o una foto elegida, ni con el cursor dentro. */
      if (el.contains(document.activeElement) && document.activeElement !== el && document.activeElement.matches('input, textarea, select')) return;
      if ([].some.call(el.querySelectorAll('input, textarea, select'), function (i) {
        if (i.type === 'file') return i.files && i.files.length > 0;
        if (i.type === 'hidden' || i.type === 'submit' || i.type === 'button') return false;
        if (i.type === 'checkbox' || i.type === 'radio') return i.checked !== i.defaultChecked;
        if (i.tagName === 'SELECT') return [].some.call(i.options, function (o) { return o.selected !== o.defaultSelected; });
        return i.value !== i.defaultValue; })) return;
      fetch(location.href, { credentials: 'same-origin' }).then(function (r) { return r.text(); }).then(function (h) {
        var doc = new DOMParser().parseFromString(h, 'text/html'), nuevo = doc.getElementById(el.id);
        if (nuevo) el.innerHTML = nuevo.innerHTML;
      }).catch(function () {});
    }, s * 1000);
  });
})();
