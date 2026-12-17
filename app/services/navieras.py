"""V221 (17-dic-2026): rastreo de navieras por número de BL en el seguimiento de importaciones.

Pedido del usuario: «se maneja entre 5 a 6 líneas navieras… que esté atento a la fecha aproximada porque cambian de fecha
y ni enterados… luego eso se vuelve en roleo… que se actualice automáticamente sin errores y que Operaciones esté
enterado». Respuestas: son clientes directos (tienen cuenta); se registra en los portales la Coordinadora de
Importación; se rastrea por BL; la alerta va a Gerencias, Jefatura de Operaciones, Jefatura de Logística, Coordinación
de Logística y Supervisión de Almacén (1524 y 1560); frecuencia: la que se recomiende (cada 12 horas).

- Conector único con el estándar DCSA Track & Trace (MSC, Hapag-Lloyd, CMA CGM y ZIM lo publican). Cada naviera solo
  necesita su URL de API (parámetro «navieras_api») y su clave, que va en una variable de entorno del servidor
  (NAVIERA_<CODIGO>_HEADERS, en JSON con las cabeceras que pide su portal); nunca en el código ni en la base.
- Sin URL o sin clave (p. ej. ONE o Evergreen mientras no den acceso), la ETA se registra a mano y avisa igual.
- Cada cambio de ETA queda en el historial; si se mueve, alerta IMPORT_ETA_CAMBIADA; si cambia la nave, alerta de
  roleo IMPORT_ROLEO (prioridad alta); si pasan más de «navieras_dias_sin_dato» días sin dato, aviso."""
import json
import os
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ImportFollowup, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

NAVIERAS = {"MSC": "MSC", "HLAG": "Hapag-Lloyd", "ONE": "ONE (Ocean Network Express)", "ZIM": "ZIM",
            "EGLV": "Evergreen (ShipmentLink)", "CMA": "CMA CGM"}
ACTIVOS = ("EN_TRANSITO", "EN_PUERTO")


def config(cod):
    c = (param("navieras_api", {}) or {}).get(cod) or {}
    headers = {}
    raw = os.environ.get(f"NAVIERA_{cod}_HEADERS", "")
    if raw:
        try:
            headers = json.loads(raw)
        except ValueError:
            headers = {}
    return {"base": (c.get("base") or "").rstrip("/"), "headers": headers}


def conectada(cod):
    c = config(cod)
    return bool(c["base"] and c["headers"])


def _http_get(url, headers, timeout=25):
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"Accept": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — URL de la naviera (parámetro)
            return json.loads(r.read().decode("utf-8") or "[]")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise BusinessError("La naviera rechazó la clave (revise la variable de entorno del servidor).") from None
        if e.code == 404:
            return []
        raise BusinessError(f"La naviera respondió {e.code}.") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise BusinessError(f"No se pudo conectar con la naviera: {getattr(e, 'reason', e)}.") from None


def _dt(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def leer_eventos(eventos):
    """De los eventos DCSA (TRANSPORT): ETA = la llegada (ARRI) del último puerto; real si ya llegó (ACT), si no la
    estimada (EST) o planificada (PLN). Nave = la del zarpe en el puerto de carga (primer DEPA)."""
    tr = [e for e in (eventos or []) if isinstance(e, dict) and (e.get("eventType") or "TRANSPORT") == "TRANSPORT"]
    llegadas = [e for e in tr if e.get("transportEventTypeCode") == "ARRI" and _dt(e.get("eventDateTime"))]
    zarpes = sorted([e for e in tr if e.get("transportEventTypeCode") == "DEPA" and _dt(e.get("eventDateTime"))],
                    key=lambda e: _dt(e["eventDateTime"]))
    eta, llego = None, False
    if llegadas:
        ult = max(_dt(e["eventDateTime"]) for e in llegadas)
        # la última llegada (mismo día) con la mejor clase: ACT > EST > PLN
        del_dia = [e for e in llegadas if _dt(e["eventDateTime"]).date() == ult.date()]
        rango = {"ACT": 0, "EST": 1, "PLN": 2}
        e = sorted(del_dia, key=lambda e: rango.get(e.get("eventClassifierCode"), 3))[0]
        eta, llego = _dt(e["eventDateTime"]).date(), e.get("eventClassifierCode") == "ACT"
    nave = ""
    if zarpes:
        tc = zarpes[0].get("transportCall") or {}
        nave = ((tc.get("vessel") or {}).get("vesselName") or tc.get("vesselName") or "").strip().upper()
    return {"eta": eta, "llego": llego, "nave": nave}


def consultar(f):
    """Consulta la API DCSA de la naviera por el BL de la importación."""
    c = config(f.naviera)
    if not c["base"]:
        raise BusinessError(f"Falta la URL del API de {NAVIERAS.get(f.naviera, f.naviera)} (se obtiene al registrarse en "
                            "su portal): registre la ETA a mano.")
    if not c["headers"]:
        raise BusinessError(f"Falta la clave de {NAVIERAS.get(f.naviera, f.naviera)} en el servidor "
                            f"(NAVIERA_{f.naviera}_HEADERS): registre la ETA a mano.")
    from urllib.parse import quote
    data = _http_get(f"{c['base']}/events?transportDocumentReference={quote(f.bl_numero)}&eventType=TRANSPORT",
                     c["headers"])
    ev = data if isinstance(data, list) else (data or {}).get("events") or []
    return leer_eventos(ev), ev


ROLES = ["GERENCIA_GENERAL", "GERENCIA_OPERACIONES", "JEFE_OPERACIONES", "JEFE_LOGISTICA", "COORD_LOGISTICA",
         "SUPERV_ALMACEN", "IMPORTACIONES"]


def aplicar(f, eta, nave="", fuente="API", user=None, llego=False):
    """Registra lo nuevo de la naviera: la ETA reemplaza la llegada de la importación (con historial) y avisa."""
    r = dict(f.rastreo or {})
    antes_eta = f.fecha_llegada
    antes_nave = (f.nave or "").strip().upper()
    nave = (nave or "").strip().upper()
    r.setdefault("eta_original", antes_eta.isoformat() if antes_eta else (eta.isoformat() if eta else ""))
    r.update({"ultima_consulta": now().isoformat(timespec="minutes"), "fuente": fuente, "error": "", "llego": llego})
    cambio_eta = bool(eta and antes_eta and eta != antes_eta)
    roleo = bool(nave and antes_nave and nave != antes_nave)
    if eta:
        r["eta"] = eta.isoformat()
    if cambio_eta or roleo or (eta and not antes_eta) or (nave and not antes_nave):
        r["historial"] = list(r.get("historial") or []) + [{
            "ts": now().isoformat(timespec="minutes"), "eta_antes": antes_eta.isoformat() if antes_eta else "",
            "eta": eta.isoformat() if eta else "", "nave_antes": antes_nave, "nave": nave or antes_nave, "fuente": fuente,
            "user": user.nombre if user is not None else "sistema"}]
    if eta and eta != antes_eta:
        f.fecha_llegada = eta
        hist = list(f.historial_status or [])
        hist.append({"campo": "Llegada", "de": antes_eta.strftime("%d/%m/%Y") if antes_eta else "",
                     "a": eta.strftime("%d/%m/%Y"), "ts": now().isoformat(timespec="minutes"),
                     "user": f"Naviera {f.naviera} ({fuente})"})
        f.historial_status = hist
    if nave:
        f.nave = nave[:120]
    f.rastreo = r
    titulo = f"{f.item} · BL {f.bl_numero} ({NAVIERAS.get(f.naviera, f.naviera)})"
    if cambio_eta:
        dias = (eta - antes_eta).days
        alerts.emit("IMPORT_ETA_CAMBIADA", f"ETA {'+' if dias > 0 else ''}{dias} día(s): {titulo}",
                    f"La naviera movió la llegada del {antes_eta:%d/%m/%Y} al {eta:%d/%m/%Y}"
                    f" (contrato {f.contrato}, proveedor {f.proveedor}). Fuente: {fuente}.", "ImportFollowup", f.id,
                    prioridad="ALTA" if dias > 0 else "MEDIA", dedup_key=f"ETA:{f.id}:{eta.isoformat()}", creado_por=user)
    if roleo:
        alerts.emit("IMPORT_ROLEO", f"Posible roleo: cambió la nave · {titulo}",
                    f"Nave antes: {antes_nave}; ahora: {nave}. ETA {eta:%d/%m/%Y}." if eta else
                    f"Nave antes: {antes_nave}; ahora: {nave}.", "ImportFollowup", f.id, prioridad="ALTA",
                    dedup_key=f"ROLEO:{f.id}:{nave}", creado_por=user)
    alerts.close_by_system(f"NAVSINDATO:{f.id}", "La naviera ya informó")
    return {"cambio_eta": cambio_eta, "roleo": roleo}


def registrar_manual(user, f, eta, nave="", nota=""):
    if not has_perm(user, "importaciones.gestionar"):
        raise BusinessError("Registra la ETA la Coordinación de Importación.")
    if eta is None:
        raise BusinessError("Indique la ETA que informa la naviera.")
    res = aplicar(f, eta, nave, f"manual: {user.nombre}" + (f" · {nota.strip()}" if nota.strip() else ""), user)
    audit(user, "NAVIERA_ETA_MANUAL", "ImportFollowup", f.id, {"eta": eta.isoformat(), "nave": nave, **res})
    return res


def guardar_datos(user, f, naviera, bl, nave=""):
    if not has_perm(user, "importaciones.gestionar"):
        raise BusinessError("Los datos de la naviera los registra la Coordinación de Importación.")
    naviera = (naviera or "").strip().upper()
    if naviera and naviera not in NAVIERAS:
        raise BusinessError("Naviera no válida.")
    f.naviera, f.bl_numero = naviera, (bl or "").strip().upper()[:60]
    if nave:
        f.nave = nave.strip().upper()[:120]
    audit(user, "NAVIERA_DATOS", "ImportFollowup", f.id, {"naviera": naviera, "bl": f.bl_numero})
    return f


def actualizar(forzar=False, ids=None, user=None):
    """Consulta las importaciones activas con naviera y BL (cada «navieras_horas_consulta» horas; forzar = ahora)."""
    horas = float(param("navieras_horas_consulta", 12) or 12)
    limite = now() - timedelta(hours=horas)
    q = select(ImportFollowup).where(ImportFollowup.estado.in_(ACTIVOS), ImportFollowup.naviera != "",
                                     ImportFollowup.bl_numero != "")
    res = {"consultadas": 0, "cambios": 0, "roleos": 0, "errores": 0, "sin_conexion": 0}
    for f in db().execute(q).scalars():
        if ids and f.id not in ids:
            continue
        r = dict(f.rastreo or {})
        ult = r.get("ultima_consulta")
        if not forzar and ult:
            try:
                if datetime.fromisoformat(ult) > limite:
                    continue
            except ValueError:
                pass
        if not conectada(f.naviera):
            res["sin_conexion"] += 1
            continue
        try:
            info, ev = consultar(f)
            r = dict(f.rastreo or {})
            r["eventos"] = ev[-40:] if isinstance(ev, list) else []
            f.rastreo = r
            if not info["eta"] and not info["nave"]:
                r.update({"ultima_consulta": now().isoformat(timespec="minutes"), "error": "La naviera aún no informa la ETA de este BL."})
                f.rastreo = r
            else:
                x = aplicar(f, info["eta"], info["nave"], "API", user, info["llego"])
                res["cambios"] += int(x["cambio_eta"])
                res["roleos"] += int(x["roleo"])
            res["consultadas"] += 1
        except Exception as e:  # noqa: BLE001 — una naviera caída no detiene a las demás
            r = dict(f.rastreo or {})
            r.update({"ultima_consulta": now().isoformat(timespec="minutes"), "error": str(e)[:250]})
            f.rastreo = r
            res["errores"] += 1
    avisar_sin_dato()
    return res


def avisar_sin_dato(hoy=None):
    """Importación en tránsito sin dato de la naviera (API o manual) hace más de N días: aviso para revisarla."""
    hoy = hoy or date.today()
    dias = int(param("navieras_dias_sin_dato", 3) or 3)
    n = 0
    for f in db().execute(select(ImportFollowup).where(ImportFollowup.estado == "EN_TRANSITO",
                                                       ImportFollowup.naviera != "")).scalars():
        r = f.rastreo or {}
        ult = r.get("ultima_consulta") if not r.get("error") else None
        try:
            ultd = datetime.fromisoformat(ult).date() if ult else None
        except ValueError:
            ultd = None
        if ultd is None or (hoy - ultd).days > dias:
            alerts.emit("IMPORT_NAVIERA_SIN_DATO", f"Sin dato de la naviera: {f.item} · BL {f.bl_numero or '(sin BL)'}",
                        f"Hace más de {dias} día(s) no hay ETA de {NAVIERAS.get(f.naviera, f.naviera)}"
                        + (f" ({r.get('error')})" if r.get("error") else "") + ". Revise el portal y regístrela a mano.",
                        "ImportFollowup", f.id, dedup_key=f"NAVSINDATO:{f.id}")
            n += 1
    return n


def tablero(hoy=None):
    hoy = hoy or date.today()
    out = []
    for f in db().execute(select(ImportFollowup).where(ImportFollowup.estado.in_(ACTIVOS))
                          .order_by(ImportFollowup.fecha_llegada)).scalars():
        r = f.rastreo or {}
        orig = r.get("eta_original")
        try:
            od = date.fromisoformat(orig) if orig else None
        except ValueError:
            od = None
        dif = (f.fecha_llegada - od).days if (f.fecha_llegada and od) else 0
        roleos = sum(1 for h in r.get("historial") or [] if h.get("nave_antes") and h.get("nave") and h["nave"] != h["nave_antes"])
        out.append({"f": f, "naviera": NAVIERAS.get(f.naviera, f.naviera or "—"), "eta": f.fecha_llegada, "eta_original": od,
                    "dif": dif, "roleos": roleos, "conectada": conectada(f.naviera) if f.naviera else False,
                    "ultima": r.get("ultima_consulta", ""), "fuente": r.get("fuente", ""), "error": r.get("error", ""),
                    "historial": list(reversed(r.get("historial") or []))[:10],
                    "semaforo": "err" if dif > 3 or roleos else ("warn" if dif > 0 or r.get("error") or not f.bl_numero else "ok")})
    return out
