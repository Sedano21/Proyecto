"""V170 (14-dic-2026): cada cliente acepta lotes de hasta N meses desde su producción (PT 6 meses, algunos 1 mes; MP 12
o 14: la «vida útil» de la lista de clientes); se recomienda el más antiguo dentro de ese plazo; el máximo de lotes por
producto cuenta en todo el despacho del cliente; los lotes con más de 6 meses desde su producción se avisan a
Inventarios. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import Alert, AlertType, CustomerCondition, StockLot
from app.services import customer_conditions as cc
from app.services import picking as pk
from app.services import semaforo_lotes as sl
from app.services.core import BusinessError
from app.services.stock import lot_usable

from .test_v157 import _iniciada


def _lote(s, lote, dias_fab, wh="ALM-001", q=500):
    x = StockLot(product_code="PT-905", lote=lote, warehouse_code=wh, cantidad=q, estado="DISPONIBLE", verificado=True,
                 fecha_fab=date.today() - timedelta(days=dias_fab), fecha_venc=date.today() + timedelta(days=600))
    s.add(x)
    s.commit()
    return x


def test_plazo_desde_produccion_por_defecto_y_por_cliente(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=5)
    viejo = _lote(s, "L905V170", 200)  # 6,5 meses
    ok, porque = lot_usable(viejo, o.fecha_compromiso, o.customer)
    assert not ok and "desde su producción" in porque  # PT: 6 meses por defecto
    s.add(CustomerCondition(nombre="CLIENTE FICTICIO V170", nombre_norm="CLIENTE FICTICIO V170", customer_id=o.customer_id,
                            vida_util_texto="1 MES"))
    s.commit()
    nuevo = _lote(s, "L905N170", 20)
    mes = _lote(s, "L905M170", 45)
    assert lot_usable(nuevo, o.fecha_compromiso, o.customer)[0]
    assert not lot_usable(mes, o.fecha_compromiso, o.customer)[0]  # el cliente acepta solo 1 mes
    assert cc.plazo_produccion_meses(o.customer, nuevo.product) == 1
    # V228 (regla del usuario, caso 3): fuera del plazo del cliente se pica con normalidad y avisa a quien valida
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, "L905M170", 1)
    assert any("desde su producción" in (c.get("aviso_lote") or "") for c in t.cambios_lote)


def test_maximo_de_lotes_por_producto_en_todo_el_despacho(s, U, new_order):
    o1, t1, l1, r1 = _iniciada(s, U, new_order, q=4)
    o2, t2, l2, r2 = _iniciada(s, U, new_order, q=4)
    o2.customer_id, o2.fecha_compromiso = o1.customer_id, o1.fecha_compromiso
    s.add(CustomerCondition(nombre="CLIENTE FICTICIO MAXL", nombre_norm="CLIENTE FICTICIO MAXL", customer_id=o1.customer_id,
                            max_lotes_por_sku=1))
    s.commit()
    _lote(s, "L905X170", 10, wh=r1.lot.warehouse_code)
    pk.escaneo_sumar(t1, U("aux.almacen2"), l1.id, r1.lot.lote, 1)
    with pytest.raises(BusinessError, match="máximo 1 lote"):  # en el despacho del cliente ya se usa otro lote
        pk.escaneo_sumar(t2, U("aux.almacen2"), l2.id, "L905X170", 1)


def test_aviso_de_lotes_antiguos_a_inventarios(s):
    _lote(s, "L905A170", 250)
    assert any(l.lote == "L905A170" for l in sl.lotes_antiguos())
    assert sl.avisar_lotes_antiguos() >= 1
    a = s.query(Alert).filter_by(type_code="LOTES_FUERA_DE_PLAZO").first()
    assert a and {"SUPERV_ALMACEN", "LIDER_ALMACEN", "COORD_LOGISTICA"} <= set(s.get(AlertType, "LOTES_FUERA_DE_PLAZO").roles)
    assert "L905A170" in a.mensaje
