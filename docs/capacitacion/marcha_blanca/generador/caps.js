const { chromium } = require('playwright');
const fs = require('fs');
const menus = JSON.parse(fs.readFileSync(process.argv[2]));
const OUT = process.argv[3];
// rol que captura cada grupo (el que más usa esa pantalla)
const DUENO = { 'Almacén': 'coord.almacen', 'Producción': 'jefe.produccion', 'Calidad': 'jefe.calidad', 'Panel': 'jefe.logistica' };
const ORDEN = ['coord.almacen','jefe.produccion','jefe.calidad','jefe.logistica','superv.almacen','lider.almacen','asist.almacen','aux.almacen','montacarguista','asist.produccion','superv.calidad','asist.calidad','coord.logistica','coord.almacen.mp','jefe.operaciones'];
const plan = {}; // usuario -> [{href, id}]
const vistos = {};
const slug = h => h.replace(/^\//,'').replace(/[^a-z0-9]+/gi,'_').replace(/_+$/,'') || 'inicio';
for (const u of Object.keys(menus)) (plan[u] = plan[u] || []).push({ href: '/', id: 'inicio__' + u.replace(/\./g,'_') });
const quien = {};
for (const u of Object.keys(menus)) for (const g of menus[u].menu) for (const [l, h] of g.items) {
  if (h === '/') continue;
  const pref = DUENO[g.g];
  if (!quien[h] || (pref === u) || (quien[h] !== DUENO[g.g] && ORDEN.indexOf(u) < ORDEN.indexOf(quien[h]))) quien[h] = u;
}
const URLX = { '/produccion/control': '/produccion/control?periodo=MES&fecha=2026-11-30',
  '/produccion/tablero': '/produccion/tablero?desde=2026-11-10&hasta=2026-12-01',
  '/produccion/productividad': '/produccion/productividad?desde=2026-11-10&hasta=2026-12-01' };
for (const [h, u] of Object.entries(quien)) plan[u].push({ href: h, url: URLX[h] || h, id: slug(h) });
const DET = [['aux.almacen', '/almacen/picking/122', 'det_picking_tarea'], ['asist.produccion', '/produccion/parte/159', 'det_parte_en_proceso'],
  ['jefe.produccion', '/produccion/parte/156', 'det_parte_liquidado'], ['jefe.calidad', '/calidad/certificados/25', 'det_certificado']];
for (const [u, h, id] of DET) plan[u].push({ href: h, url: h, id, full: true });
(async () => {
  const b = await chromium.launch(); const meta = {};
  for (const [u, lista] of Object.entries(plan)) {
    const ctx = await b.newContext({ viewport: { width: 1366, height: 860 }, deviceScaleFactor: 1 });
    const p = await ctx.newPage();
    await p.goto('http://127.0.0.1:5088/login');
    await p.fill('[name=username]', u); await p.fill('[name=password]', 'Demo2026!');
    await Promise.all([p.waitForNavigation(), p.click('form button')]);
    for (const it of lista) {
      try {
        const r = await p.goto('http://127.0.0.1:5088' + (it.url || it.href), { waitUntil: 'networkidle', timeout: 45000 });
        await p.addStyleTag({ content: '.demo-strip,#aviso-push,.toasts{display:none!important}' });
        await p.evaluate(() => { const n = document.querySelector('.nav-scroll'); const a = n && n.querySelector('a.on'); if (a) a.scrollIntoView({ block: 'center' }); });
        await p.screenshot({ path: `${OUT}/${it.id}.jpg`, type: 'jpeg', quality: 70, fullPage: !!it.full, clip: it.full ? { x: 0, y: 0, width: 1366, height: 1500 } : undefined });
        const info = await p.evaluate(() => {
          const h1 = document.querySelector('.content h1'); const t = h1 ? h1.innerText.trim() : '';
          let intro = ''; let n = h1 ? h1.nextElementSibling : null;
          for (let i = 0; n && i < 3; i++, n = n.nextElementSibling) { if (n.matches('p,.small,.muted,.note')) { intro = n.innerText.trim(); break; } }
          const tabs = [...document.querySelectorAll('.content .tabs a, .content [role=tab]')].map(a => a.innerText.trim()).filter(Boolean).slice(0, 12);
          const botones = [...document.querySelectorAll('.content button, .content a.btn')].map(a => a.innerText.trim()).filter(x => x && x.length < 40);
          return { t, intro: intro.slice(0, 600), tabs, botones: [...new Set(botones)].slice(0, 25) };
        });
        meta[it.id] = { href: it.href, usuario: u, status: r.status(), ...info };
        console.log(r.status(), u, it.href);
      } catch (e) { console.log('FALLO', u, it.href, String(e).slice(0, 100)); }
    }
    await ctx.close();
  }
  fs.writeFileSync(OUT + '/../meta.json', JSON.stringify(meta, null, 1)); await b.close();
})();
