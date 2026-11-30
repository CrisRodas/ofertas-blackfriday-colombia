"""Resumen de docs/index.html: ofertas por tienda y chequeos básicos."""
import os
import re

ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "index.html")
s = open(ruta, encoding="utf-8").read()
for t in ["amazon", "falabella", "alkosto", "ktronix", "homecenter"]:
    m = re.search(r'<section id="' + t + r'"><h2>[^<]*<small>([^<]*)', s)
    print(f"{t:11} {m.group(1) if m else 'sin sección'}")
print("tarjetas:", s.count("<article"), "| imágenes vacías:", s.count('src=""'),
      "| etiquetas de historial:", len(re.findall(r'class="tag (low|up)"', s)))
