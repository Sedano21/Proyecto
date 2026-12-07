/* V142 (07-dic-2026): «en Calidad sigue sin dejarle que coloque guion; en general para todo lo que Calidad registre que
   le permita colocar guiones». Los campos numéricos de Calidad (data-guion) aceptan un número o «-» (no aplica). Como
   algunos teclados numéricos del celular no traen el guion, al lado de cada campo hay un botón «–» que lo escribe. */
(function () {
  'use strict';
  function preparar(inp) {
    if (inp.dataset.guionListo) return;
    inp.dataset.guionListo = '1';
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'ibtn guion-btn';
    b.textContent = '–';
    b.title = 'No aplica: escribir «-»';
    b.setAttribute('aria-label', 'No aplica (escribir guion)');
    b.addEventListener('click', function () {
      inp.value = inp.value.trim() === '-' ? '' : '-';
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      inp.dispatchEvent(new Event('change', { bubbles: true }));
      inp.focus();
    });
    var w = document.createElement('span');
    w.className = 'guion-campo';
    inp.parentNode.insertBefore(w, inp);
    w.appendChild(inp);
    w.appendChild(b);
  }
  function todo(root) { (root || document).querySelectorAll('input[data-guion]').forEach(preparar); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { todo(); });
  else todo();
  // filas que se agregan después (p. ej. «Agregar muestra» o «Agregar fecha»)
  new MutationObserver(function (ms) {
    ms.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) todo(n); }); });
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
