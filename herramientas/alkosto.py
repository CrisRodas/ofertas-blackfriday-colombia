"""Ofertas Black Days de Alkosto y Ktronix (misma plataforma).

El listado no muestra calificación, así que se abre cada producto para leerla.
"""
import asyncio
import json
import os
import re
import sys

from cdp import Navegador

TIENDAS = {
    "alkosto": ("Alkosto", "https://www.alkosto.com", "/temporadas/blackdays/c/blackdays"),
    "ktronix": ("Ktronix", "https://www.ktronix.com", "/temporadas/blackdays/c/blackdays"),
}
CLICS = int(os.environ.get("ALKOSTO_CLICS", "10"))
MIN_DESC = 20

JS_LISTA = r"""
[...document.querySelectorAll('li.ais-InfiniteHits-item')].map(li => {
  const t = li.querySelector('.js-algolia-product-title');
  const img = li.querySelector('.product__item__information__image img');
  const btn = li.querySelector('button[data-entry-sale-price]');
  return {
    nombre: t ? t.textContent.trim() : null,
    marca: (li.querySelector('.product__item__information__brand') || {}).textContent?.trim() || '',
    url: t ? t.dataset.url : null,
    img: img ? img.src : null,
    precio: btn ? btn.dataset.entrySalePrice : null,
    anterior: btn ? btn.dataset.entryBasePrice : null,
    desc: btn ? btn.dataset.entryPercentageDiscount : null,
  };
})
"""

JS_MAS = r"""
(() => { const b = [...document.querySelectorAll('button,a')].find(e => /Mostrar más productos/i.test(e.innerText));
         if (b) { b.scrollIntoView(); b.click(); return true; } return false; })()
"""

# Calificación del producto principal: JSON-LD o el bloque de opiniones del producto.
JS_PRODUCTO = r"""
(() => {
  let rating = null, count = null;
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const arr = [].concat(JSON.parse(s.textContent));
      for (const o of arr) {
        const a = o && (o.aggregateRating || (o['@graph'] || []).find(g => g.aggregateRating)?.aggregateRating);
        if (a) { rating = Number(a.ratingValue); count = a.reviewCount || a.ratingCount; }
      }
    } catch (e) {}
  }
  if (rating == null) {
    const box = document.querySelector('.js-pdp-reviews, #reviews, .product-reviews, .reviews-summary, .pdp-reviews');
    const scope = box || document;
    const r = scope.querySelector('.reviews-rating, .js-custom-rating, [itemprop=ratingValue]');
    const v = r && (r.getAttribute('content') || r.getAttribute('data-rating') || r.textContent);
    const m = v && String(v).match(/\d([.,]\d)?/);
    if (m) rating = Number(m[0].replace(',', '.'));
  }
  const sinOpiniones = /Todavía no hay opiniones sobre este producto/i.test(document.body.innerText);
  const envioGratis = /Env[ií]o gratis/i.test(document.body.innerText);
  return { rating, count, sinOpiniones, envioGratis };
})()
"""


def dinero(s):
    return int(re.sub(r"\D", "", s)) if s else None


async def extraer(nav, clave):
    nombre, base, ruta = TIENDAS[clave]
    filas = []
    for intento in range(3):
        p = await nav.nueva()
        try:
            await p.ir(base + ruta, 7)
            for i in range(CLICS):
                await p.bajar(3, 2000, 0.5)
                if not await p.js(JS_MAS):
                    break
                await asyncio.sleep(2.5)
            filas = await p.js(JS_LISTA) or []
        except Exception as e:
            print(f"{nombre}: error en el listado (intento {intento + 1}): {type(e).__name__}", flush=True)
            # Si ya se cargó parte del listado, se aprovecha.
            try:
                filas = await p.js(JS_LISTA, timeout=20) or []
            except Exception:
                filas = []
        await nav.cerrar_pagina(p)
        if len(filas) >= 20:
            break
    vistos = {}
    for f in filas:
        if not f["url"] or not f["precio"]:
            continue
        x = {
            "tienda": nombre,
            "nombre": f"{f['marca']} · {f['nombre']}" if f["marca"] else f["nombre"],
            "precio": dinero(f["precio"]),
            "precioAnterior": dinero(f["anterior"]),
            "descuento": int(f["desc"]) if f["desc"] and f["desc"].isdigit() else None,
            "imagen": f["img"],
            "enlace": base + f["url"],
        }
        if x["precioAnterior"] and x["precioAnterior"] <= x["precio"]:
            x["precioAnterior"] = None
        vistos.setdefault(x["enlace"], x)
    cand = [x for x in vistos.values() if (x["descuento"] or 0) >= MIN_DESC]
    print(f"{nombre}: {len(filas)} productos, {len(cand)} con descuento >= {MIN_DESC}%", flush=True)

    cola = asyncio.Queue()
    for x in cand:
        cola.put_nowait(x)

    async def trabajador():
        pg = await nav.nueva()
        while not cola.empty():
            it = cola.get_nowait()
            try:
                await asyncio.wait_for(pg.ir(it["enlace"], 5), 40)
                await asyncio.wait_for(pg.bajar(3, 1500, 0.5), 30)
                r = await pg.js(JS_PRODUCTO, timeout=30) or {}
            except Exception:
                r = {}
                # La pestaña pudo quedar colgada: se reemplaza por una nueva.
                try:
                    await nav.cerrar_pagina(pg)
                except Exception:
                    pass
                pg = await nav.nueva()
            it["calificacion"] = None if r.get("sinOpiniones") or not r.get("rating") else round(float(r["rating"]), 1)
            it["resenas"] = str(r["count"]) if r.get("count") else None
            it["envioCosto"] = 0 if r.get("envioGratis") else None
            it["envio"] = "Envío gratis" if r.get("envioGratis") else None
        await nav.cerrar_pagina(pg)

    await asyncio.gather(*(trabajador() for _ in range(4)))
    items = [x for x in cand if x.get("calificacion") and x["calificacion"] >= 4]
    with open(f"{clave}.json", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print(f"{nombre}: guardadas {len(items)} ofertas con calificación >= 4", flush=True)


async def main():
    for c in sys.argv[1:] or list(TIENDAS):
        # Un navegador por tienda: si una falla, las demás siguen.
        try:
            async with Navegador() as nav:
                await extraer(nav, c)
        except Exception as e:
            print(f"{TIENDAS[c][0]}: falló ({type(e).__name__}: {str(e)[:120]}), se conservan los datos anteriores", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
