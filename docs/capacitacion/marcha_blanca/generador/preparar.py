"""Completa la base de demostración (solo datos ficticios) para que las pantallas de la guía muestren cada flujo."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.getcwd())
from app import create_app  # noqa: E402

app = create_app({"TESTING": True})
out = {}
with app.app_context():
    from app.db import SessionLocal
    from app.models import Customer, PickingTask, StockLot, User
    from app.services.core import set_param
    s = SessionLocal()
    U = lambda n: s.query(User).filter_by(username=n).one()  # noqa: E731

    SOLO = set(sys.argv[1:])

    def paso(nombre, fn):
        if SOLO and nombre not in SOLO:
            return
        try:
            out[nombre] = fn()
            s.commit()
        except Exception as e:  # noqa: BLE001
            s.rollback()
            out[nombre] = f"error: {type(e).__name__}: {e}"[:200]

    set_param("hora_corte_ov_dia_siguiente", "")
    s.commit()

    def picking():
        from app.services import picking as pk
        from app.services.orders import create_order
        cli = s.query(Customer).first()
        aux, lider = U("aux.almacen"), U("lider.almacen")
        hechas = []
        for i, q in enumerate((20, 30, 12)):
            o = create_order(U("coord.ventas"), f"DEMO-GUIA-{i + 1}", cli.id, date.today() + timedelta(days=1),
                             [{"product_code": "PT-901", "cantidad": q, "precio_unitario": 999}], oc_archivo="oc_demo.pdf")
            s.flush()
            t = pk.tasks_of(o)
            if t:
                pk.assign(t[0], lider, [aux.id, U("asist.almacen").id, lider.id])
                hechas.append(t[0])
        if hechas:
            pk.start(hechas[0], aux, "demo_inicio.jpg")
        return {"tareas": [t.id for t in hechas], "fecha": str(hechas[0].fecha) if hechas and getattr(hechas[0], "fecha", None) else ""}
    paso("picking", picking)

    def ultima_hora():
        from app.services.orders import create_order
        set_param("almacen_ov_tardia_hora", "00:00")
        set_param("almacen_ov_tardia_unidades", 100)
        cli = s.query(Customer).first()
        create_order(U("coord.ventas"), "DEMO-GUIA-GRANDE", cli.id, date.today() + timedelta(days=1),
                     [{"product_code": "PT-901", "cantidad": 150, "precio_unitario": 999}], oc_archivo="oc_demo.pdf")
        return "ok"
    paso("ultima_hora", ultima_hora)

    def movimiento():
        from app.services import supply
        supply.request_move(U("lider.almacen"), "RACK A-01", "ZONA DESPACHO",
                            carga={"tipo": "PALLET_PT", "cantidad": 2, "producto": "PT-901"},
                            equipo=[str(U("montacarguista").id), str(U("montacarguista2").id)])
        return "ok"
    paso("movimiento", movimiento)

    def etiqueta():
        from app.services import etiquetas
        etiquetas.guardar(U("jefe.calidad"), "PT-901", marca="MARCA DEMO", instrucciones="Una etiqueta por caja, en la cara frontal.")
        return "ok"
    paso("etiqueta", etiqueta)

    def conteo():
        from app.services import inventory
        c = inventory.open_count(U("coord.almacen"), "ALM-001", "PT-", "Conteo cíclico de la semana (demostración)")
        return getattr(c, "id", "ok")
    paso("conteo", conteo)

    def fumigacion():
        from app.services import fumigacion_solicitudes as fs
        lots = [x for x in fs.lotes_disponibles()][:2]
        r = fs.solicitar(U("coord.almacen"), "Almacén", "Presencia de gorgojo en la ruma (demostración)",
                         [{"lot_id": x.id, "cantidad": min(50, x.cantidad)} for x in lots])
        return getattr(r, "id", "ok")
    paso("fumigacion", fumigacion)

    def parte_en_curso():
        from app.services import parte
        r = parte.start(U("asist.produccion"), {"linea": "R1", "product_code": "PT-901", "peso_entrada_kg": 800,
                                                 "turno": "MAÑANA", "lote": "L-DEMO-01", "of": "OF-DEMO-77",
                                                 "presentacion_kg": 0.5})
        return r.id
    paso("parte_en_curso", parte_en_curso)

print(json.dumps(out, ensure_ascii=False, default=str))
