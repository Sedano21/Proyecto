# Ronda V166 – Personal por área

## Pedido (14-dic-2026)
«La parte de personal que sea individual por área: Almacén ve solo su personal y registra su personal, Producción de
igual manera, Distribución de igual manera, y sus jefaturas pueden ver lo de su personal. Calidad puede visualizar las
3 áreas y, en su registro de personal, visualizar todos y añadir o quitar (solo para el día) al personal que asistió y
sus condiciones. Jefatura de Operaciones puede visualizar todo y tener autoridad para ejecutar todo de todos los
perfiles de distribución, almacén, logística y producción.»

## Qué se hizo
- Almacén, Producción y Distribución ya veían y registraban solo su personal; sus jefaturas ven el suyo (Jefe de
  Logística: Logística, Almacén y Distribución). Se mantiene.
- **Calidad** (Jefe, Supervisor y Asistente): en Asistencia ve el personal de Producción, Almacén y Distribución (solo
  lectura; las filas de otras áreas salen bloqueadas) y registra solo el suyo. Parámetro `asistencia_areas_por_rol`
  (`PARAMS_AGREGAR`, sin pisar lo configurado) y permiso `asistencia.ver_area` para el Supervisor de Calidad.
- **Registro de higiene del personal** (PHS-003) de Calidad: la lista sale de quienes **asistieron ese día**
  (asistencia o tardanza) en Producción, Almacén y Distribución; si un área aún no registra la asistencia del día, se
  muestran todos sus colaboradores. Se agregan (con la lista de todos) o se quitan personas solo para ese registro; la
  lista de colaboradores no cambia. Al cambiar la fecha se carga el personal de esa fecha.
- **Jefatura de Operaciones**: ve todo y, con el permiso nuevo `asistencia.registrar_todas`, elige el área
  (Producción, Almacén, Distribución o Logística) y registra la asistencia y el personal de esa área.

## Pruebas
- `tests/test_v166.py`.

## Sin migración.
