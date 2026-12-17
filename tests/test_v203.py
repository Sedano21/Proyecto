"""V203 (16-dic-2026): la programación de picking tiene un cuadro por despacho del cliente: avance, asignados, sin
asignar y estado; primero los atrasados, luego hoy, mañana y así; clic en la fila = detalle. Datos ficticios."""
from datetime import date, timedelta

from app.services import picking as pk

from .test_v64 import _cliente


def test_cuadro_ordenado_y_con_enlace(app, s, U, new_order):
    o1 = new_order([("PT-905", 2)], dias=2)
    o2 = new_order([("PT-905", 2)], ruc="20000000004", dias=1)
    t1, t2 = pk.tasks_of(o1)[0], pk.tasks_of(o2)[0]
    pk.assign(t2, U("lider.almacen"), [U("aux.almacen2").id])
    o1.fecha_compromiso = date.today() - timedelta(days=1)  # atrasado
    t1.fecha = t2.fecha = date.today()
    s.commit()
    html = _cliente(app, "jefe.operaciones").get("/almacen/picking").get_data(as_text=True)
    assert "Avance del picking por cliente" in html
    tabla = html.split("v203-tabla")[1].split("</table>")[0]
    # V225 (regla del usuario): solo despachos de hoy en adelante; el de ayer ya no sale en el cuadro
    assert f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}" not in tabla
    assert "Atrasado" not in tabla and "Mañana" in tabla
    assert f"/almacen/picking/cliente/{o2.customer_id}/" in tabla and U("aux.almacen2").nombre in tabla
