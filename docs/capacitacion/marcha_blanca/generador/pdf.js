const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + process.cwd() + '/site/index.html', { waitUntil: 'load' });
  await p.evaluate(async () => { document.querySelectorAll('details').forEach(d => d.open = true);
    document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager');
    await Promise.all([...document.images].map(i => i.complete ? 1 : new Promise(r => { i.onload = i.onerror = r; }))); });
  await p.emulateMedia({ media: 'print', colorScheme: 'light' });
  await p.pdf({ path: process.argv[2], format: 'A4', printBackground: true, displayHeaderFooter: true, headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:7.5pt;color:#7b8794;width:100%;padding:0 14mm;display:flex;justify-content:space-between"><span>Corporación Productiva · Guía de monitoreo de la marcha blanca · Almacén, Producción y Calidad</span><span>Página <span class="pageNumber"></span> de <span class="totalPages"></span></span></div>',
    margin: { top: '12mm', bottom: '15mm', left: '12mm', right: '12mm' } });
  await b.close(); })();
