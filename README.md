# paysandu_cya

Lista de precios de Carnes y Alimentos Paysandú: https://paysandu-cya.github.io/lista_precios/

- `index.html`: la página, con los productos (`D`), las descripciones (`desc`) y las fotos (`IMG`). GitHub la publica sola desde `main`.
- `img/`: una foto por archivo.
- `herramientas/actualizar_precios.py`: pasa a la página los cambios de la planilla.
- `herramientas/leer_scanntech.py` y `herramientas/copia_listado.py`: leen el listado de la caja.
- `herramientas/probar_sitio.js`: abre la página y revisa productos, tarjetas, fotos y buscador. Correrlo siempre antes de publicar; si no da `"ok": true`, no publicar.

El repositorio es público: no subir listados de la caja ni datos internos.
