"""V177 (15-dic-2026): lote del sticker que aún no está en SAP ni en el módulo («lote por liquidar»).

Producción a veces no liquida a tiempo (no usa el módulo todavía o se demora en SAP), y el auxiliar de almacén tiene en
la mano un producto cuyo lote no aparece en el sistema. Para no detener el picking:

- En el picking MANUAL, solo cuando el lote no está en el sistema, el auxiliar anota lo que dice el sticker: lote, fecha
  de producción y de vencimiento (obligatorias) y la cantidad.
- Lo anotado cuenta como picado. El lote queda en el módulo en el estado «Por liquidar» (no se ofrece a otras OV) y se
  avisa a la Jefatura de Operaciones, la Coordinación de Logística, la Jefatura de Producción y el Asistente de
  Producción para que lo liquiden en SAP. Si pasan más de «lote_por_liquidar_horas_urgente» horas, el aviso es URGENTE.
- En la validación final del picking el líder lo ve como «lote del sticker, por liquidar en SAP».
- La guía espera la liquidación: la pre-guía no se valida mientras la OV tenga un lote por liquidar.
- Cuando la actualización de stock de SAP trae ese lote, lo anotado pasa solo al lote real (como reserva ya picada), el
  lote «Por liquidar» desaparece y se cierran los avisos.
"""
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Alert, PickingRecord, Reservation, StockLot, now
from . import alerts
from . import lotes as _lotes
from .core import BusinessError, audit, param

ESTADO = "POR_LIQUIDAR"
MOTIVO = "LOTE_POR_LIQUIDAR"
ORIGEN = "STICKER_PICKING"
ROLES = ["JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"]


def es(lot):
    return lot is not None and lot.estado == ESTADO


def en_sistema(producto, almacen, lote):
    """El lote del producto existe en el módulo (lo trajo SAP o lo registró el módulo) con existencias en el almacén."""
    return next((x for x in db().execute(select(StockLot).where(
        StockLot.product_code == producto, StockLot.warehouse_code == almacen, StockLot.estado != ESTADO)).scalars()
        if _lotes.misma(x.lote, lote) and (x.cantidad or 0) > 1e-9), None)


def en_otro_almacen(producto, almacen, lote):
    """V218: el lote existe en SAP con existencias en OTRO almacén (p. ej. ALM-003 · Tránsito de Producción): no falta
    liquidarlo, falta el traslado en SAP al almacén del picking."""
    return next((x for x in db().execute(select(StockLot).where(
        StockLot.product_code == producto, StockLot.warehouse_code != almacen, StockLot.estado != ESTADO)
        .order_by(StockLot.cantidad.desc())).scalars()
        if _lotes.misma(x.lote, lote) and (x.cantidad or 0) > 1e-9), None)


FALTA_STOCK = "FALTA_STOCK"  # V226: el lote está en SAP en este almacén, pero con menos stock del que se picó


def falta_stock(lot):
    return lot is not None and (lot.origen or "") == FALTA_STOCK


OTRA_FECHA = "OTRA_FECHA"  # V247: el lote está en SAP, pero en físico también hay otra parte con otra FP/FV que SAP no tiene


def otra_fecha(lot):
    return lot is not None and (lot.origen or "") == OTRA_FECHA


def fechas_de_parte(lot):
    """V280: todas las fechas (FP, FV) de un lote anotado: las suyas y las de sus variantes (otra parte del mismo lote
    con otras fechas se anota en el MISMO lote, sin punto: «solo tenerlo con el lote y anotar la fecha»)."""
    from datetime import date as _date
    out = {(lot.fecha_fab, lot.fecha_venc)}
    for v in lot.variantes or []:
        try:
            out.add((_date.fromisoformat(v["fp"]) if v.get("fp") else None,
                     _date.fromisoformat(v["fv"]) if v.get("fv") else None))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def _sumar_variante(lot, fp, fv, q):
    """V280: suma q a las fechas (fp, fv) del lote anotado, guardándolas como variante si son otras."""
    vs = [dict(v) for v in (lot.variantes or [])]
    if not vs:
        if (lot.fecha_fab, lot.fecha_venc) == (fp, fv):
            return
        vs = [{"fp": lot.fecha_fab.isoformat() if lot.fecha_fab else "", "fv": lot.fecha_venc.isoformat() if lot.fecha_venc else "",
               "cantidad": round(float(lot.cantidad or 0), 6)}]
    k = (fp.isoformat() if fp else "", fv.isoformat() if fv else "")
    v = next((x for x in vs if (x.get("fp", ""), x.get("fv", "")) == k), None)
    if v is None:
        vs.append({"fp": k[0], "fv": k[1], "cantidad": round(float(q), 6)})
    else:
        v["cantidad"] = round(float(v.get("cantidad") or 0) + float(q), 6)
    lot.variantes = vs


def disponible_en(t, line, real):
    """V226: lo que la línea aún puede picar del lote real: lo suyo recomendado sin picar + lo que puede tomar."""
    from .picking import _picado_en, tomable
    propio = sum(max((r.cantidad or 0) - _picado_en(line, r.lot), 0) for r in line.reservations
                 if r.estado == "ACTIVA" and r.lot_id == real.id)
    return propio + max(tomable(real, t.order), 0)


def traslado_de(lot):
    """V218: el almacén desde el que falta trasladar el lote anotado ("" si lo que falta es liquidarlo)."""
    o = (lot.origen or "") if lot is not None else ""
    return o.split(":", 1)[1] if o.startswith("TRASLADO:") else ""


def falta_txt(lot):
    if otra_fecha(lot):
        return (f"falta registrar en SAP esta parte del lote (FP {lot.fecha_fab:%d/%m/%Y} · FV "
                f"{lot.fecha_venc:%d/%m/%Y})")
    if falta_stock(lot):
        return "falta regularizar el stock en SAP"
    w = traslado_de(lot)
    return f"falta el traslado en SAP de {w} a {lot.warehouse_code}" if w else "por liquidar en SAP"


def _pendiente(line):
    return max((line.cantidad or 0) - (line.despachado or 0) - (line.preparado or 0), 0)


def anotar(t, user, line, lote, fp, fv, cantidad, observacion="", bultos=None):
    """El auxiliar anota el lote del sticker (no está en el sistema). Cuenta como picado y avisa para liquidar en SAP."""
    from .customer_conditions import max_lots
    from .picking import _es_asignado, _no_por_validar, _picado_en, lotes_del_despacho, record
    from .stock import _release
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    from .picking import reanudar
    reanudar(t, user)  # V231
    if t.estado != "EN_PROCESO":
        raise BusinessError("Inicie el picking con su foto antes de registrar." if t.estado == "PROGRAMADO"
                            else "El picking ya está listo para despacho.")
    _no_por_validar(t)
    if line is None or line.order_id != t.order_id or not line.activa:
        raise BusinessError("Línea no encontrada.")
    lote = (lote or "").strip().upper()
    if not lote:
        raise BusinessError("Escriba el lote tal como figura en el sticker.")
    real = en_sistema(line.product_code, t.warehouse_code, lote)
    otras_fechas = False
    if real is not None:
        # V247: el mismo número de lote está en SAP, pero el sticker trae OTRA FP/FV: «en físico se tiene ese lote con esa
        # fecha (la de SAP) y también otra cantidad con diferente fecha»: esa otra parte se anota aparte, con sus
        # fechas, como «falta registrar en SAP» (no se descuenta de la parte que SAP sí tiene)
        from .picking import es_variante
        otras_fechas = bool(fp and fv and (fp != real.fecha_fab or fv != real.fecha_venc)
                            and not es_variante(real, fp, fv))
        # V226: el lote está en SAP, pero con menos stock del que hay en físico: lo que excede se anota aquí
        disp = disponible_en(t, line, real)
        if disp > 1e-9 and not otras_fechas:
            raise BusinessError(f"El lote {real.lote} de {line.product_code} sí está en el sistema con {disp:g} "
                                "disponibles para esta OV: regístrelos primero en la lista (o escanéelos). Si el sticker "
                                "dice OTRA fecha de producción o de vencimiento, escríbalas aquí abajo y registre: se "
                                "anota como otra parte del lote que falta registrar en SAP. Aquí también se anota lo que "
                                "se picó por encima del stock de SAP.")
        if not otras_fechas and not (fp and fv and es_variante(real, fp, fv)):  # V253: la fecha de otra variante se respeta
            fp, fv = real.fecha_fab or fp, real.fecha_venc or fv
    otro = en_otro_almacen(line.product_code, t.warehouse_code, lote) if real is None else None  # V218
    # V280: el lote está en este almacén con poco stock, pero el resto está en otro (p. ej. ALM-003 · Tránsito de
    # Producción): lo que se pica de más es por el traslado pendiente en SAP, no por regularizar el stock
    otro_tras = otro or (en_otro_almacen(line.product_code, t.warehouse_code, lote) if not otras_fechas else None)
    if otro is not None:
        fp = otro.fecha_fab or fp
        fv = otro.fecha_venc or fv
    if fp is None or fv is None:
        raise BusinessError("La fecha de producción y la de vencimiento del sticker son obligatorias.")
    if fp > date.today():
        raise BusinessError("La fecha de producción no puede ser posterior a hoy: revise el sticker.")
    if fv <= fp:
        raise BusinessError("La fecha de vencimiento debe ser posterior a la de producción: revise el sticker.")
    if fv < (t.order.fecha_compromiso or date.today()):
        raise BusinessError(f"El lote {lote} vence el {fv:%d/%m/%Y}, antes del despacho: no se puede usar.")
    q = float(cantidad or 0)
    if q <= 0:
        raise BusinessError("Indique la cantidad que picó de ese lote.")
    falta = _pendiente(line)
    if falta <= 1e-9:
        raise BusinessError(f"Ya se picó todo lo pedido de {line.product_code}: ya completó.")
    if q > falta + 1e-9:
        raise BusinessError(f"De {line.product_code} solo faltan {falta:g}.")
    s = db()
    lot = next((x for x in s.execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                            StockLot.warehouse_code == t.warehouse_code,
                                                            StockLot.estado == ESTADO)).scalars()
                if _lotes.misma(x.lote, lote) and ((not otras_fechas and not otra_fecha(x)) or (
                    otras_fechas and otra_fecha(x)))), None)
    # V280: si ya está anotado con OTRAS fechas, se anota en el MISMO lote (sin punto) con esas fechas como variante
    maxl = max_lots(t.order.customer)  # V170: máximo de lotes por producto en todo el despacho del cliente
    if maxl:
        en_uso = lotes_del_despacho(t, line.product_code, excluir_linea=line)
        for r in line.reservations:
            if r.estado == "ACTIVA" and (lot is None or r.lot_id != lot.id) and _picado_en(line, r.lot) > 1e-9:
                en_uso.add(r.lot_id)
        if len(en_uso) + (0 if lot is not None and lot.id in en_uso else 1) > maxl:
            raise BusinessError(f"{t.order.customer.nombre} acepta máximo {maxl} lote(s) por producto en su despacho: "
                                "complete con un lote que ya está usando.")
    if lot is None:
        # V273: un lote solo puede tener UN registro «por liquidar» con ese número exacto (regla de la base
        # «uq_lote_estado»). Si ya hay uno: con las mismas fechas se suma ahí; con otras fechas, aviso claro (antes se
        # intentaba crear otro igual y salía «Ocurrió un fallo en el sistema»)
        ya = s.execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                              StockLot.warehouse_code == t.warehouse_code, StockLot.lote == lote,
                                              StockLot.estado == ESTADO)).scalars().first()
        if ya is not None:
            lot = ya  # V280: el mismo lote anotado (sus otras fechas quedan como variante)
    if lot is None:
        lot = StockLot(product_code=line.product_code, warehouse_code=t.warehouse_code, lote=lote, cantidad=0,
                       estado=ESTADO, fecha_fab=fp, fecha_venc=fv, fecha_admision=date.today(),
                       origen=(OTRA_FECHA if otras_fechas else f"TRASLADO:{otro_tras.warehouse_code}"
                               if otro_tras is not None else FALTA_STOCK if real is not None else
                               f"TRASLADO:{otro.warehouse_code}" if otro is not None else ORIGEN), verificado=False,
                       motivo_estado=(f"En físico también hay esta parte del lote con FP {fp:%d/%m/%Y} · FV "
                                      f"{fv:%d/%m/%Y} (en SAP solo está con FP "
                                      f"{real.fecha_fab.strftime('%d/%m/%Y') if real.fecha_fab else '—'} · FV "
                                      f"{real.fecha_venc.strftime('%d/%m/%Y') if real.fecha_venc else '—'}): falta "
                                      "registrarla en SAP" if otras_fechas else
                                      f"Picado en {t.warehouse_code} por encima de su stock en SAP ({real.cantidad:g}); "
                                      f"el resto del lote está en SAP en {otro_tras.warehouse_code}: falta el traslado en "
                                      "SAP" if (otro_tras is not None and real is not None) else
                                      f"Picado por encima del stock de SAP del lote ({real.cantidad:g}): falta "
                                      "regularizar el stock en SAP" if real is not None else
                                      f"Picado en {t.warehouse_code}; en SAP está en {otro.warehouse_code}: falta el "
                                      "traslado en SAP" if otro is not None
                                      else "Anotado del sticker en el picking: falta liquidar en SAP"))
        s.add(lot)
        s.flush()
    elif falta_stock(lot) and otro_tras is not None:  # V280: ya anotado como «falta regularizar», pero es un traslado
        lot.origen = f"TRASLADO:{otro_tras.warehouse_code}"
        lot.motivo_estado = (f"Picado en {t.warehouse_code} por encima de su stock en SAP; el resto del lote está en SAP "
                             f"en {otro_tras.warehouse_code}: falta el traslado en SAP")
    if lot.cantidad and (fp, fv) not in fechas_de_parte(lot) or (lot.variantes or []):
        _sumar_variante(lot, fp, fv, q)  # V280: otra fecha del mismo lote, o se suma a la variante que ya tiene
    lot.cantidad = (lot.cantidad or 0) + q
    # lo recomendado aún no picado de los otros lotes de la línea se libera (la reserva sigue a lo picado, V169)
    quitar, anteriores = q, []
    for r in sorted([r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id != lot.id], key=lambda r: -r.id):
        if quitar <= 1e-9:
            break
        x = min(max((r.cantidad or 0) - _picado_en(line, r.lot), 0), quitar)
        if x <= 1e-9:
            continue
        anteriores.append(r.lot.lote)
        if x >= (r.cantidad or 0) - 1e-9:
            _release(r, f"Se picó el lote {lot.lote} del sticker (por liquidar en SAP)")
        else:
            r.cantidad -= x
        quitar -= x
    res = next((r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id == lot.id), None)
    if res is None:
        res = Reservation(ov_line_id=line.id, lot_id=lot.id, cantidad=0)
        s.add(res)
        line.reservations.append(res)
    res.cantidad = (res.cantidad or 0) + q
    s.flush()
    obs = (observacion or "").strip()
    t.cambios_lote = list(t.cambios_lote or []) + [{
        "ts": now().isoformat(timespec="seconds"), "user": user.nombre, "producto": line.product_code,
        "lote_anterior": ", ".join(dict.fromkeys(anteriores)), "lote_nuevo": lot.lote, "cantidad": q, "motivo": MOTIVO,
        "observacion": obs or ("Parte del lote con otra FP/FV: falta registrarla en SAP" if otra_fecha(lot) else
                               "Lote en " + traslado_de(lot) + ": falta el traslado en SAP" if traslado_de(lot)
                               else "Lote del sticker: no está en SAP ni en el módulo"), "por_liquidar": True, "traslado_de": traslado_de(lot), "falta_stock": falta_stock(lot),
        "fp": fp.isoformat(), "fv": fv.isoformat(), "lote_anterior_queda": "Disponible"}]
    record(t, user, line.id, q, lot.lote, fp, fv, f"Anotado del sticker ({falta_txt(lot)}). {obs}".strip(), bultos=bultos)
    _avisar(lot, t, user)
    audit(user, "LOTE_POR_LIQUIDAR_ANOTADO", "SalesOrder", t.order.numero,
          {"tarea": t.id, "producto": line.product_code, "lote": lot.lote, "fp": fp.isoformat(), "fv": fv.isoformat(),
           "cantidad": q, "observacion": obs})
    return lot


def _ovs(lot):
    return sorted({r.line.order.numero for r in lot.reservations if r.estado in ("ACTIVA", "CONSUMIDA")})


def _mensaje(lot, t=None, user=None):
    quien = f"{user.nombre} anotó del sticker en el picking" if user is not None else "Se anotó del sticker en el picking"
    cliente = f" (cliente {t.order.customer.nombre})" if t is not None and t.order.customer else ""
    base = (f"{quien} el lote {lot.lote} de {lot.product_code} {lot.product.descripcion if lot.product else ''} en "
            f"{lot.warehouse_code}: FP {lot.fecha_fab:%d/%m/%Y}, FV {lot.fecha_venc:%d/%m/%Y}, {lot.cantidad:g} unidades "
            f"picadas para la(s) OV {', '.join(_ovs(lot))}{cliente}. ")
    if otra_fecha(lot):  # V247
        return base + ("SAP tiene este lote, pero con otras fechas; en físico también hay esta parte con la FP y FV de "
                       "arriba. Registre en SAP esta parte del lote (con sus fechas) para que salga la guía. Cuando SAP "
                       "la traiga, se une sola y este aviso se cierra.")
    if falta_stock(lot):  # V226
        from .stock import reserved_qty  # noqa: F401
        reales = [x for x in db().execute(select(StockLot).where(StockLot.product_code == lot.product_code,
                                                                StockLot.warehouse_code == lot.warehouse_code,
                                                                StockLot.estado != ESTADO)).scalars()
                  if _lotes.misma(x.lote, lot.lote)]
        sap = sum(x.cantidad or 0 for x in reales)
        return base + (f"En SAP el lote tiene solo {sap:g} en {lot.warehouse_code}: se picaron {lot.cantidad:g} más de lo "
                       "que dice SAP. Regularice el stock en SAP (liquidación o ajuste) para que salga la guía. Cuando "
                       "SAP tenga el stock se une solo y este aviso se cierra.")
    w = traslado_de(lot)
    if w:  # V218
        return base + (f"En SAP el lote está en {w}, no en {lot.warehouse_code}: haga el traslado en SAP de {w} a "
                       f"{lot.warehouse_code} para que salga la guía. Al actualizar el stock de SAP se une solo y este "
                       "aviso se cierra.")
    return base + ("No está en SAP ni en el módulo: liquídelo en SAP para que salga la guía. Al actualizar el stock de "
                   "SAP se une solo y este aviso se cierra.")


def _avisar(lot, t, user):
    titulo = (f"Registrar en SAP: lote {lot.lote} de {lot.product_code} con FP {lot.fecha_fab:%d/%m/%Y} · FV "
              f"{lot.fecha_venc:%d/%m/%Y} (en físico, no está en SAP)" if otra_fecha(lot) else
              f"Regularizar stock en SAP: lote {lot.lote} de {lot.product_code} (se picó más de lo que dice SAP)"
              if falta_stock(lot) else
              f"Trasladar en SAP de {traslado_de(lot)} a {lot.warehouse_code}: lote {lot.lote} de {lot.product_code} "
              "(picking)" if traslado_de(lot) else f"Liquidar en SAP: lote {lot.lote} de {lot.product_code} (picking)")
    a = alerts.emit("LOTE_POR_LIQUIDAR", titulo,
                    _mensaje(lot, t, user), "StockLot", lot.id, creado_por=user, dedup_key=f"LOTE_LIQ:{lot.id}")
    if a is not None and a.mensaje != _mensaje(lot, t, user):  # se anotó más del mismo lote: el aviso dice el total
        a.mensaje = _mensaje(lot, t, user)
    return a


def pendientes_de_orden(order):
    """Lotes por liquidar que tiene la OV (reservados o ya consumidos)."""
    out = []
    for l in order.lines:
        for r in l.reservations:
            if r.estado in ("ACTIVA", "CONSUMIDA") and es(r.lot) and r.lot not in out:
                out.append(r.lot)
    return out


def bloqueados_calidad(order):
    """V228: lotes picados para la OV que Calidad aún no libera (bloqueados, observados, en fumigación…)."""
    out = []
    for l in order.lines:
        for r in l.reservations:
            if r.estado in ("ACTIVA", "CONSUMIDA") and r.lot is not None and r.lot.estado not in ("DISPONIBLE", ESTADO) \
                    and r.lot not in out:
                out.append(r.lot)
    return out


def _desde_parte(lotes):
    """V357: el parte de producción de ese lote (lote PT): se liquida en SAP en un clic desde el parte."""
    from sqlalchemy import select as _sel
    from ..models import ProductionReport
    txt = []
    for x in lotes:
        p = db().execute(_sel(ProductionReport).where(ProductionReport.product_code == x.product_code,
                                                      ProductionReport.lote_pt == x.lote)
                         .order_by(ProductionReport.id.desc()).limit(1)).scalars().first()
        if p is not None:
            txt.append(f"{x.lote}: parte #{p.id}")
    return (" Se liquida desde Producción → parte → «Liquidar en SAP» (" + "; ".join(txt) + ").") if txt else ""


def bloquea_guia(order):
    cal = bloqueados_calidad(order)  # V228
    if cal:
        from .stock import ESTADOS_LABEL
        return ("La guía espera que Calidad libere el lote " + ", ".join(
            f"{x.lote} ({x.product_code}, {ESTADOS_LABEL.get(x.estado, x.estado).lower()})" for x in cal) + ".")
    xs = pendientes_de_orden(order)
    if xs:
        liq = [x for x in xs if not traslado_de(x) and not falta_stock(x) and not otra_fecha(x)]
        otf = [x for x in xs if otra_fecha(x)]  # V253
        tra = [x for x in xs if traslado_de(x)]
        reg = [x for x in xs if falta_stock(x)]
        partes = []
        ya_en_sap = [x for x in liq if en_sistema(x.product_code, x.warehouse_code, x.lote) is not None]
        liq = [x for x in liq if x not in ya_en_sap]
        if ya_en_sap:  # V408: el lote ya está en SAP: lo que falta es stock libre, no la liquidación
            txt = []
            for x in ya_en_sap:
                real = en_sistema(x.product_code, x.warehouse_code, x.lote)
                libre = max((real.cantidad or 0) - _ocupado(real), 0)
                anotado = max(x.cantidad or 0, sum(r.cantidad or 0 for r in x.reservations
                                                     if r.estado in ("ACTIVA", "CONSUMIDA")))
                txt.append(f"{x.lote} ({x.product_code}): SAP ya lo tiene, pero con {libre:g} libre(s) para "
                           f"{anotado:g} anotado(s)")
            partes.append("Lote ya en SAP sin stock libre suficiente: " + "; ".join(txt)
                          + ". Revise lo reservado de ese lote o regularice el stock en SAP.")
        if liq:
            partes.append("La guía espera la liquidación en SAP del lote " + ", ".join(f"{x.lote} ({x.product_code})"
                                                                                    for x in liq)
                          + ", anotado del sticker en el picking." + _desde_parte(liq))
        if otf:
            partes.append("La guía espera que se registre en SAP la parte del lote " + ", ".join(
                f"{x.lote} ({x.product_code}, FP {x.fecha_fab:%d/%m/%Y} · FV {x.fecha_venc:%d/%m/%Y})" for x in otf)
                + " que está en físico con otras fechas.")
        if tra:  # V218
            partes.append("La guía espera el traslado en SAP " + ", ".join(
                f"del lote {x.lote} ({x.product_code}) de {traslado_de(x)} a {x.warehouse_code}" for x in tra) + ".")
        if reg:  # V226
            partes.append("La guía espera que se regularice en SAP el stock del lote " + ", ".join(
                f"{x.lote} ({x.product_code}, {x.cantidad:g} picados por encima de SAP)" for x in reg) + ".")
        return " ".join(partes) + " Cuando la actualización de SAP lo traiga se habilita sola."
    return ""


def _carga(b):
    return f"carga de stock #{b.id}" if b is not None else "revisión automática con el stock de SAP"


def unir_ya_en_sap(user=None):
    """V408: «si ya está liquidado lo que faltaba, ya no debe aparecer el mensaje ni la nota»: la unión del lote anotado con
    el que ya trajo SAP se hacía solo en algunas cargas de stock. También en cada actualización con SAP y al abrir las
    pre-guías (solo si hay lotes anotados por liquidar)."""
    s = db()
    almacenes = sorted({w for (w,) in s.execute(select(StockLot.warehouse_code).where(StockLot.estado == ESTADO)).all()})
    if not almacenes:
        return 0
    return al_cargar_stock(None, user, almacenes)


def al_cargar_stock(b, user, almacenes):
    """Tras la carga de stock de SAP: el lote que ya llegó toma lo anotado del sticker (reservas y picado)."""
    s = db()
    unidos = 0
    for p in list(s.execute(select(StockLot).where(StockLot.estado == ESTADO, StockLot.warehouse_code.in_(almacenes))).scalars()):
        reales = [x for x in s.execute(select(StockLot).where(StockLot.product_code == p.product_code,
                                                              StockLot.warehouse_code == p.warehouse_code,
                                                              StockLot.estado != ESTADO)).scalars()
                  if _lotes.misma(x.lote, p.lote) and (x.cantidad or 0) > 1e-9]
        if not reales:
            continue
        real = next((x for x in reales if x.estado == "DISPONIBLE"), reales[0])
        if otra_fecha(p):  # V247: se une solo cuando SAP ya trae el lote con esas fechas (y con stock para lo picado)
            from .picking import es_variante
            if not (es_variante(real, p.fecha_fab, p.fecha_venc)
                    or (real.fecha_fab, real.fecha_venc) == (p.fecha_fab, p.fecha_venc)):
                continue
        # V309: «cuando se vayan ingresando liquidaciones o ingresos de productos debe ir restando de lo que se anotó»:
        # lo que SAP ya tiene libre en el lote se descuenta de lo anotado; si no alcanza para todo, queda el saldo
        # (la pre-guía sigue esperando hasta que el saldo llegue a cero)
        libre = (real.cantidad or 0) - _ocupado(real)
        if libre <= 1e-9:
            continue
        # V411: lo que falta unir es lo que las OV aún tienen en el lote anotado (su cantidad podía quedar en 0 con una OV
        # todavía apuntándolo: ya no salía en el stock y la pre-guía seguía esperando)
        necesita = max(p.cantidad or 0, sum(r.cantidad or 0 for r in p.reservations if r.estado in ("ACTIVA", "CONSUMIDA")))
        if libre + 1e-9 < necesita:
            if _descontar(p, real, libre, b, user):
                unidos += 1
            continue
        ordenes = set()
        movido = 0.0
        for r in list(p.reservations):
            otra = next((x for x in real.reservations if x.ov_line_id == r.ov_line_id and x.estado == r.estado), None)
            if r.estado in ("ACTIVA", "CONSUMIDA"):
                movido += r.cantidad or 0
                ordenes.add(r.line.order)
            if otra is not None and r.estado in ("ACTIVA", "CONSUMIDA"):
                otra.cantidad = (otra.cantidad or 0) + (r.cantidad or 0)
                s.delete(r)
            else:
                r.lot = real
            if p.lote != real.lote:
                for rec in s.execute(select(PickingRecord).where(PickingRecord.line_id == r.ov_line_id,
                                                                 PickingRecord.lote == p.lote)).scalars():
                    rec.lote = real.lote
        for o in ordenes:
            if o.preguia and o.preguia.get("items"):
                pg = dict(o.preguia)
                items = []
                for it in pg["items"]:
                    it = dict(it)
                    it["lotes"] = [dict(x, lote=real.lote, por_liquidar=False) if otra_fecha(p) else
                                   dict(x, lote=real.lote, fv=real.fecha_venc.isoformat() if real.fecha_venc else x.get("fv", ""),
                                        fp=real.fecha_fab.isoformat() if real.fecha_fab else x.get("fp", ""), por_liquidar=False)
                                   if it.get("codigo") == p.product_code and _lotes.misma(x.get("lote", ""), p.lote) else x
                                   for x in it.get("lotes", [])]
                    items.append(it)
                pg["items"] = items
                o.preguia = pg
        motivo = f"SAP trajo el lote {real.lote} ({_carga(b)})"
        for k in (f"LOTE_LIQ:{p.id}", f"LOTE_LIQ_URG:{p.id}"):
            alerts.close_by_system(k, motivo)
        s.flush()
        from .stock import reserved_qty
        if _ocupado(real) > (real.cantidad or 0) + 1e-9 and movido > 1e-9:  # V309: sin contar dos veces lo guiado
            alerts.emit("LOTE_POR_LIQUIDAR", f"Lote {real.lote} de {real.product_code}: SAP trajo menos de lo picado",
                        f"Se picaron {movido:g} del sticker y SAP tiene {real.cantidad:g} en {real.warehouse_code} para el "
                        f"lote {real.lote}. Revise la liquidación.", "StockLot", real.id, prioridad="ALTA",
                        dedup_key=f"LOTE_LIQ_MENOS:{real.id}:{b.id if b is not None else 0}")
        audit(user, "LOTE_POR_LIQUIDAR_UNIDO", "StockLot", real.id,
              {"lote": real.lote, "producto": real.product_code, "almacen": real.warehouse_code, "cantidad": movido,
               "ov": sorted(o.numero for o in ordenes), "carga": b.id if b is not None else None, "anotado": p.lote})
        _repuntar(p.id, real.id)
        s.expire(p)
        s.delete(p)
        s.flush()
        unidos += 1
    try:  # V229: el lote que dejó de recomendarse por «no hay en físico» vuelve si SAP trae otra cantidad
        from .picking_casos import revisar_rellenados
        revisar_rellenados()
    except Exception:  # noqa: BLE001 — no detiene la carga de stock
        pass
    return unidos


def _pendiente_sap_de(line, cache):
    """Fracción (0 a 1) de lo despachado de la línea que aún NO está en guías de SAP: por OV y producto, lo consumido
    menos lo que suman sus guías de SAP, repartido en proporción (una OV puede salir en varias guías)."""
    from sqlalchemy import func
    from ..models import SapMovement
    o = line.order
    if o is None:
        return 1.0
    k = (o.id, line.product_code)
    if k in cache:
        return cache[k]
    consumido = sum(x.cantidad or 0 for l in o.lines if l.product_code == line.product_code
                    for x in l.reservations if x.estado == "CONSUMIDA")
    nums = [n for n in (o.numero, getattr(o, "sap_docnum", "")) if n]
    guiado = 0.0
    if nums:
        guiado = float(db().execute(select(func.coalesce(func.sum(SapMovement.cantidad), 0)).where(
            SapMovement.tipo == "GUIA", SapMovement.ov_numero.in_(nums),
            SapMovement.product_code == line.product_code)).scalar() or 0.0)
    frac = 1.0 if consumido <= 1e-9 else max(consumido - guiado, 0.0) / consumido
    cache[k] = frac
    return frac


def _ocupado(real):
    """V309: lo del lote de SAP que ya es de otras OV. «La guía también resta del stock»: lo que salió con guía YA
    REGISTRADA EN SAP ya no está en el stock que trae SAP (no se cuenta dos veces); lo reservado (activo) y lo
    despachado cuya guía aún no está en SAP, sí."""
    from .stock import reserved_qty
    pendiente_sap = 0.0
    _cache = {}
    for r in real.reservations:
        if r.estado != "CONSUMIDA":
            continue
        o = r.line.order if r.line is not None else None
        # V411: también la guía hecha directamente en SAP (la OV ya figura guiada por una guía de SAP): antes
        # solo contaba la guía creada por el módulo y lo guiado en SAP se restaba dos veces (el lote parecía sin stock)
        # (revisión: «despachado» o el estado DESPACHADA no sirven: el despacho del módulo los pone antes de estar en SAP.
        # Una OV puede salir en varias guías: lo despachado de la línea cuenta como «ya en SAP» solo hasta lo que sus
        # guías de SAP ya suman; el resto sigue ocupando el lote)
        en_sap = bool(o is not None and (((o.preguia or {}).get("sap") or {}).get("docnum")))  # V309, como antes
        if not en_sap:
            frac = _pendiente_sap_de(r.line, _cache) if r.line is not None else 1.0
            pendiente_sap += (r.cantidad or 0) * frac
    return reserved_qty(real) + pendiente_sap


def _descontar(p, real, q, b, user):
    """V309: pasa «q» de lo anotado (p, por liquidar) al lote de SAP (real): reservas y pre-guías por esa cantidad; el
    resto sigue anotado (saldo). Devuelve lo descontado."""
    s = db()
    resto, por_orden = q, {}
    for r in sorted([r for r in p.reservations if r.estado in ("ACTIVA", "CONSUMIDA")], key=lambda r: r.id):
        if resto <= 1e-9:
            break
        x = min(r.cantidad or 0, resto)
        if x <= 1e-9:
            continue
        otra = next((y for y in real.reservations if y.ov_line_id == r.ov_line_id and y.estado == r.estado), None)
        if otra is None:
            from ..models import Reservation
            otra = Reservation(ov_line_id=r.ov_line_id, lot_id=real.id, cantidad=0, estado=r.estado)
            s.add(otra)
            real.reservations.append(otra)
        otra.cantidad = (otra.cantidad or 0) + x
        r.cantidad = (r.cantidad or 0) - x
        if r.cantidad <= 1e-9:
            s.delete(r)
        o = r.line.order
        por_orden[o] = por_orden.get(o, 0.0) + x
        resto -= x
    hecho = q - resto
    if hecho <= 1e-9:
        return 0.0
    p.cantidad = max(round((p.cantidad or 0) - hecho, 6), 0.0)  # revisión: nunca negativo (V411: podía quedar en 0)
    for o, x in por_orden.items():  # la pre-guía: esa cantidad ya es del lote de SAP; el resto sigue «por liquidar»
        if not (o.preguia and o.preguia.get("items")):
            continue
        pg = dict(o.preguia)
        items = []
        for it in pg["items"]:
            it = dict(it)
            if it.get("codigo") == p.product_code:
                nuevos, falta = [], x
                for l in it.get("lotes", []):
                    if falta > 1e-9 and l.get("por_liquidar") and _lotes.misma(l.get("lote", ""), p.lote):
                        y = min(float(l.get("cantidad") or 0), falta)
                        falta -= y
                        nuevos.append(dict(l, lote=real.lote, cantidad=y, por_liquidar=False,
                                           fp=real.fecha_fab.isoformat() if real.fecha_fab and not otra_fecha(p) else l.get("fp", ""),
                                           fv=real.fecha_venc.isoformat() if real.fecha_venc and not otra_fecha(p) else l.get("fv", "")))
                        if float(l.get("cantidad") or 0) - y > 1e-9:
                            nuevos.append(dict(l, cantidad=round(float(l.get("cantidad") or 0) - y, 6)))
                    else:
                        nuevos.append(l)
                it["lotes"] = nuevos
            items.append(it)
        pg["items"] = items
        o.preguia = pg
    a = s.execute(select(Alert).where(Alert.dedup_key == f"LOTE_LIQ:{p.id}", Alert.estado.notin_(alerts.CERRADOS))).scalars().first()
    if a is not None:
        a.mensaje = (f"SAP ya trajo {hecho:g} ({_carga(b)}); falta {p.cantidad:g}. " + _mensaje(p))[:4000]
    audit(user, "LOTE_POR_LIQUIDAR_DESCONTADO", "StockLot", real.id,
          {"lote": real.lote, "producto": real.product_code, "almacen": real.warehouse_code, "descontado": hecho,
           "saldo": p.cantidad, "ov": sorted(o.numero for o in por_orden), "carga": b.id if b is not None else None, "anotado": p.id})
    s.flush()
    return hecho


def _repuntar(de, a):
    """Lo que quedó registrado con el lote anotado (registros de Calidad, certificados…) pasa al lote real de SAP."""
    from sqlalchemy import update
    from ..db import Base
    s = db()
    s.flush()
    for tabla in Base.metadata.sorted_tables:
        for col in tabla.columns:
            if tabla.name != "stock_lots" and any(fk.column.table.name == "stock_lots" for fk in col.foreign_keys):
                s.execute(update(tabla).where(col == de).values({col.name: a}))


def avisar_urgentes(ahora=None):
    """Lo anotado que sigue sin liquidar pasado el plazo: aviso URGENTE a los mismos perfiles."""
    ahora = ahora or now()
    horas = float(param("lote_por_liquidar_horas_urgente", 24) or 24)
    n = 0
    for a in db().execute(select(Alert).where(Alert.dedup_key.like("LOTE_LIQ:%"), Alert.estado.notin_(alerts.CERRADOS))).scalars():
        if a.creado_ts is None or a.creado_ts > ahora - timedelta(hours=horas):
            continue
        lot = db().get(StockLot, int(a.dedup_key.split(":")[1]))
        if not es(lot):
            continue
        alerts.emit("LOTE_POR_LIQUIDAR", (f"URGENTE: trasladar en SAP el lote {lot.lote} de {lot.product_code} de "
                                          f"{traslado_de(lot)} a {lot.warehouse_code}" if traslado_de(lot) else
                                          f"URGENTE: liquidar en SAP el lote {lot.lote} de {lot.product_code}"),
                    f"Lleva más de {horas:g} h sin resolver y la guía de la(s) OV {', '.join(_ovs(lot))} espera. "
                    + _mensaje(lot), "StockLot", lot.id, prioridad="ALTA", dedup_key=f"LOTE_LIQ_URG:{lot.id}")
        n += 1
    return n
