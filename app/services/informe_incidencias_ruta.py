"""V85 (30-nov-2026): informe de incidencias de una ruta, con las evidencias, para descargarlo y presentarlo (por
ejemplo, al cliente o a Gerencia).

Reúne lo que pasó en el trayecto antes y durante la llegada a cada cliente: a qué hora salió la unidad frente a la hora
programada, a qué hora llegó a cada cliente frente a la cita, cuánto esperó y cuánto demoró la atención, los
impedimentos de ingreso, las incidencias registradas, la recepción del cliente (conforme o con novedades) y los gastos
del trayecto. Con eso arma **por qué se llegó tarde** a cada cliente: salida tarde de la unidad, espera en clientes
anteriores, impedimentos o incidencias de la parada. Las evidencias son las fotos y documentos que se cargaron en el
módulo (guía firmada, foto de la entrega, fotos de la carga, del pernocte y de los gastos)."""
import io
import os
import zipfile
from datetime import datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Incident

ETAPAS_FOTO = {"CARGA": "Carga", "SALIDA": "Salida", "RETORNO": "Retorno", "SEGURIDAD": "Seguridad"}


def _ts(x):
    if x is None or isinstance(x, datetime):
        return x
    try:
        return datetime.fromisoformat(str(x))
    except ValueError:
        return None


def _hora(fecha, texto):
    """La hora de la cita («08:30», «8:30 am», «08:00-10:00») como fecha y hora; None si no se puede leer."""
    t = (texto or "").strip().lower().replace(".", "").split("-")[0].split(" a ")[0].strip()
    pm = "pm" in t
    t = t.replace("am", "").replace("pm", "").replace("h", "").strip()
    try:
        hh, mm = (t.split(":") + ["0"])[:2]
        hh, mm = int(hh), int(mm or 0)
    except ValueError:
        return None
    if pm and hh < 12:
        hh += 12
    if not (0 <= hh < 24 and 0 <= mm < 60):
        return None
    return datetime.combine(fecha, datetime.min.time()) + timedelta(hours=hh, minutes=mm)


def _min(a, b):
    return round((a - b).total_seconds() / 60) if a and b else None


def informe(route):
    from ..services.core import param
    tolerancia = int(param("ruta_tolerancia_llegada_min", 15) or 15)
    salida_prog = _hora(route.fecha, route.hora_salida_prog) if route.hora_salida_prog else None
    salida_tarde = _min(route.salida_ts, salida_prog)
    salida_tarde = salida_tarde if salida_tarde and salida_tarde > tolerancia else None
    incs = list(db().execute(select(Incident).where(Incident.route_id == route.id).order_by(Incident.ts)).scalars())
    evid = []  # [(titulo, archivo)]
    paradas = []
    espera_acum = 0
    for st in sorted(route.stops, key=lambda s: s.orden or 0):
        o = st.order
        h = st.hitos or {}
        lleg, aten = _ts(st.llegada_ts), _ts((h.get("atencion") or {}).get("ts"))
        sal, ent = _ts((h.get("salida") or {}).get("ts")), _ts(st.entrega_ts)
        cita = _hora(route.fecha, o.hora_cita) if o and o.hora_cita else None
        tarde = _min(lleg, cita)
        tarde = tarde if tarde and tarde > tolerancia else None
        espera, atencion = _min(aten, lleg), _min(ent, aten)
        imp = list(h.get("impedimentos") or [])
        inc_st = [i for i in incs if i.stop_id == st.id or (i.stop_id is None and i.order_id == st.order_id)]
        motivos = []
        if tarde:
            if salida_tarde:
                motivos.append(f"La unidad salió {salida_tarde} min tarde de la hora programada ({route.hora_salida_prog}).")
            if espera_acum > tolerancia:
                motivos.append(f"Esperas en los clientes anteriores de la ruta: {espera_acum} min en total.")
            for x in imp:
                motivos.append(f"No le dejaron ingresar ({_ts(x.get('ts')):%H:%M}): {x.get('nota') or 'sin detalle'}."
                               if _ts(x.get("ts")) else f"No le dejaron ingresar: {x.get('nota') or 'sin detalle'}.")
            for i in inc_st:
                motivos.append(f"Incidencia {i.tipo.replace('_', ' ').lower()}: {i.descripcion or 'sin detalle'}.")
            if not motivos:
                motivos.append("Sin motivo registrado en el módulo: pedir al chofer o al auxiliar que lo registre.")
        rec = st.recepcion or {}
        for titulo, arch in (("Guía firmada", st.guia_firmada_path), ("Foto de la entrega", st.foto_path),
                             ("Foto de quien recibe", st.receptor_foto)):
            if arch:
                evid.append((f"{o.customer.nombre if o else ''} · OV {o.numero if o else ''} · {titulo}", arch))
        for c in h.get("correos_cita") or []:
            if c.get("archivo"):
                evid.append((f"{o.customer.nombre if o else ''} · correo de la cita", c["archivo"]))
        paradas.append({"stop": st, "order": o, "cita": cita, "llegada": lleg, "tarde": tarde, "espera": espera,
                        "atencion": atencion, "salida": sal, "impedimentos": imp, "incidencias": inc_st,
                        "recepcion": rec, "motivos": motivos})
        if espera:
            espera_acum += max(espera, 0)
    for etapa, fotos in (route.fotos or {}).items():
        for f in fotos or []:
            if f.get("archivo"):
                evid.append((f"Fotos de {ETAPAS_FOTO.get(etapa, etapa.lower())}" + (f" · {f.get('nota')}" if f.get("nota") else ""),
                             f["archivo"]))
    for p in route.pernocte or []:
        for f in p.get("fotos") or []:
            evid.append(("Pernocte" + (f" · {p.get('nota')}" if p.get("nota") else ""), f))
    for g in route.gastos or []:
        if g.get("foto"):
            evid.append((f"Gasto: {g.get('tipo', '').lower()} S/ {g.get('monto') or 0:g}", g["foto"]))
    tardes = [p for p in paradas if p["tarde"]]
    return {"route": route, "salida_prog": salida_prog, "salida_tarde": salida_tarde, "tolerancia": tolerancia,
            "paradas": paradas, "incidencias": incs, "gastos": list(route.gastos or []), "evidencias": evid,
            "resumen": {"paradas": len(paradas), "tarde": len(tardes), "incidencias": len(incs),
                        "impedimentos": sum(len(p["impedimentos"]) for p in paradas),
                        "inconformes": sum(1 for p in paradas if (p["recepcion"] or {}).get("resultado") == "INCONFORME"),
                        "evidencias": len(evid)}}


def zip_evidencias(route, upload_dir):
    """ZIP con las evidencias de la ruta (fotos y documentos) y un índice en texto."""
    d = informe(route)
    buf = io.BytesIO()
    indice = [f"Evidencias de la ruta #{route.id} del {route.fecha:%d/%m/%Y}", ""]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (titulo, arch) in enumerate(d["evidencias"], start=1):
            path = os.path.realpath(os.path.join(upload_dir, arch))
            if not path.startswith(os.path.realpath(upload_dir) + os.sep) or not os.path.isfile(path):
                indice.append(f"{n:02d}. {titulo}: archivo no disponible ({arch})")
                continue
            nombre = f"{n:02d}_{os.path.basename(arch)}"
            z.write(path, nombre)
            indice.append(f"{n:02d}. {titulo}: {nombre}")
        z.writestr("indice.txt", "\n".join(indice) + "\n")
    return buf.getvalue()
