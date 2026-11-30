"""Ofertas de Amazon.com con entrega a Colombia: precio, calificación, imagen, envío e importación."""
import asyncio
import json
import os
import re
import sys

from cdp import Navegador

MAX = int(os.environ.get("AMAZON_MAX", "300"))
try:
    # PowerShell en español puede pasar la tasa con coma decimal ("3520,45").
    FX = float((os.environ.get("TRM") or "3600").replace(",", "."))
except ValueError:
    FX = 3600.0

JS_TARJETAS = r"""
(() => {
  const out = [];
  document.querySelectorAll('img').forEach((img) => {
    const a = img.closest('a[href]');
    if (!a || !/\/dp\//.test(a.href)) return;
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
})()
"""

JS_ENVIO = r"""
(() => {
  const t = document.body.innerText;
  const lines = t.split('\n').map(l => l.trim().normalize('NFC').replace(/\u00a0/g, ' '));
  const ship = lines.find(l => /(cargos de importaci|env.o a Colombia|env.o GRATIS)/i.test(l) && l.length < 220) || null;
  const deliv = lines.find(l => /^Entrega/i.test(l) && l.length < 200) || null;
  return { ship, deliv };
})()
"""


def num(s):
    return float(s.replace(",", "")) if s else None


def parsear(c):
    t = c["text"]
    precio = re.search(r"Precio de la oferta: COP\s?([\d.,]+)", t)
    ant = re.search(r"PVPR: COP\s?([\d.,]+)", t) or re.search(r"Precio recomendado:?\s?COP\s?([\d.,]+)", t)
    desc = re.search(r"-(\d+)%", t)
    cal = re.search(r"\|\s(\d\.\d)\s\|\s\(([\d.,]+\s?K?)\)", t)
    img = re.sub(r"\._[^/]*_\.", "._AC_SL300_.", c["img"].split("?")[0])
    return {
        "tienda": "Amazon",
        "nombre": c["alt"].split(" | ")[0][:140],
        "precio": round(num(precio.group(1))) if precio else None,
        "precioAnterior": round(num(ant.group(1))) if ant else None,
        "descuento": int(desc.group(1)) if desc else None,
        "calificacion": float(cal.group(1)) if cal else None,
        "resenas": cal.group(2) if cal else None,
        "imagen": img,
        "enlace": c["href"],
    }


async def main():
    todos = {}
    async with Navegador() as nav:
        p = await nav.nueva()
        await p.ir("https://www.amazon.com/gp/goldbox", 6)
        # La página carga más ofertas al bajar (scroll infinito); se acumulan mientras aparezcan nuevas.
        sin_nuevas = 0
        while len(todos) < MAX and sin_nuevas < 12:
            await p.bajar(3, 1400, 0.8)
            cards = await p.js(JS_TARJETAS) or []
            antes = len(todos)
            for c in cards:
                todos.setdefault(c["href"], c)
            sin_nuevas = sin_nuevas + 1 if len(todos) == antes else 0
            if len(todos) != antes:
                print(f"ofertas leídas: {len(todos)}", flush=True)
        await nav.cerrar_pagina(p)

        items = [parsear(c) for c in todos.values()]
        items = [x for x in items if x["precio"] and x["calificacion"] and x["calificacion"] >= 4]
        print("con calificación >= 4:", len(items), flush=True)

        # Envío e importación: primera pasada rápida; luego se reintentan las que faltaron,
        # más despacio, porque Amazon a veces no muestra el bloque de envío si hay muchas pestañas.
        await completar_envios(nav, items, pestanas=4, espera=4)
        for espera in (8, 12):
            faltan = [x for x in items if not x.get("envio")]
            if not faltan:
                break
            print(f"reintentando envío de {len(faltan)} ofertas (espera {espera}s)", flush=True)
            await completar_envios(nav, faltan, pestanas=2, espera=espera)

    guardar(items)


def guardar(items):
    with open("amazon.json", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    gratis = sum(1 for x in items if x.get("envioCosto") == 0)
    sin = sum(1 for x in items if not x.get("envio"))
    print(f"guardadas {len(items)} ofertas, {gratis} con envío gratis, {sin} sin envío verificado", flush=True)


async def completar_envios(nav, items, pestanas, espera):
    cola = asyncio.Queue()
    for x in items:
        cola.put_nowait(x)

    async def trabajador():
        pg = await nav.nueva()
        while not cola.empty():
            it = cola.get_nowait()
            try:
                await asyncio.wait_for(pg.ir(it["enlace"], espera), 40 + espera)
                r = await pg.js(JS_ENVIO, timeout=30) or {}
            except Exception:
                r = {}
                try:
                    await nav.cerrar_pagina(pg)
                except Exception:
                    pass
                pg = await nav.nueva()
            s = r.get("ship") or ""
            if not s:
                continue  # se deja como estaba para un reintento
            it["envio"] = s
            it["entrega"] = r.get("deliv")
            m = re.search(r"COP\s?([\d.,]+)\s+de env", s)
            u = re.search(r"US\$\s?([\d.,]+)\s+de env", s)
            if u:
                it["envioCosto"] = round(num(u.group(1)) * FX)
            elif m:
                it["envioCosto"] = round(num(m.group(1)))
            elif re.search(r"gratis", s, re.I):
                it["envioCosto"] = 0
            else:
                it["envioCosto"] = None
        await nav.cerrar_pagina(pg)

    await asyncio.gather(*(trabajador() for _ in range(pestanas)))


async def solo_envios():
    """Reintenta el envío de las ofertas guardadas que no lo tienen, sin volver a leer el listado."""
    with open("amazon.json", encoding="utf-8") as f:
        items = json.load(f)
    faltan = [x for x in items if not x.get("envio")]
    print(f"reintentando envío de {len(faltan)} ofertas", flush=True)
    async with Navegador() as nav:
        for espera in (8, 12):
            await completar_envios(nav, [x for x in faltan if not x.get("envio")], pestanas=2, espera=espera)
    guardar(items)


if __name__ == "__main__":
    sys.exit(asyncio.run(solo_envios() if "--envios" in sys.argv else main()))
