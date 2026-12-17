"""V231 (17-dic-2026): al volver a asignar lo que falta de un picking ya empezado, no se pide otra foto de inicio: al
entrar (o registrar) el auxiliar, la tarea pasa a «En proceso» y su tiempo empieza ahí. Datos ficticios."""
from app.models import PickingTask
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v177 import _web


def _faltante(s, U, t):
    nueva = PickingTask(order_id=t.order_id, warehouse_code=t.warehouse_code, fecha=t.fecha,
                        asignados=[U("aux.almacen2").id])
    t.estado = "LISTO"
    s.add(nueva)
    s.commit()
    return nueva


def test_registrar_sin_otra_foto(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    nueva = _faltante(s, U, t)
    assert nueva.estado == "PROGRAMADO"
    pk.record(nueva, U("aux.almacen2"), line.id, 2, res.lot.lote)
    s.commit()
    assert nueva.estado == "EN_PROCESO" and nueva.inicio_ts is not None and nueva.foto_inicio == t.foto_inicio


def test_al_entrar_se_reanuda(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    nueva = _faltante(s, U, t)
    c, _ = _web(app, "aux.almacen2")
    h = c.get(f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
              f"?ov={nueva.id}").get_data(as_text=True)
    s.expire_all()
    assert nueva.estado == "EN_PROCESO"
    assert "Inicie el picking con su foto" not in h


def test_picking_nuevo_si_pide_foto(s, U, new_order):
    o = new_order([("PT-905", 3)])
    t = pk.tasks_of(o)[0]
    pk.assign(t, U("lider.almacen"), [U("aux.almacen2").id])
    s.commit()
    assert not pk.reanudar(t, U("aux.almacen2")) and t.estado == "PROGRAMADO"
