'use strict';

// Trazos SVG por tema (de la maqueta, objeto ICONS).
const ICONS = {
  g: 'M7 6h10a4 4 0 014 4v4a3 3 0 01-5.2 2L14 14h-4l-1.8 2A3 3 0 013 14v-4a4 4 0 014-4zM7.5 10v3M6 11.5h3M16 10.5h.01M18 12.5h.01',
  d: 'M12 3a9 9 0 100 18 9 9 0 000-18zM5.6 5.6c3 2.5 3 10.3 0 12.8M18.4 5.6c-3 2.5-3 10.3 0 12.8M3 12h18',
  m: 'M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z',
  p: 'M12 21s-7-6.2-7-11a7 7 0 0114 0c0 4.8-7 11-7 11zM12 7.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z',
  a: 'M12 3a2 2 0 100 4 2 2 0 000-4zM5 15a2 2 0 100 4 2 2 0 000-4zM19 15a2 2 0 100 4 2 2 0 000-4zM12 7v4M12 11l-5.3 4.3M12 11l5.3 4.3M7 17h10',
  t: 'M8 7h8a1 1 0 011 1v8a1 1 0 01-1 1H8a1 1 0 01-1-1V8a1 1 0 011-1zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4',
  i: 'M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
  f: 'M3 17l6-6 4 4 8-8M15 7h6v6',
  c: 'M9 3h6M10 3v6L5 19a2 2 0 001.8 3h10.4A2 2 0 0019 19l-5-10V3M7.5 15h9'
};

// Tema → ícono, grupo de color (v verde, r rojo, n neutro) y descripción.
const TEMAS = {
  'Música': { ic: 'm', g: 'r', desc: 'Rock y metal' },
  'Videojuegos': { ic: 'g', g: 'v', desc: 'Xbox, Game Pass y lanzamientos' },
  'Ciencia': { ic: 'c', g: 'r', desc: 'Astronomía, arqueología y medicina' },
  'IA': { ic: 'a', g: 'v', desc: 'Modelos, redes neuronales y automatización' },
  'Tecnología': { ic: 't', g: 'v', desc: 'Ciberseguridad, robótica, chips y apps' },
  'Deportes': { ic: 'd', g: 'r', desc: 'Fútbol, NFL, NBA, tenis y F1' },
  'Economía': { ic: 'f', g: 'v', desc: 'Divisas, bolsa y cripto' },
  'Internacionales': { ic: 'i', g: 'n', desc: 'ONU, desastres naturales y demografía' },
  'Colombia': { ic: 'p', g: 'n', desc: 'Economía, ciencia, cultura e infraestructura' }
};

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const K_OCULTOS = 'gemtif.temasOcultos';
const K_GUARDADOS = 'gemtif.guardados';
const MAX_GUARDADOS = 200;

const estado = {
  datos: null,        // contenido de articulos.json
  cargando: false,
  error: false,
  tema: 'Todo',
  buscando: false,
  consulta: ''
};

// ---------- utilidades ----------

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function normalizar(s) {
  return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
}

function leer(clave, porDefecto) {
  try {
    const v = JSON.parse(localStorage.getItem(clave));
    return Array.isArray(v) ? v : porDefecto;
  } catch (e) {
    return porDefecto;
  }
}

function escribir(clave, valor) {
  try { localStorage.setItem(clave, JSON.stringify(valor)); } catch (e) { /* sin almacenamiento */ }
}

function icono(clave, tam, grosor) {
  return `<svg width="${tam}" height="${tam}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${grosor}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[clave] || ''}"/></svg>`;
}

function infoTema(nombre) {
  return TEMAS[nombre] || { ic: '', g: 'n', desc: '' };
}

function listaTemas() {
  return estado.datos ? estado.datos.temas : Object.keys(TEMAS);
}

function ocultos() { return leer(K_OCULTOS, []); }
function guardados() { return leer(K_GUARDADOS, []); }
function estaGuardado(id) { return guardados().some((a) => a.id === id); }

function hora(d) {
  const h = d.getHours();
  return `${h % 12 || 12}:${String(d.getMinutes()).padStart(2, '0')} ${h < 12 ? 'a.m.' : 'p.m.'}`;
}

function mismoDia(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function textoActualizado(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return '';
  const hoy = new Date();
  const ayer = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() - 1);
  let dia = `${d.getDate()} de ${MESES[d.getMonth()]}`;
  if (mismoDia(d, hoy)) dia = 'hoy';
  else if (mismoDia(d, ayer)) dia = 'ayer';
  return `${dia}, ${hora(d)}`;
}

function relativo(iso) {
  const min = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (isNaN(min)) return '';
  if (min < 60) return `hace ${Math.max(1, min)} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `hace ${h} h`;
  if (h < 48) return 'ayer';
  return `hace ${Math.floor(h / 24)} d`;
}

// ---------- piezas ----------

function cabecera(titulo, sub) {
  return `<header class="cab">
    <img class="logo" src="logo-gemtif.svg" width="46" height="46" alt="GEMTIF">
    <div class="cab-txt"><h1>${esc(titulo)}</h1><div class="sub">${esc(sub)}</div></div>
  </header>`;
}

function pildora(tema) {
  return `<span class="tag">${icono(infoTema(tema).ic, 14, 2.2)}${esc(tema)}</span>`;
}

function imagen(a) {
  return a.imagen && /^https:\/\//.test(a.imagen)
    ? `<img src="${esc(a.imagen)}" loading="lazy" referrerpolicy="no-referrer" alt="">`
    : '';
}

function enlaceSeguro(url) {
  return /^https?:\/\//.test(url || '') ? url : '#';
}

function marcador(a) {
  const on = estaGuardado(a.id);
  return `<button class="marcador" data-guardar="${esc(a.id)}" aria-pressed="${on}" aria-label="${on ? 'Quitar de guardados' : 'Guardar noticia'}">
    <svg width="20" height="20" viewBox="0 0 24 24" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>
  </button>`;
}

function meta(a) {
  return `<span class="meta">${esc(a.fuente)} · ${esc(relativo(a.fecha))}</span>`;
}

function tarjetaDestacada(a) {
  return `<article class="hero g-${infoTema(a.tema).g}">
    <a href="${esc(enlaceSeguro(a.enlace))}" target="_blank" rel="noopener noreferrer">
      <div class="media"><span class="insignia"><span></span>Destacado</span>${imagen(a)}</div>
      <div class="cuerpo">
        ${pildora(a.tema)}
        <h2>${esc(a.titulo)}</h2>
        ${a.extracto ? `<p class="extracto">${esc(a.extracto)}</p>` : ''}
        <div class="fila-meta">${meta(a)}</div>
      </div>
    </a>
    ${marcador(a)}
  </article>`;
}

function tarjetaCompacta(a) {
  return `<article class="compacta g-${infoTema(a.tema).g}">
    <a href="${esc(enlaceSeguro(a.enlace))}" target="_blank" rel="noopener noreferrer">
      <div class="txt">
        ${pildora(a.tema)}
        <h3>${esc(a.titulo)}</h3>
        ${a.extracto ? `<p class="extracto">${esc(a.extracto)}</p>` : ''}
        <div class="fila-meta">${meta(a)}</div>
      </div>
      <div class="media thumb">${imagen(a)}</div>
    </a>
    ${marcador(a)}
  </article>`;
}

function esqueletos() {
  return '<div class="esqueleto" aria-hidden="true"></div>'.repeat(3);
}

// ---------- Inicio ----------

function filtradas() {
  const fuera = ocultos();
  const q = normalizar(estado.consulta.trim());
  return estado.datos.articulos.filter((a) =>
    !fuera.includes(a.tema) &&
    (estado.tema === 'Todo' || a.tema === estado.tema) &&
    (!q || normalizar(`${a.titulo} ${a.extracto}`).includes(q))
  );
}

function chips() {
  const fuera = ocultos();
  const visibles = listaTemas().filter((t) => !fuera.includes(t));
  if (!visibles.includes(estado.tema)) estado.tema = 'Todo';
  return ['Todo', ...visibles].map((t) => {
    const ic = t === 'Todo' ? '' : icono(infoTema(t).ic, 16, 2.2);
    return `<button class="chip" data-tema="${esc(t)}" aria-pressed="${t === estado.tema}">${ic}${esc(t)}</button>`;
  }).join('');
}

function pintarFeed() {
  const feed = document.getElementById('feed');
  const linea = document.getElementById('estado');
  if (!feed) return;
  if (estado.error) {
    linea.hidden = true;
    feed.innerHTML = `<div class="vacio"><p>No se pudieron cargar las noticias.</p><button class="reintentar" data-accion="reintentar">Reintentar</button></div>`;
    return;
  }
  if (!estado.datos) {
    linea.hidden = true;
    feed.innerHTML = esqueletos();
    return;
  }
  const lista = filtradas();
  linea.hidden = false;
  linea.innerHTML = `<span class="punto" aria-hidden="true"></span>Actualizado ${esc(textoActualizado(estado.datos.generado))} · ${lista.length} noticias`;
  const destacada = lista.find((a) => a.imagen && !String(a.fuente).startsWith('Google Noticias')
    && !/en vivo|minuto a minuto/.test(normalizar(a.titulo))) || lista[0];
  feed.innerHTML = lista.length
    ? tarjetaDestacada(destacada) + lista.filter((a) => a !== destacada).map(tarjetaCompacta).join('')
    : '<div class="vacio">Sin noticias en este tema por ahora.</div>';
}

function pantallaInicio() {
  const lupa = `<button class="lupa" data-accion="buscar" aria-label="Buscar" aria-expanded="${estado.buscando}" aria-controls="busqueda">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
  </button>`;
  return `<header class="cab inicio"><h1 class="logo-h"><img src="logo-gemtif-horizontal.svg" width="159" height="60" alt="GEMTIF"></h1>${lupa}</header>` +
    `<div class="estado" id="estado" hidden></div>
    <div class="busqueda" id="busqueda" ${estado.buscando ? '' : 'hidden'}>
      <input type="search" id="consulta" aria-label="Buscar noticias" placeholder="Buscar noticias" autocomplete="off" value="${esc(estado.consulta)}">
    </div>
    <div class="chips sc" id="chips">${estado.datos ? chips() : ''}</div>
    <main class="main" id="feed"></main>`;
}

// ---------- Temas ----------

function pantallaTemas() {
  const fuera = ocultos();
  const filas = listaTemas().map((t) => {
    const info = infoTema(t);
    const on = !fuera.includes(t);
    return `<div class="fila-tema g-${info.g}">
      <span class="circulo">${icono(info.ic, 20, 2)}</span>
      <div class="cab-txt"><div class="nombre">${esc(t)}</div><div class="sub">${esc(info.desc)}</div></div>
      <button class="interruptor" role="switch" aria-checked="${on}" aria-label="${esc(t)}" data-interruptor="${esc(t)}">
        <span class="pista"><span class="perilla"></span></span>
      </button>
    </div>`;
  }).join('');
  const excl = ['Sensacionalismo', 'Violencia gratuita', 'Redes sociales y reels', 'Otros idiomas']
    .map((x) => `<span>${x}</span>`).join('');
  return cabecera('Temas', 'Elige qué ves en tu inicio') +
    `<main class="main temas">
      ${filas}
      <h2 class="seccion">Exclusiones</h2>
      <div class="pildoras">${excl}</div>
      <h2 class="seccion">Tono</h2>
      <div class="tono"><span class="punto" aria-hidden="true"></span><span>Sobrio, factual y constructivo</span></div>
    </main>`;
}

// ---------- Guardados ----------

function pantallaGuardados() {
  const lista = guardados();
  const cuerpo = lista.length
    ? lista.map(tarjetaCompacta).join('')
    : '<div class="vacio guardados">Toca el marcador en cualquier noticia para guardarla aquí.</div>';
  return cabecera('Guardados', 'Para leer con calma') + `<main class="main">${cuerpo}</main>`;
}

// ---------- navegación ----------

function ruta() {
  const r = location.hash.replace(/^#/, '') || '/';
  return ['/', '/temas', '/guardados'].includes(r) ? r : '/';
}

function pintar() {
  const r = ruta();
  const app = document.getElementById('app');
  if (r === '/temas') app.innerHTML = pantallaTemas();
  else if (r === '/guardados') app.innerHTML = pantallaGuardados();
  else { app.innerHTML = pantallaInicio(); pintarFeed(); }
  document.querySelectorAll('.nav a').forEach((a) => {
    if (a.dataset.ruta === r) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
}

// ---------- acciones ----------

function alternarGuardado(id, boton) {
  let lista = guardados();
  const ya = lista.some((a) => a.id === id);
  if (ya) {
    lista = lista.filter((a) => a.id !== id);
  } else {
    const nota = estado.datos && estado.datos.articulos.find((a) => a.id === id);
    if (!nota) return;
    lista.unshift(nota);
    lista = lista.slice(0, MAX_GUARDADOS);
  }
  escribir(K_GUARDADOS, lista);
  if (ruta() === '/guardados') { pintar(); return; }
  boton.setAttribute('aria-pressed', String(!ya));
  boton.setAttribute('aria-label', ya ? 'Guardar noticia' : 'Quitar de guardados');
}

document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.guardar) {
    alternarGuardado(b.dataset.guardar, b);
  } else if (b.dataset.tema) {
    estado.tema = b.dataset.tema;
    document.querySelectorAll('#chips .chip').forEach((c) => c.setAttribute('aria-pressed', String(c === b)));
    pintarFeed();
  } else if (b.dataset.interruptor) {
    const t = b.dataset.interruptor;
    const fuera = ocultos();
    const on = !fuera.includes(t);
    escribir(K_OCULTOS, on ? [...fuera, t] : fuera.filter((x) => x !== t));
    b.setAttribute('aria-checked', String(!on));
  } else if (b.dataset.accion === 'buscar') {
    estado.buscando = !estado.buscando;
    if (!estado.buscando) estado.consulta = '';
    const caja = document.getElementById('busqueda');
    caja.hidden = !estado.buscando;
    b.setAttribute('aria-expanded', String(estado.buscando));
    const input = document.getElementById('consulta');
    if (estado.buscando) input.focus(); else { input.value = ''; pintarFeed(); }
  } else if (b.dataset.accion === 'reintentar') {
    cargar();
  }
});

document.addEventListener('input', (e) => {
  if (e.target.id !== 'consulta') return;
  estado.consulta = e.target.value;
  pintarFeed();
});

// Si la imagen no carga, se quita y queda el degradado del grupo.
document.addEventListener('error', (e) => {
  if (e.target.tagName === 'IMG') e.target.remove();
}, true);

window.addEventListener('hashchange', () => { pintar(); window.scrollTo(0, 0); });

async function cargar() {
  estado.error = false;
  pintarFeed();
  try {
    const r = await fetch('data/articulos.json', { cache: 'no-cache' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.datos = await r.json();
  } catch (err) {
    console.error('No se pudo cargar articulos.json:', err);
    estado.error = true;
  }
  pintar();
}

pintar();
cargar();
