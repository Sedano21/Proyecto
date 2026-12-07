"""V147 (07-dic-2026): «cuando Calidad bloquea un lote, debería salir alerta a todas las áreas de Operaciones,
Almacén, Distribución y Producción». Un solo aviso, «Calidad bloqueó un lote», cuando alguien de Calidad pasa un lote
de disponible a un estado bloqueado (observado, no utilizable, dañado, pendiente de revisión o en fumigación) o lo
restringe para algunos clientes. Los destinatarios están en el tipo de alerta LOTE_BLOQUEADO_CALIDAD (catálogo)."""
from . import alerts
from .core import has_perm


def es_de_calidad(user):
    rol = getattr(user, "role", None)
    return user is not None and (getattr(rol, "area", "") == "Calidad" or has_perm(user, "calidad.liberar"))


def avisar(user, lot, que, motivo=""):
    if not es_de_calidad(user):
        return None  # lo que cambia Almacén (p. ej. un lote dañado) sigue con sus avisos de siempre
    desc = f"{lot.product_code} · lote {lot.lote} · almacén {lot.warehouse_code}"
    return alerts.emit("LOTE_BLOQUEADO_CALIDAD", f"Calidad bloqueó el lote {lot.lote} ({lot.product_code})",
                       f"{desc}: {que}. Motivo: {(motivo or '').strip() or '—'}. No pickear, despachar ni usar en "
                       f"producción hasta que Calidad lo libere. Registró: {user.nombre}.",
                       "StockLot", lot.id, dedup_key=f"LOTE_BLOQ:{lot.id}:{que}"[:120], creado_por=user)
