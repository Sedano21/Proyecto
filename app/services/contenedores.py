"""V133 (05-dic-2026): informe de recepción de contenedores (formato CP-LOG-001 de Logística).

«Añade este informe y registro al panel de Almacén: debe ser visible y poder ser registrado por los supervisores de
almacén 1560 y 1524, el coordinador de logística, el coordinador de almacén, el asistente de almacén, el jefe de
logística, el jefe de operaciones y gerencias, para que puedan llenar la información y se genere el reporte.»

Secciones del formato: datos de almacén (almacén, responsable, fecha, hora de llegada y de término), datos del producto
(descripción, proveedor, procedencia, lote, calidad, FP, FV, empaques), control de recepción (ticket de pesaje, bultos,
peso del saco vacío, peso neto, bultos no conformes), control de transporte (transporte, contenedor, precinto, tamaño de
carreta), control de la descarga (cuadrilla, tipo, costos, tiempo = término − llegada), control de pesos (muestras con
peso bruto vs. peso ideal = neto + saco vacío: desviación, promedio, conformes y no conformes), referencias gráficas
(fotos) y datos adicionales. El reporte se descarga en Excel con el mismo diseño."""
from datetime import date, datetime

from sqlalchemy import func, select

from ..db import db
from ..models import ContainerReport, Product, Warehouse, now
from .core import BusinessError, audit, has_perm, param

CODIGO, VERSION = "CP- LOG - 001", "Version: 02"
MAX_MUESTRAS = 40


def puede(user):
    return has_perm(user, "contenedores.registrar")


def _f(v):
    t = str(v if v is not None else "").strip().replace(",", ".")
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        raise BusinessError(f"Número no válido: «{v}».") from None


def _d(v):
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise BusinessError(f"Fecha no válida: «{v}».") from None


def _h(v):
    t = str(v or "").strip()[:5]
    if t and (len(t) != 5 or t[2] != ":" or not (t[:2] + t[3:]).isdigit()):
        raise BusinessError(f"Hora no válida: «{v}» (use HH:MM).")
    return t


def _siguiente_numero():
    n = db().execute(select(func.count(ContainerReport.id))).scalar() or 0
    return f"001 - {n + 1:03d}"


PARAM_CLIENTES = "contenedores_clientes"  # V248: clientes añadidos desde este informe (no están en SAP)


def clientes():
    """V248: «el cliente se coloca de manera escrita o de la data de SAP, o se añade si no se encuentra»: los clientes
    del módulo (traídos de SAP) y los añadidos desde este informe. [{nombre, ruc, origen}]"""
    from ..models import Customer
    from .core import param
    out, vistos = [], set()
    for c in db().execute(select(Customer).order_by(Customer.nombre)).scalars():
        n = (c.nombre or "").strip().upper()
        if n and n not in vistos:
            vistos.add(n)
            out.append({"nombre": n, "ruc": c.ruc or "", "origen": "SAP"})
    for n in param(PARAM_CLIENTES, []) or []:
        n = (n or "").strip().upper()
        if n and n not in vistos:
            vistos.add(n)
            out.append({"nombre": n, "ruc": "", "origen": "Añadido"})
    return out


def _cliente(user, texto, agregar=False):
    """V248: el cliente del informe. Si no está entre los de SAP ni entre los añadidos y se marcó «añadir», queda en la
    lista de clientes de contenedores (no se crea un cliente comercial: eso lo hace Comercial con su RUC)."""
    from .core import param, set_param
    t = " ".join((texto or "").replace("·", " ").split()).strip().upper()
    if not t:
        return ""
    if t[:11].isdigit():  # «RUC NOMBRE» elegido de la lista
        t = t[11:].strip() or t
    nombres = {x["nombre"] for x in clientes()}
    if t not in nombres and str(agregar or "") in ("1", "on", "true", "True"):
        lst = list(param(PARAM_CLIENTES, []) or [])
        lst.append(t[:200])
        set_param(PARAM_CLIENTES, sorted(set(lst)), user)
        audit(user, "CONTENEDOR_CLIENTE_AÑADIDO", "ContainerReport", t[:60], {"cliente": t})
    return t[:200]


def guardar(user, datos, fotos=None, r=None):
    """Crea o actualiza el informe. datos: dict (o el formulario) con los campos del formato; muestras como lista de
    pesos brutos (los vacíos se ignoran)."""
    if not puede(user):
        raise BusinessError("El informe de contenedores lo registran Almacén, Logística, Operaciones y Gerencia.")
    g = (lambda k: datos.get(k)) if hasattr(datos, "get") else (lambda k: None)
    gl = (lambda k: datos.getlist(k)) if hasattr(datos, "getlist") else (lambda k: list(datos.get(k) or []))
    fecha = _d(g("fecha"))
    if fecha is None:
        raise BusinessError("Indique la fecha de recepción.")
    wh = (g("warehouse_code") or "").strip()
    if wh and db().get(Warehouse, wh) is None:
        raise BusinessError("Almacén no válido.")
    code = (g("producto") or "").strip().split(" ")[0].upper()
    p = db().get(Product, code) if code else None
    desc = (g("descripcion") or "").strip() or (p.descripcion if p else "")
    if not desc:
        raise BusinessError("Indique el producto (código o descripción).")
    muestras = [x for x in (_f(v) for v in gl("muestra")) if x is not None][:MAX_MUESTRAS]
    if any(x <= 0 for x in muestras):
        raise BusinessError("El peso de cada muestra debe ser mayor que cero.")
    rec = {k: _f(g(k)) for k in ("ticket_kg", "bultos", "peso_saco_vacio", "peso_neto", "bultos_nc")}
    rec["observacion"] = (g("rec_observacion") or "").strip()
    nuevo = r is None
    if nuevo:
        r = ContainerReport(numero=_siguiente_numero(), user_id=user.id, fecha=fecha)
        db().add(r)
    else:
        r.actualizado_por, r.actualizado_ts = user.id, now()
    r.fecha, r.warehouse_code = fecha, wh
    r.responsable = (g("responsable") or "").strip()[:120]
    r.hora_llegada, r.hora_termino = _h(g("hora_llegada")), _h(g("hora_termino"))
    r.product_code = p.code if p else ""
    r.descripcion = desc[:200]
    for k, n in (("proveedor", 160), ("procedencia", 80), ("lote", 60), ("calidad", 60), ("empaque_primario", 80),
                 ("empaque_secundario", 80)):
        setattr(r, k, (g(k) or "").strip()[:n])
    r.fecha_produccion, r.fecha_vencimiento = _d(g("fecha_produccion")), _d(g("fecha_vencimiento"))
    r.cliente = _cliente(user, g("cliente"), g("cliente_agregar"))  # V248
    r.recepcion = rec
    r.transporte = {k: (g(k) or "").strip() for k in ("transporte", "contenedor", "precinto", "tamano")}
    r.transporte["observacion"] = (g("tra_observacion") or "").strip()
    r.descarga = {"cuadrilla": (g("cuadrilla") or "").strip(), "tipo": (g("tipo_descarga") or "").strip(),
                  "costo_ton": _f(g("costo_ton")), "costo_contenedor": _f(g("costo_contenedor")),
                  "observacion": (g("des_observacion") or "").strip()}
    ideal = _f(g("peso_ideal"))
    if ideal is None and rec.get("peso_neto") is not None:
        ideal = round((rec["peso_neto"] or 0) + (rec.get("peso_saco_vacio") or 0), 4)
    r.peso_ideal = ideal
    r.muestras = muestras
    r.referencias = (g("referencias") or "").strip()
    r.datos_adicionales = (g("datos_adicionales") or "").strip()
    quitar = set(gl("quitar_foto"))
    r.fotos = [f for f in (r.fotos or []) if f not in quitar] + [f for f in (fotos or []) if f]
    db().flush()
    audit(user, "CONTENEDOR_INFORME_" + ("REGISTRADO" if nuevo else "EDITADO"), "ContainerReport", r.id,
          {"numero": r.numero, "producto": r.product_code or r.descripcion, "lote": r.lote,
           "contenedor": r.transporte.get("contenedor")})
    return r


def _min(h):
    try:
        return int(h[:2]) * 60 + int(h[3:5])
    except (TypeError, ValueError, IndexError):
        return None


def resumen(r):
    """Control de pesos y tiempo de descarga, como las fórmulas del formato."""
    ms = [float(x) for x in (r.muestras or [])]
    ideal = r.peso_ideal
    n = len(ms)
    prom = round(sum(ms) / n, 3) if n else None
    desv = [round(x - ideal, 3) for x in ms] if ideal is not None else []
    desv_prom = round(sum(desv) / len(desv), 3) if desv else None
    conf = sum(1 for x in ms if ideal is not None and x >= ideal)
    nconf = sum(1 for x in ms if ideal is not None and x < ideal)
    a, b = _min(r.hora_llegada), _min(r.hora_termino)
    minutos = (b - a) if a is not None and b is not None and b >= a else None
    bultos = (r.recepcion or {}).get("bultos")
    return {"n": n, "muestra_pct": round(100.0 * n / bultos, 1) if n and bultos else None,
            "promedio": prom, "promedio_pct": round(100.0 * prom / ideal, 2) if prom and ideal else None,
            "desviacion": desv_prom, "desviacion_pct": round(100.0 * desv_prom / ideal, 3) if desv_prom is not None and ideal else None,
            "conformes": conf, "conformes_pct": round(100.0 * conf / n, 1) if n else None,
            "no_conformes": nconf, "no_conformes_pct": round(100.0 * nconf / n, 1) if n else None,
            "desviaciones": desv, "tiempo_min": minutos,
            "tiempo": f"{minutos // 60:02d}:{minutos % 60:02d}" if minutos is not None else ""}


def listar(desde=None, hasta=None, q="", almacen=""):
    s = select(ContainerReport).order_by(ContainerReport.fecha.desc(), ContainerReport.id.desc())
    if desde:
        s = s.where(ContainerReport.fecha >= desde)
    if hasta:
        s = s.where(ContainerReport.fecha <= hasta)
    if almacen:
        s = s.where(ContainerReport.warehouse_code == almacen)
    filas = list(db().execute(s).scalars())
    qq = (q or "").strip().upper()
    if qq:
        filas = [x for x in filas if qq in " ".join([x.numero, x.product_code, x.descripcion, x.proveedor, x.cliente or "", x.lote,
                                                      (x.transporte or {}).get("contenedor", ""),
                                                      (x.transporte or {}).get("precinto", "")]).upper()]
    return filas


# ------------------------------------------------------------------ reporte en Excel con el diseño del formato
def excel(r, upload_dir, static_dir):
    """El informe en Excel con el mismo diseño del formato CP-LOG-001 (logo, encabezado, secciones, tabla de muestras,
    resumen, fotos y pie con los datos de la empresa)."""
    import io
    import os
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    ws = wb.active
    ws.title = "INFORME_RM"
    fino = Side(style="thin", color="FF000000")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    izq = Alignment(horizontal="left", vertical="center", wrap_text=True)
    gris = PatternFill("solid", fgColor="FFD9D9D9")
    verde = PatternFill("solid", fgColor="FFE2EFDA")
    for col, w in zip("ABCDEFGHI", (2, 22.3, 19.1, 18.6, 21.3, 24.3, 18.1, 9.7, 8.7)):
        ws.column_dimensions[col].width = w

    def celda(ref, val, bold=False, fill=None, al=izq, size=10, fmt=None):
        c = ws[ref]
        c.value = val
        c.font = Font(bold=bold, size=size)
        c.alignment = al
        if fill:
            c.fill = fill
        if fmt:
            c.number_format = fmt
        return c

    def caja(rango):
        for fila in ws[rango]:
            for c in fila:
                c.border = borde

    def titulo(fila, texto, hasta="I"):
        ws.merge_cells(f"B{fila}:{hasta}{fila}")
        celda(f"B{fila}", texto, bold=True, fill=gris, al=centro)
        caja(f"B{fila}:{hasta}{fila}")

    # encabezado: logo, título y datos del formato
    ws.merge_cells("B2:B6")
    ws.merge_cells("C2:G6")
    celda("C2", "INFORME DE RECEPCIÓN DE CONTENEDORES", bold=True, al=centro, size=14)
    for i, t in enumerate((CODIGO, VERSION, "Pagina 1 de 1", f"Fecha: {r.fecha:%d/%m/%Y}", f"N° {r.numero}"), start=2):
        ws.merge_cells(f"H{i}:I{i}")
        celda(f"H{i}", t, al=centro)
    caja("B2:I6")
    logo = os.path.join(static_dir, "img", "logo_corporacion_productiva.png")
    if os.path.exists(logo):
        try:
            im = XLImage(logo)
            im.width, im.height = 150, 70
            ws.add_image(im, "B2")
        except Exception:  # noqa: BLE001 - sin el logo el reporte sale igual
            pass
    # datos de almacén y del producto
    ws.merge_cells("B8:C8")
    celda("B8", "DATOS DE ALMACÉN", bold=True, fill=gris, al=centro)
    ws.merge_cells("E8:I8")
    celda("E8", "DATOS DEL PRODUCTO", bold=True, fill=gris, al=centro)
    w = db().get(Warehouse, r.warehouse_code) if r.warehouse_code else None
    for i, (et, v, fmt) in enumerate((("Almacén de Recepción", (f"ALMACÉN {w.nombre}" if w else r.warehouse_code), None),
                                      ("Responsable de almacén", r.responsable, None), ("Fecha de recepción:", r.fecha, "dd/mm/yyyy"),
                                      ("Hora de llegada:", r.hora_llegada, None), ("Hora de término:", r.hora_termino, None)), start=9):
        celda(f"B{i}", et, bold=True)
        celda(f"C{i}", v, fmt=fmt)
    caja("B8:C13")
    ws.merge_cells("F9:I9")
    celda("E9", "Descripción de Producto", bold=True)
    celda("F9", (f"{r.product_code} · " if r.product_code else "") + r.descripcion)
    pares = ((10, "Proveedor", r.proveedor, "Procedencia", r.procedencia, None),
             (11, "Lote ", r.lote, "Calidad", r.calidad, None),
             (12, "FP", r.fecha_produccion, "FV", r.fecha_vencimiento, "dd/mm/yyyy"),
             (13, "Empaque primario ", r.empaque_primario, "Empaque secundario", r.empaque_secundario, None))
    for fila, a, va, b, vb, fmt in pares:
        celda(f"E{fila}", a, bold=True)
        celda(f"F{fila}", va, fmt=fmt)
        celda(f"G{fila}", b, bold=True)
        ws.merge_cells(f"H{fila}:I{fila}")
        celda(f"H{fila}", vb, fmt=fmt)
    celda("E14", "Cliente", bold=True)  # V248: el cliente del informe (fila libre del formato: no mueve lo demás)
    ws.merge_cells("F14:I14")
    celda("F14", r.cliente or "")
    caja("E8:I14")
    # control de recepción
    rec = r.recepcion or {}
    titulo(15, "CONTROL DE RECEPCIÓN")
    for col, t in zip("BCDEFG", ("TICKET DE PESAJE (KG)", "BULTOS TOTALES", "PESO SACO VACIO (Kg)", "PESO NETO  (Kg)",
                                 "BULTOS - NO CONFORMES", "OBSERVACIÓN")):
        celda(f"{col}16", t, bold=True, al=centro, fill=verde)
    ws.merge_cells("G16:I16")
    ws.merge_cells("G17:I17")
    for col, k in zip("BCDEF", ("ticket_kg", "bultos", "peso_saco_vacio", "peso_neto", "bultos_nc")):
        celda(f"{col}17", rec.get(k), al=centro)
    celda("G17", rec.get("observacion") or "", al=izq)
    caja("B16:I17")
    # control de transporte
    tr = r.transporte or {}
    titulo(19, "CONTROL DE TRANSPORTE")
    ws.merge_cells("B20:C20")
    ws.merge_cells("B21:C21")
    ws.merge_cells("G20:I20")
    ws.merge_cells("G21:I21")
    for col, t in zip("BDEFG", ("TRANSPORTE", "N° DE CONTENEDOR ", "N° DE PRECINTO", "TAMAÑO DE CARRETA", "OBSERVACIÓN")):
        celda(f"{col}20", t, bold=True, al=centro, fill=verde)
    for col, k in zip("BDEFG", ("transporte", "contenedor", "precinto", "tamano", "observacion")):
        celda(f"{col}21", tr.get(k) or "", al=centro)
    caja("B20:I21")
    # control de la descarga
    de = r.descarga or {}
    res = resumen(r)
    titulo(23, "CONTROL DE LA DESCARGA")
    ws.merge_cells("G24:I24")
    ws.merge_cells("G25:I25")
    for col, t in zip("BCDEFG", ("CUADRILLA", "TIPO DE DESCARGA", "COSTO DE DESCARGA POR TONELADA S/.",
                                 "COSTO DE DESCARGA POR CONTENEDOR S/.", "TIEMPO DE DESCARGA ", "OBSERVACIÓN")):
        celda(f"{col}24", t, bold=True, al=centro, fill=verde)
    for col, v in zip("BCDEFG", (de.get("cuadrilla") or "", de.get("tipo") or "", de.get("costo_ton"),
                                 de.get("costo_contenedor"), res["tiempo"], de.get("observacion") or "")):
        celda(f"{col}25", v, al=centro, fmt="#,##0.00" if col in "DE" else None)
    caja("B24:I25")
    # control de pesos: muestras y resumen
    titulo(27, "CONTROL DE PESOS ")
    ws.merge_cells("F29:I29")
    for col, t in zip("BCDEF", ("N° DE MUESTRA", "PESO BRUTO (KG)", "PESO IDEAL  (Kg)", "DESVIACION ", "RESULTADOS")):
        celda(f"{col}29", t, bold=True, al=centro, fill=verde)
    fila = 30
    for i, x in enumerate(r.muestras or [], start=1):
        celda(f"B{fila}", i, al=centro)
        celda(f"C{fila}", x, al=centro, fmt="0.00")
        celda(f"D{fila}", r.peso_ideal, al=centro, fmt="0.00")
        celda(f"E{fila}", res["desviaciones"][i - 1] if res["desviaciones"] else None, al=centro, fmt="0.00")
        caja(f"B{fila}:E{fila}")
        fila += 1
    bloques = (("TAMAÑO DE MUESTRA", "BULTOS", res["n"], "%", res["muestra_pct"]),
               ("PESO PROMEDIO", "KG", res["promedio"], "%", res["promedio_pct"]),
               ("DESVIACIÓN DE PESO", "KG", res["desviacion"], "%", res["desviacion_pct"]),
               ("CONFORME", "BULTOS", res["conformes"], "%", res["conformes_pct"]),
               ("NO CONFORME", "BULTOS", res["no_conformes"], "%", res["no_conformes_pct"]))
    for j, (t, u1, v1, u2, v2) in enumerate(bloques):
        f0 = 32 + 4 * j
        ws.merge_cells(f"G{f0}:G{f0 + 1}")
        celda(f"G{f0}", t, bold=True, al=centro, fill=verde)
        celda(f"H{f0}", u1, bold=True, al=centro)
        celda(f"I{f0}", u2, bold=True, al=centro)
        celda(f"H{f0 + 1}", v1, al=centro)
        celda(f"I{f0 + 1}", v2, al=centro)
        caja(f"G{f0}:I{f0 + 1}")
    # referencias gráficas y datos adicionales
    f1 = max(fila + 1, 51)
    ws.merge_cells(f"B{f1}:F{f1}")
    celda(f"B{f1}", "REFERENCIAS GRÁFICAS DE LAS OBSERVACIONES", bold=True, fill=gris, al=centro)
    ws.merge_cells(f"G{f1}:I{f1}")
    celda(f"G{f1}", "DATOS ADICIONALES", bold=True, fill=gris, al=centro)
    ws.merge_cells(f"B{f1 + 2}:F{f1 + 11}")
    celda(f"B{f1 + 2}", r.referencias or "", al=Alignment(horizontal="left", vertical="top", wrap_text=True))
    ws.merge_cells(f"G{f1 + 2}:I{f1 + 11}")
    celda(f"G{f1 + 2}", r.datos_adicionales or "", al=Alignment(horizontal="left", vertical="top", wrap_text=True))
    caja(f"B{f1}:I{f1 + 11}")
    fila_foto = f1 + 13
    for k, nombre in enumerate([f for f in (r.fotos or []) if f.lower().endswith((".jpg", ".jpeg", ".png"))]):
        ruta = os.path.join(upload_dir, nombre)
        if not os.path.exists(ruta):
            continue
        try:
            im = XLImage(ruta)
        except Exception:  # noqa: BLE001 - imagen dañada: se omite
            continue
        esc = min(220 / max(im.width, 1), 220 / max(im.height, 1), 1)
        im.width, im.height = int(im.width * esc), int(im.height * esc)
        ws.add_image(im, f"{'B' if k % 2 == 0 else 'F'}{fila_foto + 12 * (k // 2)}")
    f2 = fila_foto + 12 * ((len(r.fotos or []) + 1) // 2) + 1
    direccion = param("empresa_direccion", []) or []
    for i, t in enumerate((param("empresa_razon_social", "") or "", f"RUC: {param('empresa_ruc', '') or ''}",
                           " - ".join(direccion) if isinstance(direccion, list) else str(direccion))):
        ws.merge_cells(f"C{f2 + i}:G{f2 + i}")
        celda(f"C{f2 + i}", t, al=centro, size=9)
    ws.print_area = f"A1:I{f2 + 2}"
    ws.page_setup.fitToWidth = 1
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def excel_lista(filas):
    """Relación de informes (una fila por contenedor) para el seguimiento."""
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Contenedores"
    ws.append(["N°", "Fecha", "Almacén", "Responsable", "Producto", "Proveedor", "Procedencia", "Lote", "Contenedor",
               "Precinto", "Ticket (kg)", "Bultos", "Bultos no conformes", "Tiempo de descarga", "Peso promedio (kg)",
               "Conformes", "No conformes", "Cliente"])
    for r in filas:
        res = resumen(r)
        rec, tr = r.recepcion or {}, r.transporte or {}
        ws.append([r.numero, r.fecha, r.warehouse_code, r.responsable, (r.product_code + " " + r.descripcion).strip(),
                   r.proveedor, r.procedencia, r.lote, tr.get("contenedor"), tr.get("precinto"), rec.get("ticket_kg"),
                   rec.get("bultos"), rec.get("bultos_nc"), res["tiempo"], res["promedio"], res["conformes"],
                   res["no_conformes"], r.cliente or ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def nuevo_vacio(user):
    """Valores iniciales del formulario: hoy, el almacén y el nombre de quien registra."""
    return ContainerReport(numero="(nuevo)", fecha=date.today(), responsable=user.nombre,
                           recepcion={k: None for k in ("ticket_kg", "bultos", "peso_saco_vacio", "peso_neto", "bultos_nc")}
                           | {"observacion": ""},
                           transporte={k: "" for k in ("transporte", "contenedor", "precinto", "tamano", "observacion")},
                           descarga={"cuadrilla": "", "tipo": "", "costo_ton": None, "costo_contenedor": None, "observacion": ""},
                           muestras=[], fotos=[], ts=datetime.now(), warehouse_code="", hora_llegada="", hora_termino="",
                           product_code="", descripcion="", proveedor="", procedencia="", lote="", calidad="",
                           empaque_primario="", empaque_secundario="", referencias="", datos_adicionales="")
