"""V110 (03-dic-2026): las alertas cuya condición ya se resolvió se cierran solas y salen del panel (precio mínimo
completado o canal asignado, OV reprogramada o despachada, ruta sin sobrecarga); y la búsqueda de productos por nombre
encuentra todas las palabras en cualquier orden. Solo datos ficticios."""
from datetime import date, timedelta

from sqlalchemy import select


def _alerta(s, key):
    from app.models import Alert
    return s.execute(select(Alert).where(Alert.dedup_key == key)).scalars().first()


def _sin_minimo(s, o):
    """Retira el mínimo de lista del producto de la OV para su canal (simula una lista incompleta)."""
    from app.models import PriceItem
    from app.services import prices as prc
    canal = prc.channel_of(o.customer)
    code = o.lines[0].product_code
    for it in s.execute(select(PriceItem).where(PriceItem.product_code == code, PriceItem.vigente.is_(True))).scalars():
        it.vigente = False
    s.flush()
    return code, canal


def test_falta_precio_minimo_se_cierra_al_completar_la_lista(app, s, U, new_order):
    from app.services import prices as prc
    from app.services.alerts import CERRADOS
    o = new_order([("PT-901", 5)])
    code, canal = _sin_minimo(s, o)
    prc.check_order_prices(o)
    s.commit()
    a = _alerta(s, f"PRECIO_FALTA:{o.id}")
    assert a is not None and a.estado not in CERRADOS
    prc.add_item(U("jefe.ventas"), "GENERAL", code, canal=canal, precio=1.0, motivo="Completar lista")
    s.commit()
    s.refresh(a)
    assert a.estado in CERRADOS and a.resultado == "SISTEMA"  # se cerró sola: ya no aparece en el panel
    assert o.lines[0].precio_minimo == 1.0


def test_falta_canal_se_cierra_al_asignar_el_canal(app, s, U, new_order):
    from app.services import prices as prc
    from app.services.alerts import CERRADOS
    from app.services.customers import save_customer
    o = new_order([("PT-901", 5)])
    canal = prc.channel_of(o.customer)
    c = o.customer
    c.canal_precio, c.grupo = "", ""
    s.flush()
    prc.check_order_prices(o)
    s.commit()
    a = _alerta(s, f"PRECIO_FALTA:{o.id}")
    assert a is not None and a.estado not in CERRADOS and "no tiene canal" in a.mensaje
    save_customer(U("jefe.ventas"), c, {"canal_precio": canal})
    s.commit()
    s.refresh(a)
    assert a.estado in CERRADOS


def test_revision_periodica_cierra_lo_resuelto(app, s, U, new_order):
    from app.services import alerts
    from app.services.alertas_vigencia import revalidar
    from app.services.alerts import CERRADOS
    o = new_order([("PT-901", 5)], dias=-2)  # OV atrasada
    alerts.emit("OV_RETRASO", f"OV {o.numero} sin despachar", "demo", "SalesOrder", o.id, dedup_key=f"OV_RETRASO:{o.id}")
    otra = new_order([("PT-901", 3)], dias=-1)
    alerts.emit("OV_RETRASO", f"OV {otra.numero} sin despachar", "demo", "SalesOrder", otra.id, dedup_key=f"OV_RETRASO:{otra.id}")
    s.commit()
    o.fecha_compromiso = date.today() + timedelta(days=2)  # se reprogramó
    s.commit()
    revalidar()
    s.commit()
    assert _alerta(s, f"OV_RETRASO:{o.id}").estado in CERRADOS
    assert _alerta(s, f"OV_RETRASO:{otra.id}").estado not in CERRADOS  # sigue atrasada: sigue abierta


def test_verificaciones_incluyen_la_revision(app, s, U):
    import inspect
    from app.services import scheduler
    assert "alertas_resueltas" in inspect.getsource(scheduler)


def test_busqueda_de_productos_por_palabras(app):
    import os
    js = open(os.path.join(app.static_folder, "v76.js"), encoding="utf-8").read()
    assert "pals.every" in js  # todas las palabras, en cualquier orden
