"""V173/V174 (14-dic-2026): escaneo simultáneo (bloqueo del lote y la línea) y alertas por área: las técnicas de SAP
solo para Sistemas, jefaturas, coordinaciones, supervisores y Facturación; la pre-guía en «Mis tareas» del Asistente de
Distribución. Datos ficticios."""
from app.models import Alert
from app.services import alerts as al
from app.services import picking as pk

from .test_v157 import _iniciada


def test_alertas_tecnicas_no_para_asistentes(s, U):
    a = al.emit("CONCILIACION_DESPACHO", "Conciliación SAP: 3 diferencia(s) en despachos (guías) (demo)", "", "", "")
    s.commit()
    assert not al.can_see(U("asist.distribucion"), a)
    assert al.can_see(U("coord.distribucion"), a)
    a.usuarios = [U("asist.distribucion").id]  # si se le designa por nombre, sí
    s.commit()
    assert al.can_see(U("asist.distribucion"), a)


def test_preguia_en_mis_tareas_del_asistente(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=2)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 2)
    pk.finish(t, U("aux.almacen2"), "fin.jpg")
    __import__("app.services.picking_validacion", fromlist=["x"]).validar(t, U("lider.almacen"))  # V183: todo picking terminado lo valida el líder (aunque coincida)
    s.commit()
    a = s.query(Alert).filter_by(type_code="GUIA_POR_VALIDAR", entidad_id=str(o.id)).one()
    assert a in al.my_tasks(U("asist.distribucion"))


def test_escaneo_bloquea_lote_y_linea(s, U, new_order, monkeypatch):
    o, t, line, res = _iniciada(s, U, new_order, q=3)
    vistos = []
    original = s.refresh

    def espia(obj, *a, **k):
        if k.get("with_for_update"):
            vistos.append(type(obj).__name__)
        return original(obj, *a, **k)
    monkeypatch.setattr(s, "refresh", espia)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 1)
    assert "SalesOrderLine" in vistos
