"""V404 (28-dic-2026): picking avanzado recomendado para quienes validan (Líder Operativo, Asistente y Supervisores de
Almacén).

«No quieren estar editando o registrando uno por uno: que salga un picking recomendado, consolidado y por OV, con los lotes
recomendados y su fecha, como si todo se hubiera picado al 100 %, y solo editen (menos cantidad, otro lote) lo que su hoja
física de picking dice distinto. Solo Supervisor, Asistente de Almacén y Líder Operativo (los auxiliares se equivocan con la
presentación). Al confirmar pasa directo a la pre-guía; foto obligatoria de la hoja física.»

No hay reglas nuevas: la propuesta son los lotes RECOMENDADOS de la reserva (el más antiguo que cumple la vida útil mínima
del cliente, como ya los elige el módulo) y, donde la OV no tiene lote recomendado, el primero utilizable que vence antes.
Al confirmar se usan las mismas piezas del picking normal: iniciar (con la foto), registrar por lote repartiendo entre las
OV en orden (las mismas validaciones de lote, stock y vencimiento que el escaneo), «Todo listo» y la validación (que lleva a
la pre-guía). Lo que quedó INCOMPLETO no se valida solo: espera la decisión del saldo como siempre."""
from . import picking as pk
from . import picking_cliente as pc
from .core import BusinessError, audit, has_perm

PERM = "picking.avanzado"


def propuesta(ts):
    """Filas propuestas al 100 %: [{"k", "producto", "descripcion", "lote", "fp", "fv", "cantidad", "ovs": [(ov, q)],
    "opciones": [(lote, fv, libre)], "sin_lote": bool}]."""
    filas = []
    for f in pc.consolidado(ts):
        if f.get("por_liquidar") or f["pendiente"] <= 1e-9:
            continue
        ovs = {}
        for d in f["detalle"]:
            falta = max((d["cantidad"] or 0) - (d.get("hecho") or 0), 0)
            if falta > 1e-9:
                ovs[d["ov"]] = round(ovs.get(d["ov"], 0) + falta, 6)
        filas.append({"producto": f["producto"], "descripcion": f["descripcion"], "lote": f["lote"], "fp": f["fp"],
                      "fv": f["fv"], "cantidad": round(f["pendiente"], 6), "ovs": sorted(ovs.items()), "sin_lote": False})
    for f in pc.sin_lote(ts):
        if f["falta"] <= 1e-9:
            continue
        lotes = list(f["lotes"] or [])
        ovs = {}
        for t, _l, q in f["pares"]:
            ovs[t.order.numero] = round(ovs.get(t.order.numero, 0) + q, 6)
        primero = lotes[0] if lotes else None
        filas.append({"producto": f["producto"], "descripcion": f["descripcion"], "lote": primero.lote if primero else "",
                      "fp": primero.fecha_fab if primero else None, "fv": primero.fecha_venc if primero else None,
                      "cantidad": round(f["falta"], 6), "ovs": sorted(ovs.items()), "sin_lote": True})
    for i, x in enumerate(filas):
        x["k"] = str(i)
        x["opciones"] = _opciones(ts, x["producto"], x["lote"])
    return filas


def _opciones(ts, producto, actual):
    """Lotes que se pueden elegir al editar: los utilizables del producto en el almacén (vida útil del cliente y saldo)."""
    pares = pc._lineas_producto(ts, producto)
    out, vistos = [], set()
    for t, l in pares[:1]:
        for x in pk.lot_options(t, l, todos=True):
            if x["ok"] and x["lot"].lote not in vistos:
                vistos.add(x["lot"].lote)
                out.append((x["lot"].lote, x["lot"].fecha_venc, x["libre"]))
    if actual and actual not in vistos:
        out.insert(0, (actual, None, None))
    return out


def confirmar(user, ts, form, foto):
    """Registra lo propuesto (con lo editado) y cierra el picking del despacho. Devuelve el resumen."""
    if not has_perm(user, PERM):
        raise BusinessError("El picking avanzado es para el Líder Operativo, el Asistente y los Supervisores de Almacén.")
    if not foto:
        raise BusinessError("Adjunte la foto de la hoja física de picking.")
    activas = [t for t in ts if t.estado != "LISTO"]
    if not activas:
        raise BusinessError("Este despacho ya está picado.")
    filas = propuesta(activas)
    if not filas:
        raise BusinessError("No hay nada pendiente por picar en este despacho.")
    if any(t.estado == "PROGRAMADO" for t in activas):
        pc.iniciar(user, activas, foto)
    editadas, hecho = [], 0.0
    for x in filas:
        k = x["k"]
        try:
            q = float(form.get(f"q_{k}", x["cantidad"]))
        except (TypeError, ValueError):
            raise BusinessError(f"{x['producto']}: cantidad no válida.") from None
        lote = (form.get(f"lote_{k}") or x["lote"] or "").strip()
        if q < 0 or q > x["cantidad"] + 1e-6:
            raise BusinessError(f"{x['producto']}: la cantidad va de 0 a {x['cantidad']:g} (lo que falta picar).")
        if abs(q - x["cantidad"]) > 1e-9 or lote != x["lote"]:
            editadas.append({"producto": x["producto"], "propuesto": [x["lote"], x["cantidad"]], "picado": [lote, q]})
        if q <= 1e-9:
            continue
        if not lote:
            raise BusinessError(f"{x['producto']}: elija el lote que se picó.")
        pc.escaneo_sumar(user, activas, x["producto"], lote, q)
        hecho += q
    from ..db import db
    db().flush()
    from .picking_validacion import avance
    falta = any(avance(t.order) < 100 - 1e-9 for t in activas)
    pc.finalizar(user, activas, foto, "Picking avanzado (confirmado con la hoja física)", falta)
    db().flush()
    from . import picking_validacion as pv
    validadas = []
    for t in activas:  # pasa directo a la pre-guía; lo incompleto espera la decisión del saldo (como siempre)
        if pv.por_validar(t) and not any(d["tipo"] == "INCOMPLETO" for d in pv.diferencias(t)):
            pv.validar(t, user, comentario="Picking avanzado: confirmado con la hoja física", _auto=True)
            validadas.append(t.order.numero)
    audit(user, "PICKING_AVANZADO", "SalesOrder", ",".join(sorted(t.order.numero for t in activas)),
          {"foto": foto, "editadas": editadas, "filas": len(filas), "validadas": validadas, "incompleto": falta})
    return {"filas": len(filas), "editadas": len(editadas), "validadas": validadas, "incompleto": falta}
