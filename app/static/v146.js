/* V146 (07-dic-2026): «todo lo que son reportes e informes que permita descarga en Excel y PDF». Junto a cada
   descarga en Excel se agrega la de PDF (mismo enlace con ?pdf=1) y junto a cada informe en PDF la de Excel (?xls=1),
   si la pantalla no la tiene ya. Los documentos (guía, factura, cotización…) llevan data-solo y no se tocan. */
(function () {
  'use strict';
  var MARCA = /([?&](formato|salida)=(xlsx|cuadro_xlsx|pdf)\b)|([?&]excel=1\b)|(\/(excel|pdf)(\?|$))/i;
  function tipo(a) {
    var h = a.getAttribute('href') || '';
    if (/[?&](formato|salida)=pdf\b|\/pdf(\?|$)/i.test(h)) return 'pdf';
    return 'xlsx';
  }
  function conParam(h, k) { return h + (h.indexOf('?') >= 0 ? '&' : '?') + k + '=1'; }
  function sinPdf(h) {
    return h.replace(/([?&])(formato|salida)=pdf\b&?/i, '$1').replace(/[?&]$/, '').replace(/\/pdf(\?|$)/i, '$1');
  }
  function cambiarTexto(n, de, a) {
    n.childNodes.forEach(function (c) {
      if (c.nodeType === 3) c.nodeValue = c.nodeValue.replace(de, a);
      else if (c.nodeType === 1 && c.tagName !== 'svg' && c.tagName !== 'SVG') cambiarTexto(c, de, a);
    });
  }
  function yaTiene(cont, t) {
    return Array.prototype.some.call(cont.querySelectorAll('a[href]'), function (x) {
      var h = x.getAttribute('href') || '', tx = (x.textContent || '') + ' ' + (x.title || '') + ' ' + (x.getAttribute('aria-label') || '');
      return t === 'pdf' ? (/pdf=1|formato=pdf|salida=pdf|\/pdf(\?|$)/i.test(h) || /\bPDF\b/.test(tx))
                         : (/xls=1|formato=xlsx|salida=(cuadro_)?xlsx|excel=1|\/excel(\?|$)/i.test(h) || /excel/i.test(tx));
    });
  }
  function preparar(a) {
    if (a.dataset.par || a.hasAttribute('data-solo') || a.closest('[data-solo]')) return;
    var h = a.getAttribute('href') || '';
    if (!MARCA.test(h) || /^javascript:/i.test(h)) return;
    a.dataset.par = '1';
    var t = tipo(a), otro = t === 'pdf' ? 'xlsx' : 'pdf', cont = a.parentNode;
    if (!cont || yaTiene(cont, otro)) return;
    var n = a.cloneNode(true);
    n.dataset.par = '1';
    n.setAttribute('href', otro === 'pdf' ? conParam(h, 'pdf') : conParam(sinPdf(h), 'xls'));
    var de = otro === 'pdf' ? /excel/ig : /\bPDF\b/g, por = otro === 'pdf' ? 'PDF' : 'Excel';
    cambiarTexto(n, de, por);
    ['title', 'aria-label'].forEach(function (k) { var v = n.getAttribute(k); if (v) n.setAttribute(k, v.replace(de, por)); });
    if (!/\b(PDF|Excel)\b/i.test(n.textContent + (n.getAttribute('title') || ''))) n.setAttribute('title', 'Descargar en ' + por);
    n.classList.add('v146-par');
    a.parentNode.insertBefore(n, a.nextSibling);
  }
  function todo() { document.querySelectorAll('main a[href]').forEach(preparar); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', todo); else todo();
})();
