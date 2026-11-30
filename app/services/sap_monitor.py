"""V85 (30-nov-2026): monitoreo de la sincronización con SAP (pedido de la auditoría de sistemas).

Responde dos preguntas en una sola pantalla:
1. **¿Qué se está trayendo de SAP?** Para cada tipo de dato (OV, clientes, artículos, guías, stock, liquidaciones,
   recetas, facturas…): cuándo se leyó por última vez, si terminó bien o con error, cuántas filas trajo y cuántas se
   rechazaron. Si un tipo no se lee hace más de «sap_monitor_horas_lectura» horas, se marca como atrasado.
2. **¿Qué no llegó a SAP?** Lo registrado en el módulo que debía enviarse a SAP y quedó pendiente o con error: OV, guías
   SUNAT, traslados, pre-facturas y liquidaciones; y las diferencias entre SAP y el módulo que siguen sin resolver.

Solo lee la base del módulo: no se conecta a SAP para armar la pantalla."""
from datetime import datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import SalesOrder, SapDiscrepancy, SunatGuide, Transfer, UploadBatch
from .core import param

PEND = ("PENDIENTE", "ERROR")


def _iso(x):
    try:
        return datetime.fromisoformat(str(x)) if x else None
    except ValueError:
        return None


def lecturas():
    from . import sap_sl
    horas = float(param("sap_monitor_horas_lectura", 24) or 24)
    limite = datetime.now() - timedelta(hours=horas)
    out = []
    for tipo, nombre in list(sap_sl.TIPOS_SAP.items()) + list(sap_sl.EXTRAS.items()):
        b = db().execute(select(UploadBatch).where(UploadBatch.archivo.like(f"SAP_SL_{tipo}_%"))
                         .order_by(UploadBatch.id.desc())).scalars().first()
        j = sap_sl.job_state(tipo) or {}
        ult = max([x for x in (b.ts if b else None, _iso(j.get("fin")) or _iso(j.get("inicio"))) if x], default=None)
        res = (b.resumen or {}) if b else {}
        filas = res.get("filas") or res.get("total") or res.get("ok")
        rechazadas = res.get("errores") or res.get("con_error") or len(b.errores_generales or []) if b else 0
        estado = j.get("estado") or (b.estado if b else "")
        if j.get("estado") == "ERROR":
            nivel = "err"
        elif ult is None:
            nivel = "muted"
        elif ult < limite:
            nivel = "warn"
        else:
            nivel = "ok"
        out.append({"tipo": tipo, "nombre": nombre, "ultima": ult, "estado": estado, "filas": filas,
                    "rechazadas": rechazadas, "error": j.get("error") or "", "nivel": nivel})
    return {"filas": out, "horas": horas}


def escrituras():
    from ..models import Liquidation, Prefactura
    def _pend(model, attr="sap", extra=None):
        q = select(model)
        if extra is not None:
            q = q.where(extra)
        return [x for x in db().execute(q).scalars() if (getattr(x, attr) or {}).get("estado") in PEND]
    ovs = [o for o in db().execute(select(SalesOrder).where(SalesOrder.origen == "MODULO")).scalars()
           if (o.sap_envio or {}).get("estado") in PEND]
    guias = _pend(SunatGuide, extra=SunatGuide.estado != "ANULADA")
    trasl = _pend(Transfer)
    pref = _pend(Prefactura)
    liqs = [x for x in db().execute(select(Liquidation)).scalars() if (x.sap or {}).get("error")]

    def fila(nombre, docs, ref, enlace=None):
        return {"nombre": nombre, "pendientes": sum(1 for d in docs if (_sap(d) or {}).get("estado") == "PENDIENTE"),
                "errores": sum(1 for d in docs if (_sap(d) or {}).get("estado") == "ERROR" or (_sap(d) or {}).get("error")),
                "detalle": [{"ref": ref(d), "estado": (_sap(d) or {}).get("estado") or "ERROR",
                             "error": (_sap(d) or {}).get("error") or "", "ts": (_sap(d) or {}).get("ts") or ""}
                            for d in docs[:30]], "enlace": enlace}
    return [fila("Órdenes de venta", ovs, lambda o: f"OV {o.numero}", "alm.sap_sync"),
            fila("Guías SUNAT regularizadas", guias, lambda g: f"{g.serie}-{g.numero}", "v22.sunat_guides"),
            fila("Traslados entre almacenes", trasl, lambda t: f"Traslado #{t.id}", "alm.transfers"),
            fila("Pre-facturas", pref, lambda p: f"Pre-factura #{p.id}", "fac.prefacturas"),
            fila("Liquidaciones de producción", liqs, lambda x: f"Liquidación #{x.id}", "prod.liquidations")]


def _sap(d):
    return getattr(d, "sap_envio", None) if isinstance(d, SalesOrder) else getattr(d, "sap", None)


def diferencias():
    rows = list(db().execute(select(SapDiscrepancy).where(SapDiscrepancy.estado == "PENDIENTE")
                             .order_by(SapDiscrepancy.id.desc()).limit(200)).scalars())
    por = {}
    for r in rows:
        por[r.origen] = por.get(r.origen, 0) + 1
    return {"total": len(rows), "por_origen": sorted(por.items(), key=lambda x: -x[1]), "ultimas": rows[:20]}


def panel():
    from . import sap_sl, sap_vigia
    lec, esc = lecturas(), escrituras()
    return {"conexion": sap_sl.connection_state(), "configurado": sap_sl.configured(), "vigilante": sap_vigia.vivo(),
            "lecturas": lec, "escrituras": esc, "diferencias": diferencias(),
            "resumen": {"lecturas_atrasadas": sum(1 for x in lec["filas"] if x["nivel"] in ("warn", "err")),
                        "pendientes": sum(x["pendientes"] for x in esc), "errores": sum(x["errores"] for x in esc)}}
