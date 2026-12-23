"""Copia el JSON nuevo del vigía a avisos/contingencia.json si hace falta.

Escribe (y el workflow hace commit) cuando:
- cambió algo además de `checkedAt`, o
- el `checkedAt` publicado tiene más de 24 h (un "latido" al día: el repo no se queda sin actividad, que es
  cuando GitHub apaga los horarios), o más de 3 h con contingencia activa. Ese segundo latido va anunciado en el
  JSON (`beatHours`): así la app sabe que un `checkedAt` de más de 6 h significa que el vigía se cayó.
Si gob.mx no respondió en esta ronda y el aviso publicado es de hoy, se queda como está: ya se había leído bien. Si la
caída dura más de 6 h, la app misma deja de confiar en él (pide revisar el boletín y no notifica).
Imprime "cambio" si escribió, "igual" si no.
"""
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone


LATIDO_ACTIVO = 3  # horas


def con_latido(new: dict) -> dict:
    """Con contingencia activa, el JSON promete cada cuántas horas se renueva `checkedAt`."""
    return {**new, "beatHours": LATIDO_ACTIVO} if new.get("active") else new


def debe_publicar(old: dict, new: dict, ahora: datetime) -> bool:
    if new.get("sinConexion") and old.get("active") and not old.get("error") and old.get("date") == new.get("date"):
        return False
    strip = lambda d: {k: v for k, v in d.items() if k != "checkedAt"}
    if strip(old) != strip(new):
        return True
    try:
        visto = datetime.fromisoformat(old.get("checkedAt", ""))
    except ValueError:
        return True
    if visto.tzinfo is None:
        visto = visto.replace(tzinfo=timezone.utc)
    return ahora - visto > timedelta(hours=new.get("beatHours", 24))


def main(nuevo: str, destino: str = "avisos/contingencia.json") -> int:
    new = con_latido(json.loads(pathlib.Path(nuevo).read_text()))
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
