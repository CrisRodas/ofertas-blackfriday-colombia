const { chromium } = require('playwright-core');
const fs=require('fs'); const FX=Number(process.env.TRM)||3600;
const d=require('./amazon.json');
(async () => {
  const b = await chromium.launch({executablePath:'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',headless:true});
  const ctx = await b.newContext({locale:'es-CO',viewport:{width:1400,height:1000}});
  for (const it of d) {
    const p = await ctx.newPage();
    try {
      await p.goto(it.enlace,{waitUntil:'domcontentloaded',timeout:30000});
      await p.waitForTimeout(5000);
      const t = await p.evaluate(()=>document.body.innerText);
      const lines = t.split('\n').map(l=>l.trim());
      const ship = lines.map(l=>l.normalize('NFC').replace(/\u00a0/g,' ')).find(l=>/(cargos de importaci|env.o a Colombia|env.o GRATIS)/i.test(l) && l.length<220);
      const deliv = lines.find(l=>/^Entrega/i.test(l) && l.length<200);
      it.envio = ship||null; it.entrega = deliv||null;
      const m = ship && ship.match(/COP\s?([\d.,]+)\s+de env/); const u = ship && ship.match(/US\$\s?([\d.,]+)\s+de env/); if(u){it.envioUSD=Number(u[1].replace(/,/g,''));}
      it.envioCosto = u ? Math.round(Number(u[1].replace(/,/g,''))*FX) : m ? Number(m[1].replace(/,/g,'')) : (ship && /gratis/i.test(ship) ? 0 : null);
      it.importacion = ship ? (/Sin cargos de importaci/i.test(ship) ? 'Sin cargos de importación' : (ship.match(/cargos? de importaci[^.]*/i)||[null])[0]) : null;
      it.prime = /Prime entrega gratis|Entrega GRATIS/i.test(t) && /Prime/i.test(deliv||'') ;
    } catch(e){ it.envio=null; }
    await p.close();
  }
  fs.writeFileSync('amazon.json', JSON.stringify(d,null,1));
  console.log(d.map(x=>`${x.nombre.slice(0,40)} | ${x.precio} | ${x.envioCosto} | ${x.envio}`).join('\n'));
  await b.close();
})();



