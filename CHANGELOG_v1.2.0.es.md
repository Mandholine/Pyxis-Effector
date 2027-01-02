# Pyxis Effector v1.2.0 (Beta) — Resumen de Cambios

Esta versión permite actualizar Pyxis desde la propia aplicación, añade shaping OpenType con HarfBuzz y documenta la API local.

### Nuevas Funcionalidades
* **Actualización desde la aplicación:** Pyxis avisa cuando hay una versión nueva, la descarga, comprueba su integridad (SHA-256) y la instala, sin tener que bajar la aplicación a mano. Al instalar se cierra; después hay que recargar las automatizaciones en Aegisub (`Automatización > Recargar`).
* **Shaping OpenType con HarfBuzz:** Aplicación de sustituciones (`GSUB`) y kerning (`GPOS`) de forma portable, con vuelta a FreeType si HarfBuzz no está disponible.
* **Documentación de la API:** Nuevo panel en `/docs` que muestra qué hace, qué recibe y qué devuelve cada endpoint de la API local, con su especificación en `/openapi.json`.

### Mejoras
* **Resolución de fuentes multiplataforma:** Mejor identificación de cara e índice de fuente en Linux (`fontconfig`) y resolución nativa opcional con CoreText en macOS.
* **Kerning:** Recuperado el kerning de FreeType como respaldo cuando `kerning` está activado y `spacing` es 0.

### Seguridad
* La API local rechaza las peticiones cuyo encabezado `Host` no sea el de tu propio equipo.

### Aviso de Actualización
* Desde la v1.1.9 o anteriores, esta versión se instala a mano una última vez. Las siguientes se podrán instalar desde la aplicación.
