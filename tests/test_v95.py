"""V95 (01-dic-2026): el chofer registra en el cliente Llegué → Descargando → Terminé la descarga → conformidad →
Salí, sube la guía firmada, y cada paso le llega a Comercial. Solo datos ficticios."""
import pytest

from app.services.core import BusinessError

from .test_flujos import RECEPTOR, dispatch
from .test_v64 import _cliente
from .test_v73 import _user_chofer


def test_pasos_en_el_cliente_avisan_a_comercial(app, s, U, new_order, today):
    from app.models import Alert
    from app.services import distribution as dist
    from app.services import ruta_chofer_v73 as rc
    o = new_order([("PT-905", 10)])
    o.vendedor_id = U("vendedor1").id
    stop = dispatch(s, U, o, today)
    ch = _user_chofer(s, U, stop)
    dist.register_arrival(stop, ch)
    assert rc._siguiente(stop) == "atencion"
    with pytest.raises(BusinessError, match="descargando"):
        rc.marcar(ch, stop, "DESCARGA_FIN")
    rc.marcar(ch, stop, "ATENCION")
    assert rc._siguiente(stop) == "descarga_fin"
    rc.marcar(ch, stop, "DESCARGA_FIN")
    assert rc._siguiente(stop) == "conformidad"
    dist.register_delivery(stop, ch, "f.jpg", "g.jpg", **RECEPTOR)
    rc.subir_guia_firmada(ch, stop, ["guia1.jpg", "guia2.jpg"])
    rc.marcar(ch, stop, "SALIDA")
    s.commit()
    avisos = s.query(Alert).filter(Alert.type_code == "ENTREGA_AVANCE_CLIENTE", Alert.entidad_id == str(o.id)).all()
    titulos = " | ".join(a.titulo for a in avisos)
    for t in ("llegó al cliente", "está descargando", "terminó la descarga", "guía firmada", "salió del cliente"):
        assert t in titulos, t
    assert all(U("vendedor1").id in (a.usuarios or []) for a in avisos)
    assert len(stop.hitos["guias_firmadas"]) == 2
    html = _cliente(app, "vendedor1").get("/alertas").get_data(as_text=True)
    assert "terminó la descarga" in html
