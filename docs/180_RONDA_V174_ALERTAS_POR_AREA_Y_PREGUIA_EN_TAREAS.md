# Ronda V174 – Alertas por área y la pre-guía en «Mis tareas»

## Observación (14-dic-2026)
«Al asistente de distribución no le deben salir alertas de sistemas o de otras áreas, solo las que comprometen su área;
además en sus tareas debe salir la pre-guía que se generó.» «Y así para varios usuarios les siguen saliendo alertas de
otras áreas.»

## Qué se hizo
- Las alertas técnicas de SAP (grupos «Conciliación SAP» e «Integración SAP»: diferencias de carga, errores de envío,
  SAP sin conexión) solo las ven Sistemas, jefaturas, coordinaciones, supervisores, gerencias y Facturación (parámetros
  `alertas_tecnicas_grupos` y `alertas_tecnicas_roles`); asistentes y auxiliares, solo si se les designan por nombre.
  Vale también para las alertas ya abiertas (no se cambian datos).
- Parámetro `alertas_ocultas_por_rol` para ocultar a un perfil tipos puntuales que no le corresponden.
- «Mis tareas» muestra también las tareas que son del cargo sin designarlas: la pre-guía generada al validar el picking
  («Pre-guía por validar») para el Asistente y el Coordinador de Distribución (parámetro `tareas_del_cargo`).

## Pruebas
- `tests/test_v174.py`.

## Sin migración.
