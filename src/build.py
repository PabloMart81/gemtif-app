"""Lee los feeds de config/feeds.json, aplica exclusiones y genera docs/data/articulos.json."""

import hashlib
import html
import json
import re
import socket
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser

RAIZ = Path(__file__).resolve().parent.parent
ZONA = ZoneInfo("America/Bogota")
MAX_POR_TEMA = 15
MAX_POR_FUENTE = 6  # por fuente dentro de cada tema
MAX_POR_FUENTE_GOOGLE = 3  # por fuente de Google Noticias dentro de cada tema
MAX_AUDITORIA = 40
MAX_RESUMEN = 280
MAX_DIAS = 7  # notas más antiguas se descartan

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


def es_https(url):
    return isinstance(url, str) and url.startswith("https://")


def imagen_de(entrada):
    """Primera URL https de imagen: media_thumbnail, media_content, enclosure, <img> del resumen."""
    for m in entrada.get("media_thumbnail") or []:
        if es_https(m.get("url")):
            return m["url"]
    for m in entrada.get("media_content") or []:
        es_imagen = m.get("medium") == "image" or (m.get("type") or "").startswith("image/")
        if es_imagen and es_https(m.get("url")):
            return m["url"]
    for e in entrada.get("enclosures") or []:
        if (e.get("type") or "").startswith("image/") and es_https(e.get("href")):
            return e["href"]
    for src in re.findall(r"<img[^>]+src=[\"']([^\"']+)", entrada.get("summary") or "", re.I):
        src = html.unescape(src)
        if es_https(src):
            return src
    return None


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
        "excepciones": exclusiones.get("excepciones_por_tema", {}),
        "solo_en_tema": {tema: patrones_de(palabras, [])
                         for tema, palabras in exclusiones.get("solo_en_tema", {}).items()},
        "orden": temas["orden"],
        "prioritarios": temas.get("prioritarios", {}),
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
    normal = normalizar(texto)
    palabra = next((p for p, patron in reglas["excluir"]
                    if feed["tema"] not in reglas["excepciones"].get(p, []) and patron.search(normal)), None)
    if palabra:
        return "EXCLUIDA", palabra
    palabra = palabra_excluida(texto, reglas["solo_en_tema"].get(feed["tema"], []))
    if palabra:
        return "EXCLUIDA", palabra
    if feed["filtro"] == "ninguno":
        return "TEMA", feed["tema"]
    coinciden = [t for t in reglas["orden"] if palabra_excluida(texto, reglas["temas"].get(t, []))]
    # un tema prioritario solo cuenta en fuentes de los temas de su lista
    coinciden = [t for t in coinciden
                 if t not in reglas["prioritarios"] or feed["tema"] in reglas["prioritarios"][t]]
    if feed.get("solo_tema"):  # solo el tema de la fuente o un prioritario permitido
        coinciden = [t for t in coinciden if t == feed["tema"] or t in reglas["prioritarios"]]
    if not coinciden:
        return "DESCARTADA", "sin tema"
    prioritario = next((t for t in reglas["prioritarios"] if t in coinciden), None)
    if prioritario:
        return "TEMA", prioritario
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
        if fecha < datetime.now(ZONA) - timedelta(days=MAX_DIAS):
            stats["descartadas"] += 1
            stats["antiguas"] += 1
            auditoria["DESCARTADA"].append((fecha, f"DESCARTADA [antigua] {titulo}"))
            continue
        tipo, valor = clasificar(titulo, resumen, link, feed, reglas)
        if tipo != "TEMA":
            stats["excluidas" if tipo == "EXCLUIDA" else "descartadas"] += 1
            auditoria[tipo].append((fecha, f"{tipo} [{valor}] {titulo}"))
            continue
        google = "news.google.com" in feed["url"]
        vaciado = repite_titulo(titulo, resumen, google)
        stats["extractos_vacios"] += vaciado
        items.append({
            "titulo": titulo,
            "link": link,
            "fecha": fecha,
            "resumen": "" if vaciado else resumen,
            "vaciado": vaciado,
            "feed": nombre,
            "tema": valor,
            "google": google,
            "imagen": imagen_de(entrada),
            "max": feed.get("max"),
        })
    return items


def repite_titulo(titulo, resumen, google):
    """True si el resumen normalizado es igual al título o empieza por él.
    En Google Noticias el título trae el sufijo " - Fuente" y el resumen no: se quita del título."""
    t = re.sub(r"\s+", " ", normalizar(titulo)).strip()
    if google:
        t = t.rsplit(" - ", 1)[0]
    r = re.sub(r"\s+", " ", normalizar(resumen)).strip()
    return bool(t) and r.startswith(t)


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
        tope = item["max"] or (MAX_POR_FUENTE_GOOGLE if item["google"] else MAX_POR_FUENTE)
        if por_fuente.get(item["feed"], 0) >= tope:
            continue
        por_fuente[item["feed"]] = por_fuente.get(item["feed"], 0) + 1
        elegidos.append(item)
        if len(elegidos) == MAX_POR_TEMA:
            break
    return elegidos


def articulo(item):
    return {
        "id": hashlib.sha1(item["link"].encode("utf-8")).hexdigest()[:10],
        "titulo": item["titulo"],
        "extracto": item["resumen"],
        "enlace": item["link"],
        "fuente": item["feed"],
        "tema": item["tema"],
        "fecha": item["fecha"].isoformat(),
        "imagen": item["imagen"],
    }


def main():
    feeds = json.loads((RAIZ / "config/feeds.json").read_text(encoding="utf-8"))
    reglas = cargar_reglas()

    por_tema = {t: [] for t in reglas["orden"]}
    tabla = []
    auditoria = {"EXCLUIDA": [], "DESCARTADA": []}
    for feed in feeds:
        stats = {"leidas": 0, "sin_fecha": 0, "excluidas": 0, "descartadas": 0,
                 "antiguas": 0, "extractos_vacios": 0}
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

    todas = sorted((i for items in temas.values() for i in items), key=lambda i: i["fecha"], reverse=True)
    datos = {
        "generado": datetime.now(ZONA).replace(microsecond=0).isoformat(),
        "temas": reglas["orden"],
        "articulos": [articulo(i) for i in todas],
    }
    salida = RAIZ / "docs/data/articulos.json"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")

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
    antiguas = {feed["nombre"]: s["antiguas"] for feed, s in tabla if s["antiguas"]}
    print(f"\nDescartadas por antigua (más de {MAX_DIAS} días): {sum(antiguas.values())}")
    for nombre, n in sorted(antiguas.items(), key=lambda par: -par[1]):
        print(f"  {nombre}: {n}")
    print(f"Extractos vaciados (repiten el título): {sum(s['extractos_vacios'] for _, s in tabla)} "
          f"clasificadas, {sum(i['vaciado'] for i in todas)} publicadas")
    print(f"\nEscrito: {salida.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
