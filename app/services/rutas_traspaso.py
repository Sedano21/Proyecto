"""V150 (07-dic-2026): lo que el chofer y Almacén ya registraron en una ruta no se pierde cuando Distribución vuelve a
subir la programación.

«Que se guarde como borrador lo que el chofer vaya subiendo a sus rutas a pesar que el coordinador de distribución haya
vuelto a subir la programación… hoy el chofer ya había registrado info sobre su ruta y el coordinador volvió a subir
la programación porque estaba mal o faltaba algo, por ello se volvió a borrar todo lo que registró el chofer.»

Al subir la programación, la ruta anterior aún no salida de la misma unidad o del mismo chofer se anula y se crea una
nueva (V96/V112). Ahora, antes de dejarla anulada, su registro pasa a la ruta nueva:
- aviso de unidad lista y quiénes cargan, fotos (unidad, carga, zona limpia…), gastos y pernocte;
- la revisión de cada guía y las novedades (faltantes, sobrantes, observación de calidad) de los clientes que siguen en
  la ruta nueva;
- el checklist vehicular, el combustible y las incidencias registrados para esa ruta;
- la validación de la carga, la de Seguridad y los vistos buenos solo si la carga no cambió (mismos clientes y
  productos); si cambió, se vuelven a dar y la ruta lo indica.
"""
from sqlalchemy import select

from ..db import db
from ..models import FuelLog, Incident, Route, VehicleChecklist, now


def tiene_registro(r):
    ac = r.aviso_carga or {}
    return bool(ac.get("lista") or ac.get("respuesta") or ac.get("checklists") or ac.get("novedades")
                or ac.get("obs_calidad") or any((r.fotos or {}).values()) or r.gastos or r.pernocte
                or (r.carga_chofer or {}) or r.vistos_buenos or r.carga_validada)


def elegir_anterior(anuladas_ids, nueva):
    """De las rutas que la programación anuló, la de la misma unidad o el mismo chofer (y viaje), con registro."""
    cands = []
    for i in anuladas_ids or []:
        r = db().get(Route, i)
        if r is None or r.id == nueva.id or not tiene_registro(r):
            continue
        misma = ((nueva.vehicle_id and r.vehicle_id == nueva.vehicle_id) or
                 (nueva.driver_id and r.driver_id == nueva.driver_id))
        if misma and (r.viaje or 1) == (nueva.viaje or 1):
            cands.append(r)
    return max(cands, key=lambda r: r.id) if cands else None


def _firma_carga(r):
    """Clientes y productos de la ruta (para saber si la carga cambió)."""
    out = set()
    for st in r.stops:
        for ln in st.order.lines:
            if ln.activa:
                out.add((st.order_id, ln.product_code, round(float(ln.cantidad or 0), 6)))
    return out


def traspasar(user, anterior, nueva):
    """Pasa a la ruta nueva lo registrado en la anterior. Devuelve el resumen de lo pasado."""
    from .rutas_manual import _log
    oids = {st.order_id for st in nueva.stops}
    lineas = {ln.id for st in nueva.stops for ln in st.order.lines}
    misma_carga = _firma_carga(anterior) == _firma_carga(nueva)
    pasado = []
    ac_a, ac_n = dict(anterior.aviso_carga or {}), dict(nueva.aviso_carga or {})
    for k in ("lista", "respuesta"):
        if ac_a.get(k) and not ac_n.get(k):
            ac_n[k] = ac_a[k]
            pasado.append({"lista": "unidad lista", "respuesta": "quiénes cargan"}[k])
    chk = {k: v for k, v in (ac_a.get("checklists") or {}).items() if str(k).isdigit() and int(k) in oids}
    if chk:
        ac_n["checklists"] = dict(chk, **(ac_n.get("checklists") or {}))
        pasado.append(f"{len(chk)} guía(s) revisada(s)")
    nov = [x for x in ac_a.get("novedades") or [] if (x.get("order_line_id") in lineas) or not x.get("order_line_id")]
    if nov:
        base = list(ac_n.get("novedades") or [])
        for x in nov:
            base.append(dict(x, n=len(base) + 1))
        ac_n["novedades"] = base
        pasado.append(f"{len(nov)} novedad(es) de la carga")
    ocal = list(ac_a.get("obs_calidad") or [])
    if ocal:
        base = list(ac_n.get("obs_calidad") or [])
        for x in ocal:
            base.append(dict(x, n=len(base) + 1))
        ac_n["obs_calidad"] = base
        pasado.append(f"{len(ocal)} observación(es) de calidad")
    nueva.aviso_carga = ac_n
    fotos = {k: list(v or []) for k, v in (nueva.fotos or {}).items()}
    nf = 0
    for etapa, lista in (anterior.fotos or {}).items():
        if lista:
            fotos[etapa] = list(lista) + fotos.get(etapa, [])
            nf += len(lista)
    if nf:
        nueva.fotos = fotos
        pasado.append(f"{nf} foto(s)")
    if anterior.gastos:
        nueva.gastos = list(anterior.gastos) + list(nueva.gastos or [])
        pasado.append(f"{len(anterior.gastos)} gasto(s)")
    if anterior.pernocte:
        nueva.pernocte = list(anterior.pernocte) + list(nueva.pernocte or [])
    if anterior.km_salida is not None and nueva.km_salida is None:
        nueva.km_salida = anterior.km_salida
    if misma_carga:  # la carga no cambió: siguen valiendo las validaciones y los vistos buenos
        for campo in ("carga", "carga_chofer", "seguridad", "autorizacion_seguridad", "checklist"):
            if getattr(anterior, campo) and not getattr(nueva, campo):
                setattr(nueva, campo, getattr(anterior, campo))
        if anterior.carga_validada:
            nueva.carga_validada = True
        if anterior.vistos_buenos:
            nueva.vistos_buenos = dict(anterior.vistos_buenos, **(nueva.vistos_buenos or {}))
            pasado.append("vistos buenos")
    elif anterior.vistos_buenos or anterior.carga_validada or (anterior.carga_chofer or {}):
        nueva.advertencias = list(nueva.advertencias or []) + [
            "La programación cambió la carga: la validación de la carga y los vistos buenos se vuelven a dar."]
        if nueva.driver is not None and nueva.driver.user_id:  # la revisión de guías que sigue vigente
            from .chofer_v143 import validacion_chofer
            from ..models import User
            u = db().get(User, nueva.driver.user_id)
            if u is not None:
                validacion_chofer(nueva, u)
    # registros en otras tablas: checklist vehicular, combustible e incidencias
    for modelo, nombre in ((VehicleChecklist, "checklist vehicular"), (FuelLog, "combustible"), (Incident, "incidencia")):
        filas = list(db().execute(select(modelo).where(modelo.route_id == anterior.id)).scalars())
        for f in filas:
            f.route_id = nueva.id
        if filas:
            pasado.append(f"{len(filas)} {nombre}(s)")
    if pasado:
        txt = ", ".join(pasado)
        nueva.advertencias = list(nueva.advertencias or []) + [
            f"Se conservó lo registrado en la ruta #{anterior.id} (reemplazada por la programación subida): {txt}."]
        _log(nueva, user, "registro conservado", f"ruta #{anterior.id}", f"ruta #{nueva.id}", txt)
        _log(anterior, user, "registro pasado", f"ruta #{anterior.id}", f"ruta #{nueva.id}", txt)
        anterior.advertencias = list(anterior.advertencias or []) + [
            f"Lo registrado pasó a la ruta #{nueva.id} ({now():%d/%m %H:%M})."]
    db().flush()
    return pasado
