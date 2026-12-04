"""Copia el JSON nuevo del vigía a avisos/contingencia.json si hace falta.

Escribe (y el workflow hace commit) cuando:
- cambió algo además de `checkedAt`, o
- el `checkedAt` publicado tiene más de 24 h (un "latido" al día: la app sabe que el vigía sigue vivo
  y el repo no se queda sin actividad, que es cuando GitHub apaga los horarios).
Imprime "cambio" si escribió, "igual" si no.
"""
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone


def debe_publicar(old: dict, new: dict, ahora: datetime) -> bool:
    strip = lambda d: {k: v for k, v in d.items() if k != "checkedAt"}
    if strip(old) != strip(new):
        return True
    try:
        visto = datetime.fromisoformat(old.get("checkedAt", ""))
    except ValueError:
        return True
    if visto.tzinfo is None:
        visto = visto.replace(tzinfo=timezone.utc)
    return ahora - visto > timedelta(hours=24)


def main(nuevo: str, destino: str = "avisos/contingencia.json") -> int:
    new = json.loads(pathlib.Path(nuevo).read_text())
    path = pathlib.Path(destino)
    old = json.loads(path.read_text()) if path.exists() else {}
    if debe_publicar(old, new, datetime.now(timezone.utc)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n")
        print("cambio")
    else:
        print("igual")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
