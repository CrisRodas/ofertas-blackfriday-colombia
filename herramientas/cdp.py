"""Control mínimo de Microsoft Edge por Chrome DevTools Protocol, sin Node.js.

Uso:
    async with Navegador() as nav:
        pag = await nav.nueva()
        await pag.ir("https://...")
        datos = await pag.js("document.title")
"""
import asyncio
import base64
import itertools
import json
import os
import shutil
import socket
import subprocess
import tempfile
import urllib.request

import websockets

EDGE = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/microsoft-edge",
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")


def _puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Pagina:
    def __init__(self, ws):
        self.ws = ws
        self.ids = itertools.count(1)
        self.pend = {}
        self.lector = asyncio.create_task(self._leer())

    async def _leer(self):
        try:
            async for m in self.ws:
                d = json.loads(m)
                f = self.pend.pop(d.get("id"), None)
                if f and not f.done():
                    f.set_result(d)
        except Exception:
            pass

    async def cmd(self, metodo, timeout=60, **params):
        i = next(self.ids)
        f = asyncio.get_running_loop().create_future()
        self.pend[i] = f
        await self.ws.send(json.dumps({"id": i, "method": metodo, "params": params}))
        r = await asyncio.wait_for(f, timeout)
        if "error" in r:
            raise RuntimeError(f"{metodo}: {r['error']}")
        return r.get("result", {})

    async def ir(self, url, espera=5):
        await self.cmd("Page.navigate", url=url)
        await asyncio.sleep(espera)

    async def js(self, expr, timeout=60):
        r = await self.cmd("Runtime.evaluate", timeout=timeout, expression=expr,
                           returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("text", "error JS") + " " +
                               str(r["exceptionDetails"].get("exception", {}).get("description", ""))[:300])
        return r.get("result", {}).get("value")

    async def bajar(self, veces=10, paso=1500, pausa=0.8):
        for _ in range(veces):
            await self.js(f"window.scrollBy(0,{paso})")
            await asyncio.sleep(pausa)

    async def captura(self, ruta):
        r = await self.cmd("Page.captureScreenshot", format="png")
        with open(ruta, "wb") as f:
            f.write(base64.b64decode(r["data"]))

    async def cerrar(self):
        self.lector.cancel()
        await self.ws.close()


class Navegador:
    def __init__(self, headless=True):
        self.headless = headless

    async def __aenter__(self):
        exe = next((p for p in [os.environ.get("BROWSER_PATH")] + EDGE if p and os.path.exists(p)), None)
        if not exe:
            raise RuntimeError("No se encontró Edge/Chrome")
        self.dir = tempfile.mkdtemp(prefix="cdp-")
        self.puerto = _puerto_libre()
        args = [exe, f"--remote-debugging-port={self.puerto}", f"--user-data-dir={self.dir}",
                "--no-first-run", "--no-default-browser-check", "--window-size=1400,1000",
                "--lang=es-CO", f"--user-agent={UA}",
                "--disable-blink-features=AutomationControlled"]
        if self.headless:
            args.append("--headless=new")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.puerto}/json/version", timeout=1)
                break
            except Exception:
                await asyncio.sleep(0.5)
        return self

    async def nueva(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.puerto}/json/new?about:blank", method="PUT")
        info = json.loads(urllib.request.urlopen(req, timeout=10).read())
        ws = await websockets.connect(info["webSocketDebuggerUrl"], max_size=50_000_000, open_timeout=30)
        p = Pagina(ws)
        p.target = info["id"]
        await p.cmd("Page.enable")
        await p.cmd("Runtime.enable")
        await p.cmd("Page.addScriptToEvaluateOnNewDocument",
                    source="Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        return p

    async def cerrar_pagina(self, p):
        await p.cerrar()
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.puerto}/json/close/{p.target}", timeout=5)
        except Exception:
            pass

    async def __aexit__(self, *a):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.dir, ignore_errors=True)
