"""Producción: lista de materiales, cálculo proporcional con merma, solicitud preliminar, validación,
programación, inicio/fin, liquidación y recepción de PT (IF §8)."""
from datetime import date, timedelta

from sqlalchemy import func, select

from ..db import db
from ..models import (BOMLine, BOMVersion, Liquidation, Product, ProductionLine, ProductionRequest, SalesHistory,
                      SalesOrder, StockLot, Warehouse, now)
from . import alerts
from .core import BusinessError, audit, param


def active_bom():
    return db().execute(select(BOMVersion).where(BOMVersion.activa.is_(True)).order_by(BOMVersion.version.desc())).scalars().first()


def _is_material(code):
    return not any(code.startswith(p) for p in (param("prefijos_no_material_bom", ["RE-"]) or []))


def is_desmedro(code, desc=""):
    """Componente de desmedro (= merma) en la lista de materiales: artículos ME-… 'X - DESMEDRO' (13-oct)."""
    return any(code.startswith(p) for p in (param("prefijos_desmedro_bom", ["ME-"]) or [])) or "DESMEDRO" in (desc or "").upper()


def bom_merma_projection(product_code, version=None):
    """Merma proyectada según el desmedro de la lista de materiales: kg de desmedro por kg del producto padre.
    Valores ≤ 0.001 por unidad se tratan como simbólicos (SAP exige cantidad > 0) y se informan como tales."""
    v = version or active_bom()
    if v is None:
        return None
    lines = [bl for bl in db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == product_code)).scalars()
             if is_desmedro(bl.componente, bl.componente_desc)]
    if not lines:
        return None
    p = db().get(Product, product_code)
    kg_padre = (p.peso_kg if p and p.peso_kg else (1.0 if p and (p.um or "").upper().startswith("K") else None))
    por_unidad = sum(bl.cantidad / (bl.cantidad_bom or 1) for bl in lines)
    simbolico = por_unidad <= 0.001 + 1e-12
    pct = round(100 * por_unidad / kg_padre, 3) if kg_padre and not simbolico else None
    return {"componentes": [bl.componente for bl in lines], "kg_por_unidad": por_unidad, "pct": pct, "simbolico": simbolico}


def _merma_pct(parent_code, comp_code):
    """Nivel de aplicación: material > producto > global (IF §8.1, §16)."""
    s = db()
    comp = s.get(Product, comp_code)
    if comp is not None and comp.merma_pct is not None:
        return comp.merma_pct, "material"
    par = s.get(Product, parent_code)
    if par is not None and par.merma_pct is not None:
        return par.merma_pct, "producto"
    g = param("merma_pct_global")
    if g is not None:
        return float(g), "global"
    return 0.0, "sin definir"


def available_in(product_code, warehouse_codes=None):
    from .stock import free_qty, lot_usable
    q = select(StockLot).where(StockLot.product_code == product_code, StockLot.cantidad > 0)
    if warehouse_codes:
        q = q.where(StockLot.warehouse_code.in_(warehouse_codes))
    total = 0.0
    for lot in db().execute(q).scalars():
        ok, _ = lot_usable(lot)
        if ok:
            total += free_qty(lot)
    return total


def available_by_warehouse(product_code, excluir=None):
    """Stock libre utilizable del componente en cada almacén (para cubrir faltantes desde almacenes externos)."""
    from .stock import free_qty, lot_usable
    out = {}
    for lot in db().execute(select(StockLot).where(StockLot.product_code == product_code, StockLot.cantidad > 0)).scalars():
        if excluir and lot.warehouse_code in excluir:
            continue
        if lot_usable(lot)[0]:
            q = free_qty(lot)
            if q > 1e-9:
                out[lot.warehouse_code] = out.get(lot.warehouse_code, 0.0) + q
    return out


def material_requirements(product_code, cantidad, version=None):
    """Cálculo proporcional: requerido = cantidad_componente / cantidad_BOM × cantidad_a_producir × (1 + merma).
    La merma solo se aplica si se confirmó que el Excel NO la incluye (evita doble contabilización)."""
    v = version or active_bom()
    res = {"bom_encontrada": False, "producto": product_code, "cantidad": cantidad, "materiales": [], "recursos": [],
           "factible": False, "avisos": [], "version": v.version if v else None}
    if v is None:
        res["avisos"].append("No hay lista de materiales activa cargada.")
        return res
    lines = list(db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == product_code)
                              .order_by(BOMLine.orden.is_(None).desc(), BOMLine.orden)).scalars())
    if not lines:
        res["avisos"].append(f"El producto {product_code} no tiene lista de materiales en la versión {v.version}.")
        return res
    res["bom_encontrada"] = True
    res["incluye_merma"] = v.incluye_merma
    aplicar_merma = v.incluye_merma == "NO"
    if v.incluye_merma == "NO_VERIFICADO":
        res["avisos"].append("Merma NO aplicada: falta confirmar si el Excel ya incorpora pérdidas (IF §8.1).")
    elif v.incluye_merma == "SI":
        res["avisos"].append("Merma NO aplicada: la lista de materiales ya incorpora pérdidas.")
    factible = True
    excepciones = (param("excepciones_bom", {}) or {}).get(product_code, {}) or {}
    for bl in lines:
        base = bl.cantidad / (bl.cantidad_bom or 1) * cantidad
        if bl.componente in excepciones:  # excepción a la proporcionalidad lineal (cantidad fija por orden)
            base = float(excepciones[bl.componente])
            res["avisos"].append(f"{bl.componente}: cantidad fija {base:g} por orden (excepción configurada).")
        if not _is_material(bl.componente):
            res["recursos"].append({"componente": bl.componente, "descripcion": bl.componente_desc, "requerido": base})
            continue
        if is_desmedro(bl.componente, bl.componente_desc):
            # el desmedro es la merma proyectada (salida), no un material a consumir
            res.setdefault("desmedro", []).append({"componente": bl.componente, "descripcion": bl.componente_desc,
                                                   "proyectado": base})
            continue
        merma, nivel = _merma_pct(product_code, bl.componente) if aplicar_merma else (0.0, "no aplica")
        requerido = base * (1 + (merma or 0) / 100.0)
        # ronda 23-oct-2026: si Producción tiene almacenes propios configurados, solo se valida contra ellos y lo que falte
        # se pide en traslado desde Almacén
        propios = [w for w in (param("almacenes_produccion", []) or []) if w]
        alm_valida = propios or ([bl.almacen_comp] if bl.almacen_comp else None)
        disp_bom = available_in(bl.componente, alm_valida)
        disp_total = available_in(bl.componente)
        falt = max(requerido - disp_bom, 0)
        comp = db().get(Product, bl.componente)
        externos = {}
        if falt > 1e-9:
            factible = False
            # observaciones al demo v0.6: si falta materia prima, revisar si hay en almacenes externos
            externos = available_by_warehouse(bl.componente, alm_valida)
            cubre = sum(externos.values())
            if externos:
                res["avisos"].append(
                    f"{bl.componente}: faltan {falt:g} en el almacén de la lista; hay {cubre:g} en otros almacenes ("
                    + ", ".join(f"{w} {q:g}" for w, q in sorted(externos.items(), key=lambda x: -x[1])) + ")"
                    + (": se puede cubrir con un traslado." if cubre >= falt - 1e-9 else ": cubre solo una parte."))
        res["materiales"].append({
            "componente": bl.componente, "descripcion": bl.componente_desc, "por_unidad": bl.cantidad / (bl.cantidad_bom or 1),
            "requerido_base": base, "merma_pct": merma, "merma_nivel": nivel, "requerido": requerido,
            "almacen": ", ".join(propios) if propios else bl.almacen_comp, "disponible_almacen": disp_bom, "disponible_total": disp_total, "faltante": falt,
            "tipo": comp.tipo if comp else bl.componente[:2], "es_mp_granel": bl.componente[:2] in ("MP", "GR", "C3"),
            "otros_almacenes": externos, "cubre_con_traslado": bool(externos) and sum(externos.values()) >= falt - 1e-9,
        })
    res["factible"] = factible
    return res


def _json_safe(analisis):
    return {k: v for k, v in analisis.items()}


# ----------------------------- solicitud preliminar ------------------------
def create_request(product_code, cantidad, user, order=None, fecha_requerida=None, origen="OV", repack=None, observacion="",
                   customer_id=None, validar_ov=False):
    """validar_ov (V17, solicitud manual): si se relaciona una OV, el producto a producir debe estar en esa OV."""
    if cantidad <= 0:
        raise BusinessError("La cantidad a producir debe ser mayor que cero.")
    p = db().get(Product, product_code)
    if p is None:
        raise BusinessError(f"Producto {product_code} no existe en el catálogo.")
    if validar_ov and order is not None:
        en_ov = {l.product_code for l in order.lines if l.activa}
        if product_code not in en_ov:
            raise BusinessError(f"{product_code} no está en la OV {order.numero} (productos de la OV: {', '.join(sorted(en_ov))}). "
                                "Elija un producto de la OV o quite la OV relacionada.")
        if customer_id and int(customer_id) != order.customer_id:
            raise BusinessError("El cliente elegido no es el de la OV relacionada.")
    analisis = material_requirements(product_code, cantidad)
    v = active_bom()
    r = ProductionRequest(order_id=order.id if order else None, product_code=product_code, cantidad=cantidad,
                          fecha_requerida=fecha_requerida or (order.fecha_compromiso if order else None),
                          origen=origen, repack_id=repack.id if repack else None, analisis=analisis,
                          bom_version_id=v.id if v else None, creado_por=user.id if user else None,
                          observacion=observacion,
                          customer_id=(order.customer_id if order else (int(customer_id) if customer_id else None)))
    db().add(r)
    db().flush()
    audit(user, "PRODUCCION_SOLICITUD_CREADA", "ProductionRequest", r.id, {"producto": product_code, "cantidad": cantidad})
    if origen == "MANUAL" and user is not None and user.role is not None and user.role.area == "Almacén":
        # V66: requerimiento directo de Almacén a Producción (antes, en la pizarra)
        from . import alerts as _al
        _al.emit("REQUERIMIENTO_PRODUCCION", f"Requerimiento de Almacén: {product_code} × {cantidad:g}",
                 f"{user.nombre} pide producir {product_code} {p.descripcion} × {cantidad:g}"
                 + (f" para el {r.fecha_requerida:%d/%m/%Y}" if r.fecha_requerida else "")
                 + (f". {observacion}" if observacion else "."), "ProductionRequest", r.id, creado_por=user)
    return r


def refresh_analysis(req):
    req.analisis = material_requirements(req.product_code, req.cantidad)


def send_request(req, user):
    if req.estado not in ("BORRADOR", "RECHAZADA"):
        raise BusinessError("Solo se envían solicitudes en borrador o rechazadas.")
    refresh_analysis(req)
    req.estado = "ENVIADA"
    req.enviado_por = user.id
    a = req.analisis
    falt = [m for m in a.get("materiales", []) if m["faltante"] > 1e-9]
    alerts.emit("PRODUCCION_SOLICITUD", f"Solicitud de producción #{req.id}: {req.product_code} × {req.cantidad:g}",
                f"Fecha requerida: {req.fecha_requerida or '-'}. OV: {req.order.numero if req.order else '-'}. "
                f"Materiales con faltante: {len(falt)}.", "ProductionRequest", req.id, creado_por=user)
    audit(user, "PRODUCCION_SOLICITUD_ENVIADA", "ProductionRequest", req.id)


def validate_request(req, user, aprobar, lista_ok, disponibilidad_ok, capacidad_ok, plazo_ok, comentario="", fecha_entrega=None):
    """Obs. demo v0.7: se puede aprobar la producción aunque no alcancen los materiales; en ese caso el sistema genera
    las presolicitudes de compra de lo que falta, alerta el quiebre de stock y el plazo de reposición.
    V18: si Producción no confirma el plazo, indica la fecha en que entregaría; debe ser como mínimo un día antes del
    despacho; si es más tarde, se valida igual y se alerta a Comercial y Logística."""
    if req.estado != "ENVIADA":
        raise BusinessError("Solo se validan solicitudes enviadas.")
    if aprobar and not (lista_ok and capacidad_ok):
        raise BusinessError("Para validar deben confirmarse la lista de insumos y la capacidad (IF §8.2).")
    if aprobar and not plazo_ok and fecha_entrega is None:
        raise BusinessError("No confirmó el plazo: indique la fecha en que Producción entregaría.")
    tarde = None
    if aprobar and not plazo_ok:
        despacho = req.order.fecha_compromiso if req.order else req.fecha_requerida
        if despacho is not None and fecha_entrega > despacho - timedelta(days=1):
            tarde = despacho
    if not aprobar and not comentario.strip():
        raise BusinessError("Indique el motivo del rechazo.")
    req.validacion = {"lista_ok": lista_ok, "disponibilidad_ok": disponibilidad_ok, "capacidad_ok": capacidad_ok,
                      "plazo_ok": plazo_ok, "comentario": comentario, "ts": now().isoformat(), "user": user.nombre,
                      "fecha_entrega": fecha_entrega.isoformat() if fecha_entrega and not plazo_ok else None}
    if tarde is not None:
        alerts.emit("PRODUCCION_PLAZO_RIESGO", f"Producción entregaría {req.product_code} el {fecha_entrega:%d/%m}: despacho "
                    f"{tarde:%d/%m}" + (f" (OV {req.order.numero})" if req.order else ""),
                    f"La fecha propuesta por Producción no deja al menos un día antes del despacho. {comentario}".strip(),
                    "ProductionRequest", req.id, prioridad="ALTA",
                    extra_users=[req.order.vendedor_id] if req.order and req.order.vendedor_id else None,
                    dedup_key=f"PROD_PLAZO:{req.id}", creado_por=user)
    req.validado_por = user.id
    req.estado = "VALIDADA" if aprobar else "RECHAZADA"
    compras = purchase_missing_materials(req, user) if aprobar else []
    if compras:
        req.validacion = dict(req.validacion, presolicitudes_compra=[r.id for r in compras])
    alerts.emit("PRODUCCION_RESPUESTA", f"Solicitud de producción #{req.id} {req.estado.lower()}",
                comentario + (f" Materiales faltantes: presolicitudes de compra {', '.join('#' + str(r.id) for r in compras)}."
                              if compras else ""), "ProductionRequest", req.id,
                extra_users=[req.order.vendedor_id] if req.order and req.order.vendedor_id else None, creado_por=user)
    audit(user, f"PRODUCCION_{req.estado}", "ProductionRequest", req.id, req.validacion)


def purchase_missing_materials(req, user=None):
    """Presolicitudes de compra de los materiales que faltan para producir (obs. demo v0.7). Se descuenta lo que ya
    está pedido en compras abiertas del mismo material; la presolicitud lleva la OV de origen y el motivo."""
    from .purchasing import OPEN_STATES, create_request
    from ..models import PurchaseRequest
    req_mat = material_requirements(req.product_code, req.cantidad)
    if not req_mat.get("bom_encontrada"):
        return []
    out = []
    for m in req_mat["materiales"]:
        falt = float(m.get("faltante") or 0)
        if falt <= 1e-9:
            continue
        pedido = sum(r.cantidad for r in db().execute(select(PurchaseRequest).where(
            PurchaseRequest.product_code == m["componente"], PurchaseRequest.estado.in_(OPEN_STATES))).scalars())
        q = falt - pedido
        if q <= 1e-9 or db().get(Product, m["componente"]) is None:
            continue
        fecha = req.fecha_requerida or (req.order.fecha_compromiso if req.order else None)
        from .purchasing import es_producido
        if es_producido(db().get(Product, m["componente"])):
            continue  # V31: MP y demás que fabrica la empresa: se producen (reposición), no se compran
        r = create_request(None, m["componente"], round(q, 4), fecha, origen="PRODUCCION", order=req.order, sistema=True)
        extra = f" Para producir {req.product_code} × {req.cantidad:g} (solicitud de producción #{req.id})."
        if extra not in (r.motivo or ""):
            r.motivo = (r.motivo or "") + extra
        out.append(r)
    return out


def missing_materials_tracking(req):
    """Seguimiento de lo que falta para producir (obs. demo v0.7, Asistente de Producción): por material, faltante, compras
    abiertas y fecha estimada de llegada (OC prevista o plazo de reposición)."""
    from .purchasing import OPEN_STATES, lead_time_for
    from ..models import ImportShipment, PurchaseRequest
    from datetime import timedelta
    req_mat = material_requirements(req.product_code, req.cantidad)
    out = []
    for m in req_mat.get("materiales", []):
        falt = float(m.get("faltante") or 0)
        if falt <= 1e-9:
            continue
        compras = list(db().execute(select(PurchaseRequest).where(PurchaseRequest.product_code == m["componente"],
                                                                   PurchaseRequest.estado.in_(OPEN_STATES))
                                    .order_by(PurchaseRequest.id)).scalars())
        imps = [x for x in db().execute(select(ImportShipment).where(ImportShipment.product_code == m["componente"])).scalars()
                if x.estado not in ("RECIBIDA", "RECIBIDA_CON_DIFERENCIAS", "CERRADA", "ANULADA")]
        llegadas = [(c.fecha_prevista, f"OC {c.numero_oc} (compra #{c.id})") for c in compras if c.fecha_prevista]
        llegadas += [(x.fecha_llegada_estimada, f"importación {x.referencia}") for x in imps if x.fecha_llegada_estimada]
        estimada, fuente = (min(llegadas) if llegadas else (None, ""))
        if estimada is None and compras:
            p = db().get(Product, m["componente"])
            lt, _ = lead_time_for(p) if p else (None, None)
            if lt is not None:
                estimada, fuente = (compras[0].ts.date() if compras[0].ts else date.today()) + timedelta(days=lt.dias_max), \
                    "estimada con el plazo de reposición"
        out.append({"componente": m["componente"], "descripcion": m.get("descripcion"), "faltante": falt,
                    "compras": compras, "importaciones": imps, "llegada": estimada, "fuente": fuente})
    return out


def line_load_kg(line_code, fecha, exclude_id=None):
    total = 0.0
    q = select(ProductionRequest).where(ProductionRequest.line_code == line_code, ProductionRequest.fecha_programada == fecha,
                                        ProductionRequest.estado.in_(["PROGRAMADA", "EN_PROCESO"]))
    for r in db().execute(q).scalars():
        if r.id == exclude_id:
            continue
        total += r.cantidad * (r.product.peso_kg or 0)
    return total


def capacity_group(line_code):
    """Grupo de capacidad (parámetro capacidad_lineas) al que pertenece la línea, o None."""
    for g in param("capacidad_lineas", []) or []:
        if line_code in (g.get("lineas") or []):
            return g
    return None


def day_factor(d):
    """Jornada del día: 1 completa, 0,5 sábado (hasta mediodía), 0 domingo o feriado que no se trabaja."""
    from .calendar import day_factor as _f
    from .dias_no_laborables import es_no_laborable  # V27: día no laborable de Producción
    return 0.0 if es_no_laborable("Producción", d) else _f(d)


def schedule(req, user, line_code, fecha):
    if req.estado not in ("VALIDADA", "PROGRAMADA"):
        raise BusinessError("Solo se programan solicitudes validadas.")
    line = db().get(ProductionLine, line_code)
    if line is None or not line.activa:
        raise BusinessError("Línea de producción no válida.")
    from .lineas_prod import validar as _validar_linea  # V88: tipos de producto que genera la línea
    _validar_linea(line_code, req.product_code)
    avisos = []
    kg = req.cantidad * (req.product.peso_kg or 0)
    grupo = capacity_group(line_code)
    factor = day_factor(fecha)
    if factor <= 0:
        raise BusinessError(f"El {fecha:%d/%m/%Y} no se opera (domingo, feriado o día no laborable de Producción): elija otra fecha.")
    if grupo:  # capacidad por grupo de líneas (tabla de capacidades del 14/15-oct), ajustada a la jornada del día
        cap = float(grupo["kg_dia"]) * factor
        carga = sum(line_load_kg(lc, fecha, req.id) for lc in grupo["lineas"]) + kg
        if carga > cap + 1e-9:
            raise BusinessError(f"Capacidad excedida en {grupo['grupo']} el {fecha:%d/%m/%Y}: {carga:,.0f} kg > "
                                f"{cap:,.0f} kg ({grupo['kg_dia']:,.0f} kg/día{' × media jornada' if factor < 1 else ''}).")
    elif line.capacidad_kg_dia:
        cap = line.capacidad_kg_dia * factor
        carga = line_load_kg(line_code, fecha, req.id) + kg
        if carga > cap + 1e-9:
            raise BusinessError(f"Capacidad excedida en {line.nombre} el {fecha:%d/%m/%Y}: {carga:,.0f} kg > "
                                f"{cap:,.0f} kg.")
    else:
        avisos.append(f"Capacidad de {line.nombre} no configurada: no se verifica (dato informado por Producción, IF §8.2).")
    if req.fecha_requerida and fecha > req.fecha_requerida:
        avisos.append(f"Fecha programada posterior a la fecha requerida ({req.fecha_requerida:%d/%m/%Y}).")
    req.line_code = line_code
    req.fecha_programada = fecha
    req.estado = "PROGRAMADA"
    audit(user, "PRODUCCION_PROGRAMADA", "ProductionRequest", req.id, {"linea": line_code, "fecha": fecha, "avisos": avisos})
    return avisos


def start(req, user):
    if req.estado != "PROGRAMADA":
        raise BusinessError("Solo se inician órdenes programadas.")
    req.estado = "EN_PROCESO"
    req.inicio_ts = now()
    audit(user, "PRODUCCION_INICIO", "ProductionRequest", req.id)
    # V18: lo iniciado desde el planeamiento se ve en el monitoreo en tiempo real (parte en curso de la línea)
    from ..models import ProductionReport
    of = f"PS-{req.id}"
    if req.line_code and db().execute(select(ProductionReport.id).where(ProductionReport.of == of)).first() is None:
        p = db().get(Product, req.product_code)
        db().add(ProductionReport(linea=req.line_code, tipo="ENVASADO" if p is not None and p.tipo == "PT" else "SELECCION",
                                  fecha=date.today(), of=of, hora_inicio=now().strftime("%H:%M"),
                                  cliente=(req.order.customer.nombre if req.order and req.order.customer else
                                           (req.customer.nombre if req.customer else ""))[:120],
                                  product_code=req.product_code, peso_entrada_kg=0, estado="EN PROCESO",
                                  observacion=f"Iniciado desde el planeamiento (solicitud de producción #{req.id}).",
                                  user_id=user.id if user else None))
        db().flush()


def finish(req, user):
    if req.estado != "EN_PROCESO":
        raise BusinessError("Solo se finalizan órdenes en proceso.")
    req.estado = "FINALIZADA"
    req.fin_ts = now()
    audit(user, "PRODUCCION_FIN", "ProductionRequest", req.id)


# ----------------------------- liquidación ---------------------------------
def register_liquidation(user, numero_documento, product_code, cantidad_completada, lote, fecha_fab=None, fecha_venc=None,
                         cantidad_planificada=None, request=None, origen="MANUAL", almacen="", valorizado=None,
                         realizado_por="", merma_mp_kg=None, merma_granel_kg=None, merma_insumos=None, fecha=None,
                         horas=None, operarios=None, mp_kg=None, parcial=False):
    s = db()
    if not numero_documento:
        raise BusinessError("Número de documento obligatorio.")
    if s.execute(select(Liquidation).where(Liquidation.numero_documento == str(numero_documento),
                                           Liquidation.lote == str(lote or ""))).scalars().first():
        raise BusinessError(f"La liquidación {numero_documento} / lote {lote} ya fue registrada (se evita duplicado).")
    if s.get(Product, product_code) is None:
        raise BusinessError(f"Producto {product_code} no existe.")
    if cantidad_completada is None or cantidad_completada < 0:
        raise BusinessError("Cantidad completada inválida.")
    if not lote:
        raise BusinessError("El lote es obligatorio (alimenta certificados de Calidad).")
    liq = Liquidation(numero_documento=str(numero_documento), request_id=request.id if request else None,
                      product_code=product_code, cantidad_planificada=cantidad_planificada or (request.cantidad if request else 0),
                      cantidad_completada=cantidad_completada, lote=lote, fecha_fab=fecha_fab, fecha_venc=fecha_venc,
                      origen=origen, almacen=almacen, valorizado=valorizado, realizado_por=realizado_por,
                      merma_mp_kg=merma_mp_kg, merma_granel_kg=merma_granel_kg, merma_insumos=merma_insumos or {},
                      fecha=fecha or date.today(), horas=horas, operarios=operarios, mp_kg=mp_kg,
                      parcial=bool(parcial and request is not None))
    s.add(liq)
    s.flush()
    if origen == "MANUAL":
        # ronda 23-oct-2026: horas y operarios obligatorios (SAP los exige) y balance de masa; fuera de rango se bloquea
        if not horas or horas <= 0 or not operarios or operarios <= 0:
            raise BusinessError("Indique las horas trabajadas y el número de operarios (SAP los exige para liquidar).")
        motivos = liquidation_checks(liq)
        if motivos:
            _block(liq, user, motivos)
            return liq
    return _liquidation_effects(liq, user, request)


def liquidated_qty(request):
    """Cantidad liquidada (no bloqueada) de una solicitud, sumando sus liquidaciones parciales."""
    return sum(l.cantidad_completada or 0 for l in db().execute(select(Liquidation).where(
        Liquidation.request_id == request.id, Liquidation.estado != "BLOQUEADA")).scalars())


def liquidations_list(desde=None, hasta=None, tipo="", producto=""):
    """Liquidaciones filtradas por fecha, tipo (PARCIAL / TOTAL) y producto."""
    q = select(Liquidation).order_by(Liquidation.fecha.desc(), Liquidation.id.desc())
    if desde:
        q = q.where(Liquidation.fecha >= desde)
    if hasta:
        q = q.where(Liquidation.fecha <= hasta)
    if tipo == "PARCIAL":
        q = q.where(Liquidation.parcial.is_(True))
    elif tipo == "TOTAL":
        q = q.where(Liquidation.parcial.is_(False))
    if producto:
        q = q.where(Liquidation.product_code == producto.strip().upper())
    return list(db().execute(q.limit(500)).scalars())


def _liquidation_effects(liq, user, request=None):
    """Efectos de una liquidación válida: estado de la solicitud, consumo, PT en tránsito y alertas."""
    s = db()
    product_code, lote, cantidad_completada = liq.product_code, liq.lote, liq.cantidad_completada
    request = request if request is not None else liq.request
    origen = liq.origen
    if request is not None:
        liquidado = liquidated_qty(request)
        if liq.parcial and liquidado < (request.cantidad or 0) - 1e-9:
            # ronda UX: liquidación parcial; la solicitud sigue en proceso hasta completar la cantidad
            request.estado = "EN_PROCESO"
            request.inicio_ts = request.inicio_ts or now()
        else:
            if request.estado in ("PROGRAMADA", "EN_PROCESO"):
                request.fin_ts = request.fin_ts or now()
            request.estado = "LIQUIDADA"
    # consumo de materiales (para historial de reposición). El stock de materiales se actualiza con la carga SAP.
    req_mat = material_requirements(product_code, cantidad_completada)
    for m in req_mat.get("materiales", []):
        s.add(SalesHistory(product_code=m["componente"], fecha=liq.fecha, cantidad=m["requerido_base"],
                           documento=f"LIQ-{liq.numero_documento}", origen="CONSUMO_PRODUCCION"))
    transito = _transit_wh()
    if transito and cantidad_completada > 0:
        # Q5: Producción deja el producto terminado en el almacén virtual de tránsito (ALM-003) hasta que
        # Almacén lo valida y lo pasa al almacén de producto terminado.
        from .stock import add_or_increase_lot
        add_or_increase_lot(product_code, transito, lote, cantidad_completada, "PENDIENTE_REVISION", liq.fecha_venc, liq.fecha_fab,
                            origen=f"LIQ-{liq.numero_documento}")
    alerts.emit("LIQUIDACION_MONTACARGUISTA", f"Liquidación {liq.numero_documento}: mover PT {product_code}",
                f"Lote {lote}, cantidad {cantidad_completada:g}"
                + (f" en tránsito {transito}" if transito else "") + ". Trasladar producto terminado a almacén para su validación.",
                "Liquidation", liq.id, creado_por=user)
    _check_merma(liq, user)
    from .quality import lot_entries_vs_liquidation  # obs. demo v0.7: contraste con el lote registrado por Calidad
    c = lot_entries_vs_liquidation(liq)
    if c and not c["coincide"]:
        alerts.emit("CALIDAD_VS_LIQUIDACION", f"Lote {lote}: Calidad registró {c['calidad']:g} y se liquidó {c['liquidado']:g}",
                    f"{product_code}, liquidación {liq.numero_documento}. Revisar antes de que Almacén confirme la recepción.",
                    "Liquidation", liq.id, dedup_key=f"CAL_LIQ:{liq.id}", creado_por=user)
    marcar_partes_liquidados(liq, user)  # V113: lo liquidado (en SAP o en el módulo) cierra el parte pendiente
    audit(user, "LIQUIDACION_REGISTRADA", "Liquidation", liq.numero_documento,
          {"producto": product_code, "cantidad": cantidad_completada, "lote": lote, "origen": origen,
           "horas": liq.horas, "operarios": liq.operarios})
    return liq


PARTE_POR_LIQUIDAR = {"PENDIENTE": "LIQUIDADO", "LIQ. EXT. PENDIENTE": "LIQ. EXT. LIQUIDADO"}


def marcar_partes_liquidados(liq=None, user=None):
    """V113: «cuando Producción liquida en SAP se debe ver reflejado en el sistema; no le debe pedir liquidar». Los partes
    terminados que esperaban la liquidación de su OF pasan solos a LIQUIDADO cuando llega la liquidación (de SAP o del
    módulo) con la misma OF y el mismo producto. Sin «liq» revisa todos los pendientes. Devuelve los partes cerrados."""
    from ..models import Liquidation, ProductionReport
    q = select(ProductionReport).where(ProductionReport.estado.in_(tuple(PARTE_POR_LIQUIDAR)),
                                       ProductionReport.of.is_not(None), ProductionReport.of != "")
    if liq is not None:
        q = q.where(ProductionReport.of == liq.numero_documento)
    out = []
    for r in db().execute(q).scalars():
        cands = [liq] if liq is not None else list(db().execute(select(Liquidation).where(
            Liquidation.numero_documento == r.of)).scalars())
        l = next((x for x in cands if x is not None and x.numero_documento == r.of
                  and (x.product_code or "").upper() == (r.product_code or "").upper()), None)
        if l is None:
            continue
        antes = r.estado
        r.estado = PARTE_POR_LIQUIDAR[antes]
        r.motivo_estado = (f"Liquidado {'en SAP' if (l.origen or '').upper() == 'SAP' else ''} (OF {l.numero_documento}"
                           + (f", lote {l.lote}" if l.lote else "") + ")").replace("  ", " ")[:200]
        audit(user, "PARTE_LIQUIDADO_AUTOMATICO", "ProductionReport", r.id,
              {"antes": antes, "despues": r.estado, "liquidacion": l.numero_documento, "origen": l.origen})
        out.append(r)
    return out


def _partes_of(liq):
    from ..models import ProductionReport
    if not liq.numero_documento:
        return []
    return list(db().execute(select(ProductionReport).where(ProductionReport.of == liq.numero_documento)).scalars())


def liquidation_checks(liq):
    """Motivos de bloqueo: horas sobre el tope de SAP y rendimiento (balance de masa) fuera del rango de la línea y
    presentación. Los kg de MP salen de la liquidación o de los partes de la OF."""
    from .parte import tolerance_for
    motivos = []
    tope = param("tope_horas_of", 150)
    if tope and liq.horas and liq.horas > float(tope):
        motivos.append(f"Horas {liq.horas:g} superan el tope de {float(tope):g} h por OF que acepta SAP.")
    p = liq.product
    partes = _partes_of(liq)
    mp = liq.mp_kg or sum(r.peso_entrada_kg or 0 for r in partes)
    if not mp:
        return motivos
    if p is None:
        return motivos
    kg_unidad = 1.0 if (p.um or "").upper().startswith("K") else (p.peso_kg or 0)
    if not kg_unidad:
        return motivos
    producido = liq.cantidad_completada * kg_unidad
    rend = 100.0 * producido / mp
    linea = (partes[0].linea if partes else None) or (liq.request.line_code if liq.request and liq.request.line_code else "*")
    regla = tolerance_for(linea, None if kg_unidad == 1.0 and (p.um or "").upper().startswith("K") else kg_unidad) or {}
    mn, mx = regla.get("min_pct"), regla.get("max_pct")
    ideal = mp / kg_unidad
    if mx is not None and rend > float(mx) + 1e-9:
        motivos.append(f"Balance de masa: con {mp:,.1f} kg de MP lo máximo es {ideal * float(mx) / 100:,.0f} "
                       f"{'kg' if kg_unidad == 1 else 'und'} ({float(mx):g} %); se declaró {liq.cantidad_completada:,.0f} "
                       f"(rendimiento {rend:.1f} %).")
    if mn is not None and rend < float(mn) - 1e-9:
        motivos.append(f"Balance de masa: rendimiento {rend:.1f} % por debajo del mínimo {float(mn):g} % para {linea}"
                       f"{' ' + format(kg_unidad, 'g') + ' kg' if kg_unidad != 1 else ''} (se esperaba al menos "
                       f"{ideal * float(mn) / 100:,.0f}).")
    return motivos


def _block(liq, user, motivos):
    liq.estado = "BLOQUEADA"
    liq.bloqueo = {"motivos": motivos, "ts": now().isoformat(timespec="minutes"), "user": user.nombre if user else ""}
    alerts.emit("LIQUIDACION_BLOQUEADA", f"Liquidación {liq.numero_documento} bloqueada ({liq.product_code})",
                " ".join(motivos) + " Corrija los datos para continuar.", "Liquidation", liq.id,
                dedup_key=f"LIQ_BLOQ:{liq.id}:{len((liq.bloqueo or {}).get('historial', []))}", creado_por=user)
    audit(user, "LIQUIDACION_BLOQUEADA", "Liquidation", liq.numero_documento, {"motivos": motivos})


def correct_liquidation(liq, user, cantidad_completada=None, horas=None, operarios=None, mp_kg=None, motivo=""):
    """Corrige una liquidación bloqueada; si ya cuadra, sigue su curso (decisión 3: bloquea hasta que lo solucionen)."""
    from .core import has_perm
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Corrige la liquidación Producción.")
    if liq.estado != "BLOQUEADA":
        raise BusinessError("La liquidación no está bloqueada.")
    if not (motivo or "").strip():
        raise BusinessError("Indique qué se corrigió.")
    antes = {"cantidad": liq.cantidad_completada, "horas": liq.horas, "operarios": liq.operarios, "mp_kg": liq.mp_kg}
    if cantidad_completada is not None:
        liq.cantidad_completada = cantidad_completada
    if horas is not None:
        liq.horas = horas
    if operarios is not None:
        liq.operarios = operarios
    if mp_kg is not None:
        liq.mp_kg = mp_kg
    hist = list((liq.bloqueo or {}).get("historial") or []) + [{"motivos": (liq.bloqueo or {}).get("motivos"), "antes": antes,
                                                                "correccion": motivo.strip(), "user": user.nombre,
                                                                "ts": now().isoformat(timespec="minutes")}]
    motivos = liquidation_checks(liq)
    alerts.close_by_system(f"LIQ_BLOQ:{liq.id}:{len(hist) - 1}", "Liquidación corregida")
    if motivos:
        liq.bloqueo = {"motivos": motivos, "historial": hist, "ts": now().isoformat(timespec="minutes")}
        _block(liq, user, motivos)
        return liq
    liq.bloqueo = {"motivos": [], "historial": hist, "resuelto_ts": now().isoformat(timespec="minutes")}
    liq.estado = "REGISTRADA"
    audit(user, "LIQUIDACION_CORREGIDA", "Liquidation", liq.numero_documento, {"antes": antes, "motivo": motivo})
    return _liquidation_effects(liq, user)


def merma_real_pct(liq):
    """% de merma real: desmedro de los partes de producción de la OF (desmedro / peso de entrada); si no hay parte, la
    merma registrada en la liquidación."""
    from ..models import ProductionReport
    partes = list(db().execute(select(ProductionReport).where(ProductionReport.of == liq.numero_documento)).scalars())
    if partes:
        entrada = sum(r.peso_entrada_kg for r in partes)
        perdida = sum(_perdida_kg(r) for r in partes)
        return round(100.0 * perdida / entrada, 3) if entrada else None
    p = liq.product
    if not is_desmedro(liq.product_code):
        # desmedro liquidado en el mismo documento (artículo ME-…)
        mes = [x for x in db().execute(select(Liquidation).where(Liquidation.numero_documento == liq.numero_documento)).scalars()
               if is_desmedro(x.product_code) and x.id != liq.id]
        if mes and p:
            prod_kg = liq.cantidad_completada * (p.peso_kg or (1 if (p.um or "").upper().startswith("K") else 0))
            merma_kg = sum(x.cantidad_completada for x in mes)
            total = prod_kg + merma_kg
            return round(100.0 * merma_kg / total, 3) if total else None
    if liq.merma_mp_kg is None or not p or not p.peso_kg:
        return None
    producido_kg = liq.cantidad_completada * p.peso_kg
    total = producido_kg + liq.merma_mp_kg
    return round(100.0 * liq.merma_mp_kg / total, 3) if total else None


def _check_merma(liq, user):
    umbral = param("umbral_merma_pct")
    real = merma_real_pct(liq)
    if umbral is None or real is None:
        return
    if real > float(umbral):
        alerts.emit("MERMA_FUERA_PARAMETRO", f"Merma {real}% en liquidación {liq.numero_documento}",
                    f"Umbral configurado {umbral}%. Producto {liq.product_code}, lote {liq.lote}.", "Liquidation", liq.id,
                    creado_por=user)


def _transit_wh():
    code = param("almacen_transito_produccion", "ALM-003")
    return code if code and db().get(Warehouse, code) is not None else None


def receive_pt(liq, user, cantidad_recibida, presentacion_ok=True, observacion="", warehouse_code=None):
    """Almacén valida cantidades/presentación y registra diferencias (IF §8.3; cruce AS-IS 'Recep. pt.xlsx')."""
    from .stock import add_or_increase_lot, principal_warehouses
    if liq.estado != "REGISTRADA":
        raise BusinessError("La liquidación ya fue recibida.")
    if cantidad_recibida is None or cantidad_recibida < 0:
        raise BusinessError("Cantidad recibida inválida.")
    dif = liq.cantidad_completada - cantidad_recibida
    liq.cantidad_recibida = cantidad_recibida
    liq.diferencia = dif
    liq.presentacion_ok = presentacion_ok
    liq.observacion = observacion
    liq.recibido_por = user.id
    liq.recibido_ts = now()
    liq.estado = "RECIBIDA_COMPLETA" if abs(dif) < 1e-9 else ("RECIBIDA_FALTANTE" if dif > 0 else "RECIBIDA_SOBRANTE")
    if not warehouse_code:
        whs = principal_warehouses(liq.product)
        if not whs:
            raise BusinessError("No hay almacén principal configurado para el tipo de artículo.")
        warehouse_code = whs[0].code
    from .core import check_warehouse_scope
    check_warehouse_scope(user, warehouse_code)
    liq.warehouse_code = warehouse_code
    transito = _transit_wh()
    if transito:  # Q5: sale del tránsito de Producción todo lo liquidado; lo recibido entra al almacén de PT
        t_lot = db().execute(select(StockLot).where(StockLot.product_code == liq.product_code,
                                                    StockLot.warehouse_code == transito,
                                                    StockLot.lote.in_(__import__("app.services.lotes", fromlist=["x"]).escrituras(liq.lote)))
                             ).scalars().first()
        if t_lot is not None:
            t_lot.cantidad = max(t_lot.cantidad - liq.cantidad_completada, 0)
    if cantidad_recibida > 0:
        lot = add_or_increase_lot(liq.product_code, warehouse_code, liq.lote, cantidad_recibida, "PENDIENTE_REVISION",
                                  liq.fecha_venc, liq.fecha_fab, origen=f"LIQ-{liq.numero_documento}")
        liq.lot_id = lot.id
        alerts.emit("STOCK_PENDIENTE_REVISION", f"PT recibido pendiente de liberación: lote {liq.lote}",
                    f"{liq.product_code} × {cantidad_recibida:g} en {warehouse_code}.", "StockLot", lot.id, creado_por=user)
    if abs(dif) > 1e-9 or not presentacion_ok:
        alerts.emit("LIQUIDACION_DIFERENCIA", f"Diferencia en recepción de liquidación {liq.numero_documento}",
                    f"Completado {liq.cantidad_completada:g}, recibido {cantidad_recibida:g} ({liq.estado}). "
                    f"Presentación {'conforme' if presentacion_ok else 'NO conforme'}. {observacion}",
                    "Liquidation", liq.id, creado_por=user)
    audit(user, "LIQUIDACION_RECIBIDA", "Liquidation", liq.numero_documento,
          {"recibido": cantidad_recibida, "diferencia": dif, "estado": liq.estado})


def merma_comparison(desde=None, hasta=None):
    """Merma proyectada (desmedro de la lista de materiales; si es simbólico, la merma configurada) vs merma ejecutada
    (partes de producción o desmedro liquidado), por liquidación (IF §17; observaciones del 13-oct)."""
    out = []
    q = select(Liquidation).order_by(Liquidation.fecha.desc())
    if desde:
        q = q.where(Liquidation.fecha >= desde)
    if hasta:
        q = q.where(Liquidation.fecha <= hasta)
    tol = float(param("tolerancia_merma_pp", 1) or 1)
    for liq in db().execute(q).scalars():
        if is_desmedro(liq.product_code):
            continue
        real = merma_real_pct(liq)
        bom = bom_merma_projection(liq.product_code)
        if bom and bom["pct"] is not None:
            prevista, fuente = bom["pct"], "Lista de materiales (desmedro " + ", ".join(bom["componentes"]) + ")"
        else:
            prevista, nivel = _merma_pct(liq.product_code, liq.product_code)
            prevista = prevista if nivel != "sin definir" else None
            fuente = (f"Configuración ({nivel})" if prevista is not None else "Sin merma proyectada") + (
                " – el desmedro de la lista es simbólico" if bom and bom["simbolico"] else "")
        desv = round(real - prevista, 2) if real is not None and prevista is not None else None
        out.append({"liq": liq, "real": real, "prevista": prevista, "fuente": fuente, "desviacion": desv,
                    "fuera": desv is not None and abs(desv) > tol})
    return out


def bom_products():
    v = active_bom()
    if v is None:
        return []
    return list(db().execute(select(BOMLine.padre, func.min(BOMLine.padre_desc)).where(BOMLine.version_id == v.id)
                             .group_by(BOMLine.padre).order_by(BOMLine.padre)).all())


# ----------------------------- partes de producción -------------------------
LINEAS_ENVASADO = ("R1", "R2", "R3", "ENV_MANUAL")


def _perdida_kg(r):
    if r.tipo == "ENVASADO":
        return max(r.peso_entrada_kg - (r.unidades or 0) * (r.presentacion_kg or 0), 0)
    return r.desmedro_kg or 0


def register_report(user, linea, fecha, product_code, peso_entrada_kg, granel_kg=0, mp_kg=0, cal3_kg=0, desmedro_kg=0,
                    presentacion_kg=None, unidades=None, sobrante_kg=0, of="", op="", turno="", hora_inicio="", hora_fin="",
                    horas=None, operarios=None, cliente="", mp_codigo="", lote="", estado="EN PROCESO", observacion="",
                    parada_min=None, motivo_parada=""):
    """Registra el parte de producción con las fórmulas de los formatos actuales:
    selección (Truer, Cimbria, selección manual): total = granel + MP + cal3 + desmedro; % rendimiento = granel / peso;
    % desmedro = desmedro / peso. Envasado (R1-R3): unidades teóricas = peso MP / presentación; % rendimiento =
    unidades / teóricas; desmedro = kg de MP no convertidos en unidades."""
    from ..models import ProductionReport
    from .core import has_perm
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Registra el parte Producción (asistentes de producción).")
    lineas = set(__import__("app.services.lineas_prod", fromlist=["x"]).codigos())
    if linea not in lineas:
        raise BusinessError("Línea de producción no válida.")
    if not product_code or db().get(Product, product_code) is None:
        raise BusinessError("Producto no existe.")
    if not peso_entrada_kg or peso_entrada_kg <= 0:
        raise BusinessError("Indique el peso de entrada (kg de materia prima).")
    tipo = "ENVASADO" if linea in LINEAS_ENVASADO else "SELECCION"
    if estado == "PROGRAMADO":
        # parte programado: lo que se producirá (kg de entrada previstos); los resultados se completan después
        r = ProductionReport(linea=linea, tipo=tipo, fecha=fecha or date.today(), op=op, of=(of or "").strip(), turno=turno,
                             cliente=cliente, product_code=product_code, mp_codigo=mp_codigo, lote=lote,
                             peso_entrada_kg=peso_entrada_kg, presentacion_kg=presentacion_kg, estado="PROGRAMADO",
                             observacion=observacion, user_id=user.id)
        db().add(r)
        db().flush()
        audit(user, "PARTE_PROGRAMADO", "ProductionReport", r.id, {"linea": linea, "fecha": r.fecha.isoformat()})
        return r
    r = ProductionReport(linea=linea, tipo=tipo, fecha=fecha or date.today(), op=op, of=(of or "").strip(), turno=turno,
                         hora_inicio=hora_inicio, hora_fin=hora_fin, horas=horas, operarios=operarios, cliente=cliente,
                         product_code=product_code, mp_codigo=mp_codigo, lote=lote, peso_entrada_kg=peso_entrada_kg,
                         granel_kg=granel_kg or 0, mp_kg=mp_kg or 0, cal3_kg=cal3_kg or 0, desmedro_kg=desmedro_kg or 0,
                         presentacion_kg=presentacion_kg, unidades=unidades, sobrante_kg=sobrante_kg or 0, estado=estado,
                         observacion=observacion, user_id=user.id, parada_min=parada_min,
                         motivo_parada=(motivo_parada or "").strip())
    if tipo == "ENVASADO":
        if not presentacion_kg or unidades is None:
            raise BusinessError("En envasado indique la presentación (kg) y las unidades producidas.")
        teoricas = peso_entrada_kg / presentacion_kg
        r.rendimiento_pct = round(100 * unidades / teoricas, 2) if teoricas else None
        r.granel_kg = unidades * presentacion_kg
        r.desmedro_kg = _perdida_kg(r)
        r.diferencia_kg = round(r.desmedro_kg - (r.cal3_kg or 0) - (r.sobrante_kg or 0), 3)
    else:
        total = r.granel_kg + r.mp_kg + r.cal3_kg + r.desmedro_kg
        r.rendimiento_pct = round(100 * r.granel_kg / peso_entrada_kg, 2)
        r.diferencia_kg = round(peso_entrada_kg - total, 3)
    r.desmedro_pct = round(100 * _perdida_kg(r) / peso_entrada_kg, 2)
    if horas:
        r.ratio_kg_hora = round(r.granel_kg / horas, 1)
    db().add(r)
    db().flush()
    umbral = param("umbral_merma_pct")
    from .parte import sin_merma
    if sin_merma(linea):
        umbral = None  # V124: RAUMAK 1 y 2 no botan merma (solo remanente): no se alerta merma
        from .parte import avisar_merma_mal_manejo  # V151: si igual sale merma, se avisa a Operaciones y Producción
        avisar_merma_mal_manejo(r, r.desmedro_kg or ((r.desmedro_pct or 0) * (r.peso_entrada_kg or 0) / 100), user)
    if umbral is not None and r.desmedro_pct > float(umbral):
        alerts.emit("MERMA_FUERA_PARAMETRO", f"Desmedro {r.desmedro_pct}% en {linea} (OF {r.of or '-'})",
                    f"Umbral configurado {umbral}%. Producto {product_code}, lote {lote}. Rendimiento {r.rendimiento_pct}%.",
                    "ProductionRequest", "", creado_por=user)
    audit(user, "PARTE_PRODUCCION", "ProductionReport", r.id, {"linea": linea, "of": r.of, "desmedro_pct": r.desmedro_pct,
                                                               "rendimiento_pct": r.rendimiento_pct})
    return r


# ----------------------------- planeamiento (13-oct) -------------------------
def _inicio(periodo, f):
    if periodo == "SEMANA":
        return f - timedelta(days=f.weekday())
    if periodo == "MES":
        return f.replace(day=1)
    return f


def _fin(periodo, f):
    if periodo == "SEMANA":
        return f + timedelta(days=6)
    if periodo == "MES":
        nxt = (f.replace(day=28) + timedelta(days=4)).replace(day=1)
        return nxt - timedelta(days=1)
    return f


def add_plan(user, periodo, fecha, product_code, cantidad, line_code=None, comentario="", insumo=""):
    """Producción ingresa lo que producirá (día, semana o mes) para contrastarlo con la liquidación."""
    from ..models import ProductionPlan
    from .core import has_perm
    if not (has_perm(user, "produccion.programar") or has_perm(user, "produccion.liquidar")):
        raise BusinessError("El planeamiento lo registra Producción.")
    periodo = (periodo or "DIA").upper()
    if periodo not in ("DIA", "SEMANA", "MES"):
        raise BusinessError("Periodo inválido (DIA, SEMANA o MES).")
    if fecha is None:
        raise BusinessError("Indique la fecha.")
    if db().get(Product, product_code) is None:
        raise BusinessError(f"Producto {product_code} no existe.")
    if not cantidad or cantidad <= 0:
        raise BusinessError("La cantidad planificada debe ser mayor que cero.")
    if line_code:  # V88: R1, R2, R3 y envasado manual solo generan PT y MQ (y lo que se configure por línea)
        from .lineas_prod import validar as _validar_linea
        _validar_linea(line_code, product_code)
    pl = ProductionPlan(periodo=periodo, fecha=_inicio(periodo, fecha), product_code=product_code, cantidad=cantidad,
                        line_code=line_code or None, comentario=comentario, user_id=user.id,
                        insumo=(insumo or "").strip().split(" · ")[0].split(" ")[0].upper()[:60])
    db().add(pl)
    db().flush()
    audit(user, "PLAN_PRODUCCION", "ProductionPlan", pl.id, {"periodo": periodo, "fecha": pl.fecha.isoformat(),
                                                             "producto": product_code, "cantidad": cantidad})
    return pl


def plan_status(pl, real=None):
    """Estado de una entrada del programa: LIQUIDADO (lo liquidado del periodo cubre lo planificado), PENDIENTE (con su
    motivo) o PROGRAMADO. Lo liquidado no se edita."""
    if real is None:
        real = sum(l.cantidad_completada or 0 for l in db().execute(select(Liquidation).where(
            Liquidation.product_code == pl.product_code, Liquidation.estado != "BLOQUEADA",
            Liquidation.fecha >= pl.fecha, Liquidation.fecha <= _fin(pl.periodo, pl.fecha))).scalars())
    if pl.cantidad and real >= pl.cantidad - 1e-9:
        return "LIQUIDADO", "", real
    if pl.cambio_pendiente:
        c = pl.cambio_pendiente
        detalle = f"cantidad {c.get('antes', 0):g} → {float(c.get('cantidad') or 0):g}"
        if c.get("fecha"):
            detalle += f", fecha {c['fecha']}"
        return "PENDIENTE", f"validación del Jefe de Producción ({detalle}; {c.get('motivo', '')})", real
    return "PROGRAMADO", "", real


def update_plan(user, pl, cantidad, comentario, fecha=None, line_code=None):
    """La programación puede variar manualmente por una variable no contemplada (observaciones al demo v0.6). La
    preprogramada por el sistema la edita el Jefe de Producción (obs. demo v0.7)."""
    from .core import has_perm
    if not (has_perm(user, "produccion.programar") or has_perm(user, "produccion.liquidar")):
        raise BusinessError("La programación la modifica Producción.")
    if pl.origen == "SISTEMA" and not has_perm(user, "produccion.programar"):
        raise BusinessError("El planeamiento preprogramado por el sistema lo edita el Jefe de Producción.")
    if not (comentario or "").strip():
        raise BusinessError("Indique el motivo del cambio de la programación.")
    antes = pl.cantidad
    if cantidad is None or cantidad < 0:
        raise BusinessError("Cantidad inválida.")
    if plan_status(pl)[0] == "LIQUIDADO":
        raise BusinessError("La programación ya está liquidada: no se modifica.")
    nueva_fecha = _inicio(pl.periodo, fecha) if fecha else None
    if nueva_fecha == pl.fecha:
        nueva_fecha = None
    nueva_linea = (line_code or "").strip() or None  # V49: también se cambia de línea
    if nueva_linea == (pl.line_code or None):
        nueva_linea = None
    if nueva_linea:  # V88: la línea nueva debe poder generar el producto
        from .lineas_prod import validar as _validar_linea
        _validar_linea(nueva_linea, pl.product_code)
    if not has_perm(user, "produccion.plan_validar"):
        # ronda 23-oct-2026: el cambio del asistente queda pendiente hasta que lo valida el Jefe de Producción
        pl.cambio_pendiente = {"cantidad": cantidad, "motivo": comentario.strip(), "user": user.nombre, "user_id": user.id,
                               "ts": now().isoformat(timespec="minutes"), "antes": antes,
                               "fecha": nueva_fecha.isoformat() if nueva_fecha else "",
                               "linea": nueva_linea or ""}
        alerts.emit("PROGRAMA_CAMBIO_POR_VALIDAR", f"Validar cambio de programa: {pl.product_code} {antes:g} → {cantidad:g}",
                    f"{pl.periodo} {pl.fecha:%d/%m/%Y}. Propuesto por {user.nombre}: {comentario.strip()}", "ProductionPlan", pl.id,
                    dedup_key=f"PLAN_CAMBIO:{pl.id}:{pl.cambio_pendiente['ts']}", creado_por=user)
        audit(user, "PLAN_CAMBIO_PROPUESTO", "ProductionPlan", pl.id, pl.cambio_pendiente)
        return pl
    if cantidad == 0:
        db().delete(pl)
    else:
        pl.cantidad = cantidad
        if nueva_fecha:
            pl.comentario = (pl.comentario + "\n" if pl.comentario else "") + f"{user.nombre}: fecha {pl.fecha:%d/%m/%Y} → {nueva_fecha:%d/%m/%Y}"
            pl.fecha = nueva_fecha
        if nueva_linea:
            pl.comentario = (pl.comentario + "\n" if pl.comentario else "") + f"{user.nombre}: línea {pl.line_code or '-'} → {nueva_linea}"
            pl.line_code = nueva_linea
        pl.comentario = (pl.comentario + "\n" if pl.comentario else "") + f"{user.nombre}: {antes:g} → {cantidad:g} ({comentario.strip()})"
    audit(user, "PLAN_PRODUCCION_MODIFICADO", "ProductionPlan", pl.id, {"antes": antes, "despues": cantidad,
                                                                         "motivo": comentario.strip()})


def plan_vs_real(periodo="DIA", desde=None, hasta=None):
    """Cumplimiento del plan: por periodo y producto, plan vs cantidad liquidada. Tasa = Σ min(real, plan) / Σ plan."""
    from ..models import ProductionPlan
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=30)
    s = db()
    plans = list(s.execute(select(ProductionPlan).where(ProductionPlan.periodo == periodo, ProductionPlan.fecha >= _inicio(periodo, desde),
                                                        ProductionPlan.fecha <= hasta)).scalars())
    liqs = list(s.execute(select(Liquidation).where(Liquidation.fecha >= _inicio(periodo, desde),
                                                    Liquidation.fecha <= _fin(periodo, hasta))).scalars())
    real = {}
    for l in liqs:
        k = (_inicio(periodo, l.fecha), l.product_code)
        real[k] = real.get(k, 0) + (l.cantidad_completada or 0)
    plan = {}
    for p in plans:
        k = (p.fecha, p.product_code)
        plan[k] = plan.get(k, 0) + p.cantidad
    if periodo != "DIA":
        # V48: el plan diario (p. ej. el que se sube con el Excel de Producción) también cuenta en la semana o el mes,
        # salvo que para ese periodo y producto haya un plan semanal o mensual propio
        diarios = {}
        for p in s.execute(select(ProductionPlan).where(ProductionPlan.periodo == "DIA",
                                                        ProductionPlan.fecha >= _inicio(periodo, desde),
                                                        ProductionPlan.fecha <= _fin(periodo, hasta))).scalars():
            k = (_inicio(periodo, p.fecha), p.product_code)
            diarios[k] = diarios.get(k, 0) + p.cantidad
            plans.append(p)
        for k, q in diarios.items():
            plan.setdefault(k, q)
    filas = []
    for k in sorted(set(plan) | {k for k in real if k[0] >= _inicio(periodo, desde)}):
        pl, re_ = plan.get(k), real.get(k, 0)
        filas.append({"inicio": k[0], "fin": _fin(periodo, k[0]), "producto": k[1], "plan": pl, "real": re_,
                      "cumplimiento": round(100 * min(re_, pl) / pl, 1) if pl else None, "sin_plan": pl is None})
    con_plan = [f for f in filas if f["plan"]]
    tasa = round(100 * sum(min(f["real"], f["plan"]) for f in con_plan) / sum(f["plan"] for f in con_plan), 1) if con_plan else None
    por_periodo = {}
    for f in filas:
        d = por_periodo.setdefault(f["inicio"], {"plan": 0, "real": 0})
        d["plan"] += f["plan"] or 0
        d["real"] += f["real"]
    return {"periodo": periodo, "desde": desde, "hasta": hasta, "filas": filas, "tasa": tasa,
            "serie": sorted(por_periodo.items()), "planes": plans}


# ----------------------------- revisión de la lista de materiales -------------
def review_bom(req, user, conforme, comentario=""):
    """Producción visualiza la lista de materiales asignada a la solicitud y confirma que es la correcta (o la observa)."""
    from .core import has_perm
    if not has_perm(user, "produccion.bom_aprobar"):
        raise BusinessError("La lista de materiales la revisa y aprueba el Jefe o el Asistente de Producción (no Almacén).")
    if not conforme and not (comentario or "").strip():
        raise BusinessError("Indique qué está mal en la lista de materiales.")
    v = active_bom()
    req.bom_revision = {"conforme": bool(conforme), "comentario": (comentario or "").strip(), "user": user.nombre,
                        "ts": now().isoformat(), "version": v.version if v else None}
    if not conforme:
        alerts.emit("BOM_OBSERVADA", f"Lista de materiales observada: {req.product_code}",
                    f"Solicitud #{req.id}: {comentario}", "ProductionRequest", req.id, creado_por=user)
    audit(user, "BOM_REVISADA", "ProductionRequest", req.id, req.bom_revision)
    return req


def complete_report(r, user, **valores):
    """Completa un parte PROGRAMADO con los resultados reales (mismas fórmulas que register_report)."""
    if r.estado != "PROGRAMADO":
        raise BusinessError("Solo se completa un parte programado.")
    datos = {k: getattr(r, k) for k in ("linea", "fecha", "product_code", "peso_entrada_kg", "of", "op", "turno", "cliente",
                                        "mp_codigo", "lote", "observacion")}
    datos.update({k: v for k, v in valores.items() if v not in (None, "")})
    estado = valores.get("estado") or "EN PROCESO"
    if estado == "PROGRAMADO":
        estado = "EN PROCESO"
    nuevo = register_report(user, datos["linea"], datos["fecha"], datos["product_code"], datos["peso_entrada_kg"],
                            valores.get("granel_kg") or 0, valores.get("mp_kg") or 0, valores.get("cal3_kg") or 0,
                            valores.get("desmedro_kg") or 0, valores.get("presentacion_kg"), valores.get("unidades"),
                            valores.get("sobrante_kg") or 0, datos["of"], datos["op"], datos["turno"],
                            valores.get("hora_inicio", ""), valores.get("hora_fin", ""), valores.get("horas"),
                            valores.get("operarios"), datos["cliente"], datos["mp_codigo"], datos["lote"], estado,
                            datos["observacion"])
    db().delete(r)
    db().flush()
    audit(user, "PARTE_PROGRAMADO_COMPLETADO", "ProductionReport", nuevo.id, {"programado": r.id})
    return nuevo


# --------------- requerimientos consolidados y preprogramación (obs. demo v0.7) ---------------
OPEN_REQ = ("BORRADOR", "ENVIADA", "VALIDADA", "PROGRAMADA")


def requirements(periodo="SEMANA", desde=None, hasta=None):
    """Consolidado de lo que Producción debe tener por producto y periodo: solicitudes de producción abiertas (por OV o
    manuales) y faltantes de OV de productos con lista de materiales que aún no tienen solicitud."""
    from .stock import ORDEN_ESTADOS_CERRADOS, line_reserved
    periodo = (periodo or "SEMANA").upper()
    desde = desde or date.today()
    hasta = hasta or desde + timedelta(days={"DIA": 7, "SEMANA": 35, "MES": 92}.get(periodo, 35))
    s = db()
    acc = {}

    def sumar(prod, fecha, cant, fuente, ref):
        if fecha is None or not (desde <= fecha <= hasta) or cant <= 1e-9:
            return
        k = (_inicio(periodo, fecha), prod)
        a = acc.setdefault(k, {"inicio": k[0], "fin": _fin(periodo, k[0]), "producto": prod, "cantidad": 0.0,
                               "primera_fecha": fecha, "fuentes": []})
        a["cantidad"] += cant
        a["primera_fecha"] = min(a["primera_fecha"], fecha)
        a["fuentes"].append(f"{fuente} {ref}")
    con_solicitud = set()
    for r in s.execute(select(ProductionRequest).where(ProductionRequest.estado.in_(OPEN_REQ))).scalars():
        f = r.fecha_programada or r.fecha_requerida or (r.order.fecha_compromiso if r.order else None)
        sumar(r.product_code, f, r.cantidad, "Solicitud", f"#{r.id}" + (f" (OV {r.order.numero})" if r.order else ""))
        if r.order_id:
            con_solicitud.add((r.order_id, r.product_code))
    con_bom = {p for p, _ in bom_products()}
    for o in s.execute(select(SalesOrder).where(SalesOrder.estado.notin_(ORDEN_ESTADOS_CERRADOS),
                                                SalesOrder.estado_stock.in_(("INCOMPLETA", "SIN_STOCK")))).scalars():
        for l in o.lines:
            if not l.activa or l.product_code not in con_bom or (o.id, l.product_code) in con_solicitud:
                continue
            falt = l.cantidad - l.despachado - line_reserved(l)
            sumar(l.product_code, o.fecha_compromiso, falt, "Faltante OV", o.numero)
    # V30: facturas de reserva sin entrega aprobadas por la Jefatura de Producción (si su OV no está abierta en el módulo)
    from .facturas_reserva import para_preprogramacion
    for x in para_preprogramacion():
        if x.product_code in con_bom:
            sumar(x.product_code, x.fecha_entrega or date.today(), x.pendiente, "Factura de reserva", x.numero)
    planificado = {}
    from ..models import ProductionPlan
    for pl in s.execute(select(ProductionPlan).where(ProductionPlan.periodo == periodo, ProductionPlan.fecha >= _inicio(periodo, desde),
                                                     ProductionPlan.fecha <= hasta)).scalars():
        planificado[(pl.fecha, pl.product_code)] = planificado.get((pl.fecha, pl.product_code), 0) + pl.cantidad
    filas = sorted(acc.values(), key=lambda a: (a["inicio"], a["producto"]))
    for a in filas:
        a["planificado"] = planificado.get((a["inicio"], a["producto"]), 0)
        a["por_planificar"] = max(a["cantidad"] - a["planificado"], 0)
    return {"periodo": periodo, "desde": desde, "hasta": hasta, "filas": filas}


def suggested_line(product_code):
    """V18: línea sugerida para el producto: la de su última solicitud programada o su último parte de producción."""
    r = db().execute(select(ProductionRequest.line_code).where(ProductionRequest.product_code == product_code,
                                                               ProductionRequest.line_code.is_not(None))
                     .order_by(ProductionRequest.id.desc())).scalars().first()
    if r:
        return r
    from ..models import ProductionLine, ProductionReport
    lin = db().execute(select(ProductionReport.linea).where(ProductionReport.product_code == product_code)
                       .order_by(ProductionReport.id.desc())).scalars().first()
    return lin if lin and db().get(ProductionLine, lin) is not None else None


def add_plans(user, periodo, filas):
    """V18: registra varios productos a la vez; cada fila con fecha, producto, cantidad, línea y comentario."""
    creadas = []
    for i, f in enumerate(filas, 1):
        if not (f.get("product_code") or "").strip() and not f.get("cantidad"):
            continue
        try:
            creadas.append(add_plan(user, periodo, f.get("fecha"), (f.get("product_code") or "").strip().upper().split(" ")[0],
                                    f.get("cantidad"), f.get("line_code") or None, f.get("comentario") or "",
                                    f.get("insumo") or ""))
        except BusinessError as e:
            raise BusinessError(f"Fila {i}: {e}")
    if not creadas:
        raise BusinessError("Complete al menos una fila (producto y cantidad).")
    if periodo in ("DIA", "SEMANA", "MES"):  # V72/V76: avisar a Almacén qué entregar y a Producción lo que revisar
        try:
            from .plan_produccion_v72 import avisar
            fechas = [c.fecha for c in creadas]
            fin = max(fechas) + timedelta(days={"DIA": 0, "SEMANA": 6, "MES": 30}[periodo])
            avisar(user, max(min(fechas), date.today()), fin)
        except Exception:  # noqa: BLE001 - el aviso no debe impedir registrar el plan
            pass
    return creadas


def preschedule_plan(user, periodo="SEMANA", desde=None, hasta=None):
    """El sistema preprograma el planeamiento con los requerimientos consolidados (lo que falta planificar); el Jefe de
    Producción lo revisa y edita. Devuelve las entradas creadas."""
    from ..models import ProductionPlan
    from .core import has_perm
    if user is not None and not (has_perm(user, "produccion.programar") or has_perm(user, "produccion.liquidar")):
        raise BusinessError("El planeamiento lo actualiza Producción.")
    d = requirements(periodo, desde, hasta)
    nuevas = []
    for a in d["filas"]:
        if a["por_planificar"] <= 1e-9:
            continue
        pl = ProductionPlan(periodo=d["periodo"], fecha=a["inicio"], product_code=a["producto"], cantidad=round(a["por_planificar"], 4),
                            comentario="Preprogramado por el sistema: " + "; ".join(a["fuentes"][:6]), origen="SISTEMA",
                            user_id=user.id if user else None, line_code=suggested_line(a["producto"]))
        db().add(pl)
        nuevas.append(pl)
    db().flush()
    if nuevas:
        audit(user, "PLAN_PREPROGRAMADO", "ProductionPlan", ",".join(str(p.id) for p in nuevas),
              {"periodo": d["periodo"], "entradas": len(nuevas)})
    return nuevas


def validate_plan_change(user, pl, aprobar, comentario=""):
    """El Jefe de Producción (o quien tenga su perfil) valida el cambio de programa propuesto por un asistente."""
    from .core import has_perm
    if not has_perm(user, "produccion.plan_validar"):
        raise BusinessError("Valida los cambios al programa el Jefe de Producción.")
    c = dict(pl.cambio_pendiente or {})
    if not c:
        raise BusinessError("No hay un cambio pendiente.")
    if not aprobar and not (comentario or "").strip():
        raise BusinessError("Indique por qué no se aprueba el cambio.")
    alerts.close_by_system(f"PLAN_CAMBIO:{pl.id}:{c.get('ts')}", "Cambio validado" if aprobar else "Cambio rechazado")
    pl.cambio_pendiente = {}
    audit(user, "PLAN_CAMBIO_" + ("APROBADO" if aprobar else "RECHAZADO"), "ProductionPlan", pl.id, dict(c, comentario=comentario))
    if not aprobar:
        return pl
    antes = pl.cantidad
    if float(c["cantidad"]) == 0:
        db().delete(pl)
        return None
    pl.cantidad = float(c["cantidad"])
    if c.get("fecha"):
        pl.fecha = date.fromisoformat(c["fecha"])
    if c.get("linea"):
        pl.line_code = c["linea"]
    pl.comentario = (pl.comentario + "\n" if pl.comentario else "") + (f"{c['user']}: {antes:g} → {pl.cantidad:g} "
                                                                       f"({c['motivo']}); validado por {user.nombre}")
    return pl


GRANOS = ("MP", "GR", "C3")


def _tipo(p, code=""):
    return (p.tipo if p is not None and p.tipo else (code.split("-")[0] if "-" in code else "")).upper()


def _especie(p):
    """Grano de un artículo: producto base o la primera palabra de la descripción (ARVEJA, FRIJOL, QUINUA…)."""
    base = (p.producto_base or p.descripcion or "").upper().replace("*", " ").split()
    return base[0] if base else ""


def check_substitute(orig, nuevo, orig_code=""):
    """Validación por categoría al cambiar un componente: un grano solo por el mismo grano (MP o granel), un envase o
    insumo solo por otro de su misma categoría."""
    t0, t1 = _tipo(orig, orig_code), _tipo(nuevo, nuevo.code)
    if t0 in GRANOS:
        if t1 not in GRANOS:
            raise BusinessError(f"{nuevo.code} no es materia prima ni granel: no reemplaza a {orig_code}.")
        if orig is not None and _especie(orig) and _especie(nuevo) != _especie(orig):
            raise BusinessError(f"No se puede reemplazar {_especie(orig).lower()} por {_especie(nuevo).lower()}: "
                                "el componente alternativo debe ser el mismo grano.")
    elif t0 and t1 != t0:
        raise BusinessError(f"{nuevo.code} ({t1 or 'sin tipo'}) no es de la misma categoría que {orig_code} ({t0}).")
    elif orig is not None and orig.categoria_reposicion and nuevo.categoria_reposicion \
            and orig.categoria_reposicion != nuevo.categoria_reposicion:
        raise BusinessError(f"{nuevo.code} es «{nuevo.categoria_reposicion}» y {orig_code} es «{orig.categoria_reposicion}».")


def substitutes(line):
    """Componentes válidos para reemplazar el de una línea de la receta (para el selector del lápiz)."""
    orig = db().get(Product, line.componente)
    out = []
    for p in db().execute(select(Product).order_by(Product.code)).scalars():
        if p.code == line.componente:
            continue
        try:
            check_substitute(orig, p, line.componente)
        except BusinessError:
            continue
        out.append(p)
    return out


def edit_bom_line(user, line, cantidad=None, componente=None, motivo=""):
    """Ronda 23-oct-2026: los asistentes pueden modificar la receta (aviso informativo al Jefe); solo el Jefe cambia el
    código de un componente (p. ej. un granel alternativo), siempre con motivo."""
    from .core import has_perm
    if not has_perm(user, "produccion.bom_aprobar"):
        raise BusinessError("Modifica la receta Producción.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del cambio de la receta.")
    jefe = has_perm(user, "produccion.plan_validar")
    antes = {"componente": line.componente, "cantidad": line.cantidad}
    componente = (componente or "").strip().upper()
    if componente and componente != line.componente:
        if not jefe:
            raise BusinessError("Solo el Jefe de Producción cambia el código de un componente.")
        comp = db().get(Product, componente)
        if comp is None:
            raise BusinessError(f"El componente {componente} no existe en el catálogo.")
        check_substitute(db().get(Product, line.componente), comp, line.componente)
        line.componente, line.componente_desc = componente, comp.descripcion
    if cantidad is not None:
        if cantidad <= 0:
            raise BusinessError("La cantidad debe ser mayor que cero.")
        line.cantidad = cantidad
    v = line.version_obj
    cambios = dict(v.cambios or {})
    cambios.setdefault("ediciones", []).append({"padre": line.padre, "antes": antes, "despues": {"componente": line.componente,
                                                "cantidad": line.cantidad}, "motivo": motivo.strip(), "user": user.nombre,
                                                "ts": now().isoformat(timespec="minutes")})
    v.cambios = cambios
    if not jefe:
        alerts.emit("BOM_CAMBIO_ASISTENTE", f"Receta modificada: {line.padre}",
                    f"{user.nombre} cambió {antes['componente']} {antes['cantidad']:g} → {line.componente} {line.cantidad:g}. "
                    f"Motivo: {motivo.strip()}", "BOMVersion", v.id, creado_por=user)
    audit(user, "BOM_EDITADA", "BOMLine", line.id, {"antes": antes, "motivo": motivo})
    return line


def kg_de(product_code, cantidad):
    """V48: kg de una cantidad del artículo: por su peso por unidad; el granel, la MP y lo que se mide en kg ya está en kg
    (antes el granel sin peso por unidad contaba 0 kg en la capacidad)."""
    from .stock import product_kind
    p = db().get(Product, product_code)
    if p is None or not cantidad:
        return 0.0
    if p.peso_kg:
        return cantidad * p.peso_kg
    return cantidad if (p.um or "").upper().startswith("K") or product_kind(p) in ("GR", "MP") else 0.0


def capacity_vs_plan(desde, hasta):
    """V14: por grupo de capacidad (tabla de capacidades por línea), en el periodo: capacidad real (kg/día × jornadas
    operativas), programada (solicitudes programadas y plan con línea, en kg) y ejecutada (kg de los partes de
    producción cerrados o en curso), con su utilización."""
    from ..models import ProductionPlan, ProductionReport
    dias = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]
    jornadas = sum(day_factor(d) for d in dias)
    out = []
    for g in param("capacidad_lineas", []) or []:
        lineas = list(g.get("lineas") or [])
        cap = float(g.get("kg_dia") or 0) * jornadas
        prog = sum(r.cantidad * ((r.product.peso_kg if r.product else 0) or 0) for r in db().execute(
            select(ProductionRequest).where(ProductionRequest.line_code.in_(lineas), ProductionRequest.fecha_programada >= desde,
                                            ProductionRequest.fecha_programada <= hasta,
                                            ProductionRequest.estado.in_(("PROGRAMADA", "EN_PROCESO", "COMPLETADA")))).scalars())
        plan = 0.0
        for p in db().execute(select(ProductionPlan).where(ProductionPlan.line_code.in_(lineas), ProductionPlan.fecha >= desde,
                                                           ProductionPlan.fecha <= hasta)).scalars():
            plan += kg_de(p.product_code, p.cantidad)
        ejec = 0.0
        for r in db().execute(select(ProductionReport).where(ProductionReport.linea.in_(lineas), ProductionReport.fecha >= desde,
                                                             ProductionReport.fecha <= hasta,
                                                             ProductionReport.estado.notin_(("PROGRAMADO", "ANULADO")))).scalars():
            if r.tipo == "ENVASADO" and r.unidades and r.presentacion_kg:
                ejec += r.unidades * r.presentacion_kg
            else:
                ejec += (r.granel_kg or 0) + (r.mp_kg or 0) or (r.peso_entrada_kg or 0)
        programada = max(prog, plan)
        pct = (lambda x: round(100 * x / cap, 1) if cap else None)
        out.append({"grupo": g.get("grupo"), "proceso": {"SELECCION": "Selección", "ENVASADO": "Envasado"}.get(g.get("proceso"), (g.get("proceso") or "").title()), "lineas": lineas, "kg_dia": g.get("kg_dia"),
                    "capacidad": round(cap, 1), "programada": round(programada, 1), "ejecutada": round(ejec, 1),
                    "pct_programada": pct(programada), "pct_ejecutada": pct(ejec),
                    "cumplimiento": round(100 * ejec / programada, 1) if programada else None})
    return {"desde": desde, "hasta": hasta, "jornadas": jornadas, "filas": out}
