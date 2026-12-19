"""V259 (19-dic-2026): gráficos de asistencia por área, cómo fluctúa la de cada colaborador y sugerencias de eficiencia.

«Quiero ver el gráfico del personal en asistencia en cada área (ej. Producción ver su asistencia), cómo fluctúa la
asistencia, tardanzas y demás de cada colaborador, y que nos hagas sugerencias de eficiencia: si en manual Teresa es
más rápida seleccionando X producto, que ella lo haga, y buscar especialización.»

- Control diario del área: cuántos con asistencia, tardanza, falta, vacaciones, descanso médico y sin marcar.
- Por día del período: % de asistencia (asistencia + tardanza sobre lo registrado).
- Por colaborador: sus días de cada estado, su % de asistencia y una fila con la marca de cada día.
- Sugerencias:
  * especialización: en los partes (selección manual y demás líneas que registran kg por persona), quién rinde más kg/h
    en cada producto frente al promedio del producto → «que lo haga ella/él»;
  * asistencia: tardanzas o faltas repetidas y el día de la semana con más faltas.
Solo lee: no cambia nada."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Attendance, ProductionReport, Worker
from .attendance import es_colaborador, visible_areas

ORDEN = ["ASISTENCIA", "TARDANZA", "FALTA", "VACACIONES", "DESCANSO MÉDICO"]
CORTO = {"ASISTENCIA": "A", "TARDANZA": "T", "FALTA": "F", "VACACIONES": "V", "DESCANSO MÉDICO": "DM"}
PRESENTE = ("ASISTENCIA", "TARDANZA")
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def areas_de(user):
    vis = visible_areas(user)
    if vis is None:
        todas = {w.area or "Producción" for w in db().execute(select(Worker).where(Worker.activo.is_(True))).scalars()}
        return sorted(todas) or ["Producción"]
    return sorted(vis) or ["Producción"]


def analisis(user, area=None, desde=None, hasta=None, dia=None):
    areas = areas_de(user)
    area = area if area in areas else areas[0]
    hasta = hasta or date.today()
    desde = desde or hasta.replace(day=1)
    if desde > hasta:
        desde, hasta = hasta, desde
    dia = dia or hasta
    ws = [w for w in db().execute(select(Worker).where(Worker.activo.is_(True)).order_by(Worker.nombre)).scalars()
          if (w.area or "Producción") == area and es_colaborador(w.nombre)]
    ids = {w.id for w in ws}
    marcas = [a for a in db().execute(select(Attendance).where(Attendance.fecha >= min(desde, dia),
                                                               Attendance.fecha <= max(hasta, dia))).scalars()
              if a.worker_id in ids]
    # control diario
    hoy = Counter(a.estado for a in marcas if a.fecha == dia)
    sin_marcar = len(ws) - sum(hoy.values())
    diario = [(e, hoy.get(e, 0)) for e in ORDEN] + [(e, n) for e, n in hoy.items() if e not in ORDEN]
    # por día del período
    por_fecha = defaultdict(Counter)
    for a in marcas:
        if desde <= a.fecha <= hasta:
            por_fecha[a.fecha][a.estado] += 1
    serie = []
    for f in sorted(por_fecha):
        c = por_fecha[f]
        tot = sum(c.values())
        serie.append({"fecha": f, "presentes": sum(c[e] for e in PRESENTE), "total": tot,
                      "pct": round(100.0 * sum(c[e] for e in PRESENTE) / tot, 1) if tot else None,
                      "faltas": c.get("FALTA", 0), "tardanzas": c.get("TARDANZA", 0)})
    # por colaborador
    fechas = sorted(por_fecha)
    por_w = defaultdict(dict)
    for a in marcas:
        if desde <= a.fecha <= hasta:
            por_w[a.worker_id][a.fecha] = a.estado
    personas = []
    for w in ws:
        m = por_w.get(w.id, {})
        c = Counter(m.values())
        tot = sum(c.values())
        personas.append({"w": w, "conteo": c, "total": tot,
                         "pct": round(100.0 * sum(c[e] for e in PRESENTE) / tot, 1) if tot else None,
                         "dias": [(f, m.get(f)) for f in fechas]})
    sugerencias = _sug_asistencia(personas, marcas, desde, hasta) + _sug_especializacion(area, desde, hasta)
    return {"areas": areas, "area": area, "desde": desde, "hasta": hasta, "dia": dia, "diario": diario,
            "sin_marcar": max(sin_marcar, 0), "plantilla": len(ws), "serie": serie, "personas": personas,
            "fechas": fechas, "sugerencias": sugerencias}


def _sug_asistencia(personas, marcas, desde, hasta):
    out = []
    for p in personas:
        t, f = p["conteo"].get("TARDANZA", 0), p["conteo"].get("FALTA", 0)
        if t >= 3:
            out.append({"tipo": "Asistencia", "prioridad": 2,
                        "texto": f"{p['w'].nombre} llegó tarde {t} veces del {desde:%d/%m} al {hasta:%d/%m}: conversar el "
                                 "horario o revisar su traslado."})
        if f >= 2:
            out.append({"tipo": "Asistencia", "prioridad": 1,
                        "texto": f"{p['w'].nombre} faltó {f} días en el período: revisar el motivo y cubrir su puesto con "
                                 "alguien entrenado en sus productos."})
    faltas_dia = Counter(a.fecha.weekday() for a in marcas if a.estado == "FALTA" and desde <= a.fecha <= hasta)
    if sum(faltas_dia.values()) >= 4:
        d, n = faltas_dia.most_common(1)[0]
        if n >= 2 and n >= 0.4 * sum(faltas_dia.values()):
            out.append({"tipo": "Asistencia", "prioridad": 2,
                        "texto": f"Los {DIAS[d]} concentran {n} de {sum(faltas_dia.values())} faltas: programar ese día "
                                 "con más personal de reserva o lo menos urgente."})
    return out


def _nombre(c, workers):
    n = (c.get("nombre") or "").strip()
    if not n and str(c.get("worker_id") or "").isdigit():
        w = workers.get(int(c["worker_id"]))
        n = w.nombre if w else ""
    return n.strip().upper()


def productividad(area, desde, hasta):
    """kg/h por persona y producto en los partes del período que registran kg y horas por persona."""
    if area != "Producción":
        return {}
    workers = {w.id: w for w in db().execute(select(Worker)).scalars()}
    acc = defaultdict(lambda: {"kg": 0.0, "horas": 0.0, "partes": 0})
    for r in db().execute(select(ProductionReport).where(ProductionReport.fecha >= desde,
                                                         ProductionReport.fecha <= hasta)).scalars():
        for c in r.colaboradores or []:
            kg, h = float(c.get("kg") or 0), c.get("horas")
            if h in (None, ""):
                from .sel_manual import horas as _h
                h = _h(c.get("inicio"), c.get("fin"), float(c.get("refrigerio_min") or 0))
            h = float(h or 0)
            n = _nombre(c, workers)
            if not n or n in ("ZARANDA", "EXTERNO") or kg <= 0 or h <= 0:
                continue
            k = (r.linea, r.product_code, n)
            acc[k]["kg"] += kg
            acc[k]["horas"] += h
            acc[k]["partes"] += 1
    return acc


def _sug_especializacion(area, desde, hasta, minimo=1.15):
    from ..models import Product
    acc = productividad(area, desde, hasta)
    por_prod = defaultdict(list)
    for (linea, prod, n), v in acc.items():
        if v["horas"] >= 1:
            por_prod[(linea, prod)].append((n, v["kg"] / v["horas"], v))
    out = []
    for (linea, prod), xs in por_prod.items():
        if len(xs) < 2:
            continue
        prom = sum(x[1] for x in xs) / len(xs)
        mejor = max(xs, key=lambda x: x[1])
        if prom > 0 and mejor[1] >= minimo * prom:
            p = db().get(Product, prod)
            desc = p.descripcion if p else prod
            out.append({"tipo": "Especialización", "prioridad": 1, "ratio": mejor[1] / prom,
                        "texto": f"{mejor[0]} rinde {mejor[1]:.1f} kg/h en {desc} ({linea}), "
                                 f"{100 * (mejor[1] / prom - 1):.0f} % más que el promedio ({prom:.1f} kg/h, {len(xs)} "
                                 "personas): que esa persona lo haga cuando toque y que enseñe su forma de trabajo."})
    out.sort(key=lambda x: -x["ratio"])
    return out[:12]


def ranking(area, desde, hasta):
    """[{linea, producto, descripcion, filas: [(nombre, kg, horas, kg_h)]}] para la tabla de productividad."""
    from ..models import Product
    acc = productividad(area, desde, hasta)
    por = defaultdict(list)
    for (linea, prod, n), v in acc.items():
        if v["horas"] > 0:
            por[(linea, prod)].append((n, round(v["kg"], 1), round(v["horas"], 2), round(v["kg"] / v["horas"], 1)))
    out = []
    for (linea, prod), fs in sorted(por.items()):
        p = db().get(Product, prod)
        out.append({"linea": linea, "producto": prod, "descripcion": p.descripcion if p else "",
                    "filas": sorted(fs, key=lambda x: -x[3])})
    return out
