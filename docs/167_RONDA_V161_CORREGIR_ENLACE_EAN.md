# Ronda V161 – Corregir el enlace EAN ↔ SAP

## Pedido (12-dic-2026)
«Debe haber una parte donde corregir el enlace del EAN, porque quizá nos equivocamos, y eso que lo haga Sistemas y
Producción.»

## Qué se hizo
- Permiso nuevo `gs1.corregir` (Sistemas y Jefatura de Producción).
- `parte.corregir_gtin(user, gtin, product_code, motivo)`: cambia el PT de un EAN ya asignado o quita el enlace (PT
  vacío: vuelve a «sin producto SAP» para asignarlo después). Motivo obligatorio; solo PT; queda en la auditoría
  (`GS1_CORREGIDO`, antes → ahora).
- Configuración de Producción → Tabla GS1: en «Ver los códigos asignados» hay un buscador (EAN, código SAP o
  descripción), la columna «Corregir enlace» (solo con el permiso) y el historial de correcciones.

## Pruebas
- `tests/test_v161.py`.

## Sin migración.
