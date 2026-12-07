"""V141 (07-dic-2026): informe de trabajos de externos – estiba (formato CP-LOG-002 de Logística).

«Para la parte de almacén y distribución agrega ese formato, todos los perfiles lo pueden completar: en almacén (todos
los perfiles más jefe de logística y jefe de operaciones), Distribución (asistente de distribución y coordinador de
distribución). En las imágenes puedes ver la lista de desplegables que debe tener cada cosa y cuando se seleccione si es
factura o recibo pueda generar automáticamente lo siguiente: si es factura el costo sin IGV y luego más IGV, y si es
recibo seleccionar si incluye retención por impuesto a la renta o no, y el monto total.»

Campos del formato: 1 fecha de servicio, 2 producto o servicio, 3 cantidad de sacos/paquetes, 4 peso por presentación
(kg), 5 costo por TN, 6 cuadrilla/proveedor, 7 tipo de operación, 8 motivo, 9 almacén, 10 responsable, 11 cliente/
proveedor, 12 total kg (= 3 × 4), 13 total TN (= 12 / 1000), 14 costo neto (= 13 × 5), 15 costo + IGV, 16 estado,
17 número de guía o factura, 18 tipo de documento y 19 observación. Las listas desplegables son parámetros editables
(Configuración); la cuadrilla nueva escrita en «Otros» se agrega sola a su lista."""
from datetime import date, datetime

from sqlalchemy import func, select

from ..db import db
from ..models import EstibaReport, Product, Warehouse, now
from .core import BusinessError, audit, has_perm, param, set_param

CODIGO, VERSION = "CP- LOG - 002", "Version: 01"
TIPOS_DOCUMENTO = ("FACTURA", "RECIBO")
PERMISO = "estibas.registrar"


def puede(user):
    return has_perm(user, PERMISO)


def listas():
    """Opciones de los desplegables del formato (parámetros editables)."""
    return {"costos": [float(x) for x in (param("estibas_costos_tn", []) or []) if _num(x) is not None],
            "cuadrillas": [str(x) for x in (param("estibas_cuadrillas", []) or []) if str(x).strip()],
            "tipos": [str(x) for x in (param("estibas_tipos_operacion", []) or []) if str(x).strip()],
            "motivos": [str(x) for x in (param("estibas_motivos", []) or []) if str(x).strip()],
            "estados": [str(x) for x in (param("estibas_estados", []) or []) if str(x).strip()],
            "documentos": list(TIPOS_DOCUMENTO)}


def _num(v):
    t = str(v if v is not None else "").strip().replace(",", ".")
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _f(v, campo):
    t = str(v if v is not None else "").strip()
    if not t:
        return None
    x = _num(t)
    if x is None:
        raise BusinessError(f"{campo}: número no válido «{v}».")
    if x < 0:
        raise BusinessError(f"{campo}: no puede ser negativo.")
    return x


def _d(v):
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise BusinessError(f"Fecha no válida: «{v}».") from None


def _elegido(g, campo, otro):
    """Valor de un desplegable con la opción «Otros»: si se eligió OTROS, el texto escrito."""
    v = (g(campo) or "").strip()
    if v.upper() in ("OTROS", "__OTRO__"):
        v = (g(otro) or "").strip()
    return v.upper()


def _siguiente_numero():
    n = db().execute(select(func.count(EstibaReport.id))).scalar() or 0
    return f"002 - {n + 1:03d}"


def calculo(r):
    """Totales del formato: kg, TN, costo neto y, según el documento, IGV (factura) o retención de renta (recibo)."""
    kg = round((r.cantidad or 0) * (r.peso_presentacion or 0), 4) if r.cantidad is not None and r.peso_presentacion is not None else None
    tn = round(kg / 1000, 6) if kg is not None else None
    neto = round(tn * r.costo_tn, 2) if tn is not None and r.costo_tn is not None else None
    out = {"kg": kg, "tn": tn, "neto": neto, "igv": None, "retencion": None, "total": neto,
           "etiqueta_total": "Costo total"}
    if neto is None:
        return out
    if r.tipo_documento == "FACTURA":
        out["igv"] = round(neto * (r.igv_pct or 0) / 100, 2)
        out["total"] = round(neto + out["igv"], 2)
        out["etiqueta_total"] = f"Costo + IGV ({r.igv_pct:g} %)"
    elif r.tipo_documento == "RECIBO":
        if r.con_retencion:
            out["retencion"] = round(neto * (r.retencion_pct or 0) / 100, 2)
            out["total"] = round(neto - out["retencion"], 2)
            out["etiqueta_total"] = f"Total a pagar (con retención {r.retencion_pct:g} %)"
        else:
            out["etiqueta_total"] = "Total a pagar (sin retención)"
    return out


def guardar(user, datos, r=None):
    if not puede(user):
        raise BusinessError("El informe de estibas lo registran Almacén, Logística, Operaciones y Distribución.")
    g = (lambda k: datos.get(k)) if hasattr(datos, "get") else (lambda k: None)
    fecha = _d(g("fecha"))
    if fecha is None:
        raise BusinessError("Indique la fecha del servicio.")
    wh = (g("warehouse_code") or "").strip()
    if wh and db().get(Warehouse, wh) is None:
        raise BusinessError("Almacén no válido.")
    texto = (g("producto") or "").strip()
    code = texto.split(" ")[0].upper() if texto else ""
    p = db().get(Product, code) if code else None
    desc = (texto.split("·", 1)[1].strip() if p and "·" in texto else (p.descripcion if p else texto))
    if not desc:
        raise BusinessError("Indique el producto o servicio.")
    cs = (g("costo_tn") or "").strip()
    costo = _f(g("costo_tn_otro"), "Costo por TN") if cs.upper() in ("OTROS", "__OTRO__") else _f(cs, "Costo por TN")
    tipo_doc = (g("tipo_documento") or "").strip().upper()
    if tipo_doc and tipo_doc not in TIPOS_DOCUMENTO:
        raise BusinessError("Tipo de documento no válido (factura o recibo).")
    cuadrilla = _elegido(g, "cuadrilla", "cuadrilla_otro")
    tipo_op = _elegido(g, "tipo_operacion", "tipo_operacion_otro")
    motivo = _elegido(g, "motivo", "motivo_otro")
    estado = (g("estado") or "").strip().upper() or "REGISTRADO"
    nuevo = r is None
    if nuevo:
        r = EstibaReport(numero=_siguiente_numero(), user_id=user.id, fecha=fecha,
                         igv_pct=round(float(param("igv_tasa", 0.18) or 0) * 100, 4),
                         retencion_pct=float(param("estibas_retencion_renta_pct", 8) or 0))
        db().add(r)
    else:
        r.actualizado_por, r.actualizado_ts = user.id, now()
    r.fecha, r.warehouse_code = fecha, wh
    r.product_code, r.descripcion = (p.code if p else ""), desc[:200]
    r.cantidad = _f(g("cantidad"), "Cantidad de sacos o paquetes")
    r.peso_presentacion = _f(g("peso_presentacion"), "Peso por presentación")
    r.costo_tn = costo
    r.cuadrilla, r.tipo_operacion, r.motivo = cuadrilla[:120], tipo_op[:80], motivo[:80]
    r.responsable = (g("responsable") or "").strip()[:120]
    r.cliente_proveedor = (g("cliente_proveedor") or "").strip().upper()[:160]
    r.estado = estado[:20]
    r.documento_numero = (g("documento_numero") or "").strip().upper()[:40]
    r.tipo_documento = tipo_doc
    r.con_retencion = tipo_doc == "RECIBO" and str(g("con_retencion") or "").lower() in ("1", "si", "sí", "on", "true")
    r.observacion = (g("observacion") or "").strip()
    db().flush()
    if cuadrilla and cuadrilla not in [c.upper() for c in listas()["cuadrillas"]]:
        try:  # la cuadrilla nueva queda en la lista para la próxima vez
            set_param("estibas_cuadrillas", listas()["cuadrillas"] + [cuadrilla], user)
        except BusinessError:
            pass
    audit(user, "ESTIBA_INFORME_" + ("REGISTRADO" if nuevo else "EDITADO"), "EstibaReport", r.id,
          {"numero": r.numero, "cuadrilla": r.cuadrilla, "estado": r.estado, "total": calculo(r)["total"]})
    return r


def listar(desde=None, hasta=None, q="", estado="", almacen=""):
    s = select(EstibaReport).order_by(EstibaReport.fecha.desc(), EstibaReport.id.desc())
    if desde:
        s = s.where(EstibaReport.fecha >= desde)
    if hasta:
        s = s.where(EstibaReport.fecha <= hasta)
    if estado:
        s = s.where(EstibaReport.estado == estado)
    if almacen:
        s = s.where(EstibaReport.warehouse_code == almacen)
    filas = list(db().execute(s).scalars())
    qq = (q or "").strip().upper()
    if qq:
        filas = [x for x in filas if qq in " ".join([x.numero, x.product_code, x.descripcion, x.cuadrilla,
                                                      x.cliente_proveedor, x.documento_numero, x.tipo_operacion,
                                                      x.motivo]).upper()]
    return filas


def nuevo_vacio(user):
    return EstibaReport(numero="(nuevo)", fecha=date.today(), responsable=user.nombre, estado="REGISTRADO",
                        product_code="", descripcion="", cantidad=None, peso_presentacion=None, costo_tn=None,
                        cuadrilla="", tipo_operacion="", motivo="", warehouse_code="", cliente_proveedor="",
                        documento_numero="", tipo_documento="", con_retencion=False, observacion="",
                        igv_pct=round(float(param("igv_tasa", 0.18) or 0) * 100, 4),
                        retencion_pct=float(param("estibas_retencion_renta_pct", 8) or 0), ts=datetime.now())


# ------------------------------------------------------------------ reporte en Excel con el diseño del formato
def excel(r, static_dir):
    """El informe en Excel con el diseño del formato CP-LOG-002: encabezado con logo, título y datos del formato, y los
    19 campos en bloques de cuatro con su barra de títulos."""
    import io
    import os
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    ws = wb.active
    ws.title = "ESTIBA"
    fino = Side(style="thin", color="FF000000")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    izq = Alignment(horizontal="left", vertical="center", wrap_text=True)
    azul = PatternFill("solid", fgColor="FF4472C4")
    celeste = PatternFill("solid", fgColor="FFD9E1F2")
    for col, w in zip("ABCDE", (22.1, 40.6, 34.4, 31.9, 11.4)):
        ws.column_dimensions[col].width = w

    def celda(ref, val, bold=False, fill=None, al=centro, color=None, fmt=None, size=10):
        c = ws[ref]
        c.value = val
        c.font = Font(bold=bold, size=size, color=color)
        c.alignment = al
        if fill:
            c.fill = fill
        if fmt:
            c.number_format = fmt
        return c

    ws.merge_cells("A1:A4")
    ws.merge_cells("B1:C4")
    celda("B1", "INFORME DE TRABAJOS DE EXTERNOS - ESTIBA", bold=True, size=12)
    for i, t in enumerate((CODIGO, VERSION, "Pagina 1 de 1", f"Fecha: {r.fecha:%d-%m-%y}"), start=1):
        celda(f"D{i}", t)
    for fila in ws["A1:D4"]:
        for c in fila:
            c.border = borde
    logo = os.path.join(static_dir, "img", "logo_corporacion_productiva.png")
    if os.path.exists(logo):
        try:
            im = XLImage(logo)
            im.width, im.height = 150, 60
            ws.add_image(im, "A1")
        except Exception:  # noqa: BLE001 - sin el logo el reporte sale igual
            pass
    celda("E1", f"N° {r.numero}", size=9)
    c = calculo(r)
    w = db().get(Warehouse, r.warehouse_code) if r.warehouse_code else None
    producto = (f"{r.product_code} · " if r.product_code else "") + (r.descripcion or "")
    if r.tipo_documento == "RECIBO":
        t15 = "15. TOTAL A PAGAR" + (f" (RETENCIÓN {r.retencion_pct:g} %)" if r.con_retencion else " (SIN RETENCIÓN)")
    elif r.tipo_documento == "FACTURA":
        t15 = "15. COSTO * TN + IGV"
    else:
        t15 = "15. COSTO TOTAL"
    bloques = (
        (7, ("1. FECHA DE SERVICIO", "2. DESCRIPCION DE PRODUCTO O SERVICIO", "3. CANTIDAD DE SACOS / PAQUETES",
             "4. PESO POR PRESENTACION (Kg)"), (r.fecha, producto, r.cantidad, r.peso_presentacion),
         ("dd/mm/yyyy", None, "#,##0.##", "#,##0.00"), False),
        (11, ("5. COSTO * TN", "6. CUADRILLA", "7. TIPO DE OPERACION", "8. MOTIVO"),
         (r.costo_tn, r.cuadrilla, r.tipo_operacion, r.motivo), ('"S/ "#,##0.00', None, None, None), True),
        (15, ("9. ALMACEN", "10. RESPONSABLE", "11. CLIENTE/ PROVEEDOR", "12. TOTAL KG"),
         ((w.code if w else r.warehouse_code), r.responsable, r.cliente_proveedor, c["kg"]), (None, None, None, "#,##0.00"), True),
        (19, ("13.TOTAL TN", "14. COSTO * TN NETO", t15, "16. ESTADO"),
         (c["tn"], c["neto"], c["total"], r.estado), ("#,##0.0000", '"S/ "#,##0.00', '"S/ "#,##0.00', None), True),
    )
    for fila, titulos, valores, fmts, barra in bloques:
        for col, t, v, fmt in zip("ABCD", titulos, valores, fmts):
            celda(f"{col}{fila}", t, bold=barra, fill=azul if barra else None, color="FFFFFFFF" if barra else None,
                  al=izq if barra else centro)
            celda(f"{col}{fila + 1}", v, fill=celeste if barra else None, fmt=fmt)
    for col, t in zip("ABC", ("17. NUMERO GUIA/ FACT", "18. TIPO DE DOCUMENTO", "19.  OBSERVACION")):
        celda(f"{col}23", t, bold=True, fill=azul, color="FFFFFFFF", al=izq)
    ws.merge_cells("C23:D23")
    ws.merge_cells("C24:D24")
    detalle = []
    if c["igv"] is not None:
        detalle.append(f"IGV ({r.igv_pct:g} %): S/ {c['igv']:,.2f}")
    if c["retencion"] is not None:
        detalle.append(f"Retención impuesto a la renta ({r.retencion_pct:g} %): S/ {c['retencion']:,.2f}")
    obs = " · ".join(detalle + ([r.observacion] if r.observacion else []))
    celda("A24", r.documento_numero, fill=celeste)
    celda("B24", r.tipo_documento + (" CON RETENCIÓN" if r.con_retencion else ""), fill=celeste)
    celda("C24", obs, fill=celeste, al=izq)
    ws.row_dimensions[24].height = 30 if obs else 15
    direccion = param("empresa_direccion", []) or []
    for i, t in enumerate((param("empresa_razon_social", "") or "", f"RUC: {param('empresa_ruc', '') or ''}",
                           " - ".join(direccion) if isinstance(direccion, list) else str(direccion)), start=33):
        ws.merge_cells(f"B{i}:C{i}")
        celda(f"B{i}", t, size=9)
    ws.print_area = "A1:E35"
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True  # todo el formato en una hoja, como el original
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def excel_lista(filas):
    """Relación de estibas (una fila por servicio) con los mismos 19 campos del formato."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Estibas"
    cab = ["N°", "1. FECHA DE SERVICIO", "2. DESCRIPCION DE PRODUCTO O SERVICIO", "3. CANTIDAD DE SACOS / PAQUETES",
           "4. PESO POR PRESENTACION (Kg)", "5. COSTO * TN", "6. CUADRILLA", "7. TIPO DE OPERACION", "8. MOTIVO",
           "9. ALMACEN", "10. RESPONSABLE", "11. CLIENTE/ PROVEEDOR", "12. TOTAL KG", "13.TOTAL TN", "14. COSTO * TN NETO",
           "IGV", "RETENCIÓN RENTA", "15. TOTAL", "16. ESTADO", "17. NUMERO GUIA/ FACT", "18. TIPO DE DOCUMENTO",
           "19. OBSERVACION"]
    ws.append(cab)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFFFF")
        c.fill = PatternFill("solid", fgColor="FF4472C4")
    for r in filas:
        k = calculo(r)
        ws.append([r.numero, r.fecha, ((r.product_code + " ") if r.product_code else "") + r.descripcion, r.cantidad,
                   r.peso_presentacion, r.costo_tn, r.cuadrilla, r.tipo_operacion, r.motivo, r.warehouse_code,
                   r.responsable, r.cliente_proveedor, k["kg"], k["tn"], k["neto"], k["igv"], k["retencion"], k["total"],
                   r.estado, r.documento_numero, r.tipo_documento + (" CON RETENCIÓN" if r.con_retencion else ""),
                   r.observacion])
        ws.cell(ws.max_row, 2).number_format = "dd/mm/yyyy"
    for col, w in zip("ABCDEFGHIJKLMNOPQRSTUV", (10, 12, 38, 12, 12, 10, 22, 30, 26, 10, 20, 26, 12, 10, 12, 10, 12, 12,
                                                 12, 16, 18, 40)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
