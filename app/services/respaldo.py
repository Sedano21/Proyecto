"""V86 (30-nov-2026): respaldo mensual del sistema, que se puede activar o desactivar.

- Con el parámetro «respaldo_mensual_activo» en Sí, el día «respaldo_mensual_dia» de cada mes la tarea programada
  genera un respaldo lógico de toda la base de datos: un ZIP con un archivo JSON por tabla y un índice con la
  versión de la base y el número de filas.
- Se guarda en el servidor, en la carpeta de la variable de entorno RESPALDO_DIR (por defecto, «respaldos» dentro de
  la carpeta de la instancia). Se conservan los últimos «respaldo_meses_guardados» respaldos.
- Sistemas también puede generarlo a mano y descargarlo desde «Sistemas › Respaldos».

Complementa (no reemplaza) el respaldo diario cifrado de PostgreSQL de scripts/respaldo_postgres.sh. La restauración
completa se hace con ese respaldo. El ZIP contiene datos del sistema: solo lo descarga Sistemas, y queda en la
auditoría quién lo generó o descargó.
"""
import io
import json
import os
import zipfile
from datetime import date, datetime

from sqlalchemy import select, text

from ..db import db
from .core import BusinessError, audit, param, set_param


def carpeta():
    from flask import current_app
    d = os.environ.get("RESPALDO_DIR") or os.path.join(current_app.instance_path, "respaldos")
    os.makedirs(d, exist_ok=True)
    return d


def listar():
    d = carpeta()
    out = []
    for n in sorted(os.listdir(d), reverse=True):
        if n.startswith("respaldo_") and n.endswith(".zip"):
            p = os.path.join(d, n)
            out.append({"archivo": n, "bytes": os.path.getsize(p), "ts": datetime.fromtimestamp(os.path.getmtime(p))})
    return out


def _json(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return None
    return str(v)


def generar(user=None, motivo="manual"):
    from ..models import Base
    nombre = f"respaldo_{datetime.now():%Y%m%d_%H%M%S}.zip"
    ruta = os.path.join(carpeta(), nombre)
    filas_total, tablas = 0, {}
    from sqlalchemy import inspect
    version = ""
    if inspect(db().get_bind()).has_table("alembic_version"):  # en una base sin migraciones (pruebas) no existe
        version = db().execute(text("SELECT version_num FROM alembic_version")).scalar() or ""
    with zipfile.ZipFile(ruta + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for t in Base.metadata.sorted_tables:
            buf = io.StringIO()
            n = 0
            for row in db().execute(select(t)).mappings():
                buf.write(json.dumps(dict(row), default=_json, ensure_ascii=False) + "\n")
                n += 1
            z.writestr(f"{t.name}.jsonl", buf.getvalue())
            tablas[t.name] = n
            filas_total += n
        z.writestr("indice.json", json.dumps({"generado": datetime.now().isoformat(timespec="seconds"), "motivo": motivo,
                                              "version_base": version, "tablas": tablas, "filas": filas_total},
                                             ensure_ascii=False, indent=1))
    os.replace(ruta + ".tmp", ruta)
    guardar = max(1, int(param("respaldo_meses_guardados", 6) or 6))
    for viejo in listar()[guardar:]:
        try:
            os.remove(os.path.join(carpeta(), viejo["archivo"]))
        except OSError:
            pass
    info = {"ts": datetime.now().isoformat(timespec="seconds"), "archivo": nombre, "bytes": os.path.getsize(ruta),
            "filas": filas_total, "tablas": len(tablas), "motivo": motivo}
    set_param("respaldo_ultimo", info)
    if user is not None:
        audit(user, "RESPALDO_GENERADO", "Respaldo", nombre, info)
    return info


def mensual(hoy=None):
    """Tarea programada (diaria): genera el respaldo el día configurado del mes, si está activado y aún no se hizo."""
    hoy = hoy or date.today()
    if not param("respaldo_mensual_activo", False):
        return "desactivado"
    dia = min(28, max(1, int(param("respaldo_mensual_dia", 1) or 1)))
    if hoy.day != dia:
        return "no toca"
    ult = (param("respaldo_ultimo", {}) or {}).get("ts", "")
    if ult[:7] == hoy.isoformat()[:7] and (param("respaldo_ultimo", {}) or {}).get("motivo") == "mensual":
        return "ya hecho"
    generar(None, "mensual")
    return "generado"


def ruta_segura(nombre):
    if not (nombre.startswith("respaldo_") and nombre.endswith(".zip")) or "/" in nombre or "\\" in nombre:
        raise BusinessError("Archivo no válido.")
    p = os.path.join(carpeta(), nombre)
    if not os.path.isfile(p):
        raise BusinessError("El respaldo ya no está en el servidor.")
    return p
