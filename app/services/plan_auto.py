"""V217 (16-dic-2026): planificación automática de producción por línea y día, como la hoja del Jefe de Producción.

Pedido del usuario: «te adjunto cómo lo planifica el actual jefe de producción, también para que lo planifiques».
Respuestas del usuario: la capacidad diaria de cada línea es la «cuota» de su hoja; la selección manual, según el
histórico de partes de cada producto; la línea de cada producto, según dónde se produjo en sus partes anteriores
(si no tiene, la asigna el Jefe de Producción).

Qué se planifica (propuesta; el Jefe la revisa y la pasa al plan con un botón):
1. Lo «no programado» del cruce con el picking (riesgo_entrega): por producto y fecha límite de picking de cada OV.
2. La MP que falta para esos PT/MQ (lista de materiales y stock libre), con fecha límite un día hábil antes del primer
   día en que se envasa el PT.
Se asigna primero lo de fecha límite más cercana (la OV que despacha antes), en la línea del producto, desde mañana,
usando la capacidad libre de cada día (sábado media jornada; domingo, feriado o día no laborable de Producción, nada) y
descontando lo que ya está programado en esa línea y día."""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Product, ProductionPlan, ProductionReport
from .core import BusinessError, audit, param

TOL = 1e-6
# capacidad por día de la hoja del Jefe de Producción (16-dic-2026): «Cuota Truer», «Cuota IQ+», «Cuota Raumak's»…
CAPACIDADES = {
    "TRUER": {"cap": 24000, "um": "KG", "nombre": "Truer (selección)"},
    "CIMBRIA": {"cap": 28000, "um": "KG", "nombre": "IQ+ (selección óptica)"},
    "R1": {"cap": 46080, "um": "UND", "nombre": "Raumak 1 y 2"},
    "R3": {"cap": 5760, "um": "UND", "nombre": "Raumak 3"},
    "FAMIPACK": {"cap": 19200, "um": "UND", "nombre": "Famipack 4 (granos)"},
    "ENV_MANUAL_500G": {"cap": 1440, "um": "UND", "nombre": "Envasado manual 500 G", "linea": "ENV_MANUAL"},
    "ENV_MANUAL_5KG": {"cap": 2400, "um": "UND", "nombre": "Envasado manual 5 KG", "linea": "ENV_MANUAL"},
    "SEL_MANUAL": {"cap": 2400, "um": "KG", "nombre": "Selección manual (según histórico del producto)"},
}
ALIAS = {"R2": "R1", "R1&R2": "R1", "R1R2": "R1", "IQ": "CIMBRIA", "IQ+": "CIMBRIA", "IQ+CIMB": "CIMBRIA"}


def capacidades():
    c = {k: dict(v) for k, v in CAPACIDADES.items()}
    for k, v in (param("plan_auto_capacidades", {}) or {}).items():  # ajustes del Jefe de Producción
        if k in c and isinstance(v, (int, float)):
            c[k]["cap"] = float(v)
    return c


def _norm_linea(l):
    x = (l or "").strip().upper().replace(" ", "")
    return ALIAS.get(x, x)


def linea_de(code, ku):
    """La línea donde más se produjo el artículo en sus partes del último año (ENV_MANUAL se separa por presentación)."""
    desde = date.today() - timedelta(days=365)
    cuenta = defaultdict(float)
    for r in db().execute(select(ProductionReport).where(ProductionReport.product_code == code,
                                                         ProductionReport.fecha >= desde)).scalars():
        cuenta[_norm_linea(r.linea)] += r.peso_entrada_kg or 1
    if not cuenta:
        return ""
    l = max(cuenta.items(), key=lambda x: x[1])[0]
    if l == "ENV_MANUAL":
        return "ENV_MANUAL_500G" if (ku or 0) <= 1 + 1e-9 else "ENV_MANUAL_5KG"
    return l


def cap_sel_manual(code):
    """Selección manual: kg por día según el histórico de partes del producto (kg de entrada / días con parte)."""
    desde = date.today() - timedelta(days=365)
    kg, dias = 0.0, set()
    for r in db().execute(select(ProductionReport).where(ProductionReport.product_code == code,
                                                         ProductionReport.fecha >= desde)).scalars():
        if _norm_linea(r.linea) == "SEL_MANUAL" and r.peso_entrada_kg:
            kg += r.peso_entrada_kg
            dias.add(r.fecha)
    return kg / len(dias) if dias else None


def _factor(d, fer):
    from .calendar import day_factor
    from .dias_no_laborables import es_no_laborable
    return 0.0 if es_no_laborable("Producción", d) else day_factor(d, fer)


def _habil_antes(d, fer):
    x = d - timedelta(days=1)
    for _ in range(30):
        if _factor(x, fer) > 0:
            return x
        x -= timedelta(days=1)
    return x


def _ya_programado(desde, hasta, caps):
    """Carga ya programada por línea y día (en la unidad de la línea)."""
    from .orders import kg_unidad
    carga = defaultdict(float)
    for p in db().execute(select(ProductionPlan).where(ProductionPlan.periodo == "DIA", ProductionPlan.fecha >= desde,
                                                       ProductionPlan.fecha <= hasta)).scalars():
        l = _norm_linea(p.line_code)
        ku = kg_unidad(p.product) or 1
        if l == "ENV_MANUAL":
            l = "ENV_MANUAL_500G" if ku <= 1 + 1e-9 else "ENV_MANUAL_5KG"
        if l in caps:
            carga[(l, p.fecha)] += (p.cantidad or 0) * (ku if caps[l]["um"] == "KG" else 1)
    return carga


def proponer(dias=14, hoy=None):
    from . import riesgo_entrega as re_
    from .calendar import holidays
    from .orders import kg_unidad
    from .pendiente_producto import componentes
    hoy = hoy or date.today()
    caps = capacidades()
    fer = holidays()
    inicio = hoy + timedelta(days=1)
    dias_l = [inicio + timedelta(days=i) for i in range(int(dias))]
    carga = _ya_programado(inicio, dias_l[-1], caps)
    # 1) lo no programado, por producto y fecha límite
    items = {}
    for x in re_.calcular(hoy=hoy):
        if x["no_programado"] <= TOL:
            continue
        lim = max(x["limite_picking"] or x["despacho"], inicio)
        k = (x["codigo"], lim)
        it = items.setdefault(k, {"codigo": x["codigo"], "descripcion": x["descripcion"], "ku": x["ku"] or 1,
                                  "cantidad": 0.0, "limite": lim, "despacho": x["despacho"], "ovs": set(),
                                  "clientes": set(), "tipo": "OV"})
        it["cantidad"] += x["no_programado"]
        it["ovs"].add(x["ov"])
        it["clientes"].add(x["cliente"])
        it["despacho"] = min(it["despacho"], x["despacho"]) if it["despacho"] else x["despacho"]
    lista = sorted(items.values(), key=lambda i: (i["limite"], i["codigo"]))
    sel_cap = {}

    def _asignar(it):
        ku = it["ku"]
        l = linea_de(it["codigo"], ku)
        it["linea"] = l
        it["dias"] = []
        if l not in caps:
            it["estado"] = "SIN_LINEA"
            return
        cap = caps[l]
        if l == "SEL_MANUAL":
            if it["codigo"] not in sel_cap:
                sel_cap[it["codigo"]] = cap_sel_manual(it["codigo"]) or cap["cap"]
            cap = {**cap, "cap": sel_cap[it["codigo"]]}
        falta = it["cantidad"] * (ku if cap["um"] == "KG" else 1)  # en la unidad de la línea
        for d in dias_l:
            if falta <= TOL:
                break
            libre = cap["cap"] * _factor(d, fer) - carga[(l, d)]
            if libre <= TOL:
                continue
            q = min(libre, falta)
            carga[(l, d)] += q
            falta -= q
            it["dias"].append({"fecha": d, "cantidad": q / (ku if cap["um"] == "KG" else 1), "um_linea": cap["um"],
                               "en_linea": q})
        it["fin"] = it["dias"][-1]["fecha"] if it["dias"] else None
        it["sin_capacidad"] = falta / (ku if cap["um"] == "KG" else 1) if falta > TOL else 0.0
        if it["sin_capacidad"]:
            it["estado"] = "SIN_CAPACIDAD"
        elif it["fin"] and it["fin"] > it["limite"]:
            it["estado"] = "DESPUES_DEL_LIMITE" if it["fin"] <= (it["despacho"] or it["fin"]) else "TARDE"
        else:
            it["estado"] = "A_TIEMPO"

    for it in lista:
        _asignar(it)
    # 2) la MP que falta para los PT/MQ planificados
    filas = [{"codigo": it["codigo"], "a_producir": it["cantidad"]} for it in lista if it["codigo"][:2] in ("PT", "MQ")]
    mp_items = []
    if filas:
        comps, _ = componentes(filas)
        primero = {}
        for it in lista:
            if it.get("dias"):
                primero[it["codigo"]] = min(primero.get(it["codigo"], it["dias"][0]["fecha"]), it["dias"][0]["fecha"])
        for c in comps:
            if c["grupo"] != "MP" or c["falta"] <= TOL:
                continue
            fechas = [primero[p] for p in c["para"] if p in primero]
            lim = _habil_antes(min(fechas), fer) if fechas else inicio
            p = db().get(Product, c["codigo"])
            mp_items.append({"codigo": c["codigo"], "descripcion": c["descripcion"], "ku": kg_unidad(p) or 1,
                             "cantidad": c["falta"], "limite": max(lim, inicio), "despacho": None,
                             "ovs": set(), "clientes": set(), "tipo": "MP para " + ", ".join(c["para"][:4])})
        for it in sorted(mp_items, key=lambda i: i["limite"]):
            _asignar(it)
    todo = lista + mp_items
    for it in todo:
        it["ovs"] = sorted(it["ovs"])
        it["clientes"] = sorted(it["clientes"])
    # grilla como la hoja: línea × día
    grilla = {l: {"codigo": l, "nombre": c["nombre"], "um": c["um"], "cap": c["cap"], "dias": {}} for l, c in caps.items()}
    for it in todo:
        for d in it.get("dias", []):
            g = grilla[it["linea"]]["dias"].setdefault(d["fecha"], {"items": [], "total": 0.0})
            g["items"].append({"codigo": it["codigo"], "descripcion": it["descripcion"], "cantidad": d["cantidad"],
                               "en_linea": d["en_linea"], "tipo": it["tipo"], "ovs": it["ovs"]})
            g["total"] += d["en_linea"]
    for l, g in grilla.items():
        for d in dias_l:
            x = g["dias"].setdefault(d, {"items": [], "total": 0.0})
            x["ya"] = carga[(l, d)] - x["total"]
            capd = g["cap"] * _factor(d, fer)
            x["cap"] = capd
            x["pct"] = round(100 * (x["total"] + x["ya"]) / capd, 0) if capd > TOL else None
    return {"items": todo, "grilla": grilla, "dias": dias_l, "hoy": hoy}


def aplicar(user, propuesta, codigos=None):
    """Pasa la propuesta al plan diario (origen SISTEMA), por línea y día. codigos: solo esos artículos."""
    from .core import has_perm
    if not has_perm(user, "produccion.programar"):
        raise BusinessError("Pasa la propuesta al plan el Jefe o el Asistente de Producción.")
    caps = capacidades()
    n = 0
    for it in propuesta["items"]:
        if codigos and it["codigo"] not in codigos:
            continue
        if it.get("linea") not in caps:
            continue
        from ..models import ProductionLine
        linea = caps[it["linea"]].get("linea", it["linea"])
        nombre_l = caps[it["linea"]]["nombre"]
        if db().get(ProductionLine, linea) is None:  # línea aún no creada en el módulo: va en el comentario
            linea = None
        for d in it.get("dias", []):
            db().add(ProductionPlan(periodo="DIA", fecha=d["fecha"], product_code=it["codigo"],
                                    cantidad=round(d["cantidad"], 3), line_code=linea, origen="SISTEMA",
                                    comentario=(f"Plan automático (V217) · {nombre_l}: " + it["tipo"]
                                                + (" · OV " + ", ".join(it["ovs"][:8]) if it["ovs"] else ""))[:500],
                                    user_id=user.id))
            n += 1
    audit(user, "PLAN_AUTOMATICO", "ProductionPlan", "", {"filas": n, "codigos": codigos or "todos"})
    db().flush()
    return n
