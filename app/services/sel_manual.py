"""V241 (18-dic-2026): parte de la línea de SELECCIÓN MANUAL, como la hoja «SEL. MANUAL» del control de producción.

«Crea un rol asistente de producción – selección manual… solo registrar línea de selección manual… revisa solo la hoja
que dice selección manual, eso es lo único que rellena la encargada… registrar similar pero entendible como para un niño
de primaria… y hay campos automáticos».

Lo que la encargada llena (como en la hoja): fecha, turno, grano que se selecciona (código MP/GR), calidad (SUPERIOR o
EXTRA), lote, peso por saco (kg), OF, cliente, observación y, por cada selectora (o ZARANDA / EXTERNO): hora de inicio, hora
final, refrigerio, sacos que llenó, kg sueltos (saldo) y desmedro (kg).

Lo automático (mismas fórmulas de la hoja):
- horas de cada una = final − inicio − refrigerio (si termina pasada la medianoche, suma un día) · TOTAL HORAS = suma
- TOTAL DE SACOS = suma de sacos
- TOTAL MP (kg) = total de sacos × peso por saco + kg sueltos − desmedro
- TOTAL DESMEDRO = suma de desmedro · TOTAL = TOTAL MP + TOTAL DESMEDRO
- % rendimiento = TOTAL MP / TOTAL · % desmedro = TOTAL DESMEDRO / TOTAL · RATIO = TOTAL MP / TOTAL HORAS (kg por hora)
- mes y código del grano salen solos.
Se guarda como parte de producción de la línea SEL_MANUAL (lo ven el Jefe y los Asistentes de Producción)."""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Product, ProductionReport, StockLot, now
from .core import BusinessError, audit, has_perm

LINEA = "SEL_MANUAL"
PERM = "produccion.sel_manual"
TURNOS = ["TURNO 1", "TURNO 2", "FERIADO Y DOMINGO"]
CALIDADES = ["SUPERIOR", "EXTRA"]
FIJOS = ["ZARANDA", "EXTERNO"]  # filas que no son una selectora (máquina zaranda o personal externo)
# V241: la encargada solo dice si terminó; la liquidación la hace otro asistente de Producción (el parte le queda
# PENDIENTE de liquidar)
ESTADOS = {"EN PROCESO": "Aún se está seleccionando", "PENDIENTE": "Ya terminó la selección"}
MAX_FILAS = 12


def _num(v):
    if v in (None, ""):
        return 0.0
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        raise BusinessError(f"«{v}» no es un número.") from None


def _hora(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        return datetime.strptime(v[:5], "%H:%M")
    except ValueError:
        raise BusinessError(f"Hora inválida: «{v}» (use hh:mm).") from None


def horas(inicio, fin, refrigerio_min=0):
    """Como la hoja: =SI(final<inicio; final+1−inicio−refrigerio; final−inicio−refrigerio)×24."""
    a, b = _hora(inicio), _hora(fin)
    if a is None or b is None:
        return 0.0
    if b < a:
        b += timedelta(days=1)
    return round(max((b - a).total_seconds() / 3600.0 - (refrigerio_min or 0) / 60.0, 0.0), 4)


def calcular(peso_saco, filas):
    """Los campos automáticos de la hoja a partir de lo que llena la encargada."""
    peso = _num(peso_saco)
    out, th, sacos, saldo, desm = [], 0.0, 0.0, 0.0, 0.0
    for f in filas:
        h = horas(f.get("inicio"), f.get("fin"), _num(f.get("refrigerio_min")))
        sc, sl, ds = _num(f.get("sacos")), _num(f.get("saldo_kg")), _num(f.get("desmedro_kg"))
        th, sacos, saldo, desm = th + h, sacos + sc, saldo + sl, desm + ds
        out.append(dict(f, horas=round(h, 2), kg=round(max(sc * peso + sl - ds, 0.0), 2) if (sc or sl) else 0.0))
    total_mp = sacos * peso + saldo - desm
    total = total_mp + desm
    return {"filas": out, "total_horas": round(th, 2), "total_sacos": round(sacos, 2), "saldo_kg": round(saldo, 2),
            "total_mp_kg": round(total_mp, 2), "total_desmedro_kg": round(desm, 2), "total_kg": round(total, 2),
            "rend_pct": round(100.0 * total_mp / total, 2) if total else None,
            "desm_pct": round(100.0 * desm / total, 2) if total else None,
            "ratio_kg_hora": round(total_mp / th, 2) if th else None}


def productos():
    """Granos que se seleccionan: materia prima (MP) y granel (GR)."""
    return list(db().execute(select(Product).where(Product.code.like("MP-%") | Product.code.like("GR-%"))
                             .order_by(Product.descripcion)).scalars())


def lotes_por_producto():
    """{código: [{lote, fp, fv, cantidad}]} de los granos con stock (para elegir el lote)."""
    out = {}
    for x in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.product_code.like("MP-%")
                                                 | StockLot.product_code.like("GR-%"))
                          .order_by(StockLot.fecha_venc)).scalars():
        lst = out.setdefault(x.product_code, [])
        if not any(y["lote"] == x.lote for y in lst):
            lst.append({"lote": x.lote, "fv": x.fecha_venc.strftime("%d/%m/%Y") if x.fecha_venc else "",
                        "fp": x.fecha_fab.strftime("%d/%m/%Y") if x.fecha_fab else "", "cantidad": round(x.cantidad, 2)})
    return out


def _norm(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").upper()) if unicodedata.category(c) != "Mn")


def es_selectora(w, linea_dia=""):
    """V241: en la asistencia de Producción, la persona es de selección manual si su línea (la de ese día o la
    habitual), su sublínea o su puesto dicen «selección» / «selección manual»."""
    txt = " ".join(_norm(x) for x in (linea_dia, w.linea, w.sublinea, w.puesto))
    return "SEL_MANUAL" in txt or "SELECCION" in txt or "SEL. MANUAL" in txt


def selectoras(fecha=None):
    """V241: «las selectoras deben jalar de la asistencia de Producción, solo las personas que dicen selección /
    selección manual»: activas en la asistencia de Producción; primero las que vinieron ese día (asistencia o
    tardanza) y fuera las que faltaron. Devuelve [{nombre, vino}] + ZARANDA y EXTERNO."""
    from ..models import Attendance, Worker
    fecha = fecha or date.today()
    marcas = {a.worker_id: a for a in db().execute(select(Attendance).where(Attendance.fecha == fecha)).scalars()}
    out = []
    for w in db().execute(select(Worker).where(Worker.activo.is_(True)).order_by(Worker.nombre)).scalars():
        if (w.area or "Producción") != "Producción":
            continue
        a = marcas.get(w.id)
        if not es_selectora(w, a.linea if a else ""):
            continue
        if a is not None and _norm(a.estado) not in ("ASISTENCIA", "TARDANZA"):
            continue  # faltó, vacaciones o descanso médico ese día
        out.append({"nombre": w.nombre.strip().upper(), "vino": a is not None})
    out.sort(key=lambda x: (not x["vino"], x["nombre"]))
    return out + [{"nombre": n, "vino": None} for n in FIJOS]


def nombres(fecha=None):
    return [x["nombre"] for x in selectoras(fecha)]


def _filas(form_filas):
    out = []
    for f in form_filas:
        nombre = (f.get("nombre") or "").strip().upper()[:120]
        datos = [f.get(k) for k in ("inicio", "fin", "sacos", "saldo_kg", "desmedro_kg")]
        if not nombre and not any(datos):
            continue
        if not nombre:
            raise BusinessError("Falta el nombre de la selectora en una fila (o escriba ZARANDA o EXTERNO).")
        h = horas(f.get("inicio"), f.get("fin"), _num(f.get("refrigerio_min")))
        for k in ("sacos", "saldo_kg", "desmedro_kg", "refrigerio_min"):
            if _num(f.get(k)) < 0:
                raise BusinessError(f"{nombre}: no se aceptan números negativos.")
        out.append({"nombre": nombre, "inicio": (f.get("inicio") or "")[:5], "fin": (f.get("fin") or "")[:5],
                    "refrigerio_min": int(_num(f.get("refrigerio_min"))), "sacos": _num(f.get("sacos")),
                    "saldo_kg": _num(f.get("saldo_kg")), "desmedro_kg": _num(f.get("desmedro_kg")),
                    "rol": "seleccion" if nombre not in FIJOS else nombre.lower(), "horas_calc": h})
    if not out:
        raise BusinessError("Anote al menos una selectora (o la zaranda).")
    if len(out) > MAX_FILAS:
        raise BusinessError(f"Máximo {MAX_FILAS} filas por parte.")
    return out


def guardar(user, datos, filas, rep=None):
    """Registra (o corrige mientras no esté liquidado) el parte de selección manual."""
    if not has_perm(user, PERM):
        raise BusinessError("Registra la selección manual su encargada (Asistente de Producción – Selección Manual) o "
                            "Producción.")
    if rep is not None and (rep.linea != LINEA or rep.estado in ("LIQUIDADO", "ANULADO", "LIQ. EXT. LIQUIDADO")):
        raise BusinessError("Este parte ya no se puede cambiar (liquidado o anulado).")
    fecha = datos.get("fecha")
    if not isinstance(fecha, date):
        raise BusinessError("Indique la fecha.")
    if fecha > date.today():
        raise BusinessError("La fecha no puede ser futura.")
    turno = (datos.get("turno") or "").strip().upper()
    if turno not in TURNOS:
        raise BusinessError("Elija el turno.")
    code = (datos.get("producto") or "").strip().upper().split(" ")[0]
    p = db().get(Product, code) if code else None
    if p is None:
        raise BusinessError("Elija el grano que se selecciona (código MP o GR de la lista).")
    calidad = (datos.get("calidad") or "").strip().upper()
    if calidad not in CALIDADES:
        raise BusinessError("Elija la calidad: SUPERIOR o EXTRA.")
    peso = _num(datos.get("peso_saco"))
    if peso <= 0:
        raise BusinessError("Indique cuántos kg tiene cada saco (por ejemplo 50).")
    estado = (datos.get("estado") or "EN PROCESO").strip().upper()
    if estado not in ESTADOS:
        estado = "EN PROCESO"
    fs = _filas(filas)
    c = calcular(peso, fs)
    for f, x in zip(fs, c["filas"]):
        f["horas"], f["kg"] = x["horas"], x["kg"]
        f.pop("horas_calc", None)
    inicios = [f["inicio"] for f in fs if f["inicio"]]
    fines = [f["fin"] for f in fs if f["fin"]]
    nuevo = rep is None
    antes = None
    if nuevo:
        rep = ProductionReport(linea=LINEA, tipo="SELECCION", peso_entrada_kg=0, product_code=p.code,
                               user_id=user.id, inicio_ts=now())
        db().add(rep)
    else:
        antes = {"kg": rep.mp_kg, "desmedro": rep.desmedro_kg, "sacos": rep.sacos, "estado": rep.estado}
    rep.fecha, rep.turno, rep.product_code, rep.mp_codigo = fecha, turno, p.code, p.code
    rep.lote = (datos.get("lote") or "").strip().upper()[:60]
    if datos.get("of"):  # la OF la pone el asistente que liquida (la encargada no la llena)
        rep.of = (datos.get("of") or "").strip()[:30]
    rep.cliente = (datos.get("cliente") or "").strip().upper()[:120]
    rep.observacion = (datos.get("observacion") or "").strip()
    rep.peso_saco_kg, rep.sacos, rep.saldo_mp_kg = peso, c["total_sacos"], c["saldo_kg"]
    rep.peso_entrada_kg, rep.mp_kg, rep.granel_kg, rep.desmedro_kg = c["total_kg"], c["total_mp_kg"], 0.0, \
        c["total_desmedro_kg"]
    rep.rendimiento_pct, rep.desmedro_pct, rep.ratio_kg_hora = c["rend_pct"], c["desm_pct"], c["ratio_kg_hora"]
    rep.horas = c["total_horas"]
    rep.operarios = sum(1 for f in fs if f["nombre"] not in FIJOS)
    rep.hora_inicio, rep.hora_fin = (min(inicios) if inicios else ""), (max(fines) if fines else "")
    rep.colaboradores = fs
    rep.estado = estado
    rep.motivo_estado = "liquidar" if estado == "PENDIENTE" else ""
    if estado == "PENDIENTE" and rep.fin_ts is None:
        rep.fin_ts = now()
    rep.indicadores = dict(rep.indicadores or {}) | {"calidad": calidad, "formato": "SEL. MANUAL",
                                                     "mes": fecha.strftime("%m/%Y")}
    db().flush()
    audit(user, "PARTE_SEL_MANUAL" if nuevo else "PARTE_SEL_MANUAL_CORREGIDO", "ProductionReport", rep.id,
          {"producto": p.code, "lote": rep.lote, "kg": rep.mp_kg, "desmedro": rep.desmedro_kg, "sacos": rep.sacos,
           "antes": antes})
    return rep


def recientes(dias=31):
    desde = date.today() - timedelta(days=dias)
    return list(db().execute(select(ProductionReport).where(ProductionReport.linea == LINEA,
                                                            ProductionReport.fecha >= desde)
                             .order_by(ProductionReport.fecha.desc(), ProductionReport.id.desc())).scalars())
