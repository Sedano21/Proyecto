"""V220 (17-dic-2026): en el Consolidado del picking, la OV cuyo picking está todo listo pero aún le falta preparar sale
«sin asignar» (amarillo) y se puede asignar; la que espera la validación del líder sale «por validar». Ficticio."""
from app.services import picking as pk

from .test_v157 import _iniciada


def test_listo_con_algo_por_preparar_es_sin_asignar(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    assert not pk.sin_asignar(o)  # tiene auxiliar y la tarea está abierta
    t.estado = "LISTO"
    t.validacion_final = {}
    s.commit()
    assert pk._falta_preparar(o) and not pk.por_validar_lider(o) and pk.sin_asignar(o)
    r = pk.asignar_consolidado(U("lider.almacen"), [o], [U("aux.almacen2").id])
    s.commit()
    assert r["creadas"] == 1 and not pk.sin_asignar(o)
    abierta = [x for x in pk.tasks_of(o) if x.estado != "LISTO"]
    assert abierta and abierta[0].asignados == [U("aux.almacen2").id]


def test_por_validar_no_es_sin_asignar(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    t.estado = "LISTO"
    t.validacion_final = {"estado": "POR_VALIDAR"}
    s.commit()
    assert pk.por_validar_lider(o) and not pk.sin_asignar(o)
