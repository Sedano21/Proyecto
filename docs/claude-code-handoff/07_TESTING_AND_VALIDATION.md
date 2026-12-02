# 07 · Pruebas y validación

## 1. Inventario de pruebas [Verificado]
- `tests/`: 112 archivos, **913 funciones `test_*`** (939 casos recolectados al ejecutar, por parametrización).
- Organización: un archivo por ronda o tema (`test_v7.py` … `test_v103.py`, `test_ronda_23oct*.py`,
  `test_respuestas_*.py`, `test_flujos.py`, `test_tobe.py`, `test_simulacion.py`, `test_sap_*.py`, `test_web.py`
  (recorrido de pantallas), `test_migraciones.py`, `test_controles.py`, `test_config.py`…).
- Tipo: mayoritariamente **pruebas de integración** a nivel de servicio (base SQLite real por prueba, datos demo
  sembrados) y **funcionales web** con el cliente de pruebas de Flask (`tests/test_v64._cliente(app, usuario)` inicia
  sesión como un usuario demo). No hay pruebas unitarias aisladas con mocks de BD, salvo SAP: las pruebas de SAP usan
  clases falsas que imitan `ServiceLayer` (`get_all`, `_req`, `cfg`) — ver `tests/test_v89.py` (`_SLOV`),
  `tests/test_v103.py` (`_SL`).

## 2. Infraestructura (`tests/conftest.py`)
- Fixture `app`: carpeta temporal y base SQLite nueva **por prueba** (o `TEST_DATABASE_URL` para PostgreSQL), siembra
  catálogos y demo, y fija parámetros para que los flujos antiguos sigan probando su comportamiento original (corte de
  las 12:00 vacío, sin checklist vehicular obligatorio, 3 vistos buenos de salida, compras de MP permitidas, sin stock
  de seguridad, bloqueo por falta de opción, estiba no obligatoria, sin aprobación de Gerencia de Finanzas, sin
  validación del chofer en devoluciones, días mínimos de emisión 1). Cada regla nueva se prueba en su propio archivo.
- Fixtures: `s` (sesión), `U(username)` (usuario demo), `cust(ruc)` (cliente), `today`, `new_order(lineas, ruc=…)`;
  ayudante `alerts_of(s, type_code, entidad_id)`.
- Ayudantes reutilizados: `tests/test_flujos.py` (`RECEPTOR`, `dispatch`, `_user_chofer`), `tests/test_v90.py`
  (`_formato_empresa`: Excel ficticio en el formato de la empresa), `tests/test_v64._cliente`.
- Usuarios demo usados: `coord.distribucion`, `asist.distribucion`, `jefe.operaciones`, `jefe.produccion`,
  `asist.produccion`, `asist.produccion2`, `jefe.calidad`, `superv.calidad`, `asist.calidad`, `conductor1`,
  `vendedor1`, `aux.despacho`, `sistemas`, `jefe.logistica`… (todos ficticios).

## 3. Comandos
```bash
# instalación de dependencias de prueba (en un entorno propio)
pip install -r requirements.txt -r requirements-dev.txt

# suite completa (forma usada en la cuenta original; ~16–18 min)
TMPDIR=/dev/shm PASSWORD_HASH_METHOD=pbkdf2:sha256:1 .venv/bin/python -m pytest -q -p no:randomly -W ignore

# una ronda o un tema
TMPDIR=/dev/shm PASSWORD_HASH_METHOD=pbkdf2:sha256:1 .venv/bin/python -m pytest -q -p no:randomly -W ignore tests/test_v103.py

# migraciones vs modelo
.venv/bin/python -m pytest -q tests/test_migraciones.py

# en PostgreSQL (opcional)
TEST_DATABASE_URL=postgresql+psycopg://... TEST_MIGRATIONS_URL=postgresql+psycopg://... python -m pytest -q
```
`PASSWORD_HASH_METHOD=pbkdf2:sha256:1` acelera el hash solo en pruebas. `-p no:randomly` mantiene el orden. En el
entorno de la cuenta original **no se podía instalar paquetes con pip** (denegado); se usó el `.venv` existente.

## 4. Resultados conocidos (con evidencia)
| Fecha | Commit/ronda | Resultado | Evidencia |
|---|---|---|---|
| 01/02-dic-2026 | V103 (`431df4c`) | **938 passed, 1 skipped** (16 min 12 s) | salida de pytest en la sesión original |
| 01-dic-2026 | V101 | 932 passed, 1 skipped | sesión original |
| 01-dic-2026 | V96 | 920 passed, 1 skipped | sesión original |
| 14-nov-2026 | V39 / V42 | 636 / 645 pruebas | mensajes de commit «Doc 58/59» |
| — | README | «489 pruebas» | **desactualizado** |

La prueba omitida depende de los datos demo (`pytest.skip` en `test_v10.py`, `test_v14.py`, `test_v7.py`,
`test_v07_comercial.py` cuando la demo retiene la OV por precio o tiene un solo canal).

**No se ejecutaron pruebas durante esta transferencia** (la tarea es solo documental); el resultado vigente es el de V103.

## 5. Errores reproducibles / fragilidades conocidas
- **Ejecutar la suite completa mientras se editan archivos** produce fallos falsos (ocurrió con V98 y V102: 2 y 22
  fallos que desaparecieron con el código estable).
- Pruebas sensibles a la fecha: se corrigieron casos (OTIF el día 1 del mes; `test_v42`). Ante un fallo solo en ciertos
  días u horas, sospechar de `date.today()`/corte horario.
- Pruebas que dependen del lote/datos demo elegidos: se endureció `test_v70` (elegir un lote válido).

## 6. Validaciones manuales que se hicieron (con datos ficticios o del usuario, sin subirlos)
- Lectura del Excel real de programación de producción y de distribución, y del Excel de GS1 enviados por el usuario,
  copiados al scratchpad y leídos con `python -I` (nunca versionados): p. ej. GS1 → 471 filas leídas de 484.
- Recorridos de pantallas con identificador (V86) y capturas de manuales.

## 7. Sin cobertura automática o con cobertura parcial **[Verificado/Inferencia]**
- Escritura real en SAP (todas las pruebas usan SAP falso). **No verificado** contra la base de SAP.
- Lectura de imágenes con la API de Claude (la prueba simula la respuesta).
- Microsoft 365, push real, correo SMTP, GEOSATELITAL.
- JavaScript del navegador (no hay pruebas E2E con navegador en la suite; se hicieron capturas manuales en rondas
  anteriores con Playwright **[Conversación]**).
- Rendimiento con volumen real (docs/35 midió capacidad en su momento).
