#!/usr/bin/env python3
"""Vigía de contingencia ambiental (Doble Hoy No Circula) para Trazo.

Lee los comunicados OFICIALES de la Comisión Ambiental de la Megalópolis (CAMe) en gob.mx y escribe un JSON
estático que la app descarga:

    {"version":1,"date":"AAAA-MM-DD","active":true,"colors":["verde"],"phase":1,
     "bulletinURL":"https://www.gob.mx/comisionambiental/prensa/...","checkedAt":"2026-12-03T06:00:00-06:00"}

`date` siempre es HOY en la Ciudad de México: el JSON dice si HOY hay restricciones a la circulación por
contingencia. Si algo no se puede leer o hay duda, sale `active:false` con `"error"` y el programa termina con
código 1 (así el workflow de GitHub falla y llega el correo). Mejor no avisar que avisar mal.

Solo usa la biblioteca estándar de Python 3.9+ (urllib, re, html, zoneinfo). Ver vigia/README.md.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, Optional
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Mexico_City")
BASE_URL = "https://www.gob.mx"
# La lista de comunicados de la CAMe. gob.mx la sirve como un pedazo de JavaScript ($("#prensa").append("…")) con el
# HTML de cada tarjeta: fecha de publicación (<time datetime>), título (<h2>) y enlace.
LIST_URL = BASE_URL + "/comisionambiental/archivo/prensa?idiom=es"
# Solo se siguen enlaces a comunicados de la CAMe (nunca a otro sitio).
ARTICLE_PREFIX = "/comisionambiental/prensa/"
USER_AGENT = "TrazoVigia/1.0 (+https://1reytitan.github.io/trazo-privacy/)"
# Comunicados de más de estos días no cuentan (una restricción siempre es para hoy o mañana del día en que sale).
WINDOW_DAYS = 3
# Cuántos comunicados de contingencia se leen como máximo en cada vuelta.
MAX_ARTICLES = 8

COLORS = ("amarillo", "rosa", "rojo", "verde", "azul")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


class VigiaError(Exception):
    """El vigía no pudo leer algo o tiene dudas: se publica sin aviso y se avisa por correo."""


class SinConexion(VigiaError):
    """No se pudo leer gob.mx (caído, sin respuesta o una lista vacía)."""


@dataclass(frozen=True)
class Entry:
    """Una tarjeta de la lista de comunicados."""
    published: datetime
    title: str
    url: str


@dataclass(frozen=True)
class Bulletin:
    """Lo que dice un comunicado de contingencia."""
    kind: str                     # "suspension", "restriction" o "update"
    restriction_date: Optional[date] = None
    colors: Optional[list] = None  # None = no hay seguridad de los colores
    phase: Optional[int] = None    # 1 o 2 (Fase I / Fase II); None = el comunicado no la dice


def normalize(text: str) -> str:
    """Minúsculas, sin acentos y con espacios sencillos (los boletines cambian de mayúsculas y de acentos)."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip().lower()


# MARK: Lista de comunicados

_ENTRY_RE = re.compile(
    r'<time datetime="(\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?)".*?<h2>(.*?)</h2>.*?href="(' + re.escape(ARTICLE_PREFIX)
    + r'[^"]+)"',
    re.S,
)


def parse_list(text: str) -> list:
    """Las tarjetas de la lista (la más nueva primero). Acepta el JavaScript de gob.mx o HTML normal."""
    # Quita el escapado del JavaScript: \" → " y \/ → /.
    text = text.replace('\\"', '"').replace("\\/", "/").replace("\\n", "\n")
    entries = []
    for when, title, href in _ENTRY_RE.findall(text):
        fmt = "%Y-%m-%d %H:%M:%S" if when.count(":") == 2 else "%Y-%m-%d %H:%M"
        published = datetime.strptime(when, fmt).replace(tzinfo=TZ)
        clean_title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        entries.append(Entry(published, clean_title, BASE_URL + html.unescape(href)))
    entries.sort(key=lambda e: e.published, reverse=True)
    return entries


def is_contingency(entry: Entry) -> bool:
    return "contingencia" in normalize(entry.title)


# MARK: Comunicado

def article_text(page: str) -> str:
    """El texto del comunicado (el `div.article-body` de gob.mx), con un renglón por párrafo."""
    start = page.find('class="article-body"')
    if start < 0:
        raise VigiaError("el comunicado no trae article-body")
    start = page.find(">", start) + 1
    end = page.find("</div>", start)
    body = page[start:end if end > 0 else None]
    body = re.sub(r"(?i)</p>|<br\s*/?>|</li>|</h\d>", "\n", body)
    body = html.unescape(re.sub(r"<[^>]+>", "", body))
    body = re.sub(r"[ \t\xa0]+", " ", body)
    return re.sub(r"\n\s*\n+", "\n", body).strip()


_COLOR = "(?:" + "|".join(COLORS) + ")"
# "Hoy jueves 3 de diciembre, deberán suspender su circulación" / "Mañana jueves 3 de diciembre del 2026, …" /
# "Hoy viernes 9 de enero 2026, …" (así salió el 9-ene-2026).
_RESTRICTION_RE = re.compile(
    r"\b(hoy|manana)\s*,?\s*(?:(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)\s*,?\s*)?"
    r"(\d{1,2})\s+de\s+(" + "|".join(MONTHS) + r")(?:\s+(?:(?:de|del)\s+)?(\d{4}))?\s*,?\s*"
    r"deberan\s+suspender\s+su\s+circulacion"
)
# "engomado verde", "engomado rosa y rojo", "engomados rosa, rojo y azul", "engomado color amarillo".
_ENGOMADO_RE = re.compile(
    r"engomados?\s+(?:de\s+)?(?:colou?r(?:es)?\s+)?(" + _COLOR + r"(?:\s*(?:,\s*y|,|\by\b|\be\b)\s*" + _COLOR + r")*)\b"
)


def classify(text: str, published: datetime) -> Bulletin:
    """Lee un comunicado de contingencia. `published` es su fecha de publicación (hora de la CDMX)."""
    norm = normalize(text)
    head = norm[:600]
    # "Se suspende la Fase II y continúa la Fase I": bajó, no se acabó. Se sigue leyendo como cualquier otro.
    baja_a_fase_1 = re.search(r"\b(?:continua|se mantiene|se activa|permanece)\s+(?:en\s+)?(?:la\s+)?fase\s+(?:i|1)\b", head)
    if "se suspende la contingencia" in head or ("se suspende la fase" in head and not baja_a_fase_1):
        return Bulletin("suspension")

    found = _RESTRICTION_RE.search(norm)
    if not found:
        # Sin restricciones para ningún día y con "se suspende la contingencia" más abajo: también se acabó.
        if "se suspende la contingencia" in norm:
            return Bulletin("suspension")
        # Actualización a media tarde ("se mantiene la Fase I … y sus medidas", sin fecha ni lista de vehículos):
        # no cambia nada, las restricciones de hoy vienen en un comunicado anterior.
        # Solo si dice "y sus medidas" y no habla de vehículos: si menciona restricciones o hologramas sin poder
        # leer el día, es duda (error), no actualización.
        is_update = ("se mantiene la fase" in head or "continua la fase" in head) and "y sus medidas" in head
        talks_vehicles = any(w in norm for w in ("suspender su circulacion", "restricciones a la circulacion",
                                                  "holograma", "engomado"))
        if is_update and not talks_vehicles:
            return Bulletin("update")
        # Lo mismo sin "y sus medidas" (1-ene-2027, 15:48): solo si no nombra ningún límite a los autos, no anuncia otra
        # fase y no suena a que ya se acabó.
        if (_STILL_ON_RE.search(head) and "se activa la fase" not in norm and not _MAYBE_OVER_RE.search(norm)
                and not _mentions_private_cars(text)):
            return Bulletin("update")
        # Contingencia regional que no toca a los autos particulares (partículas PM10, 1-ene-2027): no avisa ni quita
        # las restricciones de otro boletín de hoy.
        if _REGIONAL_RE.search(head) and not _mentions_private_cars(text):
            return Bulletin("update")
        raise VigiaError("no encontré el día de las restricciones a la circulación")
    when, day, month_name, year = found.groups()
    month = MONTHS.index(month_name) + 1
    pub = published.astimezone(TZ).date()
    if year:
        year = int(year)
    else:
        # Sin año: el de la publicación (un boletín del 31 de diciembre para "mañana 1 de enero" es del año siguiente).
        year = pub.year + (1 if month < pub.month else 0)
    try:
        restriction = date(year, month, int(day))
    except ValueError as exc:
        raise VigiaError(f"fecha imposible en el boletín: {day} de {month_name} de {year}") from exc
    expected = pub if when == "hoy" else pub + timedelta(days=1)
    if restriction != expected:
        raise VigiaError(f"el boletín dice '{when}' {restriction} pero se publicó el {pub}")

    return Bulletin("restriction", restriction, _colors(norm[found.end():]), _phase(norm))


_REGIONAL_RE = re.compile(r"\b(?:se activa|continua|se mantiene)\s+la\s+fase\s+(?:i|1)\s+de\s+contingencia\s+ambiental\s+"
                          r"(?:atmosferica\s+)?regional\b")
_STILL_ON_RE = re.compile(r"(?<!\bno )\b(?:se mantiene|continua)\s+la\s+fase\s+(?:ii|2|i|1)\b")
_CAR_LIMIT_RE = re.compile(r"\bcirculacion|no\s+(?:\w+\s+)?circul|dejar\s+de\s+circular|placa|holograma|engomado|hoy\s+no\s+circula")


def _mentions_private_cars(text: str) -> bool:
    """¿Alguna frase limita la circulación de alguien más que los vehículos oficiales? Ante la duda, sí."""
    for sentence in re.split(r"\n|(?<=[.;:])\s", text):
        norm = normalize(sentence)
        only_official = "vehiculos oficiales" in norm and not re.search(r"particular|holograma|engomado", norm)
        if _CAR_LIMIT_RE.search(norm) and not only_official:
            return True
    return False


# Un comunicado que no se entiende pero suena a que ya se acabó.
_MAYBE_OVER_RE = re.compile(r"\b(?:suspend\w*|suspension|levanta\w*|conclu\w*|finaliz\w*|termin\w*)\s+(?:de\s+)?(?:la\s+)?(?:contingencia|fase)\b")


# Los comunicados nombran otras fases en otros lados (exentos, grupo 3, "no se activa la fase ii"), así que solo
# cuenta una frase que ANUNCIA la fase. "fase i" no debe coincidir dentro de "fase ii": el numeral termina en
# límite de palabra. Se descartan los anuncios con "no" antes ("no se activa la fase ii").
_PHASE_ANNOUNCE_RE = re.compile(r"(?<!\bno )\b(?:se activa|continua|se mantiene)\s+la\s+fase\s+(ii|2|i|1)\b")
# Respaldo: "fase X de contingencia" en cualquier parte (la primera mención).
_PHASE_NAMED_RE = re.compile(r"\bfase\s+(ii|2|i|1)\s+de\s+contingencia\b")


def _phase(norm: str) -> Optional[int]:
    """La fase que anuncia el comunicado ("se activa/continúa/se mantiene la fase X"); si no hay anuncio, la
    primera "fase X de contingencia". None si no la dice con claridad (mejor sin fase que una fase equivocada)."""
    found = _PHASE_ANNOUNCE_RE.search(norm) or _PHASE_NAMED_RE.search(norm)
    if not found:
        return None
    return 2 if found.group(1) in ("ii", "2") else 1


def _colors(section: str) -> Optional[list]:
    """Los engomados de la lista de restricciones (antes de "Exenciones", que nombra colores que SÍ circulan).
    None si no hay ninguno o si alguna mención de "engomado" no se pudo leer."""
    end = section.find("exencion")
    if end >= 0:
        section = section[:end]
    mentions = len(re.findall(r"engomados?\b", section))
    matches = list(_ENGOMADO_RE.finditer(section))
    if mentions == 0 or len(matches) != mentions:
        return None
    colors = []
    for m in matches:
        for color in re.findall(_COLOR, m.group(1)):
            if color not in colors:
                colors.append(color)
    return colors or None


# MARK: Hoy

def status_for_today(entries: list, fetch: Callable[[str], str], today: date) -> dict:
    """Revisa los comunicados de contingencia recientes (el más nuevo primero) y decide si HOY hay restricciones.

    - Una suspensión antes de encontrar las restricciones de hoy: no hay aviso (ya se levantaron las medidas).
    - Restricciones para mañana: se siguen buscando las de hoy en los comunicados anteriores.
    - Restricciones para un día pasado: hoy no hay aviso.
    - Un comunicado que no se entiende: si no suena a suspensión, manda el anterior que sí nombra el día de hoy, y la duda
      se anota en `duda` (la corrida sale en rojo). Antes borraba el aviso que ya estaba bien (9-ene-2026, 8 horas).
    """
    if not entries:
        raise SinConexion("la lista de comunicados vino vacía o cambió de formato")
    oldest = today - timedelta(days=WINDOW_DAYS)
    recent = [e for e in entries if is_contingency(e) and e.published.date() >= oldest][:MAX_ARTICLES]
    doubt = None
    for entry in recent:
        text = article_text(fetch(entry.url))
        try:
            bulletin = classify(text, entry.published)
        except VigiaError as exc:
            if _MAYBE_OVER_RE.search(normalize(entry.title + " " + text)):
                raise
            doubt = doubt or exc
            continue
        if doubt and not (bulletin.kind == "update" or bulletin.restriction_date == today):
            raise doubt   # sin restricciones de hoy en qué apoyarse, la duda se queda en duda
        if bulletin.kind == "suspension":
            return _payload(today, False, None, entry.url)
        if bulletin.kind == "update":
            continue
        if bulletin.restriction_date == today:
            payload = _payload(today, True, bulletin.colors, entry.url, bulletin.phase)
            if doubt:
                payload["duda"] = str(doubt)
            return payload
        if bulletin.restriction_date < today:
            return _payload(today, False, None, entry.url)
    if doubt:
        raise doubt
    return _payload(today, False, None, LIST_URL)


def _payload(today: date, active: bool, colors: Optional[list], url: str, phase: Optional[int] = None) -> dict:
    return {"version": 1, "date": today.isoformat(), "active": active, "colors": colors if active else None,
            "phase": phase if active else None, "bulletinURL": url}


# MARK: Red y programa

def fetch_url(url: str) -> str:
    if not (url == LIST_URL or url.startswith(BASE_URL + ARTICLE_PREFIX)):
        raise VigiaError(f"enlace fuera de la CAMe: {url}")
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:  # red, HTTP o lectura: se reintenta
            last = exc
    raise SinConexion(f"no pude descargar {url}: {last}")


def run(now: datetime, fetch: Callable[[str], str] = fetch_url) -> tuple:
    """Devuelve (json, ok). Nunca lanza: cualquier problema sale como `active:false` + `error`."""
    today = now.astimezone(TZ).date()
    try:
        payload = status_for_today(parse_list(fetch(LIST_URL)), fetch, today)
        ok = "duda" not in payload
    except Exception as exc:  # incluye VigiaError y cualquier sorpresa del formato
        payload = _payload(today, False, None, LIST_URL)
        payload["error"] = str(exc) or exc.__class__.__name__
        # La página se cayó (no es que el boletín no se entienda): `publicar.py` conserva el aviso que ya se había leído hoy.
        if isinstance(exc, SinConexion):
            payload["sinConexion"] = True
        ok = False
    payload["checkedAt"] = now.astimezone(TZ).isoformat(timespec="seconds")
    return payload, ok


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Vigía de contingencia ambiental para Trazo")
    parser.add_argument("--out", help="archivo donde escribir el JSON (sin esto, a la salida estándar)")
    args = parser.parse_args(argv)
    payload, ok = run(datetime.now(TZ))
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text, end="")
    if not ok:
        print(f"ERROR: {payload.get('error') or payload.get('duda')}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
