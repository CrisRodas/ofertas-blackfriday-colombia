const { chromium } = require('playwright-core');
const fs = require('fs');

const num = (s) => (s ? Number(s.replace(/[.,](?=\d{3}\b)/g, '').replace(',', '.')) : null);

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    headless: true,
  });
  const ctx = await browser.newContext({ locale: 'es-CO', viewport: { width: 1400, height: 1000 } });
  const page = await ctx.newPage();
  await page.goto('https://www.amazon.com/gp/goldbox', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(5000);

  const all = new Map();
  for (let pg = 1; pg <= 6; pg++) {
    for (let i = 0; i < 10; i++) {
      await page.mouse.wheel(0, 1500);
      await page.waitForTimeout(700);
    }
    const cards = await page.evaluate(() => {
      const out = [];
      document.querySelectorAll('img').forEach((img) => {
        const a = img.closest('a[href]');
        if (!a || !/amazon\.com/.test(a.href)) return;
        let card = img;
        for (let i = 0; i < 8 && card.parentElement; i++) {
          card = card.parentElement;
          if (/Precio de la oferta/.test(card.innerText || '') && card.querySelectorAll('img').length <= 8) break;
        }
        const t = card.innerText || '';
        if (!/Precio de la oferta/.test(t)) return;
        out.push({ href: a.href.split('?')[0], img: img.src, text: t.replace(/\n+/g, ' | '), alt: img.alt });
      });
      return out;
    });
    cards.forEach((c) => all.set(c.href, c));
    console.log('página', pg, 'acumulado', all.size);
    const next = page.getByText('Next page', { exact: true }).first();
    if (!(await next.count())) break;
    try {
      await next.click({ timeout: 5000 });
    } catch { break; }
    await page.waitForTimeout(4000);
    await page.evaluate(() => window.scrollTo(0, 0));
  }

  const items = [...all.values()].map((c) => {
    const t = c.text;
    const price = (t.match(/Precio de la oferta: COP\s?([\d.,]+)/) || [])[1];
    const old = (t.match(/PVPR: COP\s?([\d.,]+)/) || [])[1];
    const disc = (t.match(/-(\d+)%/) || [])[1];
    const rating = (t.match(/\|\s(\d\.\d)\s\|\s\(([\d.,]+\s?K?)\)/) || []);
    return {
      tienda: 'Amazon',
      nombre: c.alt.split(' | ')[0].slice(0, 140),
      precio: num(price),
      precioAnterior: num(old),
      descuento: disc ? Number(disc) : null,
      calificacion: rating[1] ? Number(rating[1]) : null,
      resenas: rating[2] || null,
      imagen: c.img.replace(/_AC_SF226,226_QL85_/, '_AC_SL300_').split('?')[0],
      enlace: c.href,
    };
  });

  // Envío por producto (solo calificación >= 4)
  const good = items.filter((i) => i.calificacion && i.calificacion >= 4);
  for (const it of good) {
    const p = await ctx.newPage();
    try {
      await p.goto(it.enlace, { waitUntil: 'domcontentloaded', timeout: 30000 });
      await p.waitForTimeout(2500);
      it.envio = await p.evaluate(() => {
        const sels = ['#deliveryBlockMessage', '#mir-layout-DELIVERY_BLOCK', '#amazonGlobal_feature_div', '#exports_desktop_qualifiedBuybox_deliveryBlock_feature_div', '#desktop_buybox'];
        for (const s of sels) {
          const e = document.querySelector(s);
          if (e && /env[ií]o|entrega|deliver|ship/i.test(e.innerText)) return e.innerText.replace(/\s+/g, ' ').slice(0, 260);
        }
        return null;
      });
      it.prime = await p.evaluate(() => !!document.querySelector('#prime-logo, i.a-icon-prime, [aria-label*="Prime"]'));
    } catch (e) { it.envio = null; }
    await p.close();
  }
  fs.writeFileSync('amazon.json', JSON.stringify(items, null, 1));
  console.log('total', items.length, 'con calificación >= 4:', good.length);
  await browser.close();
})();
