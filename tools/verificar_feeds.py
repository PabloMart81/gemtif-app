"""Verifica los feeds de config/candidatos.json y escribe en consola una tabla Markdown por tema."""

import json
import socket
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser

RAIZ = Path(__file__).resolve().parent.parent
ZONA = ZoneInfo("America/Bogota")
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

socket.setdefaulttimeout(30)


def celda(texto):
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def recortar(texto, n=70):
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def verificar(url, ahora):
    try:
        d = feedparser.parse(url)
    except Exception as error:
        return {"estado": f"FALLO {type(error).__name__}: {error}"}
    status = d.get("status")
    if status and status >= 400:
        estado = f"FALLO HTTP {status}"
    elif d.entries:
        estado = "OK"
    elif d.get("bozo"):
        error = d.get("bozo_exception")
        estado = f"FALLO {type(error).__name__}: {error}"
    else:
        estado = "SIN ENTRADAS"

    fechas = [t for e in d.entries if (t := e.get("published_parsed") or e.get("updated_parsed"))]
    reciente = antiguedad = "-"
    if fechas:
        f = datetime(*max(fechas)[:6], tzinfo=timezone.utc)
        local = f.astimezone(ZONA)
        reciente = f"{local.day} {MESES[local.month - 1]} {local.year}, {local:%H:%M}"
        antiguedad = f"{(ahora - f).total_seconds() / 86400:.1f}"

    aviso = None
    if estado == "OK" and d.get("bozo"):
        error = d.get("bozo_exception")
        aviso = f"{type(error).__name__}: {error}"

    return {
        "estado": estado,
        "entradas": len(d.entries),
        "idioma": d.feed.get("language") or "-",
        "reciente": reciente,
        "antiguedad": antiguedad,
        "titulos": " / ".join(recortar(e.get("title", "")) for e in d.entries[:2]) or "-",
        "aviso": aviso,
    }


def main():
    candidatos = json.loads((RAIZ / "config/candidatos.json").read_text(encoding="utf-8"))["candidatos"]
    ahora = datetime.now(timezone.utc)
    print(f"Verificación: {ahora.astimezone(ZONA):%Y-%m-%d %H:%M} (hora de Bogotá) · {len(candidatos)} candidatos")

    temas = {}
    for c in candidatos:
        temas.setdefault(c["tema"], []).append(c)

    for tema, lista in temas.items():
        print(f"\n### {tema}\n")
        print("| Nombre | Estado | Entradas | Idioma | Más reciente (Bogotá) | Antigüedad (días) | Dos primeros títulos |")
        print("|---|---|---|---|---|---|---|")
        avisos = []
        for c in lista:
            r = verificar(c["url"], ahora)
            print("| " + " | ".join(celda(x) for x in (
                c["nombre"], r["estado"], r.get("entradas", 0), r.get("idioma", "-"),
                r.get("reciente", "-"), r.get("antiguedad", "-"), r.get("titulos", "-"),
            )) + " |", flush=True)
            if r.get("aviso"):
                avisos.append(f"- Aviso de feedparser en {c['nombre']} (se leyó igualmente): `{r['aviso']}`")
        if avisos:
            print()
            print("\n".join(avisos))


if __name__ == "__main__":
    main()
