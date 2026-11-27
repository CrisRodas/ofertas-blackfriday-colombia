const { chromium } = require('playwright-core');
const fs = require('fs');
const money = (s) => (s ? Number(s.replace(/\./g, '').replace(/,/g, '')) : null);

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    headless: true,
  });
  const ctx = await browser.newContext({ locale: 'es-CO', viewport: { width: 1400, height: 1000 } });
  const page = await ctx.newPage();
  await page.goto('https://www.falabella.com.co/falabella-co/collection/black-friday', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(6000);
  for (let i = 0; i < 25; i++) {
    await page.mouse.wheel(0, 1500);
    await page.waitForTimeout(700);
  }
  const raw = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('a[href*="/product/"]').forEach((a) => {
      let c = a;
      for (let i = 0; i < 5 && c.parentElement; i++) {
        c = c.parentElement;
        if (c.innerText.includes('$')) break;
      }
      const src = a.querySelector('source[srcset]');
      const img = a.querySelector('img');
      out.push({
        href: a.href,
        img: (src && src.srcset) || (img && (img.src || img.dataset.src)) || null,
        text: c.innerText.replace(/\n+/g, ' | '),
      });
    });
    return out;
  });
  const seen = new Set();
  const items = [];
  for (const r of raw) {
    if (seen.has(r.href)) continue;
    seen.add(r.href);
    const t = r.text;
    const rating = t.match(/\|\s(\d\.\d)\s\|\s\((\d+)\)/);
    const prices = [...t.matchAll(/\$\s?([\d.]+)/g)].map((m) => money(m[1]));
    const disc = (t.match(/-(\d+)%/) || [])[1];
    if (!prices.length || /^[^\w]/.test(t.replace(/^BLACK FRIDAY \| /,'')) ) continue;
    const title = t.replace(/^BLACK FRIDAY \| /, '').replace(/^Patrocinado \| /, '').split(/\s\|\s\d\.\d\s\|/)[0].replace(/\s\|\s/g, ' ').slice(0, 150);
    items.push({
      tienda: 'Falabella',
      nombre: title,
      precio: prices[0],
      precioAnterior: disc ? Math.max(...prices) : null,
      descuento: disc ? Number(disc) : null,
      calificacion: rating ? Number(rating[1]) : null,
      resenas: rating ? rating[2] : null,
      imagen: r.img ? r.img.split(' ')[0] : null,
      enlace: r.href,
    });
  }
  console.log('tarjetas', items.length, 'con calificación>=4', items.filter((i) => i.calificacion >= 4).length);
  const good = items.filter((i) => i.calificacion >= 4).sort((a, b) => (b.descuento || 0) - (a.descuento || 0)).slice(0, 30);
  for (const it of good) {
    const p = await ctx.newPage();
    try {
      await p.goto(it.enlace, { waitUntil: 'domcontentloaded', timeout: 30000 });
      await p.waitForTimeout(4000);
      const t = await p.evaluate(() => document.body.innerText);
      const lines = t.split('\n').map((l) => l.trim()).filter(Boolean);
      const i = lines.findIndex((l) => /^(Despacho|Env[ií]o|Entrega)/i.test(l) && l.length < 120);
      const gratis = lines.find((l) => /(env[ií]o|despacho|domicilio).{0,30}gratis|gratis.{0,20}(env[ií]o|despacho)/i.test(l) && !/devol/i.test(l) && l.length < 120);
      it.dbg = lines.filter((l) => /env[ií]o|despacho|domicilio|retiro|entrega|\$\s?\d/i.test(l) && l.length < 140).slice(0, 12);
      const di = lines.findIndex((l) => /^Despacho a domicilio/i.test(l));
      const next = di >= 0 ? lines[di + 1] : null;
      it.envio = next && /gratis/i.test(next) ? 'Envío gratis (Despacho a domicilio, Bogotá)' : null;
      it.envioCosto = gratis && /gratis/i.test(gratis) ? 0 : null;
    } catch (e) { it.envio = null; }
    await p.close();
  }
  fs.writeFileSync('falabella.json', JSON.stringify(good, null, 1));
  console.log(good.map((x) => `${x.nombre.slice(0, 40)} | ${x.precio} | ${x.calificacion} | ${x.envio}`).join('\n'));
  await browser.close();
})();

