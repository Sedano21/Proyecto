"""V74 (25-nov-2026): pedidos de Calidad.

- Especificaciones por producto: Calidad ve los archivos del producto que ya están en la base de datos (carpeta del
  producto: ficha técnica, especificaciones de calidad y certificados) y sube o actualiza las especificaciones en PDF o
  Excel. Del Excel se muestra la primera hoja en pantalla, para leerla sin descargarla.
- Referencia de los certificados por tipo de producto: la tabla «palabra del producto → norma de referencia» la
  mantiene Calidad (parámetro «referencias_ntp»). El certificado la toma sola.
- Informe de recepción de Calidad en Abastecimiento: compras nacionales (sobre la compra) e importaciones.
- Controles de Calidad en el proceso en tiempo real: la Jefatura, la Supervisión y el Asistente de Calidad registran
  en el parte en curso el parámetro controlado, el valor y si está conforme.
"""
import os
import uuid
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import ImportFollowup, ProductDocument, ProductionReport, PurchaseRequest, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

EXT_ESPEC = (".pdf", ".xlsx", ".xls")
CARPETAS_CALIDAD = {"ESPECIFICACIONES": "Especificaciones de calidad", "FICHA_TECNICA": "Ficha técnica",
                    "CERTIFICADOS": "Certificados"}


def guardar_archivo(fs, upload_dir, prefijo, exts=EXT_ESPEC):
    if fs is None or not getattr(fs, "filename", ""):
        return "", ""
    ext = os.path.splitext(fs.filename)[1].lower()
    if ext not in exts:
        raise BusinessError(f"{fs.filename}: use PDF o Excel ({', '.join(e.strip('.') for e in exts)}).")
    os.makedirs(upload_dir, exist_ok=True)
    name = f"{prefijo}_{uuid.uuid4().hex[:10]}{ext}"
    fs.save(os.path.join(upload_dir, name))
    return name, os.path.basename(fs.filename)[:200]


# ------------------------------------------------------------------ especificaciones por producto
def documentos(product_code):
    """Archivos vigentes del producto en las carpetas que usa Calidad, del más reciente al más antiguo."""
    out = {k: [] for k in CARPETAS_CALIDAD}
    for d in db().execute(select(ProductDocument).where(ProductDocument.product_code == product_code,
                                                        ProductDocument.vigente.is_(True),
                                                        ProductDocument.carpeta.in_(list(CARPETAS_CALIDAD)))
                          .order_by(ProductDocument.ts.desc())).scalars():
        out[d.carpeta].append(d)
    return out


def con_especificacion():
    """Códigos de producto con al menos un archivo de especificación o ficha técnica vigente."""
    return set(db().execute(select(ProductDocument.product_code).where(
        ProductDocument.vigente.is_(True), ProductDocument.carpeta.in_(["ESPECIFICACIONES", "FICHA_TECNICA"]))).scalars())


def subir(user, product, carpeta, archivos, reemplazar=False):
    """archivos: [(archivo_guardado, nombre_original)]. reemplazar=True retira los vigentes de esa carpeta (actualizar)."""
    if not has_perm(user, "calidad.especificaciones"):
        raise BusinessError("Suben o actualizan las especificaciones la Jefatura y la Supervisión de Calidad.")
    if carpeta not in CARPETAS_CALIDAD:
        raise BusinessError("Carpeta no válida.")
    archivos = [a for a in archivos if a and a[0]]
    if not archivos:
        raise BusinessError("Adjunte el archivo (PDF o Excel).")
    retirados = 0
    if reemplazar:
        for d in documentos(product.code)[carpeta]:
            d.vigente = False
            retirados += 1
    nuevos = []
    for arch, nombre in archivos:
        d = ProductDocument(product_code=product.code, carpeta=carpeta, nombre=nombre or arch, archivo=arch, user_id=user.id)
        db().add(d)
        nuevos.append(d)
    db().flush()
    audit(user, "ESPECIFICACION_CALIDAD", "Product", product.code,
          {"carpeta": carpeta, "archivos": [d.archivo for d in nuevos], "reemplazo": retirados})
    return nuevos, retirados


def retirar(user, doc):
    if not has_perm(user, "calidad.especificaciones"):
        raise BusinessError("Retiran archivos la Jefatura y la Supervisión de Calidad.")
    if doc.carpeta not in CARPETAS_CALIDAD:
        raise BusinessError("Ese archivo no es de Calidad.")
    doc.vigente = False
    audit(user, "ESPECIFICACION_RETIRADA", "Product", doc.product_code, {"archivo": doc.archivo})


def vista_excel(path, max_filas=40, max_cols=14):
    """Primera hoja del Excel como tabla (lo que se ve en pantalla). Devuelve (hoja, filas) o (None, [])."""
    if not path or not os.path.exists(path) or not path.lower().endswith((".xlsx", ".xlsm")):
        return None, []
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        filas = []
        for row in ws.iter_rows(max_row=max_filas, max_col=max_cols, values_only=True):
            vals = ["" if v is None else (v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v)) for v in row]
            if any(x.strip() for x in vals):
                filas.append(vals)
        wb.close()
        # quita las columnas vacías del final
        ancho = max((max((i for i, v in enumerate(f) if v.strip()), default=-1) for f in filas), default=-1) + 1
        return ws.title, [f[:ancho] for f in filas]
    except Exception:  # noqa: BLE001 — un Excel dañado no debe romper la pantalla; se descarga igual
        return None, []


# ------------------------------------------------------------------ referencias de los certificados
def referencias():
    return dict(param("referencias_ntp", {}) or {})


def guardar_referencias(user, filas):
    """filas: [(tipo de producto / palabra, referencia)]. Reemplaza la tabla completa."""
    if not has_perm(user, "calidad.certificado_revisar"):
        raise BusinessError("La tabla de referencias la mantiene Calidad (Jefatura o Supervisión).")
    nueva = {}
    for k, v in filas:
        k, v = (k or "").strip().upper(), (v or "").strip()
        if not k and not v:
            continue
        if not k or not v:
            raise BusinessError("Cada fila necesita el tipo de producto y su referencia.")
        if k in nueva:
            raise BusinessError(f"El tipo {k} está repetido.")
        nueva[k] = v
    from .core import set_param
    set_param("referencias_ntp", nueva, user)
    return nueva


# ------------------------------------------------------------------ informe de recepción (compras nacionales)
ESTADOS_RECIBIDA = ("ORDEN_GENERADA", "RECIBIDA", "RECIBIDA_CON_DIFERENCIAS", "RECIBIDA_BAJO_OBSERVACION", "CERRADA")


def compras_para_informe(limite=150):
    return list(db().execute(select(PurchaseRequest).where(PurchaseRequest.estado.in_(ESTADOS_RECIBIDA))
                             .order_by(PurchaseRequest.id.desc()).limit(limite)).scalars())


def importaciones_para_informe(limite=150):
    return list(db().execute(select(ImportFollowup).order_by(ImportFollowup.id.desc()).limit(limite)).scalars())


def informe_compra(pr):
    return (pr.analisis or {}).get("informe_calidad") or {}


def subir_informe_compra(user, pr, archivo, nombre="", nota="", resultado=""):
    if not has_perm(user, "calidad.registrar"):
        raise BusinessError("El informe de recepción lo registra Calidad.")
    if not archivo:
        raise BusinessError("Adjunte el informe (PDF o Excel).")
    resultado = (resultado or "").upper()
    if resultado not in ("", "CONFORME", "NO_CONFORME", "OBSERVADO"):
        raise BusinessError("Resultado no válido.")
    an = dict(pr.analisis or {})
    hist = list(an.get("informes_calidad") or [])
    inf = {"archivo": archivo, "nombre": nombre or archivo, "nota": (nota or "").strip(), "resultado": resultado,
           "user": user.nombre, "ts": now().isoformat(timespec="minutes")}
    hist.append(inf)
    an["informes_calidad"], an["informe_calidad"] = hist, inf
    pr.analisis = an
    alerts.emit("COMPRA_INFORME_CALIDAD", f"Informe de recepción de Calidad: compra #{pr.id} ({pr.product_code})",
                (f"Resultado: {resultado.replace('_', ' ').lower()}. " if resultado else "") + (inf["nota"] or "Informe subido por Calidad."),
                "PurchaseRequest", pr.id, creado_por=user, dedup_key=f"COMPINF:{pr.id}:{inf['ts']}")
    audit(user, "COMPRA_INFORME_CALIDAD", "PurchaseRequest", pr.id, inf)
    return inf


def leer_ingresos(fechas, cantidades):
    """V129: «pueden venir de varias fechas en un solo ingreso»: [(fecha de llegada, cantidad)] del formulario. Cada fecha
    con su cantidad; el lote es el mismo."""
    out = []
    for i in range(max(len(fechas or []), len(cantidades or []))):
        f = str((fechas[i] if i < len(fechas) else "") or "").strip()
        from .quality import sin_guion
        q = str(sin_guion((cantidades[i] if i < len(cantidades) else "") or "")).strip().replace(",", "")
        if not f and not q:
            continue
        if not f or not q:
            raise BusinessError(f"Ingreso {i + 1}: indique la fecha de llegada y la cantidad.")
        try:
            fd = date.fromisoformat(f[:10])
            qn = float(q)
        except ValueError:
            raise BusinessError(f"Ingreso {i + 1}: fecha o cantidad no válida.") from None
        if qn <= 0:
            raise BusinessError(f"Ingreso {i + 1}: la cantidad debe ser mayor que cero.")
        out.append({"fecha": fd.isoformat(), "cantidad": round(qn, 4)})
    return out


def subir_informe_recepcion(user, tipo, archivo, nombre="", proveedor="", producto="", lote="", fecha=None,
                            resultado="", nota="", ingresos=None):
    """V122: Calidad sube un informe de recepción (PDF o Excel) aunque la compra o la importación no esté en la lista
    (p. ej. aún no tiene orden en el módulo). Queda como registro de Calidad del formato que corresponde (recepción de
    MP nacional o de importados), con el archivo adjunto, y se avisa a Compras o a Importaciones."""
    from datetime import date as _date
    from ..models import QualityRecord
    from .quality import FORMATOS
    if not has_perm(user, "calidad.registrar"):
        raise BusinessError("El informe de recepción lo registra Calidad.")
    if not archivo:
        raise BusinessError("Adjunte el informe (PDF o Excel).")
    tipo = (tipo or "NACIONAL").upper()
    if tipo not in ("NACIONAL", "IMPORTACION"):
        raise BusinessError("Indique si es una compra nacional o una importación.")
    resultado = (resultado or "").upper()
    if resultado not in ("", "CONFORME", "NO_CONFORME", "OBSERVADO"):
        raise BusinessError("Resultado no válido.")
    formato = "RECEPCION_IMPORTADO" if tipo == "IMPORTACION" else "RECEPCION_MP"
    code = (producto or "").strip().upper().split(" ")[0]
    from ..models import Product
    ingresos = list(ingresos or [])
    if ingresos and fecha is None:
        fecha = min(date.fromisoformat(x["fecha"]) for x in ingresos)
    rec = QualityRecord(formato=formato, codigo_formato=FORMATOS[formato][0], fecha=fecha or _date.today(),
                        product_code=code if code and db().get(Product, code) else None, lote=(lote or "").strip()[:60],
                        referencia_tipo="COMPRA" if tipo == "NACIONAL" else "IMPORTACION",
                        datos={"informe_subido": {"archivo": archivo, "nombre": nombre or archivo}, "tipo_compra": tipo,
                               "proveedor": (proveedor or "").strip()[:160], "producto_texto": (producto or "").strip()[:200],
                               **({"ingresos": ingresos, "total_ingresos": round(sum(x["cantidad"] for x in ingresos), 4)}
                                  if ingresos else {})},
                        resultado=resultado, observaciones=(nota or "").strip(), user_id=user.id, adjuntos=[archivo])
    db().add(rec)
    db().flush()
    alerts.emit("COMPRA_INFORME_CALIDAD", f"Informe de recepción de Calidad ({'importación' if tipo == 'IMPORTACION' else 'compra nacional'})"
                + (f": {producto}" if producto else ""),
                (f"Proveedor {proveedor}. " if proveedor else "") + (f"Lote {lote}. " if lote else "")
                + (f"Resultado: {resultado.replace('_', ' ').lower()}. " if resultado else "") + ((nota or "").strip() or "Informe subido por Calidad."),
                "QualityRecord", rec.id, creado_por=user, dedup_key=f"INFREC:{rec.id}")
    audit(user, "INFORME_RECEPCION_SUBIDO", "QualityRecord", rec.id, {"tipo": tipo, "archivo": archivo, "proveedor": proveedor})
    return rec


def informes_subidos(limite=50):
    """V122: últimos informes de recepción subidos por Calidad (con o sin compra o importación en el módulo)."""
    from ..models import QualityRecord
    q = (select(QualityRecord).where(QualityRecord.formato.in_(("RECEPCION_MP", "RECEPCION_IMPORTADO")))
         .order_by(QualityRecord.fecha.desc(), QualityRecord.id.desc()).limit(300))
    return [r for r in db().execute(q).scalars() if (r.datos or {}).get("informe_subido")][:limite]


# ------------------------------------------------------------------ controles de Calidad en el proceso
def parametros_sugeridos():
    return list(param("calidad_parametros_proceso", []) or [])


def registrar_control(user, rep, parametro, valor="", conforme=True, observacion="", hora=""):
    if not has_perm(user, "calidad.registrar"):
        raise BusinessError("Registra los controles del proceso Calidad.")
    # V398: «el asistente de calidad no pudo registrar su información porque el parte lo subieron fuera de hora y lo
    # cerraron rápido»: también con el parte ya cerrado (no anulado), con la hora real del control; queda marcado
    if rep.estado == "ANULADO":
        raise BusinessError("El parte está anulado.")
    tarde = rep.estado not in ("EN PROCESO", "PAUSADO", "PROGRAMADO")
    hora = (hora or "").strip()
    if hora:
        from .parte import parse_hora
        hora = parse_hora(hora, "Hora del control")
    parametro = (parametro or "").strip()
    if not parametro:
        raise BusinessError("Indique qué se controló (parámetro).")
    observacion = (observacion or "").strip()
    if not conforme and not observacion:
        raise BusinessError("Indique qué está fuera de lo esperado (no conforme).")
    lst = list(rep.controles_calidad or [])
    c = {"n": len(lst) + 1, "parametro": parametro[:80], "valor": (str(valor or "")).strip()[:60], "conforme": bool(conforme),
         "observacion": observacion[:300], "user": user.nombre, "rol": user.role.nombre if user.role else "",
         "ts": (f"{rep.fecha.isoformat()}T{hora}" if hora else now().isoformat(timespec="minutes"))}
    if tarde or hora:  # V398: registrado después (cuándo se escribió, aparte de la hora del control)
        c["registrado_ts"] = now().isoformat(timespec="minutes")
        c["despues_del_cierre"] = tarde
    lst.append(c)
    rep.controles_calidad = lst
    if not conforme:  # V152: tarea para Producción (Jefe y quien ingresó el parte); Calidad solo reporta
        from .produccion_obs import avisar_control
        avisar_control(user, rep, c)
    audit(user, "CALIDAD_CONTROL_PROCESO", "ProductionReport", rep.id, c)
    return c


# ------------------------------------------------------------------ V102: 4 pesos y ficha de control de calidad de granos
def _num(v):
    from .quality import es_no_aplica
    if es_no_aplica(v):  # V142: «-» = no aplica
        return None
    try:
        return float(str(v).replace(",", ".")) if str(v or "").strip() != "" else None
    except ValueError:
        raise BusinessError(f"Número inválido: {v}") from None


def unidad_peso_defecto(rep):
    """Envasado se pesa en gramos; lo demás en kilos."""
    from .parte import tipo_linea
    return "g" if tipo_linea(rep.linea) == "ENVASADO" else "kg"


def registrar_desde_form(user, rep, f):
    """Control en el proceso desde la pantalla: parámetro/valor o los 4 pesos (en g o kg) como los registra Calidad.
    Los pesos también quedan en el registro REG-CAL-003 (control de pesos) del parte."""
    pesos = [_num(f.get(f"peso{i}")) for i in range(1, 5)]
    conforme = f.get("conforme") != "0"
    if not any(x is not None for x in pesos):
        return registrar_control(user, rep, f.get("parametro", ""), f.get("valor", ""), conforme, f.get("observacion", ""),
                                 f.get("hora", ""))
    unidad = (f.get("unidad") or unidad_peso_defecto(rep)).lower()
    if unidad not in ("g", "kg"):
        raise BusinessError("Unidad de peso no válida (g o kg).")
    if any(x is not None and x <= 0 for x in pesos):
        raise BusinessError("Los pesos deben ser mayores que cero.")
    vals = [x for x in pesos if x is not None]
    prom = round(sum(vals) / len(vals), 3)
    txt = " / ".join(f"{x:g}" for x in vals) + f" {unidad} (promedio {prom:g} {unidad})"
    c = registrar_control(user, rep, (f.get("parametro") or "").strip() or "Peso", txt, conforme, f.get("observacion", ""),
                          f.get("hora", ""))
    lst = list(rep.controles_calidad or [])
    lst[-1] = dict(lst[-1], pesos=pesos, unidad=unidad, promedio=prom,
                   nominal=(rep.presentacion_kg * 1000 if unidad == "g" else rep.presentacion_kg) if rep.presentacion_kg else None)
    rep.controles_calidad = lst
    from . import quality
    from ..models import Product
    prod = db().get(Product, rep.product_code)
    a_kg = (lambda x: round(x / 1000, 6) if unidad == "g" else x)
    datos = {"hora": c["ts"][11:16], "marca": (prod.marca if prod else "") or "", "balanza": f.get("balanza", ""),
             "maquina": rep.maquina or rep.linea, "operario": rep.maquinista or "", "unidad_registrada": unidad,
             "rotulado_conforme": None, "sellado_h_conforme": None, "sellado_v_conforme": None}
    for i, x in enumerate(pesos, 1):
        datos[f"peso{i}"] = a_kg(x) if x is not None else None
    quality.register(user, "CONTROL_PESOS", datos, rep.product_code, rep.lote_pt or rep.lote or "",
                     resultado="CONFORME" if conforme else "NO_CONFORME", observaciones=c["observacion"],
                     referencia_tipo="PARTE", referencia_id=rep.id, fecha=rep.fecha)
    return lst[-1]


# columnas de la ficha CP-FO-CAL-14 en el orden del formato impreso
FICHA_GRANOS_COLS = [("humedad", "Humedad (%)"), ("grano_enfermo", "Grano enfermo (%)"),
                     ("grano_infestado", "Grano infectado (%)"), ("grano_picado", "Grano picado (%)"),
                     ("grano_partido", "Grano partido (%)"), ("grano_cascara", "Grano con cáscara (%)"),
                     ("grano_abierto", "Grano abierto (%)"), ("grano_descascarado", "Grano descascarado (%)"),
                     ("grano_arrugado", "Arrugado y/o chupado (%)"), ("grano_quemado", "Grano quemado (%)"),
                     ("grano_panza_blanca", "Grano panza blanca (%)"), ("total_danado", "Grano dañado (%)"),
                     ("materias_extranas", "Materias extrañas (%)"), ("variedad_contrastante", "Grano contrastante (%)"),
                     ("grano_entero", "Grano entero (%)"), ("grano_germinado", "Grano germinado (%)")]
PROCESOS_FICHA = ("ÓPTICA TRUER", "ÓPTICA CHROMEX", "SELECCIÓN MANUAL", "ENVASADO AUTOMÁTICO", "ENVASADO MANUAL")


def proceso_de(rep):
    """El proceso de la ficha según la línea del parte (se puede cambiar al registrar)."""
    from ..models import ProductionLine
    from .parte import tipo_linea
    ln = db().get(ProductionLine, rep.linea)
    t = f"{rep.linea} {ln.nombre if ln else ''} {rep.maquina or ''}".upper()
    if "TRUER" in t:
        return "ÓPTICA TRUER"
    if "CHROMEX" in t:
        return "ÓPTICA CHROMEX"
    if "MANUAL" in t and tipo_linea(rep.linea) == "ENVASADO":
        return "ENVASADO MANUAL"
    if tipo_linea(rep.linea) == "ENVASADO":
        return "ENVASADO AUTOMÁTICO"
    if "MANUAL" in t:
        return "SELECCIÓN MANUAL"
    return ""


def ficha_granos(rep):
    """Filas de la ficha de control de calidad de granos del parte (registros REG-CAL-014 ligados al parte)."""
    from ..models import QualityRecord
    return list(db().execute(select(QualityRecord).where(QualityRecord.formato == "CONTROL_GRANOS",
                                                         QualityRecord.referencia_tipo == "PARTE",
                                                         QualityRecord.referencia_id == rep.id)
                             .order_by(QualityRecord.id)).scalars())


def ficha_prellenada(rep):
    """Lo que arrastra la ficha: producto/presentación, marca, lote y lugar del parte; la muestra de la fila anterior."""
    from ..models import Product
    p = db().get(Product, rep.product_code)
    filas = ficha_granos(rep)
    ult = filas[-1].datos if filas else {}
    return {"hora": f"{now():%H:%M}", "proceso": ult.get("proceso") or proceso_de(rep),
            "producto": (p.descripcion if p else rep.product_code) or "",
            "marca_calidad": ult.get("marca_calidad") or " ".join(x for x in ((p.marca if p else ""), (p.calidad if p else ""))
                                                                     if x),
            "lote": rep.lote_pt or rep.lote or "", "cantidad_muestra_kg": ult.get("cantidad_muestra_kg") or "",
            "lugar_muestra": ult.get("lugar_muestra") or (rep.maquina or rep.linea)}


def registrar_ficha_granos(user, rep, f):
    if not has_perm(user, "calidad.registrar"):
        raise BusinessError("La ficha de control de calidad de granos la registra Calidad.")
    if rep.estado == "ANULADO":
        raise BusinessError("El parte está anulado.")
    datos = {"proceso": (f.get("proceso") or "").strip()[:40], "hora": (f.get("hora") or f"{now():%H:%M}")[:5],
             "marca_calidad": (f.get("marca_calidad") or "").strip()[:80],
             "cantidad_muestra_kg": _num(f.get("cantidad_muestra_kg")),
             "lugar_muestra": (f.get("lugar_muestra") or "").strip()[:80],
             "producto_presentacion": (f.get("producto") or "").strip()[:200]}
    from .quality import es_no_aplica
    no_aplica = [k for k, _ in FICHA_GRANOS_COLS if es_no_aplica(f.get(k))]  # V142: «-» = no aplica
    for k, _ in FICHA_GRANOS_COLS:
        v = _num(f.get(k))
        if v is not None and not (0 <= v <= 100):
            raise BusinessError(f"{dict(FICHA_GRANOS_COLS)[k]}: debe estar entre 0 y 100.")
        datos[k] = v
    if not any(datos[k] is not None for k, _ in FICHA_GRANOS_COLS) and not no_aplica:
        raise BusinessError("Registre al menos un resultado (humedad o algún grano), o «-» si no aplica.")
    if no_aplica or es_no_aplica(f.get("cantidad_muestra_kg")):
        datos["_no_aplica"] = no_aplica + (["cantidad_muestra_kg"] if es_no_aplica(f.get("cantidad_muestra_kg")) else [])
    from . import quality
    rec = quality.register(user, "CONTROL_GRANOS", datos, rep.product_code, (f.get("lote") or rep.lote_pt or rep.lote or "").strip(),
                           observaciones=(f.get("observacion") or "").strip(), referencia_tipo="PARTE",
                           referencia_id=rep.id, fecha=rep.fecha)
    return rec


def partes_en_curso():
    return list(db().execute(select(ProductionReport).where(ProductionReport.estado.in_(("EN PROCESO", "PAUSADO")))
                             .order_by(ProductionReport.linea)).scalars())


# ------------------------------------------------------------------ certificados: detalle del picking
def picking_de_certificado(c):
    """Lo despachado que corresponde al certificado: lo registrado en el picking (formato de control de despacho) de la
    OV del certificado o, si no tiene OV, del mismo producto y lote. Solo lectura para Calidad."""
    from ..models import PickingRecord, PickingTask, SalesOrderLine, StockLot
    lote = ((c.datos or {}).get("lote") or "").strip()
    if not lote and c.lot_id:
        lot = db().get(StockLot, c.lot_id)
        lote = lot.lote if lot else ""
    q = select(PickingRecord).join(SalesOrderLine, PickingRecord.line_id == SalesOrderLine.id)
    if c.order_id:
        q = q.where(PickingRecord.order_id == c.order_id)
    elif lote:
        q = q.where(PickingRecord.lote == lote, SalesOrderLine.product_code == c.product_code)
    else:
        return {"registros": [], "tareas": [], "lote": lote}
    regs = list(db().execute(q.order_by(PickingRecord.ts.desc()).limit(100)).scalars())
    ids = sorted({r.task_id for r in regs if r.task_id} | set(
        db().execute(select(PickingTask.id).where(PickingTask.order_id == c.order_id)).scalars() if c.order_id else set()))
    tareas = [db().get(PickingTask, i) for i in ids]
    return {"registros": regs, "tareas": [t for t in tareas if t is not None], "lote": lote}


# ------------------------------------------------------------------ V103: Jefatura y Supervisión de Calidad corrigen
def puede_corregir(user, rec=None):
    """V151: «Calidad debería poder modificar sus registros, porque pueden equivocarse»: la Jefatura y la Supervisión
    corrigen cualquier registro; quien lo registró (con permiso de registrar en Calidad) corrige el suyo."""
    if has_perm(user, "calidad.editar_registros"):
        return True
    return rec is not None and rec.user_id == user.id and has_perm(user, "calidad.registrar")


def _puede_editar(user, rec=None):
    if not puede_corregir(user, rec):
        raise BusinessError("Corrigen lo registrado la Jefatura y la Supervisión de Calidad, o quien lo registró.")


def editar_registro(user, rec, f, fotos_nuevas=None):
    """Corrige un registro de Calidad (p. ej. lo que registró el Asistente): datos del formato, resultado, observaciones
    y (V151) fotos: se agregan las nuevas y se quitan las marcadas. Guarda lo anterior en el historial y en auditoría."""
    from . import quality
    _puede_editar(user, rec)
    motivo = (f.get("motivo") or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo de la corrección.")
    if rec.formato not in quality.FORMATOS:
        raise BusinessError("Este registro no se corrige desde aquí.")
    nuevos = quality.parse_form(rec.formato, f)
    antes, cambios = dict(rec.datos or {}), {}
    for k, v in nuevos.items():
        if k == "lineas" or k not in f:
            continue
        if antes.get(k) != v:
            cambios[k] = [antes.get(k), v]
    na_antes = sorted(antes.get("_no_aplica") or [])
    na_ahora = sorted(set(na_antes) - {k for k in nuevos if k in f} | set(nuevos.get("_no_aplica") or []))
    if na_ahora != na_antes:  # V115: «-» (no aplica) en un campo numérico también es un cambio
        cambios["_no_aplica"] = [na_antes, na_ahora]
    datos = dict(antes, **{k: v[1] for k, v in cambios.items()})
    res = (f.get("resultado") or "").strip().upper()
    if res and res != rec.resultado:
        cambios["resultado"] = [rec.resultado, res]
        rec.resultado = res
    obs = f.get("observaciones")
    if obs is not None and obs.strip() != (rec.observaciones or ""):
        cambios["observaciones"] = [rec.observaciones, obs.strip()]
        rec.observaciones = obs.strip()
    quitar = set(f.getlist("quitar_adjunto")) if hasattr(f, "getlist") else set()
    adj_antes = list(rec.adjuntos or [])
    adj = [a for a in adj_antes if a not in quitar] + [a for a in (fotos_nuevas or []) if a]
    if adj != adj_antes:  # V151: agregar o quitar fotos también es una corrección
        cambios["fotos"] = [len(adj_antes), len(adj)]
        rec.adjuntos = adj
    if not cambios:
        raise BusinessError("No hay cambios.")
    datos["_ediciones"] = list(antes.get("_ediciones") or []) + [
        {"user": user.nombre, "ts": now().isoformat(timespec="minutes"), "motivo": motivo[:300],
         "cambios": {k: [str(a), str(b)] for k, (a, b) in cambios.items()}}]
    rec.datos = datos
    audit(user, "CALIDAD_REGISTRO_EDITADO", "QualityRecord", rec.id, {"motivo": motivo, "cambios": list(cambios)})
    return cambios


def eliminar_control(user, rep, n, motivo):
    """V401: «que el supervisor y el jefe de calidad puedan eliminar registros registrando el motivo»: un control de Calidad
    en el proceso del parte. Lo eliminan la Supervisión y la Jefatura de Calidad (mismo permiso que los demás registros
    de Calidad, V262); el control completo queda copiado en la auditoría."""
    from .calidad_eliminar import PERM_APROBAR
    if not has_perm(user, PERM_APROBAR):
        raise BusinessError("Eliminan los controles la Supervisión y la Jefatura de Calidad.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise BusinessError("Indique el motivo para eliminar el control.")
    lst = list(rep.controles_calidad or [])
    x = next((c for c in lst if str(c.get("n")) == str(n)), None)
    if x is None:
        raise BusinessError("Control no encontrado en este parte.")
    rep.controles_calidad = [c for c in lst if c is not x]
    audit(user, "CALIDAD_CONTROL_ELIMINADO", "ProductionReport", rep.id, {"motivo": motivo, "control": x})
    return x


def editar_control(user, rep, n, f):
    """Corrige un control de Calidad en el proceso del parte (parámetro, valor, pesos, resultado u observación)."""
    _puede_editar(user)
    motivo = (f.get("motivo") or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo de la corrección.")
    lst = [dict(x) for x in (rep.controles_calidad or [])]
    c = next((x for x in lst if str(x.get("n")) == str(n)), None)
    if c is None:
        raise BusinessError("Control no encontrado.")
    antes = {k: c.get(k) for k in ("parametro", "valor", "conforme", "observacion", "pesos", "unidad")}
    pesos = [_num(f.get(f"peso{i}")) for i in range(1, 5)]
    if any(x is not None for x in pesos):
        unidad = (f.get("unidad") or c.get("unidad") or unidad_peso_defecto(rep)).lower()
        vals = [x for x in pesos if x is not None]
        prom = round(sum(vals) / len(vals), 3)
        c.update(pesos=pesos, unidad=unidad, promedio=prom,
                 valor=" / ".join(f"{x:g}" for x in vals) + f" {unidad} (promedio {prom:g} {unidad})")
    elif f.get("valor") is not None:
        c["valor"] = f.get("valor", "").strip()[:60]
    if (f.get("parametro") or "").strip():
        c["parametro"] = f["parametro"].strip()[:80]
    if f.get("conforme") in ("0", "1"):
        c["conforme"] = f.get("conforme") == "1"
    if f.get("observacion") is not None:
        c["observacion"] = f.get("observacion", "").strip()[:300]
    if not c["conforme"] and not c["observacion"]:
        raise BusinessError("Indique qué está fuera de lo esperado (no conforme).")
    c["ediciones"] = list(c.get("ediciones") or []) + [{"user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                                                         "motivo": motivo[:300], "antes": antes}]
    rep.controles_calidad = lst
    audit(user, "CALIDAD_CONTROL_EDITADO", "ProductionReport", rep.id, {"n": n, "motivo": motivo, "antes": antes})
    return c


# ------------------------------------------------------------------ V129: lo declarado en la recepción vs. lo ingresado en SAP
def contrastar_ingresos_sap(dias=60):
    """V129: «luego se debe contrastar con lo que el supervisor 1524 ingresa (en SAP) la cantidad real para ver que diga
    la verdad». Para cada informe de recepción con sus ingresos (fecha de llegada y cantidad), se suma lo recibido en SAP
    (entradas de mercancía de compra) del mismo producto en esa fecha (y del mismo proveedor, si se indicó) y se compara.
    Si no coincide (más allá de «recepcion_tolerancia_pct»), alerta al Coordinador y al Jefe de Logística y al Jefe de
    Operaciones. El resultado queda en el informe. Devuelve cuántas diferencias se alertaron."""
    from datetime import timedelta
    from ..models import QualityRecord, SapPurchaseLine
    from .core import param
    import unicodedata

    def _n(t):
        t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
        return "".join(ch for ch in t if ch.isalnum())  # «S.A.C.» = «SAC»
    tol = float(param("recepcion_tolerancia_pct", 1) or 0)
    desde = date.today() - timedelta(days=dias)
    n = 0
    q = select(QualityRecord).where(QualityRecord.formato.in_(("RECEPCION_MP", "RECEPCION_IMPORTADO")),
                                    QualityRecord.fecha >= desde)
    for rec in db().execute(q).scalars():
        d = dict(rec.datos or {})
        ingresos = d.get("ingresos") or []
        if not ingresos or not rec.product_code:
            continue
        prov = _n(d.get("proveedor"))
        filas, cambio = [], False
        for x in ingresos:
            f = date.fromisoformat(x["fecha"])
            sap = [l for l in db().execute(select(SapPurchaseLine).where(
                SapPurchaseLine.tipo == "RECEPCION", SapPurchaseLine.estado != "CANCELADA",
                SapPurchaseLine.product_code == rec.product_code, SapPurchaseLine.fecha == f)).scalars()
                   if not prov or prov in _n(l.proveedor) or (_n(l.proveedor) and _n(l.proveedor) in prov)]
            if not sap:
                filas.append({"fecha": x["fecha"], "declarado": x["cantidad"], "sap": None, "estado": "PENDIENTE_SAP"})
                continue
            q_sap = round(sum(l.cantidad or 0 for l in sap), 4)
            dif = round(x["cantidad"] - q_sap, 4)
            ok = abs(dif) <= abs(q_sap) * tol / 100 + 1e-9
            filas.append({"fecha": x["fecha"], "declarado": x["cantidad"], "sap": q_sap, "diferencia": dif,
                          "documentos": sorted({l.docnum for l in sap if l.docnum}), "estado": "OK" if ok else "DIFERENCIA"})
            if not ok:
                alerts.emit("RECEPCION_DIFERENCIA_SAP",
                            f"Recepción {rec.product_code}{' lote ' + rec.lote if rec.lote else ''} del {f:%d/%m/%Y}: "
                            f"Calidad {x['cantidad']:g} vs SAP {q_sap:g}",
                            f"Informe de recepción #{rec.id} ({'importación' if d.get('tipo_compra') == 'IMPORTACION' else 'compra nacional'}"
                            f"{', ' + d.get('proveedor') if d.get('proveedor') else ''}): Calidad declara {x['cantidad']:g} y en SAP "
                            f"se ingresó {q_sap:g} (diferencia {dif:+g}; entradas "
                            f"{', '.join(sorted({l.docnum for l in sap if l.docnum})) or '-'}). Revise cuál es la cantidad real.",
                            "QualityRecord", rec.id, dedup_key=f"RECEP_SAP:{rec.id}:{x['fecha']}:{q_sap:g}:{x['cantidad']:g}")
                n += 1
        if filas != d.get("contraste_sap"):
            d["contraste_sap"] = filas
            rec.datos = d
            cambio = True
        if cambio:
            audit(None, "RECEPCION_CONTRASTE_SAP", "QualityRecord", rec.id, {"contraste": filas})
    return n
