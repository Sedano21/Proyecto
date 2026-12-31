"""Parte de producción en línea (ronda 23-oct-2026), como el control de producción de cada línea:
iniciar (con EAN y lote de MP) → pausar / reanudar con causa de una lista fija y foto opcional → finalizar con pallets,
defectos y colaboradores. El sistema calcula total de unidades, kg de MP, peso promedio, desviación de peso, % de
rendimiento y desmedro, horas efectivas, velocidad y el OEE (modelo OEE de Producción):

  TD = tiempo planificado – paros planificados (refrigerio, mantenimiento preventivo, reuniones)
  TP = TD – tiempo muerto;  CP = TP × velocidad nominal;  PR = producción real;  PB = PR – defectuosos
  Disponibilidad = TP / TD;  Rendimiento = PR / CP;  Calidad = PB / PR;  OEE = D × R × C

Desviación en selección (Cimbria, Truer): % rendimiento + % desmedro – 100. En envasado: (peso promedio – presentación) /
presentación y los kg entregados de más."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Product, ProductGTIN, ProductionReport, now
from . import alerts
from .core import BusinessError, audit, has_perm, param, user_scope

ESTADOS_PARTE = ["PROGRAMADO", "EN PROCESO", "PAUSADO", "PENDIENTE", "LIQUIDADO", "LIQ. EXT. PENDIENTE", "LIQ. EXT. LIQUIDADO",
                 "REPROCESO", "REENVASADO", "BLOQUEADO", "ANULADO"]
LINEA_COMBINADA = "R1+R2"  # V113: opción «RAUMAK 1 y 2» del nuevo parte (se registra un parte por línea)
# V277: o UN SOLO parte para las dos máquinas, en la línea propia «RAUMAK 1 y 2» (código R1+R2)
LINEAS_ENVASADO = ("R1", "R2", "R3", "ENV_MANUAL", LINEA_COMBINADA)


def _lineas_validas(PRODUCTION_LINES):
    cods = {c for c, _, _ in PRODUCTION_LINES}
    if "R1" in cods and "R2" in cods:
        cods.add(LINEA_COMBINADA)  # V277: parte único de RAUMAK 1 y 2
    return cods


def tipo_linea(linea):
    if linea in LINEAS_ENVASADO:
        return "ENVASADO"
    from .lineas_prod import de_envasado  # V88: líneas nuevas de envasado agregadas en el módulo
    return "ENVASADO" if linea in de_envasado() else "SELECCION"


def lines_for(user):
    """Líneas que ve el usuario. V277: con RAUMAK 1 y RAUMAK 2 también ve los partes únicos «RAUMAK 1 y 2» (R1+R2)."""
    ls = _lines_for(user)
    if "R1" in ls and "R2" in ls and LINEA_COMBINADA not in ls:
        ls = list(ls) + [LINEA_COMBINADA]
    return ls


def _lines_for(user):
    """Líneas que ve el usuario: las de su alcance (asistentes) o todas."""
    from .lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    todas = [c for c, _, _ in PRODUCTION_LINES]
    # V103: el Jefe y el Asistente de Producción registran en todas las líneas (se apoyan entre ellos)
    if user is not None and user.role_code in ("JEFE_PRODUCCION", "ASIST_PRODUCCION"):
        return todas
    if user is not None and user.role_code == "ASIST_PROD_SEL_MANUAL":  # V241: solo su línea
        return [l for l in todas if l == "SEL_MANUAL"] or ["SEL_MANUAL"]
    propias = user_scope(user).get("lineas")
    return [l for l in todas if l in propias] if propias else todas


def can_see_line(user, linea):
    return linea in lines_for(user)


def _check_line(user, r):
    if not can_see_line(user, r.linea):
        raise BusinessError(f"La línea {r.linea} no está en su alcance.")


def causes(tipo):
    c = param("causas_parada", {}) or {}
    return list(c.get(tipo) or []) + [x for x in (param("causas_paro_planificado", []) or []) if x not in (c.get(tipo) or [])]


def _min(a, b):
    return max((b - a).total_seconds() / 60.0, 0)


def _dt(fecha, hhmm):
    if not hhmm:
        return None
    try:
        h, m = [int(x) for x in str(hhmm)[:5].split(":")]
        return datetime.combine(fecha, datetime.min.time()).replace(hour=h, minute=m)
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------ horas en formato 12 h o 24 h
def parse_hora(txt, campo="Hora"):
    """Acepta «15:30», «7:05», «3:30 pm», «3 pm», «03:30 p. m.» y devuelve «HH:MM» (24 h). Vacío → ""."""
    t = " ".join(str(txt or "").strip().lower().replace(".", "").split())
    if not t:
        return ""
    sufijo = None
    for suf in ("am", "pm", "a m", "p m"):
        if t.endswith(suf):
            sufijo, t = suf.replace(" ", ""), t[: -len(suf)].strip()
            break
    try:
        h, m = (t.split(":") + ["0"])[:2] if ":" in t else (t, "0")
        h, m = int(h), int(m)
    except ValueError:
        raise BusinessError(f"{campo}: «{txt}» no es una hora válida (use 15:30 o 3:30 pm).")
    if sufijo:
        if not 1 <= h <= 12:
            raise BusinessError(f"{campo}: en formato de 12 horas la hora va de 1 a 12.")
        h = (0 if h == 12 else h) + (12 if sufijo == "pm" else 0)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise BusinessError(f"{campo}: «{txt}» no es una hora válida.")
    return f"{h:02d}:{m:02d}"


def fmt_hora(hhmm):
    """Muestra la hora según el parámetro formato_hora (24H o 12H)."""
    if not hhmm:
        return ""
    try:
        h, m = [int(x) for x in str(hhmm)[:5].split(":")]
    except ValueError:
        return str(hhmm)
    if (param("formato_hora", "24H") or "24H").upper() == "12H":
        return f"{(h % 12) or 12}:{m:02d} {'p. m.' if h >= 12 else 'a. m.'}"
    return f"{h:02d}:{m:02d}"


# ------------------------------------------------------------------ validaciones por producto y paquete
def presentacion_maestra(product):
    """V100: la presentación sale del dato maestro del artículo (su nombre en SAP, p. ej. «QUINUA * 400 G» → 0.4 kg); si
    el nombre no la indica, el peso registrado del artículo."""
    from .uploads import parse_presentation
    _, kg = parse_presentation(product.descripcion or "")
    return round(kg, 6) if kg else product.peso_kg


def check_product_for_line(linea, product, presentacion_kg=None, und_paquete=None):
    """Envasado: el producto es PT, la presentación coincide con la del artículo y las unidades por paquete son un entero
    positivo. Devuelve la presentación a usar."""
    if tipo_linea(linea) == "ENVASADO":
        if product.tipo and product.tipo != "PT":
            raise BusinessError(f"En envasado se registra producto terminado; {product.code} es {product.tipo}.")
        pm = presentacion_maestra(product)
        if pm and (product.peso_kg is None or abs(float(product.peso_kg) - float(pm)) > 1e-6):
            product.peso_kg = pm  # V100: se corrige con el dato maestro del artículo
        if pm and presentacion_kg and abs(float(presentacion_kg) - float(pm)) > 1e-6:
            raise BusinessError(f"La presentación {float(presentacion_kg):g} kg no corresponde a {product.code} "
                                f"({pm:g} kg según el maestro de artículos).")
        presentacion_kg = presentacion_kg or pm
    if und_paquete not in (None, ""):
        u = float(und_paquete)
        if u <= 0 or u != int(u):
            raise BusinessError("Las unidades por paquete deben ser un número entero mayor que cero.")
    return presentacion_kg


def product_info(code):
    """Datos para validar en pantalla (tiempo real): presentación, tipo, GTIN registrados y tolerancia."""
    p = db().get(Product, (code or "").strip().upper().split(" ")[0])
    if p is None:
        return None
    from .stock import product_kind
    tipo = (p.tipo or "").upper() or product_kind(p)
    # V76: el EAN es solo del producto terminado
    gt = [g for g in db().execute(select(ProductGTIN.gtin).where(ProductGTIN.product_code == p.code)).scalars()] if tipo == "PT" else []
    det, cand = [], []
    if tipo == "PT":  # V101: la lista de EAN sale de la tabla GS1 (Excel de GS1 cargado en Configuración)
        det = [{"gtin": x.gtin, "descripcion": x.descripcion or x.marca or ""} for x in
               db().execute(select(ProductGTIN).where(ProductGTIN.product_code == p.code)).scalars()]
        kg = presentacion_maestra(p)
        grano = (_norm_txt(p.descripcion).split() or [""])[0]
        for x in db().execute(select(ProductGTIN).where((ProductGTIN.product_code == "") |
                                                        ProductGTIN.product_code.is_(None))).scalars():
            k2 = _kg_contenido(x.contenido, x.unidad)
            if grano and grano in _norm_txt(x.descripcion) and (k2 is None or kg is None or abs(k2 - kg) < 1e-6):
                cand.append({"gtin": x.gtin, "descripcion": (x.descripcion or "") + " (GS1, sin asignar)"})
    return {"code": p.code, "descripcion": p.descripcion, "tipo": tipo, "presentacion_kg": presentacion_maestra(p),
            "gtins_det": det, "candidatos": cand[:30],
            "und_bulto": p.unidades_por_bulto, "gtins": gt, "usa_ean": tipo == "PT", "insumos": insumos_sugeridos(p.code)}


def insumos_sugeridos(code):
    """V76: materia prima o granel que la lista de materiales activa indica para producir el producto: [(código, desc, kg por
    unidad del padre)]. Sin lista de materiales, vacío (Producción lo indica)."""
    from ..models import BOMLine
    from .production import active_bom, is_desmedro
    from .stock import product_kind
    v = active_bom()
    if v is None:
        return []
    out = []
    for bl in db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == code)).scalars():
        if is_desmedro(bl.componente, bl.componente_desc):
            continue
        comp = db().get(Product, bl.componente)
        kind = ((comp.tipo or "").upper() or product_kind(comp)) if comp else ""
        if kind in ("MP", "GR") or bl.componente[:2] in ("MP", "GR"):
            out.append({"code": bl.componente, "descripcion": bl.componente_desc or (comp.descripcion if comp else ""),
                        "cantidad": round(bl.cantidad / (bl.cantidad_bom or 1), 6), "um": bl.um or ""})
    return out


def productos_parte():
    """V76: productos para el parte: lo que se genera (PT o MP/GR) y lo que ingresa (MP o granel)."""
    from .stock import product_kind
    salida, entrada = [], []
    for p in db().execute(select(Product).order_by(Product.code)).scalars():
        k = (p.tipo or "").upper() or product_kind(p)
        if k in ("PT", "MP", "GR", "C3", "MQ", "AB"):
            salida.append(p)
        if k in ("MP", "GR", "C3"):
            entrada.append(p)
    return salida, entrada


# ------------------------------------------------------------------ colaboradores registrados
def validate_workers(colaboradores, operarios=None, fecha=None):
    """Solo colaboradores registrados y activos; sin repetir; no más que los operarios; horas válidas."""
    from ..models import Worker
    activos = {w.id: w for w in db().execute(select(Worker).where(Worker.activo.is_(True))).scalars()}
    por_nombre = {w.nombre.upper(): w for w in activos.values()}
    out, vistos = [], set()
    for c in colaboradores or []:
        wid, nombre = c.get("worker_id"), (c.get("nombre") or "").strip()
        if not wid and not nombre:
            continue
        w = activos.get(int(wid)) if str(wid or "").isdigit() else por_nombre.get(nombre.upper())
        if w is None:
            raise BusinessError(f"«{nombre or wid}» no es un colaborador registrado y activo. Regístrelo primero en Asistencia.")
        if w.id in vistos:
            raise BusinessError(f"{w.nombre} está repetido.")
        vistos.add(w.id)
        ini, fin = parse_hora(c.get("inicio"), f"Inicio de {w.nombre}"), parse_hora(c.get("fin"), f"Fin de {w.nombre}")
        if ini and fin and fin < ini:
            raise BusinessError(f"{w.nombre}: la hora de fin no puede ser menor que la de inicio.")
        kg = c.get("kg")
        x = {"worker_id": w.id, "nombre": w.nombre, "inicio": ini, "fin": fin,
             "refrigerio_min": c.get("refrigerio_min") or "", "kg": kg if kg not in (None, "") else ""}
        for k in ("merma_kg", "remanente_kg"):  # V12: líneas manuales, por persona
            v = _f(c.get(k))
            if v is not None:
                if v < 0:
                    raise BusinessError(f"{w.nombre}: {k.replace('_kg', '')} no puede ser negativo.")
                x[k] = v
        out.append(x)
    if operarios and len(out) > int(operarios):
        raise BusinessError(f"Registró {len(out)} colaboradores para {int(operarios)} operarios.")
    return out


# ------------------------------------------------------------------ EAN
def check_ean(r, user):
    """Compara el EAN escaneado con la tabla GS1 ↔ SAP. ALERTAR (avisa y registra) o BLOQUEAR."""
    ean = (r.ean or "").strip()
    if not ean:
        r.ean_ok = None
        return None
    g = db().get(ProductGTIN, ean)
    ok = g is not None and g.product_code == r.product_code
    r.ean_ok = ok
    if not ok:
        detalle = (f"el EAN {ean} corresponde a {g.product_code} ({g.descripcion})" if g is not None
                   else f"el EAN {ean} no está en la tabla GS1 ↔ SAP")
        if (param("ean_validacion", "ALERTAR") or "").upper() == "BLOQUEAR":
            raise BusinessError(f"No coincide: {detalle}, y se está produciendo {r.product_code}.")
        alerts.emit("EAN_NO_COINCIDE", f"EAN no coincide en {r.linea}: {r.product_code}",
                    f"Al iniciar el parte, {detalle}. Verificar la bobina / etiqueta antes de continuar.", "ProductionReport",
                    r.id, dedup_key=f"EAN:{r.id}:{ean}", creado_por=user)
    return ok


def tolerance_for(linea, presentacion_kg=None):
    """Regla de rendimiento más específica para la línea y presentación (balance de masa)."""
    reglas = param("tolerancia_rendimiento", []) or []

    def match_linea(p):
        p = (p or "*").upper()
        return p == "*" or p == linea or (p.endswith("*") and linea.startswith(p[:-1]))

    def match_pres(p):
        return p in (None, "") or (presentacion_kg is not None and abs(float(p) - float(presentacion_kg)) < 1e-6)
    candidatas = [r for r in reglas if match_linea(r.get("linea")) and match_pres(r.get("presentacion_kg"))]
    if not candidatas:
        return None

    def score(r):
        l = (r.get("linea") or "*")
        return (2 if l not in ("*",) and not l.endswith("*") else 1 if l != "*" else 0) + (2 if r.get("presentacion_kg") not in (None, "") else 0)
    return max(candidatas, key=score)


def ideal_output(linea, mp_kg, presentacion_kg):
    """Producción ideal (100 %) y mínima aceptable según la tolerancia, al digitar el lote y los kg de MP."""
    if not mp_kg or not presentacion_kg:
        return None
    ideal = mp_kg / presentacion_kg
    t = tolerance_for(linea, presentacion_kg) or {}
    minimo = ideal * float(t["min_pct"]) / 100 if t.get("min_pct") else None
    return {"ideal": round(ideal, 1), "minimo": round(minimo, 1) if minimo else None, "regla": t}


# ------------------------------------------------------------------ ciclo del parte
def start(user, datos, r=None):
    """Inicia un parte (nuevo o uno PROGRAMADO)."""
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Registra el parte Producción (asistentes de producción).")
    from .lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    if r is None:
        linea = datos.get("linea")
        if linea not in _lineas_validas(PRODUCTION_LINES):
            raise BusinessError("Línea de producción no válida.")
        code = (datos.get("product_code") or "").strip().upper().split(" ")[0]
        if not code or db().get(Product, code) is None:
            raise BusinessError("Producto no existe.")
        r = ProductionReport(linea=linea, tipo=tipo_linea(linea), fecha=datos.get("fecha") or date.today(), product_code=code,
                             peso_entrada_kg=0, user_id=user.id)
        db().add(r)
    elif r.estado != "PROGRAMADO":
        raise BusinessError("Solo se inicia un parte programado.")
    _check_line(user, r)
    for k in ("of", "op", "turno", "cliente", "mp_codigo", "lote", "maquina", "maquinista", "ean", "lote_pt"):
        if datos.get(k) not in (None, ""):
            v = str(datos[k]).strip()
            if k == "mp_codigo":  # V76: se elige de la lista «código · descripción»
                v = v.split(" · ")[0].split(" ")[0]
            setattr(r, k, v.upper() if k in ("mp_codigo", "maquina") else v)
    _p = db().get(Product, r.product_code)
    if _p is not None and ((_p.tipo or "").upper() not in ("", "PT")) and r.ean:  # V76: el EAN es solo del PT
        r.ean = ""
    for k in ("presentacion_kg", "und_paquete", "sacos", "peso_saco_kg", "saldo_mp_kg", "peso_entrada_kg"):
        if datos.get(k) not in (None, ""):
            setattr(r, k, float(datos[k]))
    for k in ("fv_mp", "fv_pt"):
        if datos.get(k):
            setattr(r, k, datos[k] if isinstance(datos[k], date) else date.fromisoformat(str(datos[k])))
    if datos.get("lote_pt") not in (None, ""):
        # V21: el sistema asigna el código del lote para SAP (Producción escribe solo el número; los puntos de cada nueva
        # producción del mismo lote los pone el sistema, sin comas ni duplicados)
        from . import lotes as _lotes
        cod, _nueva, nota = _lotes.asignar(r.product_code, r.lote_pt, r.fecha, r.fv_pt)
        if cod:
            r.lote_pt = cod
            r.lote_pt_nota = nota
    if r.sacos and r.peso_saco_kg:
        r.peso_entrada_kg = round(r.sacos * r.peso_saco_kg + (r.saldo_mp_kg or 0), 3)
    if not r.peso_entrada_kg or r.peso_entrada_kg <= 0:
        raise BusinessError("Indique los kg de MP (peso por saco y número de sacos, o el total).")
    prod = db().get(Product, r.product_code)
    if prod is not None:
        r.presentacion_kg = check_product_for_line(r.linea, prod, r.presentacion_kg, r.und_paquete)
    if r.tipo == "ENVASADO" and not r.presentacion_kg:
        raise BusinessError("Indique la presentación (kg) para envasado.")
    r.maquina = r.maquina or r.linea
    vel = _velocidad_form(datos, r)
    if vel is not None:
        r.velocidad_maquina = vel
    elif not r.velocidad_maquina and nominal_velocity(r.linea, r.presentacion_kg, r.maquina) is None \
            and param("parte_pide_velocidad", True):
        um = "und/min" if r.tipo == "ENVASADO" else "kg/h"
        raise BusinessError(f"Indique la velocidad de la máquina ({um}): no hay una velocidad configurada para "
                            f"{r.maquina} con esta presentación y el OEE la necesita.")
    elif not r.velocidad_maquina:
        r.velocidad_maquina = nominal_velocity(r.linea, r.presentacion_kg, r.maquina)
    r.estado = "EN PROCESO"
    r.inicio_ts = now()
    r.hora_inicio = f"{r.inicio_ts:%H:%M}"
    r.motivo_estado = ""
    db().flush()
    if r.ean and str(datos.get("ean_nuevo") or "") in ("1", "on", "true") and prod is not None:
        registrar_ean_parte(user, prod, r.ean)  # V101: añadir el EAN a la tabla GS1 desde el parte
    check_ean(r, user)
    audit(user, "PARTE_INICIADO", "ProductionReport", r.id, {"linea": r.linea, "of": r.of, "ean": r.ean, "ean_ok": r.ean_ok})
    return r


def pause(user, r, causa, foto="", evidencias=None):
    _check_line(user, r)
    if r.estado != "EN PROCESO":
        raise BusinessError("Solo se pausa un parte en proceso.")
    if causa not in causes(r.tipo):
        raise BusinessError("Elija la causa de la lista.")
    evid = [x for x in (evidencias or []) if x]  # V22: una o más fotos o videos de la parada
    r.pausas = list(r.pausas or []) + [{"inicio": now().isoformat(timespec="seconds"), "fin": None, "causa": causa,
                                        "foto": foto or (evid[0] if evid else ""), "evidencias": evid, "user": user.nombre}]
    r.estado = "PAUSADO"
    audit(user, "PARTE_PAUSADO", "ProductionReport", r.id, {"causa": causa})
    return r


def resume(user, r, observacion=""):
    _check_line(user, r)
    if r.estado != "PAUSADO":
        raise BusinessError("El parte no está pausado.")
    ps = list(r.pausas or [])
    if ps and not ps[-1].get("fin"):
        ps[-1] = dict(ps[-1], fin=now().isoformat(timespec="seconds"), observacion=(observacion or "").strip())
    r.pausas = ps
    r.estado = "EN PROCESO"
    audit(user, "PARTE_REANUDADO", "ProductionReport", r.id, {})
    return r


def _total_pallets(r):
    return sum(float(p.get("cantidad") or 0) for p in (r.pallets or []))


def finish(user, r, datos):
    """Registra los resultados y calcula los indicadores. datos: hora_fin, refrigerio_min, operarios, pallets
    [{destino, cantidad}], unidades_sueltas, unidades (si no hay pallets), defectos {causa: und}, colaboradores, granel_kg,
    mp_kg, cal3_kg, desmedro_kg, sobrante_kg, observacion."""
    _check_line(user, r)
    if r.estado not in ("EN PROCESO", "PAUSADO"):
        raise BusinessError("Solo se finaliza un parte en proceso.")
    if r.estado == "PAUSADO":
        resume(user, r)
    # V254: «al finalizar colocar si finaliza ahora o modifica la hora fin»: por defecto la hora del cierre; si se eligió
    # otra hora (p. ej. terminó antes y se registra después), esa: no futura ni antes del inicio
    ahora = now()
    # V419: «añadir hora de inicio: puede que haya iniciado en un horario distinto al que se inició el parte»: si al
    # finalizar se cambia la hora de inicio, se corrige con la misma regla que «Editar» (no futura) y queda en auditoría
    hi_nueva = (datos.get("hora_inicio") or "").strip()
    if hi_nueva:
        hi_n = parse_hora(hi_nueva, "Hora de inicio")
        if hi_n != (r.hora_inicio or ""):
            antes_hi, antes_ts = r.hora_inicio, r.inicio_ts
            # revisión: el día es el del inicio registrado (turno de noche); si así quedara en el futuro, es el día
            # anterior (p. ej. se abrió a las 00:20 pero empezó a las 23:50)
            ts = _dt(antes_ts.date() if antes_ts is not None else r.fecha, hi_n)
            if ts > now() + timedelta(minutes=1) and antes_ts is not None \
                    and timedelta(0) <= antes_ts - (ts - timedelta(days=1)) <= timedelta(hours=12):
                ts -= timedelta(days=1)
            if ts > now() + timedelta(minutes=1):
                raise BusinessError("La hora de inicio no puede ser futura.")
            r.hora_inicio, r.inicio_ts = hi_n, ts
            audit(user, "PARTE_HORA_INICIO_CORREGIDA", "ProductionReport", r.id,
                  {"antes": antes_hi, "despues": r.hora_inicio, "momento": "al finalizar"})
    hf = parse_hora(datos.get("hora_fin"), "Hora de fin") if (datos.get("fin_modo") == "OTRA" and datos.get("hora_fin")) else ""
    if hf:
        base = r.inicio_ts or _dt(r.fecha, r.hora_inicio) or ahora
        fin = _dt(base.date(), hf)
        if fin < base:  # pasó la medianoche (turno de noche)
            fin += timedelta(days=1)
        if fin > ahora + timedelta(minutes=1):
            raise BusinessError("La hora de fin no puede ser posterior a la hora actual.")
        r.fin_ts = fin
    else:
        r.fin_ts = ahora
    r.hora_fin = f"{r.fin_ts:%H:%M}"
    if r.inicio_ts and r.fin_ts < r.inicio_ts:
        raise BusinessError("La hora de fin no puede ser menor que la de inicio.")
    # V361: «sí, obligatorios»: en envasado, la liquidación en SAP necesita lote PT, su vencimiento, lote MP y turno
    for k in ("lote_pt", "lote", "turno"):
        if (datos.get(k) or "").strip():
            setattr(r, k, datos[k].strip()[:60])
    if (datos.get("fv_pt") or "").strip():
        try:
            r.fv_pt = date.fromisoformat(datos["fv_pt"].strip()[:10])
        except ValueError:
            raise BusinessError("Fecha de vencimiento del PT no válida.")
    if r.tipo == "ENVASADO" and param("parte_envasado_datos_liquidacion", False):
        falta = [n for n, v in (("lote PT", r.lote_pt), ("vencimiento del PT", r.fv_pt), ("lote MP", r.lote),
                                ("turno", r.turno)) if not (str(v).strip() if v else "")]
        if falta:
            raise BusinessError("Para liquidar en SAP falta: " + ", ".join(falta) + ".")
    if datos.get("refrigerio_min") not in (None, ""):
        r.refrigerio_min = int(float(datos["refrigerio_min"]))
    if datos.get("operarios") not in (None, ""):
        r.operarios = int(float(datos["operarios"]))
    if not r.operarios:
        raise BusinessError("Indique el número de operarios (SAP lo exige para liquidar).")
    r.pallets = [p for p in (datos.get("pallets") or []) if float(p.get("cantidad") or 0) > 0]
    defectos = {k: float(v) for k, v in (datos.get("defectos") or {}).items() if v not in (None, "") and float(v) > 0}
    malas = [k for k in defectos if k not in (param("causas_defecto", []) or [])]
    if malas:
        raise BusinessError("Causa de defecto no válida: " + ", ".join(malas))
    r.defectos = defectos
    r.colaboradores = validate_workers(datos.get("colaboradores"), r.operarios)
    for k in ("granel_kg", "mp_kg", "cal3_kg", "desmedro_kg", "sobrante_kg"):
        if datos.get(k) not in (None, ""):
            setattr(r, k, float(datos[k]))
    if r.tipo == "ENVASADO":
        sueltas = float(datos.get("unidades_sueltas") or 0)
        if r.und_paquete and r.pallets:
            if sueltas >= r.und_paquete:
                raise BusinessError(f"Las unidades sueltas ({sueltas:g}) completan un paquete de {r.und_paquete:g}: "
                                    "regístrelo en el pallet.")
            if any(float(p.get("cantidad") or 0) != int(float(p.get("cantidad") or 0)) for p in r.pallets):
                raise BusinessError("En envasado cada pallet se registra en paquetes enteros.")
        if r.pallets:
            r.unidades = _total_pallets(r) * (r.und_paquete or 1) + sueltas
        elif datos.get("unidades") not in (None, ""):
            r.unidades = float(datos["unidades"])
        if r.unidades is None:
            raise BusinessError("Registre los pallets (paquetes por pallet) o las unidades producidas.")
    elif r.pallets and not datos.get("granel_kg"):
        r.granel_kg = _total_pallets(r)
    r.observacion = ((r.observacion + "\n") if r.observacion else "") + (datos.get("observacion") or "").strip()
    vel = _velocidad_form(datos, r)  # V113: si la velocidad cambió durante el proceso, se corrige al cerrar
    if vel is not None:
        r.velocidad_maquina = vel
    compute(r)
    _validar_porcentajes(r)  # V359: rendimiento u OEE imposibles (> 100 %) = dato mal escrito
    r.estado = "PENDIENTE"
    r.motivo_estado = "liquidación de la OF en SAP"
    db().flush()
    _alert_merma(r, user)
    if not sin_merma(r.linea):
        from .quality_v13 import open_merma_validation  # V13: Calidad valida la merma de cada proceso terminado
        open_merma_validation(r, user)
    audit(user, "PARTE_FINALIZADO", "ProductionReport", r.id, {"oee": (r.indicadores or {}).get("oee"),
                                                               "rendimiento": r.rendimiento_pct})
    return r


def sin_merma(linea):
    """V113: líneas que no botan merma (solo dejan remanente de MP): RAUMAK 1 y 2 por defecto. V151: también RAUMAK 3 y
    Famipack; el parámetro se compara con el código y con el nombre de la línea (Famipack se agregó desde el módulo)."""
    claves = [str(x).strip().upper() for x in (param("lineas_sin_merma", ["R1", "R2"]) or []) if str(x).strip()]
    cod = (linea or "").strip().upper()
    if not cod:
        return False
    if cod in claves:
        return True
    if cod == LINEA_COMBINADA:  # V277: el parte único de RAUMAK 1 y 2 sigue la regla de R1 y R2
        return "R1" in claves and "R2" in claves
    from ..models import ProductionLine
    pl = db().get(ProductionLine, linea)
    nombre = " ".join((getattr(pl, "nombre", "") or "").upper().split()) if pl is not None else ""
    return any(k == cod or (len(k) > 2 and (k in nombre or k in cod)) for k in claves)


def datos_parte_unico(datos):
    """V277: «RAUMAK 1 y 2» en UN SOLO parte: línea R1+R2, la MP que ingresa es el total de las dos y la velocidad para el
    OEE es la suma de las dos máquinas."""
    d = {k: v for k, v in datos.items() if not k.endswith("_r2")}
    d["linea"] = LINEA_COMBINADA
    try:
        v1 = float(datos.get("velocidad_maquina") or 0)
        v2 = float(datos.get("velocidad_maquina_r2") or 0)
    except (TypeError, ValueError):
        raise BusinessError("Velocidad de la máquina inválida.") from None
    if v1 or v2:
        d["velocidad_maquina"] = v1 + v2
    d["maquina"] = d.get("maquina") or "RAUMAK 1 y 2"
    return d


def start_combinada(user, datos):
    """V113: «RAUMAK 1 y 2»: se elige para ambas, pero se registra por separado: un parte para R1 y otro para R2 con los
    mismos datos del producto; la MP que ingresa y la velocidad son de cada máquina (campos «…_r2» para R2)."""
    d1 = {k: v for k, v in datos.items() if not k.endswith("_r2")}
    d1["linea"] = "R1"
    # la MP que ingresa, la velocidad y la máquina son de cada línea: R2 no hereda las de R1 (el peso por saco sí)
    d2 = {k: v for k, v in d1.items() if k not in ("sacos", "saldo_mp_kg", "peso_entrada_kg", "velocidad_maquina", "maquina")}
    d2["linea"] = "R2"
    for k in ("sacos", "peso_saco_kg", "saldo_mp_kg", "peso_entrada_kg", "velocidad_maquina", "maquina", "lote", "lote_pt"):
        if datos.get(f"{k}_r2") not in (None, ""):
            d2[k] = datos[f"{k}_r2"]
    if not any(str(d2.get(k) or "").strip() for k in ("sacos", "peso_entrada_kg")):
        raise BusinessError("RAUMAK 1 y 2: indique la MP que ingresa a RAUMAK 2 (sacos o total en kg).")
    r1 = start(user, d1)
    r2 = start(user, d2)
    for a, b in ((r1, r2), (r2, r1)):
        a.observacion = ((a.observacion + "\n") if a.observacion else "") + f"Registrado junto con el parte #{b.id} ({b.linea}): RAUMAK 1 y 2."
    return r1, r2


def avisar_merma_mal_manejo(r, merma_kg, user=None):
    """V151: «la merma que se genera [en RAUMAK] es netamente por un mal manejo del proceso de fraccionado y el único
    responsable es el jefe de producción… esta alerta debería llegarle a la Jefatura de Operaciones para que lo revise
    con su personal a cargo». En las líneas que no botan merma no se abre la validación de Calidad: si el parte igual
    deja merma, avisa a Operaciones y a Producción (tipo MERMA_MAL_MANEJO)."""
    pct = r.desmedro_pct or 0
    tol = float(param("merma_tolerancia_lineas_sin_merma_pct", 0) or 0)
    if (merma_kg or 0) <= 0 or pct <= tol:
        return None
    from ..models import Product
    p = db().get(Product, r.product_code) if r.product_code else None
    lote = r.lote_pt or r.lote or "-"
    return alerts.emit("MERMA_MAL_MANEJO", f"Merma de {pct:g} % en {r.linea} (OF {r.of or '-'}): revisar el proceso",
                       f"Producto {r.product_code}{' · ' + p.descripcion if p and p.descripcion else ''}, lote {lote}. "
                       f"Merma {merma_kg:,.1f} kg en una línea que no debe botar merma: es por el manejo del proceso de "
                       f"fraccionado. Revisarlo con Producción.", "ProductionReport", r.id, prioridad="ALTA",
                       dedup_key=f"MERMA_MAL_MANEJO:{r.id}", creado_por=user)


def _alert_merma(r, user):
    umbral = param("umbral_merma_pct")
    if sin_merma(r.linea):
        umbral = None  # V113: no bota merma; la diferencia de peso no es merma
    if umbral is not None and r.desmedro_pct is not None and r.desmedro_pct > float(umbral):
        alerts.emit("MERMA_FUERA_PARAMETRO", f"Desmedro {r.desmedro_pct}% en {r.linea} (OF {r.of or '-'})",
                    f"Umbral configurado {umbral}%. Producto {r.product_code}, lote {r.lote}. Rendimiento {r.rendimiento_pct}%.",
                    "ProductionRequest", "", creado_por=user)
    # V12: la merma y el remanente de MP de cada parte necesitan un destino: deciden Calidad, Operaciones y Logística
    merma = r.desmedro_kg or ((r.desmedro_pct or 0) * (r.peso_entrada_kg or 0) / 100)
    if sin_merma(r.linea):
        avisar_merma_mal_manejo(r, merma, user)  # V151: si igual sale merma, es por el manejo del proceso
        merma = 0  # V113: RAUMAK 1 y 2 no botan merma, solo dejan remanente
    rem = r.sobrante_kg or 0
    if merma > 0 or rem > 0:
        por_persona = [f"{c['nombre']}: merma {c.get('merma_kg', 0):g} kg, remanente {c.get('remanente_kg', 0):g} kg"
                       for c in (r.colaboradores or []) if c.get("merma_kg") or c.get("remanente_kg")]
        alerts.emit("MERMA_REMANENTE_DESTINO", (f"Definir destino: {merma:,.1f} kg de merma y {rem:,.1f} kg de remanente "
                                                f"de MP en {r.linea} (OF {r.of or '-'})") if merma > 0 else
                    f"Definir destino: {rem:,.1f} kg de remanente de MP en {r.linea} (OF {r.of or '-'})",
                    f"Producto {r.product_code}, MP {r.mp_codigo or '-'}, lote {r.lote or '-'}. "
                    + ("Por persona: " + "; ".join(por_persona) + ". " if por_persona else "")
                    + "Decidir si se reprocesa, reingresa al almacén o se usa en el próximo lote.",
                    "ProductionReport", r.id, creado_por=user, dedup_key=f"MERMA_REM:{r.id}")


def nominal_velocity(linea, presentacion_kg=None, maquina=""):
    """Velocidad nominal configurada (parámetro «velocidad_nominal») para la máquina o línea y la presentación."""
    v = param("velocidad_nominal", {}) or {}
    maq = (maquina or linea or "").upper()
    if presentacion_kg:
        for k in (f"{maq}|{float(presentacion_kg):g}", f"{linea}|{float(presentacion_kg):g}"):
            if k in v:
                return float(v[k])
    for k in (maq, linea):
        if k in v:
            return float(v[k])
    return None


def _velocidad_form(datos, r):
    """V113: «que al momento que ingrese la nueva parte le pida ingresar la velocidad de la máquina, porque varía»."""
    txt = str(datos.get("velocidad_maquina") or "").strip().replace(",", ".")
    if not txt:
        return None
    try:
        v = float(txt)
    except ValueError:
        raise BusinessError("Velocidad de la máquina no válida.") from None
    if v <= 0:
        raise BusinessError("La velocidad de la máquina debe ser mayor que cero.")
    return v


def velocity(r):
    if getattr(r, "velocidad_maquina", None):  # V113: la que registró Producción para este parte
        return float(r.velocidad_maquina)
    v = param("velocidad_nominal", {}) or {}
    maq = (r.maquina or r.linea or "").upper()
    if r.presentacion_kg:
        for k in (f"{maq}|{r.presentacion_kg:g}", f"{r.linea}|{r.presentacion_kg:g}"):
            if k in v:
                return float(v[k])
    for k in (maq, r.linea):
        if k in v:
            return float(v[k])
    return None


def rating(oee_pct):
    if oee_pct is None:
        return None
    reglas = [x for x in (param("oee_calificacion", []) or []) if isinstance(x, dict) and _num(x.get("min")) is not None]
    for x in sorted(reglas, key=lambda x: -_num(x["min"])):
        if oee_pct >= _num(x["min"]):
            return x
    return None


def datos_imposibles(r):
    """V359: «¿por qué sale 104 %, 339 %, 1797 %?»: un rendimiento mayor que 100 % (lo producido más que la MP que
    entró) o un OEE mayor que 100 % (más que lo que la máquina puede hacer a su velocidad) son imposibles: algún dato del
    parte quedó mal escrito. Devuelve los mensajes (vacío si está bien)."""
    from .core import param as _p
    tol = float(_p("parte_tolerancia_rendimiento_pct", 2) or 0)
    out = []
    if r.rendimiento_pct is not None and r.rendimiento_pct > 100 + tol:
        prod = (f"{r.unidades:g} unid. × {r.presentacion_kg:g} kg = {r.granel_kg:,.1f} kg" if r.tipo == "ENVASADO"
                and r.unidades and r.presentacion_kg else f"{(r.granel_kg or 0):,.1f} kg de granel")
        out.append(f"Rendimiento {r.rendimiento_pct:g} %: lo producido ({prod}) es más que la MP que entró "
                   f"({(r.peso_entrada_kg or 0):,.1f} kg). Revise el peso de entrada, las unidades o los kg de salida.")
    oee = (r.indicadores or {}).get("oee")
    corto = duracion_corta(r)
    if corto is not None:
        # V395: «OEE 3708 %, 45 433 kg/h»: el parte duró 1–3 minutos (se inició y finalizó casi a la vez, registrado
        # después). Antes (V359) solo se dejaba de revisar y el número absurdo seguía a la vista
        out.insert(0, f"{AVISO_DURACION} {corto:g} min: corrija la hora de inicio y de fin reales (lápiz del parte). "
                      "Con esa duración no se calculan el OEE ni la velocidad.")
        oee = None
    if oee is not None and oee > 100 + tol:
        um = "und/min" if r.tipo == "ENVASADO" else "kg/h"
        out.append(f"OEE {oee:g} %: es más de lo que la máquina puede hacer a la velocidad registrada "
                   f"({velocity(r) or 0:g} {um}). Revise la velocidad de la máquina (en {um}).")
    return out


AVISO_DURACION = "El parte duró solo"


def duracion_corta(r):
    """V395: minutos que duró el parte si son menos que «parte_duracion_minima_min» (10) y produjo algo; si no, None."""
    plan = (r.indicadores or {}).get("planificado_min")
    if plan is None or not ((r.unidades or 0) > 0 or (r.granel_kg or 0) > 0):
        return None
    minimo = float(param("parte_duracion_minima_min", 10) or 0)
    return round(plan, 1) if plan < minimo else None


def _validar_porcentajes(r):
    from .core import param as _p
    msgs = [m for m in datos_imposibles(r) if not m.startswith(AVISO_DURACION)]  # V395: la duración no impide finalizar
    if msgs and _p("parte_bloquear_imposibles", True):
        raise BusinessError(" ".join(msgs))


def compute(r):
    """Fórmulas del control de producción y del modelo OEE."""
    ind = {}
    ini = r.inicio_ts or _dt(r.fecha, r.hora_inicio)
    if r.fin_ts and r.hora_fin == f"{r.fin_ts:%H:%M}":
        fin = r.fin_ts
    else:
        fin = _dt(ini.date() if ini else r.fecha, r.hora_fin)
    if ini and fin and fin < ini:
        fin += timedelta(days=1)
    planificado = _min(ini, fin) if ini and fin else None
    planificadas = set(param("causas_paro_planificado", []) or [])
    paro_plan = float(r.refrigerio_min or 0)
    muerto = 0.0
    por_causa = Counter()
    for p in r.pausas or []:
        if not p.get("fin"):
            continue
        m = _min(datetime.fromisoformat(p["inicio"]), datetime.fromisoformat(p["fin"]))
        por_causa[p["causa"]] += m
        if p["causa"] in planificadas:
            paro_plan += m
        else:
            muerto += m
    ind.update({"planificado_min": round(planificado, 1) if planificado is not None else None,
                "paro_planificado_min": round(paro_plan, 1), "tiempo_muerto_min": round(muerto, 1),
                "pausas_por_causa": {k: round(v, 1) for k, v in por_causa.items()}})
    r.parada_min = int(round(muerto))
    r.motivo_parada = ", ".join(k for k, _ in por_causa.most_common(3) if k not in planificadas)
    if planificado is not None:
        r.horas = round((planificado - float(r.refrigerio_min or 0)) / 60.0, 2)
        ind["horas_efectivas"] = round(max(planificado - paro_plan - muerto, 0) / 60.0, 2)
        ind["horas_hombre"] = round(r.horas * (r.operarios or 0), 2)
    entrada = r.peso_entrada_kg or 0
    if r.tipo == "ENVASADO":
        pres = r.presentacion_kg or 0
        und = r.unidades or 0
        r.granel_kg = round(und * pres, 3)
        r.rendimiento_pct = round(100 * und * pres / entrada, 2) if entrada and pres else None
        perdida = max(entrada - und * pres - (r.sobrante_kg or 0), 0)
        r.desmedro_kg = round(perdida, 3)
        r.diferencia_kg = round(perdida - (r.cal3_kg or 0), 3)
        consumido = entrada - (r.sobrante_kg or 0)
        if und and pres:
            prom = consumido / und
            ind["peso_promedio_kg"] = round(prom, 4)
            ind["desviacion_peso_pct"] = round(100 * (prom - pres) / pres, 2)
            ind["kg_sobrepeso"] = round(max(prom - pres, 0) * und, 2)
        if ind.get("horas_efectivas"):
            ind["velocidad"] = round(und / (ind["horas_efectivas"] * 60), 2)
            ind["velocidad_um"] = "und/min"
    else:
        total = (r.granel_kg or 0) + (r.mp_kg or 0) + (r.cal3_kg or 0) + (r.desmedro_kg or 0)
        r.rendimiento_pct = round(100 * (r.granel_kg or 0) / entrada, 2) if entrada else None
        r.diferencia_kg = round(entrada - total, 3)
        if ind.get("horas_efectivas"):
            ind["velocidad"] = round((r.granel_kg or 0) / ind["horas_efectivas"], 1)
            ind["velocidad_um"] = "kg/h"
    perdida = r.desmedro_kg if r.tipo == "SELECCION" else max(entrada - (r.granel_kg or 0), 0)
    r.desmedro_pct = round(100 * (perdida or 0) / entrada, 2) if entrada else None
    if r.tipo == "SELECCION" and r.rendimiento_pct is not None and r.desmedro_pct is not None:
        ind["desviacion_pct"] = round(r.rendimiento_pct + r.desmedro_pct - 100, 2)
    corto = planificado is not None and planificado < float(param("parte_duracion_minima_min", 10) or 0)
    if corto:  # V395: con unos minutos de duración la velocidad y el OEE no tienen sentido (no se calculan)
        ind.pop("velocidad", None)
        ind.pop("velocidad_um", None)
        ind["duracion_corta"] = True
    r.ratio_kg_hora = round((r.granel_kg or 0) / r.horas, 1) if r.horas and not corto else None
    # OEE
    vel = None if corto else velocity(r)
    defect = sum((r.defectos or {}).values())
    pr = ((r.unidades or 0) + defect) if r.tipo == "ENVASADO" else (r.granel_kg or 0) + defect
    ind["defectuosos"] = defect
    if planificado is not None and vel:
        td = planificado - paro_plan
        tp = max(td - muerto, 0)
        cp = tp * (vel if r.tipo == "ENVASADO" else vel / 60.0)
        disp = tp / td if td > 0 else None
        rend = pr / cp if cp > 0 else None
        cal = (pr - defect) / pr if pr > 0 else None
        ind.update({"td_min": round(td, 1), "tp_min": round(tp, 1), "velocidad_nominal": vel, "cp": round(cp, 1), "pr": pr,
                    "pb": pr - defect})
        if None not in (disp, rend, cal):
            oee = disp * rend * cal * 100
            cal_txt = rating(oee)
            ind.update({"disponibilidad": round(disp * 100, 1), "rendimiento_oee": round(rend * 100, 1),
                        "calidad": round(cal * 100, 1), "oee": round(oee, 1),
                        "calificacion": cal_txt["nombre"] if cal_txt else "", "plan_accion": cal_txt.get("plan") if cal_txt else ""})
    elif corto:
        ind["oee_nota"] = "El parte duró unos minutos: corrija la hora de inicio y de fin para calcular el OEE."
    elif not vel:
        ind["oee_nota"] = "Sin velocidad nominal configurada para la máquina / presentación."
    r.indicadores = ind
    return r


# ------------------------------------------------------------------ estados, Calidad
def set_state(user, r, estado, motivo=""):
    _check_line(user, r)
    if estado not in ESTADOS_PARTE:
        raise BusinessError("Estado no válido.")
    if estado == "BLOQUEADO" or r.estado == "BLOQUEADO":
        raise BusinessError("El bloqueo y la liberación los registra Calidad.")
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Actualiza el estado Producción.")
    if estado == "PENDIENTE" and not (motivo or "").strip():
        raise BusinessError("Indique de qué está pendiente el parte (p. ej. «material de empaque», «liquidación en SAP»).")
    antes = r.estado
    r.estado = estado
    r.motivo_estado = (motivo or "").strip()[:200]
    audit(user, "PARTE_ESTADO", "ProductionReport", r.id, {"antes": antes, "despues": estado, "motivo": motivo})
    return r


# ------------------------------------------------------------------ V76: correcciones del parte con historial
CAMPOS_CORREGIBLES = {
    "operarios": ("Cantidad de personas", "int"), "turno": ("Turno", "str"), "of": ("OF", "str"),
    "maquinista": ("Maquinista", "str"), "mp_codigo": ("MP / granel", "code"), "lote": ("Lote MP", "str"),
    "lote_pt": ("Lote PT", "str"), "peso_entrada_kg": ("kg de MP que ingresan", "float"),
    "granel_kg": ("kg producidos (granel / envasado)", "float"), "desmedro_kg": ("Desmedro (kg)", "float"),
    "unidades": ("Unidades", "float"), "hora_inicio": ("Hora de inicio", "hora"), "hora_fin": ("Hora de fin", "hora"),
    "refrigerio_min": ("Refrigerio (min)", "int"), "observacion": ("Observación", "str"),
}


def corregir(user, r, datos, motivo="", worker_ids=None):
    """Corrige datos del parte (personas, personas asignadas, kg, horas…) y guarda cada cambio con quién, cuándo y por
    qué. Si el parte ya terminó, recalcula rendimiento, desmedro y OEE. No se corrige un parte liquidado o anulado."""
    from ..models import Worker
    _check_line(user, r)
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Corrigen el parte el Jefe y los Asistentes de Producción.")
    solo_lotes = False
    if r.estado in NO_EDITABLES:
        # V176: los lotes se corrigen aunque el parte esté cerrado o liquidado (no si está anulado); queda en el historial
        if r.estado == "ANULADO" or any(k not in ("lote", "lote_pt") and str(datos.get(k) or "") != str(getattr(r, k) or "")
                                        for k in datos if k in CAMPOS_CORREGIBLES) or worker_ids is not None:
            raise BusinessError(f"El parte está {r.estado.lower()}: solo se corrigen los lotes.")
        solo_lotes = True
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo de la corrección.")
    cambios = {}
    for k, (_lbl, tipo) in CAMPOS_CORREGIBLES.items():
        if k not in datos or datos.get(k) is None:
            continue
        raw = str(datos.get(k)).strip()
        antes = getattr(r, k)
        if tipo in ("int", "float"):
            if raw == "":
                continue
            try:
                nuevo = int(float(raw.replace(",", "."))) if tipo == "int" else float(raw.replace(",", "."))
            except ValueError:
                raise BusinessError(f"{CAMPOS_CORREGIBLES[k][0]}: número no válido.") from None
            if nuevo < 0:
                raise BusinessError(f"{CAMPOS_CORREGIBLES[k][0]}: no puede ser negativo.")
        elif tipo == "code":
            nuevo = raw.split(" · ")[0].split(" ")[0].upper()
        elif tipo == "hora":
            nuevo = _norm_hora(raw) if raw else ""
            if raw and nuevo is None:
                raise BusinessError(f"{CAMPOS_CORREGIBLES[k][0]}: hora no válida (p. ej. 07:30).")
        else:
            nuevo = raw
        if (antes if antes is not None else "") != nuevo and not (antes in (None, "") and nuevo in (None, "")):
            setattr(r, k, nuevo)
            cambios[k] = [antes, nuevo]
            # V176: la hora corregida también corrige la marca del sistema (si no, la duración seguía con la hora del clic)
            if k == "hora_inicio" and nuevo and r.inicio_ts:
                r.inicio_ts = _dt(r.inicio_ts.date(), nuevo)
            if k == "hora_fin" and nuevo and r.fin_ts:
                r.fin_ts = _dt(r.fin_ts.date(), nuevo)
    if worker_ids is not None:  # personas asignadas: se conservan los datos de quien sigue y se agregan los nuevos
        ids = [int(x) for x in worker_ids if str(x).isdigit()]
        actuales = {c.get("worker_id"): c for c in (r.colaboradores or [])}
        nuevos = []
        for wid in dict.fromkeys(ids):
            if wid in actuales:
                nuevos.append(actuales[wid])
                continue
            w = db().get(Worker, wid)
            if w is None or not w.activo:
                raise BusinessError("Elija colaboradores activos de la lista.")
            nuevos.append({"worker_id": w.id, "nombre": w.nombre, "inicio": r.hora_inicio or "", "fin": r.hora_fin or "",
                           "refrigerio_min": r.refrigerio_min or 0, "kg": 0})
        antes_n = sorted(c.get("nombre", "") for c in (r.colaboradores or []))
        despues_n = sorted(c.get("nombre", "") for c in nuevos)
        if antes_n != despues_n:
            r.colaboradores = nuevos
            cambios["colaboradores"] = [antes_n, despues_n]
            if "operarios" not in cambios and (r.operarios or 0) < len(nuevos):
                cambios["operarios"] = [r.operarios, len(nuevos)]
                r.operarios = len(nuevos)
    if not cambios:
        raise BusinessError("No hay cambios que guardar.")
    if not solo_lotes and r.estado not in ("PROGRAMADO", "EN PROCESO", "PAUSADO") and r.peso_entrada_kg:
        try:
            compute(r)
        except Exception:  # noqa: BLE001 — la corrección se guarda aunque falte algún dato para los indicadores
            pass
    lst = list(r.correcciones or [])
    reg = {"n": len(lst) + 1, "user": user.nombre, "user_id": user.id, "ts": now().isoformat(timespec="minutes"),
           "motivo": motivo[:300], "cambios": {k: [str(a) if a is not None else "", str(b) if b is not None else ""]
                                               for k, (a, b) in cambios.items()}}
    lst.append(reg)
    r.correcciones = lst
    audit(user, "PARTE_CORREGIDO", "ProductionReport", r.id, reg)
    return reg


def _registrar_correccion(user, r, motivo, cambios):
    lst = list(r.correcciones or [])
    reg = {"n": len(lst) + 1, "user": user.nombre, "user_id": user.id, "ts": now().isoformat(timespec="minutes"),
           "motivo": (motivo or "").strip()[:300], "cambios": cambios}
    lst.append(reg)
    r.correcciones = lst
    audit(user, "PARTE_CORREGIDO", "ProductionReport", r.id, reg)
    return reg


def _puede_ajustar(user, r):
    _check_line(user, r)
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Lo ajustan el Jefe y los Asistentes de Producción.")
    if r.estado in NO_EDITABLES or r.estado == "PROGRAMADO":
        raise BusinessError(f"El parte está {r.estado.lower()}: no se ajusta.")


def _recalcular(r):
    if r.estado not in ("PROGRAMADO", "EN PROCESO", "PAUSADO") and r.peso_entrada_kg:
        try:
            compute(r)
        except Exception:  # noqa: BLE001 — el ajuste se guarda aunque falte algún dato para los indicadores
            pass


def ajustar_duracion(user, r, inicio, fin, motivo=""):
    """V176: ajusta el inicio y el fin reales del parte (p. ej. se inició o terminó tarde en el módulo); recalcula horas,
    tiempo muerto y OEE. Queda en el historial de correcciones."""
    _puede_ajustar(user, r)
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del ajuste.")
    if inicio is None:
        raise BusinessError("Indique el inicio real del parte.")
    if fin is not None and fin <= inicio:
        raise BusinessError("El fin debe ser posterior al inicio.")
    if fin is not None and (fin - inicio).total_seconds() > 24 * 3600:
        raise BusinessError("Un parte no dura más de 24 horas: revise las fechas.")
    for p in r.pausas or []:
        pi = datetime.fromisoformat(p["inicio"])
        if pi < inicio or (fin is not None and p.get("fin") and datetime.fromisoformat(p["fin"]) > fin):
            raise BusinessError(f"La parada «{p.get('causa')}» de las {pi:%H:%M} queda fuera del horario: corríjala o "
                                "quítela primero.")
    cambios = {}
    if r.inicio_ts != inicio:
        cambios["inicio"] = [f"{r.inicio_ts:%d/%m %H:%M}" if r.inicio_ts else r.hora_inicio or "", f"{inicio:%d/%m %H:%M}"]
        r.inicio_ts, r.hora_inicio = inicio, f"{inicio:%H:%M}"
    if fin is not None and r.fin_ts != fin:
        cambios["fin"] = [f"{r.fin_ts:%d/%m %H:%M}" if r.fin_ts else r.hora_fin or "", f"{fin:%d/%m %H:%M}"]
        r.fin_ts, r.hora_fin = fin, f"{fin:%H:%M}"
    if not cambios:
        raise BusinessError("No hay cambios que guardar.")
    _recalcular(r)
    return _registrar_correccion(user, r, motivo, cambios)


def agregar_parada(user, r, causa, inicio, fin, observacion="", motivo=""):
    """V176: registra una parada de máquina que no se marcó a tiempo (también con el parte ya cerrado), dentro del horario
    del parte y sin cruzarse con otra; recalcula el tiempo muerto y el OEE. Queda en el historial."""
    _puede_ajustar(user, r)
    if causa not in causes(r.tipo):
        raise BusinessError("Elija la causa de la lista.")
    if inicio is None or fin is None or fin <= inicio:
        raise BusinessError("Indique el inicio y el fin de la parada (el fin después del inicio).")
    ini_p = r.inicio_ts or _dt(r.fecha, r.hora_inicio)
    fin_p = r.fin_ts or (_dt(ini_p.date() if ini_p else r.fecha, r.hora_fin) if r.hora_fin else None)
    if ini_p and fin_p and fin_p < ini_p:
        fin_p += timedelta(days=1)
    if (ini_p and inicio < ini_p) or (fin_p and fin > fin_p):
        raise BusinessError("La parada debe estar dentro del horario del parte"
                            + (f" ({ini_p:%d/%m %H:%M} – {fin_p:%d/%m %H:%M})" if ini_p and fin_p else "")
                            + ": si el horario está mal, ajústelo primero.")
    for p in r.pausas or []:
        pi = datetime.fromisoformat(p["inicio"])
        pf = datetime.fromisoformat(p["fin"]) if p.get("fin") else None
        if pf and inicio < pf and fin > pi:
            raise BusinessError(f"Se cruza con la parada «{p.get('causa')}» de {pi:%H:%M} a {pf:%H:%M}.")
    if not (motivo or "").strip():
        raise BusinessError("Indique por qué se registra después (p. ej. no se marcó a tiempo).")
    nueva = {"inicio": inicio.isoformat(timespec="seconds"), "fin": fin.isoformat(timespec="seconds"), "causa": causa,
             "foto": "", "evidencias": [], "user": user.nombre, "observacion": (observacion or "").strip(),
             "registrada_despues": True}
    r.pausas = sorted(list(r.pausas or []) + [nueva], key=lambda p: p["inicio"])
    _recalcular(r)
    return _registrar_correccion(user, r, motivo, {"parada agregada": ["", f"{causa} {inicio:%H:%M}–{fin:%H:%M}"]})


def quitar_parada(user, r, n, motivo=""):
    """V176: quita una parada mal registrada (con motivo; queda en el historial)."""
    _puede_ajustar(user, r)
    ps = list(r.pausas or [])
    try:
        i = int(n)
        p = ps[i]
    except (TypeError, ValueError, IndexError):
        raise BusinessError("Parada no encontrada.") from None
    if not p.get("fin"):
        raise BusinessError("La parada está en curso: reanude el parte.")
    if not (motivo or "").strip():
        raise BusinessError("Indique por qué se quita la parada.")
    ps.pop(i)
    r.pausas = ps
    _recalcular(r)
    return _registrar_correccion(user, r, motivo, {"parada quitada": [f"{p.get('causa')} {p['inicio'][11:16]}–{p['fin'][11:16]}", ""]})


def _norm_hora(v):
    import re
    t = str(v or "").strip().lower().replace(".", ":").replace("h", ":")
    if re.fullmatch(r"\d{3,4}", t):
        t = t[:-2] + ":" + t[-2:]
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2)}"


# ------------------------------------------------------------------ programación (formato único: Registrar / Programar)
NO_EDITABLES = ("LIQUIDADO", "LIQ. EXT. LIQUIDADO", "ANULADO")


def program(user, datos):
    """Programa un parte a futuro con el mismo formato del registro: línea, producto, fecha, kg previstos y horario."""
    from .lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Programa los partes Producción.")
    linea = datos.get("linea")
    if linea not in _lineas_validas(PRODUCTION_LINES):
        raise BusinessError("Línea de producción no válida.")
    if not can_see_line(user, linea):
        raise BusinessError(f"La línea {linea} no está en su alcance.")
    code = (datos.get("product_code") or "").strip().upper().split(" ")[0]
    prod = db().get(Product, code) if code else None
    if prod is None:
        raise BusinessError("Producto no existe.")
    fecha = datos.get("fecha")
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha) if fecha else None
    if fecha is None or fecha < date.today():
        raise BusinessError("Programe para hoy o una fecha futura.")
    kg = _kg(datos)
    if not kg or kg <= 0:
        raise BusinessError("Indique los kg de MP previstos.")
    pres = check_product_for_line(linea, prod, _f(datos.get("presentacion_kg")), datos.get("und_paquete"))
    ini, fin = _horario(fecha, datos.get("hora_inicio"), datos.get("hora_fin"))
    r = ProductionReport(linea=linea, tipo=tipo_linea(linea), fecha=fecha, product_code=code, peso_entrada_kg=kg,
                         presentacion_kg=pres, und_paquete=_f(datos.get("und_paquete")), estado="PROGRAMADO",
                         turno=(datos.get("turno") or "").strip(), of=(datos.get("of") or "").strip(),
                         cliente=(datos.get("cliente") or "").strip(), maquina=(datos.get("maquina") or linea).strip().upper(),
                         programa={"hora_inicio": ini, "hora_fin": fin, "kg": kg, "fecha": fecha.isoformat()},
                         user_id=user.id)
    db().add(r)
    db().flush()
    audit(user, "PARTE_PROGRAMADO", "ProductionReport", r.id, {"linea": linea, "fecha": fecha.isoformat(), "kg": kg})
    return r


def _f(v):
    v = str(v if v is not None else "").replace(",", ".").strip()
    return float(v) if v else None


def _kg(datos):
    sacos, peso = _f(datos.get("sacos")), _f(datos.get("peso_saco_kg"))
    if sacos and peso:
        return round(sacos * peso + (_f(datos.get("saldo_mp_kg")) or 0), 3)
    return _f(datos.get("peso_entrada_kg"))


def _horario(fecha, hora_inicio, hora_fin):
    ini, fin = parse_hora(hora_inicio, "Hora de inicio"), parse_hora(hora_fin, "Hora de fin")
    if ini and fin and fin <= ini:
        raise BusinessError("La hora de fin no puede ser menor ni igual a la de inicio.")
    if fin and fecha == date.today() and fin < f"{now():%H:%M}":
        raise BusinessError("La hora de fin no puede ser menor que la hora actual.")
    return ini, fin


def edit_program(user, r, fecha=None, cantidad=None, motivo="", hora_inicio=None, hora_fin=None, lote=None,
                 lote_pt=None):
    """Editar fecha y cantidad (kg de MP) de un parte mientras no esté liquidado o anulado. V254: también la hora de
    inicio y de fin y el lote (MP y PT)."""
    _check_line(user, r)
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Modifica la programación Producción.")
    if r.estado in NO_EDITABLES:
        raise BusinessError(f"El parte está {r.estado.lower()}: ya no se modifica.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo del cambio.")
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha) if fecha else None
    antes = {"fecha": r.fecha.isoformat(), "kg": r.peso_entrada_kg, "hora_inicio": r.hora_inicio, "hora_fin": r.hora_fin,
             "lote": r.lote, "lote_pt": r.lote_pt}
    if fecha is not None and fecha != r.fecha:
        if r.estado == "PROGRAMADO" and fecha < date.today():
            raise BusinessError("La nueva fecha no puede ser pasada.")
        r.fecha = fecha
    if cantidad is not None:
        if cantidad <= 0:
            raise BusinessError("La cantidad debe ser mayor que cero.")
        r.peso_entrada_kg = cantidad
    if lote is not None:
        r.lote = (lote or "").strip().upper()[:60]
    if lote_pt is not None:
        r.lote_pt = (lote_pt or "").strip().upper()[:60]
    if r.estado == "PROGRAMADO":
        ini, fin = _horario(r.fecha, hora_inicio if hora_inicio is not None else (r.programa or {}).get("hora_inicio"),
                            hora_fin if hora_fin is not None else (r.programa or {}).get("hora_fin"))
        r.programa = dict(r.programa or {}, fecha=r.fecha.isoformat(), kg=r.peso_entrada_kg, hora_inicio=ini, hora_fin=fin)
    else:
        _editar_horas(r, hora_inicio, hora_fin)  # V254
        if r.estado not in ("EN PROCESO", "PAUSADO"):
            compute(r)  # con resultados: se recalculan rendimiento, desmedro, horas y OEE
    db().flush()
    audit(user, "PROGRAMACION_EDITADA", "ProductionReport", r.id,
          {"antes": antes, "despues": {"fecha": r.fecha.isoformat(), "kg": r.peso_entrada_kg, "hora_inicio": r.hora_inicio,
                                       "hora_fin": r.hora_fin, "lote": r.lote, "lote_pt": r.lote_pt},
           "motivo": motivo.strip()})
    return r


def _editar_horas(r, hora_inicio, hora_fin):
    """V254: hora de inicio y de fin del parte ya iniciado (la de fin solo si ya terminó). La fecha es la del parte; si
    la de fin es menor que la de inicio, terminó al día siguiente (turno de noche)."""
    hi = parse_hora(hora_inicio, "Hora de inicio") if (hora_inicio or "").strip() else ""
    hf = parse_hora(hora_fin, "Hora de fin") if (hora_fin or "").strip() else ""
    if hi:
        r.hora_inicio = hi
        r.inicio_ts = _dt(r.fecha, hi)
    if hf:
        if r.estado in ("EN PROCESO", "PAUSADO"):
            raise BusinessError("La hora de fin se pone al finalizar el parte.")
        ini = r.inicio_ts or _dt(r.fecha, r.hora_inicio)
        fin = _dt(ini.date() if ini else r.fecha, hf)
        if ini and fin < ini:
            fin += timedelta(days=1)
        r.hora_fin, r.fin_ts = hf, fin
    elif hi and r.fin_ts and r.inicio_ts and r.fin_ts < r.inicio_ts:
        raise BusinessError("La hora de inicio no puede ser posterior a la de fin.")
    if r.inicio_ts and r.inicio_ts > now() + timedelta(minutes=1):
        raise BusinessError("La hora de inicio no puede ser futura.")


def add_progress(user, r, destino, cantidad):
    """Avance en línea: registra un pallet mientras produce; el monitoreo muestra rendimiento y desmedro parciales."""
    _check_line(user, r)
    if r.estado not in ("EN PROCESO", "PAUSADO"):
        raise BusinessError("El avance se registra con el parte en proceso.")
    q = _f(cantidad)
    if not q or q <= 0:
        raise BusinessError("Indique la cantidad del pallet.")
    if r.tipo == "ENVASADO" and q != int(q):
        raise BusinessError("En envasado el pallet se registra en paquetes enteros.")
    r.pallets = list(r.pallets or []) + [{"destino": destino or "DESPACHO", "cantidad": q,
                                          "ts": now().isoformat(timespec="minutes")}]
    audit(user, "PARTE_AVANCE", "ProductionReport", r.id, {"destino": destino, "cantidad": q})
    return r


def live(r):
    """Rendimiento y desmedro parciales (en curso) o finales."""
    if r.estado not in ("EN PROCESO", "PAUSADO"):
        return {"rend": r.rendimiento_pct, "desm": r.desmedro_pct, "salida_kg": r.granel_kg, "final": True,
                "sin_merma": sin_merma(r.linea)}
    entrada = r.peso_entrada_kg or 0
    paq = _total_pallets(r)
    salida = paq * (r.und_paquete or 1) * (r.presentacion_kg or 0) if r.tipo == "ENVASADO" else paq
    rend = round(100 * salida / entrada, 1) if entrada else None
    t = tolerance_for(r.linea, r.presentacion_kg) or {}
    minutos = _min(r.inicio_ts, now()) if r.inicio_ts else 0
    return {"rend": rend, "desm": round(100 - rend, 1) if rend is not None else None, "salida_kg": round(salida, 1),
            "final": False, "min_pct": t.get("min_pct"), "minutos": round(minutos), "sin_merma": sin_merma(r.linea),
            "alerta": t.get("min_pct") is not None and rend is not None and minutos > 30 and rend < float(t["min_pct"]) * 0.5}


def monitor(user):
    """Partes del día y en curso de las líneas del usuario para el monitoreo en tiempo real."""
    vis = lines_for(user)
    rows = [r for r in db().execute(select(ProductionReport).where(
        (ProductionReport.estado.in_(["EN PROCESO", "PAUSADO"])) | (ProductionReport.fecha == date.today()))
        .order_by(ProductionReport.linea)).scalars() if r.linea in vis]
    return [(r, live(r)) for r in rows]


def block(user, r, motivo):
    if not has_perm(user, "calidad.bloquear_parte"):
        raise BusinessError("Bloquea un parte Calidad.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el problema encontrado.")
    r.bloqueo = {"motivo": motivo.strip(), "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                 "estado_anterior": r.estado}
    r.estado = "BLOQUEADO"
    alerts.emit("PARTE_BLOQUEADO", f"Parte bloqueado por Calidad: {r.linea} {r.product_code} (OF {r.of or '-'})",
                f"Lote {r.lote_pt or r.lote or '-'}. Motivo: {motivo.strip()}. Se libera tras fumigación o reproceso.",
                "ProductionReport", r.id, creado_por=user)
    audit(user, "PARTE_BLOQUEADO", "ProductionReport", r.id, {"motivo": motivo})
    return r


def release(user, r, motivo, nuevo_estado="REPROCESO"):
    if not has_perm(user, "calidad.bloquear_parte"):
        raise BusinessError("Libera un parte Calidad.")
    if r.estado != "BLOQUEADO":
        raise BusinessError("El parte no está bloqueado.")
    if nuevo_estado not in ("REPROCESO", "PENDIENTE", "EN PROCESO", "ANULADO"):
        raise BusinessError("Estado de liberación no válido.")
    if not (motivo or "").strip():
        raise BusinessError("Indique la acción realizada (fumigación, reproceso…).")
    r.bloqueo = dict(r.bloqueo or {}, liberado={"motivo": motivo.strip(), "user": user.nombre,
                                                "ts": now().isoformat(timespec="minutes")})
    r.estado = nuevo_estado
    audit(user, "PARTE_LIBERADO", "ProductionReport", r.id, {"motivo": motivo, "estado": nuevo_estado})
    return r


# ------------------------------------------------------------------ tablero de Producción
def _num(v):
    """V76: número seguro (los partes importados del histórico o de SAP pueden traer texto o vacío)."""
    if v in (None, ""):
        return None
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def dashboard(user, desde=None, hasta=None, linea="", turno="", maquina=""):
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=29)
    q = select(ProductionReport).where(ProductionReport.fecha >= desde, ProductionReport.fecha <= hasta)
    rows = [r for r in db().execute(q).scalars() if can_see_line(user, r.linea)]
    if linea:
        rows = [r for r in rows if r.linea == linea]
    if turno:
        rows = [r for r in rows if r.turno == turno]
    if maquina:
        rows = [r for r in rows if (r.maquina or r.linea) == maquina]

    def ind(r, k):
        return _num((r.indicadores or {}).get(k)) if isinstance(r.indicadores, dict) else None
    _tol = float(param("parte_tolerancia_rendimiento_pct", 2) or 0)
    # V359: un OEE mayor que 100 % es un dato mal escrito: no entra en los promedios (se ve marcado en el parte)
    con_oee = [r for r in rows if ind(r, "oee") is not None and ind(r, "oee") <= 100 + _tol]

    def prom(lst, k):
        vals = [ind(r, k) for r in lst if ind(r, k) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None
    por_linea = defaultdict(list)
    for r in rows:
        por_linea[r.linea or "(sin línea)"].append(r)
    lineas = []
    for l, lst in sorted(por_linea.items()):
        entrada = sum(_num(x.peso_entrada_kg) or 0 for x in lst)
        perdida = sum(_num(x.desmedro_kg) or 0 for x in lst)
        lineas.append({"linea": l, "partes": len(lst), "oee": prom([x for x in lst if x in con_oee], "oee"),
                       "disponibilidad": prom(lst, "disponibilidad"), "rendimiento": prom(lst, "rendimiento_oee"),
                       "calidad": prom(lst, "calidad"), "merma_pct": round(100 * perdida / entrada, 2) if entrada else None,
                       "muerto_min": round(sum(ind(x, "tiempo_muerto_min") or 0 for x in lst), 1),
                       "kg": round(sum(_num(x.granel_kg) or 0 for x in lst), 1)})
    causas = Counter()
    defectos = Counter()
    for r in rows:
        pc = (r.indicadores or {}).get("pausas_por_causa") if isinstance(r.indicadores, dict) else None
        for k, v in (pc if isinstance(pc, dict) else {}).items():
            causas[str(k)] += _num(v) or 0
        for k, v in (r.defectos if isinstance(r.defectos, dict) else {}).items():
            defectos[str(k)] += _num(v) or 0
    semanas = defaultdict(lambda: defaultdict(float))
    productos = defaultdict(float)
    for r in rows:
        lunes = r.fecha - timedelta(days=r.fecha.weekday())
        semanas[lunes][r.linea or "(sin línea)"] += _num(r.granel_kg) or 0
        productos[r.product_code or ""] += _num(r.granel_kg) or 0
    serie_oee = defaultdict(list)
    for r in con_oee:
        serie_oee[r.fecha].append(ind(r, "oee"))
    try:
        cal = rating(prom(con_oee, "oee")) if con_oee else None
    except (TypeError, ValueError, KeyError):  # calificación mal configurada: el tablero se muestra igual
        cal = None
    return {"desde": desde, "hasta": hasta, "partes": len(rows), "oee": prom(con_oee, "oee"),
            "disponibilidad": prom(con_oee, "disponibilidad"), "rendimiento": prom(con_oee, "rendimiento_oee"),
            "calidad": prom(con_oee, "calidad"), "calificacion": cal, "lineas": lineas,
            "causas": [(k, round(v, 1)) for k, v in causas.most_common(12)],
            "defectos": [(k, round(v, 1)) for k, v in defectos.most_common(10)],
            "semanas": sorted(semanas.items()), "productos": sorted(productos.items(), key=lambda x: -x[1])[:15],
            "serie_oee": sorted((d, round(sum(v) / len(v), 1)) for d, v in serie_oee.items()),
            "sin_velocidad": len([r for r in rows if isinstance(r.indicadores, dict) and r.indicadores.get("oee_nota")]),
            "kg_sobrepeso": round(sum(ind(r, "kg_sobrepeso") or 0 for r in rows), 1)}


def productivity(user, desde=None, hasta=None):
    """Productividad por persona en selección manual: horas (fin – inicio – refrigerio) y kg por colaborador."""
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=29)
    acc = defaultdict(lambda: {"horas": 0.0, "kg": 0.0, "partes": 0})
    for r in db().execute(select(ProductionReport).where(ProductionReport.fecha >= desde,
                                                         ProductionReport.fecha <= hasta)).scalars():
        if not can_see_line(user, r.linea):
            continue
        for c in r.colaboradores or []:
            ini, fin = _dt(r.fecha, c.get("inicio")), _dt(r.fecha, c.get("fin"))
            h = 0.0
            if ini and fin:
                if fin < ini:
                    fin += timedelta(days=1)
                h = max(_min(ini, fin) - float(c.get("refrigerio_min") or 0), 0) / 60.0
            a = acc[(c.get("nombre") or "").strip().upper() or "(sin nombre)"]
            a["horas"] += h
            a["kg"] += float(c.get("kg") or 0)
            a["partes"] += 1
    filas = [{"nombre": n, "horas": round(a["horas"], 2), "kg": round(a["kg"], 1), "partes": a["partes"],
              "kg_hora": round(a["kg"] / a["horas"], 1) if a["horas"] else None} for n, a in acc.items()]
    filas.sort(key=lambda f: -(f["kg_hora"] or 0))
    return {"desde": desde, "hasta": hasta, "filas": filas}


# ------------------------------------------------------------------ GS1
def registrar_ean_parte(user, product, ean):
    """V101: desde el nuevo parte se añade un EAN que aún no está en la tabla GS1 (o uno de GS1 sin código SAP) al
    producto que se va a producir. No se cambia un EAN que ya es de otro producto."""
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Añade el EAN Producción al registrar el parte.")
    from .stock import product_kind
    if ((product.tipo or "").upper() or product_kind(product)) != "PT":
        raise BusinessError("El EAN es solo de producto terminado (PT).")
    g = str(ean or "").strip()
    if not g.isdigit() or len(g) not in (8, 12, 13, 14):
        raise BusinessError("EAN inválido: debe tener 8, 12, 13 o 14 dígitos.")
    x = db().get(ProductGTIN, g)
    if x is not None and x.product_code and x.product_code != product.code:
        raise BusinessError(f"El EAN {g} ya corresponde a {x.product_code} ({x.descripcion}): revise la bobina o la "
                            "etiqueta; si GS1 lo cambió, lo corrige Comercial en Configuración.")
    nuevo = x is None
    if nuevo:
        x = ProductGTIN(gtin=g, tipo=f"EAN{len(g)}" if len(g) in (13, 14) else f"GTIN{len(g)}",
                        descripcion=(product.descripcion or "")[:250], marca=(product.marca or "")[:80])
        db().add(x)
    x.product_code = product.code
    db().flush()
    audit(user, "GS1_AGREGADO_PARTE", "ProductGTIN", g, {"codigo": product.code, "nuevo": nuevo})
    return x


def _gs1_perm(user):
    # V76: también la carga Producción (Configuración de Producción), que es quien valida el EAN en el parte
    produccion = has_perm(user, "produccion.configurar") and user.role is not None and user.role.area == "Producción"
    if not (has_perm(user, "comercial.configurar") or produccion):
        raise BusinessError("La tabla GS1 ↔ SAP la cargan Comercial (Jefe o Gerente) y la Jefatura de Producción.")


def save_gtin(user, datos):
    """Alta o actualización de un GTIN desde Configuración comercial."""
    _gs1_perm(user)
    g = str(datos.get("gtin") or "").strip()
    code = str(datos.get("product_code") or "").strip().upper()
    if not g.isdigit() or len(g) not in (8, 12, 13, 14):
        raise BusinessError("GTIN inválido: debe tener 8, 12, 13 o 14 dígitos.")
    if not code:
        raise BusinessError("Indique el código SAP del producto.")
    x = db().get(ProductGTIN, g) or ProductGTIN(gtin=g)
    x.product_code, x.tipo = code, f"EAN{len(g)}" if len(g) in (13, 14) else f"GTIN{len(g)}"
    for f in ("marca", "descripcion", "contenido", "unidad"):
        setattr(x, f, str(datos.get(f) or "").strip()[:250])
    db().add(x)
    db().flush()
    audit(user, "GS1_GUARDADO", "ProductGTIN", g, {"codigo": code})
    return x


def delete_gtin(user, gtin):
    _gs1_perm(user)
    x = db().get(ProductGTIN, str(gtin or "").strip())
    if x is None:
        raise BusinessError("GTIN no encontrado.")
    audit(user, "GS1_RETIRADO", "ProductGTIN", x.gtin, {"codigo": x.product_code})
    db().delete(x)
    db().flush()


def _norm_txt(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t or "").upper())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(t.replace("ARVERJA", "ARVEJA").replace(".", " ").replace(",", " ").replace("*", " ").split())


def _kg_contenido(contenido, unidad):
    try:
        v = float(str(contenido or "").replace(",", "."))
    except ValueError:
        return None
    u = _norm_txt(unidad)
    if u.startswith(("GRAMO", "GR", "G")):
        return v / 1000
    if u.startswith(("KILO", "KG")):
        return v
    return None


def emparejar_gtin(marca, descripcion, contenido="", unidad="", nombre_generico="", variedad="", productos=None):
    """V76: código SAP (solo PT) que corresponde a una fila de la tabla GS1 sin «código interno». Compara la marca, el
    grano (nombre genérico), la variedad y el contenido (450 GR = 0,45 kg) con la descripción y el peso del producto.
    Devuelve el código si hay una sola coincidencia clara; si no, None (queda para asignar a mano)."""
    from .stock import product_kind
    if productos is None:
        productos = [p for p in db().execute(select(Product)).scalars() if ((p.tipo or "").upper() or product_kind(p)) == "PT"]
    kg = _kg_contenido(contenido, unidad)
    claves = [w for w in _norm_txt(f"{nombre_generico} {variedad}").split() if len(w) > 2]
    marca_n = _norm_txt(marca)
    mejores, top = [], 0
    for p in productos:
        d = _norm_txt(f"{p.descripcion} {p.marca}")
        if marca_n and marca_n not in d:
            continue
        if kg is not None and p.peso_kg and abs(p.peso_kg - kg) > 1e-6 and not _multiplo(kg, p.peso_kg):
            continue
        if not claves or not all(c in d for c in claves):
            continue
        pts = len(claves) + (2 if kg is not None and p.peso_kg else 0) + (1 if marca_n else 0)
        extra = len(set(d.split()) - set(_norm_txt(descripcion).split()))  # menos palabras sobrantes, mejor
        score = pts * 100 - extra
        if score > top:
            mejores, top = [p.code], score
        elif score == top:
            mejores.append(p.code)
    if len(mejores) == 1:
        return mejores[0]
    # V160: misma marca, mismo tamaño (de «Contenido» o de la descripción: «X 500 GR») y el mismo producto
    code = _emparejar_por_presentacion(marca, descripcion, contenido, unidad, productos)
    if code:
        return code
    # V103: si no hay una coincidencia exacta, la descripción más parecida (GS1 registra por unidad y SAP puede tener el
    # paquete, o al revés): solo si es clara (bastante parecida y sin empate)
    sug = sugerencias_gtin(marca, descripcion, contenido, unidad, productos, limite=2)
    if sug and sug[0][1] >= 0.6 and (len(sug) == 1 or sug[0][1] - sug[1][1] >= 0.15):
        return sug[0][0]
    return None


_TAM_RE = None


def _kg_texto(t):
    """V160: el tamaño escrito en la descripción («X 500 GR», «500 GRBOLSA», «X 1 KG», «85 G») en kg."""
    import re as _re
    global _TAM_RE
    _TAM_RE = _TAM_RE or _re.compile(r"(\d+(?:[.,]\d+)?)\s*(KILOS?|KGS?|GRAMOS|GRS|GR|G(?![A-Z]))")
    m = _TAM_RE.search(str(t or "").upper())
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    return v if m.group(2).startswith("K") else v / 1000


def _und_texto(t):
    """V160: unidades por paquete escritas en el texto («X 12 UDS», «PAQUETE 4 UNID», «6 UNIDADES»)."""
    import re as _re
    t = str(t or "").upper()
    m = _re.search(r"PAQUETE\s*(?:X\s*)?(\d+)", t) or _re.search(r"(\d+)\s*(?:UNIDADES|UNIDAD|UNID|UNDS?|UDS?)\b", t)
    return int(m.group(1)) if m else None


def _emparejar_por_presentacion(marca, descripcion, contenido, unidad, productos):
    """V160: empareja una fila de GS1 sin código SAP cuando hay un solo PT de la misma marca, del mismo tamaño y cuyo
    nombre (sin marca ni tamaño) está contenido en la descripción de GS1 (QUINUA * 500 G - CANTACLARO ↔ «QUINUA
    CANTACLARO BLANCA BOLSA PLASTICA X 500 GR»). Si existe una variedad más específica del mismo producto en otro tamaño
    (p. ej. «QUINUA ROJA»), no se asigna (queda para asignar a mano). En un paquete (EAN-14) se prefiere el PT del
    paquete con esas unidades; si no existe, el de la unidad."""
    import re as _re
    u = _norm_txt(unidad)
    kg = _kg_contenido(contenido, unidad) or _kg_texto(descripcion)
    und = None
    if u.startswith(("UNID", "UND", "UD")):
        try:
            und = int(float(str(contenido).replace(",", ".")))
        except ValueError:
            und = None
    und = und or _und_texto(descripcion)
    marca_n = _norm_txt(marca)
    if kg is None or not marca_n:
        return None
    marca_t = set(marca_n.split())
    q = _tokens(descripcion) - marca_t

    def nombre(p):
        return {w for w in _tokens(p.descripcion) - marca_t if not _re.fullmatch(r"\d+[A-Z]*", w)}
    de_marca = [p for p in productos if marca_n in _norm_txt(f"{p.descripcion} {p.marca}")]
    cands = []
    for p in de_marca:
        pk = presentacion_maestra(p)
        n = nombre(p)
        if pk and abs(pk - kg) < 1e-6 and n and n <= q:
            cands.append((len(n), p))
    if not cands:
        return None
    mejor = max(c[0] for c in cands)
    top = [p for k, p in cands if k == mejor]
    # una variedad más específica (que también calza con la descripción) existe en otro tamaño: no es seguro
    if any(len(nombre(p)) > mejor and nombre(p) <= q for p in de_marca):
        return None
    if len(top) > 1:  # la unidad y su paquete: según las unidades del EAN
        con = [p for p in top if _und_texto(p.descripcion) == und] if und else []
        sin = [p for p in top if not _und_texto(p.descripcion)]
        top = con if len(con) == 1 else (sin if len(sin) == 1 else top)
    return top[0].code if len(top) == 1 else None


def _multiplo(a, b):
    """True si un peso es múltiplo entero del otro (unidad ↔ paquete: 6 × 450 g = 2.7 kg)."""
    if not a or not b:
        return False
    r = max(a, b) / min(a, b)
    return abs(r - round(r)) < 1e-6 and round(r) >= 2


_RUIDO = {"BOLSA", "PLASTICA", "PLASTICO", "X", "GR", "GRS", "G", "KG", "K", "KILO", "KILOS", "GRAMOS", "UND", "UNID",
          "UNIDADES", "PAQUETE", "PQT", "SACO", "CAJA", "DE", "EL", "LA", "Y", "CON", "EN", "POR"}


def _tokens(t):
    import re as _re
    return {w for w in _norm_txt(t).split() if w not in _RUIDO and not _re.fullmatch(r"[\d.,]+", w) and len(w) > 1}


def sugerencias_gtin(marca, descripcion, contenido="", unidad="", productos=None, limite=3):
    """V103: [(código, parecido 0-1, descripción)] de los PT más parecidos a la fila de GS1, por las palabras de la
    descripción y la marca; el contenido suma si coincide (o si uno es múltiplo del otro: unidad ↔ paquete)."""
    from .stock import product_kind
    if productos is None:
        productos = [p for p in db().execute(select(Product)).scalars() if ((p.tipo or "").upper() or product_kind(p)) == "PT"]
    q = _tokens(f"{descripcion} {marca}")
    if not q:
        return []
    kg = _kg_contenido(contenido, unidad)
    out = []
    for p in productos:
        d = _tokens(f"{p.descripcion} {p.marca}")
        if not d:
            continue
        inter = len(q & d)
        if not inter:
            continue
        score = inter / len(q | d)
        score = 0.7 * score + 0.3 * (inter / len(q))
        pk = presentacion_maestra(p)
        if kg is not None and pk:
            if abs(pk - kg) < 1e-6:
                score += 0.15
            elif _multiplo(kg, pk):
                score += 0.08
            else:
                score -= 0.2
        out.append((p.code, round(min(score, 1.0), 3), p.descripcion))
    out.sort(key=lambda x: -x[1])
    return out[:limite]


def reemparejar_gtins(user):
    """V103: vuelve a emparejar con SAP los EAN de GS1 que quedaron sin código. Devuelve (asignados, siguen_sin)."""
    _gs1_perm(user)
    from .stock import product_kind
    pts = [p for p in db().execute(select(Product)).scalars() if ((p.tipo or "").upper() or product_kind(p)) == "PT"]
    asig = sigue = 0
    for x in db().execute(select(ProductGTIN).where((ProductGTIN.product_code == "") | ProductGTIN.product_code.is_(None))).scalars():
        code = emparejar_gtin(x.marca, x.descripcion, x.contenido, x.unidad, "", "", pts)
        if code:
            x.product_code = code
            asig += 1
        else:
            sigue += 1
    db().flush()
    audit(user, "GS1_REEMPAREJADO", "ProductGTIN", "", {"asignados": asig, "sin_codigo": sigue})
    return asig, sigue


def import_gtins(user, path):
    """Carga la tabla GS1 ↔ SAP desde Excel. Acepta dos formatos:
    - la plantilla propia: GTIN (o EAN), tipo, código SAP, marca, descripción, envase, contenido, unidad;
    - la exportación de GS1 Perú: Estándar (GTIN13/GTIN14), Código (el EAN), Marca, Descripción, Envase, Contenido,
      Unidad, Código interno (el código SAP), Nombre genérico, Variedad…
    V76: el EAN es solo del producto terminado (PT). Las filas sin código SAP se emparejan con el PT por marca, grano,
    variedad y contenido; las que no se pueden emparejar con certeza quedan registradas sin código para asignarlas a
    mano. Reemplaza las filas con el mismo GTIN. Devuelve (cargados, errores, sin_emparejar)."""
    from openpyxl import load_workbook
    from .stock import product_kind
    _gs1_perm(user)
    wb = load_workbook(path, data_only=True, read_only=True)

    def norm(x):
        return " ".join(_norm_txt(x).lower().split())
    hdr, filas = None, []
    # V159: el Excel puede traer muchas hojas (p. ej. «EANS» entre otras): se usa la primera que tenga la columna del EAN
    for ws in [wb.active] + [w for w in wb.worksheets if w is not wb.active]:
        filas = list(ws.iter_rows(values_only=True))
        for i, r in enumerate(filas[:15]):
            cols = [norm(v) for v in r]
            if any(c in ("gtin", "ean", "codigo gtin", "gtin13", "gtin14", "ean13", "ean14", "codigo de barras") for c in cols) \
                    or ("estandar" in cols and "codigo" in cols):
                hdr = i
                break
        if hdr is not None:
            break
    if hdr is None:
        raise BusinessError("No se encontró la columna GTIN / EAN (o «Estándar» y «Código» de GS1).")
    cols = [norm(v) for v in filas[hdr]]

    def col(*nombres):
        return next((j for j, c in enumerate(cols) if c in nombres), None)
    gs1 = "estandar" in cols  # exportación de GS1: «Código» es el EAN y «Código interno» el código SAP
    idx = {"gtin": col("gtin", "ean", "codigo gtin", "gtin13", "gtin14", "ean13", "ean14", "codigo de barras")
           if not gs1 else col("codigo"),
           "tipo": col("tipo", "tipo gtin", "estandar"),
           "product_code": col("codigo interno", "codigo sap", "sap", "articulo") if gs1
           else col("codigo sap", "sap", "codigo", "articulo", "codigo interno"),
           "marca": col("marca"), "descripcion": col("descripcion"), "envase": col("envase"), "contenido": col("contenido"),
           "unidad": col("unidad", "um"), "generico": col("nombre generico"), "variedad": col("variedad")}
    if idx["gtin"] is None:
        raise BusinessError("Falta la columna del GTIN / EAN.")
    pts = [p for p in db().execute(select(Product)).scalars() if ((p.tipo or "").upper() or product_kind(p)) == "PT"]
    pt_codes = {p.code for p in pts}

    def v(r, k):
        j = idx[k]
        return str(r[j] if j is not None and j < len(r) and r[j] is not None else "").strip()
    n, errores, sin = 0, [], []
    for k, r in enumerate(filas[hdr + 1:], start=hdr + 2):
        g = v(r, "gtin").split(".")[0]
        code = v(r, "product_code").upper()
        if not g and not code:
            continue
        if not g.isdigit() or len(g) not in (8, 12, 13, 14):
            errores.append(f"Fila {k}: GTIN inválido «{g}».")
            continue
        auto = False
        if not code:
            code = emparejar_gtin(v(r, "marca"), v(r, "descripcion"), v(r, "contenido"), v(r, "unidad"), v(r, "generico"),
                                  v(r, "variedad"), pts) or ""
            auto = bool(code)
        elif code not in pt_codes:
            errores.append(f"Fila {k}: {code} no es un producto terminado (el EAN es solo de PT).")
            continue
        x = db().get(ProductGTIN, g) or ProductGTIN(gtin=g)
        if code or not x.product_code:  # no borra una asignación hecha a mano si la fila no trae código
            x.product_code = code
        t = v(r, "tipo").upper().replace("GTIN", "EAN")
        x.tipo = t if t in ("EAN13", "EAN14", "EAN8", "EAN12") else f"EAN{len(g)}"
        for f in ("marca", "descripcion", "envase", "contenido", "unidad"):
            if idx[f] is not None:
                setattr(x, f, v(r, f)[:250])
        db().add(x)
        n += 1
        if not x.product_code:
            sin.append(f"{g} · {v(r, 'descripcion')[:60]}")
    db().flush()
    audit(user, "GS1_CARGADO", "ProductGTIN", "", {"filas": n, "errores": len(errores), "sin_codigo": len(sin)})
    return n, errores, sin


def asignar_gtin(user, gtin, product_code):
    """V76: asigna a mano el código SAP (PT) de un GTIN cargado sin emparejar."""
    from .stock import product_kind
    _gs1_perm(user)
    x = db().get(ProductGTIN, str(gtin or "").strip())
    if x is None:
        raise BusinessError("GTIN no encontrado.")
    code = (product_code or "").strip().upper().split(" ")[0]
    p = db().get(Product, code)
    if p is None or ((p.tipo or "").upper() or product_kind(p)) != "PT":
        raise BusinessError("Elija un producto terminado (PT): el EAN es solo de PT.")
    x.product_code = code
    audit(user, "GS1_ASIGNADO", "ProductGTIN", x.gtin, {"codigo": code})
    return x


def corregir_gtin(user, gtin, product_code, motivo):
    """V161: corrige el enlace de un EAN ya asignado (otro PT) o lo quita (queda sin código para asignarlo después).
    Solo Sistemas y la Jefatura de Producción; con motivo; queda en el historial."""
    from .stock import product_kind
    if not has_perm(user, "gs1.corregir"):
        raise BusinessError("La corrección del enlace EAN ↔ SAP la hacen Sistemas y la Jefatura de Producción.")
    x = db().get(ProductGTIN, str(gtin or "").strip())
    if x is None:
        raise BusinessError("GTIN no encontrado.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo de la corrección.")
    code = (product_code or "").strip().upper().split(" ")[0]
    if code:
        p = db().get(Product, code)
        if p is None or ((p.tipo or "").upper() or product_kind(p)) != "PT":
            raise BusinessError("Elija un producto terminado (PT): el EAN es solo de PT.")
    if code == (x.product_code or ""):
        raise BusinessError("El EAN ya está enlazado a ese producto.")
    anterior = x.product_code or ""
    x.product_code = code
    audit(user, "GS1_CORREGIDO", "ProductGTIN", x.gtin, {"anterior": anterior, "nuevo": code, "motivo": motivo.strip(),
                                                          "descripcion": x.descripcion})
    return x


def historial_gtin(limite=50):
    """V161: las últimas correcciones del enlace EAN ↔ SAP."""
    from ..models import AuditLog
    return list(db().execute(select(AuditLog).where(AuditLog.accion == "GS1_CORREGIDO")
                             .order_by(AuditLog.id.desc()).limit(limite)).scalars())


# ------------------------------------------------------------------ Control de producción (formato de Producción)
def control_report(periodo="DIA", fecha=None):
    """Reporte diario, semanal o mensual con el formato enviado por Producción: producción real vs plan y capacidad por
    proceso y línea, horas efectivas, productividad (kg/h), asistencia, hallazgos, situación operativa y acciones."""
    from ..models import Attendance, ProductionPlan
    from .calendar import day_factor, holidays
    fecha = fecha or date.today()
    periodo = periodo if periodo in ("DIA", "SEMANA", "MES") else "DIA"
    if periodo == "SEMANA":
        desde = fecha - timedelta(days=fecha.weekday())
        hasta = desde + timedelta(days=6)
    elif periodo == "MES":
        desde = fecha.replace(day=1)
        hasta = (desde + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    else:
        desde = hasta = fecha
    grupos = param("capacidad_lineas", []) or []
    jornada = {int(k): float(v) for k, v in (param("dias_operacion", {}) or {}).items()}
    feriados = holidays()
    dias = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]
    factor = sum(day_factor(d, feriados, jornada) for d in dias)
    linea_grupo = {l: g["grupo"] for g in grupos for l in g.get("lineas", [])}
    partes = [r for r in db().execute(select(ProductionReport).where(ProductionReport.fecha >= desde,
                                                                     ProductionReport.fecha <= hasta)).scalars()
              if r.estado not in ("PROGRAMADO", "ANULADO")]
    programados = [r for r in db().execute(select(ProductionReport).where(ProductionReport.fecha >= desde,
                                                                          ProductionReport.fecha <= hasta,
                                                                          ProductionReport.estado == "PROGRAMADO")).scalars()]
    plan = defaultdict(float)
    for pl in db().execute(select(ProductionPlan).where(ProductionPlan.periodo == "DIA", ProductionPlan.fecha >= desde,
                                                        ProductionPlan.fecha <= hasta)).scalars():
        p = db().get(Product, pl.product_code)
        kg = pl.cantidad * ((p.peso_kg if p and p.peso_kg else (1 if p and (p.um or "").upper().startswith("K") else 0)))
        plan[linea_grupo.get(pl.line_code, pl.line_code or "")] += kg
    for r in programados:
        plan[linea_grupo.get(r.linea, r.linea)] += r.peso_entrada_kg or 0
    real, horas, paradas = defaultdict(float), defaultdict(float), defaultdict(list)
    for r in partes:
        g = linea_grupo.get(r.linea, r.linea)
        real[g] += (r.granel_kg if r.tipo == "SELECCION" else (r.granel_kg or 0)) or 0
        horas[g] += (r.indicadores or {}).get("horas_efectivas") or r.horas or 0
        for p in r.pausas or []:
            if p.get("fin"):
                m = _min(datetime.fromisoformat(p["inicio"]), datetime.fromisoformat(p["fin"]))
                paradas[g].append((p["causa"], round(m)))
        if r.parada_min and not r.pausas:
            paradas[g].append((r.motivo_parada or "Parada", r.parada_min))
    filas = []
    procesos = {"SELECCION": "Selección", "ENVASADO": "Envasado"}
    for g in grupos:
        cap = float(g.get("kg_dia") or 0) * factor
        pl = plan.get(g["grupo"], 0.0) or 0.0
        base = pl or cap
        rl = real.get(g["grupo"], 0.0)
        h = horas.get(g["grupo"], 0.0)
        proceso = "Empaque manual" if g["lineas"] == ["ENV_MANUAL"] else procesos.get(g.get("proceso"), g.get("proceso", ""))
        filas.append({"proceso": proceso, "grupo": g["grupo"], "capacidad": round(cap, 1), "plan": round(pl, 1),
                      "plan_es_capacidad": not pl, "real": round(rl, 2), "cumplimiento": round(100 * rl / base, 2) if base else None,
                      "horas": round(h, 1), "kg_h": round(rl / h) if h else 0, "paradas": paradas.get(g["grupo"], [])})
    tot_plan = sum(f["plan"] or f["capacidad"] for f in filas)
    tot_real = sum(f["real"] for f in filas)
    tot_h = sum(f["horas"] for f in filas)
    asis = Counter(a.estado for a in db().execute(select(Attendance).where(Attendance.fecha >= desde,
                                                                           Attendance.fecha <= hasta)).scalars())
    presentes = asis.get("ASISTENCIA", 0) + asis.get("TARDANZA", 0)
    total_asis = sum(asis.values())
    hallazgos, situacion, acciones = [], [], []
    cumpl = round(100 * tot_real / tot_plan, 1) if tot_plan else None
    if cumpl is not None:
        hallazgos.append(f"Cumplimiento general de producción: {cumpl}%.")
    con_plan = [f for f in filas if f["plan"] or f["capacidad"]]
    bajos = sorted([f for f in con_plan if f["cumplimiento"] is not None and f["cumplimiento"] < 90], key=lambda f: f["cumplimiento"])
    if bajos:
        hallazgos.append("Líneas con mayor desviación: " + ", ".join(f"{f['grupo']} ({f['cumplimiento']}%)" for f in bajos[:3]) + ".")
    prod_ord = sorted([f for f in filas if f["kg_h"]], key=lambda f: -f["kg_h"])
    if prod_ord:
        hallazgos.append("Mayor productividad: " + ", ".join(f"{f['grupo']} ({f['kg_h']:,} kg/h)" for f in prod_ord[:2]) + ".")
        if len(prod_ord) > 2:
            hallazgos.append("Baja productividad: " + ", ".join(f"{f['grupo']} ({f['kg_h']:,} kg/h)" for f in prod_ord[-2:]) + ".")
    for f in filas:
        if (f["plan"] or f["capacidad"]) and f["real"] == 0:
            situacion.append(f"{f['grupo']}: sin producción registrada.")
            acciones.append(f"Priorizar la recuperación de {f['grupo']}.")
        for causa, m in f["paradas"][:2]:
            situacion.append(f"{f['grupo']}: parada de {m} min por {causa.lower()}.")
    for f in bajos:
        if f["real"]:
            situacion.append(f"{f['grupo']}: bajo rendimiento, {f['kg_h']:,} kg/h.")
            acciones.append(f"Mejorar el desempeño de {f['grupo']}.")
    altos = [f for f in filas if f["cumplimiento"] is not None and f["cumplimiento"] >= 100]
    if altos:
        acciones.insert(0, "Mantener el ritmo en " + " y ".join(f["grupo"] for f in altos[:3]) + ".")
    acciones.append("Seguimiento diario al cumplimiento del plan.")
    return {"periodo": periodo, "fecha": fecha, "desde": desde, "hasta": hasta, "filas": filas, "total_plan": round(tot_plan, 1),
            "total_real": round(tot_real, 2), "cumplimiento": cumpl, "horas": round(tot_h, 1),
            "productividad": round(tot_real / tot_h) if tot_h else 0, "asistencia": dict(asis), "presentes": presentes,
            "asistencia_pct": round(100 * presentes / total_asis) if total_asis else None, "hallazgos": hallazgos,
            "situacion": situacion or ["Sin paradas registradas en el periodo."], "acciones": acciones}


# ------------------------------------------------------------------ V18: exportación del control de producción
def control_excel(d):
    """Control de producción en Excel, con el mismo contenido de la pantalla (indicadores, desempeño por línea,
    hallazgos, situación y acciones)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    VERDE, GRIS, ROJO, AMBAR = "0E7A3D", "F3F4F6", "C62828", "B45309"
    fino = Side(style="thin", color="D1D5DB")
    caja = Border(left=fino, right=fino, top=fino, bottom=fino)
    wb = Workbook()
    ws = wb.active
    ws.title = "Control de producción"
    ws.sheet_view.showGridLines = False
    nombre = {"DIA": "diario", "SEMANA": "semanal", "MES": "mensual"}[d["periodo"]]
    ws["A1"] = f"CONTROL DE PRODUCCIÓN {d['fecha'].year} · reporte {nombre}"
    ws["A1"].font = Font(bold=True, size=14, color=VERDE)
    ws["A2"] = f"Del {d['desde']:%d/%m/%Y} al {d['hasta']:%d/%m/%Y}"
    ws["A2"].font = Font(size=10, color="6B7280")
    kpis = [("Producción real (kg)", d["total_real"]), ("Plan (kg)", d["total_plan"]),
            ("Cumplimiento (%)", d["cumplimiento"]), ("Horas efectivas", d["horas"]), ("Productividad (kg/h)", d["productividad"]),
            ("Asistencia (%)", d.get("asistencia_pct"))]
    for i, (k, v) in enumerate(kpis):
        c = ws.cell(row=4, column=1 + i, value=k)
        c.font, c.fill, c.border = Font(bold=True, size=9, color="374151"), PatternFill("solid", fgColor=GRIS), caja
        c.alignment = Alignment(wrap_text=True, vertical="center")
        v_ = ws.cell(row=5, column=1 + i, value=v)
        color = "111827"
        if k.startswith("Cumplimiento") and v is not None:
            color = VERDE if v >= 90 else (AMBAR if v >= 75 else ROJO)
        v_.font, v_.border = Font(bold=True, size=13, color=color), caja
        v_.number_format = "#,##0.0"
    cab = ["Proceso", "Línea", "Cap. teórica (kg)", "Plan (kg)", "Real (kg)", "% Cumpl.", "Horas efectivas", "kg/h"]
    for j, h in enumerate(cab, 1):
        c = ws.cell(row=7, column=j, value=h)
        c.font, c.fill, c.border = Font(bold=True, color="FFFFFF", size=9), PatternFill("solid", fgColor=VERDE), caja
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    r = 8
    for f in d["filas"]:
        vals = [f["proceso"], f["grupo"], f["capacidad"], f["plan"] or f["capacidad"], f["real"], f["cumplimiento"], f["horas"], f["kg_h"]]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=j, value=v)
            c.border = caja
            if j >= 3:
                c.number_format = "#,##0.0"
            if j == 6 and v is not None:
                c.font = Font(bold=True, color=VERDE if v >= 90 else (AMBAR if v >= 75 else ROJO))
        r += 1
    for j, v in enumerate(["TOTAL", "", None, d["total_plan"], d["total_real"], d["cumplimiento"], d["horas"], d["productividad"]], 1):
        c = ws.cell(row=r, column=j, value=v)
        c.font, c.fill, c.border = Font(bold=True), PatternFill("solid", fgColor=GRIS), caja
        if j >= 3:
            c.number_format = "#,##0.0"
    r += 2
    for titulo, lst in (("Hallazgos", d.get("hallazgos") or []), ("Situación operativa", d.get("situacion") or []),
                        ("Acciones", d.get("acciones") or [])):
        ws.cell(row=r, column=1, value=titulo).font = Font(bold=True, color=VERDE)
        r += 1
        for x in lst:
            ws.cell(row=r, column=1, value=f"• {x}")
            r += 1
        r += 1
    for col, w in zip("ABCDEFGH", (14, 22, 16, 14, 14, 11, 14, 11)):
        ws.column_dimensions[col].width = w
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ V103: eliminar partes de prueba
def eliminar(user, r, motivo):
    """Elimina un parte (p. ej. uno de prueba, programado o registrado) con motivo. El parte no mueve stock; lo que lo
    menciona (observaciones de línea, registros de Calidad) se conserva sin el enlace. Queda en auditoría con su detalle."""
    from sqlalchemy import update
    from ..models import LineObservation, MermaValidation, QualityRecord
    if not has_perm(user, "produccion.parte_eliminar"):
        raise BusinessError("Elimina partes la Jefatura de Producción o Sistemas.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo (por ejemplo: parte de prueba).")
    detalle = {"linea": r.linea, "producto": r.product_code, "fecha": r.fecha.isoformat() if r.fecha else "",
               "estado": r.estado, "of": r.of, "lote": r.lote_pt or r.lote, "kg_mp": r.peso_entrada_kg, "motivo": motivo[:300]}
    rid = r.id
    db().execute(update(LineObservation).where(LineObservation.report_id == rid).values(report_id=None))
    for mv in db().execute(select(MermaValidation).where(MermaValidation.report_id == rid)).scalars():
        db().delete(mv)
    db().execute(update(QualityRecord).where(QualityRecord.referencia_tipo == "PARTE", QualityRecord.referencia_id == rid)
                 .values(referencia_tipo="PARTE_ELIMINADO"))
    db().delete(r)
    db().flush()
    audit(user, "PARTE_ELIMINADO", "ProductionReport", rid, detalle)
    return detalle
