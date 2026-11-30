"""Genera docs/index.html (GitHub Pages) con las ofertas de todas las tiendas, agrupadas por tienda."""
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
MIN_CAL = 4.0
# Una calificación alta con muy pocas reseñas no es confiable.
MIN_RESENAS = int(os.environ.get("MIN_RESENAS", "10"))
HISTORIAL = os.path.join(RAIZ, "historial", "precios.json")
MAX_PUNTOS = 200  # por producto (~50 días con 4 corridas diarias)
COL = timezone(timedelta(hours=-5))


def num_resenas(s):
    """'9.8 K' -> 9800, '1,234' -> 1234, '27' -> 27."""
    if s is None:
        return None
    s = str(s).replace("\xa0", " ").replace(",", "").strip()
    m = re.match(r"^([\d.]+)\s*K$", s, re.I)
    if m:
        return int(float(m.group(1)) * 1000)
    return int(float(s)) if re.match(r"^[\d.]+$", s) else None


def cargar_historial():
    if os.path.exists(HISTORIAL):
        with open(HISTORIAL, encoding="utf-8") as f:
            return json.load(f)
    return {}


def registrar(hist, items, ahora):
    """Agrega el precio actual de cada oferta al historial ([fecha ISO, precio])."""
    marca = ahora.strftime("%Y-%m-%dT%H:%M")
    for x in items:
        serie = hist.setdefault(x["enlace"], [])
        if serie and serie[-1][0][:13] == marca[:13]:
            serie[-1] = [marca, x["precio"]]  # misma hora: se reemplaza
        else:
            serie.append([marca, x["precio"]])
        del serie[:-MAX_PUNTOS]


def analizar(serie, precio, ahora):
    """Compara el precio actual con lo registrado. Devuelve (etiqueta, clase, detalle)."""
    previos = [p for _, p in serie[:-1]]
    if not previos:
        return None, None, "Primer registro de precio"
    desde = datetime.fromisoformat(serie[0][0]).replace(tzinfo=COL)
    dias = (ahora - desde).total_seconds() / 86400
    minimo, maximo = min(previos), max(previos)
    fecha = desde.strftime("%d/%m")
    if precio < minimo:
        return "Precio más bajo registrado", "low", f"Antes, mínimo {cop(minimo)} (desde {fecha})"
    if precio > minimo:
        pct = round((precio - minimo) / minimo * 100)
        return f"Subió {pct}%", "up", f"Estuvo en {cop(minimo)} (desde {fecha})"
    if dias >= 1 and maximo > precio:
        return "Igual al mínimo registrado", "low", f"Llegó a {cop(maximo)} (desde {fecha})"
    return None, None, f"Sin cambios desde {fecha}"

TIENDAS = [
    ("amazon", "Amazon", "amazon.json",
     "amazon.com con entrega a Colombia. Envío e importación leídos en la página de cada producto. "
     "Usa el filtro \"Solo envío gratis\" para ver las que llegan gratis a Colombia."),
    ("falabella", "Falabella", "falabella.json",
     "falabella.com.co, secciones Black Friday (17 nov al 2 dic). El despacho depende de tu dirección; "
     "\"Envío gratis\" y los costos se leyeron para Bogotá."),
    ("alkosto", "Alkosto", "alkosto.json",
     "alkosto.com, Black Days. La calificación es la del producto (opiniones de compradores)."),
    ("ktronix", "Ktronix", "ktronix.json",
     "ktronix.com, Black Days. La calificación es la del producto (opiniones de compradores)."),
    ("homecenter", "Homecenter", "homecenter.json",
     "homecenter.com.co, Black Friday. Homecenter muestra la calificación en estrellas enteras."),
]

NO_DISPONIBLES = [
    ("MercadoLibre", "https://www.mercadolibre.com.co/ofertas",
     "Exige iniciar sesión para ver las ofertas cuando la visita es automática, así que no se puede leer sin tu cuenta."),
    ("Éxito", "https://www.exito.com/blackfriday",
     "Su página de Black Friday solo tiene banners; los listados no muestran calificación."),
]


def cop(n):
    return None if n is None else "$" + f"{round(n):,}".replace(",", ".")


def e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def costos(it):
    imp, envio_txt, envio = None, None, it.get("envioCosto")
    if it["tienda"] == "Amazon":
        s = it.get("envio") or ""
        m = re.search(r"COP\s?([\d.,]+)\s+de cargos de importaci", s, re.I)
        if m:
            imp = round(float(m.group(1).replace(",", "")))
        elif re.search(r"Sin cargos de importaci", s, re.I):
            imp = 0
        if not s:
            envio, envio_txt = None, "No verificado"
        elif re.search(r"por Amazon|pedidos (mayores|superiores)", s, re.I) and "Colombia" not in s:
            envio, envio_txt = None, "Gratis con condiciones, confirma en el carrito"
        elif envio == 0:
            envio_txt = "Gratis a Colombia"
        else:
            envio_txt = cop(envio)
        total = it["precio"] + envio + imp if envio is not None and imp is not None else None
    else:
        if envio == 0:
            envio_txt = "Gratis"
        elif envio:
            envio_txt = cop(envio)
        else:
            envio_txt = "Según tu dirección (ver carrito)"
        total = it["precio"] + envio if envio is not None else None
    return {**it, "importacion": imp, "envioTxt": envio_txt, "envioCosto": envio, "total": total}


def tarjeta(it):
    tags = ""
    if it.get("descuento"):
        tags += f'<span class="tag off">-{it["descuento"]}%</span>'
    if it["envioCosto"] == 0:
        tags += '<span class="tag free">Envío gratis</span>'
    if it["tienda"] == "Amazon" and re.search(r"Prime", it.get("entrega") or ""):
        tags += '<span class="tag prime">Prime</span>'
    if it.get("histEtiqueta"):
        tags += f'<span class="tag {it["histClase"]}">{e(it["histEtiqueta"])}</span>'
    imp = ""
    if it["tienda"] == "Amazon":
        v = "<i>No verificado</i>" if it["importacion"] is None else ("Sin cargos" if it["importacion"] == 0 else cop(it["importacion"]))
        imp = f"<tr><td>Importación</td><td>{v}</td></tr>"
    ant = f' <s>{cop(it["precioAnterior"])}</s>' if it.get("precioAnterior") else ""
    total = f'<b>{cop(it["total"])}</b>' if it["total"] is not None else "<i>por confirmar</i>"
    resenas = f' <span>({e(it.get("resenas"))} reseñas)</span>' if it.get("resenas") else ""
    alt_img = ""
    if "falabella" in (it.get("imagen") or ""):
        alt_img = "onerror=\"if(!this.dataset.r){this.dataset.r=1;this.src=this.src.replace('_1/','_01/')}\" "
    return f"""<article class="card" data-desc="{it.get('descuento') or 0}" data-total="{it['total'] if it['total'] is not None else 9e12}" data-cal="{it['calificacion']}" data-free="{1 if it['envioCosto'] == 0 else 0}" data-low="{1 if it.get('histClase') == 'low' else 0}" data-q="{e(it['nombre'].lower())}">
<a class="img" href="{e(it['enlace'])}" target="_blank" rel="noopener"><img loading="lazy" referrerpolicy="no-referrer" {alt_img}src="{e(it['imagen'])}" alt="{e(it['nombre'])}"></a>
<div class="body"><div class="tags">{tags}</div>
<h3><a href="{e(it['enlace'])}" target="_blank" rel="noopener">{e(it['nombre'])}</a></h3>
<div class="rate">★ {it['calificacion']:.1f}{resenas}</div>
<table class="cost"><tr><td>Precio</td><td><b>{cop(it['precio'])}</b>{ant}</td></tr>
<tr><td>Envío</td><td>{e(it['envioTxt'])}</td></tr>{imp}
<tr class="tot"><td>Total estimado</td><td>{total}</td></tr></table>
<div class="hist">{e(it.get('histDetalle'))}</div>
<a class="btn" href="{e(it['enlace'])}" target="_blank" rel="noopener">Ver oferta</a></div></article>"""


def main():
    nav, secciones, total = [], [], 0
    ahora = datetime.now(COL)
    hist = cargar_historial()
    descartadas = 0
    for clave, nombre, archivo, nota in TIENDAS:
        ruta = os.path.join(AQUI, archivo)
        if not os.path.exists(ruta):
            continue
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        vistos, items = set(), []
        for x in datos:
            if not (x.get("precio") and x.get("imagen") and x.get("calificacion") and x["calificacion"] >= MIN_CAL):
                continue
            if x["enlace"] in vistos:
                continue
            n = num_resenas(x.get("resenas"))
            if n is None or n < MIN_RESENAS:
                descartadas += 1
                continue
            vistos.add(x["enlace"])
            items.append(costos(x))
        if not items:
            continue
        registrar(hist, items, ahora)
        for x in items:
            x["histEtiqueta"], x["histClase"], x["histDetalle"] = analizar(hist[x["enlace"]], x["precio"], ahora)
        items.sort(key=lambda x: -(x.get("descuento") or 0))
        total += len(items)
        gratis = sum(1 for x in items if x["envioCosto"] == 0)
        nav.append(f'<a href="#{clave}">{nombre} <b>{len(items)}</b></a>')
        secciones.append(
            f'<section id="{clave}"><h2>{nombre} <small>{len(items)} ofertas · {gratis} con envío gratis</small></h2>'
            f'<p class="note">{e(nota)}</p><div class="grid">{"".join(tarjeta(x) for x in items)}</div></section>')
    nav.append('<a href="#otras">Otras tiendas</a>')
    secciones.append('<section id="otras"><h2>Tiendas que no se pueden leer automáticamente</h2><ul>' + "".join(
        f'<li><b>{e(n)}:</b> {e(m)} <a href="{u}" target="_blank" rel="noopener">Abrir ofertas</a></li>'
        for n, u, m in NO_DISPONIBLES) + "</ul></section>")

    os.makedirs(os.path.dirname(HISTORIAL), exist_ok=True)
    tmp = HISTORIAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, HISTORIAL)

    fecha = ahora.strftime("%d/%m/%Y %I:%M %p").lower()
    pagina = PLANTILLA.replace("{{FECHA}}", fecha).replace("{{TOTAL}}", str(total)) \
        .replace("{{MINRES}}", str(MIN_RESENAS)) \
        .replace("{{NAV}}", "".join(nav)).replace("{{SECCIONES}}", "".join(secciones))
    for destino in (os.path.join(RAIZ, "docs", "index.html"),
                    os.path.join(RAIZ, "reportes-blackfriday", "ofertas-blackfriday-colombia.html")):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            f.write(pagina)
    print("OK", total, "ofertas;", descartadas, f"descartadas por tener menos de {MIN_RESENAS} reseñas")


PLANTILLA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ofertas Black Friday Colombia</title>
<style>
:root{--bg:#f4f5f7;--tx:#1d2330;--mut:#6b7280;--acc:#e8590c;--ok:#15803d}
*{box-sizing:border-box}body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--tx)}
header{background:#111827;color:#fff;padding:20px 24px}header h1{margin:0 0 4px;font-size:22px}header p{margin:0;color:#cbd5e1;font-size:13px}
nav{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #e5e7eb;padding:10px 24px;display:flex;gap:14px;flex-wrap:wrap;align-items:center}
nav a{color:var(--acc);font-weight:600;text-decoration:none}nav a b{background:#fde7d9;border-radius:99px;padding:0 7px;font-size:12px}
.ctl{margin-left:auto;display:flex;gap:10px;flex-wrap:wrap;align-items:center;font-size:13px}.ctl input[type=search],.ctl select{padding:6px 8px;border:1px solid #d1d5db;border-radius:6px}
main{padding:20px 24px;max-width:1400px;margin:auto}section{margin-bottom:36px}h2{margin:0 0 4px}h2 small{color:var(--mut);font-weight:400;font-size:14px}
.note{color:var(--mut);font-size:13px;margin:4px 0 14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
.card{background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.1);display:flex;flex-direction:column}
.card.hide{display:none}
.card .img{display:flex;align-items:center;justify-content:center;height:200px;background:#fff;padding:10px}.card .img img{max-width:100%;max-height:100%;object-fit:contain}
.body{padding:12px;display:flex;flex-direction:column;gap:6px;flex:1}.body h3{font-size:14px;margin:0;line-height:1.3}.body h3 a{color:inherit;text-decoration:none}
.tags{display:flex;gap:6px;flex-wrap:wrap;min-height:20px}.tag{font-size:11px;font-weight:700;padding:2px 7px;border-radius:99px;color:#fff}
.off{background:#dc2626}.free{background:var(--ok)}.prime{background:#0ea5e9}.low{background:#7c3aed}.up{background:#9ca3af}.hist{font-size:12px;color:var(--mut)}
.rate{color:#b45309;font-weight:600;font-size:13px}.rate span{color:var(--mut);font-weight:400}
.cost{width:100%;border-collapse:collapse;font-size:13px}.cost td{padding:3px 0;border-bottom:1px dashed #e5e7eb}.cost td:last-child{text-align:right}
.cost s{color:var(--mut);font-size:12px}.tot td{border-bottom:0;padding-top:6px;font-size:14px}
.btn{margin-top:auto;text-align:center;background:var(--acc);color:#fff;padding:8px;border-radius:6px;text-decoration:none;font-weight:600}
footer{padding:16px 24px;color:var(--mut);font-size:12px;max-width:1400px;margin:auto}
</style></head><body>
<header><h1>Ofertas Black Friday · Colombia</h1><p>Actualizado el {{FECHA}} (hora Colombia). {{TOTAL}} ofertas con calificación de 4.0 o más y al menos {{MINRES}} reseñas. Se actualiza cada 6 horas.</p></header>
<nav>{{NAV}}<div class="ctl"><input type="search" id="q" placeholder="Buscar producto…">
<label><input type="checkbox" id="free"> Solo envío gratis</label><label><input type="checkbox" id="low"> Solo precio más bajo</label>
<select id="ord"><option value="desc">Mayor descuento</option><option value="total">Menor total</option><option value="cal">Mejor calificación</option></select></div></nav>
<main>{{SECCIONES}}</main>
<footer>El descuento es el que anuncia cada tienda. Las etiquetas "Precio más bajo registrado" y "Subió" comparan con los precios que esta página ha guardado en cada actualización, no con el historial completo de la tienda. "Total estimado" = precio + envío + importación cuando la tienda los muestra; si falta un dato dice "por confirmar". Precios, stock y envío cambian: confirma en el carrito antes de comprar.</footer>
<script>
const key={desc:c=>-c.dataset.desc,total:c=>+c.dataset.total,cal:c=>-c.dataset.cal};
const q=document.getElementById('q'),fr=document.getElementById('free'),lo=document.getElementById('low'),ord=document.getElementById('ord');
function filtrar(){const t=q.value.trim().toLowerCase();document.querySelectorAll('.card').forEach(c=>{c.classList.toggle('hide',(t&&!c.dataset.q.includes(t))||(fr.checked&&c.dataset.free!=='1')||(lo.checked&&c.dataset.low!=='1'))})}
q.oninput=filtrar;fr.onchange=filtrar;lo.onchange=filtrar;
ord.onchange=()=>document.querySelectorAll('.grid').forEach(g=>{[...g.children].sort((a,b)=>key[ord.value](a)-key[ord.value](b)).forEach(c=>g.appendChild(c))});
</script></body></html>"""

if __name__ == "__main__":
    main()
