"""Ofertas Black Friday de Falabella y Homecenter (misma plataforma): listado con calificación, imagen y envío."""
import asyncio
import json
import os
import re
import sys

from cdp import Navegador

TIENDAS = {
    "falabella": {
        "nombre": "Falabella",
        "urls": [f"https://www.falabella.com.co/falabella-co/collection/black-friday?page={i}" for i in range(1, 7)],
        "media": "falabellaCO",
    },
    "homecenter": {
        "nombre": "Homecenter",
        "urls": [f"https://www.homecenter.com.co/homecenter-co/category/cat8040002/black-friday?page={i}" for i in range(1, 5)],
        "media": "homecenterCO",
    },
}

JS = r"""
(() => {
  const out = [];
  document.querySelectorAll('a[href*="/product/"]').forEach((a) => {
    let c = a;
    for (let i = 0; i < 5 && c.parentElement; i++) {
      c = c.parentElement;
      if (c.innerText.includes('$')) break;
    }
    const src = a.querySelector('source[srcset]') || c.querySelector('source[srcset]');
    const img = a.querySelector('img') || c.querySelector('img');
    // Homecenter muestra estrellas como caracteres ★ coloreados (la primera parte es la llena).
    const st = c.querySelector('.product-rating .stars span');
    const rc = c.querySelector('.product-rating .rating-count');
    // Homecenter (diseño nuevo): estrellas como íconos cs-icon-star-filled / star-half_filled y conteo en .reviews.
    const pr = c.querySelector('.product-ratings');
    const iconos = pr ? pr.querySelectorAll('.cs-icon-star-filled').length + 0.5 * pr.querySelectorAll('.cs-icon-star-half_filled').length : null;
    const rv = pr ? pr.querySelector('.reviews') : null;
    let im = (src && src.srcset) || (img && (img.currentSrc || img.src)) || null;
    if (im && im.startsWith('data:')) im = (img && (img.dataset.src || img.getAttribute('data-src'))) || null;
    out.push({
      href: a.href.split('?')[0],
      img: im,
      text: c.innerText.replace(/\n+/g, ' | '),
      estrellas: st ? (st.textContent.match(/★/g) || []).length : null,
      conteo: rc ? rc.textContent.replace(/\D/g, '') : null,
      iconos: iconos,
      conteoIconos: rv ? rv.textContent.replace(/\D/g, '') : null,
      // Listados en grilla de Falabella: calificación exacta en data-rating.
      rating: (c.querySelector('.ratings[data-rating]') || {}).dataset?.rating || null,
      resenas: ((c.querySelector('.reviewCount') || {}).textContent || '').replace(/\D/g, '') || null,
      titulo: [c.querySelector('.pod-title'), c.querySelector('.pod-subTitle')].filter(Boolean).map(e => e.textContent.trim()).join(' · ') || null,
    });
  });
  return out;
})()
"""

JS_ENVIO = r"""
(() => {
  const lines = document.body.innerText.split('\n').map(l => l.trim()).filter(Boolean);
  const i = lines.findIndex(l => /^Despacho a domicilio/i.test(l));
  const sig = i >= 0 ? lines.slice(i + 1, i + 3).join(' ') : '';
  const m = sig.match(/\$\s?([\d.]+)/);
  return { gratis: /gratis/i.test(sig), costo: m ? Number(m[1].replace(/\./g, '')) : null, texto: sig.slice(0, 120) };
})()
"""


def dinero(s):
    return int(s.replace(".", "")) if s else None


def parsear(r, tienda, media):
    t = re.sub(r"^(Comparar \| )?(BLACK FRIDAY \| )?(Patrocinado \| )?", "", r["text"])
    m = re.search(r"\|\s(\d(?:\.\d)?)\s\|\s\((\d+)\)", t)
    if r.get("rating") and r.get("resenas"):
        cal, n = round(float(r["rating"]), 1), r["resenas"]
        nombre = r.get("titulo") or t.split(" | Por ")[0]
    elif m:
        cal, n = float(m.group(1)), m.group(2)
        nombre = re.split(r"\s\|\s\d(?:\.\d)?\s\|\s\(", t)[0]
    elif r.get("estrellas") and r.get("conteo"):
        cal, n = float(r["estrellas"]), r["conteo"]
        nombre = re.split(r"\s\|\s\(\d+\)", t)[0]
    elif r.get("iconos") and r.get("conteoIconos"):
        cal, n = float(r["iconos"]), r["conteoIconos"]
        nombre = re.split(r"\s\|\s\(\d+\)", t)[0]
    else:
        return None
    precios = [dinero(x) for x in re.findall(r"\$\s?([\d.]{4,})", t)]
    desc = re.search(r"-(\d+)%", t)
    if not precios:
        return None
    nombre = nombre.replace(" | ", " ").strip()
    if not nombre or not nombre[0].isalnum():
        return None
    img = r["img"].split(" ")[0] if r["img"] else None
    if not img:
        sku = r["href"].rstrip("/").split("/")[-1]
        img = f"https://media.falabella.com/{media}/{sku}_1/public"
    return {
        "tienda": tienda,
        "nombre": nombre.replace("|", " · ", 1)[:150],
        "precio": precios[0],
        "precioAnterior": max(precios) if desc and max(precios) > precios[0] else None,
        "descuento": int(desc.group(1)) if desc else None,
        "calificacion": cal,
        "resenas": n,
        "imagen": img,
        "enlace": r["href"],
    }


JS_SECCIONES = r"""
[...new Set([...document.querySelectorAll('a[href]').values()].map(a => a.href.split('#')[0])
  .filter(h => /\/(category|collection|brand)\//.test(h) && /BLACK|black/.test(h)))]
"""

MIN_DESC = 20
MAX_SECCIONES = int(os.environ.get("FALABELLA_SECCIONES", "20"))


async def extraer(nav, clave):
    cfg = TIENDAS[clave]
    vistos = {}
    p = await nav.nueva()
    urls = list(cfg["urls"][:1])
    # Las secciones Black Friday enlazadas desde la página principal de la campaña tienen
    # listados completos con calificación.
    try:
        await p.ir(urls[0], 6)
        await p.bajar(4)
        secciones = [u for u in (await p.js(JS_SECCIONES) or []) if u not in urls]
        urls += secciones[:MAX_SECCIONES]
        print(f'{cfg["nombre"]}: {len(secciones)} secciones Black Friday, se recorren {len(urls)}', flush=True)
    except Exception as e:
        print(cfg["nombre"], "sin secciones:", str(e)[:100], flush=True)
    urls += cfg["urls"][1:3]
    for url in urls:
        try:
            await p.ir(url, 6)
            await p.bajar(10, 1500, 0.7)
            filas = await p.js(JS) or []
        except Exception as e:
            print(cfg["nombre"], "error", str(e)[:100], flush=True)
            continue
        antes = len(vistos)
        for r in filas:
            x = parsear(r, cfg["nombre"], cfg["media"])
            if x:
                vistos.setdefault(x["enlace"], x)
        print(f'{cfg["nombre"]}: {len(filas)} tarjetas, +{len(vistos) - antes}, total {len(vistos)}  {url[:90]}', flush=True)
    await nav.cerrar_pagina(p)
    items = [x for x in vistos.values()
             if x["calificacion"] >= 4 and (x["descuento"] or 0) >= MIN_DESC]
    print(f'{cfg["nombre"]}: {len(items)} con calificación >= 4 y descuento >= {MIN_DESC}%', flush=True)

    cola = asyncio.Queue()
    for x in items:
        cola.put_nowait(x)

    async def trabajador():
        pg = await nav.nueva()
        while not cola.empty():
            it = cola.get_nowait()
            try:
                await asyncio.wait_for(pg.ir(it["enlace"], 4), 40)
                r = await pg.js(JS_ENVIO, timeout=30) or {}
            except Exception:
                r = {}
                try:
                    await nav.cerrar_pagina(pg)
                except Exception:
                    pass
                pg = await nav.nueva()
            if r.get("gratis"):
                it["envioCosto"], it["envio"] = 0, "Envío gratis (Bogotá)"
            elif r.get("costo"):
                it["envioCosto"], it["envio"] = r["costo"], "Despacho a domicilio (Bogotá)"
            else:
                it["envioCosto"], it["envio"] = None, None
        await nav.cerrar_pagina(pg)

    await asyncio.gather(*(trabajador() for _ in range(4)))
    with open(f"{clave}.json", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print(f'{cfg["nombre"]}: guardadas {len(items)} ofertas con calificación >= 4', flush=True)


async def main():
    for c in sys.argv[1:] or list(TIENDAS):
        try:
            async with Navegador() as nav:
                await extraer(nav, c)
        except Exception as e:
            print(f'{TIENDAS[c]["nombre"]}: falló ({type(e).__name__}: {str(e)[:120]}), se conservan los datos anteriores', flush=True)


if __name__ == "__main__":
    asyncio.run(main())
