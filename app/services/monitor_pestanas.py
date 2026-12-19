"""V256 (19-dic-2026): en el Monitoreo en tiempo real, «que figuren las pestañas que encuentras en el Excel e ir viendo
en una tabla el listado general» (CONTROL DE PRODUCCIÓN: ENV. MANUAL, ENVASADO R1 R2 R3, IQ+CIMB, TRUER, CANARIO SUMAQ,
SEL. MANUAL).

Cada pestaña lista los partes de su línea con las columnas de su hoja que el parte tiene (los «# 1 … # 20» de la hoja se
resumen en el total de sacos o unidades). «General» junta todas las líneas. Solo lectura."""
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ProductionReport, Worker


def _h(v):
    return v or ""


def _n(v, d=2):
    return None if v is None else round(float(v), d)


def _plan(r):
    return (r.programa or {}).get("kg") or r.peso_entrada_kg


def _colab(r, workers):
    out = []
    for c in r.colaboradores or []:
        n = c.get("nombre") or (workers.get(int(c["worker_id"])) if str(c.get("worker_id") or "").isdigit() else "")
        if n:
            out.append(n)
    return ", ".join(out)


def _paquetes(r):
    return round(r.unidades / r.und_paquete, 2) if r.unidades and r.und_paquete else None


def _ind(r, k):
    return (r.indicadores or {}).get(k)


ENVASADO = [("FECHA", lambda r, w: r.fecha), ("LÍNEA", lambda r, w: r.linea), ("# OP", lambda r, w: r.op),
            ("HORA INICIO", lambda r, w: _h(r.hora_inicio)), ("HORA FIN", lambda r, w: _h(r.hora_fin)),
            ("TURNO", lambda r, w: r.turno), ("CANT. PLANIFICADA KG", lambda r, w: _n(_plan(r))),
            ("CLIENTE", lambda r, w: r.cliente), ("CÓDIGO", lambda r, w: r.product_code),
            ("DESCRIPCIÓN", lambda r, w: r.product.descripcion if r.product else ""),
            ("PRESENT.", lambda r, w: r.presentacion_kg), ("LOTE PT", lambda r, w: r.lote_pt),
            ("F.V.", lambda r, w: r.fv_pt), ("UND X PQT", lambda r, w: r.und_paquete),
            ("TOTAL UNID", lambda r, w: _n(r.unidades, 0)), ("LOTE MP", lambda r, w: r.lote),
            ("F.V. MP", lambda r, w: r.fv_mp), ("PESO X SACO", lambda r, w: r.peso_saco_kg),
            ("# SACOS", lambda r, w: r.sacos), ("SALDO MP", lambda r, w: r.saldo_mp_kg),
            ("SOBRANTE MP", lambda r, w: r.sobrante_kg or None), ("TOTAL MP KG", lambda r, w: _n(r.peso_entrada_kg)),
            ("PQT.", lambda r, w: _paquetes(r)), ("PESO PROM", lambda r, w: _ind(r, "peso_promedio")),
            ("% REND.", lambda r, w: r.rendimiento_pct), ("OF", lambda r, w: r.of), ("ESTADO", lambda r, w: r.estado),
            ("OBSERVACIÓN", lambda r, w: r.observacion), ("PARADA (min)", lambda r, w: r.parada_min),
            ("REFRIG. (min)", lambda r, w: r.refrigerio_min), ("TOTAL HR", lambda r, w: r.horas),
            ("RATIO", lambda r, w: r.ratio_kg_hora), ("MAQUINISTA", lambda r, w: r.maquinista),
            ("COLABORADORES", _colab)]
SELECCION = [("FECHA", lambda r, w: r.fecha), ("# OP", lambda r, w: r.op), ("HORA INICIO", lambda r, w: _h(r.hora_inicio)),
             ("HORA FIN", lambda r, w: _h(r.hora_fin)), ("TURNO", lambda r, w: r.turno), ("CLIENTE", lambda r, w: r.cliente),
             ("CANT. PLANIFICADA", lambda r, w: _n(_plan(r))), ("CÓDIGO", lambda r, w: r.product_code),
             ("MP", lambda r, w: r.product.descripcion if r.product else ""),
             ("CALIDAD", lambda r, w: _ind(r, "calidad")), ("LOTE", lambda r, w: r.lote), ("F.V.", lambda r, w: r.fv_mp),
             ("PESO KG", lambda r, w: r.peso_saco_kg), ("# SACOS", lambda r, w: r.sacos),
             ("SALDO", lambda r, w: r.saldo_mp_kg), ("GRANEL", lambda r, w: _n(r.granel_kg) or None),
             ("MP", lambda r, w: _n(r.mp_kg) or None), ("CAL3", lambda r, w: _n(r.cal3_kg) or None),
             ("DESM.", lambda r, w: _n(r.desmedro_kg)), ("TOTAL", lambda r, w: _n(r.peso_entrada_kg)),
             ("% REND. GLOBAL", lambda r, w: r.rendimiento_pct), ("% DESM", lambda r, w: r.desmedro_pct),
             ("OF", lambda r, w: r.of), ("ESTADO", lambda r, w: r.estado), ("OBSERVACIÓN", lambda r, w: r.observacion),
             ("PARADA (min)", lambda r, w: r.parada_min), ("REFRIG. (min)", lambda r, w: r.refrigerio_min),
             ("TOTAL HR", lambda r, w: r.horas), ("RATIO KG / HR", lambda r, w: r.ratio_kg_hora),
             ("COLABORADORES", _colab)]
SEL_MANUAL = [("FECHA", lambda r, w: r.fecha), ("TURNO", lambda r, w: r.turno), ("CÓDIGO GR / MP", lambda r, w: r.product_code),
              ("DESCRIPCIÓN", lambda r, w: r.product.descripcion if r.product else ""),
              ("CALIDAD", lambda r, w: _ind(r, "calidad")), ("LOTE", lambda r, w: r.lote),
              ("PESO KG", lambda r, w: r.peso_saco_kg), ("SELECCIÓN", _colab), ("TOTAL HORAS", lambda r, w: r.horas),
              ("TOTAL DE SACOS", lambda r, w: r.sacos), ("SALDO - KG", lambda r, w: r.saldo_mp_kg),
              ("TOTAL MP - KG", lambda r, w: _n(r.mp_kg)), ("TOTAL DESMEDRO", lambda r, w: _n(r.desmedro_kg)),
              ("TOTAL", lambda r, w: _n(r.peso_entrada_kg)), ("% REND. GLOBAL", lambda r, w: r.rendimiento_pct),
              ("% DESM", lambda r, w: r.desmedro_pct), ("OF", lambda r, w: r.of), ("ESTADO", lambda r, w: r.estado),
              ("OBSERVACIÓN", lambda r, w: r.observacion), ("CLIENTE", lambda r, w: r.cliente),
              ("RATIO", lambda r, w: r.ratio_kg_hora)]
GENERAL = [("FECHA", lambda r, w: r.fecha), ("LÍNEA", lambda r, w: r.linea), ("TURNO", lambda r, w: r.turno),
           ("HORA INICIO", lambda r, w: _h(r.hora_inicio)), ("HORA FIN", lambda r, w: _h(r.hora_fin)),
           ("CÓDIGO", lambda r, w: r.product_code), ("DESCRIPCIÓN", lambda r, w: r.product.descripcion if r.product else ""),
           ("CLIENTE", lambda r, w: r.cliente), ("LOTE", lambda r, w: r.lote or r.lote_pt),
           ("KG MP", lambda r, w: _n(r.peso_entrada_kg)), ("UNIDADES", lambda r, w: _n(r.unidades, 0)),
           ("% REND.", lambda r, w: r.rendimiento_pct), ("% DESM.", lambda r, w: r.desmedro_pct),
           ("OEE %", lambda r, w: _ind(r, "oee")), ("OF", lambda r, w: r.of), ("ESTADO", lambda r, w: r.estado),
           ("COLABORADORES", _colab)]


def _es_sumaq(r):
    return "SUMAQ" in ((r.product.descripcion if r.product else "") or "").upper()


def _envasado(r):
    from .parte import tipo_linea
    return tipo_linea(r.linea) == "ENVASADO"


PESTANAS = [  # (clave, nombre de la hoja, filtro, columnas)
    ("general", "General", lambda r: True, GENERAL),
    ("env_manual", "ENV. MANUAL", lambda r: r.linea == "ENV_MANUAL", ENVASADO),
    ("envasado", "ENVASADO R1 R2 R3", lambda r: _envasado(r) and r.linea != "ENV_MANUAL" and not _es_sumaq(r), ENVASADO),
    ("iq_cimb", "IQ+CIMB", lambda r: r.linea == "CIMBRIA", SELECCION),
    ("truer", "TRUER", lambda r: r.linea == "TRUER", SELECCION),
    ("canario_sumaq", "CANARIO SUMAQ", lambda r: _envasado(r) and _es_sumaq(r), ENVASADO),
    ("sel_manual", "SEL. MANUAL", lambda r: r.linea == "SEL_MANUAL", SEL_MANUAL),
]


def tabla(user, clave="general", desde=None, hasta=None):
    """{pestanas: [(clave, nombre, n)], clave, columnas, filas: [(parte, [valores])]} de los partes del período."""
    from .parte import lines_for
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=6)
    vis = lines_for(user)
    partes = [r for r in db().execute(select(ProductionReport).where(
        ProductionReport.fecha >= desde, ProductionReport.fecha <= hasta, ProductionReport.estado != "ANULADO",
        ProductionReport.linea.in_(vis)).order_by(ProductionReport.fecha.desc(), ProductionReport.id.desc())).scalars()]
    ws = {w.id: w.nombre for w in db().execute(select(Worker)).scalars()}
    por = {k: [r for r in partes if f(r)] for k, _, f, _ in PESTANAS}
    p = next((x for x in PESTANAS if x[0] == clave), PESTANAS[0])
    filas = [(r, [fn(r, ws) for _, fn in p[3]]) for r in por[p[0]]]
    return {"pestanas": [(k, n, len(por[k])) for k, n, _, _ in PESTANAS], "clave": p[0], "nombre": p[1],
            "columnas": [c for c, _ in p[3]], "filas": filas, "desde": desde, "hasta": hasta}
