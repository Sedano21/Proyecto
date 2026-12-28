"""V43 (14-nov-2026): un solo picking por cliente, fecha de despacho y almacén.

Las reglas no cambian: cada OV sigue con su tarea de picking (asignación, foto de inicio, registro por lote y foto de
listo). Aquí se hacen juntas: se asigna una vez, se inicia una vez, el auxiliar ve una sola lista consolidada por
producto y lote (la suma de todas las OV del cliente para ese despacho) y registra lo que pickeó; el sistema lo reparte
entre las OV en orden. Al final, una sola foto marca listas todas las OV."""
from collections import OrderedDict

from sqlalchemy import select

from ..db import db
from ..models import PickingRecord, PickingTask, SalesOrder, now
from . import lotes
from . import picking as pk
from .core import BusinessError, audit, has_perm


def _ubic(lot):
    """V81: todas las ubicaciones del lote con su cantidad («RACK A.5: 50 · RACK B.3: 20»)."""
    from .v30 import ubicaciones_de
    return " · ".join(x["ubicacion"] + (f": {x['cantidad']:g}" if x["cantidad"] is not None else "") for x in ubicaciones_de(lot))


def tareas(customer_id, fecha, almacen):
    """Tareas de picking de las OV del cliente con esa fecha de despacho (comprometida) en ese almacén."""
    q = (select(PickingTask).join(SalesOrder, PickingTask.order_id == SalesOrder.id)
         .where(SalesOrder.customer_id == int(customer_id), SalesOrder.fecha_compromiso == fecha,
                PickingTask.warehouse_code == almacen)
         .order_by(SalesOrder.fecha_compromiso, SalesOrder.numero, PickingTask.id))
    # V187: una OV con faltante tiene otra tarea (la del faltante): se pica con la más reciente
    por_ov = OrderedDict()
    from .stock import ORDEN_ESTADOS_CERRADOS
    from .picking_peso import es_almacen_peso
    peso = es_almacen_peso(almacen)
    for t in db().execute(q).scalars():
        if t.order.estado in ORDEN_ESTADOS_CERRADOS or t.order.estado == "BORRADOR":
            # V318: en el almacén por peso (1524), la OV ya guiada a la que aún le falta se puede completar
            if not (peso and saldo_guiada(t.order) > 1e-9):
                continue  # V235: las OV anuladas, cerradas o que ya salieron no aparecen en el picking
        por_ov[t.order_id] = t
    return list(por_ov.values())


DESPACHADAS = ("DESPACHADA", "ENTREGA_PARCIAL", "ENTREGADA")


def pendiente_linea(l):
    """V363: «se hace la guía antes de completar el picking en el módulo: si se guió incompleto debe dejar terminar de
    picar lo que falta». Lo picado ya incluye lo que salió con la guía de SAP (el módulo no lo descuenta): lo hecho es
    el MAYOR entre lo despachado y lo picado, no la suma (antes se contaba dos veces y no dejaba picar el resto). En una OV
    ya despachada que se completa (V318, lo picado se reinició), sigue la suma."""
    if not l.activa:
        return 0.0
    q, desp, prep = l.cantidad or 0, l.despachado or 0, l.preparado or 0
    if l.order is not None and l.order.estado in DESPACHADAS:
        return max(q - desp - prep, 0.0)
    return max(q - max(desp, prep), 0.0)


def saldo_guiada(o):
    """V318: lo que le falta a una OV que ya salió con guía (parcial): pedido − lo ya despachado (o preparado)."""
    if o is None:
        return 0.0
    if o.estado in ("DESPACHADA", "ENTREGA_PARCIAL", "ENTREGADA"):
        return sum(max((l.cantidad or 0) - max(l.despachado or 0, l.preparado or 0), 0) for l in o.lines if l.activa)
    # V318: guiada en SAP (su pre-guía ya tiene guía) pero en el módulo aún «preparada»: lo que falta preparar
    if guiada(o) and o.estado not in ("CANCELADA", "BORRADOR", "ENTREGADA", "CERRADA"):
        return sum(pendiente_linea(l) for l in o.lines if l.activa)  # V382: misma regla que V363 (sin contar dos veces)
    return 0.0


def completar_guiada(user, t):
    """V318: «a pesar de estar guiada me deje completar»: abre otro picking (como un faltante) por el saldo de la OV ya
    guiada. Lo preparado que ya salió con la guía deja de contarse como «preparado» (solo queda en «despachado»)."""
    from . import picking as pk
    from .picking_validacion import _crear_faltante
    o = t.order
    saldo = saldo_guiada(o) if o.estado in DESPACHADAS else sum(pendiente_linea(l) for l in o.lines)
    if saldo <= 1e-9:
        raise BusinessError("Esta OV ya no tiene saldo por completar.")
    abiertas = [x for x in pk.tasks_of(o) if x.estado != "LISTO"]
    if abiertas:
        return abiertas[-1]
    if o.estado in DESPACHADAS:  # V318: lo preparado que ya salió deja de contarse (en la OV abierta no hace falta, V363)
        for l in o.lines:
            if l.activa:
                l.preparado = max((l.preparado or 0) - (l.despachado or 0), 0.0)
    from datetime import date as _d
    nueva = _crear_faltante(t, user, _d.today())
    from .core import audit as _audit
    _audit(user, "PICKING_COMPLETAR_GUIADA", "SalesOrder", o.numero, {"tarea": nueva.id, "saldo": saldo_guiada(o)})
    return nueva


def guiada(o):
    """V280: la OV ya tiene guía: salió en SAP (entrega con número), ya figura despachada o la OV pasó a despachada o
    entregada. Se sigue mostrando en el picking con «✅ GUIADO»."""
    if o is None:
        return False
    if o.estado in ("DESPACHADA", "ENTREGADA", "ENTREGA_PARCIAL"):
        return True
    if (((o.preguia or {}).get("sap") or {}).get("docnum")):
        return True
    activas = [l for l in o.lines if l.activa]
    return bool(activas) and all((l.cantidad or 0) - (l.despachado or 0) <= 1e-9 for l in activas) and \
        any((l.despachado or 0) > 0 for l in activas)


def tareas_guiadas(customer_id, fecha, almacen):
    """V280: OV del mismo despacho que ya salieron con su guía (despachadas o entregadas): no se pican, pero se ven."""
    q = (select(PickingTask).join(SalesOrder, PickingTask.order_id == SalesOrder.id)
         .where(SalesOrder.customer_id == int(customer_id), SalesOrder.fecha_compromiso == fecha,
                PickingTask.warehouse_code == almacen,
                SalesOrder.estado.in_(("DESPACHADA", "ENTREGADA", "ENTREGA_PARCIAL")))
         .order_by(SalesOrder.numero, PickingTask.id))
    por_ov = OrderedDict()
    for t in db().execute(q).scalars():
        por_ov[t.order_id] = t
    return list(por_ov.values())


def partida(t, l):
    """V351: «si ningún lote alcanza para todo el producto, mejor no muestres lote recomendado (se confunden); solo
    recomienda el que alcanza el 100 %». La línea tiene lo reservado repartido en 2 o más lotes y aún no se picó nada:
    no se muestran esos lotes, sale en «sin lote recomendado» y el auxiliar elige el que tiene en la mano. En cuanto se
    pica, se ve el lote realmente picado. (No aplica al almacén de picking por peso.)"""
    from .core import param
    if not param("picking_partido_sin_lote", True):
        return False
    from .picking_peso import es_almacen_peso
    if es_almacen_peso(t.warehouse_code):
        return False
    lotes_res = {r.lot_id for r in l.reservations if r.estado == "ACTIVA" and r.lot and r.lot.warehouse_code == t.warehouse_code}
    if len(lotes_res) < 2:
        return False
    hay = db().execute(select(PickingRecord.id).where(PickingRecord.line_id == l.id).limit(1)).first()
    return hay is None


def consolidado(ts):
    """Filas por producto y lote: total a pickear (lo reservado), lo ya registrado y el detalle por OV."""
    db().flush()  # lo registrado en esta misma operación también cuenta
    filas = OrderedDict()
    for t in ts:
        # V187: lo picado de la OV en todas sus tareas (con faltante, lo de la primera ya está picado)
        recs = list(db().execute(select(PickingRecord).where(PickingRecord.order_id == t.order_id)).scalars())
        if t.order.estado in ("DESPACHADA", "ENTREGA_PARCIAL", "ENTREGADA"):  # V318: lo que ya salió con la guía no cuenta
            recs = [x for x in recs if x.task_id == t.id]
        for l in t.order.lines:
            if not l.activa or partida(t, l):  # V351: repartida en varios lotes: va a «sin lote recomendado»
                continue
            res = [r for r in l.reservations if r.estado == "ACTIVA" and r.lot and r.lot.warehouse_code == t.warehouse_code]
            # V232: si la línea tiene dos reservas del mismo lote (p. ej. tras un aumento de la OV), lo picado de ese lote
            # se reparte entre ellas en orden y no se cuenta dos veces
            # V253: la clave es el lote (por su id): el mismo número de lote en SAP y su otra parte con otras fechas
            # (por registrar, V247) son filas distintas y lo picado de cada una no se cuenta en la otra
            restante = {}
            # V363: con guía parcial en SAP, lo picado que ya salió no cuenta otra vez: de lo registrado de la línea
            # solo cuenta lo que pasa de lo despachado (la reserva ya quedó en el saldo)
            cupo = None
            if t.order.estado not in DESPACHADAS and (l.despachado or 0) > 1e-9:
                cupo = max(sum(x.cantidad or 0 for x in recs if x.line_id == l.id) - (l.despachado or 0), 0.0)
            for r in res:
                k_l = r.lot.id
                if k_l not in restante:
                    restante[k_l] = sum(x.cantidad or 0 for x in recs if x.line_id == l.id and pk.rec_de_lote(x, r.lot))
                    if cupo is not None:
                        restante[k_l] = min(restante[k_l], cupo)
                        cupo -= restante[k_l]
            ultimo = {}
            for r in res:
                ultimo[r.lot.id] = r.id
            for r in res:
                suyos = [x for x in recs if x.line_id == l.id and pk.rec_de_lote(x, r.lot)]
                k_l = r.lot.id
                hecho = restante[k_l] if ultimo[k_l] == r.id else min(r.cantidad or 0, restante[k_l])
                restante[k_l] = max(restante[k_l] - hecho, 0)
                k = (l.product_code, r.lot.lote.upper(), r.lot.id if r.lot.estado == "POR_LIQUIDAR" else 0)
                f = filas.setdefault(k, {"producto": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                                         "por_liquidar": r.lot.estado == "POR_LIQUIDAR",
                                         "lote": r.lot.lote, "fp": r.lot.fecha_fab, "fv": r.lot.fecha_venc,
                                         "variantes": list(r.lot.variantes or []),  # V240
                                         "ubicacion": _ubic(r.lot),
                                         "total": 0.0, "hecho": 0.0, "detalle": [], "product": l.product})
                f["total"] += r.cantidad or 0
                f["hecho"] += hecho
                for x in suyos:  # V194: quién picó (V232: cada registro una sola vez)
                    if x.id in f.setdefault("_vistos", set()):
                        continue
                    f["_vistos"].add(x.id)
                    # V234: fechas del sticker distintas a las del lote: se muestran con su cantidad
                    if (x.fecha_venc and x.fecha_venc != r.lot.fecha_venc) or (x.fecha_produccion and x.fecha_produccion != r.lot.fecha_fab):
                        k_f = f"{x.fecha_produccion:%d/%m/%Y}" if x.fecha_produccion else "—"
                        k_f += " / " + (f"{x.fecha_venc:%d/%m/%Y}" if x.fecha_venc else "—")
                        f.setdefault("fechas_sticker", {})[k_f] = round(f.setdefault("fechas_sticker", {}).get(k_f, 0)
                                                                       + (x.cantidad or 0), 6)
                    if x.user is not None:
                        f.setdefault("quien", {})[x.user.nombre] = round(f.setdefault("quien", {}).get(x.user.nombre, 0)
                                                                         + (x.cantidad or 0), 6)
                f["detalle"].append({"tarea": t, "ov": t.order.numero, "line_id": l.id, "cantidad": r.cantidad or 0,
                                     "hecho": hecho})
    out = list(filas.values())
    for f in out:
        f["pendiente"] = round(max(f["total"] - f["hecho"], 0), 6)
        f["bultos"] = pk.bultos_de(f["product"], f["total"])
    return out


def sin_lote(ts):
    """V209: lo pedido que no tiene lote recomendado (sin stock reservado al programar), por producto, para que en el
    manual también se vea lo que falta (no solo lo picado) y se pueda registrar eligiendo el lote: [{producto,
    descripcion, falta, pares: [(tarea, línea, cantidad)], lotes: [StockLot]}]."""
    out = OrderedDict()
    for t in ts:
        if t.estado == "LISTO":
            continue
        for l in t.order.lines:
            if not l.activa:
                continue
            q = (l.cantidad or 0) - (l.despachado or 0) - sum(r.cantidad or 0 for r in l.reservations if r.estado == "ACTIVA")
            if partida(t, l):  # V351: lo reservado está repartido en varios lotes: se elige el lote al picar
                q = pendiente_linea(l)
            if q <= 1e-9:
                continue
            f = out.setdefault(l.product_code, {"producto": l.product_code, "descripcion": l.product.descripcion
                                                if l.product else "", "falta": 0.0, "pares": [], "lotes": []})
            f["falta"] = round(f["falta"] + q, 6)
            f["pares"].append((t, l, q))
            if not f["lotes"]:
                f["lotes"] = pk.lot_options(t, l)
            if partida(t, l):  # V353: también los lotes que el sistema le reservó a esta OV (son justo los que hay)
                ids = {x.id for x in f["lotes"]}
                propios = [r.lot for r in l.reservations if r.estado == "ACTIVA" and r.lot and
                           r.lot.warehouse_code == t.warehouse_code and r.lot.id not in ids]
                f["lotes"] = sorted({x.id: x for x in list(f["lotes"]) + propios}.values(),
                                    key=lambda x: (x.fecha_venc or __import__("datetime").date.max, x.id))
            if "otros_almacenes" not in f:
                f["otros_almacenes"] = _en_otros_almacenes(l.product_code, t.warehouse_code)
    return list(out.values())


def _en_otros_almacenes(code, almacen):
    """V214: lotes del producto con stock en otros almacenes (p. ej. «Tránsito de Producción»): físicamente pueden estar
    en el almacén, pero en el sistema falta el traslado; no se pueden picar ni guiar hasta trasladarlos en SAP."""
    from ..models import StockLot, Warehouse
    out = []
    for lot in db().execute(select(StockLot).where(StockLot.product_code == code, StockLot.warehouse_code != almacen,
                                                   StockLot.cantidad > 0).order_by(StockLot.warehouse_code)).scalars():
        w = db().get(Warehouse, lot.warehouse_code)
        out.append({"lote": lot.lote, "almacen": lot.warehouse_code, "nombre": w.nombre if w else "",
                    "cantidad": lot.cantidad, "estado": lot.estado})
    return out


def _mias(user, ts):
    """V250: con las OV del cliente repartidas entre auxiliares, lo que registra cada uno se reparte solo entre sus OV
    (si no tiene ninguna asignada, se deja como está y el registro avisa «no le fue asignado»)."""
    xs = [t for t in ts if pk._es_asignado(t, user)]
    return xs or ts


def registrar_sin_lote(user, ts, producto, lote, cantidad, bultos=None, fp=None, fv=None):
    """V209: lo pickeado de un producto sin lote recomendado, con el lote que eligió el auxiliar: la OV toma ese lote
    (como al escanear) y se registra, repartido entre las OV en orden."""
    ts = _mias(user, ts)  # V250
    if cantidad is None or cantidad <= 0:
        raise BusinessError("Indique la cantidad pickeada.")
    if not (lote or "").strip():
        raise BusinessError("Elija o escriba el lote que pickeó.")
    fila = next((f for f in sin_lote(ts) if f["producto"] == producto), None)
    if fila is None:
        raise BusinessError(f"{producto} ya tiene lote en este picking: regístrelo en su fila.")
    if cantidad > fila["falta"] + 1e-9:
        raise BusinessError(f"Se pickeó {cantidad:g} pero solo faltan {fila['falta']:g} de {producto} sin lote. "
                            "Si sobra, no lo cargue al despacho.")
    resto = cantidad
    for t, l, q in fila["pares"]:
        if resto <= 1e-9:
            break
        x = min(resto, q)
        # si el lote ya está recomendado a la línea, lo suyo aún sin picar sigue siendo suyo: se amplía en x
        ya = sum(max((r.cantidad or 0) - pk._picado_en(l, r.lot), 0) for r in l.reservations
                 if r.estado == "ACTIVA" and r.lot and r.lot.warehouse_code == t.warehouse_code
                 and lotes.misma(r.lot.lote, lote.strip()))
        if partida(t, l):
            ya = 0  # V353: en la línea repartida, lo que falta ya incluye lo reservado: no se cuenta dos veces
        pk.tomar_lote(t, user, l, lote.strip(), x + ya)
        b = round(bultos * x / cantidad, 2) if bultos else None
        r = next(r for r in l.reservations if r.estado == "ACTIVA" and r.lot and lotes.misma(r.lot.lote, lote.strip()))
        pk.record(t, user, l.id, x, r.lot.lote, fecha_produccion=fp, fecha_venc=fv, bultos=b,
                  comentario="Manual (sin lote recomendado)")
        resto -= x
    return cantidad


def resumen(ts):
    estados = {t.estado for t in ts}
    return {"n": len(ts), "estado": "LISTO" if estados == {"LISTO"} else ("EN_PROCESO" if "EN_PROCESO" in estados or
                                                                          "LISTO" in estados else "PROGRAMADO"),
            "asignados": sorted({i for t in ts for i in (t.asignados or [])}),
            "por_validar": [t for t in ts if (t.validacion_final or {}).get("estado") == "POR_VALIDAR"]}


def _activas(ts):
    xs = [t for t in ts if t.estado != "LISTO"]
    if not xs:
        raise BusinessError("Todas las OV de este picking ya están listas.")
    return xs


def validar_plan(user, ts):
    """La planificación pre-asignada (lotes reservados) de todas las OV, validada una sola vez."""
    from .orders import validate_picking_plan
    xs = [t for t in _activas(ts) if not t.order.plan_picking_validado]
    if not xs:
        raise BusinessError("La planificación de estas OV ya está validada.")
    for t in xs:
        validate_picking_plan(t.order, user)


def asignar(user, ts, user_ids, fecha=None, comentario="", reportantes=None):
    for t in _activas(ts):
        pk.assign(t, user, user_ids, fecha, comentario, reportantes)


def unir_nuevas(user, ts):
    """V178: OV del mismo despacho que llegaron después de iniciado el picking conjunto: se suman al picking en proceso
    (con la foto de inicio ya tomada y el mismo personal), para que se vean y se puedan picar en la misma pantalla."""
    iniciadas = [t for t in ts if t.estado == "EN_PROCESO"]
    nuevas = [t for t in ts if t.estado == "PROGRAMADO"]
    if not iniciadas or not nuevas or user is None:
        return []
    # V347: las OV de este auxiliar en un despacho que su compañero ya inició con foto: siguen al paso 2 sin otra foto
    propias = [t for t in nuevas if user.id in (t.reportantes or t.asignados or [])
               and (t.order.validacion_almacen or {}).get("estado") != "PENDIENTE"]
    con_foto = next((t for t in iniciadas if t.foto_inicio), iniciadas[0])
    for t in propias:
        _iniciar_con(t, user, con_foto, "el despacho ya lo inició un compañero con foto")
    if propias:
        nuevas = [t for t in nuevas if t not in propias]
        if not nuevas:
            return propias
    if not has_perm(user, "picking.asignar") and not any(user.id in (t.reportantes or t.asignados or []) for t in iniciadas):
        return []
    base = iniciadas[0]
    personal = sorted({i for t in iniciadas for i in (t.asignados or [])})
    unidas = []
    for t in nuevas:
        if (t.order.validacion_almacen or {}).get("estado") == "PENDIENTE":
            continue  # pedido grande de última hora: espera su validación (V17)
        t.asignados = sorted(set(t.asignados or []) | set(personal))
        t.estado, t.inicio_ts, t.foto_inicio = "EN_PROCESO", now(), base.foto_inicio
        audit(user, "PICKING_UNIDO_AL_INICIADO", "SalesOrder", t.order.numero, {"tarea": t.id, "con": base.order.numero})
        for l in t.order.lines:  # como al iniciar: si un lote reservado está bloqueado por Calidad, Calidad se entera
            if l.activa:
                for r in l.reservations:
                    if r.estado == "ACTIVA" and r.lot is not None and r.lot.warehouse_code == t.warehouse_code:
                        pk.avisar_lote_bloqueado(t, user, r.lot, r.cantidad, "inició el picking con")
        unidas.append(t)
    return unidas


def iniciar(user, ts, foto):
    """V347: «cuando se asigna a 2 personas o más, que solo 1 tome la foto y a todos les deje seguir con el paso 2»: la
    foto de quien inicia inicia el picking de TODO el despacho (también las OV asignadas a sus compañeros)."""
    xs = [t for t in _activas(ts) if t.estado == "PROGRAMADO"]
    if not xs:
        raise BusinessError("El picking ya fue iniciado.")
    mias = [t for t in xs if pk._es_asignado(t, user)]
    if not mias:
        raise BusinessError("Este picking no le fue asignado.")
    for t in mias:
        pk.start(t, user, foto)
    for t in xs:
        if t not in mias and (t.order.validacion_almacen or {}).get("estado") != "PENDIENTE":
            _iniciar_con(t, user, mias[0], "lo inició su compañero con una sola foto")


def _iniciar_con(t, user, base, motivo):
    t.estado, t.inicio_ts, t.foto_inicio = "EN_PROCESO", now(), base.foto_inicio
    audit(user, "PICKING_INICIADO", "SalesOrder", t.order.numero, {"tarea": t.id, "con": base.order.numero, "motivo": motivo})


def registrar(user, ts, producto, lote, cantidad, bultos=None, fp=None, fv=None):
    """Lo pickeado de un producto y lote para todo el cliente: se reparte entre las OV en orden (fecha y número)."""
    ts = _mias(user, ts)  # V250
    if cantidad is None or cantidad <= 0:
        raise BusinessError("Indique la cantidad pickeada.")
    # V253: primero la fila del lote de SAP (la otra parte con otras fechas se anota en «¿No encuentra el lote?»)
    fila = next((f for f in sorted(consolidado(ts), key=lambda f: bool(f.get("por_liquidar")))
                 if f["producto"] == producto and lotes.misma(f["lote"], lote)), None)
    if fila is None:
        raise BusinessError("Ese producto y lote no está en este picking.")
    fp, fv = pk.fechas_de_variante(fila.get("variantes"), fila["lote"], fp, fv)  # V240
    if cantidad > fila["pendiente"] + 1e-9:
        # V229 (caso 8): granel o sacos en kilos: el peso real puede pasar lo pedido dentro de la tolerancia; se registra
        # lo pedido y el peso real queda anotado. Si pasa la tolerancia, el resto va como sobrante (lo decide el líder).
        from .core import param
        from .orders import unit_for
        tol = float(param("picking_tolerancia_kg_pct", 2) or 0) / 100.0
        es_kg = fila.get("product") is not None and unit_for(fila["product"]) == "KG"
        if es_kg and cantidad <= fila["pendiente"] * (1 + tol) + 1e-9 and fila["pendiente"] > 1e-9:
            extra = cantidad - fila["pendiente"]
            audit(user, "PICKING_PESO_REAL", "SalesOrder", ",".join(sorted({d["ov"] for d in fila["detalle"]})),
                  {"producto": producto, "lote": fila["lote"], "pedido": fila["pendiente"], "real": cantidad,
                   "extra": round(extra, 3)})
            cantidad = fila["pendiente"]
        else:
            raise BusinessError(f"Se pickeó {cantidad:g} pero solo faltan {fila['pendiente']:g} de {producto} lote "
                                f"{fila['lote']} para las OV de este cliente. Registre {fila['pendiente']:g} y lo que "
                                "sobra en «¿Picó de más? Registrar sobrante» (se devuelve a su ubicación).")
    resto = cantidad
    for d in fila["detalle"]:
        falta = max(d["cantidad"] - d["hecho"], 0)
        if resto <= 1e-9 or falta <= 1e-9:
            continue
        q = min(resto, falta)
        b = round(bultos * q / cantidad, 2) if bultos else None
        pk.record(d["tarea"], user, d["line_id"], q, fila["lote"], fecha_produccion=fp, fecha_venc=fv, bultos=b)
        resto -= q
    return cantidad


def anotar_sticker(user, ts, producto, lote, fp, fv, cantidad, observacion=""):
    """V177: el lote del sticker que no está en SAP ni en el módulo, para todas las OV del cliente: lo anotado se reparte
    entre las OV en orden (como «Registrar») y se avisa para liquidarlo en SAP."""
    ts = _mias(user, ts)  # V250
    from . import lote_por_liquidar as lpl
    from .picking_validacion import por_validar
    q = float(cantidad or 0)
    if q <= 0:
        raise BusinessError("Indique la cantidad que picó de ese lote.")
    pares = [(t, l) for t, l in _lineas_producto(ts, producto) if t.estado == "EN_PROCESO" and not por_validar(t)]
    if not pares:
        raise BusinessError(f"{producto} no está en las OV en proceso de este picking.")
    falta = sum(pendiente_linea(l) for _, l in pares)  # V363
    if falta <= 1e-9:
        raise BusinessError(f"Ya se picó todo lo pedido de {producto}: ya completó.")
    if q > falta + 1e-9:
        raise BusinessError(f"De {producto} solo faltan {falta:g} para las OV de este cliente.")
    resto = q
    for t, l in pares:
        rem = pendiente_linea(l)  # V363
        if resto <= 1e-9 or rem <= 1e-9:
            continue
        x = min(resto, rem)
        lpl.anotar(t, user, l, lote, fp, fv, x, observacion)
        resto -= x
    return q


def finalizar(user, ts, foto, observacion="", falta=False):
    """V157: cada OV se compara con lo asignado: las que coinciden quedan listas; las que no (lote cambiado, incompleta o
    sin picar) quedan por validar por el Líder Operativo, que decide si salen, se corrigen o se reprograman."""
    from .picking_validacion import por_validar
    xs = [t for t in _activas(ts) if t.estado == "EN_PROCESO" and not por_validar(t)]
    # V250: con OV repartidas entre auxiliares, cada uno cierra solo las suyas (no las que pica otro compañero)
    xs = [t for t in xs if pk._es_asignado(t, user)]
    if not xs:
        raise BusinessError("No hay OV suyas en proceso para marcar listas (las demás están por validar o las pica otra "
                            "persona).")
    from .orders import prep_progress
    out = {}
    for t in xs:  # V162: si falta producto, cada OV se declara sola: con algo picado sale con menos; sin nada, no sale
        declarado = None
        if falta and __import__("app.services.picking_validacion", fromlist=["x"]).avance(t.order) < 100 - 1e-9:
            declarado = "INCOMPLETO" if sum(l.preparado or 0 for l in t.order.lines if l.activa) > 1e-9 else "NO_SALE"
        out[t.order.numero] = pk.finish(t, user, foto, observacion, declarado)
        _sin_validacion_1524(t, user)
    return out


def _sin_validacion_1524(t, user):
    """V378: «en 1524 no pasa por validación»: en el almacén de materia prima y granel (picking por peso), lo que queda
    «por validar» al «Todo listo» (p. ej. por elegir otro lote de SAP) se da por validado solo. Lo INCOMPLETO o sin
    picar sí espera al responsable (hay que decidir el saldo o reprogramar). Parámetro «picking_1524_sin_validacion»."""
    from .core import param
    from .picking_peso import es_almacen_peso
    from . import picking_validacion as pv
    if not param("picking_1524_sin_validacion", True) or not es_almacen_peso(t.warehouse_code) or not pv.por_validar(t):
        return
    db().flush()
    if any(d["tipo"] == "INCOMPLETO" for d in pv.diferencias(t)):
        return
    if sum(l.preparado or 0 for l in t.order.lines if l.activa) <= 1e-9:
        return
    pv.validar(t, user, comentario="1524: sin validación (al marcar Todo listo)", _auto=True)


def _lineas_producto(ts, producto):
    """(tarea, línea) del producto en las OV del cliente, en orden."""
    out = []
    for t in ts:
        for l in t.order.lines:
            if l.activa and l.product_code == producto:
                out.append((t, l))
    return out


def escaneo_sumar(user, ts, producto, lote, unidades, fp=None, fv=None):
    """V164: el escaneo para todas las OV del cliente juntas: lo leído se reparte entre las OV en orden (como «Registrar»).
    V169: con cualquier lote válido del producto (la reserva sigue a lo picado)."""
    ts = _mias(user, ts)  # V250
    q = float(unidades or 0)
    if q <= 0:
        raise BusinessError("Cantidad inválida.")
    from .picking_validacion import por_validar
    pares = [(t, l) for t, l in _lineas_producto(ts, producto) if t.estado == "EN_PROCESO" and not por_validar(t)]
    if not pares:
        raise BusinessError(f"{producto} no está en estas OV.")
    falta = sum(pendiente_linea(l) for _, l in pares)  # V363
    if falta <= 1e-9:
        raise BusinessError(f"Ya se picó todo lo pedido de {producto}: ya completó.")
    if q > falta + 1e-9:
        raise BusinessError(f"De {producto} solo faltan {falta:g} y este código suma {q:g}: abra el paquete y escanee las unidades.")
    resto = q
    for t, l in pares:
        rem = pendiente_linea(l)  # V363
        if resto <= 1e-9 or rem <= 1e-9:
            continue
        x = min(resto, rem)
        pk.escaneo_sumar(t, user, l.id, lote, x, fp, fv)
        resto -= x
    return estado_escaneo(ts, producto)


def escaneo_quitar(user, ts, producto, lote, unidades):
    q = float(unidades or 0)
    fila = next((f for f in sorted(consolidado(ts), key=lambda f: bool(f.get("por_liquidar")))  # V253
                 if f["producto"] == producto and lotes.misma(f["lote"], lote)), None)
    if fila is None or q <= 0 or fila["hecho"] + 1e-9 < q:
        raise BusinessError("No hay ese escaneo para quitar.")
    resto = q
    for d in reversed(fila["detalle"]):
        if resto <= 1e-9 or d["hecho"] <= 1e-9:
            continue
        x = min(resto, d["hecho"])
        pk.escaneo_quitar(d["tarea"], user, d["line_id"], fila["lote"], x)
        resto -= x
    return estado_escaneo(ts, producto)


def estado_escaneo(ts, producto):
    """V169: picado y pedido por producto (lo pedido de las OV, no solo lo reservado) y el avance de todas."""
    pares = [(t, l) for t in ts for l in t.order.lines if l.activa]
    pedido = lambda l: max((l.cantidad or 0) - (l.despachado or 0), 0)  # noqa: E731
    mias = [l for _, l in pares if l.product_code == producto]
    por_ov = {}  # V178: cuánto se picó de cada OV
    for t, l in pares:
        if l.product_code == producto:
            por_ov[t.order.numero] = round(por_ov.get(t.order.numero, 0) + (l.preparado or 0), 6)
    total, hecho = sum(pedido(l) for _, l in pares), sum(min(l.preparado or 0, pedido(l)) for _, l in pares)
    return {"ok": True, "line_id": producto, "picado": round(sum(l.preparado or 0 for l in mias), 6),
            "pedido": round(sum(pedido(l) for l in mias), 6), "por_ov": por_ov, "quien": pk.quien_pico(mias), "avance": round(100.0 * hecho / total, 1) if total else 0.0}


# ------------------------------------------------------------------ V196: validar el despacho del cliente de una vez
def _por_validar(ts):
    from .picking_validacion import por_validar
    return [t for t in ts if por_validar(t)]


def validar_todas(user, ts, faltante=True, fecha_faltante=None, fecha_saldo=None, comentario=""):
    """V196: «validar por cliente y fecha de despacho, todo como un consolidado, para no estar validando OV por OV».
    Valida de una vez todas las OV por validar del despacho. Si alguna salió incompleta, lo que falta va como faltante de
    la misma OV (fecha para volver a picar) o como saldo en otra OV, igual para todas. Las OV sin nada picado no se
    validan aquí: se reprograman una por una."""
    from .picking_validacion import validar
    xs = _por_validar(ts)
    if not xs:
        raise BusinessError("No hay OV por validar en este despacho.")
    sin_nada = [t for t in xs if sum(l.preparado or 0 for l in t.order.lines if l.activa) <= 1e-9]
    validadas = []
    for t in xs:
        if t in sin_nada:
            continue
        validar(t, user, fecha_saldo, comentario, faltante=faltante, fecha_faltante=fecha_faltante)
        validadas.append(t.order.numero)
    if not validadas:
        raise BusinessError("Ninguna OV tiene algo picado: reprograme cada una desde su pantalla («La OV no sale»).")
    return {"validadas": validadas, "pendientes": [t.order.numero for t in sin_nada]}


def devolver_todas(user, ts, motivo):
    """V196: devuelve a los auxiliares todas las OV por validar del despacho (con el mismo motivo)."""
    from .picking_validacion import devolver
    xs = _por_validar(ts)
    if not xs:
        raise BusinessError("No hay OV por validar en este despacho.")
    for t in xs:
        devolver(t, user, motivo)
    return len(xs)
