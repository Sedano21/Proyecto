# Ronda V145 – Tickets vistos por Mantenimiento (07-dic-2026)

> «En vista de los de Mantenimiento, jefe y técnico de mantenimiento, sale así la imagen (no se ve); en el select
> «Para» solo debería filtrarse por Mantenimiento, no le debe salir Sistemas; y hay un estado de «abiertos» y «abierto».»

## Qué se hizo

- **«Para» según el perfil:** `tickets.destinos_de(user)` devuelve los destinos que el usuario atiende.
  - Quien tiene `tickets.ver_todos` ve los dos.
  - Mantenimiento ve solo Mantenimiento, como campo fijo.
  - Un técnico sin el permiso ve los destinos de los tickets que le asignaron.
- **Estado:** la opción agrupada pasa a llamarse «Pendientes (abierto, asignado o en proceso)», para que no se
  confunda con el estado «Abierto».
- **Fotos HEIC (iPhone):** Chrome y Windows no las muestran. La ruta de evidencias convierte la foto a JPEG una sola
  vez (`services/fotos_heic.py`), junto al original, que no se toca, y entrega el JPEG.
  - La conversión necesita el paquete `pillow-heif`. **No se agregó a `requirements.txt`**: está pendiente de la
    autorización del usuario, porque instala un paquete en el servidor.
  - Sin ese paquete se entrega el archivo original, y el visor muestra un aviso para descargarlo en vez de la imagen rota.

## Pruebas

`tests/test_v145.py`:

- destinos por perfil;
- pantalla con «Para» fijo y el nuevo nombre del estado;
- conversión de HEIC, con un decodificador simulado, y ruta de evidencias.
