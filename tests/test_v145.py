"""V145 (07-dic-2026): tickets vistos por Mantenimiento: «Para» solo con lo que atiende el perfil, el estado agrupado
sin confundirse con «Abierto», y las fotos HEIC (iPhone) se entregan como JPEG cuando se pueden convertir. Datos
ficticios."""
import os

from PIL import Image


def test_para_solo_lo_que_atiende_el_perfil(app, s, U):
    from app.services import tickets as tk
    assert tk.destinos_de(U("jefe.mantenimiento")) == ["MANTENIMIENTO"]
    assert set(tk.destinos_de(U("sistemas"))) >= {"SISTEMAS"}
    from .test_web import login
    c = app.test_client()
    login(c, "jefe.mantenimiento")
    html = c.get("/operacion/tickets?destino=").get_data(as_text=True)
    assert '<option value="SISTEMAS"' not in html and 'name="destino" value="MANTENIMIENTO"' in html
    assert "Pendientes (abierto, asignado o en proceso)" in html and ">Abiertos<" not in html


def test_foto_heic_se_entrega_como_jpeg(app, tmp_path):
    from app.services.fotos_heic import jpeg_de
    (tmp_path / "ticket1_x.heic").write_bytes(b"no es una imagen real")
    assert jpeg_de(str(tmp_path), "ticket1_x.heic", abrir=lambda r: (_ for _ in ()).throw(OSError("sin decodificador"))) is None
    jpg = jpeg_de(str(tmp_path), "ticket1_x.heic", abrir=lambda r: Image.new("RGB", (8, 8), "red"))
    assert jpg == "ticket1_x_heic.jpg" and os.path.isfile(tmp_path / jpg)
    assert jpeg_de(str(tmp_path), "no_existe.heic") is None


def test_ruta_de_evidencia_con_heic(app, monkeypatch):
    from app.services import fotos_heic
    up = app.config["UPLOAD_DIR"]
    os.makedirs(up, exist_ok=True)
    with open(os.path.join(up, "ticket9_demo.heic"), "wb") as fh:
        fh.write(b"heic ficticio")
    monkeypatch.setattr(fotos_heic, "_abrir_heic", lambda r: Image.new("RGB", (4, 4), "blue"))
    from .test_web import login
    c = app.test_client()
    login(c, "jefe.mantenimiento")
    r = c.get("/evidencias/ticket9_demo.heic")
    assert r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8"
