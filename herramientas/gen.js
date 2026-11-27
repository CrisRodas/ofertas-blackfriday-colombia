const fs = require('fs');
const path = require('path');

const stores = [
  {
    id: 'amazon', nombre: 'Amazon', file: 'amazon.json',
    nota: 'amazon.com enviando a Colombia (dirección de entrega: Colombia). Precios y envío tomados de la página de cada producto. El envío internacional se cobra aparte salvo donde dice gratis. Importación: Amazon la muestra en el producto ("Sin cargos de importación" o su valor).',
  },
  {
    id: 'falabella', nombre: 'Falabella', file: 'falabella.json',
    nota: 'falabella.com.co, colección Black Friday (17 nov al 2 dic). El costo de despacho depende de tu dirección: aquí solo se marca "Envío gratis" cuando la página lo mostró para Bogotá; en los demás casos verifica en el carrito.',
  },
];
const pending = [
  { nombre: 'MercadoLibre', motivo: 'Bloquea la lectura automática (devuelve "Hubo un error accediendo a esta página"). No se pudo extraer. Revisa su sección de Ofertas del día y filtra por "Envío gratis" y por 4 estrellas o más.', url: 'https://www.mercadolibre.com.co/ofertas' },
  { nombre: 'Éxito, Alkosto/Ktronix, Homecenter, eBay, AliExpress, Temu', motivo: 'Aún no extraídos con este método.', url: null },
];

const cop = (n) => (n == null ? null : '$' + Math.round(n).toLocaleString('es-CO'));
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function enrich(it) {
  // Costos
  let importacion = null; // número o 0
  let envioTxt, envioCosto = it.envioCosto;
  if (it.tienda === 'Amazon') {
    const e = it.envio || '';
    const imp = e.match(/COP\s?([\d.,]+)\s+de cargos de importaci/i);
    if (imp) importacion = Number(imp[1].replace(/,/g, ''));
    else if (/Sin cargos de importaci/i.test(e)) importacion = 0;
    const ambiguo = /por Amazon|pedidos mayores|^$/i.test(e) && !/a Colombia/i.test(e);
    if (!e) { envioCosto = null; envioTxt = 'No verificado'; }
    else if (ambiguo) { envioCosto = null; envioTxt = 'Gratis condicionado, confirma en el carrito'; }
    else if (envioCosto === 0) envioTxt = 'Envío gratis a Colombia';
    else envioTxt = cop(envioCosto);
  } else {
    if (it.envio) { envioCosto = 0; envioTxt = 'Envío gratis'; }
    else { envioCosto = null; envioTxt = 'Ver en carrito (depende de tu dirección)'; }
  }
  const total = envioCosto != null && importacion != null ? it.precio + envioCosto + importacion : (envioCosto != null && it.tienda !== 'Amazon' ? it.precio + envioCosto : null);
  return { ...it, importacion, envioTxt, envioCosto, total };
}

function card(it) {
  const prime = it.tienda === 'Amazon' && /Prime/i.test(it.entrega || '') ? '<span class="tag prime">Prime</span>' : '';
  const free = it.envioCosto === 0 ? '<span class="tag free">Envío gratis</span>' : '';
  const impLine = it.tienda === 'Amazon'
    ? `<tr><td>Importación</td><td>${it.importacion == null ? '<i>No verificado</i>' : it.importacion === 0 ? 'Sin cargos' : cop(it.importacion)}</td></tr>`
    : '';
  return `<article class="card" data-desc="${it.descuento ?? 0}" data-total="${it.total ?? 9e12}" data-precio="${it.precio}" data-cal="${it.calificacion}">
  <a class="img" href="${esc(it.enlace)}" target="_blank" rel="noopener"><img loading="lazy" referrerpolicy="no-referrer" onerror="if(!this.dataset.r){this.dataset.r=1;this.src=this.src.replace('_1/public','_01/public')}" src="${esc(it.imagen)}" alt="${esc(it.nombre)}"></a>
  <div class="body">
    <div class="tags">${it.descuento ? `<span class="tag off">-${it.descuento}%</span>` : ''}${free}${prime}</div>
    <h3><a href="${esc(it.enlace)}" target="_blank" rel="noopener">${esc(it.nombre)}</a></h3>
    <div class="rate">★ ${it.calificacion.toFixed(1)} <span>(${esc(it.resenas)} reseñas)</span></div>
    <table class="cost">
      <tr><td>Precio</td><td><b>${cop(it.precio)}</b> ${it.precioAnterior ? `<s>${cop(it.precioAnterior)}</s>` : ''}</td></tr>
      <tr><td>Envío</td><td>${it.envioCosto != null && it.envioCosto > 0 ? cop(it.envioCosto) : esc(it.envioTxt)}</td></tr>
      ${impLine}
      <tr class="tot"><td>Total estimado</td><td>${it.total != null ? '<b>' + cop(it.total) + '</b>' : '<i>por confirmar</i>'}</td></tr>
    </table>
    ${it.entrega ? `<div class="deliv">${esc(it.entrega)}</div>` : ''}
    <a class="btn" href="${esc(it.enlace)}" target="_blank" rel="noopener">Ver oferta</a>
  </div>
</article>`;
}

let nav = '', sections = '', totalItems = 0;
for (const s of stores) {
  const f = path.join(__dirname, s.file);
  if (!fs.existsSync(f)) continue;
  let items = JSON.parse(fs.readFileSync(f, 'utf8'))
    .map((i) => {
      if (!i.imagen && i.tienda === 'Falabella') {
        const sku = i.enlace.split('/').filter(Boolean).pop();
        i.imagen = `https://media.falabella.com/falabellaCO/${sku}_1/public`;
      }
      return i;
    })
    .filter((i) => i.calificacion >= 4 && i.precio && i.imagen)
    .map(enrich);
  const dedupe = new Set();
  items = items.filter((i) => (dedupe.has(i.enlace) ? false : dedupe.add(i.enlace)));
  items.sort((a, b) => (b.descuento || 0) - (a.descuento || 0));
  totalItems += items.length;
  nav += `<a href="#${s.id}">${s.nombre} (${items.length})</a>`;
  sections += `<section id="${s.id}"><h2>${s.nombre} <small>${items.length} ofertas con calificación ≥ 4.0</small></h2><p class="note">${esc(s.nota)}</p><div class="grid">${items.map(card).join('\n')}</div></section>`;
}
nav += '<a href="#pendientes">Pendientes</a>';
sections += `<section id="pendientes"><h2>Tiendas pendientes</h2><ul>${pending.map((p) => `<li><b>${esc(p.nombre)}:</b> ${esc(p.motivo)} ${p.url ? `<a href="${p.url}" target="_blank" rel="noopener">Abrir</a>` : ''}</li>`).join('')}</ul></section>`;

const fecha = new Date().toLocaleDateString('es-CO', { year: 'numeric', month: 'long', day: 'numeric' });
const html = `<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ofertas Black Friday Colombia</title>
<style>
:root{--bg:#f4f5f7;--c:#fff;--tx:#1d2330;--mut:#6b7280;--acc:#e8590c;--ok:#15803d}
*{box-sizing:border-box}body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--tx)}
header{background:#111827;color:#fff;padding:20px 24px}header h1{margin:0 0 4px;font-size:22px}header p{margin:0;color:#cbd5e1;font-size:13px}
nav{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #e5e7eb;padding:10px 24px;display:flex;gap:16px;flex-wrap:wrap;align-items:center}
nav a{color:var(--acc);font-weight:600;text-decoration:none}nav select{margin-left:auto;padding:6px}
main{padding:20px 24px;max-width:1400px;margin:auto}section{margin-bottom:36px}h2{margin:0 0 4px}h2 small{color:var(--mut);font-weight:400;font-size:14px}
.note{color:var(--mut);font-size:13px;margin:4px 0 14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.card{background:var(--c);border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.1);display:flex;flex-direction:column}
.card .img{display:flex;align-items:center;justify-content:center;height:210px;background:#fff;padding:10px}.card .img img{max-width:100%;max-height:100%;object-fit:contain}
.body{padding:12px;display:flex;flex-direction:column;gap:6px;flex:1}.body h3{font-size:14px;margin:0;line-height:1.3}.body h3 a{color:inherit;text-decoration:none}
.tags{display:flex;gap:6px;flex-wrap:wrap;min-height:20px}.tag{font-size:11px;font-weight:700;padding:2px 7px;border-radius:99px;color:#fff}
.off{background:#dc2626}.free{background:var(--ok)}.prime{background:#0ea5e9}
.rate{color:#b45309;font-weight:600;font-size:13px}.rate span{color:var(--mut);font-weight:400}
.cost{width:100%;border-collapse:collapse;font-size:13px}.cost td{padding:3px 0;border-bottom:1px dashed #e5e7eb}.cost td:last-child{text-align:right}
.cost s{color:var(--mut);font-size:12px}.tot td{border-bottom:0;padding-top:6px;font-size:14px}
.deliv{font-size:12px;color:var(--mut)}
.btn{margin-top:auto;text-align:center;background:var(--acc);color:#fff;padding:8px;border-radius:6px;text-decoration:none;font-weight:600}
footer{padding:16px 24px;color:var(--mut);font-size:12px;max-width:1400px;margin:auto}
</style></head><body>
<header><h1>Ofertas Black Friday · Colombia</h1><p>Consultado el ${fecha}. Solo productos con calificación de 4.0 o más. ${totalItems} ofertas listadas.</p></header>
<nav>${nav}<select id="ord"><option value="desc">Mayor descuento</option><option value="total">Menor total estimado</option><option value="cal">Mejor calificación</option></select></nav>
<main>${sections}</main>
<footer>Los descuentos son los anunciados por cada tienda; no se contrastaron con historial de precios (Keepa/CamelCamelCamel). El "total estimado" suma precio + envío + importación cuando la tienda los mostró; si falta alguno aparece "por confirmar". Precios, stock y envío cambian: confirma en el carrito antes de comprar.</footer>
<script>
const key={desc:c=>-c.dataset.desc,total:c=>+c.dataset.total,cal:c=>-c.dataset.cal};
document.getElementById('ord').onchange=e=>document.querySelectorAll('.grid').forEach(g=>{[...g.children].sort((a,b)=>key[e.target.value](a)-key[e.target.value](b)).forEach(c=>g.appendChild(c))});
</script></body></html>`;
const out = path.join(__dirname, '..', 'reportes-blackfriday', 'ofertas-blackfriday-colombia.html');
fs.writeFileSync(out, html); const docs = path.join(__dirname, '..', 'docs'); fs.mkdirSync(docs, { recursive: true }); fs.writeFileSync(path.join(docs, 'index.html'), html);
console.log('OK', totalItems, out);

