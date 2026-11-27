// Lanzador de navegador compartido.
// En Windows usa Edge; en GitHub Actions (Linux) usa Google Chrome o la ruta de BROWSER_PATH.
const { chromium } = require('playwright-core');
const fs = require('fs');

function rutaNavegador() {
  const candidatos = [
    process.env.BROWSER_PATH,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium-browser',
    '/usr/bin/chromium',
  ].filter(Boolean);
  const r = candidatos.find((p) => fs.existsSync(p));
  if (!r) throw new Error('No se encontró un navegador Chromium/Edge/Chrome');
  return r;
}

async function abrir() {
  const browser = await chromium.launch({
    executablePath: rutaNavegador(),
    headless: true,
    args: ['--disable-blink-features=AutomationControlled'],
  });
  const ctx = await browser.newContext({
    locale: 'es-CO',
    timezoneId: 'America/Bogota',
    viewport: { width: 1400, height: 1000 },
    userAgent:
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
  });
  return { browser, ctx };
}

// Fija en Amazon la entrega a Colombia y la moneda COP (necesario fuera de Colombia, p. ej. en GitHub Actions).
async function prepararAmazon(ctx) {
  await ctx.addCookies([
    { name: 'i18n-prefs', value: 'COP', domain: '.amazon.com', path: '/' },
    { name: 'lc-main', value: 'es_US', domain: '.amazon.com', path: '/' },
  ]);
  const p = await ctx.newPage();
  try {
    await p.goto('https://www.amazon.com/', { waitUntil: 'domcontentloaded', timeout: 45000 });
    await p.waitForTimeout(3000);
    console.log('Amazon página inicial:', await p.title());
    // Página intermedia "Continuar comprando" que Amazon muestra a veces.
    const seguir = p.locator('button:has-text("Continue shopping"), button:has-text("Continuar comprando")').first();
    if (await seguir.count()) {
      await seguir.click().catch(() => {});
      await p.waitForTimeout(3000);
    }
    const destino = await p.locator('#glow-ingress-line2').innerText().catch(() => '');
    if (!/Colombia/i.test(destino)) {
      // Mismo cambio que hace el selector "Enviar a" de Amazon, llamado directamente.
      const r = await p.evaluate(async () => {
        const html = await (await fetch('/portal-migration/hz/glow/get-rendered-address-selections?deviceType=desktop&pageType=Gateway&storeContext=NoStoreName&actionSource=desktop-modal', { credentials: 'include' })).text();
        const token = (html.match(/CSRF_TOKEN\s*:\s*"([^"]+)"/) || [])[1];
        if (!token) return 'sin token';
        const res = await fetch('/portal-migration/hz/glow/address-change?actionSource=glow', {
          method: 'POST',
          credentials: 'include',
          headers: { 'content-type': 'application/json', 'anti-csrftoken-a2z': token },
          body: JSON.stringify({ locationType: 'COUNTRY', district: 'CO', countryCode: 'CO', storeContext: 'generic', deviceType: 'web', pageType: 'Gateway', actionSource: 'glow' }),
        });
        return res.status + ' ' + (await res.text()).slice(0, 120);
      });
      console.log('Cambio de destino:', r);
      await p.reload({ waitUntil: 'domcontentloaded' });
      await p.waitForTimeout(3000);
    }
    const final = await p.locator('#glow-ingress-line2').innerText().catch(() => '');
    console.log('Amazon destino:', final.trim());
  } catch (e) {
    console.log('No se pudo fijar destino Colombia en Amazon:', e.message.slice(0, 120));
  }
  await p.close();
}

module.exports = { abrir, prepararAmazon };
