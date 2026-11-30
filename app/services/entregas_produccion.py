"""V84 (30-nov-2026): lo que Almacén va entregando a Producción según el plan, y si el traslado ya está en SAP.

1. **Aviso a Almacén.** Al cargar o cambiar el plan, Almacén recibe la alerta «Materiales para Producción» con qué
   entregar y en qué fecha (V72). Además, cada mañana se le recuerda lo que toca entregar ese día y aún no se entregó
   (tarea programada «entregas_produccion_hoy»).
2. **Registro de entregas.** Por cada material del plan, Almacén registra lo que entrega (cantidad, lote, línea y quién
   recibe), en una o varias entregas. La pantalla muestra lo requerido, lo entregado y lo pendiente.
3. **¿Está en SAP o solo en el módulo?** Cada entrega indica con qué documento se movió el material:
   - un **traslado del módulo** (el que Logística autoriza y Almacén despacha): se ve si está pendiente de enviar a
     SAP, enviado (con su número de documento) o con error;
   - un **traslado hecho en SAP**: se anota su número de documento;
   - **ninguno**: la entrega queda «solo en el módulo».
   «Verificar en SAP» consulta SAP (solo lectura, StockTransfers) y confirma que el documento existe y trae ese
   material y esa cantidad. El registro de la entrega no mueve stock por sí solo: el stock lo mueve el traslado.
"""
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import PlanMaterialDelivery, StockLot, Transfer
from . import alerts
from .core import BusinessError, audit, has_perm

TOLERANCIA = 1e-6


def _activas(desde=None, hasta=None, componente=None):
    q = select(PlanMaterialDelivery).order_by(PlanMaterialDelivery.entregar_el, PlanMaterialDelivery.id)
    if desde:
        q = q.where(PlanMaterialDelivery.entregar_el >= desde)
    if hasta:
        q = q.where(PlanMaterialDelivery.entregar_el <= hasta)
    if componente:
        q = q.where(PlanMaterialDelivery.componente == componente)
    return [e for e in db().execute(q).scalars() if not (e.anulado or {})]


def con_entregas(m):
    """Agrega a cada fila de «materiales» lo entregado, lo pendiente y sus entregas; y el total del periodo."""
    # la entrega es antes de producir: puede caer antes del «desde» del plan
    ents = _activas(min([m["desde"]] + [a["entregar_el"] for a in m["filas"]]), m["hasta"])
    por = {}
    for e in ents:
        por.setdefault((e.entregar_el, e.componente), []).append(e)
    usadas = set()
    for a in m["filas"]:
        lst = por.get((a["entregar_el"], a["componente"]), [])
        usadas.update(e.id for e in lst)
        a["entregas"] = [dict(e=e, estado=estado_sap(e)) for e in lst]
        a["entregado"] = round(sum(e.cantidad for e in lst), 3)
        a["pendiente"] = round(max(a["requerido"] - a["entregado"], 0), 3)
        a["estado_entrega"] = ("ENTREGADO" if a["entregado"] and a["pendiente"] <= TOLERANCIA
                               else "PARCIAL" if a["entregado"] else "PENDIENTE")
        a["lotes"] = lotes_de(a["componente"])
    # entregas registradas en el rango que ya no calzan con una fila del plan (el plan cambió)
    m["fuera_de_plan"] = [dict(e=e, estado=estado_sap(e)) for e in ents if e.id not in usadas]
    m["resumen"] = {"filas": len(m["filas"]),
                    "entregadas": sum(1 for a in m["filas"] if a["estado_entrega"] == "ENTREGADO"),
                    "parciales": sum(1 for a in m["filas"] if a["estado_entrega"] == "PARCIAL"),
                    "pendientes": sum(1 for a in m["filas"] if a["estado_entrega"] == "PENDIENTE"),
                    "solo_modulo": sum(1 for e in ents if estado_sap(e)["codigo"] == "SOLO_MODULO"),
                    "en_sap": sum(1 for e in ents if estado_sap(e)["codigo"] in ("EN_SAP", "VERIFICADO"))}
    return m


def lotes_de(componente):
    """Lotes con saldo del material (para elegir de cuál se entrega)."""
    return [l for l in db().execute(select(StockLot).where(StockLot.product_code == componente, StockLot.cantidad > 0)
                                    .order_by(StockLot.fecha_venc.is_(None), StockLot.fecha_venc, StockLot.id)).scalars()]


def traslados_de(componente):
    """Traslados del módulo de ese material (para vincular la entrega con el traslado que movió el stock)."""
    q = (select(Transfer).join(StockLot, Transfer.origen_lot_id == StockLot.id)
         .where(StockLot.product_code == componente, Transfer.estado.not_in(("RECHAZADO",)))
         .order_by(Transfer.id.desc()).limit(30))
    return list(db().execute(q).scalars())


def estado_sap(e):
    """{codigo, texto, docnum, clase}: dónde está registrado el traslado de esta entrega."""
    v = e.sap or {}
    if v.get("estado") == "VERIFICADO":
        return {"codigo": "VERIFICADO", "texto": f"Verificado en SAP (documento {v.get('docnum') or e.sap_docnum})",
                "docnum": v.get("docnum") or e.sap_docnum, "clase": "ok", "ts": v.get("ts")}
    if v.get("estado") in ("NO_ENCONTRADO", "DIFERENCIA", "ERROR"):
        return {"codigo": v["estado"], "texto": v.get("detalle") or v["estado"], "docnum": v.get("docnum") or e.sap_docnum,
                "clase": "err", "ts": v.get("ts")}
    t = e.transfer
    if t is not None:
        ts = t.sap or {}
        if ts.get("estado") == "ENVIADO":
            return {"codigo": "EN_SAP", "texto": f"Traslado #{t.id} del módulo, enviado a SAP (documento {ts.get('docnum') or '—'})",
                    "docnum": ts.get("docnum") or "", "clase": "ok"}
        if ts.get("estado") == "ERROR":
            return {"codigo": "ERROR", "texto": f"Traslado #{t.id} del módulo: SAP lo rechazó ({ts.get('error') or 'sin detalle'})",
                    "docnum": "", "clase": "err"}
        if ts.get("estado") == "PENDIENTE":
            return {"codigo": "PENDIENTE", "texto": f"Traslado #{t.id} del módulo, pendiente de enviar a SAP", "docnum": "",
                    "clase": "warn"}
        return {"codigo": "SOLO_MODULO", "texto": f"Traslado #{t.id} del módulo ({t.estado.lower().replace('_', ' ')}); "
                "aún no va a SAP (se envía al recibirlo)", "docnum": "", "clase": "warn"}
    if e.sap_docnum:
        return {"codigo": "SIN_VERIFICAR", "texto": f"Traslado hecho en SAP (documento {e.sap_docnum}), sin verificar",
                "docnum": e.sap_docnum, "clase": "warn"}
    return {"codigo": "SOLO_MODULO", "texto": "Solo en el módulo: no tiene traslado ni documento SAP", "docnum": "",
            "clase": "warn"}


def registrar(user, componente, cantidad, entregar_el, fecha_produccion=None, lot_id=None, linea="", recibe="",
              transfer_id=None, sap_docnum="", observacion=""):
    if not has_perm(user, "produccion.materiales_entregar"):
        raise BusinessError("Las entregas a Producción las registra Almacén.")
    componente = (componente or "").strip().upper()
    if not componente:
        raise BusinessError("Indique el material entregado.")
    try:
        cantidad = float(cantidad)
    except (TypeError, ValueError):
        raise BusinessError("Indique la cantidad entregada.")
    if cantidad <= 0:
        raise BusinessError("La cantidad entregada debe ser mayor que cero.")
    if not isinstance(entregar_el, date):
        raise BusinessError("Indique la fecha de entrega del plan.")
    lot = None
    if lot_id:
        lot = db().get(StockLot, int(lot_id))
        if lot is None or lot.product_code != componente:
            raise BusinessError("El lote elegido no es de ese material.")
    t = None
    if transfer_id:
        t = db().get(Transfer, int(transfer_id))
        if t is None or (t.lot and t.lot.product_code != componente):
            raise BusinessError("El traslado elegido no es de ese material.")
    sap_docnum = (sap_docnum or "").strip()
    if sap_docnum and not sap_docnum.isdigit():
        raise BusinessError("El número de documento SAP del traslado es solo números (DocNum).")
    e = PlanMaterialDelivery(entregar_el=entregar_el, fecha_produccion=fecha_produccion, componente=componente,
                             cantidad=round(cantidad, 6), lot_id=lot.id if lot else None, lote=lot.lote if lot else "",
                             almacen_origen=(lot.warehouse_code if lot else (t.lot.warehouse_code if t and t.lot else "")),
                             linea=(linea or "").strip(), recibe=(recibe or "").strip()[:120],
                             transfer_id=t.id if t else None, sap_docnum=sap_docnum, observacion=(observacion or "").strip(),
                             user_id=user.id if user else None)
    db().add(e)
    db().flush()
    audit(user, "ENTREGA_PRODUCCION", "PlanMaterialDelivery", e.id,
          {"componente": componente, "cantidad": e.cantidad, "lote": e.lote, "traslado": e.transfer_id, "sap": sap_docnum})
    return e


def vincular(user, e, transfer_id=None, sap_docnum=""):
    """Anotar después con qué traslado se movió (del módulo o el número de documento SAP)."""
    if not has_perm(user, "produccion.materiales_entregar"):
        raise BusinessError("Las entregas a Producción las registra Almacén.")
    if e.anulado:
        raise BusinessError("La entrega está anulada.")
    if transfer_id:
        t = db().get(Transfer, int(transfer_id))
        if t is None or (t.lot and t.lot.product_code != e.componente):
            raise BusinessError("El traslado elegido no es de ese material.")
        e.transfer_id = t.id
    sap_docnum = (sap_docnum or "").strip()
    if sap_docnum:
        if not sap_docnum.isdigit():
            raise BusinessError("El número de documento SAP del traslado es solo números (DocNum).")
        e.sap_docnum = sap_docnum
    if not transfer_id and not sap_docnum:
        raise BusinessError("Elija el traslado del módulo o escriba el número de documento SAP.")
    e.sap = {}
    audit(user, "ENTREGA_PRODUCCION_VINCULADA", "PlanMaterialDelivery", e.id, {"traslado": e.transfer_id, "sap": e.sap_docnum})


def anular(user, e, motivo):
    if not has_perm(user, "produccion.materiales_entregar"):
        raise BusinessError("Las entregas a Producción las registra Almacén.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo de la anulación.")
    if e.anulado:
        raise BusinessError("La entrega ya está anulada.")
    e.anulado = {"user": user.id if user else None, "ts": datetime.now().isoformat(timespec="seconds"), "motivo": motivo.strip()}
    audit(user, "ENTREGA_PRODUCCION_ANULADA", "PlanMaterialDelivery", e.id, {"motivo": motivo.strip()})


def _documento(e, sl):
    """Busca en SAP el traslado de la entrega: por DocEntry del traslado del módulo o por el DocNum anotado."""
    t = e.transfer
    entry = (t.sap or {}).get("docentry") if t is not None else None
    if entry:
        try:
            return sl._req("GET", f"StockTransfers({int(entry)})")
        except BusinessError as ex:
            if "404" in str(ex) or "not found" in str(ex).lower() or "no matching" in str(ex).lower():
                return None
            raise
    docnum = e.sap_docnum or ((t.sap or {}).get("docnum") if t is not None else "")
    if not docnum:
        return "SIN_DOCUMENTO"
    filas = sl.get_all("StockTransfers", {"$filter": f"DocNum eq {int(docnum)}"})
    return filas[0] if filas else None


def verificar(user, e, sl=None):
    """Consulta SAP (solo lectura) y deja el resultado en la entrega. Devuelve el código del estado."""
    from .sap_sl import ServiceLayer, configured
    if not has_perm(user, "produccion.materiales_entregar") and not has_perm(user, "produccion.materiales_plan"):
        raise BusinessError("Su perfil no puede verificar las entregas.")
    if e.anulado:
        raise BusinessError("La entrega está anulada.")
    if sl is None and not configured():
        raise BusinessError("La conexión con SAP no está configurada en el servidor: no se puede verificar.")
    propio = sl is None
    if propio:
        sl = ServiceLayer()
        sl.login()
    try:
        try:
            doc = _documento(e, sl)
        except BusinessError as ex:
            e.sap = {"estado": "ERROR", "detalle": f"No se pudo consultar SAP: {str(ex)[:200]}",
                     "user": user.id if user else None, "ts": datetime.now().isoformat(timespec="seconds")}
            return "ERROR"
    finally:
        if propio:
            sl.logout()
    ahora = datetime.now().isoformat(timespec="seconds")
    if doc == "SIN_DOCUMENTO":
        raise BusinessError("La entrega no tiene traslado enviado a SAP ni número de documento SAP: está solo en el módulo.")
    if doc is None:
        e.sap = {"estado": "NO_ENCONTRADO", "docnum": e.sap_docnum, "user": user.id if user else None, "ts": ahora,
                 "detalle": f"SAP no tiene el traslado {e.sap_docnum or ''}".strip() + ": revise el número o regístrelo en SAP."}
        return "NO_ENCONTRADO"
    lineas = [x for x in (doc.get("StockTransferLines") or []) if str(x.get("ItemCode") or "").upper() == e.componente]
    cant = sum(float(x.get("Quantity") or 0) for x in lineas)
    base = {"docentry": doc.get("DocEntry"), "docnum": str(doc.get("DocNum") or e.sap_docnum), "fecha": doc.get("DocDate"),
            "desde": doc.get("FromWarehouse"), "hacia": doc.get("ToWarehouse"), "cantidad_sap": round(cant, 6),
            "user": user.id if user else None, "ts": ahora}
    if not lineas:
        e.sap = dict(base, estado="DIFERENCIA", detalle=f"El documento SAP {base['docnum']} existe pero no trae {e.componente}.")
        return "DIFERENCIA"
    if abs(cant - e.cantidad) > max(0.001, e.cantidad * 0.001) and e.transfer_id is None:
        e.sap = dict(base, estado="DIFERENCIA", detalle=f"El documento SAP {base['docnum']} trae {cant:g} de {e.componente} "
                     f"y la entrega registra {e.cantidad:g}.")
        return "DIFERENCIA"
    e.sap = dict(base, estado="VERIFICADO")
    audit(user, "ENTREGA_PRODUCCION_VERIFICADA_SAP", "PlanMaterialDelivery", e.id, {"docnum": base["docnum"]})
    return "VERIFICADO"


def verificar_todas(user, desde=None, hasta=None, sl=None):
    """Verifica en SAP las entregas del rango que tienen documento y aún no están verificadas."""
    from .sap_sl import ServiceLayer, configured
    pend = [e for e in _activas(desde, hasta) if (e.sap or {}).get("estado") != "VERIFICADO"
            and (e.sap_docnum or (e.transfer is not None and ((e.transfer.sap or {}).get("docentry")
                                                             or (e.transfer.sap or {}).get("docnum"))))]
    if not pend:
        return {"revisadas": 0, "verificadas": 0, "con_problema": 0}
    if sl is None and not configured():
        raise BusinessError("La conexión con SAP no está configurada en el servidor: no se puede verificar.")
    propio = sl is None
    if propio:
        sl = ServiceLayer()
        sl.login()
    try:
        res = [verificar(user, e, sl) for e in pend]
    finally:
        if propio:
            sl.logout()
    return {"revisadas": len(res), "verificadas": res.count("VERIFICADO"), "con_problema": len(res) - res.count("VERIFICADO")}


def recordar_hoy(hoy=None):
    """Tarea programada: lo que Almacén debe entregar hoy a Producción y aún no entregó (una alerta por día)."""
    from . import plan_produccion_v72 as pv
    from datetime import timedelta
    from .core import param
    hoy = hoy or date.today()
    ant = int(param("plan_almacen_anticipacion_dias", 1) or 0)
    m = con_entregas(pv.materiales(hoy, hoy + timedelta(days=ant)))
    falta = [a for a in m["filas"] if a["entregar_el"] == hoy and a["pendiente"] > TOLERANCIA]
    if not falta:
        return 0
    alerts.emit("PLAN_MATERIALES_ALMACEN", f"Hoy: entregar {len(falta)} material(es) a Producción",
                "Pendiente de entregar hoy según el plan: "
                + ", ".join(f"{a['componente']} {a['pendiente']:g} (producir el {a['fecha_produccion']:%d/%m})" for a in falta[:8])
                + ("…" if len(falta) > 8 else "") + ". Registre cada entrega en «Materiales para Producción».",
                "ProductionPlan", f"{hoy}", dedup_key=f"PLAN_MAT_HOY:{hoy}")
    return len(falta)
