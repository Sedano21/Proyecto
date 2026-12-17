"""V88 (01-dic-2026): plan de producción con el formato que Producción ya usa (hoja PROGRAMACION del Excel CONTROL DE
PRODUCCION). Observación: «te he pasado este Excel muchas veces y no me deja subir … solo en la hoja de planificación
es la info que debe verse en planificación de producción porque ellos están acostumbrados a registrarlo».

Diagnóstico: la carga anterior (plan_excel) solo guardaba las filas cuyo producto coincidía con un artículo del maestro
y descartaba el resto («sin producto»); la pantalla no mostraba lo que Producción registra. Ahora:

* Se guardan **todas** las filas de la hoja con sus 16 columnas (FECHA · SEMANA · # OP · LINEA · PROGRAMADO · EJECUTADO ·
  CLIENTE · PLANIFICADO MP-KG · PRESENTACION · U.M · CODIGO · PRODUCTO · PRESENTACION/GRANEL · CANTIDAD/SACOS · DATOS DE
  GRANEL · OBSERVACION), aunque el producto no coincida con el maestro o la línea no se reconozca: esas filas se marcan.
* Al volver a subir el Excel se reemplazan las filas cargadas desde Excel en el rango de fechas del archivo (lo registrado
  a mano en el módulo no se toca).
* Las filas cuyo código (o nombre) coincide con un artículo se enlazan al plan diario (ProductionPlan) para el cumplimiento,
  la capacidad por línea, la receta y los materiales: la cantidad del plan es la del artículo (kg para lo que se vende en
  kilos; unidades = kg planificados ÷ kg por unidad para lo envasado).
* Las celdas con error de Excel (#DIV/0!, #N/A…) se guardan vacías y se informan en la fila."""
import re
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import ProductionPlan, ProductionPlanRow
from .core import BusinessError, audit, has_perm

# (campo, encabezado del Excel, sinónimos normalizados)
COLUMNAS = [
    ("fecha", "FECHA", ("fecha",)),
    ("semana", "SEMANA", ("semana", "sem")),
    ("op", "# OP", ("# op", "op", "n op", "nro op")),
    ("linea", "LINEA", ("linea",)),
    ("programado", "PROGRAMADO", ("programado",)),
    ("ejecutado", "EJECUTADO", ("ejecutado",)),
    ("cliente", "CLIENTE", ("cliente",)),
    ("planificado_kg", "PLANIFICADO MP- KG", ("planificado mp- kg", "planificado mp - kg", "planificado mp-kg",
                                             "planificado mp kg", "planificado kg")),
    ("presentacion", "PRESENTACION", ("presentacion",)),
    ("um", "U.M", ("u.m", "um", "u. m.", "u.m.")),
    ("codigo", "CODIGO", ("codigo",)),
    ("producto", "PRODUCTO", ("producto",)),
    ("presentacion_granel", "PRESENTACION / GRANEL", ("presentacion / granel", "presentacion/granel",
                                                       "presentacion granel")),
    ("cantidad", "CANTIDAD / SACOS", ("cantidad / sacos", "cantidad/sacos", "cantidad sacos", "cantidad")),
    ("datos_granel", "DATOS DE GRANEL", ("datos de granel",)),
    ("observacion", "OBSERVACION", ("observacion", "observaciones")),
]
ENCABEZADOS = [h for _, h, _ in COLUMNAS]
NUMERICOS = ("planificado_kg", "presentacion", "presentacion_granel", "cantidad")
EJECUTADO_OPCIONES = ("", "SI", "NO", "EN COLA", "EN PROCESO", "FINALIZADO", "OBSERVADO")
_ERROR_EXCEL = re.compile(r"^#(DIV/0!|N/A|REF!|VALUE!|NAME\?|NUM!|NULL!)")


def _norm(t):
    from .plan_excel import _norm as n
    return n(t)


def _err(v):
    return isinstance(v, str) and bool(_ERROR_EXCEL.match(v.strip()))


def _encabezado(filas):
    for h, cab in enumerate(filas[:20]):
        cols = {}
        for j, c in enumerate(cab):
            n = _norm(c)
            for k, _, sins in COLUMNAS:
                if n in sins and k not in cols:
                    cols[k] = j
        # el formato de Producción: fecha, línea, producto (o código) y lo programado
        if {"fecha", "linea"} <= set(cols) and ("producto" in cols or "codigo" in cols) and \
                ("planificado_kg" in cols or "cantidad" in cols):
            return h, cols
    return None, {}


def leer(path):
    """Filas de la hoja PROGRAMACION (o PLANIFICACION) tal como están: [{campo: valor, fila, avisos}]."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        hojas = sorted(wb.worksheets, key=lambda w: (0 if _norm(w.title).startswith(("programacion", "planificacion"))
                                                     else 1))
        for ws in hojas:
            filas = [list(r) for r in ws.iter_rows(values_only=True, max_row=6000)]
            h, cols = _encabezado(filas)
            if h is not None:
                return _filas(filas, h, cols), ws.title
    finally:
        wb.close()
    raise BusinessError("No se encontró la hoja de programación: se espera el encabezado FECHA · SEMANA · # OP · LINEA · "
                        "PROGRAMADO · EJECUTADO · CLIENTE · PLANIFICADO MP- KG · … · PRODUCTO · … (hoja «PROGRAMACION»).")


def _filas(filas, h, cols):
    from .plan_excel import _fecha, _num
    out = []
    for i, r in enumerate(filas[h + 1:], start=h + 2):
        x, avisos = {"fila": i}, []
        for k, enc, _ in COLUMNAS:
            v = r[cols[k]] if k in cols and cols[k] < len(r) else None
            if _err(v):
                avisos.append(f"{enc}: celda con error en el Excel ({v.strip()})")
                v = None
            if k == "fecha":
                v = _fecha(v)
            elif k == "semana":
                n = _num(v)
                v = int(n) if n is not None else None
            elif k in NUMERICOS:
                v = _num(v)
            elif k == "programado":
                v = v is True or _norm(v) in ("si", "true", "x", "1", "verdadero")
            elif k == "op":
                n = _num(v)
                v = (str(int(n)) if n is not None and float(n).is_integer() else str(v or "").strip())[:30]
            else:
                v = re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
            x[k] = v
        if not (x["producto"] or x["codigo"] or x["datos_granel"] or x["planificado_kg"] or x["cliente"]):
            continue  # fila vacía o solo con fórmulas sin datos
        x["ejecutado"] = x["ejecutado"].upper()[:30]
        x["avisos"] = avisos
        out.append(x)
    return out


def _resolver(x, por=None):
    """product_code y line_code reconocidos de la fila y los avisos de la fila."""
    from .lineas_prod import problema
    from .plan_excel import _buscar_producto, _linea, _productos
    por = por if por is not None else _productos()
    codigos = set(por.values())
    code = (x.get("codigo") or "").strip().upper().split(" ")[0]
    if code not in codigos:
        um = _norm(x.get("um"))
        # en selección (KG) el producto puede ser el granel; en envasado (UNIDADES) solo el nombre del producto: el
        # granel es lo que se usa, no lo que se genera
        orden = (x.get("datos_granel"), x.get("producto")) if um.startswith("k") and x.get("datos_granel") \
            else (x.get("producto"),)
        code = _buscar_producto(por, *[o for o in orden if o]) or ""
    avisos = [a for a in (x.get("avisos") or []) if not a.startswith(("Producto", "Línea", "La línea"))]
    if not code:
        avisos.append("Producto: el código y el nombre no coinciden con un artículo del maestro (la fila se guarda "
                      "igual; no entra al cumplimiento ni a la capacidad por línea)")
    line = None
    if x.get("linea"):
        try:
            line = _linea(x["linea"])
        except BusinessError:
            avisos.append(f"Línea «{x['linea']}» no reconocida: agréguela en Líneas de producción o registre cómo se "
                          "escribe en el Excel")
    if line and code:
        p = problema(line, code)
        if p:
            avisos.append(p)
    return code, line, avisos


def _cantidad_plan(x, code):
    """Cantidad para el plan diario en la unidad del artículo."""
    from ..models import Product
    from .orders import kg_unidad
    kg = x.get("planificado_kg")
    p = db().get(Product, code)
    if kg:
        k = kg_unidad(p) if p is not None else 0
        if k and k != 1.0:
            return round(kg / k, 3)
        if (p is not None and (p.um or "").upper().startswith("K")) or not x.get("presentacion"):
            return kg
        if _norm(x.get("um")).startswith("u") and x.get("presentacion"):
            return round(kg / x["presentacion"], 3)
        return kg
    return x.get("cantidad") or None


def _enlazar(user, filas, nombre):
    """Crea o actualiza el plan diario de las filas reconocidas. Devuelve (creadas, actualizadas, errores)."""
    from . import production as prod
    junt = {}
    for r in filas:
        if not (r.product_code and r.fecha):
            continue
        q = _cantidad_plan({"planificado_kg": r.planificado_kg, "presentacion": r.presentacion, "um": r.um,
                            "cantidad": r.cantidad}, r.product_code)
        if not q:
            continue
        k = (r.fecha, r.product_code, r.line_code)
        junt.setdefault(k, [0.0, []])
        junt[k][0] += q
        junt[k][1].append(r)
    creadas = actualizadas = 0
    errores = []
    for (f, code, line), (q, rows) in junt.items():
        ref = "; ".join(f"OP {r.op}" if r.op else f"fila {r.fila}" for r in rows if r.op or r.fila)
        try:
            pl = db().execute(select(ProductionPlan).where(
                ProductionPlan.periodo == "DIA", ProductionPlan.fecha == f, ProductionPlan.product_code == code,
                (ProductionPlan.line_code == line) if line else ProductionPlan.line_code.is_(None))
                .order_by(ProductionPlan.id.desc())).scalars().first()
            if pl is None:
                pl = prod.add_plan(user, "DIA", f, code, q, line,
                                   f"Plan semanal (Excel {nombre})".strip() + (f" · {ref}" if ref else ""))
                creadas += 1
            elif abs((pl.cantidad or 0) - q) > 1e-9 and prod.plan_status(pl)[0] != "LIQUIDADO":
                prod.update_plan(user, pl, q, f"Actualizado desde el plan semanal (Excel {nombre})".strip())
                actualizadas += 1
            for r in rows:
                r.plan_id = pl.id
        except BusinessError as e:
            for r in rows:
                r.avisos = list(r.avisos or []) + [f"No entró al plan diario: {e}"]
            errores.append(f"{code} {f:%d/%m/%Y}: {e}")
    return creadas, actualizadas, errores


def _puede(user):
    if not (has_perm(user, "produccion.programar") or has_perm(user, "produccion.liquidar")):
        raise BusinessError("El plan de producción lo registra Producción.")


def importar(user, path, nombre=""):
    """Guarda todas las filas de la hoja y enlaza al plan diario las reconocidas. Devuelve el resumen."""
    _puede(user)
    if str(path).lower().endswith(".pdf"):  # V223: la hoja semanal del Jefe de Producción impresa en PDF
        from .plan_pdf import leer as leer_pdf
        filas, hoja = leer_pdf(path)
    else:
        filas, hoja = leer(path)
    if not filas:
        raise BusinessError("La hoja de programación no tiene filas con datos.")
    fechas = [x["fecha"] for x in filas if x["fecha"]]
    desde, hasta = (min(fechas), max(fechas)) if fechas else (None, None)
    reemplazadas = 0
    if desde:
        for r in db().execute(select(ProductionPlanRow).where(ProductionPlanRow.origen == "EXCEL",
                                                              ProductionPlanRow.fecha >= desde,
                                                              ProductionPlanRow.fecha <= hasta)).scalars():
            db().delete(r)
            reemplazadas += 1
    from .plan_excel import _productos
    por = _productos()
    nuevas = []
    for x in filas:
        code, line, avisos = _resolver(x, por)
        if not x["fecha"]:
            avisos.append("FECHA: la fila no tiene fecha (no entra al plan diario)")
        r = ProductionPlanRow(**{k: x[k] for k, _, _ in COLUMNAS}, product_code=code, line_code=line, avisos=avisos,
                              origen="EXCEL", archivo=(nombre or "")[:200], fila=x["fila"], user_id=user.id)
        db().add(r)
        nuevas.append(r)
    db().flush()
    creadas, actualizadas, errores = _enlazar(user, nuevas, nombre)
    db().flush()
    res = {"hoja": hoja, "filas": len(nuevas), "reemplazadas": reemplazadas, "desde": desde, "hasta": hasta,
           "en_plan": sum(1 for r in nuevas if r.plan_id), "sin_producto": sum(1 for r in nuevas if not r.product_code),
           "linea_no_reconocida": sum(1 for r in nuevas if r.linea and not r.line_code),
           "con_aviso": sum(1 for r in nuevas if r.avisos), "plan_creadas": creadas, "plan_actualizadas": actualizadas,
           "errores": errores}
    try:  # V72: avisar a Almacén qué entregar y a Producción lo que revisar del plan
        from .plan_produccion_v72 import avisar
        if desde:
            avisar(user, max(desde, date.today()), max(hasta, date.today()))
    except Exception:  # noqa: BLE001 - el aviso no impide la carga
        pass
    audit(user, "PLAN_SEMANAL_EXCEL", "ProductionPlanRow", (nombre or "")[:60],
          {k: (v.isoformat() if isinstance(v, date) else v) for k, v in res.items() if k != "errores"}
          | {"errores": errores[:20]})
    return res


def filas(desde=None, hasta=None, linea="", texto=""):
    q = select(ProductionPlanRow)
    if desde:
        q = q.where(ProductionPlanRow.fecha >= desde)
    if hasta:
        q = q.where(ProductionPlanRow.fecha <= hasta)
    out = list(db().execute(q.order_by(ProductionPlanRow.fecha, ProductionPlanRow.fila, ProductionPlanRow.id)).scalars())
    if linea:
        out = [r for r in out if r.line_code == linea or _norm(r.linea) == _norm(linea)]
    if texto:
        t = _norm(texto)
        out = [r for r in out if t in _norm(" ".join(str(getattr(r, k) or "") for k in
                                                     ("op", "cliente", "codigo", "producto", "datos_granel", "linea")))]
    return out


def guardar(user, fila_id, datos, motivo=""):
    """Agrega (fila_id None) o modifica una fila del plan semanal desde el módulo y actualiza su plan diario."""
    from .plan_excel import _fecha, _num
    from . import production as prod
    _puede(user)
    r = db().get(ProductionPlanRow, int(fila_id)) if fila_id else None
    if fila_id and r is None:
        raise BusinessError("La fila no existe.")
    antes = None
    if r is None:
        r = ProductionPlanRow(origen="MANUAL", user_id=user.id, avisos=[])
        db().add(r)
    else:
        antes = {k: (getattr(r, k).isoformat() if isinstance(getattr(r, k), date) else getattr(r, k)) for k, _, _ in COLUMNAS}
    x = {}
    for k, enc, _ in COLUMNAS:
        v = datos.get(k)
        if k == "fecha":
            v = _fecha(v)
        elif k == "semana":
            n = _num(v)
            v = int(n) if n is not None else None
        elif k in NUMERICOS:
            n = _num(v)
            if v not in (None, "") and n is None:
                raise BusinessError(f"{enc}: número inválido ({v}).")
            v = n
        elif k == "programado":
            v = str(v or "").lower() in ("1", "true", "si", "on", "x")
        else:
            v = str(v or "").strip()
        x[k] = v
    if not x["fecha"]:
        raise BusinessError("Indique la FECHA.")
    if not (x["producto"] or x["codigo"]):
        raise BusinessError("Indique el CODIGO o el PRODUCTO.")
    if x["semana"] is None:
        x["semana"] = x["fecha"].isocalendar()[1]
    x["ejecutado"] = x["ejecutado"].upper()[:30]
    for k, v in x.items():
        setattr(r, k, v)
    r.cliente, r.producto, r.datos_granel = r.cliente[:200], r.producto[:250], r.datos_granel[:250]
    r.op, r.linea, r.um, r.codigo = r.op[:30], r.linea[:60], r.um[:20], r.codigo[:30]
    code, line, avisos = _resolver(dict(x, avisos=[]))
    r.product_code, r.line_code, r.avisos = code, line, avisos
    db().flush()
    viejo = db().get(ProductionPlan, r.plan_id) if r.plan_id else None
    if viejo is not None and (viejo.product_code != code or viejo.fecha != r.fecha or viejo.line_code != line):
        # cambió el producto, la fecha o la línea: la entrada anterior se ajusta (o se quita) con el flujo del plan
        otras = [o for o in db().execute(select(ProductionPlanRow).where(ProductionPlanRow.plan_id == viejo.id,
                                                                          ProductionPlanRow.id != r.id)).scalars()]
        if not otras and prod.plan_status(viejo)[0] != "LIQUIDADO":
            prod.update_plan(user, viejo, 0, motivo or "Cambio en el plan semanal")
        r.plan_id = None
    if code and r.fecha:
        _enlazar(user, [r], "módulo")
    audit(user, "PLAN_SEMANAL_" + ("NUEVA" if antes is None else "EDITAR"), "ProductionPlanRow", r.id,
          {"antes": antes, "motivo": motivo, "producto": code, "linea": line})
    return r


def quitar(user, fila_id, motivo=""):
    from . import production as prod
    _puede(user)
    r = db().get(ProductionPlanRow, int(fila_id or 0))
    if r is None:
        raise BusinessError("La fila no existe.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo para quitar la fila.")
    pl = db().get(ProductionPlan, r.plan_id) if r.plan_id else None
    if pl is not None:
        otras = [o for o in db().execute(select(ProductionPlanRow).where(ProductionPlanRow.plan_id == pl.id,
                                                                          ProductionPlanRow.id != r.id)).scalars()]
        if not otras and prod.plan_status(pl)[0] != "LIQUIDADO":
            prod.update_plan(user, pl, 0, motivo)
    audit(user, "PLAN_SEMANAL_QUITAR", "ProductionPlanRow", r.id,
          {"fecha": r.fecha.isoformat() if r.fecha else "", "producto": r.producto, "codigo": r.codigo, "motivo": motivo})
    db().delete(r)
    db().flush()


def excel(rows):
    """El plan en el mismo formato de la hoja PROGRAMACION (para seguir trabajándolo en Excel)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "PROGRAMACION"
    ws.append(ENCABEZADOS + ["CODIGO EN EL SISTEMA", "LINEA EN EL SISTEMA", "AVISOS"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([getattr(r, k) for k, _, _ in COLUMNAS] + [r.product_code, r.line_code or "", " | ".join(r.avisos or [])])
    for c in ws["A"][1:]:
        c.number_format = "DD/MM/YYYY"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def receta(product_code, cantidad):
    """V88: receta (lista de materiales activa) del producto para la cantidad programada: [{componente, descripcion,
    cantidad, um, almacen}]. Vacío si el producto no tiene receta."""
    from ..models import BOMLine
    from .production import active_bom
    v = active_bom()
    if v is None or not product_code:
        return []
    out = []
    for bl in db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == product_code)
                           .order_by(BOMLine.orden, BOMLine.id)).scalars():
        por = (bl.cantidad or 0) / (bl.cantidad_bom or 1)
        out.append({"componente": bl.componente, "descripcion": bl.componente_desc, "por_unidad": por,
                    "cantidad": round(por * (cantidad or 0), 3), "um": bl.um, "almacen": bl.almacen_comp})
    return out


def marcar(user, fila_id, programado, ejecutado, motivo=""):
    """V97: PROGRAMADO (casilla) y EJECUTADO (lista) de una fila, como los marca Producción en su Excel."""
    _puede(user)
    r = db().get(ProductionPlanRow, int(fila_id)) if str(fila_id or "").isdigit() else None
    if r is None:
        raise BusinessError("La fila no existe.")
    ej = str(ejecutado or "").strip().upper()[:30]  # las opciones de la lista o lo que ya traía su Excel
    antes = {"programado": r.programado, "ejecutado": r.ejecutado}
    r.programado = str(programado or "").lower() in ("1", "true", "si", "on", "x")
    r.ejecutado = ej
    audit(user, "PLAN_SEMANAL_MARCAR", "ProductionPlanRow", r.id,
          {"antes": antes, "programado": r.programado, "ejecutado": ej, "motivo": motivo})
    return r


def del_dia(dia):
    """V97: las filas de un día agrupadas por LINEA en el orden en que aparecen en el Excel (como lo llena Producción)."""
    grupos = {}
    for r in filas(dia, dia):
        grupos.setdefault(r.linea or r.line_code or "(sin línea)", []).append(r)
    return [{"linea": k, "filas": v, "kg": sum(x.planificado_kg or 0 for x in v),
             "programadas": sum(1 for x in v if x.programado)} for k, v in grupos.items()]


def monitor_dia(user, partes, dia=None):
    """V98: lo programado HOY en el Excel de Producción frente a los partes del día (monitoreo en tiempo real). Cada día
    muestra su propia programación: al cambiar la fecha se toma la del nuevo día."""
    from .parte import lines_for
    dia = dia or date.today()
    vis = set(lines_for(user))
    por_prod = {}
    for r, l in partes:
        por_prod.setdefault(r.product_code, []).append((r, l))
    grupos = []
    for gr in del_dia(dia):
        filas_g = []
        for x in gr["filas"]:
            if x.line_code and vis and x.line_code not in vis:
                continue
            ps = [(r, l) for r, l in por_prod.get(x.product_code or "", [])
                  if not x.line_code or r.linea == x.line_code] if x.product_code else []
            kg = sum((l.get("salida_kg") or 0) for _, l in ps)
            estados = {r.estado for r, _ in ps}
            if estados & {"EN PROCESO", "PAUSADO"}:
                estado = "EN PROCESO" if "EN PROCESO" in estados else "PAUSADO"
            elif ps:
                estado = "FINALIZADO" if estados <= {"FINALIZADO", "LIQUIDADO", "CERRADO"} else sorted(estados)[0]
            elif x.ejecutado:
                estado = x.ejecutado
            else:
                estado = "PROGRAMADO" if x.programado else "SIN INICIAR"
            filas_g.append({"fila": x, "partes": [r for r, _ in ps], "pares": ps, "kg_producido": kg, "estado": estado,
                            "avance": round(100 * kg / x.planificado_kg, 1) if x.planificado_kg and ps else None})
        if filas_g:
            grupos.append({"linea": gr["linea"], "filas": filas_g,
                           "kg": sum(f["fila"].planificado_kg or 0 for f in filas_g),
                           "iniciadas": sum(1 for f in filas_g if f["partes"])})
    return grupos
