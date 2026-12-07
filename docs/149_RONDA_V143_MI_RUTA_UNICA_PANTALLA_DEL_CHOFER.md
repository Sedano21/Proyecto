# Ronda V143 – «Mi ruta» como única pantalla del chofer (07-dic-2026)

> Foto del celular del chofer en «Carga de unidades»: «está todo machucado las letras… allí donde selecciona debería
> ser automático designado quién es el que está en la carga por parte de almacén… en caso que no salga… que el chofer
> lo marque»; «no sale botón para pasar al siguiente paso, que es salida, pero debería habilitarse cuando ya colocó lo
> necesario»; «los choferes deben manejar una sola vista… ver la guía como botones… editar el producto si se carga otra
> cosa o va menos… un cliente puede no salir completo o incompleto… el chofer solo maneja guías, OV no saben».

## Qué se hizo

### Letras apretadas
La regla general `form.pila input{width:100%}` también estiraba las casillas al 100 % del ancho y aplastaba el texto
de cada opción. Ahora las casillas y radios miden 20 px en todo el sistema (`style.css`).

### Una sola pantalla
- El chofer ya no ve «Carga de unidades» en el menú. Si entra por enlace, `alm.loading` lo lleva a «Mi ruta».
- En el paso **Cargar** de «Mi ruta» aparecen, antes de las guías:
  - **a) Avisar que la unidad está lista**: limpia y dónde está; llama a `carga_v70.unidad_lista`.
  - **b) Quiénes cargan**: casillas con los auxiliares y el montacarguista que Almacén asignó al picking de los pedidos
    de la ruta, ya marcados (`chofer_v143.cargadores_sugeridos`). Si Almacén no lo registró, el chofer los marca y queda
    «marcado por usted».
- Cada guía tiene botones grandes **«Ver guía N»** (la de SAP o la subida) y **«Ver guía de la carga (todas)»**.
- En cada guía:
  - **«No sale nada de esta guía»**: el cliente no sale y todo queda como faltante;
  - **«Sube un producto que no está en la guía»**: se registra como sobrante;
  - «Cambiar cantidad», como antes.

### Solo guías, no OV
En «Mi ruta», las novedades, la observación de calidad, la lista de productos y las bolitas muestran guía y cliente,
no el número de OV.

### Botón de salida
- El paso **Salir** muestra **«Lo que falta para salir»**, cada punto con quién lo hace
  (`chofer_v143.requisitos_salida`).
- El botón **«Dar mi visto bueno de salida»** se habilita cuando el chofer ya avisó, se sabe quiénes cargan, revisó
  todas las guías, no quedan faltantes ni observaciones de calidad abiertos y la carga está confirmada («camión cargado»).
- Revisar todas las guías en «Mi ruta» ahora cuenta como la validación de la carga del chofer (`route.carga_chofer`),
  que el auxiliar necesita antes de confirmar «camión cargado». Antes no contaba y la cadena quedaba detenida.
- La autorización final de salida sigue siendo del Líder Operativo (decisión Q16).

## Pruebas

`tests/test_v143.py`:

- los sugeridos salen del picking;
- el chofer marca quiénes cargan;
- guía que no sale y producto de más;
- la revisión de guías cuenta como validación del chofer y habilita su visto bueno;
- el chofer va a «Mi ruta» y no ve OV.
