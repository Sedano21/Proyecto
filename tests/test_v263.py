"""V263: Movimientos punto a punto: filtro por etapa, resumen en tabla, productividad por persona e incidencias."""
from datetime import timedelta

import pytest

from app.services.core import BusinessError

from .test_web import csrf, login


def _movs(s, U):
    from app.services import supply
    jp, mc = U("jefe.produccion"), U("montacarguista")
    libre = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "8"})
    asig = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "9"}, asignado_id=mc.id)
    curso = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "10"}, asignado_id=mc.id)
    supply.start_move(mc, curso, "i.jpg")
    hecho = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "50"}, asignado_id=mc.id)
    supply.start_move(mc, hecho, "i2.jpg")
    supply.finish_move(mc, hecho, "f2.jpg")
    hecho.inicio_ts = hecho.fin_ts - timedelta(minutes=12)
    s.flush()
    return libre, asig, curso, hecho


def test_etapas_y_productividad(s, U):
    from app.services import movimientos_resumen as mr
    libre, asig, curso, hecho = _movs(s, U)
    assert [mr.etapa(x) for x in (libre, asig, curso, hecho)] == ["SIN_ATENDER", "ATENDIDO", "EN_PROCESO", "CULMINADO"]
    assert mr.minutos(hecho) == 12.0 and mr.minutos(curso) is None
    assert mr.filtrar([libre, asig, curso, hecho], "ATENDIDO") == [asig]
    p = next(x for x in mr.productividad([libre, asig, curso, hecho]) if x["nombre"] == U("montacarguista").nombre)
    assert p["culminados"] == 1 and p["promedio"] == 12.0 and p["kg"] == 50 and p["en_proceso"] == 1 and p["atendidos"] == 1


def test_incidencia_queda_en_el_movimiento_y_avisa(s, U):
    from app.models import Alert
    from app.services import movimientos_resumen as mr
    libre, asig, curso, hecho = _movs(s, U)
    with pytest.raises(BusinessError, match="tipo"):
        mr.registrar_incidencia(U("montacarguista"), curso, "Inventado", "algo")
    with pytest.raises(BusinessError, match="Describa"):
        mr.registrar_incidencia(U("montacarguista"), curso, "Derrame", "")
    mr.registrar_incidencia(U("montacarguista"), curso, "Derrame", "se cayó un saco")
    s.flush()
    assert mr.incidencias(curso)[0]["incidencia"] == "Derrame" and mr.incidencias(curso)[0]["etapa"] == "EN_PROCESO"
    assert s.query(Alert).filter_by(type_code="MOVIMIENTO_INCIDENCIA", entidad_id=str(curso.id)).count() >= 1
    inc = mr.lista_incidencias([libre, curso])
    assert len(inc) == 1 and inc[0]["m"] is curso
    p = next(x for x in mr.productividad([curso]) if x["nombre"] == U("montacarguista").nombre)
    assert p["incidencias"] == 1


def test_pantalla_vistas_y_filtros(app, s, U):
    libre, asig, curso, hecho = _movs(s, U)
    s.commit()
    c = app.test_client()
    login(c, "jefe.produccion")
    h = c.get("/suministro/movimientos").get_data(as_text=True)
    assert "Resumen en tabla" in h and "Productividad por persona" in h and "Incidencias" in h and "Atendido" in h
    h = c.get("/suministro/movimientos?etapa=ATENDIDO").get_data(as_text=True)
    assert f"#{asig.id} ·" in h and f"#{libre.id} ·" not in h
    h = c.get("/suministro/movimientos?vista=tabla&etapa=CULMINADO").get_data(as_text=True)
    assert "<th>Etapa</th>" in h and f"<td>{hecho.id}</td>" in h and f"<td>{curso.id}</td>" not in h
    h = c.get("/suministro/movimientos?vista=prod&p_desde=mal").get_data(as_text=True)
    assert "Promedio min / mov." in h and U("montacarguista").nombre in h
    # incidencia desde la pantalla
    tok = csrf(c, "/suministro/movimientos")
    r = c.post("/suministro/movimientos", data={"_csrf": tok, "accion": "incidencia", "move_id": curso.id,
                                                "tipo_incidencia": "Demora", "descripcion": "punto bloqueado 20 min"})
    assert r.status_code == 302
    h = c.get("/suministro/movimientos?vista=inc").get_data(as_text=True)
    assert "punto bloqueado 20 min" in h and "Demora" in h
    h = c.get("/suministro/movimientos").get_data(as_text=True)
    assert "Incidencias (1)" in h and "Reasignaciones (1)" not in h
