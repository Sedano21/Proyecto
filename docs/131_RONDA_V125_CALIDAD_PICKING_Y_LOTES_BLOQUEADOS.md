# Ronda V125: Calidad ve los pickings, recibe alerta si se pica un lote bloqueado y deja de recibir la programación de distribución

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V125

## Observaciones
- «A Calidad no le debe llegar estas alertas, toda vez que no le compete»: se refiere al aviso «Programación de distribución 04/12/2026: 15 ruta(s) cargadas por Excel».
- «Calidad debe poder visualizar los pickings y llegar alerta si están picando algún lote bloqueado, eso es importante».

## Cambios
1. **Programación de distribución sin Calidad.**
   - Jefatura y Supervisión de Calidad salen de los destinatarios del tipo `DIST_PROGRAMACION`. El cambio se aplica una sola vez al desplegar, mediante `ALERTAS_ROLES_CAMBIO`, y queda en la auditoría.
   - Las alertas de ese tipo que ya estaban abiertas también dejan de estar en la bandeja de Calidad. Lo hace la revisión periódica (`quitar_destinatarios_retirados`).
   - Es la única alerta de Distribución que le llegaba a Calidad sin corresponderle. La de incidencia de calidad en la entrega se mantiene.
2. **Calidad ve los pickings (solo consulta).** Hay un nuevo permiso `picking.ver` para Jefatura, Supervisión y Asistente de Calidad.
   - **Qué pueden ver:**
     - la «Programación de picking» de todos, con el listado consolidado por cliente;
     - el picking de cada OV y de cada cliente;
     - el formato de control y el «Consolidado del picking».
   - **Qué no pueden hacer:** asignar, iniciar ni registrar. La ventana de asignación no les aparece, y los envíos se rechazan con 403.
   - **Menú de Calidad:** «Pickings (consulta)».
3. **Alerta «Se está picando un lote bloqueado por Calidad»** (`PICKING_LOTE_BLOQUEADO`, prioridad ALTA).
   - **Destinatarios:** Calidad, más el Líder y la Supervisión de Almacén.
   - **Cuándo se emite:**
     - al iniciar un picking cuyo lote reservado está bloqueado, por ejemplo porque Calidad lo observó después de la reserva;
     - al registrar lo picado (por OV, por cliente o con escaneo) de un lote bloqueado.
   - **Qué cuenta como bloqueado:** el lote no está Disponible (observado, en fumigación, pendiente de revisión o liberación, no utilizable…) o Calidad lo restringió para ese cliente.
   - **Detalle:** se emite una vez por picking y lote, y queda en la auditoría.
   - **No detiene el picking:** solo avisa, como se pidió.

## Archivos
`app/catalogs.py`, `app/views/almacen.py`, `app/templates/base.html`, `app/services/picking.py` (`bloqueo_calidad`,
`avisar_lote_bloqueado`), `app/services/alertas_vigencia.py`, `tests/test_v125.py`.
