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


def lineas_de(r):
    """V144: las mercaderías del servicio (los informes anteriores tienen una sola, en los campos del formato)."""
    if r.lineas:
        return [dict(x) for x in r.lineas]
    if r.descripcion or r.product_code or r.cantidad is not None:
        return [{"product_code": r.product_code or "", "descripcion": r.descripcion or "", "cantidad": r.cantidad,
                 "peso_presentacion": r.peso_presentacion}]
    return []


def kg_linea(x):
    c, p = x.get("cantidad"), x.get("peso_presentacion")
    return round(c * p, 4) if c is not None and p is not None else None


def calculo(r):
    """Totales del formato: kg (suma de cantidad × peso de cada mercadería), TN, costo neto y, según el documento, IGV
    (factura) o retención de renta (recibo)."""
    kgs = [kg_linea(x) for x in lineas_de(r)]
    kg = round(sum(k for k in kgs if k is not None), 4) if any(k is not None for k in kgs) else None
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
    gl = (lambda k: datos.getlist(k)) if hasattr(datos, "getlist") else (lambda k: list(datos.get(k) or []) if isinstance(datos.get(k), list) else [datos.get(k)])
    prods, cants, pesos = gl("producto"), gl("cantidad"), gl("peso_presentacion")
    lineas = []
    for i in range(max(len(prods), len(cants), len(pesos))):  # V144: varias mercaderías, cada una con cantidad y peso
        texto = str((prods[i] if i < len(prods) else "") or "").strip()
        cant = _f(cants[i] if i < len(cants) else None, f"Mercadería {i + 1}: cantidad de sacos o paquetes")
        peso = _f(pesos[i] if i < len(pesos) else None, f"Mercadería {i + 1}: peso por presentación")
        if not texto and cant is None and peso is None:
            continue
        if not texto:
            raise BusinessError(f"Mercadería {i + 1}: indique el producto o servicio.")
        code = texto.split(" ")[0].upper()
        p = db().get(Product, code)
        desc = (texto.split("·", 1)[1].strip() if p and "·" in texto else (p.descripcion if p else texto))
        lineas.append({"product_code": p.code if p else "", "descripcion": desc[:200], "cantidad": cant,
                       "peso_presentacion": peso})
    if not lineas:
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
    r.lineas = lineas
    r.product_code, r.descripcion = lineas[0]["product_code"], lineas[0]["descripcion"]
    r.cantidad, r.peso_presentacion = lineas[0]["cantidad"], lineas[0]["peso_presentacion"]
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
        filas = [x for x in filas if qq in " ".join([x.numero, x.cuadrilla, " ".join(
                     f"{y.get('product_code', '')} {y.get('descripcion', '')}" for y in lineas_de(x)),
                                                      x.cliente_proveedor, x.documento_numero, x.tipo_operacion,
                                                      x.motivo]).upper()]
    return filas


def nuevo_vacio(user):
    return EstibaReport(numero="(nuevo)", fecha=date.today(), responsable=user.nombre, estado="REGISTRADO",
                        product_code="", descripcion="", cantidad=None, peso_presentacion=None, costo_tn=None, lineas=[],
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

    ws.merge_cells("A1:A5")
    ws.merge_cells("B1:C5")
    celda("B1", "INFORME DE TRABAJOS DE EXTERNOS - ESTIBA", bold=True, size=12)
    for i, t in enumerate((CODIGO, VERSION, "Pagina 1 de 1", f"Fecha: {r.fecha:%d-%m-%y}"), start=1):
        celda(f"D{i}", t)
    celda("D5", f"N° {r.numero}", bold=True, color="FFC00000")  # V149: el N° en rojo dentro del recuadro
    for fila in ws["A1:D5"]:
        for c in fila:
            c.border = borde
    logo = os.path.join(static_dir, "img", "logo_corporacion_productiva_formato.png")
    if not os.path.exists(logo):
        logo = os.path.join(static_dir, "img", "logo_corporacion_productiva.png")
    if os.path.exists(logo):
        try:
            im = XLImage(logo)
            im.width, im.height = 150, 58
            ws.add_image(im, "A2")
        except Exception:  # noqa: BLE001 - sin el logo el reporte sale igual
            pass
    c = calculo(r)
    w = db().get(Warehouse, r.warehouse_code) if r.warehouse_code else None
    lins = lineas_de(r) or [{}]
    extra = len(lins) - 1  # V144: una fila por mercadería; lo de abajo baja esas filas
    if r.tipo_documento == "RECIBO":
        t15 = "15. TOTAL A PAGAR" + (f" (RETENCIÓN {r.retencion_pct:g} %)" if r.con_retencion else " (SIN RETENCIÓN)")
    elif r.tipo_documento == "FACTURA":
        t15 = "15. COSTO * TN + IGV"
    else:
        t15 = "15. COSTO TOTAL"
    for col, t in zip("ABCD", ("1. FECHA DE SERVICIO", "2. DESCRIPCION DE PRODUCTO O SERVICIO",
                               "3. CANTIDAD DE SACOS / PAQUETES", "4. PESO POR PRESENTACION (Kg)")):
        celda(f"{col}7", t, bold=True, fill=azul, color="FFFFFFFF", al=izq)  # V149: con su barra azul
    for i, x in enumerate(lins):
        prod = (f"{x.get('product_code')} · " if x.get("product_code") else "") + (x.get("descripcion") or "")
        celda(f"A{8 + i}", r.fecha if i == 0 else None, fmt="dd/mm/yyyy", fill=celeste)
        celda(f"B{8 + i}", prod, fill=celeste)
        celda(f"C{8 + i}", x.get("cantidad"), fmt="#,##0.##", fill=celeste)
        celda(f"D{8 + i}", x.get("peso_presentacion"), fmt="#,##0.00", fill=celeste)
    bloques = (
        (11, ("5. COSTO * TN", "6. CUADRILLA", "7. TIPO DE OPERACION", "8. MOTIVO"),
         (r.costo_tn, r.cuadrilla, r.tipo_operacion, r.motivo), ('"S/ "#,##0.00', None, None, None), True),
        (15, ("9. ALMACEN", "10. RESPONSABLE", "11. CLIENTE/ PROVEEDOR", "12. TOTAL KG"),
         ((w.code if w else r.warehouse_code), r.responsable, r.cliente_proveedor, c["kg"]), (None, None, None, "#,##0.00"), True),
        (19, ("13.TOTAL TN", "14. COSTO * TN NETO", t15, "16. ESTADO"),
         (c["tn"], c["neto"], c["total"], r.estado), ("#,##0.0000", '"S/ "#,##0.00', '"S/ "#,##0.00', None), True),
    )
    for fila, titulos, valores, fmts, barra in bloques:
        fila += extra
        for col, t, v, fmt in zip("ABCD", titulos, valores, fmts):
            celda(f"{col}{fila}", t, bold=barra, fill=azul if barra else None, color="FFFFFFFF" if barra else None,
                  al=izq if barra else centro)
            celda(f"{col}{fila + 1}", v, fill=celeste if barra else None, fmt=fmt)
    f23, f24 = 23 + extra, 24 + extra
    for col, t in zip("ABC", ("17. NUMERO GUIA/ FACT", "18. TIPO DE DOCUMENTO", "19.  OBSERVACION")):
        celda(f"{col}{f23}", t, bold=True, fill=azul, color="FFFFFFFF", al=izq)
    ws.merge_cells(f"C{f23}:D{f23}")
    ws.merge_cells(f"C{f24}:D{f24}")
    detalle = []
    if c["igv"] is not None:
        detalle.append(f"IGV ({r.igv_pct:g} %): S/ {c['igv']:,.2f}")
    if c["retencion"] is not None:
        detalle.append(f"Retención impuesto a la renta ({r.retencion_pct:g} %): S/ {c['retencion']:,.2f}")
    obs = " · ".join(detalle + ([r.observacion] if r.observacion else []))
    celda(f"A{f24}", r.documento_numero, fill=celeste)
    celda(f"B{f24}", r.tipo_documento + (" CON RETENCIÓN" if r.con_retencion else ""), fill=celeste)
    celda(f"C{f24}", obs, fill=celeste, al=izq)
    ws.row_dimensions[f24].height = 30 if obs else 15
    direccion = param("empresa_direccion", []) or []
    for i, t in enumerate((param("empresa_razon_social", "") or "", f"RUC: {param('empresa_ruc', '') or ''}",
                           " - ".join(direccion) if isinstance(direccion, list) else str(direccion)), start=33 + extra):
        ws.merge_cells(f"B{i}:C{i}")
        celda(f"B{i}", t, size=9)
    for nombre, ancla in (("logo_cosecha_andina.png", f"A{32 + extra}"), ("logo_cantaclaro.png", f"D{32 + extra}")):
        ruta = os.path.join(static_dir, "img", nombre)  # V149: logos del pie, como el formato
        if os.path.exists(ruta):
            try:
                im = XLImage(ruta)
                esc = 70 / max(im.height, 1)
                im.width, im.height = int(im.width * esc), 70
                ws.add_image(im, ancla)
            except Exception:  # noqa: BLE001 - sin el logo el reporte sale igual
                pass
    ws.print_area = f"A1:D{36 + extra}"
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
        ls = lineas_de(r)
        ws.append([r.numero, r.fecha, "; ".join(((x.get("product_code") + " ") if x.get("product_code") else "")
                                               + (x.get("descripcion") or "") for x in ls),
                   sum(x.get("cantidad") or 0 for x in ls), ls[0].get("peso_presentacion") if len(ls) == 1 else None,
                   r.costo_tn, r.cuadrilla, r.tipo_operacion, r.motivo, r.warehouse_code,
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


def pdf(r, static_dir):
    """V144: «debe poder exportarse en PDF también»: el informe en PDF con el diseño del formato CP-LOG-002 (logo,
    título, recuadro del código, bloques con su barra azul y pie con los datos de la empresa)."""
    import os
    from fpdf import FPDF
    doc = FPDF(orientation="L", unit="mm", format="A4")
    doc.set_auto_page_break(True, margin=10)
    doc.set_margins(12, 10, 12)
    fuente, uni = "Helvetica", False
    for d in (os.path.join(static_dir, "fonts"), "/usr/share/fonts/truetype/dejavu"):
        a, b = os.path.join(d, "DejaVuSans.ttf"), os.path.join(d, "DejaVuSans-Bold.ttf")
        if os.path.exists(a) and os.path.exists(b):
            doc.add_font("DejaVu", "", a)
            doc.add_font("DejaVu", "B", b)
            fuente, uni = "DejaVu", True
            break

    def t(x):
        x = "" if x is None else str(x)
        return x if uni else x.encode("latin-1", "replace").decode("latin-1")

    def num(v, f="{:,.2f}"):
        return "" if v is None else f.format(v)

    doc.add_page()
    W = doc.w - 24
    cw = [W * 0.17, W * 0.33, W * 0.27, W * 0.23]
    x0, y0, alto_cab = 12, 10, 30
    # V149: encabezado como el formato: logo | título | código, versión, página, fecha y N° (en rojo), todo en recuadro
    doc.set_draw_color(0, 0, 0)
    doc.rect(x0, y0, cw[0], alto_cab)
    doc.rect(x0 + cw[0], y0, cw[1] + cw[2], alto_cab)
    logo = os.path.join(static_dir, "img", "logo_corporacion_productiva_formato.png")
    if not os.path.exists(logo):
        logo = os.path.join(static_dir, "img", "logo_corporacion_productiva.png")
    if os.path.exists(logo):
        try:
            doc.image(logo, x=x0 + 3, y=y0 + 7, w=cw[0] - 6)
        except Exception:  # noqa: BLE001 - sin el logo el PDF sale igual
            pass
    doc.set_font(fuente, "B", 12)
    doc.set_xy(x0 + cw[0], y0)
    doc.cell(cw[1] + cw[2], alto_cab, t("INFORME DE TRABAJOS DE EXTERNOS - ESTIBA"), align="C")
    for i, txt in enumerate((CODIGO, VERSION, "Pagina 1 de 1", f"Fecha: {r.fecha:%d-%m-%y}", f"N° {r.numero}")):
        doc.set_xy(x0 + cw[0] + cw[1] + cw[2], y0 + 6 * i)
        if i == 4:
            doc.set_font(fuente, "B", 9)
            doc.set_text_color(192, 0, 0)
        else:
            doc.set_font(fuente, "", 9)
        doc.cell(cw[3], 6, t(txt), border=1, align="C")
        doc.set_text_color(0, 0, 0)
    c = calculo(r)
    lins = lineas_de(r) or [{}]

    def fila(valores, titulo=False, fondo=None, alto=7, alinear="C"):
        doc.set_font(fuente, "B" if titulo else "", 8.5)
        if titulo:
            doc.set_fill_color(68, 114, 196)
            doc.set_text_color(255, 255, 255)
        elif fondo:
            doc.set_fill_color(*fondo)
            doc.set_text_color(0, 0, 0)
        else:
            doc.set_text_color(0, 0, 0)
        x = x0
        y = doc.get_y()
        for w, v in zip(cw, valores):
            doc.set_xy(x, y)
            doc.cell(w, alto, t(v), fill=bool(titulo or fondo), align="L" if titulo else alinear)
            x += w
        doc.set_xy(x0, y + alto)

    celeste = (217, 225, 242)
    doc.set_y(y0 + alto_cab + 8)
    fila(("1. FECHA DE SERVICIO", "2. DESCRIPCION DE PRODUCTO O SERVICIO", "3. CANTIDAD DE SACOS / PAQUETES",
          "4. PESO POR PRESENTACION (Kg)"), titulo=True)  # V149: con su barra azul, como el formato
    for i, x in enumerate(lins):
        prod = ((x.get("product_code") + " · ") if x.get("product_code") else "") + (x.get("descripcion") or "")
        fila((f"{r.fecha:%d/%m/%Y}" if i == 0 else "", prod[:70], num(x.get("cantidad"), "{:,.10g}"),
              num(x.get("peso_presentacion"))), fondo=celeste)
    w = db().get(Warehouse, r.warehouse_code) if r.warehouse_code else None
    if r.tipo_documento == "RECIBO":
        t15 = "15. TOTAL A PAGAR" + (f" (RET. {r.retencion_pct:g} %)" if r.con_retencion else " (SIN RET.)")
    elif r.tipo_documento == "FACTURA":
        t15 = "15. COSTO * TN + IGV"
    else:
        t15 = "15. COSTO TOTAL"
    for titulos, valores in (
            (("5. COSTO * TN", "6. CUADRILLA", "7. TIPO DE OPERACION", "8. MOTIVO"),
             ("S/ " + num(r.costo_tn) if r.costo_tn is not None else "", r.cuadrilla, r.tipo_operacion, r.motivo)),
            (("9. ALMACEN", "10. RESPONSABLE", "11. CLIENTE/ PROVEEDOR", "12. TOTAL KG"),
             (w.code if w else r.warehouse_code, r.responsable, r.cliente_proveedor, num(c["kg"]))),
            (("13.TOTAL TN", "14. COSTO * TN NETO", t15, "16. ESTADO"),
             (num(c["tn"], "{:,.4f}"), "S/ " + num(c["neto"]) if c["neto"] is not None else "",
              "S/ " + num(c["total"]) if c["total"] is not None else "", r.estado))):
        doc.ln(5)
        fila(titulos, titulo=True)
        fila(valores, fondo=celeste)
    doc.ln(5)
    detalle = []
    if c["igv"] is not None:
        detalle.append(f"IGV ({r.igv_pct:g} %): S/ {c['igv']:,.2f}")
    if c["retencion"] is not None:
        detalle.append(f"Retención impuesto a la renta ({r.retencion_pct:g} %): S/ {c['retencion']:,.2f}")
    obs = " · ".join(detalle + ([r.observacion] if r.observacion else []))
    doc.set_font(fuente, "B", 8.5)
    doc.set_fill_color(68, 114, 196)
    doc.set_text_color(255, 255, 255)
    y = doc.get_y()
    for x, w_, txt in ((x0, cw[0], "17. NUMERO GUIA/ FACT"), (x0 + cw[0], cw[1], "18. TIPO DE DOCUMENTO"),
                       (x0 + cw[0] + cw[1], cw[2] + cw[3], "19.  OBSERVACION")):
        doc.set_xy(x, y)
        doc.cell(w_, 7, t(txt), fill=True)
    doc.set_text_color(0, 0, 0)
    doc.set_fill_color(*celeste)
    doc.set_font(fuente, "", 8.5)
    y += 7
    doc.set_xy(x0, y)
    doc.cell(cw[0], 7, t(r.documento_numero), fill=True, align="C")
    doc.cell(cw[1], 7, t(r.tipo_documento + (" CON RETENCIÓN" if r.con_retencion else "")), fill=True, align="C")
    doc.multi_cell(cw[2] + cw[3], 7, t(obs), fill=True)
    direccion = param("empresa_direccion", []) or []
    y_pie = max(doc.get_y() + 14, doc.h - 36)
    # V149: pie como el formato: logo de Cosecha Andina a la izquierda y de Cantaclaro a la derecha
    for nombre, izquierda in (("logo_cosecha_andina.png", True), ("logo_cantaclaro.png", False)):
        ruta = os.path.join(static_dir, "img", nombre)
        if os.path.exists(ruta):
            try:
                from PIL import Image as _Img
                with _Img.open(ruta) as _im:
                    ancho = min(40, 22 * _im.width / max(_im.height, 1))  # 22 mm de alto, máx. 40 mm de ancho
                alto = ancho * _im.height / max(_im.width, 1)
                doc.image(ruta, x=x0 + 2 if izquierda else x0 + W - ancho - 2, y=y_pie - 2, w=ancho, h=alto)
            except Exception:  # noqa: BLE001 - sin el logo el PDF sale igual
                pass
    doc.set_y(y_pie + 6)
    doc.set_font(fuente, "", 8)
    for txt in (param("empresa_razon_social", "") or "", f"RUC: {param('empresa_ruc', '') or ''}",
                " - ".join(direccion) if isinstance(direccion, list) else str(direccion)):
        doc.cell(W, 4.5, t(txt), align="C", new_x="LMARGIN", new_y="NEXT")
    return bytes(doc.output())


def pdf_lista(filas):
    """V144: relación de estibas en PDF."""
    from .pdfreport import table_pdf
    cols = ["N°", "Fecha", "Producto o servicio", "Cuadrilla", "Operación", "Motivo", "TN", "Documento", "Total S/", "Estado"]
    out = []
    for r in filas:
        k = calculo(r)
        out.append([r.numero, f"{r.fecha:%d/%m/%Y}", "; ".join(x.get("descripcion") or "" for x in lineas_de(r)),
                    r.cuadrilla, r.tipo_operacion, r.motivo, f"{k['tn']:,.3f}" if k["tn"] is not None else "",
                    (r.tipo_documento + (" con ret." if r.con_retencion else "") + (f" {r.documento_numero}" if r.documento_numero else "")).strip(),
                    f"{k['total']:,.2f}" if k["total"] is not None else "", r.estado])
    return table_pdf("Informe de estibas (trabajos de externos) - CP-LOG-002", cols, out)
