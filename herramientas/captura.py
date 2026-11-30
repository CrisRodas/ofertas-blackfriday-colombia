"""Captura de pantalla de una página (por defecto docs/index.html) para revisarla."""
import asyncio
import os
import pathlib
import sys

from cdp import Navegador


async def main():
    url = sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(
        os.path.dirname(os.path.abspath(__file__)), "..", "docs", "index.html").resolve().as_uri()
    salida = sys.argv[2] if len(sys.argv) > 2 else "captura.png"
    async with Navegador() as nav:
        p = await nav.nueva()
        await p.ir(url, 8)
        await p.captura(salida)
        print("imágenes cargadas:", await p.js(
            "[...document.images].slice(0,40).filter(i=>i.complete&&i.naturalWidth>0).length"), "de 40 primeras")


asyncio.run(main())
