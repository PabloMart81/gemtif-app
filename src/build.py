"""Lee los feeds de config/feeds.json, aplica exclusiones y genera docs/index.html."""

import html
import json
import re
import socket
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser

RAIZ = Path(__file__).resolve().parent.parent
ZONA = ZoneInfo("America/Bogota")
MAX_POR_TEMA = 15
MAX_POR_FUENTE = 6  # por fuente dentro de cada tema
MAX_AUDITORIA = 40
MAX_RESUMEN = 280
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

socket.setdefaulttimeout(30)  # evita que un feed colgado bloquee el build


def normalizar(texto):
    """Minúsculas y sin tildes, para comparar palabras."""
    sin_tildes = unicodedata.normalize("NFD", texto)
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    return sin_tildes.lower()


def texto_plano(fragmento):
    """Quita etiquetas HTML, decodifica entidades y recorta a MAX_RESUMEN."""
    texto = re.sub(r"<[^>]+>", " ", fragmento or "")
    texto = html.unescape(texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    texto = re.sub(r" ([.,;:!?)])", r"\1", texto)  # espacio que dejan las etiquetas quitadas
    if len(texto) > MAX_RESUMEN:
        texto = texto[: MAX_RESUMEN - 1].rstrip() + "…"
    return texto


def fecha_corta(fecha):
    return f"{fecha.day} {MESES[fecha.month - 1]} {fecha.year}, {fecha:%H:%M}"


def patrones_de(raices, exactas):
    """Raíces coinciden por prefijo; exactas, como palabra completa."""
    patrones = [(p, re.compile(rf"\b{re.escape(normalizar(p))}\w*")) for p in raices]
    patrones += [(p, re.compile(rf"\b{re.escape(normalizar(p))}\b")) for p in exactas]
    return patrones


def palabra_excluida(texto, patrones):
    normal = normalizar(texto)
    for palabra, patron in patrones:
        if patron.search(normal):
            return palabra
    return None


def cargar_reglas():
    exclusiones = json.loads((RAIZ / "config/exclusiones.json").read_text(encoding="utf-8"))
    temas = json.loads((RAIZ / "config/temas.json").read_text(encoding="utf-8"))
    return {
        "excluir": patrones_de(exclusiones.get("palabras", []), exclusiones.get("palabras_exactas", [])),
        "excluir_url": exclusiones.get("excluir_url", []),
        "orden": temas["orden"],
        "temas": {
            nombre: patrones_de(t.get("incluir", []), t.get("incluir_exactas", []))
            for nombre, t in temas["temas"].items()
            if not nombre.startswith("_")
        },
    }


def clasificar(titulo, resumen, link, feed, reglas):
    """Devuelve ("EXCLUIDA", motivo), ("DESCARTADA", "sin tema") o ("TEMA", nombre)."""
    fragmento = next((f for f in reglas["excluir_url"] if f in link), None)
    if not link.startswith(("http://", "https://")):
        return "EXCLUIDA", "enlace"
    if fragmento:
        return "EXCLUIDA", f"url:{fragmento}"
    texto = f"{titulo} {resumen}"
    palabra = palabra_excluida(texto, reglas["excluir"])
    if palabra:
        return "EXCLUIDA", palabra
    if feed["filtro"] == "ninguno":
        return "TEMA", feed["tema"]
    coinciden = [t for t in reglas["orden"] if palabra_excluida(texto, reglas["temas"].get(t, []))]
    if not coinciden:
        return "DESCARTADA", "sin tema"
    return "TEMA", feed["tema"] if feed["tema"] in coinciden else coinciden[0]


def leer_feed(feed, reglas, stats, auditoria):
    nombre = feed["nombre"]
    try:
        datos = feedparser.parse(feed["url"])
    except Exception as error:  # feedparser casi nunca lanza, pero por si acaso
        print(f"FALLO {nombre}: {error}")
        return []
    if not datos.entries:
        motivo = datos.get("bozo_exception") or f"sin entradas (HTTP {datos.get('status', '?')})"
        print(f"FALLO {nombre}: {motivo}")
        return []

    items = []
    for entrada in datos.entries:
        stats["leidas"] += 1
        tupla = entrada.get("published_parsed") or entrada.get("updated_parsed")
        if not tupla:
            stats["sin_fecha"] += 1
            continue
        titulo = texto_plano(entrada.get("title", ""))
        resumen = texto_plano(entrada.get("summary", ""))
        link = entrada.get("link", "")
        fecha = datetime(*tupla[:6], tzinfo=timezone.utc).astimezone(ZONA)
        tipo, valor = clasificar(titulo, resumen, link, feed, reglas)
        if tipo != "TEMA":
            stats["excluidas" if tipo == "EXCLUIDA" else "descartadas"] += 1
            auditoria[tipo].append((fecha, f"{tipo} [{valor}] {titulo}"))
            continue
        items.append({
            "titulo": titulo,
            "link": link,
            "fecha": fecha,
            "resumen": resumen,
            "feed": nombre,
            "tema": valor,
            "google": "news.google.com" in feed["url"],
        })
    return items


def clave_titulo(item):
    """Título normalizado; en Google Noticias se quita el sufijo " - Fuente"."""
    titulo = normalizar(item["titulo"])
    if item["google"]:
        titulo = re.sub(r"\s+-\s+[^-]+$", "", titulo)
    return re.sub(r"\s+", " ", titulo).strip()


def seleccionar(items):
    """Quita duplicados por título, ordena por fecha y aplica los topes por tema y por fuente."""
    items = sorted(items, key=lambda i: i["fecha"], reverse=True)
    vistos, por_fuente, elegidos = set(), {}, []
    for item in items:
        clave = clave_titulo(item)
        if clave in vistos:
            continue
        vistos.add(clave)
        if por_fuente.get(item["feed"], 0) >= MAX_POR_FUENTE:
            continue
        por_fuente[item["feed"]] = por_fuente.get(item["feed"], 0) + 1
        elegidos.append(item)
        if len(elegidos) == MAX_POR_TEMA:
            break
    return elegidos


def render(temas, generado):
    e = html.escape
    bloques = []
    for tema, items in temas.items():
        lis = "\n".join(
            f'<li><a href="{e(i["link"])}" target="_blank" rel="noopener">{e(i["titulo"])}</a>'
            f'<div class="meta">{e(i["feed"])} · {fecha_corta(i["fecha"])}</div>'
            f'<p>{e(i["resumen"])}</p></li>'
            for i in items
        )
        bloques.append(f"<section><h2>{e(tema)}</h2>\n<ul>\n{lis}\n</ul></section>")
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Noticias</title>
<style>
body {{ margin: 0; background: #fafafa; color: #111; font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
main {{ max-width: 720px; margin: 0 auto; padding: 16px; }}
h1 {{ margin: 0 0 4px; font-size: 1.6rem; }}
.generado {{ margin: 0 0 24px; color: #444; font-size: .9rem; }}
h2 {{ margin: 32px 0 8px; padding-bottom: 4px; border-bottom: 2px solid #111; font-size: 1.25rem; }}
ul {{ list-style: none; margin: 0; padding: 0; }}
li {{ padding: 12px 0; border-bottom: 1px solid #ddd; }}
li a {{ color: #0b3d91; font-weight: 600; text-decoration: none; }}
li a:hover {{ text-decoration: underline; }}
.meta {{ color: #444; font-size: .85rem; margin-top: 2px; }}
li p {{ margin: 6px 0 0; }}
</style>
</head>
<body>
<main>
<h1>Noticias</h1>
<p class="generado">Generado: {fecha_corta(generado)} (hora de Bogotá)</p>
{chr(10).join(bloques)}
</main>
</body>
</html>
"""


def main():
    feeds = json.loads((RAIZ / "config/feeds.json").read_text(encoding="utf-8"))
    reglas = cargar_reglas()

    por_tema = {t: [] for t in reglas["orden"]}
    tabla = []
    auditoria = {"EXCLUIDA": [], "DESCARTADA": []}
    for feed in feeds:
        stats = {"leidas": 0, "sin_fecha": 0, "excluidas": 0, "descartadas": 0}
        for item in leer_feed(feed, reglas, stats, auditoria):
            por_tema.setdefault(item["tema"], []).append(item)
        tabla.append((feed, stats))

    temas = {}
    publicadas = {feed["nombre"]: 0 for feed, _ in tabla}
    for tema, items in por_tema.items():
        elegidos = seleccionar(items)
        if elegidos:
            temas[tema] = elegidos
        for i in elegidos:
            publicadas[i["feed"]] += 1

    salida = RAIZ / "docs/index.html"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(render(temas, datetime.now(ZONA)), encoding="utf-8")

    print()
    print("nombre | tema | leídas | sin fecha | excluidas | descartadas | publicadas")
    for feed, s in tabla:
        print(f"{feed['nombre']} | {feed['tema']} | {s['leidas']} | {s['sin_fecha']} | "
              f"{s['excluidas']} | {s['descartadas']} | {publicadas[feed['nombre']]}")
    for tipo, lineas in auditoria.items():
        lineas.sort(key=lambda par: par[0], reverse=True)
        print(f"\n{tipo} — {min(len(lineas), MAX_AUDITORIA)} más recientes de {len(lineas)}:")
        for _, linea in lineas[:MAX_AUDITORIA]:
            print(linea)
    print(f"\nEscrito: {salida.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
