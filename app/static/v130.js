/* V130 (04-dic-2026): «cuando escribe no figura las opciones que puedan corresponder al producto, como sí se hace en los
   demás módulos… en cada búsqueda debe figurar el listado de productos que se puedan asociar».
   Todo campo de texto con lista de sugerencias (<input list="…"> + <datalist>) muestra debajo su propio listado, también
   en celular (la lista nativa del navegador casi no se ve en Android): busca por código o descripción, con varias
   palabras en cualquier orden y sin importar tildes; al enfocar el campo ya muestra las primeras opciones.
   Se toca una opción (o Enter) y queda escrita; Esc o tocar fuera la cierra. */
(function () {
  'use strict';
  var MAX = 60, pop = null, actual = null, sel = -1, items = [], eligiendo = false;

  function norm(t) {
    return String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  }

  var cache = {}, pendiente = null;

  function remotas(inp) {  // data-sug="productos": se consulta al servidor mientras se escribe
    var q = inp.value.trim(), key = q.toLowerCase();
    if (cache[key]) return cache[key];
    clearTimeout(pendiente);
    pendiente = setTimeout(function () {
      fetch('/api/productos/sugerencias?q=' + encodeURIComponent(q), { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : []; })
        .then(function (xs) {
          cache[key] = xs.map(function (x) { return { v: x.v, l: x.l, k: norm(x.v + ' ' + x.l) }; });
          if (document.activeElement === inp) mostrar(inp);
        }).catch(function () {});
    }, 180);
    return null;
  }

  // V266: opciones fijas antes de los productos (p. ej. «PRODUCTOS VARIOS» en el informe de estibas): data-sug-extra="A|B"
  function extras(inp) {
    var xs = (inp.getAttribute('data-sug-extra') || '').split('|').filter(Boolean), q = norm(inp.value.trim());
    return xs.filter(function (v) { return !q || q.split(/\s+/).every(function (w) { return norm(v).indexOf(w) >= 0; }); })
      .map(function (v) { return { v: v, l: 'opción general', k: norm(v) }; });
  }

  function opciones(inp) {
    if (inp.getAttribute('data-sug') === 'productos') { var r = remotas(inp); return r === null ? (extras(inp).length ? extras(inp) : null) : extras(inp).concat(r); }
    var id = inp.getAttribute('data-sug-list') || inp.getAttribute('list');
    var dl = id && document.getElementById(id);
    if (!dl) return [];
    return Array.prototype.map.call(dl.querySelectorAll('option'), function (o) {
      var v = o.value || o.textContent || '', l = (o.label && o.label !== v) ? o.label : (o.textContent || '');
      l = l.trim() === v.trim() ? '' : l.trim();
      return { v: v, l: l, k: norm(v + ' ' + l) };
    });
  }

  function cerrar() {
    if (pop) pop.remove();
    pop = null; actual = null; sel = -1; items = [];
  }

  function marcar(i) {
    if (!pop) return;
    var hs = pop.querySelectorAll('.sug-op');
    hs.forEach(function (h, j) { h.classList.toggle('on', j === i); });
    sel = i;
    if (hs[i]) hs[i].scrollIntoView({ block: 'nearest' });
  }

  function elegir(i) {
    var x = items[i];
    if (!x || !actual) return;
    var inp = actual;
    inp.value = x.v;
    cerrar();
    eligiendo = true;  // el «input» que avisa del cambio no vuelve a abrir el listado
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    eligiendo = false;
  }

  function mostrar(inp) {
    var ops = opciones(inp);
    if (ops === null) return;  // esperando al servidor
    if (!ops.length && inp.getAttribute('data-sug') !== 'productos') { cerrar(); return; }
    if (!pop || actual !== inp) {  // primero el listado (cerrar() vacía las opciones anteriores)
      cerrar();
      pop = document.createElement('div');
      pop.className = 'sug-pop';
      pop.setAttribute('role', 'listbox');
      (inp.closest('dialog') || document.body).appendChild(pop);
      actual = inp;
    }
    var pal = norm(inp.value).split(/\s+/).filter(Boolean);
    items = ops.filter(function (o) { return pal.every(function (p) { return o.k.indexOf(p) >= 0; }); });
    var total = items.length;
    items = items.slice(0, MAX);
    pop.innerHTML = '';
    if (!items.length) {
      var n = document.createElement('div');
      n.className = 'sug-vacio';
      n.textContent = 'Sin coincidencias: pruebe con otra palabra del código o la descripción.';
      pop.appendChild(n);
    }
    items.forEach(function (x, i) {
      var d = document.createElement('div');
      d.className = 'sug-op';
      d.setAttribute('role', 'option');
      var b = document.createElement('b');
      b.textContent = x.v;
      d.appendChild(b);
      if (x.l) {
        var s = document.createElement('span');
        s.textContent = x.l;
        d.appendChild(s);
      }
      d.addEventListener('pointerdown', function (e) { e.preventDefault(); elegir(i); });
      pop.appendChild(d);
    });
    if (total > items.length) {
      var m = document.createElement('div');
      m.className = 'sug-mas';
      m.textContent = (total - items.length) + ' más: siga escribiendo para acotar.';
      pop.appendChild(m);
    }
    ubicar();
    sel = -1;
  }

  function ubicar() {
    if (!pop || !actual) return;
    var r = actual.getBoundingClientRect(), enDlg = pop.parentNode !== document.body;
    var base = enDlg ? pop.parentNode.getBoundingClientRect() : { left: -window.scrollX, top: -window.scrollY };
    var ancho = Math.min(Math.max(r.width, 260), window.innerWidth - 16);
    var izq = Math.min(Math.max(r.left, 8), window.innerWidth - ancho - 8);
    pop.style.width = ancho + 'px';
    pop.style.left = (izq - base.left) + 'px';
    pop.style.top = (r.bottom + 2 - base.top + (enDlg ? pop.parentNode.scrollTop : 0)) + 'px';
  }

  function preparar(inp) {
    if (!inp.getAttribute('list')) return;  // V135: si la pantalla le asigna otra lista, se toma la nueva
    // sin la lista nativa (no se ve bien en celular ni se duplica con la nuestra)
    inp.setAttribute('data-sug-list', inp.getAttribute('list'));
    inp.removeAttribute('list');
    inp.removeAttribute('data-list');  // V137: el buscador anterior (v76) no abre otra lista sobre este campo
    inp.setAttribute('autocomplete', 'off');
  }

  function prepararTodo(root) {
    (root || document).querySelectorAll('input[list]').forEach(preparar);
  }

  document.addEventListener('focusin', function (e) {
    var inp = e.target;
    if (!(inp instanceof HTMLInputElement)) return;
    if (inp.getAttribute('list')) preparar(inp);
    if (inp.getAttribute('data-sug-list') || inp.getAttribute('data-sug')) mostrar(inp);
  }, true);  // V137: en captura, antes que el buscador anterior, para tomar la lista que la pantalla acaba de asignar
  document.addEventListener('input', function (e) {
    var inp = e.target;
    if (inp instanceof HTMLInputElement && inp.getAttribute('list')) preparar(inp);  // V137
    if (!eligiendo && inp instanceof HTMLInputElement && (inp.getAttribute('data-sug-list') || inp.getAttribute('data-sug')) && inp === document.activeElement) mostrar(inp);
  });
  document.addEventListener('keydown', function (e) {
    if (!pop || e.target !== actual) return;
    var n = pop.querySelectorAll('.sug-op').length;
    if (e.key === 'ArrowDown') { e.preventDefault(); marcar(Math.min(sel + 1, n - 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); marcar(Math.max(sel - 1, 0)); }
    else if (e.key === 'Enter' && sel >= 0) { e.preventDefault(); elegir(sel); }
    else if (e.key === 'Escape') { cerrar(); }
  });
  document.addEventListener('focusout', function (e) {
    if (e.target === actual) setTimeout(function () { if (document.activeElement !== actual) cerrar(); }, 150);
  });
  window.addEventListener('resize', ubicar);
  window.addEventListener('scroll', ubicar, true);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { prepararTodo(); });
  else prepararTodo();
})();
