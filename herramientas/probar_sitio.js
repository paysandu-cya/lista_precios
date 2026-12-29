#!/usr/bin/env node
/* Abre index.html en un navegador de verdad y revisa que se vea bien, antes de publicar.

Uso: node herramientas/probar_sitio.js [--fotos CARPETA]
--fotos: guarda capturas del sitio en esa carpeta (que no sea la del repositorio).
Imprime un JSON con "ok" y "fallas". Sale con código 1 si algo está mal: en ese caso, no publicar.
Sale con código 2 si no se pudo hacer la prueba. Necesita playwright con Chromium.
*/
const http = require('http'), fs = require('fs'), path = require('path');
const RAIZ = path.resolve(__dirname, '..');
const TAMANOS = [['celular chico', 320, 640], ['celular', 390, 800], ['computadora', 1280, 800]];

function playwright() {
  const lugares = ['playwright'];
  try { lugares.push(path.join(require('child_process').execSync('npm root -g').toString().trim(), 'playwright')); } catch {}
  for (const l of lugares) try { return require(l); } catch {}
  throw new Error('No encuentro playwright');
}

const TIPOS = { '.html': 'text/html; charset=utf-8', '.jpg': 'image/jpeg', '.png': 'image/png' };
const servidor = http.createServer((q, r) => {
  const f = path.join(RAIZ, decodeURIComponent(new URL(q.url, 'http://x').pathname).replace(/\/$/, '/index.html'));
  if (!f.startsWith(RAIZ + path.sep) || !fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { 'content-type': TIPOS[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(r);
});

// Corre dentro de la página: compara lo que se ve con los datos (D) y mide las tarjetas.
function revisar() {
  const mal = [], falla = t => mal.push(t), cods = new Set(), nombres = Object.fromEntries(D.rubros);
  for (const [k, c, n, p, u] of D.p) {
    if (cods.has(c)) falla(`${n}: código ${c} repetido`);
    cods.add(c);
    if (!nombres[k]) falla(`${n}: la sección "${k}" no existe`);
    if (!n || !n.trim()) falla(`código ${c}: sin nombre`);
    if (p !== null && !(Number.isInteger(p) && p >= 10 && p <= 20000)) falla(`${n}: precio raro (${p})`);
    if (!['kg', 'g', 'u'].includes(u)) falla(`${n}: unidad rara (${u})`);
  }
  const cards = [...document.querySelectorAll('.card')];
  if (cards.length !== D.p.length) falla(`se ven ${cards.length} productos y tendrían que ser ${D.p.length}`);
  for (const [k, titulo] of D.rubros) {
    const suyos = D.p.filter(p => p[0] === k), s = document.getElementById('r-' + k);
    if (!suyos.length) continue;
    if (!s) { falla(`no se ve la sección ${titulo}`); continue; }
    const enPantalla = [...s.querySelectorAll('.card')];
    suyos.forEach((p, i) => {
      const c = enPantalla[i], ver = x => c.querySelector(x)?.textContent.trim() || '';
      if (!c || ver('h3') !== p[2]) return falla(`${p[2]}: no aparece en su lugar en ${titulo}`);
      const n = p[3] === null ? null : p[4] === 'g' ? p[3] / 10 : p[3];
      const espera = n === null ? 'Consultar precio' : '$ ' + n.toLocaleString('es-UY', { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 });
      if (ver('.precio b, .precio .c') !== espera) falla(`${p[2]}: muestra "${ver('.precio b, .precio .c')}" y tendría que ser "${espera}"`);
      if (n !== null && ver('.precio small') !== { kg: '/kg', g: '/100g', u: 'por unidad' }[p[4]]) falla(`${p[2]}: unidad mal mostrada ("${ver('.precio small')}")`);
    });
  }
  const caja = e => e.getBoundingClientRect(), dentro = (a, b) => a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;
  cards.forEach((c, i) => {
    const n = c.querySelector('h3')?.textContent || `tarjeta ${i + 1}`, r = caja(c), f = c.querySelector('.foto');
    if (r.width < 200 || r.height < 80 || r.height > 400) falla(`${n}: tarjeta de tamaño raro (${Math.round(r.width)} x ${Math.round(r.height)})`);
    if (r.left < 0 || r.right > innerWidth + 1) falla(`${n}: la tarjeta se sale de la pantalla`);
    for (const e of c.querySelectorAll('.foto, h3, .precio b, .precio small, .precio .c, .det')) {
      const t = caja(e);
      if (!t.width || !t.height) falla(`${n}: hay una parte de la tarjeta que no se ve`);
      else if (!dentro(t, r) || e.scrollWidth > e.clientWidth + 1 && e.clientWidth) falla(`${n}: hay algo que se sale de la tarjeta`);
    }
    if (!f) falla(`${n}: sin lugar para la foto`);
    else if (Math.abs(caja(f).width - caja(f).height) > 2) falla(`${n}: la foto no queda cuadrada`);
    const s = cards[i + 1] && caja(cards[i + 1]);
    if (s && s.top < r.bottom - 1 && s.left < r.right - 1 && s.bottom > r.top + 1 && s.right > r.left + 1) falla(`${n}: la tarjeta se pisa con la siguiente`);
  });
  if (document.documentElement.scrollWidth > innerWidth) falla('la página se mueve de costado');
  const promos = document.querySelectorAll('#pista .slide').length;
  if (promos !== D.promo.length) falla(`se ven ${promos} promociones y tendrían que ser ${D.promo.length}`);
  if (!document.querySelector('a[href="tel:+59824004556"]')) falla('falta el botón para llamar');
  return mal;
}

async function main() {
  const i = process.argv.indexOf('--fotos'), fotos = i > 0 ? process.argv[i + 1] : null;
  const fallas = new Set();
  await new Promise(ok => servidor.listen(0, '127.0.0.1', ok));
  const base = `http://127.0.0.1:${servidor.address().port}/`;
  const nav = await playwright().chromium.launch({ args: ['--no-proxy-server'] });
  try {
    for (const [nombre, width, height] of TAMANOS) {
      const anota = t => fallas.add(`En ${nombre}: ${t}`);
      const pag = await nav.newPage({ viewport: { width, height }, reducedMotion: 'reduce' });
      pag.on('pageerror', e => anota(`error en la página (${e.message})`));
      // solo se prueba lo propio: las letras de Google no dependen de nosotros
      await pag.route('**/*', r => r.request().url().startsWith(base) ? r.continue() : r.abort());
      await pag.goto(base);
      if (!await pag.evaluate(() => typeof D !== 'undefined' && !!document.querySelector('.card'))) { anota('no se ve ningún producto'); continue; }
      (await pag.evaluate(revisar)).forEach(anota);
      const rotas = await pag.evaluate(async () => {
        const urls = new Set([...document.querySelectorAll('img')].map(x => x.src).concat(Object.values(IMG).map(x => new URL(x, location).href)));
        const r = await Promise.all([...urls].map(u => new Promise(ok => { const x = new Image(); x.onload = () => ok(x.naturalWidth ? null : u); x.onerror = () => ok(u); x.src = u; })));
        return r.filter(Boolean).map(u => u.split('/').pop());
      });
      rotas.forEach(f => anota(`no carga la foto ${f}`));
      if (fotos) {
        fs.mkdirSync(fotos, { recursive: true });
        await pag.screenshot({ path: path.join(fotos, `${nombre.replace(' ', '-')}.png`) });
      }
      const primero = await pag.evaluate(() => D.p[0][2]);
      await pag.fill('#q', primero);
      if (!(await pag.locator('.card h3').allTextContents()).includes(primero)) anota('el buscador no encuentra un producto que existe');
      await pag.click('#qx');
      if (await pag.locator('.card').count() !== await pag.evaluate(() => D.p.length)) anota('al borrar la búsqueda no vuelven todos los productos');
      await pag.click('#menu');
      const ultima = await pag.evaluate(() => D.p[D.p.length - 1][0]);
      await pag.click(`#rubrosL [data-k="${ultima}"]`);
      await pag.waitForTimeout(400);
      if (!await pag.evaluate(k => { const y = document.getElementById('r-' + k).getBoundingClientRect().top; return y > 0 && y < innerHeight; }, ultima)) anota('el menú de secciones no lleva a la sección');
      if (await pag.evaluate(() => D.promo.length)) {
        await pag.click('#inicio');
        await pag.locator('.slide').first().click();
        if (!await pag.evaluate(() => document.getElementById('ficha').open)) anota('no se abre el detalle de la promoción');
      }
      await pag.close();
    }
  } finally { await nav.close(); servidor.close(); }
  console.log(JSON.stringify({ ok: !fallas.size, fallas: [...fallas] }, null, 1));
  process.exitCode = fallas.size ? 1 : 0;
}

main().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(2); });
