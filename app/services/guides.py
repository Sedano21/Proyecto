"""Pre-guía, guía y corte de rutas (V12, 29-oct-2026).

- Al terminar el picking se genera la pre-guía de la OV (lo preparado contra lo pedido, con lotes). La revisan y validan
  el Coordinador o el Asistente de Distribución; validada, se registra como guía (entrega) en SAP y queda en el
  expediente del cliente (documentos de la OV).
- Las guías y pre-guías solo las modifican el Coordinador y el Asistente de Distribución.
- La fecha de la pre-guía o de la guía emitida se puede cambiar indicando el motivo (p. ej. se emitió para hoy y el
  pedido sale mañana). El cambio va a SAP; si el cambio se hace en SAP, llega al módulo con la sincronización de despachos.
- Corte de rutas: las rutas del día siguiente se planifican hasta las 15:00 del día anterior. Lo que se prepare o se pida
  para mañana después del corte se registra y se alerta a Distribución para que confirme si entra en la ruta.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import OrderAttachment, RouteStop, SalesOrder, now
from . import alerts
from .core import BusinessError, audit, has_perm, param


def _guarda(user):
    if not has_perm(user, "distribucion.guia_modificar"):
        raise BusinessError("Las guías las validan y modifican el Coordinador y el Asistente de Distribución.")


def _stop(order):
    return db().execute(select(RouteStop).where(RouteStop.order_id == order.id).order_by(RouteStop.id.desc())).scalars().first()


def _ya_guiado(anteriores):
    """V187: lo que ya salió en guías validadas anteriores de la OV, por producto y por (producto, lote)."""
    por_prod, por_lote = {}, {}
    for pg in anteriores:
        for it in pg.get("items") or []:
            por_prod[it["codigo"]] = por_prod.get(it["codigo"], 0) + (it.get("preparado") or 0)
            for x in it.get("lotes") or []:
                k = (it["codigo"], (x.get("lote") or "").upper())
                por_lote[k] = por_lote.get(k, 0) + (x.get("cantidad") or 0)
    return por_prod, por_lote


def generate(order, user=None):
    """Pre-guía de la OV con lo preparado (y sus lotes) frente a lo pedido. V187: si la OV ya tiene una guía validada
    (picking parcial cuyo faltante se volvió a picar), la nueva pre-guía es solo de lo que faltaba: guía aparte."""
    prev = dict(order.preguia or {})
    anteriores = list(prev.get("anteriores") or [])
    if prev.get("estado") == "VALIDADA":
        anteriores.append({k: v for k, v in prev.items() if k != "anteriores"})
    ya_prod, ya_lote = _ya_guiado(anteriores)
    items, dif = [], []
    for l in order.lines:
        if not l.activa:
            continue
        res = [r for r in l.reservations if r.estado in ("ACTIVA", "CONSUMIDA")]
        prep = l.preparado if l.preparado > 0 else sum(r.cantidad for r in res if r.estado == "ACTIVA")
        lotes_l = [{"lote": r.lot.lote, "cantidad": r.cantidad, "fv": r.lot.fecha_venc.isoformat() if r.lot.fecha_venc else "",
                    "fp": r.lot.fecha_fab.isoformat() if r.lot.fecha_fab else "",
                    "por_liquidar": r.lot.estado == "POR_LIQUIDAR"}  # V177: anotado del sticker
                   for r in res]
        # V195: si en el picking se corrigió la FP o la FV del sticker, la pre-guía lleva la del registro
        from ..models import PickingRecord
        recs_l = list(db().execute(select(PickingRecord).where(PickingRecord.line_id == l.id).order_by(PickingRecord.id)).scalars())
        # V234: el mismo lote con fechas distintas en el sticker (p. ej. 4 del 09/11 y 20 del 02/09) va en filas separadas
        nuevos = []
        for x in lotes_l:
            suyos = [rec for rec in recs_l if (rec.lote or "").upper() == x["lote"].upper()]
            grupos = {}
            for rec in suyos:
                k = (rec.fecha_produccion.isoformat() if rec.fecha_produccion else x["fp"],
                     rec.fecha_venc.isoformat() if rec.fecha_venc else x["fv"])
                grupos[k] = grupos.get(k, 0.0) + (rec.cantidad or 0)
            if len(grupos) <= 1:
                if grupos:
                    x["fp"], x["fv"] = next(iter(grupos))
                nuevos.append(x)
                continue
            for (fp, fv), q in grupos.items():
                nuevos.append({**x, "fp": fp, "fv": fv, "cantidad": q})
        vistos, lotes_l = set(), []
        for x in nuevos:  # dos reservas del mismo lote no duplican las filas por fecha
            k = (x["lote"].upper(), x["fp"], x["fv"])
            if k in vistos and len([n for n in nuevos if (n["lote"].upper(), n["fp"], n["fv"]) == k]) > 1 and \
                    any(rec for rec in recs_l if (rec.lote or "").upper() == x["lote"].upper()):
                continue
            vistos.add(k)
            lotes_l.append(x)
        lotes_l = completar_con_registros(lotes_l, recs_l, prep)  # V409
        pedido = l.cantidad
        if anteriores:
            prep = max(prep - ya_prod.get(l.product_code, 0), 0)
            pedido = max(l.cantidad - ya_prod.get(l.product_code, 0), 0)
            for x in lotes_l:
                x["cantidad"] = max(x["cantidad"] - ya_lote.get((l.product_code, x["lote"].upper()), 0), 0)
            lotes_l = [x for x in lotes_l if x["cantidad"] > 1e-9]
            if prep <= 1e-9 and pedido <= 1e-9:
                continue  # ya salió completo en la guía anterior
        items.append({"codigo": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                      "presentacion": (l.product.presentacion if l.product else "") or "",
                      "pedido": pedido, "preparado": prep, "lotes": lotes_l})
        if abs(prep - pedido) > 1e-9:
            dif.append(f"{l.product_code}: pedido {pedido:g}, preparado {prep:g}")
    from .picking import tasks_of
    abiertas = [t for t in tasks_of(order) if t.estado != "LISTO"]
    if abiertas:  # V187: el faltante se vuelve a picar: guía aparte
        dif = [d + f" (el faltante se vuelve a picar el {abiertas[-1].fecha:%d/%m/%Y}: guía aparte)" for d in dif]
    order.preguia = {"estado": "POR_VALIDAR", "items": items, "diferencias": dif,
                     **({"anteriores": anteriores, "n": len(anteriores) + 1} if anteriores else {}),
                     "fecha_guia": order.fecha_compromiso.isoformat() if order.fecha_compromiso else date.today().isoformat(),
                     "generada_ts": now().isoformat(timespec="minutes"), "cambios": []}
    alerts.emit("GUIA_POR_VALIDAR", f"Pre-guía de la OV {order.numero} por validar",
                f"{order.customer.nombre}. " + ("Diferencias con la OV: " + "; ".join(dif) + "." if dif else "Preparado igual a la OV."),
                "SalesOrder", order.id, prioridad="ALTA" if dif else None, dedup_key=f"PREGUIA:{order.id}", creado_por=user)
    return order.preguia


def validate(user, order, aprobar, observacion="", fecha_guia=None):
    _guarda(user)
    pg = dict(order.preguia or {})
    if pg.get("estado") not in ("POR_VALIDAR", "OBSERVADA"):
        raise BusinessError("La OV no tiene una pre-guía por validar.")
    if not aprobar and not (observacion or "").strip():
        raise BusinessError("Indique qué se observa de la pre-guía.")
    if pg.get("diferencias") and aprobar and not (observacion or "").strip():
        raise BusinessError("La pre-guía tiene diferencias con la OV: indique por qué se valida así.")
    if aprobar:  # V177: la guía espera la liquidación en SAP del lote anotado del sticker
        from .lote_por_liquidar import bloquea_guia
        if bloquea_guia(order):
            raise BusinessError(bloquea_guia(order))
    if fecha_guia:
        pg["fecha_guia"] = (fecha_guia if isinstance(fecha_guia, date) else date.fromisoformat(str(fecha_guia)[:10])).isoformat()
        _fechas_guia(pg, pg["fecha_guia"])
    if not pg.get("revision_inicio_ts"):
        pg.update({"revision_inicio_ts": now().isoformat(timespec="minutes"), "revision_inicio_por": user.nombre})
    pg.update({"estado": "VALIDADA" if aprobar else "OBSERVADA", "validado_por": user.nombre,
               "validado_ts": now().isoformat(timespec="minutes"), "observacion": (observacion or "").strip()})
    if aprobar:
        # V329: «al validar no debe mandarse automáticamente a SAP: debe salir para completar lo que falta (chofer, placa,
        # serie, comentario) y recién darle en Enviar a SAP». Queda POR_ENVIAR hasta que Distribución la envíe
        pg["sap"] = {"estado": "POR_ENVIAR" if param("guia_envio_sap_manual", True) else "PENDIENTE"}
    order.preguia = pg
    st = _stop(order)
    if st is not None and aprobar:
        st.fecha_guia = date.fromisoformat(pg["fecha_guia"])
    alerts.close_by_system(f"PREGUIA:{order.id}", "Pre-guía validada" if aprobar else "Pre-guía observada")
    audit(user, "PREGUIA_VALIDADA" if aprobar else "PREGUIA_OBSERVADA", "SalesOrder", order.numero,
          {"observacion": observacion, "fecha_guia": pg.get("fecha_guia")})
    if aprobar and pg["sap"]["estado"] == "PENDIENTE":
        try_push(order, user)
    return pg


def _fechas_guia(pg, fecha):
    """V346 (QA): al cambiar la fecha de la guía, también la Fecha Inicio Traslado y la FEX GR Fecha Entrega guardadas."""
    g = dict(pg.get("guia") or {})
    if g:
        g["fecha_traslado"] = g["fecha_entrega"] = fecha
        pg["guia"] = g


def enviar_sap(user, order, form=None):
    """V329: Distribución completa los datos de la guía (serie, transporte, placa, conductor, OC, comentario…) y recién
    entonces la envía a SAP. Se puede reintentar si SAP la rechazó."""
    from . import guia_datos as gd
    _guarda(user)
    pg = dict(order.preguia or {})
    sap = dict(pg.get("sap") or {})
    if pg.get("estado") != "VALIDADA":
        raise BusinessError("Primero valide la pre-guía.")
    if sap.get("docentry"):
        raise BusinessError(f"La guía ya está en SAP (N.° {sap.get('docnum') or sap.get('docentry')}).")
    # V346 (QA): nunca dos guías en SAP por un doble clic o un reintento: se marca ENVIANDO y se guarda ANTES de llamar
    # a SAP; otro envío mientras tanto se rechaza. Y lo que SAP responde se guarda enseguida (no se pierde el número)
    from datetime import datetime as _dt, timedelta as _td
    if sap.get("estado") == "ENVIANDO":
        try:
            reciente = now() - _dt.fromisoformat(sap.get("enviando_ts") or "") < _td(minutes=5)
        except ValueError:
            reciente = False
        if reciente:
            raise BusinessError("Esta guía se está enviando a SAP en este momento: espere un minuto y recargue la página.")
    if form is not None:
        pg = gd.guardar(pg, form)
    sap.update({"estado": "ENVIANDO", "enviando_ts": now().isoformat(timespec="seconds"), "enviado_por": user.nombre,
                "enviado_ts": now().isoformat(timespec="minutes")})
    pg["sap"] = sap
    order.preguia = pg
    audit(user, "GUIA_ENVIAR_SAP", "SalesOrder", order.numero, {"guia": pg.get("guia") or {}})
    db().commit()
    r = try_push(order, user)
    if r.get("estado") != "ENVIADA":  # lo completado queda guardado (sin rollback) para corregir y reenviar
        r = dict(r)
        pg = dict(order.preguia or {})
        sap2 = dict(pg.get("sap") or {})
        sap2["estado"] = "POR_ENVIAR"  # no se reintenta sola: la reenvía Distribución tras corregir
        pg["sap"] = sap2
        order.preguia = pg
    db().commit()  # V346: el número de SAP (o el rechazo) queda guardado de inmediato
    return r


def corregir_sap(user, order, form=None):
    """V341: corrige en SAP los campos de la guía ya creada (p. ej. la que SUNAT devolvió porque llegó sin motivo,
    fechas o transportista). Después se reenvía a SUNAT desde SAP con el MISMO número."""
    from . import guia_datos as gd, sap_sl
    _guarda(user)
    pg = dict(order.preguia or {})
    sap = dict(pg.get("sap") or {})
    if not sap.get("docentry"):
        raise BusinessError("La guía aún no está en SAP: use «Enviar a SAP».")
    g0 = dict(pg.get("guia") or {})
    if form is not None:
        pg = gd.guardar(pg, form)
    cambio = sap_sl.patch_delivery_fields(order, pg, sap["docentry"])
    sap.update({"corregido_ts": now().isoformat(timespec="minutes"), "corregido_por": user.nombre,
                "campos": {k: v for k, v in cambio.items() if str(k).startswith("U_")}})
    pg["sap"] = sap
    order.preguia = pg
    audit(user, "GUIA_CORREGIDA_SAP", "SalesOrder", order.numero, {"antes": g0, "despues": pg.get("guia"), "sap": cambio})
    return cambio


def guardar_datos_guia(user, order, form):
    """V329: guarda lo completado de la guía sin enviarla."""
    from . import guia_datos as gd
    _guarda(user)
    pg = dict(order.preguia or {})
    order.preguia = gd.guardar(pg, form)  # V341: también si ya está en SAP (para corregirla después)
    return order.preguia


def try_push(order, user=None, sl=None):
    """Registra la guía en SAP (entrega basada en la OV) si la escritura está habilitada; si no, queda pendiente."""
    from . import sap_sl
    pg = dict(order.preguia or {})
    sap = dict(pg.get("sap") or {})
    from .lote_por_liquidar import bloquea_guia
    if not sap.get("docentry") and bloquea_guia(order):  # V177
        sap.update({"estado": "PENDIENTE", "error": bloquea_guia(order)[:250]})
        pg["sap"] = sap
        order.preguia = pg
        return sap
    try:
        if sap.get("docentry"):
            if sap.get("fecha_pendiente"):
                # V346 (QA): la fecha del documento se queda (hoy de su creación: tipo de cambio); el cambio de fecha va a
                # «Fecha Inicio Traslado» y «FEX GR Fecha Entrega»
                sap_sl.patch_delivery_fields(order, pg, sap["docentry"], sl)
                sap.pop("fecha_pendiente", None)
                sap["estado"] = "ENVIADA"
        else:
            r = sap_sl.push_delivery(order, pg, sl)
            sap.update({"estado": "ENVIADA", "docnum": str(r.get("DocNum") or ""), "docentry": r.get("DocEntry"),
                        "serie": r.get("_serie") or "", "folio": r.get("_folio") or "",
                        "campos": r.get("_campos") or {}, "metas": r.get("_metas") or {},
                        "verif": r.get("_verif") or {}})  # V414: lo que SAP guardó al leerla de vuelta
            if r.get("_serie") in ("0001", "001") and r.get("_folio"):  # V219 (V387: serie 0001): correlativo de la guía interna
                from .guia_datos import confirmar_interna
                confirmar_interna(r["_folio"], user)
            sap["folio_txt"] = r.get("_folio_txt") or ""
            _to_file(order, sap["docnum"], user, sap["folio_txt"])
        sap["error"] = ""
    except BusinessError as e:
        msg = str(e)
        if "exchange rate" in msg.lower():  # V336: explicado en simple
            msg = (f"SAP no tiene cargado el tipo de cambio del {pg.get('fecha_guia') or 'día de la guía'}. Finanzas debe "
                   "registrarlo en SAP (tipos de cambio) o cambie la fecha de la guía a un día que ya lo tenga. "
                   f"(SAP: {msg[:120]})")
        sap.update({"estado": "PENDIENTE", "error": msg[:300]})
    pg["sap"] = sap
    order.preguia = pg
    st = _stop(order)
    if st is not None and sap.get("docnum"):
        if not st.guia_numero:
            st.guia_numero, st.guia_origen = sap["docnum"], "SAP"
        st.guia_sap_docentry = sap.get("docentry")
    return sap


def _to_file(order, numero, user, folio=""):
    """La guía registrada queda en el expediente del cliente (documentos de la OV)."""
    nombre = f"Guía de remisión {folio} (SAP N.° interno {numero})" if folio else f"Guía de remisión {numero} (SAP)"
    db().add(OrderAttachment(order_id=order.id, tipo="GUIA", nombre=nombre,
                             archivo="", observacion="Registrada en SAP desde la pre-guía validada.",
                             user_id=user.id if user else None))


def change_date(user, order, nueva, motivo):
    _guarda(user)
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del cambio de fecha (p. ej. el pedido sale mañana).")
    pg = dict(order.preguia or {})
    if not pg:
        raise BusinessError("La OV no tiene pre-guía ni guía.")
    nueva = nueva if isinstance(nueva, date) else date.fromisoformat(str(nueva)[:10])
    antes = pg.get("fecha_guia")
    if antes == nueva.isoformat():
        raise BusinessError("Es la misma fecha.")
    pg["fecha_guia"] = nueva.isoformat()
    _fechas_guia(pg, nueva.isoformat())  # V346: también Fecha Inicio Traslado y FEX GR Fecha Entrega
    pg["cambios"] = list(pg.get("cambios") or []) + [{"campo": "fecha", "de": antes, "a": nueva.isoformat(),
                                                      "motivo": motivo.strip(), "user": user.nombre, "origen": "MODULO",
                                                      "ts": now().isoformat(timespec="minutes")}]
    sap = dict(pg.get("sap") or {})
    if sap.get("docentry"):
        sap["fecha_pendiente"] = True
    pg["sap"] = sap
    order.preguia = pg
    st = _stop(order)
    if st is not None:
        st.fecha_guia = nueva
        st.guia_cambios = list(st.guia_cambios or []) + [pg["cambios"][-1]]
    audit(user, "GUIA_FECHA", "SalesOrder", order.numero, {"de": antes, "a": nueva.isoformat(), "motivo": motivo})
    if sap.get("docentry"):
        try_push(order, user)
    return pg


def apply_sap_date(order, guia, fecha):
    """Sincronización desde SAP: si la fecha de la guía cambió en SAP, se actualiza en el módulo (con rastro)."""
    pg = dict(order.preguia or {})
    sap = pg.get("sap") or {}
    if not pg or (sap.get("docnum") and guia not in (sap.get("docnum"),)) or not fecha:
        return False
    f = fecha.isoformat() if isinstance(fecha, date) else str(fecha)[:10]
    if pg.get("fecha_guia") == f:
        return False
    pg["cambios"] = list(pg.get("cambios") or []) + [{"campo": "fecha", "de": pg.get("fecha_guia"), "a": f, "motivo": "Cambio en SAP",
                                                      "user": "SAP", "origen": "SAP", "ts": now().isoformat(timespec="minutes")}]
    pg["fecha_guia"] = f
    order.preguia = pg
    st = _stop(order)
    if st is not None:
        st.fecha_guia = date.fromisoformat(f)
    return True


def pending_validation():
    return [o for o in db().execute(select(SalesOrder).where(SalesOrder.estado.in_(
        ("PREPARADA", "PROGRAMADA", "EN_PREPARACION")))).scalars() if (o.preguia or {}).get("estado") in ("POR_VALIDAR", "OBSERVADA")]


# ------------------------------------------------------------------ corte de rutas
def after_cutoff(fecha_despacho, ahora=None):
    """True si es para mañana y ya pasó la hora de corte de rutas (15:00 por defecto)."""
    corte = (param("hora_corte_rutas", "15:00") or "").strip()[:5]
    if not corte or fecha_despacho is None:
        return False
    ahora = ahora or datetime.now()
    return fecha_despacho == ahora.date() + timedelta(days=1) and f"{ahora:%H:%M}" > corte


def alert_after_cutoff(order, motivo, user=None, ahora=None):
    if not after_cutoff(order.fecha_compromiso, ahora):
        return False
    alerts.emit("RUTA_FUERA_CORTE", f"OV {order.numero} para mañana después del corte de rutas",
                f"{motivo} después de las {param('hora_corte_rutas', '15:00')}. {order.customer.nombre}, "
                f"{order.distrito or ''}. Confirme si se incluye en la ruta de mañana o se reprograma.",
                "SalesOrder", order.id, dedup_key=f"FUERA_CORTE:{order.id}", creado_por=user)
    return True


def check_route_planning(ahora=None):
    """Después de la hora de corte, si hay OV para mañana listas para despacho sin ruta, se avisa a Distribución
    (una vez por día): las rutas del día siguiente se planifican a más tardar a esa hora."""
    from .distribution import dispatchable_orders, orders_in_active_route
    ahora = ahora or datetime.now()
    corte = (param("hora_corte_rutas", "15:00") or "").strip()[:5]
    if not corte or f"{ahora:%H:%M}" <= corte:
        return 0
    manana = ahora.date() + timedelta(days=1)
    try:
        en_ruta = orders_in_active_route()
        sin = [o for o in dispatchable_orders(manana, require_prepared=False) if o.id not in en_ruta
               and o.fecha_compromiso == manana]
    except Exception:  # noqa: BLE001 - la verificación no debe detener las demás
        return 0
    if not sin:
        return 0
    alerts.emit("RUTA_FUERA_CORTE", f"Rutas de mañana sin planificar: {len(sin)} OV",
                f"Pasó la hora de corte ({corte}): " + ", ".join(o.numero for o in sin[:10]) + ". Planifique las rutas del "
                f"{manana:%d/%m/%Y}.", "Route", "", prioridad="ALTA", dedup_key=f"RUTAS_MANANA:{manana:%Y%m%d}")
    return 1


# ------------------------------------------------------------------ V18: revisión de la pre-guía como el precertificado
EDITABLES_EMITIDA = ("fecha", "cantidad", "presentacion")


def _ts():
    return now().isoformat(timespec="minutes")


def start_review(user, order):
    """Marca el inicio de la revisión (la primera vez que la abre el Coordinador o el Asistente de Distribución)."""
    pg = dict(order.preguia or {})
    if not pg or pg.get("estado") not in ("POR_VALIDAR", "OBSERVADA") or pg.get("revision_inicio_ts"):
        return pg
    if not has_perm(user, "distribucion.guia_modificar"):
        return pg
    pg.update({"revision_inicio_ts": _ts(), "revision_inicio_por": user.nombre})
    order.preguia = pg
    return pg


def _num(v, campo):
    try:
        x = float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        raise BusinessError(f"Cantidad inválida en {campo}.")
    if x < 0:
        raise BusinessError(f"La cantidad de {campo} no puede ser negativa.")
    return x


def _diferencias(items):
    return [f"{x['codigo']}: pedido {x['pedido']:g}, preparado {x['preparado']:g}" for x in items
            if abs((x.get("preparado") or 0) - (x.get("pedido") or 0)) > 1e-9]


def review(user, order, form):
    """Guarda lo revisado de la pre-guía (todos los campos editables, como el precertificado): fecha, punto de llegada,
    motivo, observaciones y, por producto, cantidad, presentación y cantidades por lote."""
    _guarda(user)
    pg = dict(order.preguia or {})
    if pg.get("estado") not in ("POR_VALIDAR", "OBSERVADA"):
        raise BusinessError("La pre-guía ya fue emitida: use el lápiz para cambiar la fecha, las cantidades o la presentación.")
    start_review(user, order)
    pg = dict(order.preguia or {})
    if form.get("fecha_guia"):
        try:
            pg["fecha_guia"] = date.fromisoformat(str(form.get("fecha_guia"))[:10]).isoformat()
        except ValueError:
            raise BusinessError("Fecha de la guía inválida.")
    for k in ("llegada", "motivo", "observaciones_guia"):
        if k in form:
            pg[k] = (form.get(k) or "").strip()[:300]
    from .guia_datos import guardar as _guardar_guia  # V219: serie, tipo de operación, transporte, conductor, OC…
    pg = _guardar_guia(pg, form)
    items = []
    quitados = []
    motivo_q = (form.get("motivo_quitar") or "").strip()
    for i, x in enumerate(pg.get("items") or []):
        x = dict(x)
        if form.get(f"quitar_{i}"):  # V56: quitar el ítem de la guía (con motivo y rastro)
            if not motivo_q:
                raise BusinessError("Indique el motivo para quitar ítems de la guía.")
            quitados.append(x)
            continue
        if f"cant_{i}" in form and str(form.get(f"cant_{i}")).strip() != "":
            x["preparado"] = _num(form.get(f"cant_{i}"), x["codigo"])
        if f"pres_{i}" in form:
            x["presentacion"] = (form.get(f"pres_{i}") or "").strip()[:60]
        lotes = []
        for j, lt in enumerate(x.get("lotes") or []):
            lt = dict(lt)
            if f"lote_{i}_{j}" in form and str(form.get(f"lote_{i}_{j}")).strip() != "":
                lt["cantidad"] = _num(form.get(f"lote_{i}_{j}"), f"{x['codigo']} lote {lt.get('lote')}")
            lotes.append(lt)
        if lotes and abs(sum(l["cantidad"] for l in lotes) - x["preparado"]) > 1e-6:
            raise BusinessError(f"{x['codigo']}: la suma de los lotes ({sum(l['cantidad'] for l in lotes):g}) no coincide "
                                f"con la cantidad ({x['preparado']:g}).")
        x["lotes"] = lotes
        items.append(x)
    if not items:
        raise BusinessError("La guía debe tener al menos un ítem; si no sale nada, observe la pre-guía.")
    for x in quitados:
        pg["cambios"] = list(pg.get("cambios") or []) + [{"ts": _ts(), "user": user.nombre, "campo": "ítem quitado",
                                                          "producto": x["codigo"], "de": x.get("preparado"), "a": 0,
                                                          "motivo": motivo_q, "origen": "revisión"}]
    pg["items"] = items
    pg["diferencias"] = _diferencias(items)
    pg["revisado_ts"], pg["revisado_por"] = _ts(), user.nombre
    order.preguia = pg
    audit(user, "PREGUIA_REVISADA", "SalesOrder", order.numero, {"fecha_guia": pg.get("fecha_guia")})
    return pg


def edit_emitted(user, order, campo, motivo, idx=None, valor=None):
    """Guía ya emitida: solo se cambian la fecha, las cantidades o la presentación (lápiz), con motivo y rastro de quién
    y qué cambió (para el indicador de cambios del Jefe de Logística y el Jefe de Operaciones)."""
    _guarda(user)
    pg = dict(order.preguia or {})
    if pg.get("estado") != "VALIDADA":
        raise BusinessError("La guía aún no está emitida: edítela en la revisión de la pre-guía.")
    if campo not in EDITABLES_EMITIDA:
        raise BusinessError("Después de emitida solo se cambian la fecha, las cantidades o la presentación.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del cambio.")
    if campo == "fecha":
        return change_date(user, order, valor, motivo)
    items = [dict(x) for x in pg.get("items") or []]
    if idx is None or not (0 <= int(idx) < len(items)):
        raise BusinessError("Producto no encontrado en la guía.")
    x = items[int(idx)]
    if campo == "cantidad":
        nuevo = _num(valor, x["codigo"])
        antes = x.get("preparado")
        if abs((antes or 0) - nuevo) < 1e-9:
            raise BusinessError("Es la misma cantidad.")
        x["preparado"] = nuevo
        if len(x.get("lotes") or []) == 1:
            x["lotes"] = [dict(x["lotes"][0], cantidad=nuevo)]
    else:
        nuevo = (valor or "").strip()[:60]
        antes = x.get("presentacion", "")
        if nuevo == antes:
            raise BusinessError("Es la misma presentación.")
        x["presentacion"] = nuevo
    items[int(idx)] = x
    pg["items"] = items
    cambio = {"campo": campo, "producto": x["codigo"], "de": antes, "a": nuevo, "motivo": motivo.strip(), "user": user.nombre,
              "origen": "MODULO", "ts": _ts()}
    pg["cambios"] = list(pg.get("cambios") or []) + [cambio]
    sap = dict(pg.get("sap") or {})
    if sap.get("docentry") and campo == "cantidad":
        # SAP no permite cambiar las cantidades de una entrega ya registrada: queda marcado para ajustarla en SAP
        sap["ajuste_pendiente"] = True
    pg["sap"] = sap
    order.preguia = pg
    st = _stop(order)
    if st is not None:
        st.guia_cambios = list(st.guia_cambios or []) + [cambio]
    audit(user, "GUIA_MODIFICADA", "SalesOrder", order.numero, cambio)
    return pg


def change_rate(desde=None, hasta=None):
    """Indicador del Jefe de Logística y el Jefe de Operaciones: guías emitidas, guías con cambios después de la emisión
    (tasa), cambios por campo y por persona."""
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=29)
    emitidas, con_cambio, por_campo, por_user = 0, 0, {}, {}
    for o in db().execute(select(SalesOrder).where(SalesOrder.fecha_compromiso >= desde - timedelta(days=30))).scalars():
        pg = o.preguia or {}
        if pg.get("estado") != "VALIDADA":
            continue
        ts = (pg.get("validado_ts") or "")[:10]
        if not ts or not (desde.isoformat() <= ts <= hasta.isoformat()):
            continue
        emitidas += 1
        cambios = [c for c in pg.get("cambios") or [] if c.get("origen") == "MODULO" and (c.get("ts") or "") >= (pg.get("validado_ts") or "")]
        if cambios:
            con_cambio += 1
        for c in cambios:
            por_campo[c.get("campo")] = por_campo.get(c.get("campo"), 0) + 1
            por_user[c.get("user")] = por_user.get(c.get("user"), 0) + 1
    return {"desde": desde, "hasta": hasta, "emitidas": emitidas, "con_cambio": con_cambio,
            "tasa": round(100 * con_cambio / emitidas, 1) if emitidas else None, "por_campo": por_campo,
            "por_user": sorted(por_user.items(), key=lambda x: -x[1])}


def durations(pg):
    """Minutos de la pre-guía: generada → inicio de revisión → emitida."""
    def dt(k):
        try:
            return datetime.fromisoformat(pg[k]) if pg.get(k) else None
        except ValueError:
            return None
    g, i, f = dt("generada_ts"), dt("revision_inicio_ts"), dt("validado_ts")
    m = lambda a, b: int((b - a).total_seconds() // 60) if a and b else None
    return {"espera": m(g, i), "revision": m(i, f), "total": m(g, f)}


# ------------------------------------------------------------------ V186: una pre-guía por cliente, fecha y almacén
def almacen_de(order):
    """Almacén de salida de la OV: el de su picking (1560 producto terminado, 1524 MP y granel)."""
    from .picking import tasks_of
    ts = tasks_of(order)
    return ts[0].warehouse_code if ts else ""


def grupos_pendientes():
    """V186: las pre-guías del cliente de esa fecha se revisan juntas (V423: cada OV con su propia guía), por almacén (1560 y 1524
    salen de puntos distintos). Cada grupo: cliente, fecha de despacho, almacén, sus OV con pre-guía por validar y las
    OV del mismo despacho que aún están en picking."""
    from .picking_cliente import tareas
    grupos = {}
    for o in pending_validation():
        k = (o.customer_id, o.fecha_compromiso, almacen_de(o))
        grupos.setdefault(k, {"customer": o.customer, "fecha": o.fecha_compromiso, "almacen": k[2], "ordenes": [],
                              "en_picking": []})["ordenes"].append(o)
    for k, gr in grupos.items():
        ids = {o.id for o in gr["ordenes"]}
        if k[0] and k[1] and k[2]:
            gr["en_picking"] = [t for t in tareas(*k) if t.order_id not in ids and t.estado != "LISTO"
                                and t.order.estado in ("EVALUADA", "EN_PREPARACION")]
        gr["ordenes"].sort(key=lambda o: o.numero)
        gr["clave"] = f"{k[0]}|{k[1].isoformat() if k[1] else ''}|{k[2]}"
        gr["diferencias"] = [f"OV {o.numero}: {d}" for o in gr["ordenes"] for d in (o.preguia or {}).get("diferencias") or []]
    return sorted(grupos.values(), key=lambda g: (g["fecha"] or date.max, g["customer"].nombre if g["customer"] else ""))


def validate_group(user, clave, aprobar, observacion="", fecha_guia=None):
    """V186: valida (u observa) de una vez la pre-guía del despacho del cliente: todas sus OV listas, con la misma fecha
    de guía y observación. Si aún hay OV del despacho en picking, se valida sin ellas solo indicando por qué."""
    gr = next((x for x in grupos_pendientes() if x["clave"] == clave), None)
    if gr is None:
        raise BusinessError("Ese despacho ya no tiene pre-guías por validar.")
    # V423: «una OV puede tener varias guías, pero 1 guía no puede tener varias OV juntas»: cada OV sale con su propia
    # guía, así que las OV del despacho que siguen en picking ya no obligan a escribir un motivo para validar las listas
    out = []
    for o in gr["ordenes"]:
        out.append((o, validate(user, o, aprobar, observacion, fecha_guia)))
    return out


def siguiente_por_enviar(o):
    """V424: la siguiente OV del mismo despacho (cliente, fecha y almacén) ya validada y aún sin guía en SAP."""
    alm = almacen_de(o)
    for x in db().execute(select(SalesOrder).where(SalesOrder.customer_id == o.customer_id,
                                                   SalesOrder.fecha_compromiso == o.fecha_compromiso,
                                                   SalesOrder.id != o.id).order_by(SalesOrder.numero)).scalars():
        pg = x.preguia or {}
        if pg.get("estado") == "VALIDADA" and not (pg.get("sap") or {}).get("docnum") and almacen_de(x) == alm \
                and (pg.get("sap") or {}).get("estado") != "ENVIANDO":
            try:  # revisión: no abrir una OV que aún no se puede enviar
                from .lote_por_liquidar import bloquea_guia
                if bloquea_guia(x):
                    continue
            except Exception:  # noqa: BLE001
                continue
            return x
    return None


def completar_con_registros(lotes_l, recs_l, prep, ya=None):
    """V409: «¿por qué hay productos en la pre-guía sin lote, FP ni FV?»: los lotes salían solo de las reservas; si una se
    liberó o no coincidía con lo picado (p. ej. el lote se escribió distinto), la línea quedaba con su cantidad pero sin
    lote. Lo que falte para cubrir lo preparado se completa con lo registrado en el picking (lote, FP y FV del registro)."""
    cubierto = sum(x.get("cantidad") or 0 for x in lotes_l)
    if prep - cubierto <= 1e-9 or not recs_l:
        return lotes_l
    en_lista = {(x["lote"] or "").upper() for x in lotes_l}  # (revisión: antes pisaba el parámetro «ya» y fallaba)
    extra = {}
    for rec in recs_l:
        if not rec.lote or (rec.lote or "").upper() in en_lista:
            continue
        k = (rec.lote, rec.fecha_produccion.isoformat() if rec.fecha_produccion else "",
             rec.fecha_venc.isoformat() if rec.fecha_venc else "")
        extra[k] = extra.get(k, 0.0) + (rec.cantidad or 0)
    # revisión: en la 2.ª guía de una OV (salida por partes) no se vuelve a poner lo que ya salió en las anteriores
    for lote_u, q_ya in (ya or {}).items():
        for k in list(extra):
            if (k[0] or "").upper() == lote_u and q_ya > 1e-9:
                quita = min(extra[k], q_ya)
                extra[k] -= quita
                q_ya -= quita
    extra = {k: v for k, v in extra.items() if v > 1e-9}
    falta = prep - cubierto
    out = list(lotes_l)
    for (lote, fp, fv), q in extra.items():
        if falta <= 1e-9:
            break
        x = min(q, falta)
        out.append({"lote": lote, "cantidad": round(x, 6), "fp": fp, "fv": fv, "por_liquidar": False, "del_picking": True})
        falta -= x
    return out


def completar_lotes_pendientes(orders):
    """V409: las pre-guías aún no validadas que ya tienen productos sin lote: se completan con lo registrado en el picking
    (misma regla que al generarlas). Devuelve cuántas OV cambiaron."""
    from ..models import PickingRecord
    n = 0
    for o in orders:
        pg = o.preguia or {}
        if pg.get("estado") not in ("POR_VALIDAR", "OBSERVADA") or not pg.get("items"):
            continue
        cambio, items = False, []
        for it in pg["items"]:
            it = dict(it)
            # V412: la marca «por liquidar» guardada en la pre-guía se quita si ese lote ya no está pendiente en el módulo
            # (ya se liquidó y se unió con el de SAP): la nota «la guía espera la liquidación» se va sola
            if any(x.get("por_liquidar") for x in it.get("lotes") or []):
                from ..models import StockLot
                from . import lotes as _lt
                pend = list(db().execute(select(StockLot).where(StockLot.product_code == it.get("codigo"),
                                                                StockLot.estado == "POR_LIQUIDAR")).scalars())
                nuevos_l = []
                for x in it.get("lotes") or []:
                    if x.get("por_liquidar") and not any(_lt.misma(z.lote, x.get("lote", "")) for z in pend):
                        x, cambio = dict(x, por_liquidar=False), True
                    nuevos_l.append(x)
                it["lotes"] = nuevos_l
            prep = it.get("preparado") or 0
            if prep - sum(x.get("cantidad") or 0 for x in it.get("lotes") or []) > 1e-9:
                lineas = [l.id for l in o.lines if l.activa and l.product_code == it.get("codigo")]
                recs = list(db().execute(select(PickingRecord).where(PickingRecord.line_id.in_(lineas or [0]))
                                         .order_by(PickingRecord.id)).scalars())
                ya = {}
                if pg.get("anteriores"):  # revisión: lo ya salido en las guías anteriores de la OV no se repite
                    _yp, ya_lote = _ya_guiado(pg["anteriores"])
                    ya = {lt.upper(): q for (c, lt), q in ya_lote.items() if c == it.get("codigo")}
                nuevos = completar_con_registros(list(it.get("lotes") or []), recs, prep, ya)
                if len(nuevos) != len(it.get("lotes") or []):
                    it["lotes"], cambio = nuevos, True
            items.append(it)
        if cambio:
            o.preguia = dict(pg, items=items)
            n += 1
    return n


def guias_de(o):
    """V406: «las que ya se guiaron deben decir ya guiadas, y con qué guía; algunas se guían en el mismo SAP»: los números
    de guía de la OV (la creada por el módulo y las de SAP leídas en la última actualización)."""
    from ..models import SapMovement
    from .sap_sl import docnum_de
    docs = []
    sap = ((o.preguia or {}).get("sap") or {})
    if sap.get("folio_txt") or sap.get("docnum"):
        docs.append(sap.get("folio_txt") or f"N.° {sap.get('docnum')}")
    n = docnum_de(o)
    if n:
        for (d,) in db().execute(select(SapMovement.documento).where(SapMovement.tipo == "GUIA",
                                                                     SapMovement.ov_numero == n).distinct()).all():
            if d and d not in docs:
                docs.append(d)
    return docs


def registro_picking(o):
    """V302: «debe estar registrado los pedidos pickados y validados por el líder operativo o asistente de almacén»:
    por cada picking de la OV, quién lo picó, cuándo terminó y quién lo validó (o si falta validar)."""
    from ..models import PickingRecord, PickingTask, User
    from .picking_validacion import ESTADOS
    out = []
    for t in db().execute(select(PickingTask).where(PickingTask.order_id == o.id).order_by(PickingTask.id)).scalars():
        uids = list(dict.fromkeys(uid for (uid,) in db().execute(select(PickingRecord.user_id)
                                                                  .where(PickingRecord.task_id == t.id)).all() if uid))
        uids = uids or [u for u in (t.asignados or []) if isinstance(u, int)]
        nombres = [u.nombre for u in (db().get(User, i) for i in uids) if u is not None]
        vf = t.validacion_final or {}
        est = vf.get("estado", "")
        # V406: el picking del faltante que aún no se pica no es «picó X · sin validar»: se dice que está por picar
        sin_registro = not db().execute(select(PickingRecord.id).where(PickingRecord.task_id == t.id).limit(1)).first()
        out.append({"almacen": t.warehouse_code, "picaron": nombres, "estado_picking": t.estado,
                    "por_picar": sin_registro and t.estado != "LISTO", "fecha": t.fecha,
                    "termino": t.fin_ts, "validacion": ESTADOS.get(est, est or "Sin validar"),
                    "validado_por": vf.get("validado_por") or (vf.get("user") if est == "COINCIDE" else ""),
                    "validado_ts": (vf.get("validado_ts") or (vf.get("ts") if est == "COINCIDE" else "") or "")[:16]
                    .replace("T", " "),
                    "ok": est in ("VALIDADO", "COINCIDE")})
    return out
