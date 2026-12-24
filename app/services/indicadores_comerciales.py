"""V307 (22-dic-2026): indicadores comerciales como los calcula Comercial (status diario), en dos grupos y con detalle.

Fórmulas del usuario (22-dic-2026):
- ATRASADO: OV abiertas con fecha de despacho ya pasada (en el periodo): se suma SOLO lo que falta entregar (hay
  entregas parciales).
- PENDIENTE: OV abiertas con fecha de despacho de hoy al fin del periodo: lo que falta entregar.
- PERDIDO: lo cerrado y no entregado: de las OV cerradas (o líneas cerradas), solo los ítems no entregados.
- FILL RATE: de las OV que DEBÍAN SALIR en el periodo (despacho en el periodo, ya vencido al corte), cuántas se
  entregaron completas (aunque sea en dos o más fechas distintas a la de despacho). V379 (regla del usuario 24-dic):
  antes se contaban las OV subidas en el periodo, también las que aún no tocaba despachar.
- OTIF: de las OV con despacho en el periodo (ya vencidas al corte), cuántas salieron completas y a tiempo (lo guiado
  hasta su fecha de despacho cubre todo lo pedido).
- Dos grupos: MAYORISTAS (granel GR y materia prima MP) y DEMÁS CANALES (MQ y PT, lo que se vende como terminado), y
  detalle por canal, cliente y ejecutivo de venta.
Montos en soles SIN IGV (valor de la línea de la OV de SAP). Fuente: OV de SAP (sap_ordenes) y sus guías (sap_movimientos).
"""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db

GRUPOS = {"MAYORISTAS": "Mayoristas (granel y MP)", "DEMAS": "Demás canales (MQ y PT)"}


def grupo_de(codigo):
    from .stock import PREFIJO_TIPO
    return "MAYORISTAS" if PREFIJO_TIPO.get((codigo or "")[:2].upper()) in ("GR", "MP") else "DEMAS"


def _vacio():
    return {"atrasado": 0.0, "pendiente": 0.0, "perdido": 0.0, "fill_n": 0, "fill_ok": 0, "otif_n": 0, "otif_ok": 0,
            "atrasado_ov": set(), "pendiente_ov": set(), "perdido_ov": set()}


def _pct(a, b):
    return round(100.0 * a / b, 2) if b else None


def calcular(desde=None, hasta=None, hoy=None):
    """{"grupos": {MAYORISTAS|DEMAS|TOTAL: métricas}, "por": {canal|cliente|ejecutivo: {grupo: [(nombre, métricas)]}},
    "ovs": [detalle por OV y grupo]}."""
    from ..models import Customer, SapMovement, SapOrderLine, User
    from .margin import channel
    hoy = hoy or date.today()
    desde = desde or hoy.replace(day=1)
    hasta = hasta or ((desde.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1))
    corte = hoy - timedelta(days=1)  # para el OTIF: lo que ya debió salir
    q = select(SapOrderLine).where(SapOrderLine.estado != "CANCELADA", SapOrderLine.clase != "SERVICIO",
                                   ((SapOrderLine.fecha_entrega >= desde) & (SapOrderLine.fecha_entrega <= hasta))
                                   | ((SapOrderLine.fecha >= desde) & (SapOrderLine.fecha <= hasta)))
    ovs = defaultdict(list)  # (docnum, grupo) -> líneas
    for ln in db().execute(q).scalars():
        ovs[(ln.docnum, grupo_de(ln.product_code))].append(ln)
        ovs[(ln.docnum, "TOTAL")].append(ln)  # el total cuenta cada OV una sola vez
    docs = sorted({d for d, _ in ovs})
    guias = defaultdict(list)
    for i in range(0, len(docs), 500):
        for m in db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA",
                                                        SapMovement.ov_numero.in_(docs[i:i + 500]))).scalars():
            guias[m.ov_numero].append(m)
    # V321: «le doy clic a por canal y no se muestra»: los nombres de SAP no coinciden letra por letra con los del maestro
    # («S.A.C.» / «SAC», tildes, espacios): se comparan normalizados
    import re
    import unicodedata

    def _norm(t):
        t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
        return re.sub(r"[^A-Z0-9]", "", t)
    cli = {}
    for c in db().execute(select(Customer)).scalars():
        cli.setdefault(_norm(c.nombre), c)
    from .core import param as _param
    canal_ov = {str(k): str(v) for k, v in (_param("sap_canal_ov", {}) or {}).items() if str(v or "").strip()}
    _us = list(db().execute(select(User)).scalars())
    usuarios = {u.id: u.nombre for u in _us}
    canales_us = {u.id: [str(x).strip().upper() for x in (u.canales or []) if str(x).strip()] for u in _us}
    _canal_cache = {}

    def canal_de(nombre):
        k = _norm(nombre)
        if k not in _canal_cache:
            c = cli.get(k)
            if c is None:
                ch = "(cliente no está en el maestro)"
            else:  # canal de precios; si no, sus canales comerciales (V148); si no, su grupo de SAP
                ch = channel(c)
                if ch in ("", "(sin canal)"):
                    ch = ((c.canales or [None])[0] or (c.grupo or "").strip() or "")
                if not ch and c.vendedor_id:  # V326: si no, el canal de su ejecutivo (si tiene uno solo… o el primero)
                    ch = (canales_us.get(c.vendedor_id) or [""])[0]
                ch = ch or "(sin canal)"
            _canal_cache[k] = ch
        return _canal_cache[k]

    def ejecutivo_de(nombre):
        c = cli.get(_norm(nombre))
        return usuarios.get(c.vendedor_id) if c is not None and c.vendedor_id else "(sin ejecutivo)"

    tot = {g: _vacio() for g in list(GRUPOS) + ["TOTAL"]}
    por = {k: defaultdict(lambda: {g: _vacio() for g in list(GRUPOS) + ["TOTAL"]}) for k in ("canal", "cliente", "ejecutivo")}
    detalle = []
    for (docnum, grupo), lineas in ovs.items():
        cab = lineas[0]
        f_ent, f_emi = cab.fecha_entrega, cab.fecha
        abierta = cab.estado == "ABIERTA"
        falta_val = perdido_val = 0.0
        completo = True
        pedido, a_fecha = defaultdict(float), defaultdict(float)
        for ln in lineas:
            pu = (ln.total or 0) / ln.cantidad if ln.cantidad else 0.0
            falta = max((ln.cantidad or 0) - (ln.entregado or 0), 0.0)
            if falta > 1e-9:
                completo = False
                if abierta and not ln.linea_cerrada:
                    falta_val += falta * pu
                else:  # cerrada (o la línea se cerró) sin entregar: perdido
                    perdido_val += falta * pu
            pedido[ln.product_code] += ln.cantidad or 0
        for m in guias.get(docnum, []):
            if m.fecha and f_ent and m.fecha <= f_ent and m.product_code in pedido:
                a_fecha[m.product_code] += m.cantidad or 0
        en_periodo_desp = f_ent is not None and desde <= f_ent <= hasta
        atrasado = falta_val if (abierta and en_periodo_desp and f_ent < hoy) else 0.0
        pendiente = falta_val if (abierta and en_periodo_desp and f_ent >= hoy) else 0.0
        perdido = perdido_val if en_periodo_desp else 0.0
        en_fill = en_periodo_desp and f_ent <= corte  # V379: solo las OV que debían salir en el periodo
        en_otif = en_periodo_desp and f_ent <= corte
        otif = en_otif and all(a_fecha[p] >= q - 1e-9 for p, q in pedido.items())
        nombre = cab.cliente
        claves = {"canal": canal_ov.get(str(docnum)) or canal_de(nombre), "cliente": nombre or "(sin cliente)", "ejecutivo": ejecutivo_de(nombre)}
        for acc in [tot[grupo]] + [por[k][v][grupo] for k, v in claves.items()]:
            acc["atrasado"] += atrasado
            acc["pendiente"] += pendiente
            acc["perdido"] += perdido
            if atrasado > 1e-9:
                acc["atrasado_ov"].add(docnum)
            if pendiente > 1e-9:
                acc["pendiente_ov"].add(docnum)
            if perdido > 1e-9:
                acc["perdido_ov"].add(docnum)
            if en_fill:
                acc["fill_n"] += 1
                acc["fill_ok"] += 1 if completo else 0
            if en_otif:
                acc["otif_n"] += 1
                acc["otif_ok"] += 1 if otif else 0
        if grupo == "TOTAL":
            continue
        detalle.append({"ov": docnum, "grupo": grupo, "cliente": nombre, "canal": claves["canal"],
                        "ejecutivo": claves["ejecutivo"], "emision": f_emi, "despacho": f_ent, "estado": cab.estado,
                        "atrasado": round(atrasado, 2), "pendiente": round(pendiente, 2), "perdido": round(perdido, 2),
                        "completa": completo, "en_fill": en_fill, "en_otif": en_otif, "otif": otif})

    # V320: «¿estás considerando pedidos atrasados de otros meses o solo diciembre? debes separar»: los atrasados de
    # meses anteriores (OV abiertas con despacho antes del periodo) se muestran aparte y NO se suman
    anteriores = {g: {"soles": 0.0, "ovs": set()} for g in list(GRUPOS) + ["TOTAL"]}
    for ln in db().execute(select(SapOrderLine).where(SapOrderLine.estado == "ABIERTA", SapOrderLine.clase != "SERVICIO",
                                                      SapOrderLine.fecha_entrega < desde,
                                                      SapOrderLine.linea_cerrada.is_(False))).scalars():
        falta = max((ln.cantidad or 0) - (ln.entregado or 0), 0.0)
        if falta <= 1e-9 or not ln.cantidad:
            continue
        v = falta * (ln.total or 0) / ln.cantidad
        for g in (grupo_de(ln.product_code), "TOTAL"):
            anteriores[g]["soles"] += v
            anteriores[g]["ovs"].add(ln.docnum)

    def cerrar(a):
        return {"atrasado": round(a["atrasado"], 2), "pendiente": round(a["pendiente"], 2),
                "por_despachar": round(a["atrasado"] + a["pendiente"], 2), "perdido": round(a["perdido"], 2),
                "atrasado_ov": len(a["atrasado_ov"]), "pendiente_ov": len(a["pendiente_ov"]),
                "perdido_ov": len(a["perdido_ov"]),
                "fill_rate": _pct(a["fill_ok"], a["fill_n"]), "fill_n": (a["fill_ok"], a["fill_n"]),
                "otif": _pct(a["otif_ok"], a["otif_n"]), "otif_n": (a["otif_ok"], a["otif_n"])}
    grupos = {g: dict(cerrar(a), atrasado_anterior=round(anteriores[g]["soles"], 2),
                      atrasado_anterior_ov=len(anteriores[g]["ovs"])) for g, a in tot.items()}
    por_out = {k: {g: sorted(((n, cerrar(v[g])) for n, v in d.items() if v[g]["fill_n"] or v[g]["otif_n"]
                              or v[g]["atrasado"] or v[g]["pendiente"] or v[g]["perdido"]),
                             key=lambda x: -(x[1]["por_despachar"] + x[1]["perdido"]))
                   for g in list(GRUPOS) + ["TOTAL"]} for k, d in por.items()}
    detalle.sort(key=lambda x: (x["despacho"] or date.max, x["ov"]))
    # V326: por qué sale «(sin canal)»: cuántos clientes y cuánto valor, y cuántos no están en el maestro
    sc = [x for x in detalle if x["canal"] in ("(sin canal)", "(cliente no está en el maestro)")]
    sin_canal = {"clientes": len({x["cliente"] for x in sc}),
                 "no_maestro": len({x["cliente"] for x in sc if x["canal"] == "(cliente no está en el maestro)"}),
                 "valor": round(sum(x.get("atrasado", 0) + x.get("pendiente", 0) for x in sc), 2)} if sc else None
    return {"desde": desde, "hasta": hasta, "hoy": hoy, "corte": corte, "grupos": grupos, "por": por_out,
            "ovs": detalle, "nombres": GRUPOS, "sin_canal": sin_canal,
            "campo_canal": (_param("sap_campo_canal_ov", "") or "").strip(), "ovs_con_canal_sap": len(canal_ov)}
