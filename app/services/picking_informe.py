"""V246 (18-dic-2026): informe de lo que se hizo en el picking durante un día, en PDF y Excel.

«Que pueda arrojar un informe de lo que se hizo en picking durante el día en PDF y Excel.»

Del día elegido (y del almacén, si se filtra):
1. Resumen: OV trabajadas, unidades y kg picados, auxiliares, OV cerradas por el auxiliar, validadas, devueltas.
2. Por cliente y OV: auxiliar, hora de inicio y de cierre, estado (los mismos nombres del avance del picking), avance,
   quién validó y a qué hora.
3. Por auxiliar: OV, registros, unidades, kg y su primera y última hora de picking.
4. Detalle de lo picado: hora, auxiliar, cliente, OV, producto, lote, FP, FV, cantidad y kg.
5. Cambios y correcciones del día: cambios de lote, correcciones, devoluciones y borrados por cambio en SAP.
Solo lee: no cambia nada."""
from collections import OrderedDict
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select

from ..db import db
from ..models import PickingRecord, PickingTask, User

ESTADOS = {"POR_PICAR": "Por picar", "EN_PROCESO": "Picando ahora", "CERRADO": "Cerrado completo · por validar",
           "CERRADO_INCOMPLETO": "Cerrado incompleto · por validar", "VALIDADO": "Completo · validado",
           "VALIDADO_INCOMPLETO": "Incompleto · validado", "DEVUELTO": "Devuelto para corregir"}


def estado_tarea(t):
    """V245: estado de una OV en el avance del picking (la tarea más reciente de la OV)."""
    vf = t.validacion_final or {}
    ev = vf.get("estado") or ""
    incompleto = bool(vf.get("incompleto")) or vf.get("declarado") == "INCOMPLETO" or any(
        (d or {}).get("tipo") == "INCOMPLETO" for d in (vf.get("diferencias") or []))
    if ev == "OBSERVADO":
        return "DEVUELTO"
    if ev == "POR_VALIDAR":
        return "CERRADO_INCOMPLETO" if incompleto else "CERRADO"
    if ev in ("VALIDADO", "COINCIDE"):
        return "VALIDADO_INCOMPLETO" if vf.get("incompleto") else "VALIDADO"
    if t.estado == "LISTO":
        return "CERRADO"
    if t.estado == "EN_PROCESO":
        return "EN_PROCESO"
    return "POR_PICAR"


def estado_de(tareas):
    """V249: estado del despacho del cliente (varias OV), con la misma regla del avance del picking (V245)."""
    es = [estado_tarea(t) for t in tareas]
    abiertos = [e for e in es if e != "POR_PICAR"]
    if not abiertos:
        return "POR_PICAR"
    if "DEVUELTO" in abiertos:
        return "DEVUELTO"
    if "EN_PROCESO" in abiertos:
        return "EN_PROCESO"
    if "POR_PICAR" in es:  # V253: aún hay OV sin empezar
        return "POR_PICAR"
    if any(e.startswith("CERRADO") for e in abiertos):
        return "CERRADO_INCOMPLETO" if any(e.endswith("INCOMPLETO") for e in abiertos) else "CERRADO"
    return "VALIDADO_INCOMPLETO" if "VALIDADO_INCOMPLETO" in abiertos else "VALIDADO"


CLASES = {"POR_PICAR": "warn", "EN_PROCESO": "info", "CERRADO": "MEDIA", "CERRADO_INCOMPLETO": "ALTA", "VALIDADO": "ok",
          "VALIDADO_INCOMPLETO": "MEDIA", "DEVUELTO": "ALTA"}


def ultimas_por_ov(tareas):
    """V249: «se está repitiendo la OV (se reabrió)»: una fila por OV y almacén (su picking más reciente) y los
    anteriores como historial. Devuelve (ultimas, {id_de_la_ultima: [anteriores…]})."""
    por = {}
    for t in tareas:
        por.setdefault((t.order_id, t.warehouse_code), []).append(t)
    ultimas, hist = [], {}
    for k, ts in por.items():
        ts.sort(key=lambda x: x.id)
        ultimas.append(ts[-1])
        if len(ts) > 1:
            hist[ts[-1].id] = ts[:-1]
    orden = {t.id: i for i, t in enumerate(tareas)}
    ultimas.sort(key=lambda t: orden.get(t.id, 0))
    return ultimas, hist


def _hhmm(v):
    if not v:
        return ""
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v[:19])
        except ValueError:
            return ""
    return v.strftime("%H:%M")


def _del_dia(v, dia):
    if not v:
        return False
    if isinstance(v, str):
        return v[:10] == dia.isoformat()
    return v.date() == dia


def _nombres(ids):
    ids = [i for i in ids or [] if i]
    if not ids:
        return ""
    us = {u.id: u.nombre for u in db().execute(select(User).where(User.id.in_(ids))).scalars()}
    return ", ".join(us.get(i, str(i)) for i in ids)


def informe(dia=None, almacen=""):
    from .orders import kg_unidad
    from .picking_validacion import _objetivo
    dia = dia or date.today()
    ini, fin = datetime.combine(dia, time.min), datetime.combine(dia, time.max)
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.ts >= ini, PickingRecord.ts <= fin)
                             .order_by(PickingRecord.ts)).scalars())
    ids = {r.task_id for r in recs if r.task_id}
    st = select(PickingTask).where(or_(PickingTask.id.in_(ids or [-1]), PickingTask.fecha == dia,
                                       PickingTask.inicio_ts.between(ini, fin), PickingTask.fin_ts.between(ini, fin)))
    tareas = list(db().execute(st).scalars())
    # validadas o devueltas ese día (la fecha está en la validación final)
    for t in db().execute(select(PickingTask).where(PickingTask.validacion_final.isnot(None))
                          .where(PickingTask.id.notin_([x.id for x in tareas] or [-1]))
                          .where(PickingTask.fecha >= dia - timedelta(days=31))).scalars():
        vf = t.validacion_final or {}
        if any(_del_dia(vf.get(k), dia) for k in ("validado_ts", "devuelto_ts", "ts")):
            tareas.append(t)
    if almacen:
        tareas = [t for t in tareas if t.warehouse_code == almacen]
        ids_ok = {t.id for t in tareas}
        recs = [r for r in recs if r.task_id in ids_ok]
    tareas.sort(key=lambda t: ((t.order.customer.nombre if t.order and t.order.customer else ""), t.order.numero if t.order else ""))

    # 2. por cliente y OV
    ovs = []
    for t in tareas:
        o = t.order
        if o is None:
            continue
        obj = hecho = 0.0
        for l in o.lines:
            if l.activa:
                ob = _objetivo(l)
                obj += ob
                hecho += min(l.preparado or 0, ob)
        vf = t.validacion_final or {}
        e = estado_tarea(t)
        ovs.append({"cliente": o.customer.nombre if o.customer else "", "ov": o.numero, "almacen": t.warehouse_code,
                    "despacho": o.fecha_compromiso, "auxiliar": _nombres(t.asignados), "inicio": _hhmm(t.inicio_ts),
                    "cierre": _hhmm(vf.get("ts") if vf.get("estado") == "POR_VALIDAR" else t.fin_ts),
                    "estado": ESTADOS.get(e, e), "avance": round(100.0 * hecho / obj, 1) if obj else 100.0,
                    "validado_por": vf.get("validado_por") or vf.get("devuelto_por") or "",
                    "validado_hora": _hhmm(vf.get("validado_ts") or vf.get("devuelto_ts")),
                    "obs": (vf.get("observacion") or vf.get("motivo") or "")[:120], "_e": e})

    # 4. detalle de lo picado y 3. por auxiliar
    detalle, aux = [], OrderedDict()
    for r in recs:
        o = r.line.order if r.line is not None else None
        p = r.line.product if r.line is not None else None
        kg = round((r.cantidad or 0) * (kg_unidad(p) or 0), 3) if p is not None else 0.0
        quien = r.user.nombre if r.user else ""
        detalle.append({"hora": _hhmm(r.ts), "auxiliar": quien, "cliente": o.customer.nombre if o and o.customer else "",
                        "ov": o.numero if o else "", "producto": r.line.product_code if r.line else "",
                        "descripcion": (p.descripcion if p else "")[:60], "lote": r.lote,
                        "fp": r.fecha_produccion.strftime("%d/%m/%Y") if r.fecha_produccion else "",
                        "fv": r.fecha_venc.strftime("%d/%m/%Y") if r.fecha_venc else "",
                        "cantidad": round(r.cantidad or 0, 3), "kg": kg, "como": r.comentario or "Manual"})
        a = aux.setdefault(quien or "(sin nombre)", {"ovs": set(), "registros": 0, "unidades": 0.0, "kg": 0.0,
                                                     "primera": _hhmm(r.ts), "ultima": ""})
        a["ovs"].add(o.numero if o else "")
        a["registros"] += 1
        a["unidades"] += r.cantidad or 0
        a["kg"] += kg
        a["ultima"] = _hhmm(r.ts)
    por_aux = [{"auxiliar": k, "ovs": len(v["ovs"]), "registros": v["registros"], "unidades": round(v["unidades"], 2),
                "kg": round(v["kg"], 2), "primera": v["primera"], "ultima": v["ultima"]} for k, v in aux.items()]
    por_aux.sort(key=lambda x: -x["kg"])

    # 5. cambios y correcciones del día
    cambios = []
    for t in tareas:
        for c in t.cambios_lote or []:
            if _del_dia(c.get("ts"), dia):
                cambios.append({"hora": _hhmm(c.get("ts")), "ov": t.order.numero if t.order else "",
                                "cliente": t.order.customer.nombre if t.order and t.order.customer else "",
                                "producto": c.get("producto", ""), "antes": f"{c.get('lote_anterior', '')} "
                                f"({c.get('cantidad_anterior', '')})".strip(),
                                "despues": f"{c.get('lote_nuevo', '')} ({c.get('cantidad', '')})".strip(),
                                "motivo": c.get("motivo", ""), "quien": c.get("corregido_por") or c.get("user", ""),
                                "obs": (c.get("observacion") or "")[:120]})
    cambios.sort(key=lambda c: c["hora"])

    es = [x["_e"] for x in ovs]
    resumen = {"dia": dia, "almacen": almacen or "Todos", "ovs": len(ovs),
               "clientes": len({x["cliente"] for x in ovs}), "registros": len(detalle),
               "unidades": round(sum(x["cantidad"] for x in detalle), 2), "kg": round(sum(x["kg"] for x in detalle), 2),
               "auxiliares": len(por_aux), "cerradas": sum(1 for e in es if e.startswith("CERRADO")),
               "validadas": sum(1 for e in es if e.startswith("VALIDADO")),
               "incompletas": sum(1 for e in es if e.endswith("INCOMPLETO")),
               "devueltas": es.count("DEVUELTO"), "picando": es.count("EN_PROCESO"), "por_picar": es.count("POR_PICAR"),
               "cambios": len(cambios)}
    return {"resumen": resumen, "ovs": ovs, "por_aux": por_aux, "detalle": detalle, "cambios": cambios}


SECCIONES = [
    ("Por cliente y OV", "ovs", [("Cliente", "cliente"), ("OV", "ov"), ("Almacén", "almacen"), ("Despacho", "despacho"),
                                 ("Auxiliar", "auxiliar"), ("Inicio", "inicio"), ("Cierre", "cierre"),
                                 ("Estado", "estado"), ("Avance %", "avance"), ("Validó / devolvió", "validado_por"),
                                 ("Hora", "validado_hora"), ("Observación", "obs")]),
    ("Por auxiliar", "por_aux", [("Auxiliar", "auxiliar"), ("OV", "ovs"), ("Registros", "registros"),
                                 ("Unidades", "unidades"), ("Kg", "kg"), ("Primera hora", "primera"),
                                 ("Última hora", "ultima")]),
    ("Detalle de lo picado", "detalle", [("Hora", "hora"), ("Auxiliar", "auxiliar"), ("Cliente", "cliente"),
                                         ("OV", "ov"), ("Producto", "producto"), ("Descripción", "descripcion"),
                                         ("Lote", "lote"), ("FP", "fp"), ("FV", "fv"), ("Cantidad", "cantidad"),
                                         ("Kg", "kg"), ("Cómo", "como")]),
    ("Cambios y correcciones del día", "cambios", [("Hora", "hora"), ("Cliente", "cliente"), ("OV", "ov"),
                                                   ("Producto", "producto"), ("Antes", "antes"), ("Después", "despues"),
                                                   ("Motivo", "motivo"), ("Quién", "quien"), ("Observación", "obs")]),
]


def _v(x):
    if isinstance(x, date):
        return x.strftime("%d/%m/%Y")
    return x


def pdf(d):
    from .pdfreport import _PDF
    r = d["resumen"]
    titulo = f"Informe del picking del {r['dia']:%d/%m/%Y}"
    p = _PDF(titulo, f"Almacén: {r['almacen']} · Corporación Productiva · Módulo de Operaciones", orientacion="L")
    p.titulo_bloque(titulo, 1)
    p.indicadores([(str(r["ovs"]), "OV trabajadas", f"{r['clientes']} clientes"),
                   (f"{r['unidades']:,.2f}", "Unidades picadas", f"{r['registros']} registros"),
                   (f"{r['kg']:,.2f}", "Kg picados", ""), (str(r["auxiliares"]), "Auxiliares", ""),
                   (str(r["validadas"]), "OV validadas", f"{r['incompletas']} incompletas"),
                   (str(r["cerradas"]), "Cerradas por validar", ""), (str(r["picando"]), "Picando ahora", ""),
                   (str(r["por_picar"]), "Por picar", ""), (str(r["devueltas"]), "Devueltas", ""),
                   (str(r["cambios"]), "Cambios y correcciones", "")])
    for nombre, clave, cols in SECCIONES:
        p.titulo_bloque(nombre, 2)
        filas = d[clave]
        if not filas:
            p.parrafo("Sin registros.", 8.5)
            continue
        p.tabla([[(c, 1, True) for c, _ in cols]]
                + [[("" if f.get(k) is None else str(_v(f.get(k))), 1, False) for _, k in cols] for f in filas])
    return p.salida()


def xlsx(d):
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    r = d["resumen"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws.append([f"Informe del picking del {r['dia']:%d/%m/%Y}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Almacén: {r['almacen']}"])
    for k, t in (("ovs", "OV trabajadas"), ("clientes", "Clientes"), ("registros", "Registros"),
                 ("unidades", "Unidades picadas"), ("kg", "Kg picados"), ("auxiliares", "Auxiliares"),
                 ("validadas", "OV validadas"), ("incompletas", "Incompletas"), ("cerradas", "Cerradas por validar"),
                 ("picando", "Picando ahora"), ("por_picar", "Por picar"), ("devueltas", "Devueltas"),
                 ("cambios", "Cambios y correcciones")):
        ws.append([t, r[k]])
    ws.column_dimensions["A"].width = 28
    cab = PatternFill("solid", fgColor="DDEFE3")
    for nombre, clave, cols in SECCIONES:
        h = wb.create_sheet(nombre[:31])
        h.append([c for c, _ in cols])
        for c in h[1]:
            c.font, c.fill = Font(bold=True), cab
        for f in d[clave]:
            h.append([_v(f.get(k)) for _, k in cols])
        for i, (c, _) in enumerate(cols, start=1):
            h.column_dimensions[h.cell(1, i).column_letter].width = max(10, min(40, len(c) + 6))
        h.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
