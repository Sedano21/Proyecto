"""V305: la programación en Excel se crea para la fecha que dice el archivo (no la de la pantalla)."""
import io
from datetime import date, timedelta


def test_fecha_del_archivo_manda(app, s, U, new_order):
    from app.models import Route
    from app.services import programacion_armada as pa
    from app.services import rutas_excel as rx
    from .test_v289 import _datos
    from .test_web import csrf, login
    o = new_order([("PT-905", 5)], dias=3)
    s.commit()
    f = o.fecha_compromiso
    ovf = next(x for x in pa.por_programar(f) if x.get("ov") in (o.numero, o.sap_docnum))
    v, d, _ = _datos(s)
    datos = {"vehiculos": [{"placa": v.placa, "chofer": d.nombre, "auxiliares": "", "filas": [dict(ovf, viaje=1)]}]}
    xls = pa.excel(f, pa._limpio(datos))
    up = app.config["UPLOAD_DIR"]
    import os
    os.makedirs(up, exist_ok=True)
    p = os.path.join(up, "rutas_excel_v305.xlsx")
    with open(p, "wb") as fh:
        fh.write(xls)
    assert rx.fecha_del_archivo(p) == f
    c = app.test_client(); login(c, "coord.distribucion")
    url = "/distribucion/programacion-excel"
    hoy = date.today().isoformat()
    r = c.post(url + f"?fecha={hoy}", data={"_csrf": csrf(c, url), "accion": "revisar", "fecha": hoy,
                                            "archivo": (io.BytesIO(xls), "programacion.xlsx")},
               content_type="multipart/form-data")
    h = r.get_data(as_text=True)
    assert f"programación del {f:%d/%m/%Y}" in h and f'name="fecha" value="{f.isoformat()}"' in h
    # la pantalla abre en el siguiente día hábil
    h = c.get(url).get_data(as_text=True)
    assert f'value="{date.today().isoformat()}"' not in h.split('id="rx_f"')[1][:80]
