"""Cadena de suministro (ronda UX del 24-oct-2026).

- Aviso automático a Comercial 48 h y 24 h antes de la fecha comprometida cuando la OV corre riesgo de no completarse
  (stock incompleto o compromiso NO CUMPLE).
- El Jefe de Logística avisa, el mismo día o al día siguiente de creada la OV, que no llegará a tiempo (motivo obligatorio).
- Proyección de demanda cargada por Comercial y consultada por Logística frente al stock libre.
- Stock sin rotación: aviso mensual a Comercial, Almacén y Gerencia con los productos sin salidas en el periodo configurado.
- Movimientos punto a punto para el montacarguista: cualquier área los solicita; se ejecutan con foto de inicio y foto de
  validación al terminar.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from ..db import db
from ..models import Alert, DemandForecast, MoveRequest, Product, SalesHistory, SalesOrder, StockLot, now
from . import alerts
from .core import BusinessError, audit, has_perm, param


def _avisado(key):
    """Cada aviso se da una sola vez (aunque ya lo hayan cerrado): las verificaciones corren cada minuto."""
    return db().execute(select(Alert.id).where(Alert.dedup_key == key)).first() is not None


# ------------------------------------------------------------------ OV en riesgo y aviso de atraso
def check_order_risk(ahora=None):
    """OV abiertas con fecha comprometida dentro de 48 h / 24 h (configurable) y riesgo de no completarse."""
    from .stock import ORDEN_ESTADOS_CERRADOS
    ahora = ahora or datetime.now()
    horas = sorted({int(h) for h in (param("horas_aviso_riesgo_ov", [48, 24]) or []) if h}, reverse=True)
    if not horas:
        return 0
    limite = (ahora + timedelta(hours=max(horas))).date()
    n = 0
    q = select(SalesOrder).where(SalesOrder.fecha_compromiso >= ahora.date(), SalesOrder.fecha_compromiso <= limite,
                                 SalesOrder.estado.notin_(ORDEN_ESTADOS_CERRADOS + ("PREPARADA", "EN_RUTA", "BORRADOR")))
    for o in db().execute(q).scalars():
        compromiso = (o.compromiso or {}).get("estado") if isinstance(o.compromiso, dict) else None
        riesgo = []
        if o.estado_stock != "COMPLETA":
            riesgo.append(f"stock {o.estado_stock.replace('_', ' ').lower()} ({o.cobertura_unidades}% cubierto)")
        if compromiso == "NO_CUMPLE":
            riesgo.append("Operaciones respondió NO CUMPLE")
        if o.aviso_atraso:
            riesgo.append(f"Logística avisó atraso: {o.aviso_atraso.get('motivo', '')}")
        if not riesgo:
            continue
        faltan = (datetime.combine(o.fecha_compromiso, datetime.min.time()) - ahora).total_seconds() / 3600
        dentro = [h for h in horas if faltan <= h]
        if not dentro:
            continue
        umbral = min(dentro)  # el aviso de 24 h reemplaza al de 48 h
        if _avisado(f"OV_RIESGO:{o.id}:{umbral}"):
            continue
        alerts.emit("OV_RIESGO_DESPACHO", f"OV {o.numero}: riesgo de no completar ({umbral} h para el {o.fecha_compromiso:%d/%m/%Y})",
                    f"{o.customer.nombre if o.customer else ''}. " + "; ".join(riesgo) + ".", "SalesOrder", o.id,
                    prioridad="ALTA" if umbral <= 24 else None,
                    extra_users=[o.vendedor_id] if o.vendedor_id else None, dedup_key=f"OV_RIESGO:{o.id}:{umbral}")
        n += 1
    return n


def report_delay(user, order, motivo, nueva_fecha=None, hoy=None):
    """El Jefe de Logística avisa que la OV no llegará a tiempo: solo el día de creación o el siguiente, con motivo."""
    hoy = hoy or date.today()
    if not has_perm(user, "ov.reportar_atraso"):
        raise BusinessError("El aviso de atraso lo registra el Jefe de Logística.")
    creada = order.fecha_emision or (order.creado_ts.date() if getattr(order, "creado_ts", None) else hoy)
    if hoy > creada + timedelta(days=1):
        raise BusinessError(f"El aviso se registra el día de creación de la OV o el siguiente (creada el {creada:%d/%m/%Y}).")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo por el que la OV no llegará a tiempo.")
    if isinstance(nueva_fecha, str):
        nueva_fecha = date.fromisoformat(nueva_fecha) if nueva_fecha else None
    if nueva_fecha is not None and nueva_fecha <= order.fecha_compromiso:
        raise BusinessError("La fecha estimada debe ser posterior a la fecha comprometida.")
    order.aviso_atraso = {"motivo": motivo.strip(), "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                          "nueva_fecha": nueva_fecha.isoformat() if nueva_fecha else ""}
    alerts.emit("OV_ATRASO_LOGISTICA", f"Logística: la OV {order.numero} no llegará a tiempo",
                f"Motivo: {motivo.strip()}." + (f" Fecha estimada: {nueva_fecha:%d/%m/%Y}." if nueva_fecha else "")
                + " Coordine con el cliente.", "SalesOrder", order.id, prioridad="ALTA",
                extra_users=[order.vendedor_id] if order.vendedor_id else None, creado_por=user)
    audit(user, "OV_AVISO_ATRASO", "SalesOrder", order.numero, order.aviso_atraso)
    return order


# ------------------------------------------------------------------ proyección de demanda
def _mes(v):
    v = str(v or "").strip()[:7]
    try:
        datetime.strptime(v, "%Y-%m")
    except ValueError:
        raise BusinessError(f"Mes inválido «{v}» (AAAA-MM).")
    return v


def save_forecast(user, mes, product_code, cantidad, canal="", customer_id=None, observacion="", ejecutivo_id=None):
    if not has_perm(user, "demanda.cargar"):
        raise BusinessError("La proyección de demanda la carga Comercial.")
    mes = _mes(mes)
    code = (product_code or "").strip().upper().split(" ")[0]
    if db().get(Product, code) is None:
        raise BusinessError(f"Producto {code or '(vacío)'} no existe.")
    try:
        cantidad = float(str(cantidad).replace(",", ""))
    except (TypeError, ValueError):
        raise BusinessError(f"{code}: cantidad inválida.")
    if cantidad < 0:
        raise BusinessError(f"{code}: la cantidad no puede ser negativa.")
    canal = (canal or "").strip().upper()
    q = select(DemandForecast).where(DemandForecast.mes == mes, DemandForecast.product_code == code,
                                     DemandForecast.canal == canal, DemandForecast.customer_id.is_(customer_id) if customer_id
                                     is None else DemandForecast.customer_id == customer_id)
    ejecutivo_id = int(ejecutivo_id) if str(ejecutivo_id or "").isdigit() else None  # V69: cada ejecutivo su proyección
    q = q.where(DemandForecast.ejecutivo_id.is_(None) if ejecutivo_id is None else DemandForecast.ejecutivo_id == ejecutivo_id)
    f = db().execute(q).scalars().first()
    obs = (observacion or "").strip()[:250]
    if f is not None and param("demanda_cambio_requiere_gg", True) and abs(f.cantidad - cantidad) > 1e-9:
        # V7: modificar una proyección ya registrada requiere la autorización de Gerencia General (con justificación)
        if not obs:
            raise BusinessError(f"{code} ({mes}): para modificar una proyección registrada indique la justificación.")
        f.cambio = {"estado": "PENDIENTE", "cantidad": cantidad, "anterior": f.cantidad, "observacion": obs,
                    "user": user.nombre, "user_id": user.id, "ts": now().isoformat(timespec="minutes")}
        db().flush()
        alerts.emit("DEMANDA_CAMBIO", f"Cambio de proyección {code} {mes}: {f.cantidad:g} → {cantidad:g}",
                    f"Solicitado por {user.nombre}. Justificación: {obs}", "DemandForecast", f.id,
                    dedup_key=f"DEMANDA_CAMBIO:{f.id}", creado_por=user)
        audit(user, "DEMANDA_CAMBIO_SOLICITADO", "DemandForecast", f.id, f.cambio)
        return f
    if f is None:
        f = DemandForecast(mes=mes, product_code=code, canal=canal, customer_id=customer_id, cantidad=cantidad,
                           ejecutivo_id=ejecutivo_id)
        db().add(f)
    f.cantidad, f.observacion, f.user_id = cantidad, obs, user.id
    db().flush()
    return f


def save_forecast_group(user, mes, filas):
    """V7: registro por grupo («+» filas) y envío completo de una sola vez. Se valida todo antes de guardar: si una fila
    tiene error no se guarda ninguna. filas: [{product_code, cantidad, canal, customer_id, observacion}]."""
    if not has_perm(user, "demanda.cargar"):
        raise BusinessError("La proyección de demanda la carga Comercial.")
    mes = _mes(mes)
    validas, errores, vistos = [], [], set()
    for i, r in enumerate(filas, start=1):
        code = (r.get("product_code") or "").strip().upper().split(" ")[0]
        if not code and not str(r.get("cantidad") or "").strip():
            continue
        if db().get(Product, code) is None:
            errores.append(f"Fila {i}: producto {code or '(vacío)'} no existe.")
            continue
        try:
            q = float(str(r.get("cantidad")).replace(",", ""))
            if q < 0:
                raise ValueError
        except (TypeError, ValueError):
            errores.append(f"Fila {i}: cantidad inválida.")
            continue
        cid = int(r["customer_id"]) if str(r.get("customer_id") or "").isdigit() else None
        eid = int(r["ejecutivo_id"]) if str(r.get("ejecutivo_id") or "").isdigit() else None
        clave = (code, (r.get("canal") or "").strip().upper(), cid, eid)
        if clave in vistos:
            errores.append(f"Fila {i}: {code} repetido con el mismo canal y cliente.")
            continue
        vistos.add(clave)
        validas.append(dict(r, product_code=code, cantidad=q, customer_id=cid, ejecutivo_id=eid))
    if errores:
        raise BusinessError(" ".join(errores[:8]))
    if not validas:
        raise BusinessError("Agregue al menos un producto con su cantidad.")
    res = {"nuevas": 0, "cambios": 0}
    for r in validas:
        f = save_forecast(user, mes, r["product_code"], r["cantidad"], r.get("canal", ""), r["customer_id"],
                          r.get("observacion", ""), r.get("ejecutivo_id"))
        c = f.cambio or {}
        pendiente = c.get("estado") == "PENDIENTE" and abs(float(c.get("cantidad", -1)) - r["cantidad"]) < 1e-9 \
            and abs(f.cantidad - r["cantidad"]) > 1e-9
        res["cambios" if pendiente else "nuevas"] += 1
    audit(user, "DEMANDA_GRUPO", "DemandForecast", mes, res)
    return res


def decide_change(f, user, aprobar, comentario=""):
    """Gerencia General autoriza (o no) el cambio de una proyección registrada."""
    if not has_perm(user, "demanda.aprobar_cambio"):
        raise BusinessError("Los cambios de la proyección los autoriza Gerencia General.")
    c = dict(f.cambio or {})
    if c.get("estado") != "PENDIENTE":
        raise BusinessError("No hay un cambio pendiente.")
    if not aprobar and not (comentario or "").strip():
        raise BusinessError("Indique el motivo para no autorizar el cambio.")
    if aprobar:
        f.cantidad = float(c["cantidad"])
        f.observacion = c.get("observacion", "")[:250]
    c.update({"estado": "APROBADO" if aprobar else "RECHAZADO", "decidio": user.nombre,
              "decision_ts": now().isoformat(timespec="minutes"), "comentario": (comentario or "").strip()})
    f.cambio = c
    alerts.close_by_system(f"DEMANDA_CAMBIO:{f.id}", f"{'Autorizado' if aprobar else 'No autorizado'} por {user.nombre}")
    audit(user, "DEMANDA_CAMBIO_" + ("APROBADO" if aprobar else "RECHAZADO"), "DemandForecast", f.id, c)


def pending_changes():
    return [f for f in db().execute(select(DemandForecast)).scalars() if (f.cambio or {}).get("estado") == "PENDIENTE"]


_MESES_TXT = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "SEP": 9,
              "OCT": 10, "NOV": 11, "DIC": 12}


def _mes_de_titulo(wb):
    """«PROY NOV 26» o «PROYECTADO NOVIEMBRE 26» → «2026-11» (hoja o celda de título del archivo de Comercial)."""
    import re
    textos = [ws.title for ws in wb.worksheets]
    for ws in wb.worksheets:
        for r in ws.iter_rows(min_row=1, max_row=3, values_only=True):
            textos += [str(c) for c in r if isinstance(c, str)]
    for t in textos:
        m = re.search(r"\b(ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SET|SEP|OCT|NOV|DIC)[A-Z]*\.?\s*[-/ ]?\s*(\d{2,4})\b", t.upper())
        if m and ("PROY" in t.upper()):
            y = int(m.group(2))
            return f"{2000 + y if y < 100 else y}-{_MESES_TXT[m.group(1)]:02d}"
    return None


def _import_comercial(user, wb, mes):
    """V60: archivo de Comercial (hojas IMPORTADO y NACIONAL: código de producto, UM y cantidad proyectada en kg)."""
    por, hojas, errores = defaultdict(float), [], []
    for ws in wb.worksheets:
        filas = list(ws.iter_rows(min_row=1, max_row=ws.max_row, values_only=True))
        if not filas:
            continue
        cab = [" ".join(str(c or "").strip().upper().split()) for c in filas[0]]
        if "CODIGO DE PRODUCTO" not in cab or "CANTIDAD PROYECTADA" not in cab:
            continue
        ic, iq = cab.index("CODIGO DE PRODUCTO"), cab.index("CANTIDAD PROYECTADA")
        ium = cab.index("UM") if "UM" in cab else None
        hojas.append(ws.title)
        for k, r in enumerate(filas[1:], start=2):
            if not r or not r[ic]:
                continue
            code = str(r[ic]).strip().upper()
            p = db().get(Product, code)
            if p is None:
                errores.append(f"{ws.title} fila {k}: producto {code} no existe")
                continue
            try:
                q = float(r[iq] or 0)
            except (TypeError, ValueError):
                errores.append(f"{ws.title} fila {k}: cantidad inválida")
                continue
            um = str(r[ium] or "").upper() if ium is not None else ""
            if um.startswith("K") and p.peso_kg and not (p.um or "").upper().startswith("K"):
                q = q / p.peso_kg  # la proyección viene en kg; el módulo la guarda en la unidad del producto
            por[code] += q
    if not hojas:
        return None
    n = 0
    for code, q in por.items():
        try:
            save_forecast(user, mes, code, round(q, 4), "", None, "Proyección Comercial (" + ", ".join(hojas) + ")")
            n += 1
        except BusinessError as e:
            errores.append(str(e))
    audit(user, "DEMANDA_CARGADA", "DemandForecast", "", {"filas": n, "errores": len(errores), "formato": "Comercial", "mes": mes})
    return n, errores


def _ejecutivo_por_nombre(txt):
    """V69: usuario por su nombre, su usuario o su nombre de vendedor en SAP."""
    from ..models import User
    from .orders import usuario_por_nombre_sap
    t = str(txt).strip()
    return (db().execute(select(User).where(User.username == t)).scalars().first() or usuario_por_nombre_sap(t))


def import_forecast(user, path, mes=None):
    """Excel con columnas: mes (AAAA-MM), producto (código), cantidad y, opcionales, canal y observación.
    V60: también el archivo de Comercial tal cual (hojas IMPORTADO y NACIONAL con «CODIGO DE PRODUCTO» y «CANTIDAD
    PROYECTADA» en kg): el mes se toma del formulario o del título («PROY NOV 26»)."""
    from openpyxl import load_workbook
    if not has_perm(user, "demanda.cargar"):
        raise BusinessError("La proyección de demanda la carga Comercial.")
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    filas = list(ws.iter_rows(values_only=True))
    if not filas:
        raise BusinessError("El archivo está vacío.")
    cab = [" ".join(str(c or "").strip().lower().split()) for c in filas[0]]
    if not any(c in ("mes", "periodo") for c in cab):
        mes = mes or _mes_de_titulo(wb)
        if not mes:
            raise BusinessError("Indique el mes de la proyección (el archivo no tiene columna «mes» ni un título "
                                "«PROY <MES> <AÑO>»).")
        r = _import_comercial(user, wb, mes)
        if r is not None:
            return r

    def col(*n):
        return next((i for i, c in enumerate(cab) if c in n), None)
    im, ip, iq = col("mes", "periodo"), col("producto", "codigo", "código", "articulo", "artículo"), col("cantidad", "proyeccion", "proyección")
    ic, io = col("canal"), col("observacion", "observación")
    ie = col("ejecutivo", "vendedor", "ejecutivo comercial")  # V69: opcional, por nombre o usuario
    if None in (im, ip, iq):
        raise BusinessError("Faltan columnas: mes, producto y cantidad.")
    n, errores = 0, []
    for k, r in enumerate(filas[1:], start=2):
        if not any(r):
            continue
        mes = r[im].strftime("%Y-%m") if isinstance(r[im], (date, datetime)) else r[im]
        try:
            eje = None
            if ie is not None and str(r[ie] or "").strip():
                eje = _ejecutivo_por_nombre(r[ie])
                if eje is None:
                    raise BusinessError(f"ejecutivo «{r[ie]}» no es un usuario.")
            save_forecast(user, mes, r[ip], r[iq], r[ic] if ic is not None else "", None, r[io] if io is not None else "",
                          eje.id if eje else None)
            n += 1
        except BusinessError as e:
            errores.append(f"Fila {k}: {e}")
    audit(user, "DEMANDA_CARGADA", "DemandForecast", "", {"filas": n, "errores": len(errores)})
    return n, errores


def forecast_view(desde_mes=None, meses=3):
    """Proyección por producto y mes frente al stock libre (para la previsión de Logística)."""
    from .stock import free_qty
    hoy = date.today()
    desde = _mes(desde_mes) if desde_mes else f"{hoy:%Y-%m}"
    y, m = int(desde[:4]), int(desde[5:])
    lista = []
    for i in range(meses):
        mm = (m - 1 + i) % 12 + 1
        lista.append(f"{y + (m - 1 + i) // 12}-{mm:02d}")
    rows = list(db().execute(select(DemandForecast).where(DemandForecast.mes.in_(lista))).scalars())
    por = defaultdict(lambda: defaultdict(float))
    for f in rows:
        por[f.product_code][f.mes] += f.cantidad
    libre = defaultdict(float)
    for lot in db().execute(select(StockLot).where(StockLot.product_code.in_(list(por)), StockLot.cantidad > 0,
                                                   StockLot.estado == "DISPONIBLE")).scalars():
        libre[lot.product_code] += free_qty(lot)
    filas = []
    for code, ms in sorted(por.items()):
        total = sum(ms.values())
        p = db().get(Product, code)
        filas.append({"code": code, "descripcion": p.descripcion if p else "", "meses": ms, "total": total,
                      "libre": round(libre[code], 2), "cobertura": round(100 * libre[code] / total, 1) if total else None,
                      "faltante": round(max(total - libre[code], 0), 2)})
    return {"meses": lista, "filas": filas, "registros": rows}


# ------------------------------------------------------------------ stock sin rotación
def ultimas_salidas():
    """V31: última salida por producto, separada en VENTA (historial de ventas cargado, guías de SAP y despachos del
    módulo) y PRODUCCIÓN (consumos para producción: emisiones de SAP a órdenes de fabricación y el historial de
    consumo cargado). El granel y la materia prima rotan tanto si se venden como si se usan para producir.
    {producto: {"venta": fecha, "produccion": fecha}}"""
    from ..models import SalesOrderLine, SapMovement
    out = defaultdict(dict)

    def poner(code, tipo, f):
        if code and f and (out[code].get(tipo) is None or f > out[code][tipo]):
            out[code][tipo] = f
    for code, origen, f in db().execute(select(SalesHistory.product_code, SalesHistory.origen, func.max(SalesHistory.fecha))
                                        .group_by(SalesHistory.product_code, SalesHistory.origen)):
        poner(code, "produccion" if (origen or "").upper().startswith("CONSUMO") else "venta", f)
    for code, tipo, f in db().execute(select(SapMovement.product_code, SapMovement.tipo, func.max(SapMovement.fecha))
                                      .where(SapMovement.tipo != "TRASLADO")  # V278: un traslado no es una salida
                                      .group_by(SapMovement.product_code, SapMovement.tipo)):
        poner(code, "produccion" if tipo == "CONSUMO" else "venta", f)
    for code, ts in db().execute(select(SalesOrderLine.product_code, func.max(SalesOrder.salida_ts))
                                 .join(SalesOrder, SalesOrder.id == SalesOrderLine.order_id)
                                 .where(SalesOrder.salida_ts.is_not(None), SalesOrderLine.despachado > 0)
                                 .group_by(SalesOrderLine.product_code)):
        poner(code, "venta", ts.date() if hasattr(ts, "date") else ts)
    return out


def tipo_rotacion(code, product=None):
    """V133: tipo del artículo para el stock sin rotación: el prefijo del código (MP, GR, PT, MQ, AB, EN, SU…) y, si el
    código no tiene un prefijo conocido, el tipo del maestro."""
    from .stock import PREFIJO_TIPO
    pre = (code or "")[:2].upper()
    return pre if pre in PREFIJO_TIPO else ((product.tipo or "").upper() if product is not None else "")


def no_rotation(dias=None, hoy=None):
    """Productos con stock y sin salida (venta o producción) en «dias_sin_rotacion» días. V133: solo los tipos de
    «sin_rotacion_tipos» (MP, GR, PT, MQ, AB): láminas, bobinas, sobreempaques y suministros no cuentan aquí (sus
    alertas de compra y reposición siguen igual)."""
    hoy = hoy or date.today()
    dias = int(dias or param("dias_sin_rotacion", 90) or 90)
    desde = hoy - timedelta(days=dias)
    tipos = {str(t).upper() for t in (param("sin_rotacion_tipos", ["MP", "GR", "PT", "MQ", "AB"]) or [])}
    stock = defaultdict(float)
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0)).scalars():
        if tipos and tipo_rotacion(lot.product_code, lot.product) not in tipos:
            continue
        stock[lot.product_code] += lot.cantidad
    sal = ultimas_salidas()
    out = []
    for code, q in sorted(stock.items()):
        v, pr = sal.get(code, {}).get("venta"), sal.get(code, {}).get("produccion")
        u = max([x for x in (v, pr) if x] or [None]) if (v or pr) else None
        if u is None or u < desde:
            p = db().get(Product, code)
            out.append({"code": code, "descripcion": p.descripcion if p else "", "tipo": p.tipo if p else "", "stock": round(q, 2),
                        "ultima_salida": u, "ultima_venta": v, "ultima_produccion": pr,
                        "dias": (hoy - u).days if u else None})
    return {"dias": dias, "filas": out}


_RES_ROT = {}


def rotation_summary(hoy=None):
    """V25: resumen del stock sin rotación para el inicio y el tablero de la empresa (se recalcula como máximo cada 10 min):
    productos, kg, valor al costo y valor de venta al precio mínimo y máximo de lista."""
    import time as _t
    from ..db import db as _db
    clave = (id(_db().get_bind()), hoy or date.today())
    r = _RES_ROT.get(clave)
    if r is not None and _t.time() - r[0] < 600:
        return r[1]
    d = rotation_ranking(hoy=hoy, top=10000)
    res = {"dias": d["dias"], "productos": d["total"], "kg": d["kg_total"], "valor_costo": d["valor_total"],
           "valor_min": d["venta_total"], "valor_max": d["max_total"],
           "top": [{"code": f["code"], "descripcion": f.get("descripcion", ""), "kg": f["kg"], "dias": f.get("dias_sin")}
                   for f in d["por_cantidad"][:5]]}
    _RES_ROT.clear()
    _RES_ROT[clave] = (_t.time(), res)
    return res


def check_no_rotation(hoy=None):
    """Aviso mensual (una vez por mes) a Comercial, Almacén y Gerencia."""
    hoy = hoy or date.today()
    if hoy.day < int(param("dia_aviso_sin_rotacion", 1) or 1) or _avisado(f"SIN_ROT:{hoy:%Y-%m}"):
        return 0
    d = no_rotation(hoy=hoy)
    if not d["filas"]:
        return 0
    top = ", ".join(f"{x['code']} ({x['stock']:g})" for x in d["filas"][:10])
    alerts.emit("STOCK_SIN_ROTACION", f"{len(d['filas'])} producto(s) sin rotación en {d['dias']} días ({hoy:%m/%Y})",
                f"Productos con stock y sin salidas: {top}{'…' if len(d['filas']) > 10 else ''}. Revise el informe de rotación.",
                "Product", "", dedup_key=f"SIN_ROT:{hoy:%Y-%m}")
    return len(d["filas"])


# ------------------------------------------------------------------ movimientos punto a punto (montacarguista)
def _area(user):
    from ..models import Role
    r = db().get(Role, user.role_code)
    return r.area if r else ""


EJECUTORES_MOV = ("MONTACARGUISTA", "AUX_ALMACEN", "AUX_DESPACHO")


def move_executors():
    """V7: quién puede ejecutar el movimiento: montacarguista, auxiliar de almacén o auxiliar de distribución."""
    from ..models import User
    return list(db().execute(select(User).where(User.role_code.in_(EJECUTORES_MOV), User.activo.is_(True))
                             .order_by(User.role_code, User.nombre)).scalars())


def move_points(almacen=""):
    """A03: lista configurable de puntos por almacén (zonas, racks, líneas, despacho); siempre admite «otro»."""
    cfg = param("puntos_movimiento", {}) or {}
    return list(dict.fromkeys(list(cfg.get(almacen or "", [])) + list(cfg.get("*", []))))


def ubicaciones_internas():
    """V135: ubicaciones dentro de un almacén (p. ej. en el 1560: miniracks y acumulativos), para mover dentro del mismo
    almacén. {texto que identifica al almacén en la zona: [ubicaciones]}."""
    return dict(param("ubicaciones_internas", {"1560": ["Miniracks", "Acumulativos"]}) or {})


def ubicaciones_de(zona):
    z = (zona or "").upper()
    for clave, lista in ubicaciones_internas().items():
        if str(clave).upper() in z:
            return list(lista or [])
    return []


def zone_from_form(f, campo):
    """V17: zona elegida de la lista u «Otra zona» escrita a mano, más la subzona digital opcional. V135: con la
    ubicación interna del almacén (p. ej. «Almacén 1560 · Miniracks»)."""
    zona = (f.get(f"{campo}_zona") or "").strip()
    if zona == "__OTRA__":
        zona = (f.get(f"{campo}_otra") or "").strip()
        if not zona:
            raise BusinessError("Escriba la zona («Otra zona»).")
    zona = zona or (f.get(campo) or "").strip()  # compatibilidad: campo de texto libre
    ubic = (f.get(f"{campo}_ubicacion") or "").strip()
    if zona and ubic:
        if ubic not in ubicaciones_de(zona):
            raise BusinessError(f"Ubicación no válida para {zona}.")
        zona = f"{zona} · {ubic}"
    sub = (f.get(f"{campo}_subzona") or "").strip()
    return f"{zona} · subzona {sub}" if zona and sub else zona


TIPOS_CARGA = {"PALLET_PT": "Pallet de PT", "GRANEL": "Granel", "MATERIA_PRIMA": "Materia prima", "MERMA": "Merma",
               "REMANENTE": "Remanente de MP", "MUESTRA": "Muestra", "PALLET": "Pallet (vacío)"}  # V14: granel y MP


def move_cargo(datos):
    """V12: valida el tipo de carga y sus datos y arma el detalle legible.
    PALLET_PT: n.° de pallets y código de PT · MERMA: kg · REMANENTE: kg y código de MP ·
    MUESTRA: PT, cantidad y cliente al que se envía · PALLET: cantidad."""
    from ..models import Customer, Product
    from .stock import product_kind
    tipo = (datos.get("tipo") or "").strip().upper()
    if not tipo:
        return {}, ""
    if tipo not in TIPOS_CARGA:
        raise BusinessError("Elija qué se mueve de la lista.")

    def num(k, txt, entero=False):
        try:
            v = float(datos.get(k))
        except (TypeError, ValueError):
            raise BusinessError(f"Indique {txt}.")
        if v <= 0 or (entero and v != int(v)):
            raise BusinessError(f"{txt[0].upper() + txt[1:]}: debe ser {'un entero ' if entero else ''}mayor que cero.")
        return int(v) if entero else v

    def prod(k, tipos, txt):
        code = (datos.get(k) or "").strip().upper().split(" ")[0]
        p = db().get(Product, code) if code else None
        if p is None:
            raise BusinessError(f"Elija el {txt} de la lista.")
        if tipos and product_kind(p) not in tipos:
            raise BusinessError(f"{code} no es {txt}.")
        return p
    c = {"tipo": tipo}
    if tipo == "PALLET_PT":
        c["cantidad"] = num("cantidad", "la cantidad de pallets", True)
        p = prod("producto", ("PT",), "producto terminado")
        c["producto"] = p.code
        det = f"{c['cantidad']} pallet(s) de PT {p.code} {p.descripcion}"
    elif tipo == "MERMA":
        c["kg"] = num("kg", "el peso en kg")
        det = f"Merma {c['kg']:g} kg"
    elif tipo in ("GRANEL", "MATERIA_PRIMA"):  # V14: kg (o sacos) y el artículo
        c["kg"] = num("kg", "el peso en kg")
        tipos = ("GR",) if tipo == "GRANEL" else ("MP",)
        p = prod("mp", tipos, "granel" if tipo == "GRANEL" else "materia prima")
        c["mp"] = p.code
        if str(datos.get("sacos") or "").strip():
            c["sacos"] = num("sacos", "la cantidad de sacos", True)
        det = (f"{TIPOS_CARGA[tipo]} {p.code} {p.descripcion}: {c['kg']:g} kg"
               + (f" ({c['sacos']} sacos)" if c.get("sacos") else ""))
    elif tipo == "REMANENTE":
        c["kg"] = num("kg", "el peso en kg")
        p = prod("mp", ("MP", "GR"), "materia prima")
        c["mp"] = p.code
        det = f"Remanente de MP {p.code} {p.descripcion}: {c['kg']:g} kg"
    elif tipo == "MUESTRA":
        p = prod("producto", ("PT",), "producto terminado")
        c["producto"] = p.code
        c["cantidad"] = num("cantidad", "la cantidad de la muestra")
        cid = datos.get("customer_id")
        cu = db().get(Customer, int(cid)) if str(cid or "").isdigit() else None
        if cu is None:
            raise BusinessError("Indique a qué cliente se enviará la muestra.")
        c["customer_id"] = cu.id
        det = f"Muestra de {p.code} {p.descripcion} × {c['cantidad']:g} para {cu.nombre}"
    else:
        c["cantidad"] = num("cantidad", "la cantidad de pallets", True)
        det = f"{c['cantidad']} pallet(s)"
    return c, det


def _adicionales(items):
    """V66 (marcha blanca almacén): otros productos que se mueven en la misma solicitud (pares que combinan productos
    de lo picado). [{producto, cantidad, unidad}] validados."""
    from ..models import Product
    out = []
    for it in items or []:
        code = (it.get("producto") or "").strip().upper().split(" ")[0]
        q = str(it.get("cantidad") or "").strip()
        if not code and not q:
            continue
        p = db().get(Product, code) if code else None
        if p is None:
            raise BusinessError(f"Producto adicional no válido: «{it.get('producto') or ''}». Elíjalo de la lista.")
        try:
            qq = float(q.replace(",", "."))
        except ValueError:
            raise BusinessError(f"Indique la cantidad del producto adicional {code}.")
        if qq <= 0:
            raise BusinessError(f"La cantidad del producto adicional {code} debe ser mayor que cero.")
        out.append({"producto": p.code, "descripcion": p.descripcion, "cantidad": qq,
                    "unidad": (it.get("unidad") or "").strip()[:20]})
    return out


def plano_planta():
    """V136: el plano de la planta (imagen subida por el usuario) para marcar el punto 1 y el punto 2 del movimiento."""
    return param("plano_planta", "") or ""


def guardar_plano(user, archivo):
    if not (has_perm(user, "config.editar") or has_perm(user, "movimiento.ver_todos")):
        raise BusinessError("El plano de la planta lo sube Sistemas o quien gestiona los movimientos.")
    if not archivo or not archivo.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise BusinessError("Suba el plano como imagen (PNG o JPG).")
    from .core import set_param
    set_param("plano_planta", archivo, user)
    audit(user, "PLANO_PLANTA", "Param", "plano_planta", {"archivo": archivo})
    return archivo


def marcas_plano(p1, p2):
    """V136: punto 1 (origen) y punto 2 (destino) marcados en el plano, en % del ancho y alto de la imagen."""
    def _p(v):
        t = str(v or "").strip()
        if not t:
            return None
        try:
            x, y = (float(a) for a in t.split(","))
        except ValueError:
            raise BusinessError("Marca del plano no válida.") from None
        if not (0 <= x <= 100 and 0 <= y <= 100):
            raise BusinessError("Marca del plano fuera de la imagen.")
        return [round(x, 2), round(y, 2)]
    a, b = _p(p1), _p(p2)
    if not (a or b):
        return None
    if not plano_planta():
        raise BusinessError("Aún no hay un plano de la planta.")
    return {"archivo": plano_planta(), "p1": a, "p2": b}


def request_move(user, origen, destino, detalle="", cantidad="", prioridad="MEDIA", almacen="", observacion="",
                 programado_para=None, asignado_id=None, aviso_min=None, carga=None, adicionales=None, equipo=None,
                 plano=None):
    if not has_perm(user, "movimiento.solicitar"):
        raise BusinessError("Su rol no solicita movimientos al montacarguista.")
    carga_d, det = move_cargo(carga or {})
    if det:
        detalle = det + ((" · " + detalle.strip()) if (detalle or "").strip() else "")
        cantidad = str(carga_d.get("cantidad") or carga_d.get("kg") or cantidad or "")
    extra = _adicionales(adicionales)
    if extra:
        carga_d = dict(carga_d, adicionales=extra)
        detalle = ((detalle + " · ") if detalle else "") + "además: " + "; ".join(
            f"{x['producto']} {x['descripcion']} × {x['cantidad']:g}{(' ' + x['unidad']) if x['unidad'] else ''}" for x in extra)
    from ..models import User as _U
    ids = []
    for x in (equipo or []):
        if str(x).strip().isdigit() and int(x) not in ids:
            ids.append(int(x))
    if len(ids) > 1:  # V66: varias personas a la vez (p. ej. dos montacarguistas)
        for i in ids:
            u = db().get(_U, i)
            if u is None or u.role_code not in EJECUTORES_MOV:
                raise BusinessError("Asigne el movimiento a montacarguistas, auxiliares de almacén o de distribución.")
        asignado_id = None
    elif ids:
        asignado_id = ids[0]
        ids = []
    if isinstance(programado_para, str):
        try:
            programado_para = datetime.fromisoformat(programado_para) if programado_para.strip() else None
        except ValueError:
            raise BusinessError("Fecha y hora programadas inválidas.")
    if programado_para is not None and programado_para < datetime.now() - timedelta(minutes=1):
        raise BusinessError("La fecha y hora programadas ya pasaron.")
    ejecutor = None
    if asignado_id:
        from ..models import User
        ejecutor = db().get(User, int(asignado_id))
        if ejecutor is None or ejecutor.role_code not in EJECUTORES_MOV:
            raise BusinessError("Asigne el movimiento a un montacarguista, auxiliar de almacén o auxiliar de distribución.")
    origen, destino = (origen or "").strip(), (destino or "").strip()
    if not origen or not destino:
        raise BusinessError("Indique el punto de origen y el de destino.")
    if origen.upper() == destino.upper():
        base = origen.split(" · subzona ")[0]
        if ubicaciones_de(base) and not any(u.upper() in base.upper() for u in ubicaciones_de(base)):
            raise BusinessError(f"Origen y destino son el mismo punto: para mover dentro de {base} elija la ubicación "
                                f"interna de origen y de destino ({', '.join(ubicaciones_de(base))}).")
        raise BusinessError("Origen y destino son el mismo punto.")
    prioridad = (prioridad or "MEDIA").upper()
    if prioridad not in ("ALTA", "MEDIA", "BAJA"):
        raise BusinessError("Prioridad no válida.")
    if plano:  # V136: el punto 1 y el punto 2 marcados en el plano de la planta
        carga_d = dict(carga_d, plano=plano)
    m = MoveRequest(area=_area(user), almacen=(almacen or user.almacen or "").strip(), origen=origen, destino=destino,
                    detalle=(detalle or "").strip(), cantidad=(cantidad or "").strip(), prioridad=prioridad,
                    observacion=(observacion or "").strip(), solicitado_por=user.id,
                    tipo="PROGRAMADO" if programado_para else "INMEDIATO", programado_para=programado_para,
                    asignado_a=ejecutor.id if ejecutor else None, carga=carga_d, equipo=ids,
                    aviso_min=_aviso(aviso_min) if programado_para else None)
    db().add(m)
    db().flush()
    nombres_equipo = [db().get(_U, i).nombre for i in ids]
    cuando = f" Programado para el {programado_para:%d/%m %H:%M}." if programado_para else " Inmediato."
    alerts.emit("MOVIMIENTO_SOLICITADO", f"Movimiento #{m.id}: {origen} → {destino}",
                f"{m.area}: {m.detalle or 'sin detalle'} {m.cantidad}. Prioridad {prioridad.lower()}.{cuando}"
                + (f" Asignado a {ejecutor.nombre}." if ejecutor else "")
                + (f" Asignado a {', '.join(nombres_equipo)} (juntos)." if nombres_equipo else ""), "MoveRequest", m.id,
                prioridad="ALTA" if prioridad == "ALTA" else None,
                extra_users=([ejecutor.id] if ejecutor else []) + ids or None,
                dedup_key=f"MOV:{m.id}", creado_por=user)
    audit(user, "MOVIMIENTO_SOLICITADO", "MoveRequest", m.id, {"origen": origen, "destino": destino})
    return m


def reschedule_move(user, m, fecha, hora, motivo=""):
    """V12: quien solicitó un movimiento programado puede cambiar el día y la hora."""
    if m.solicitado_por != user.id:
        raise BusinessError("Solo quien solicitó el movimiento lo reprograma.")
    if m.estado != "SOLICITADA":
        raise BusinessError("El movimiento ya se inició o terminó.")
    nuevo = _when(fecha, hora)
    if nuevo is None:
        raise BusinessError("Indique el día y la hora.")
    if nuevo < datetime.now() - timedelta(minutes=1):
        raise BusinessError("La nueva fecha y hora ya pasaron.")
    antes = m.programado_para
    m.programado_para, m.tipo, m.avisado_ts = nuevo, "PROGRAMADO", None
    m.historial = list(m.historial or []) + [{"evento": "REPROGRAMADO", "de": antes.isoformat(timespec="minutes") if antes else "",
                                              "a": nuevo.isoformat(timespec="minutes"), "motivo": (motivo or "").strip(),
                                              "user": user.nombre, "ts": datetime.now().isoformat(timespec="minutes")}]
    audit(user, "MOVIMIENTO_REPROGRAMADO", "MoveRequest", m.id, {"de": str(antes), "a": str(nuevo)})
    return m


def _when(fecha, hora):
    """Día (obligatorio) y hora (editable; por defecto la del parámetro) del movimiento programado."""
    if not (fecha or "").strip():
        return None
    try:
        d = date.fromisoformat(fecha.strip()[:10])
        h = (hora or param("hora_movimiento_programado", "08:00") or "08:00").strip()[:5]
        hh, mm = [int(x) for x in h.split(":")]
        return datetime.combine(d, datetime.min.time()).replace(hour=hh, minute=mm)
    except (ValueError, TypeError):
        raise BusinessError("Fecha u hora programadas inválidas.")


def _aviso(v):
    """A04: la anticipación del aviso varía: la elige quien solicita (por defecto el parámetro)."""
    try:
        v = int(v) if v not in (None, "") else int(param("aviso_movimiento_min", 30) or 30)
    except ValueError:
        raise BusinessError("Anticipación del aviso inválida.")
    if not 0 <= v <= 24 * 60:
        raise BusinessError("La anticipación del aviso va de 0 a 1440 minutos.")
    return v


def reassign_move(user, m, nuevo_id, motivo=""):
    """A05: solo quien solicitó reasigna (o deja libre para el primero disponible); queda el rastro del cambio."""
    from ..models import User
    if m.solicitado_por != user.id:
        raise BusinessError("Solo quien solicitó el movimiento puede reasignarlo.")
    if m.estado != "SOLICITADA":
        raise BusinessError("Solo se reasigna un movimiento que aún no empezó.")
    nuevo = db().get(User, int(nuevo_id)) if nuevo_id else None
    if nuevo is not None and nuevo.role_code not in EJECUTORES_MOV:
        raise BusinessError("Asigne a un montacarguista, auxiliar de almacén o auxiliar de distribución.")
    if (nuevo.id if nuevo else None) == m.asignado_a:
        raise BusinessError("Ya está asignado a esa persona.")
    antes = m.operador.nombre if m.operador else "primero disponible"
    m.historial = list(m.historial or []) + [{"ts": now().isoformat(timespec="minutes"), "user": user.nombre, "de": antes,
                                              "a": nuevo.nombre if nuevo else "primero disponible",
                                              "motivo": (motivo or "").strip()}]
    m.asignado_a = nuevo.id if nuevo else None
    alerts.emit("MOVIMIENTO_SOLICITADO", f"Movimiento #{m.id} reasignado: {m.origen} → {m.destino}",
                f"De {antes} a {nuevo.nombre if nuevo else 'el primero disponible'}. {motivo}", "MoveRequest", m.id,
                extra_users=[nuevo.id] if nuevo else None, creado_por=user)
    audit(user, "MOVIMIENTO_REASIGNADO", "MoveRequest", m.id, m.historial[-1])
    return m


def check_scheduled_moves(ahora=None):
    """A04: aviso a quien ejecuta (o a todos los ejecutores si no hay asignado) con la anticipación elegida."""
    ahora = ahora or datetime.now()
    n = 0
    for m in db().execute(select(MoveRequest).where(MoveRequest.estado == "SOLICITADA", MoveRequest.tipo == "PROGRAMADO",
                                                    MoveRequest.avisado_ts.is_(None))).scalars():
        if m.programado_para and m.programado_para - timedelta(minutes=m.aviso_min or 0) <= ahora:
            alerts.emit("MOVIMIENTO_SOLICITADO", f"Movimiento programado #{m.id} a las {m.programado_para:%H:%M}: {m.origen} → {m.destino}",
                        f"{m.detalle or ''} {m.cantidad or ''}".strip() or "Prepárese para ejecutarlo.", "MoveRequest", m.id,
                        prioridad="ALTA", extra_users=[m.asignado_a] if m.asignado_a else None,
                        dedup_key=f"MOV_PROG:{m.id}")
            m.avisado_ts = now()
            n += 1
    db().flush()
    return n


def start_move(user, m, foto):
    if not has_perm(user, "movimiento.ejecutar"):
        raise BusinessError("Ejecuta el movimiento el montacarguista.")
    if m.estado != "SOLICITADA":
        raise BusinessError("El movimiento ya fue tomado o cerrado.")
    if m.asignado_a and m.asignado_a != user.id:
        raise BusinessError(f"El movimiento está asignado a {m.operador.nombre}.")
    if m.equipo and user.id not in m.equipo:
        raise BusinessError("El movimiento está asignado a otras personas.")
    if not foto:
        raise BusinessError("Tome la foto del punto de origen antes de iniciar.")
    m.estado, m.asignado_a, m.inicio_ts, m.foto_inicio = "EN_CURSO", user.id, now(), foto
    audit(user, "MOVIMIENTO_INICIADO", "MoveRequest", m.id, {})
    return m


def finish_move(user, m, foto, observacion="", fotos_extra=None, lote_id=None, ubicacion=""):
    """V67: además de la foto del destino se pueden adjuntar más (p. ej. contenedor vacío, firma) y registrar en qué
    ubicación quedó el lote movido (un lote puede quedar repartido en varios lugares)."""
    if m.estado != "EN_CURSO" or (m.asignado_a != user.id and user.id not in (m.equipo or [])):
        raise BusinessError("Solo quien inició el movimiento (o su equipo) lo termina.")
    if not foto:
        raise BusinessError("Falta la foto de validación en el destino (cómo quedó la carga).")
    m.estado, m.fin_ts, m.foto_fin = "COMPLETADA", now(), foto
    if fotos_extra:
        m.fotos = list(m.fotos or []) + [f for f in fotos_extra if f]
    if lote_id and (ubicacion or "").strip():
        from ..models import StockLot
        from .v30 import set_location
        lot = db().get(StockLot, int(lote_id))
        if lot is None:
            raise BusinessError("Lote no encontrado.")
        set_location(user, lot, ubicacion)
        m.observacion = ((m.observacion + "\n") if m.observacion else "") + f"Lote {lot.lote} quedó en {lot.ubicacion}"
    else:
        # V86: el movimiento registrado (de dónde a dónde) actualiza solo la ubicación del lote, para la trazabilidad
        lot = _lote_del_movimiento(m, lote_id)
        if lot is not None:
            nota = ubicar_por_movimiento(user, m, lot)
            if nota:
                m.observacion = ((m.observacion + "\n") if m.observacion else "") + nota
    if observacion:
        m.observacion = ((m.observacion + "\n") if m.observacion else "") + observacion.strip()
    alerts.close_by_system(f"MOV:{m.id}", f"Movimiento completado por {user.nombre}")
    alerts.emit("MOVIMIENTO_COMPLETADO", f"Movimiento #{m.id} completado: {m.origen} → {m.destino}",
                f"Validado con foto por {user.nombre}.", "MoveRequest", m.id,
                extra_users=[m.solicitado_por] if m.solicitado_por else None, creado_por=user)
    audit(user, "MOVIMIENTO_COMPLETADO", "MoveRequest", m.id, {})
    return m


def _lote_del_movimiento(m, lote_id=None):
    """El lote que se movió: el elegido o, si no, el único lote con stock cuyo número aparece en el detalle."""
    from ..models import StockLot
    if lote_id:
        return db().get(StockLot, int(lote_id))
    det = " ".join((m.detalle or "").upper().split())
    if not det:
        return None
    q = select(StockLot).where(StockLot.cantidad > 0)
    if m.almacen:
        q = q.where(StockLot.warehouse_code == m.almacen)
    cands = [l for l in db().execute(q).scalars()
             if l.lote and len(l.lote) >= 4 and l.lote.upper() in det]
    con_prod = [l for l in cands if l.product_code.upper() in det]
    cands = con_prod or cands
    return cands[0] if len(cands) == 1 else None


def ubicar_por_movimiento(user, m, lot):
    """V86: actualiza la ubicación del lote con el movimiento: todo el lote pasa al destino o, si se movió una parte
    (cantidad del movimiento), se resta del origen y se suma al destino. Devuelve la nota o '' si no se pudo."""
    from .v30 import set_location, ubicaciones_de
    try:
        q = float(str(m.cantidad or "").replace(",", ".").split()[0]) if (m.cantidad or "").strip() else None
    except ValueError:
        q = None
    total = float(lot.cantidad or 0)
    if q is None or q >= total - 1e-6:
        nueva = m.destino
    else:
        us = [dict(x) for x in ubicaciones_de(lot)]
        if not us or all(x.get("cantidad") is None for x in us):
            us = [{"ubicacion": m.origen if not us else us[0]["ubicacion"], "cantidad": total}]
        org = next((x for x in us if (x["ubicacion"] or "").upper() == (m.origen or "").upper()), None) or us[0]
        org["cantidad"] = max((org.get("cantidad") or total) - q, 0)
        dst = next((x for x in us if (x["ubicacion"] or "").upper() == (m.destino or "").upper()), None)
        if dst is None:
            us.append({"ubicacion": m.destino, "cantidad": q})
        else:
            dst["cantidad"] = (dst.get("cantidad") or 0) + q
        us = [x for x in us if (x.get("cantidad") or 0) > 1e-9]
        nueva = "; ".join(f"{x['ubicacion']}: {x['cantidad']:g}" for x in us)
    try:
        set_location(user, lot, nueva)
    except BusinessError as e:
        return f"No se actualizó la ubicación del lote {lot.lote}: {e}"
    return f"Lote {lot.lote} ({lot.product_code}) quedó en {lot.ubicacion} (actualizado por el movimiento)"


def cancel_move(user, m, motivo):
    if m.solicitado_por != user.id:  # V7: solo quien la creó elimina la solicitud
        raise BusinessError("Solo quien creó la solicitud puede eliminarla.")
    if m.estado == "COMPLETADA":
        raise BusinessError("El movimiento ya se completó.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo de la anulación.")
    m.estado = "ANULADA"
    m.observacion = ((m.observacion + "\n") if m.observacion else "") + f"Anulado: {motivo.strip()}"
    alerts.close_by_system(f"MOV:{m.id}", "Movimiento anulado")
    audit(user, "MOVIMIENTO_ANULADO", "MoveRequest", m.id, {"motivo": motivo})
    return m


def moves(user):
    """Tablero: el montacarguista ve las solicitudes de todas las áreas; los demás, las suyas y las de su área."""
    rows = list(db().execute(select(MoveRequest).where(
        (MoveRequest.estado.in_(["SOLICITADA", "EN_CURSO"])) | (MoveRequest.ts >= datetime.now() - timedelta(days=7)))
        .order_by(MoveRequest.estado != "SOLICITADA", MoveRequest.prioridad != "ALTA", MoveRequest.ts.desc())).scalars())
    if has_perm(user, "movimiento.ejecutar") or has_perm(user, "movimiento.ver_todos"):
        return rows
    area = _area(user)
    return [m for m in rows if m.solicitado_por == user.id or m.area == area]


# ------------------------------------------------------------------ V7: ranking de stock sin rotación
def _duracion(dias):
    if dias is None:
        return "—"
    sem, mes = dias / 7.0, dias / 30.4
    return f"{dias} días · {sem:.1f} semanas · {mes:.1f} meses"


def rotation_ranking(dias=None, hoy=None, top=20, almacen=None):
    """Dos frentes: TIEMPO (más días sin salida) y CANTIDAD (más kg inmovilizados sin salida en el periodo), top 20 de
    cada uno, con días, semanas y meses, y una recomendación de venta por producto."""
    from .costs import cost_per_kg
    hoy = hoy or date.today()
    base = no_rotation(dias, hoy)
    lots = defaultdict(list)
    q = select(StockLot).where(StockLot.cantidad > 0)
    # A02: consolidado, con filtro por almacén; V42: uno o varios almacenes
    almacenes = [a for a in ([almacen] if isinstance(almacen, str) else list(almacen or [])) if a]
    almacen = almacenes
    if almacenes:
        q = q.where(StockLot.warehouse_code.in_(almacenes))
    for lot in db().execute(q).scalars():
        lots[lot.product_code].append(lot)
    compradores = defaultdict(lambda: defaultdict(float))
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado != "CANCELADA",
                                                   SalesOrder.fecha_emision >= hoy - timedelta(days=365))).scalars():
        for l in o.lines:
            if l.activa:
                compradores[l.product_code][o.customer.nombre] += l.cantidad
    filas = []
    for x in base["filas"]:
        p = db().get(Product, x["code"])
        ls = lots.get(x["code"], [])
        if almacen:
            if not ls:
                continue
            x = dict(x, stock=round(sum(l.cantidad for l in ls), 2))
        ingreso = min([l.fecha_admision for l in ls if l.fecha_admision] or [None]) if ls else None
        # sin ninguna salida registrada, los días se cuentan desde que el lote más antiguo ingresó al almacén
        dias_sin = x["dias"] if x["dias"] is not None else ((hoy - ingreso).days if ingreso else None)
        desde_ingreso = x["dias"] is None and ingreso is not None
        from .stock import product_kind
        # V31: granel y materia prima se manejan en kg; si el artículo no tiene peso por unidad, no se inventa
        kg_u = (p.peso_kg or (1.0 if (p.um or "").upper().startswith("K") or product_kind(p) in ("GR", "MP") else 0)) if p else 0
        kg = round(x["stock"] * kg_u, 1)
        vigentes = [l.fecha_venc for l in ls if l.fecha_venc and l.fecha_venc >= hoy]
        vencidos = [l for l in ls if l.fecha_venc and l.fecha_venc < hoy]
        venc = min(vigentes) if vigentes else None
        dias_venc = (venc - hoy).days if venc else None
        cant_vencida = round(sum(l.cantidad for l in vencidos), 2)
        venc_mas_antiguo = min([l.fecha_venc for l in vencidos] or [None])
        c = cost_per_kg(p) if p else None
        pmin, pmax = _rango_precio(p, kg_u) if p else (None, None)
        quienes = sorted(compradores.get(x["code"], {}).items(), key=lambda t: -t[1])[:3]
        if vencidos and cant_vencida >= x["stock"] - 1e-9:
            reco = (f"Vencido desde el {venc_mas_antiguo:%d/%m/%Y} ({(hoy - venc_mas_antiguo).days} días): no se puede vender "
                    "como vigente. Que Calidad lo evalúe (reproceso, uso en producción, venta como subproducto o baja) y "
                    "confirmar en SAP si el stock y la fecha son correctos.")
        elif vencidos:
            reco = (f"{cant_vencida:g} de {x['stock']:g} ya vencido (desde el {venc_mas_antiguo:%d/%m/%Y}): separarlo para que "
                    f"Calidad lo evalúe" + (f"; lo vigente vence en {dias_venc} días." if dias_venc is not None else "."))
        elif dias_venc is not None and dias_venc <= 60:
            reco = f"Vence en {dias_venc} días: liquidar con precio especial o promoción por volumen esta semana."
        elif quienes:
            reco = "Ofrecer a quienes lo compraron en el último año: " + ", ".join(n for n, _ in quienes) + "."
        elif x["ultima_salida"] is None:
            reco = "Nunca tuvo salida: proponerlo como «producto del mes», muestra comercial o combo con un producto líder."
        else:
            reco = "Incluirlo en la próxima campaña y revisar el precio frente al mercado."
        # V68: en qué almacén está y cuánto en cada uno (con su kg)
        por_alm = defaultdict(float)
        for l in ls:
            por_alm[l.warehouse_code] += l.cantidad or 0
        por_almacen = [{"almacen": a, "cantidad": round(q, 2), "kg": round(q * kg_u, 1) if kg_u else None}
                       for a, q in sorted(por_alm.items(), key=lambda t: -t[1])]
        filas.append(dict(x, dias_sin=dias_sin, duracion=_duracion(dias_sin), kg=kg if kg_u else None, vence=venc,
                          por_almacen=por_almacen,
                          dias_venc=dias_venc, desde_ingreso=desde_ingreso, cant_vencida=cant_vencida,
                          venc_mas_antiguo=venc_mas_antiguo,
                          valor=round(kg * c, 2) if c and kg else None, compradores=quienes, recomendacion=reco,
                          ingreso=ingreso,
                          # V24: valor a precio de venta (el mínimo de las listas vigentes) y al máximo del SKU
                          valor_venta=round(kg * pmin, 2) if pmin and kg else None,
                          valor_max=round(kg * pmax, 2) if pmax and kg else None,
                          precio_min_kg=round(pmin, 3) if pmin else None, precio_max_kg=round(pmax, 3) if pmax else None))
    por_tiempo = sorted(filas, key=lambda f: -(f["dias_sin"] if f["dias_sin"] is not None else 10 ** 6))[:top]
    # A01: la «cantidad» se mide en S/ cuando hay costo cargado; si no, en kg
    por_cantidad = sorted(filas, key=lambda f: (f["valor"] is None, -(f["valor"] if f["valor"] is not None else (f["kg"] or f["stock"]))))[:top]
    for i, f in enumerate(por_tiempo, start=1):
        f["rank_tiempo"] = i
    for i, f in enumerate(por_cantidad, start=1):
        f["rank_cantidad"] = i
    return {"dias": base["dias"], "total": len(filas), "por_tiempo": por_tiempo, "por_cantidad": por_cantidad,
            "kg_total": round(sum(f["kg"] or 0 for f in filas), 1), "sin_peso": sum(1 for f in filas if f["kg"] is None),
            "valor_total": round(sum(f["valor"] or 0 for f in filas), 2), "almacen": ",".join(almacenes),
            "almacenes": almacenes, "por_vencer": por_vencer(lots, hoy, {f["code"] for f in filas}),
            "venta_total": round(sum(f["valor_venta"] or 0 for f in filas), 2),
            "max_total": round(sum(f["valor_max"] or 0 for f in filas), 2)}


def por_vencer(lots, hoy, sin_rotacion=()):
    """V42: stock que vence en los próximos 3 meses (≤ 90 días) y entre 3 y 6 meses (91 a 180 días), por producto,
    en los almacenes elegidos (con o sin rotación; se marca si además no rota)."""
    out = {"3": [], "6": []}
    for code, ls in lots.items():
        tramos = {"3": [], "6": []}
        for l in ls:
            if not l.fecha_venc or l.fecha_venc < hoy:
                continue
            d = (l.fecha_venc - hoy).days
            if d <= 90:
                tramos["3"].append(l)
            elif d <= 180:
                tramos["6"].append(l)
        for k, xs in tramos.items():
            if not xs:
                continue
            p = db().get(Product, code)
            kg_u = (p.peso_kg or (1.0 if (p.um or "").upper().startswith("K") else 0)) if p else 0
            q = round(sum(l.cantidad for l in xs), 2)
            prox = min(l.fecha_venc for l in xs)
            out[k].append({"code": code, "descripcion": p.descripcion if p else "", "cantidad": q,
                           "kg": round(q * kg_u, 1) if kg_u else None, "vence": prox, "dias": (prox - hoy).days,
                           "lotes": sorted({f"{l.lote} · {l.warehouse_code} · {l.fecha_venc:%d/%m/%Y}" for l in xs}),
                           "sin_rotacion": code in sin_rotacion})
    for k in out:
        out[k].sort(key=lambda x: x["vence"])
    return out


def _rango_precio(p, kg_u):
    """V24: (precio mínimo, precio máximo) por kg del SKU en las listas de precios vigentes (todos los canales y la
    lista granel). El mínimo es lo menos a lo que se puede vender; el máximo, el mejor precio de lista del SKU."""
    from ..models import PriceItem
    vals = []
    for it in db().execute(select(PriceItem).where(PriceItem.product_code == p.code, PriceItem.vigente.is_(True))).scalars():
        if it.precio and kg_u:
            vals.append(it.precio / kg_u)
        if it.precio_kg:
            vals.append(it.precio_kg)
        if it.precio_saco and it.kg_saco:
            vals.append(it.precio_saco / it.kg_saco)
    vals = [v for v in vals if v and v > 0]
    return (min(vals), max(vals)) if vals else (None, None)
