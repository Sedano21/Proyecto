"""V128 (04-dic-2026): Programación de picking hoy → mañana → pendiente del día anterior (1 día hábil), sin picking de
OV que ya no tienen nada por despachar; una sola tabla por cliente y fecha (OV arriba, productos abajo) en Programación
y Preparación; Consolidado con un solo filtro de fecha de despacho; lista de productos en el informe de recepción.
Solo datos ficticios."""
from datetime import date, timedelta

from .test_v64 import _cliente
from .test_v121 import _tareas


def test_secciones_hoy_manana_y_anterior(app, s, U, new_order):
    from app.services.dias_no_laborables import siguiente_habil
    from app.views.almacen import _habil_atras
    os_, ts = _tareas(s, U, new_order, n=3)
    hoy = date.today()
    with app.test_request_context():
        man, ant = siguiente_habil("Almacén", hoy), _habil_atras(hoy, 1)
    ts[0].fecha, ts[1].fecha, ts[2].fecha = ant, man, hoy
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={hoy.isoformat()}").get_data(as_text=True)
    i_hoy, i_man, i_ant = html.index('id="sec-hoy"'), html.index('id="sec-manana"'), html.index('id="sec-anterior"')
    assert i_hoy < i_man < i_ant
    assert i_hoy < html.index(os_[2].numero, i_hoy) < i_man
    assert i_man < html.index(os_[1].numero, i_man) < i_ant
    assert html.index(os_[0].numero, i_ant) > i_ant


def test_sin_picking_de_ov_ya_despachadas(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    for t in ts:
        t.fecha = date.today()
    for l in os_[0].lines:
        l.despachado = l.cantidad  # SAP ya la despachó: el picking sin terminar ya no tiene nada por preparar
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={date.today().isoformat()}").get_data(as_text=True)
    # V280 (regla cambiada por el usuario el 21-dic-2026: «a pesar que se haga la guía, igual debe aparecer en el
    # listado de picking: debe salir guiado»): la OV ya despachada en SAP sigue, marcada «✅ GUIADO»
    assert os_[1].numero in html and os_[0].numero in html and "GUIADO" in html and "Nada pendiente por preparar" not in html


def test_una_sola_tabla_ov_arriba_productos_abajo(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?vista=semana&fecha={ts[0].fecha.isoformat()}").get_data(as_text=True)
    tabla = html.split('class="tw v128-tabla"')[1].split("</table>")[0]
    assert tabla.index(os_[0].numero) < tabla.index("Productos a preparar") < tabla.index("PT-905")
    assert "Ver las 2 OV por separado" not in html
    prep = _cliente(app, "lider.almacen").get("/ov/preparacion").get_data(as_text=True)
    t2 = prep.split('class="tw v128-tabla"')[1].split("</table>")[0]
    assert "Cobertura" in t2 and t2.index("Cobertura") < t2.index("Productos a preparar") < t2.index("PT-905")


def test_consolidado_un_solo_filtro_de_fecha(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=1)
    f = os_[0].fecha_compromiso
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/consolidado?fecha={f.isoformat()}").get_data(as_text=True)
    assert 'name="fecha"' in html and 'name="desde"' not in html and 'name="hasta"' not in html
    assert f'data-label="OV">{os_[0].numero}' in html
    otro = c.get(f"/almacen/consolidado?fecha={(f + timedelta(days=1)).isoformat()}").get_data(as_text=True)
    assert f'data-label="OV">{os_[0].numero}' not in otro


def test_lista_de_productos_en_informe_de_recepcion(app, s):
    html = _cliente(app, "superv.calidad").get("/calidad/informes-recepcion").get_data(as_text=True)
    assert 'list="v128-prods"' in html and "PT-901 · " in html
