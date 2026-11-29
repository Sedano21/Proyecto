"""Conteos físicos periódicos y registro de diferencias (IF §6.3, §6.4).
Cálculo como en 'Inven. bobinas 1524.xlsx': Físico = Peso × Conteo (si se usa peso unitario);
Faltante = MAX(SAP − Físico, 0); Sobrante = MAX(Físico − SAP, 0)."""
from sqlalchemy import select

from ..db import db
from ..models import PhysicalCount, PhysicalCountLine, StockLot, now
from . import alerts
from .core import BusinessError, audit, check_warehouse_scope, has_perm


def open_count(user, warehouse_code, product_prefix="", observacion="", base=None, codigos=None, por_producto=False,
               tipos=None):
    """base: conteo anterior cuya lista de productos se repite; codigos: lista de productos preexistente (ronda UX).
    por_producto (V17): se abre vacío y se van agregando los productos a medida que se cuentan (add_products)."""
    if not has_perm(user, "stock.conteo"):
        raise BusinessError("Su rol no registra conteos.")
    if base is not None:
        warehouse_code = warehouse_code or base.warehouse_code
        codigos = sorted({l.product_code for l in base.lines})
        observacion = observacion or f"Sobre la lista del conteo #{base.id}"
    check_warehouse_scope(user, warehouse_code)
    c = PhysicalCount(warehouse_code=warehouse_code, user_id=user.id, observacion=observacion)
    q = select(StockLot).where(StockLot.warehouse_code == warehouse_code, StockLot.cantidad > 0)
    if product_prefix:
        q = q.where(StockLot.product_code.like(f"{product_prefix}%"))
    if codigos:
        q = q.where(StockLot.product_code.in_([x.strip().upper() for x in codigos if x.strip()]))
    if tipos:  # V81: por tipo de artículo (PT, MP, GR, MQ…)
        from ..models import Product
        q = q.join(Product, Product.code == StockLot.product_code).where(Product.tipo.in_([t.upper() for t in tipos]))
    if not por_producto:
        for lot in db().execute(q.order_by(StockLot.product_code, StockLot.lote)).scalars():
            c.lines.append(PhysicalCountLine(lot_id=lot.id, product_code=lot.product_code, lote=lot.lote, sap=lot.cantidad))
        faltan = [x.strip().upper() for x in (codigos or []) if x.strip()
                  and x.strip().upper() not in {l.product_code for l in c.lines}]
        if faltan:  # V81: los elegidos sin stock en el almacén también se cuentan (se registra lo hallado)
            db().add(c)
            db().flush()
            add_products(c, user, faltan)
        if not c.lines:
            raise BusinessError("No hay stock registrado para contar con ese filtro.")
    db().add(c)
    db().flush()
    audit(user, "CONTEO_ABIERTO", "PhysicalCount", c.id, {"almacen": warehouse_code, "lineas": len(c.lines)})
    return c


def add_products(c, user, codigos, lote_nuevo=None):
    """V17: agrega al conteo abierto los lotes del producto (o productos) a medida que se cuentan. Si el producto no
    tiene stock registrado en el almacén, se agrega una línea sin lote del sistema (SAP 0) para registrar lo hallado."""
    if c.estado != "ABIERTO":
        raise BusinessError("El conteo ya no está abierto.")
    if not has_perm(user, "stock.conteo"):
        raise BusinessError("Su rol no registra conteos.")
    from ..models import Product
    ya = {(l.product_code, l.lote) for l in c.lines}
    n = 0
    for code in [x.strip().upper() for x in (codigos or []) if x and x.strip()]:
        if db().get(Product, code) is None:
            raise BusinessError(f"El producto {code} no existe en el maestro de artículos.")
        lots = list(db().execute(select(StockLot).where(StockLot.warehouse_code == c.warehouse_code,
                                                        StockLot.product_code == code, StockLot.cantidad > 0)
                                 .order_by(StockLot.lote)).scalars())
        for lot in lots:
            if (code, lot.lote) not in ya:
                c.lines.append(PhysicalCountLine(lot_id=lot.id, product_code=code, lote=lot.lote, sap=lot.cantidad))
                ya.add((code, lot.lote))
                n += 1
        if not lots and (code, lote_nuevo or "SIN LOTE") not in ya:
            c.lines.append(PhysicalCountLine(lot_id=None, product_code=code, lote=(lote_nuevo or "SIN LOTE")[:40], sap=0))
            ya.add((code, lote_nuevo or "SIN LOTE"))
            n += 1
    db().flush()
    return n


def compute_line(line):
    conteo = line.recuento if line.recuento is not None else line.conteo  # el recuento reemplaza al primer conteo
    if conteo is None:
        line.fisico = None
        line.faltante = line.sobrante = 0
        return
    line.fisico = conteo * line.peso_unitario if line.peso_unitario else conteo
    line.faltante = max(line.sap - line.fisico, 0)
    line.sobrante = max(line.fisico - line.sap, 0)


def save_lines(c, user, valores):
    """valores: {line_id: {conteo, peso_unitario, comentario}}"""
    if c.estado != "ABIERTO":
        raise BusinessError("El conteo está cerrado.")
    for line in c.lines:
        v = valores.get(str(line.id))
        if not v:
            continue
        line.conteo = float(v["conteo"]) if v.get("conteo") not in (None, "") else None
        line.peso_unitario = float(v["peso_unitario"]) if v.get("peso_unitario") not in (None, "") else None
        line.comentario = v.get("comentario", line.comentario) or ""
        if "recuento" in v:
            line.recuento = float(v["recuento"]) if v.get("recuento") not in (None, "") else None
        compute_line(line)


def needs_recount(line):
    """A06: la diferencia supera la tolerancia (1 % o 5 kg, configurables) y aún no se recontó."""
    if line.recuento is not None or line.fisico is None:
        return False
    from .core import param
    from ..models import Product
    dif = abs(line.fisico - line.sap)
    if dif <= 1e-9:
        return False
    pct = float(param("conteo_tolerancia_pct", 1) or 0)
    kg_tol = float(param("conteo_tolerancia_kg", 5) or 0)
    p = db().get(Product, line.product_code)
    kg_u = (p.peso_kg or (1.0 if (p.um or "").upper().startswith("K") else 0)) if p else 0
    supera_pct = line.sap > 0 and dif / line.sap * 100 > pct
    supera_kg = kg_u > 0 and dif * kg_u > kg_tol
    return supera_pct or supera_kg or line.sap <= 0


def close_count(c, user):
    """V17: quien cuenta termina el conteo y lo envía a validar al Jefe de Logística. Hasta que lo valide, no se
    actualiza el sistema (cantidad verificada, reservas) ni se envía nada a SAP."""
    if c.estado != "ABIERTO":
        raise BusinessError("El conteo ya fue enviado o cerrado.")
    if not c.lines:
        raise BusinessError("Agregue al menos un producto al conteo.")
    sin = [l for l in c.lines if l.conteo is None]
    if sin:
        raise BusinessError(f"Hay {len(sin)} líneas sin conteo.")
    recontar = [l for l in c.lines if needs_recount(l)]
    if recontar:
        raise BusinessError("Recuente antes de cerrar (diferencia mayor a la tolerancia): "
                            + ", ".join(f"{l.product_code} lote {l.lote}" for l in recontar[:10]) + ".")
    c.estado = "POR_VALIDAR"
    difs = [l for l in c.lines if l.faltante or l.sobrante]
    alerts.emit("CONTEO_POR_VALIDAR", f"Conteo #{c.id} ({c.warehouse_code}) por validar: {len(difs)} diferencia(s)",
                "; ".join(f"{l.product_code} lote {l.lote}: SAP {l.sap:g} / físico {l.fisico:g}" for l in difs[:20])
                or "Sin diferencias.", "PhysicalCount", c.id, dedup_key=f"CONTEO_VALIDAR:{c.id}", creado_por=user)
    audit(user, "CONTEO_ENVIADO_A_VALIDAR", "PhysicalCount", c.id, {"diferencias": len(difs)})
    return difs


def can_validate(user):
    """V17: valida el conteo el Jefe de Logística (permiso propio de su perfil; no se hereda por perfiles equivalentes)."""
    from sqlalchemy import select as _sel
    from ..models import RolePermission
    from .core import roles_of
    return user is not None and db().execute(_sel(RolePermission.id).where(
        RolePermission.perm_code == "conteo.validar",
        RolePermission.role_code.in_(sorted(roles_of(user, equivalentes=False))))).first() is not None


def validate_count(c, user, aprobar=True, comentario=""):
    """V17: el Jefe de Logística valida el conteo (entonces se actualiza el sistema) o lo devuelve para recontar."""
    if not can_validate(user):
        raise BusinessError("El conteo lo valida el Jefe de Logística.")
    if c.estado != "POR_VALIDAR":
        raise BusinessError("El conteo no está pendiente de validación.")
    if not aprobar:
        if not (comentario or "").strip():
            raise BusinessError("Indique qué debe revisarse.")
        c.estado = "ABIERTO"
        c.validacion = {"estado": "DEVUELTO", "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                        "comentario": comentario.strip()}
        alerts.close_by_system(f"CONTEO_VALIDAR:{c.id}", f"Devuelto por {user.nombre}: {comentario.strip()}")
        audit(user, "CONTEO_DEVUELTO", "PhysicalCount", c.id, {"comentario": comentario})
        return []
    c.validacion = {"estado": "VALIDADO", "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                    "comentario": (comentario or "").strip()}
    alerts.close_by_system(f"CONTEO_VALIDAR:{c.id}", f"Validado por {user.nombre}")
    return _apply_count(c, user)


def _apply_count(c, user):
    difs = []
    for line in c.lines:
        lot = db().get(StockLot, line.lot_id) if line.lot_id else None
        if lot is None:
            if line.sobrante:  # V17: producto hallado sin stock en el sistema
                difs.append(line)
            continue
        lot.verificado = True
        lot.fecha_verificacion = now()
        # La cantidad física verificada limita lo reservable si es menor a SAP (no se modifica el dato SAP).
        lot.cantidad_verificada = line.fisico
        if line.faltante or line.sobrante:
            difs.append(line)
    c.estado = "CERRADO"
    if difs:
        alerts.emit("INVENTARIO_DIFERENCIA", f"Conteo #{c.id} ({c.warehouse_code}): {len(difs)} diferencia(s)",
                    "; ".join(f"{l.product_code} lote {l.lote}: SAP {l.sap:g} / físico {l.fisico:g}" for l in difs[:20]),
                    "PhysicalCount", c.id, creado_por=user)
        # reservas por encima de lo físico: reevaluar OV afectadas
        from .stock import evaluate_order, free_qty, reserved_qty, ORDEN_ESTADOS_CERRADOS, _release
        for l in difs:
            lot = db().get(StockLot, l.lot_id) if l.lot_id else None
            if lot is None:
                continue
            exceso = reserved_qty(lot) - min(lot.cantidad, lot.cantidad_verificada or 0)
            afectadas = set()
            for res in sorted([r for r in lot.reservations if r.estado == "ACTIVA"], key=lambda r: r.id, reverse=True):
                if exceso <= 1e-9:
                    break
                afectadas.add(res.line.order)
                if res.cantidad <= exceso + 1e-9:
                    exceso -= res.cantidad
                    _release(res, f"Conteo #{c.id}: físico menor a lo reservado")
                else:
                    res.cantidad -= exceso
                    exceso = 0
            for o in afectadas:
                alerts.emit("RESERVA_AFECTADA", f"Reserva ajustada en OV {o.numero} por conteo #{c.id}",
                            f"Lote {lot.lote}: físico {l.fisico:g}.", "SalesOrder", o.id, creado_por=user)
                if o.estado not in ORDEN_ESTADOS_CERRADOS:
                    evaluate_order(o, user, "REEVALUACION")
    audit(user, "CONTEO_CERRADO", "PhysicalCount", c.id, {"diferencias": len(difs)})
    return difs


def check_cycle_counts(hoy=None):
    """A06: conteo cíclico quincenal. Avisa por almacén habilitado cuando pasaron N días desde el último conteo cerrado."""
    from datetime import date
    from sqlalchemy import func
    from .core import param
    from ..models import Warehouse
    hoy = hoy or date.today()
    dias = int(param("conteo_ciclico_dias", 15) or 0)
    if not dias:
        return 0
    n = 0
    for w in db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True))).scalars():
        ult = db().execute(select(func.max(PhysicalCount.fecha)).where(PhysicalCount.warehouse_code == w.code,
                                                                       PhysicalCount.estado == "CERRADO")).scalar()
        if ult is None or (hoy - ult).days >= dias:
            alerts.emit("CONTEO_CICLICO", f"Toca el conteo cíclico de {w.code}",
                        f"Último conteo cerrado: {ult:%d/%m/%Y}." if ult else "Aún no hay conteos cerrados en este almacén.",
                        "Warehouse", w.code,
                        dedup_key=f"CONTEO_CICLICO:{w.code}:{hoy.toordinal() // dias}")  # una vez por periodo
            n += 1
    return n


# ------------------------------------------------------------------ V81: ajuste de inventario
def ajuste(user, warehouse_code, product_code, cantidad_fisica, motivo, lot_id=None, lote_nuevo="", comentario=""):
    """Ajuste puntual: se registra como un conteo de una sola línea (tipo AJUSTE) con su motivo y queda POR VALIDAR por
    el Jefe de Logística, como cualquier conteo. Así el ajuste tiene la misma trazabilidad: quién, cuándo, por qué, el
    dato del sistema antes y lo físico, y quién lo validó."""
    from ..models import Product
    if not has_perm(user, "stock.conteo"):
        raise BusinessError("Su rol no registra ajustes de inventario.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del ajuste.")
    p = db().get(Product, (product_code or "").strip().upper())
    if p is None:
        raise BusinessError("Elija el producto del maestro de artículos.")
    try:
        fis = float(str(cantidad_fisica).replace(",", "."))
    except (TypeError, ValueError):
        raise BusinessError("Indique la cantidad física.") from None
    if fis < 0:
        raise BusinessError("La cantidad física no puede ser negativa.")
    check_warehouse_scope(user, warehouse_code)
    lot = db().get(StockLot, int(lot_id)) if lot_id else None
    if lot is not None and (lot.product_code != p.code or lot.warehouse_code != warehouse_code):
        raise BusinessError("El lote no corresponde al producto y almacén elegidos.")
    if lot is None and not (lote_nuevo or "").strip():
        raise BusinessError("Elija el lote o escriba el lote hallado.")
    c = PhysicalCount(warehouse_code=warehouse_code, user_id=user.id, tipo="AJUSTE", motivo=motivo.strip(),
                      observacion=f"Ajuste de inventario: {motivo.strip()}")
    line = PhysicalCountLine(lot_id=lot.id if lot else None, product_code=p.code,
                             lote=(lot.lote if lot else lote_nuevo.strip().upper())[:60], sap=lot.cantidad if lot else 0,
                             conteo=fis, comentario=(comentario or motivo).strip()[:250])
    line.recuento = fis  # el ajuste ya es el dato confirmado: no pide recuento
    compute_line(line)
    c.lines.append(line)
    db().add(c)
    db().flush()
    audit(user, "AJUSTE_INVENTARIO", "PhysicalCount", c.id, {"almacen": warehouse_code, "producto": p.code,
                                                              "lote": line.lote, "sistema": line.sap, "fisico": fis,
                                                              "motivo": c.motivo})
    close_count(c, user)
    return c
