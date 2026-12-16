#!/usr/bin/env python3
"""Vigía del calendario de verificación (Mi carro).

Una vez al día revisa la página de verificación de SEDEMA. Si aparecen enlaces nuevos de verificación
(programa del semestre, prórrogas), escribe un aviso para que una persona lo revise. NUNCA cambia el JSON de la app:
`avisos/verificacion.json` se publica a mano después de leer la Gaceta (ver README).
"""
import hashlib
import html as htmllib
import json
import re
import sys
import urllib.request

PAGINA = "https://www.sedema.cdmx.gob.mx/programas/programa/verificacion-vehicular"
PALABRAS = ("verificaci", "prórroga", "prorroga", "gaceta", "hologram")
ENLACE = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
USER_AGENT = "TrazoVigia/1.0 (+https://1reytitan.github.io/trazo-privacy/)"  # el mismo que contingencia.py


def enlaces(html):
    """Enlaces de la página que hablan de verificación, ordenados y sin repetir."""
    found = set()
    for href, texto in ENLACE.findall(html):
        todo = (href + " " + re.sub(r"<[^>]+>", "", texto)).lower()
        if any(p in todo for p in PALABRAS):
            found.add(htmllib.unescape(href).strip())
    return sorted(found)


def huella(html):
    return hashlib.sha256("\n".join(enlaces(html)).encode("utf-8")).hexdigest()


def descargar():
    req = urllib.request.Request(PAGINA, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def main(estado_path, fetch=descargar):
    html = fetch()   # si falla, la excepción sale y el estado no se toca
    lista = enlaces(html)
    if not lista:
        # Página de error con HTTP 200, bloqueo o rediseño: no sobrescribir la base.
        raise RuntimeError("La página no trae ningún enlace de verificación; no se guardó el estado.")
    nueva = huella(html)
    try:
        with open(estado_path, encoding="utf-8") as f:
            vieja = json.load(f).get("huella")
    except FileNotFoundError:
        vieja = None
    with open(estado_path, "w", encoding="utf-8") as f:
        json.dump({"huella": nueva, "enlaces": lista}, f, ensure_ascii=False, indent=2)
    if vieja is not None and vieja != nueva:
        print("CAMBIO")   # el workflow abre un issue para revisarlo a mano
    else:
        print("SIN_CAMBIO")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "estado-verificacion.json")
