# Ronda V147 – Aviso a toda Operaciones cuando Calidad bloquea un lote (07-dic-2026)

> «Dice Calidad que bloqueó un lote; cuando Calidad bloquea un lote, debería salir alerta a todas las áreas de
> Operaciones, Almacén, Distribución y Producción.»

## Qué se hizo

- Tipo de alerta nuevo **LOTE_BLOQUEADO_CALIDAD**, «Calidad bloqueó un lote», de prioridad ALTA. Lo reciben todos los
  perfiles de Almacén, Distribución, Producción y Logística, además del Jefe de Operaciones (catálogo V147).
- Se dispara (`services/lote_bloqueado.avisar`) cuando **alguien de Calidad** (perfil del área Calidad o con
  `calidad.liberar`):
  - pasa un lote de un estado libre a uno bloqueado: observado, no utilizable, dañado, pendiente de revisión o en
    fumigación (`stock.change_lot_state`, también en el cambio parcial);
  - o lo restringe para algunos clientes, «solo para» o «bloqueado para» (`lotes_v70.restringir_clientes`).
- El aviso dice el producto, el lote, el almacén, qué pasó, el motivo y quién lo registró, y pide no pickear, despachar
  ni usar en producción hasta que Calidad lo libere.
- Lo que cambia Almacén, por ejemplo un lote dañado, sigue con sus avisos de siempre.

## Pruebas

`tests/test_v147.py`:

- Calidad bloquea y avisa a todas las áreas;
- un cambio de Almacén no dispara este aviso;
- la restricción por cliente también avisa.
