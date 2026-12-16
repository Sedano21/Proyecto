"""V216 (16-dic-2026): «acá debe permitir también subir en PDF o imagen». El plan de Producción en PDF o foto se guarda
como respaldo de la semana, visible en Planeamiento. Las cantidades se cargan con el Excel: el PDF impreso de un Excel
no conserva las columnas (día y línea) y leerlo generaría un plan con errores."""
from datetime import date, timedelta

from flask import current_app

from .core import BusinessError, audit, param, set_param


def _lunes(d):
    return d - timedelta(days=d.weekday())


def guardar(user, fs, semana=None):
    from .distribution import save_upload
    if not _puede(user):
        raise BusinessError("Suben el plan el Jefe y el Asistente de Producción.")
    nombre = (fs.filename or "")[:120]
    archivo = save_upload(fs, current_app.config["UPLOAD_DIR"], "plan_respaldo")
    lunes = _lunes(date.fromisoformat(semana) if semana else date.today())
    lista = list(param("plan_respaldos", []) or [])
    lista.append({"semana": lunes.isoformat(), "archivo": archivo, "nombre": nombre, "user": user.nombre,
                  "ts": date.today().isoformat()})
    set_param("plan_respaldos", lista[-200:], user)
    audit(user, "PLAN_RESPALDO", "Param", "plan_respaldos", {"semana": lunes.isoformat(), "archivo": archivo})
    return archivo


def _puede(user):
    from .core import has_perm
    return has_perm(user, "produccion.programar") or has_perm(user, "produccion.liquidar")


def de_semana(dia=None):
    lunes = _lunes(dia or date.today())
    return [x for x in (param("plan_respaldos", []) or []) if x.get("semana") == lunes.isoformat()]


def recientes(n=8):
    return list(reversed((param("plan_respaldos", []) or [])[-n:]))
