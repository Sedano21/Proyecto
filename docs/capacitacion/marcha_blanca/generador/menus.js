const { chromium } = require('playwright');
const ROLES = ['jefe.logistica','coord.logistica','coord.almacen','coord.almacen.mp','superv.almacen','lider.almacen','asist.almacen','aux.almacen','montacarguista','jefe.produccion','asist.produccion','jefe.calidad','superv.calidad','asist.calidad','jefe.operaciones'];
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const u of ROLES) {
    const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
    await p.goto('http://127.0.0.1:5088/login');
    await p.fill('[name=username]', u); await p.fill('[name=password]', 'Demo2026!');
    await Promise.all([p.waitForNavigation(), p.click('form button')]);
    out[u] = { url: p.url(), rol: await p.evaluate(() => (document.querySelector('.usermenu small')||{}).textContent),
      menu: await p.evaluate(() => [...document.querySelectorAll('.nav-scroll .grp')].map(g => ({ g: g.dataset.grupo, h: (g.querySelector('h4 .grp-t, h4')||{}).textContent || '', items: [...g.querySelectorAll(':scope > a')].map(a => [a.querySelector('.lbl').textContent.trim(), a.getAttribute('href')]) }))) };
    await p.close();
  }
  require('fs').writeFileSync(process.argv[2], JSON.stringify(out, null, 1)); await b.close();
})();
