# Ronda V138: mensaje a varios, recordar cuenta, arrastrar archivos, cámara en celulares y checklists fuera de Calidad

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V138 (permiso `chat.masivo`, parámetro `sesion_recordar_dias`)

## Pedidos
1. «Poder enviar un mensaje masivo a varios usuarios del chat, solo para jefes o coordinadores; por ejemplo, el coordinador de distribución para comunicarse con los choferes.»
2. «Donde dice cargar archivo, que deje arrastrar el archivo para cargar.»
3. «Colocar recordar cuenta y contraseña en las cuentas, porque algunos se olvidan.»
4. «A Calidad le está saliendo checklist de distribución.»
5. «Algunos celulares no permiten abrir la cámara para tomar foto, solo la galería.»

## Cambios
1. **Mensaje a varios.**
   - Nuevo permiso `chat.masivo` para los perfiles de jefatura y coordinación (JEFE_* y COORD_*).
   - En Mensajes, el botón **«Mensaje a varios»** abre una ventana con:
     - el mensaje y una foto opcional;
     - casillas de destinatarios y atajos **«Todos: <perfil>»** (p. ej. «Todos: Conductor») y «Ninguno».
   - A cada persona le llega el mensaje en su conversación y como notificación.
   - Máximo 300 personas por mensaje; queda en la auditoría (`CHAT_MASIVO`).
2. **Arrastrar y soltar archivos** (`v14.js`).
   - Se suelta el archivo sobre el recuadro de cualquier campo de archivo; en la computadora se muestra «o arrastre el archivo aquí».
   - Con varios archivos en un campo múltiple, cada uno va en su fila.
   - Se respeta el tipo aceptado del campo: si no corresponde, avisa.
3. **Recordar mi cuenta.**
   - En el ingreso, la casilla **«Recordar mi cuenta en este dispositivo»**: la sesión sigue abierta aunque se cierre el navegador, por `sesion_recordar_dias` días (30). Sin marcarla, la sesión se cierra al cerrar el navegador, como hasta ahora.
   - El usuario queda escrito en ese dispositivo.
   - La contraseña **no la guarda el módulo**, por seguridad. El navegador ofrece guardarla, porque el formulario ya está marcado para eso. Se advierte no marcar la casilla en una computadora compartida.
4. **Calidad sin el checklist de Distribución.**
   - **Causa:** Calidad tiene el permiso para validar las llegadas de compras e importaciones (`seguridad.llegadas`), y ese permiso también le abría el panel **«Seguridad: validaciones de hoy»**, con los checklists vehiculares y las unidades.
   - **Ahora:** ese panel solo lo ven Seguridad y quien valida checklists. Si Calidad entra a esa dirección, va a sus «Llegadas de compras e importaciones», que siguen en su menú.
5. **Cámara en celulares** (`v14.js`).
   - **Causa:** el botón «Cámara» cambiaba el atributo `capture` del mismo campo justo antes de abrirlo. Varios Android lo ignoran y abren la galería, sobre todo si el campo también acepta PDF o Excel.
   - **Ahora:** abre un campo **nuevo**, solo de imágenes y con la cámara desde que se crea, y la foto pasa al campo real. Si el navegador no lo permite, se usa el método anterior.
   - Comprobado en el navegador: el selector se abre con `accept="image/*"` y `capture="environment"`, y la foto llega al campo del formulario.

6. **Plano de la planta en «Solicitar movimiento».** Al cerrar o cancelar la ventana, el punto 1 y el punto 2 marcados se limpian. Pedido: «cuando se marca en el plano, al cerrar el modal de solicitar movimiento deberían limpiarse esos puntos 1 y 2». Comprobado en el navegador.

## Archivos
`app/services/chat.py`, `app/views/chat.py`, `app/templates/chat.html`, `app/templates/login.html`, `app/views/__init__.py`,
`app/templates/base.html`, `app/views/distribucion.py`, `app/static/v14.js` (`v=1.2`), `app/static/style.css` (`v=1.5.3`),
`app/catalogs.py`, `app/templates/moves.html`, `tests/test_v138.py`.
