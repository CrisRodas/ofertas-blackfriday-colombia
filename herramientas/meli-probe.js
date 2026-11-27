const { chromium } = require('playwright-core');
const urls = [
  'https://listado.mercadolibre.com.co/ofertas-black-friday',
  'https://www.mercadolibre.com.co/ofertas',
  'https://listado.mercadolibre.com.co/televisor',
];
(async () => {
  const b = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
  const ctx = await b.newContext({ locale: 'es-CO', viewport: { width: 1400, height: 1000 }, userAgent: undefined });
  for (const u of urls) {
    const p = await ctx.newPage();
    try {
      await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 });
      await p.waitForTimeout(5000);
      const r = await p.evaluate(() => ({ title: document.title, imgs: document.images.length, cards: document.querySelectorAll('.ui-search-layout__item, .poly-card, li.ui-search-layout__item').length, text: document.body.innerText.slice(0, 200).replace(/\s+/g, ' ') }));
      console.log(u, JSON.stringify(r));
    } catch (e) { console.log(u, 'ERR', e.message.slice(0, 100)); }
    await p.close();
  }
  await b.close();
})();
