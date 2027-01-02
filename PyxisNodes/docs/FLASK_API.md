<!-- Generado por tools/build_api_docs.py: no editar a mano. -->

# API Flask de Pyxis Effector

Con la aplicación abierta, el mismo contenido se puede probar en `http://127.0.0.1:5000/docs`.

API local de Pyxis Effector X.Y.Z. Escucha solo en `127.0.0.1`
(puerto 5000, u otro libre si está ocupado).

## Cómo probar un endpoint

1. Pulsa **Authorize** y pega el token.
2. Abre el endpoint, pulsa **Try it out** y luego **Execute**.

**Las pruebas son reales**: actúan sobre tu configuración, tus plantillas y la sesión abierta.
Los endpoints marcados con ⚠ borran datos, cierran la app, abren diálogos, lanzan procesos,
escriben archivos o usan Internet.

## Autenticación

Todo `/api/v1/*` exige la cabecera `X-Pyxis-Client-Auth`. En las peticiones GET también
se acepta el parámetro `?auth=`, salvo en `/api/v1/update/*`, que
además no envía cabeceras CORS. La cabecera `Host` debe ser loopback (`127.0.0.1`, `localhost`, `[::1]`)
o la dirección de enlace configurada. El token no es un secreto por
instalación: se forma como `pyxis-<etapa en minúsculas>-<versión>-client`, con los valores
`PYXIS_STAGE_SHORT` y `PYXIS_VERSION` de `PyxisNodes/src/version.py`.

## Errores

Los errores de la API responden `{"error": "mensaje"}` con 400 (petición mal formada), 401 (token
ausente o incorrecto), 403 (`Host` no admitido), 404 (ruta o archivo inexistente), 405 (método no admitido) o 500.

Muchos fallos de la operación en sí responden **200** con `{"success": false, "error": "..."}`
o `{"ok": false}`: comprueba esos campos además del código HTTP.

## Avisos ⚠

- Borra o reemplaza datos.
- Cierra u oculta la aplicación.
- Abre un diálogo nativo.
- Lanza procesos o programas.
- Escribe archivos en rutas indicadas por quien llama.
- Envía o descarga datos por Internet.

## Sistema

Versión, limpieza de temporales y enlaces externos.

### `GET /api/v1/system/version`

**Versión instalada**

Identificadores de la versión en ejecución.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `version` | string | sí | Número de versión. |
| `stage` | string | sí | Etapa (Beta...). |
| `version_string` | string | sí | Versión con prefijo v. |
| `full_version` | string | sí | Etapa y versión. |
| `app_id` | string | sí | Id de la aplicación. |

```json
{
  "version": "X.Y.Z",
  "stage": "Beta",
  "version_string": "vX.Y.Z",
  "full_version": "Beta vX.Y.Z",
  "app_id": "Mandholine.Pyxis.NodeEngine.X.Y.Z"
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/system/cleanup-temp`

**⚠ Limpiar archivos temporales**

⚠ **Borra o reemplaza datos.**

Borra temporales, cachés de fuentes, audios convertidos y clips de vista previa del usuario.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `max_age_hours` | integer | no | Antigüedad mínima para borrar. Por defecto 72. |
| `force_all` | boolean | no | Borrar sin mirar la antigüedad. Por defecto false. |

```json
{
  "max_age_hours": 72,
  "force_all": false
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `cleaned_files` | integer | sí | Archivos borrados. |
| `freed_bytes` | integer | sí | Bytes liberados. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "cleaned_files": 12,
  "freed_bytes": 5242880
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/shell/open-url`

**⚠ Abrir un enlace en el navegador**

⚠ **Lanza procesos o programas.**

Abre la URL con el programa del sistema. Solo admite `http://`, `https://` y `mailto:`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `url` | string | sí | Dirección a abrir. |

```json
{
  "url": "https://github.com/Mandholine/Pyxis-Effector"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `url`. · 401: Token ausente o incorrecto. · 500: Error interno.

## Actualizaciones

Aviso de versión nueva y actualización desde la app (solo en la versión compilada).

### `GET /api/v1/update/check`

**⚠ Buscar una versión nueva**

⚠ **Envía o descarga datos por Internet. Borra o reemplaza datos.**

Consulta la última release en GitHub. En una copia de desarrollo responde `enabled: false` sin salir a la red. También entrega una vez el resultado de la última instalación y borra sus restos.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `enabled` | boolean | sí | El actualizador está disponible. |
| `available` | boolean | sí | Hay una versión más nueva con todos sus archivos. |
| `current` | string | sí | Versión instalada. |
| `latest` | string o null | sí | Última publicada. |
| `notes_url` | string o null | sí | Notas de la release. |
| `last_result` | object o null | sí | Resultado de la última instalación: ok, version, error. |
| `error` | string o null | sí | Fallo al consultar. |

```json
{
  "enabled": true,
  "available": false,
  "current": "X.Y.Z",
  "latest": "X.Y.Z",
  "notes_url": "https://github.com/Mandholine/Pyxis-Effector/releases/tag/vX.Y.Z",
  "last_result": null,
  "error": null
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/update/download`

**⚠ Descargar y preparar la actualización**

⚠ **Envía o descarga datos por Internet. Escribe archivos en rutas indicadas por quien llama.**

Inicia en segundo plano la descarga, la verificación SHA-256 y la extracción. No instala nada. El avance se consulta en `/api/v1/update/status`.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `phase` | string | sí | idle, downloading, extracting, ready, installing o error. |
| `progress` | integer | sí | Porcentaje de 0 a 100. |
| `error` | string o null | sí | Motivo cuando phase es error. |

```json
{
  "phase": "downloading",
  "progress": 0,
  "error": null
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/update/status`

**Estado de la actualización**

Fase y porcentaje de la descarga en curso.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `phase` | string | sí | idle, downloading, extracting, ready, installing o error. |
| `progress` | integer | sí | Porcentaje de 0 a 100. |
| `error` | string o null | sí | Motivo cuando phase es error. |

```json
{
  "phase": "downloading",
  "progress": 42,
  "error": null
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/update/install`

**⚠ Instalar y cerrar la aplicación**

⚠ **Cierra u oculta la aplicación. Lanza procesos o programas. Borra o reemplaza datos.**

Solo con `phase: ready`. Lanza un proceso que reemplaza la carpeta `PyxisNodes` y **cierra Pyxis**.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | El instalador arrancó. |
| `error` | string o null | sí | Motivo si no arrancó. |

```json
{
  "ok": false,
  "error": "No update is ready to install."
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Diagnóstico

Estado del servidor, registros y reportes de errores.

### `GET /api/v1/diagnostics/logs`

**Leer los registros de consola**

Devuelve el búfer en memoria (hasta 3000 fragmentos).

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `logs` | array[string] | sí | Salida de consola acumulada. |

```json
{
  "success": true,
  "logs": [
    "[Pyxis Flask API] Listening on http://127.0.0.1:5000 (PID: 4312)\n"
  ]
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `DELETE /api/v1/diagnostics/logs`

**⚠ Vaciar los registros de consola**

⚠ **Borra o reemplaza datos.**

Descarta el búfer en memoria.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "success": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/diagnostics/client-log`

**Registrar un mensaje del frontend**

Escribe el mensaje en la consola del servidor.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `message` | cualquiera | sí | Texto a registrar. |
| `level` | string | no | `error` o `info` (por defecto). |

```json
{
  "level": "info",
  "message": "Prueba desde /docs"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `message`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/diagnostics/player-event`

**Registrar un evento del reproductor**

Guarda los últimos 500 eventos en memoria.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `message` | cualquiera | sí | Descripción del evento. |

```json
{
  "message": "video loaded"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `message`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/diagnostics/bug-report`

**⚠ Enviar un reporte de error**

⚠ **Envía o descarga datos por Internet.**

**Envía datos fuera del equipo** a un servicio de Cloudflare: el texto, la captura, datos del sistema y, salvo que se desactive, los registros. Admite un envío correcto cada 15 segundos.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `intent` | string | sí | Qué intentabas hacer. |
| `failure` | string | sí | Qué falló. |
| `image_base64` | string | no | Captura. |
| `resolution` | string | no | Resolución de pantalla. |
| `devtools_logs` | array | no | Registros del navegador. |
| `include_diagnostics` | boolean | no | Adjuntar registros. Por defecto true. |
| `worker_url` | string | no | Destino alternativo del reporte. |

```json
{
  "intent": "",
  "failure": "",
  "include_diagnostics": false
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `cooldown` | boolean | no | true si hay que esperar. |

```json
{
  "success": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/health`

**Estado del servidor**

Confirma que la API responde y quién la sirve.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `status` | string | sí | Siempre ok. |
| `service` | string | sí | Nombre del servicio. |
| `version` | string | sí | Versión. |
| `full_version` | string | sí | Etapa y versión. |
| `pid` | integer | sí | Proceso del servidor. |
| `endpoints_count` | integer | sí | Rutas distintas bajo /api/v1. |

```json
{
  "status": "ok",
  "service": "pyxis-effector-flask-api",
  "version": "X.Y.Z",
  "full_version": "Beta vX.Y.Z",
  "pid": 4312,
  "endpoints_count": 68
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Sesión

Grafo en edición, archivo de bloqueo de Aegisub y cierre.

### `POST /api/v1/session/release-lock`

**⚠ Liberar a Aegisub**

⚠ **Borra o reemplaza datos.**

Borra el archivo de bloqueo, así Aegisub deja de esperar.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/session/complete`

**⚠ Terminar y ocultar**

⚠ **Cierra u oculta la aplicación.**

Libera el bloqueo y oculta la ventana (`daemon_mode`) o cierra la aplicación.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/session/shutdown`

**⚠ Cerrar la aplicación**

⚠ **Cierra u oculta la aplicación.**

Libera el bloqueo y apaga Pyxis. La API deja de responder.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `status` | string | sí | Siempre shutting_down. |

```json
{
  "status": "shutting_down"
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/session/graph`

**Leer el grafo de la sesión**

Devuelve una **cadena JSON** cuyo contenido es el grafo serializado (hay que decodificarla otra vez). Cadena vacía si no hay sesión.

**Respuesta 200** (`application/json`)

`string`: Grafo serializado.

```json
"{\"nodes\":[],\"links\":[]}"
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `PUT /api/v1/session/graph`

**⚠ Guardar el grafo de la sesión**

⚠ **Borra o reemplaza datos.**

Sobrescribe la sesión. El cuerpo es el grafo de LiteGraph. También se admite envuelto como `{"payload": grafo}`, o como texto JSON.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `nodes` | array[object] | sí | Nodos de LiteGraph (id, type, properties, inputs, outputs...). |
| `links` | array | no | Enlaces entre puertos. |

```json
{
  "nodes": [
    {
      "id": 1,
      "type": "System/Output",
      "properties": {}
    }
  ],
  "links": []
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## Eventos

Notificaciones en vivo por Server-Sent Events.

### `GET /api/v1/events`

**Flujo de eventos (SSE)**

Conexión `text/event-stream` que no termina: emite `ui.zoom`, `generation.progress`, `preview.loading`, `preview.progress` y avisos de sesión. No la pruebes con *Try it out* (la petición queda abierta); usa `EventSource` con `?auth=`.

**Respuesta 200** (`text/event-stream`)

`string`: Mensajes `event: <nombre>` y `data: <JSON>`.

```text
event: generation.progress
data: 50
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Configuración

Preferencias del usuario, zoom y fondo multimedia.

### `GET /api/v1/config`

**Leer las preferencias**

Preferencias guardadas, completadas con los valores por defecto.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `theme` | string | no | Tema activo. |
| `language` | string | no | es o en. |
| `ui_zoom` | number | no | Zoom de la interfaz, de 0.5 a 2.5. |
| `grid_mode` | integer | no | Modo de la cuadrícula del lienzo. |
| `canvas_drag_mode` | string | no | select o pan. |
| `undo_steps` | integer | no | Pasos de deshacer. |
| `daemon_mode` | boolean | no | Al terminar, ocultar la ventana en vez de cerrar. |
| `reduced_canvas_animations` | boolean | no | Reducir animaciones del lienzo. |
| `bg_image_mode` | string | no | Ajuste del fondo (cover...). |
| `bg_image_opacity` | number | no | Opacidad del fondo, de 0 a 1. |
| `convert_video` | boolean | no | Convertir los videos de fondo. |
| `active_template_id` | string o null | no | Plantilla cargada. |
| `active_template_name` | string o null | no | Nombre de la plantilla cargada. |
| `telemetry_scales` | object | no | Escala de cada métrica de telemetría. |
| `telemetry_active_metrics` | object | no | Métricas visibles. |
| `has_bg_image` | boolean | no | Hay fondo. |
| `bg_media_type` | string | no | image, video o none. |
| `is_default_bg` | boolean | no | El fondo es el que trae la app. |

```json
{
  "theme": "teal",
  "language": "es",
  "ui_zoom": 1.0,
  "undo_steps": 30,
  "daemon_mode": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `PATCH /api/v1/config`

**⚠ Cambiar preferencias**

⚠ **Borra o reemplaza datos.**

Solo cambia las claves enviadas; las desconocidas se descartan. `remove_bg_media: true` borra el fondo.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `theme` | string | no | Tema activo. |
| `language` | string | no | es o en. |
| `ui_zoom` | number | no | Zoom de la interfaz, de 0.5 a 2.5. |
| `grid_mode` | integer | no | Modo de la cuadrícula del lienzo. |
| `canvas_drag_mode` | string | no | select o pan. |
| `undo_steps` | integer | no | Pasos de deshacer. |
| `daemon_mode` | boolean | no | Al terminar, ocultar la ventana en vez de cerrar. |
| `reduced_canvas_animations` | boolean | no | Reducir animaciones del lienzo. |
| `bg_image_mode` | string | no | Ajuste del fondo (cover...). |
| `bg_image_opacity` | number | no | Opacidad del fondo, de 0 a 1. |
| `convert_video` | boolean | no | Convertir los videos de fondo. |
| `active_template_id` | string o null | no | Plantilla cargada. |
| `active_template_name` | string o null | no | Nombre de la plantilla cargada. |
| `telemetry_scales` | object | no | Escala de cada métrica de telemetría. |
| `telemetry_active_metrics` | object | no | Métricas visibles. |
| `no_bg` | boolean | no | No mostrar fondo. |
| `remove_bg_media` | boolean | no | Borrar los archivos del fondo actual. |
| `window_state` | object | no | Tamaño y posición de la ventana. |

```json
{
  "language": "es"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/config/zoom`

**Leer el zoom**

Zoom actual de la interfaz.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ui_zoom` | number | sí | Factor de 0.5 a 2.5. |

```json
{
  "ui_zoom": 1.0
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `PUT /api/v1/config/zoom`

**Fijar el zoom**

Limita el valor a 0.5..2.5, lo guarda y lo aplica a la ventana.

Eventos que emite: `ui.zoom`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `zoom` | number | sí | Factor deseado. |

```json
{
  "zoom": 1.0
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true. |
| `ui_zoom` | number | sí | Valor aplicado. |

```json
{
  "success": true,
  "ui_zoom": 1.25
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `zoom`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/config/zoom/step`

**Subir o bajar el zoom**

Avanza al siguiente paso de zoom.

Eventos que emite: `ui.zoom`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `delta` | integer | sí | Positivo acerca, negativo aleja, 0 vuelve a 1.0. |

```json
{
  "delta": 1
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true. |
| `ui_zoom` | number | sí | Valor aplicado. |

```json
{
  "success": true,
  "ui_zoom": 1.1
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `delta`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/config/bg-media/image`

**Imagen de fondo en base64**

Devuelve una cadena con la data URL, vacía si el fondo es un video o no hay.

**Respuesta 200** (`application/json`)

`string`: Data URL.

```json
"data:image/webp;base64,UklGR..."
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/config/bg-media`

**Datos del fondo multimedia**

Las URL locales incluyen el token como parámetro `auth`.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `has_bg` | boolean | no | Hay un fondo activo. |
| `media_type` | string | no | image, video o none. |
| `video_url` | string | no | URL local del video, o vacío. |
| `poster_url` | string | no | URL local del fotograma de portada, o vacío. |
| `data_url` | string | no | Imagen en base64, o vacío. |
| `is_default` | boolean | no | Es el fondo que trae la app. |

```json
{
  "has_bg": true,
  "media_type": "video",
  "video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>",
  "poster_url": "",
  "data_url": "",
  "is_default": false
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/config/bg-media`

**⚠ Cambiar el fondo**

⚠ **Borra o reemplaza datos. Abre un diálogo nativo. Lanza procesos o programas.**

Procesa la imagen o el video de `file_path` y **reemplaza** el fondo actual. Sin `file_path` abre un selector de archivos. Los videos se convierten con FFmpeg.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `file_path` | string | no | Ruta local del archivo. |
| `convert_video` | boolean | no | Por defecto true. |

```json
{
  "file_path": "/ruta/fondo.png",
  "convert_video": true
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `has_bg` | boolean | no | Hay un fondo activo. |
| `media_type` | string | no | image, video o none. |
| `video_url` | string | no | URL local del video, o vacío. |
| `poster_url` | string | no | URL local del fotograma de portada, o vacío. |
| `data_url` | string | no | Imagen en base64, o vacío. |
| `cancelled` | boolean | no | Sin archivo elegido o inexistente. |
| `converted` | boolean | no | Se recodificó el video. |
| `filename` | string | no | Nombre del archivo origen. |

```json
{
  "success": false,
  "cancelled": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## Temas

Temas de color de la interfaz.

### `GET /api/v1/themes`

**Listar temas propios**

Objeto cuyas claves son los id de tema.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `<clave>` | object | no | Definición del tema, con isCustom: true. |

```json
{
  "mi_tema": {
    "id": "mi_tema",
    "name": "Mi tema",
    "canvasBg": "#101418",
    "isCustom": true
  }
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `PUT /api/v1/themes`

**⚠ Reemplazar todos los temas**

⚠ **Borra o reemplaza datos.**

Sobrescribe el archivo de temas con el objeto enviado (claves: id de tema).

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `<clave>` | object | no | Tema completo, con su `id`. |

```json
{
  "mi_tema": {
    "id": "mi_tema",
    "name": "Mi tema",
    "canvasBg": "#101418"
  }
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/themes`

**⚠ Guardar un tema**

⚠ **Borra o reemplaza datos.**

Crea el tema o reemplaza el que tenga el mismo `id`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `id` | string | sí | Identificador; sin él el tema no se guarda. |
| `name` | string | no | Nombre visible. |
| `canvasBg` | string | no | Color del lienzo. |
| `categories` | object | no | Colores por categoría de nodo. |

```json
{
  "id": "mi_tema",
  "name": "Mi tema",
  "canvasBg": "#101418"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `DELETE /api/v1/themes/{theme_id}`

**⚠ Borrar un tema**

⚠ **Borra o reemplaza datos.**

Elimina el tema. Responde ok aunque el id no exista.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `theme_id` | path | string | sí | Id del tema. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/themes/export`

**⚠ Exportar un tema a un archivo**

⚠ **Abre un diálogo nativo. Escribe archivos en rutas indicadas por quien llama.**

Escribe el JSON en `save_path`; sin él abre el diálogo de guardar. El cuerpo puede ser el tema directamente.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `theme` | object | no | Tema a exportar. |
| `save_path` | string | no | Ruta destino. |

```json
{
  "theme": {
    "id": "mi_tema",
    "name": "Mi tema",
    "canvasBg": "#101418"
  }
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `path` | string | no | Archivo escrito. |
| `theme_name` | string | no | Nombre del tema. |
| `cancelled` | boolean | no | Diálogo cancelado. |

```json
{
  "success": true,
  "path": "/ruta/mi_tema.json",
  "theme_name": "Mi tema"
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/themes/import`

**⚠ Importar un tema**

⚠ **Abre un diálogo nativo. Borra o reemplaza datos.**

Lee `open_path` y guarda el tema; sin ruta abre el selector.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `open_path` | string | no | Archivo JSON del tema. |

```json
{
  "open_path": "/ruta/mi_tema.json"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `theme` | object | no | Tema importado. |
| `cancelled` | boolean | no | Sin archivo o inexistente. |

```json
{
  "success": true,
  "theme": {
    "id": "mi_tema",
    "name": "Mi tema",
    "canvasBg": "#101418",
    "isCustom": true
  }
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## Plantillas de código

Fragmentos de script guardados por el usuario.

### `GET /api/v1/code-templates`

**Leer fragmentos guardados**

Objeto libre tal como lo guardó la interfaz.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `<clave>` | cualquiera | no | Fragmento guardado. |

```json
{}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `PUT /api/v1/code-templates`

**⚠ Reemplazar los fragmentos**

⚠ **Borra o reemplaza datos.**

Sobrescribe **todos** los fragmentos con el objeto enviado.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `<clave>` | cualquiera | no | Fragmento. |

```json
{
  "mi_fragmento": {
    "code": "x = 1"
  }
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## Plantillas de grafo

Biblioteca de grafos guardados.

### `GET /api/v1/templates`

**Listar plantillas**

Plantillas del sistema y del usuario.

**Respuesta 200** (`application/json`)

`array[object]`: Metadatos de cada plantilla, más file_name e is_system.

```json
[
  {
    "template_id": "20261015_144516_8e03fdb3",
    "name": "Example Simple Effect",
    "comment": "This is the basic sample effect in Pyxis Effector.",
    "created_at": "2026-10-15T14:45:16-03:00",
    "updated_at": "2026-10-15T14:45:16-03:00",
    "aegisub_version": "3.4.2",
    "os": "Windows 10 (AMD64)",
    "pyxis_engine_version": "1.1.0",
    "node_count": 22,
    "node_types": [
      "Basics/Number",
      "System/Output"
    ],
    "is_favorite": false,
    "file_name": "Example_Simple_Effect.json",
    "is_system": true
  }
]
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/templates`

**⚠ Guardar una plantilla**

⚠ **Borra o reemplaza datos.**

Crea una plantilla de usuario, o actualiza la indicada por `template_id`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `name` | string | sí | Nombre visible. |
| `payload` | object | sí | Grafo con al menos un nodo. |
| `comment` | string | no | Notas. |
| `template_id` | string | no | Plantilla a actualizar. |

```json
{
  "name": "Mi efecto",
  "comment": "",
  "payload": {
    "nodes": [
      {
        "id": 1,
        "type": "System/Output",
        "properties": {}
      }
    ],
    "links": []
  }
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `template_id` | string | no | Identificador. |
| `name` | string | no | Nombre visible. |
| `comment` | string | no | Notas. |
| `created_at` | string | no | Fecha ISO 8601. |
| `updated_at` | string | no | Fecha ISO 8601. |
| `aegisub_version` | string | no | Versión de Aegisub al guardar. |
| `os` | string | no | Sistema operativo al guardar. |
| `pyxis_engine_version` | string | no | Versión del motor. |
| `node_count` | integer | no | Número de nodos. |
| `node_types` | array[string] | no | Tipos de nodo usados. |
| `is_favorite` | boolean | no | Marcada como favorita. |

```json
{
  "template_id": "20261015_144516_8e03fdb3",
  "name": "Example Simple Effect",
  "comment": "This is the basic sample effect in Pyxis Effector.",
  "created_at": "2026-10-15T14:45:16-03:00",
  "updated_at": "2026-10-15T14:45:16-03:00",
  "aegisub_version": "3.4.2",
  "os": "Windows 10 (AMD64)",
  "pyxis_engine_version": "1.1.0",
  "node_count": 22,
  "node_types": [
    "Basics/Number",
    "System/Output"
  ],
  "is_favorite": false
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Faltan `name` o `payload`, o el grafo no es válido. · 401: Token ausente o incorrecto. · 500: Nombre vacío o grafo sin nodos.

### `GET /api/v1/templates/{template_id}`

**Cargar una plantilla**

Metadatos y grafo. Un id desconocido responde 500.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `template_id` | path | string | sí | Identificador devuelto por GET /api/v1/templates. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `metadata` | object | sí | Metadatos. |
| `graph` | object | sí | Grafo de LiteGraph. |

```json
{
  "metadata": {
    "template_id": "20261015_144516_8e03fdb3",
    "name": "Example Simple Effect",
    "comment": "This is the basic sample effect in Pyxis Effector.",
    "created_at": "2026-10-15T14:45:16-03:00",
    "updated_at": "2026-10-15T14:45:16-03:00",
    "aegisub_version": "3.4.2",
    "os": "Windows 10 (AMD64)",
    "pyxis_engine_version": "1.1.0",
    "node_count": 22,
    "node_types": [
      "Basics/Number",
      "System/Output"
    ],
    "is_favorite": false
  },
  "graph": {
    "nodes": [
      {
        "id": 1,
        "type": "System/Output",
        "properties": {}
      }
    ],
    "links": []
  }
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: `Template not found` o identificador no válido.

### `DELETE /api/v1/templates/{template_id}`

**⚠ Borrar una plantilla**

⚠ **Borra o reemplaza datos.**

Borra una plantilla del usuario. Las del sistema no se pueden borrar (500).

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `template_id` | path | string | sí | Identificador devuelto por GET /api/v1/templates. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: No existe o es del sistema.

### `POST /api/v1/templates/export-file`

**⚠ Guardar un grafo como archivo**

⚠ **Abre un diálogo nativo. Escribe archivos en rutas indicadas por quien llama.**

Escribe el grafo como plantilla en `save_path`; sin él abre el diálogo de guardar. Responde `null` si se cancela.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `payload` | object | sí | Grafo a exportar. |
| `save_path` | string | no | Ruta destino. |
| `default_name` | string | no | Nombre sugerido en el diálogo. |

```json
{
  "payload": {
    "nodes": [
      {
        "id": 1,
        "type": "System/Output",
        "properties": {}
      }
    ],
    "links": []
  },
  "default_name": "mi_efecto"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `template_id` | string | no | Identificador. |
| `name` | string | no | Nombre visible. |
| `comment` | string | no | Notas. |
| `created_at` | string | no | Fecha ISO 8601. |
| `updated_at` | string | no | Fecha ISO 8601. |
| `aegisub_version` | string | no | Versión de Aegisub al guardar. |
| `os` | string | no | Sistema operativo al guardar. |
| `pyxis_engine_version` | string | no | Versión del motor. |
| `node_count` | integer | no | Número de nodos. |
| `node_types` | array[string] | no | Tipos de nodo usados. |
| `is_favorite` | boolean | no | Marcada como favorita. |

```json
{
  "template_id": "external_1a2b3c4d",
  "name": "mi_efecto",
  "comment": "This is the basic sample effect in Pyxis Effector.",
  "created_at": "2026-10-15T14:45:16-03:00",
  "updated_at": "2026-10-15T14:45:16-03:00",
  "aegisub_version": "3.4.2",
  "os": "Windows 10 (AMD64)",
  "pyxis_engine_version": "1.1.0",
  "node_count": 22,
  "node_types": [
    "Basics/Number",
    "System/Output"
  ],
  "is_favorite": false
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/templates/{template_id}/favorite`

**Marcar o desmarcar favorita**

Alterna la marca de favorita.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `template_id` | path | string | sí | Identificador devuelto por GET /api/v1/templates. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `is_favorite` | boolean | sí | Estado resultante. |

```json
{
  "is_favorite": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Plantilla inexistente.

### `GET /api/v1/templates/{template_id}/export`

**⚠ Exportar una plantilla**

⚠ **Abre un diálogo nativo. Escribe archivos en rutas indicadas por quien llama.**

Aunque es GET, **escribe un archivo**: en `save_path`, o donde se elija en el diálogo.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `template_id` | path | string | sí | Identificador devuelto por GET /api/v1/templates. |
| `save_path` | query | string | no | Ruta destino; sin ella abre el diálogo. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ok` | boolean | sí | true si la operación se hizo. |

```json
{
  "ok": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/templates/import`

**⚠ Importar una plantilla**

⚠ **Abre un diálogo nativo.**

Lee `load_path` y la guarda como plantilla de usuario; sin ruta abre el selector. Responde `null` si se cancela o el archivo no existe.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `load_path` | string | no | Archivo JSON a importar. |

```json
{
  "load_path": "/ruta/plantilla.json"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `template_id` | string | no | Identificador. |
| `name` | string | no | Nombre visible. |
| `comment` | string | no | Notas. |
| `created_at` | string | no | Fecha ISO 8601. |
| `updated_at` | string | no | Fecha ISO 8601. |
| `aegisub_version` | string | no | Versión de Aegisub al guardar. |
| `os` | string | no | Sistema operativo al guardar. |
| `pyxis_engine_version` | string | no | Versión del motor. |
| `node_count` | integer | no | Número de nodos. |
| `node_types` | array[string] | no | Tipos de nodo usados. |
| `is_favorite` | boolean | no | Marcada como favorita. |

```json
{
  "template_id": "20261015_144516_8e03fdb3",
  "name": "Example Simple Effect",
  "comment": "This is the basic sample effect in Pyxis Effector.",
  "created_at": "2026-10-15T14:45:16-03:00",
  "updated_at": "2026-10-15T14:45:16-03:00",
  "aegisub_version": "3.4.2",
  "os": "Windows 10 (AMD64)",
  "pyxis_engine_version": "1.1.0",
  "node_count": 22,
  "node_types": [
    "Basics/Number",
    "System/Output"
  ],
  "is_favorite": false
}
```

**Errores:** 400: Cuerpo que no es JSON válido. El archivo no es JSON válido o no contiene un grafo. · 401: Token ausente o incorrecto. · 500: Error interno.

## Manual

Manual técnico integrado.

### `GET /api/v1/docs/toc`

**Índice del manual**

Capítulos y nodos documentados.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `lang` | query | string | no | `es` (por defecto) o `en`. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `toc` | array[object] | sí | file, chapter_num, title, node_count, nodes, search_text. |

```json
{
  "success": true,
  "toc": [
    {
      "file": "03 Basics.md",
      "chapter_num": 3,
      "title": "Basics",
      "node_count": 0,
      "nodes": [],
      "search_text": "..."
    }
  ]
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/docs/chapter/{filename}`

**Leer un capítulo**

Markdown del capítulo; si falta en el idioma pedido usa el español.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `filename` | path | string | sí | Nombre del capítulo según el índice. |
| `lang` | query | string | no | `es` (por defecto) o `en`. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `filename` | string | no | Archivo leído. |
| `content` | string | no | Markdown. |

```json
{
  "success": true,
  "filename": "03 Basics.md",
  "content": "# Basics\n..."
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/docs/node`

**Documentación de un nodo**

Sección del manual que describe el nodo.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `type` | query | string | sí | Tipo de nodo (también `node_type`). |
| `lang` | query | string | no | `es` (por defecto) o `en`. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `found` | boolean | sí | Hay documentación. |
| `node_type` | string | no | Tipo. |
| `chapter_file` | string | no | Capítulo. |
| `chapter_title` | string | no | Título del capítulo. |
| `section_title` | string | no | Título de la sección. |
| `anchor` | string | no | Ancla. |
| `content` | string | no | Markdown de la sección. |
| `message` | string | no | Aviso si no se encontró. |

```json
{
  "success": true,
  "found": true,
  "node_type": "Basics/Number",
  "chapter_file": "03 Basics.md",
  "content": "## 1. Nodo `Basics/Number`..."
}
```

**Errores:** 400: Falta `type`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/docs/image/{name}`

**Imagen del manual**

Imagen en base64.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `name` | path | string | sí | Nombre del archivo, por ejemplo `math.png`. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `data_url` | string | no | Data URL. |

```json
{
  "success": true,
  "data_url": "data:image/png;base64,iVBORw0..."
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Grafo

Catálogo de nodos, validación y generación de líneas ASS.

### `GET /api/v1/nodes/manifest`

**Catálogo de nodos**

Devuelve una **cadena JSON** (hay que decodificarla otra vez) con `data_nodes` y `system_nodes`.

**Respuesta 200** (`application/json`)

`string`: Catálogo serializado.

```json
"{\"data_nodes\": {}, \"system_nodes\": {}}"
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/graph/validate`

**Validar el grafo**

Revisa conexiones y propiedades sin generar nada. El cuerpo es el grafo de LiteGraph. También se admite envuelto como `{"payload": grafo}`, o como texto JSON.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `nodes` | array[object] | sí | Nodos de LiteGraph (id, type, properties, inputs, outputs...). |
| `links` | array | no | Enlaces entre puertos. |

```json
{
  "nodes": [
    {
      "id": 1,
      "type": "System/Output",
      "properties": {}
    }
  ],
  "links": []
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `issues` | array[object] | sí | severity, node_id, node_title, field, line, error_msg, suggestion... |
| `has_critical` | boolean | sí | Hay errores que impiden generar. |
| `has_warning` | boolean | sí | Hay advertencias. |
| `total_issues` | integer | sí | Cantidad. |

```json
{
  "success": true,
  "issues": [],
  "has_critical": false,
  "has_warning": false,
  "total_issues": 0
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/graph/validate-script`

**⚠ Comprobar la sintaxis de un script**

⚠ **Lanza procesos o programas.**

Admite las abreviaturas de unidades de Pyxis (`40ms`, `10f`...). Con Lua **no lo pruebes con código ajeno**: la comprobación lo carga en un intérprete.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `script` | string | sí | Código. |
| `language` | string | no | `Python` (por defecto) o `Lua`. |

```json
{
  "script": "x = 40ms",
  "language": "Python"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `valid` | boolean | sí | La sintaxis es correcta. |
| `line` | integer | no | Línea del error. |
| `error` | string o null | sí | Mensaje. |

```json
{
  "valid": false,
  "line": 1,
  "error": "SyntaxError line 1: '(' was never closed"
}
```

**Errores:** 400: Cuerpo que no es JSON válido. Falta `script`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/graph/estimate`

**Estimar la carga de trabajo**

Calcula cuántas líneas saldrían. También admite `{"graph_payload": grafo}`. El cuerpo es el grafo de LiteGraph. También se admite envuelto como `{"payload": grafo}`, o como texto JSON.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `nodes` | array[object] | sí | Nodos de LiteGraph (id, type, properties, inputs, outputs...). |
| `links` | array | no | Enlaces entre puertos. |

```json
{
  "nodes": [
    {
      "id": 1,
      "type": "System/Output",
      "properties": {}
    }
  ],
  "links": []
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `estimated_lines` | integer | sí | Líneas estimadas. |
| `input_lines` | integer | no | Líneas de entrada. |
| `base_units` | integer | no | Unidades (líneas, palabras, sílabas...). |
| `output_nodes_count` | integer | no | Nodos Output. |
| `complexity` | string | no | Nivel. |
| `complexity_color` | string | no | Color del nivel. |
| `is_heavy` | boolean | no | Conviene confirmar. |
| `complexity_key` | string | no | Clave de traducción del nivel. |
| `estimated_size_kb` | number | no | Tamaño estimado de la salida. |
| `expansion_ratio` | number | no | Líneas de salida por línea de entrada. |
| `peak_simultaneous_lines` | integer | no | Máximo de líneas a la vez. |
| `has_audio` | boolean | no | Usa audio. |
| `has_fbf` | boolean | no | Genera fotograma a fotograma. |
| `has_particles` | boolean | no | Usa partículas. |
| `has_scripts` | boolean | no | Usa nodos de script. |
| `has_slicer` | boolean | no | Usa Slicer. |
| `last_telemetry_peak_ms` | number | no | Pico de la última medición, si la hay. |
| `last_telemetry_budget_pct` | number | no | Porcentaje del presupuesto de la última medición. |
| `last_telemetry_peak_objects` | integer | no | Objetos en el pico de la última medición. |
| `error` | string | no | Motivo si no se pudo estimar. |

```json
{
  "estimated_lines": 120,
  "input_lines": 4,
  "base_units": 24,
  "output_nodes_count": 1,
  "complexity": "Baja",
  "complexity_color": "#34d399",
  "is_heavy": false
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/graph/process`

**⚠ Generar las líneas para Aegisub**

⚠ **Lanza procesos o programas. Borra o reemplaza datos.**

Ejecuta el grafo (**incluido el código de sus nodos de script**), guarda la sesión, **sobrescribe el archivo de resultado** y libera a Aegisub. Emite `generation.progress`. El cuerpo es el grafo de LiteGraph. También se admite envuelto como `{"payload": grafo}`, o como texto JSON.

Eventos que emite: `generation.progress`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `nodes` | array[object] | sí | Nodos de LiteGraph (id, type, properties, inputs, outputs...). |
| `links` | array | no | Enlaces entre puertos. |

```json
{
  "nodes": [
    {
      "id": 1,
      "type": "System/Output",
      "properties": {}
    }
  ],
  "links": []
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `cancelled` | boolean | no | Se canceló. |
| `lines_generated` | integer | sí | Líneas escritas. |

```json
{
  "success": true,
  "cancelled": false,
  "lines_generated": 120
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/graph/cancel`

**Cancelar la generación**

Detiene la generación y la vista previa en curso.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true. |
| `cancelled` | boolean | sí | true. |

```json
{
  "success": true,
  "cancelled": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Recursos y geometría

Imágenes, vectorizado, píxeles y animaciones.

### `POST /api/v1/assets/select-image`

**⚠ Elegir una imagen**

⚠ **Abre un diálogo nativo.**

Abre el selector y devuelve una cadena con la ruta absoluta, vacía si se cancela.

**Respuesta 200** (`application/json`)

`string`: Ruta elegida.

```json
"/ruta/imagen.png"
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/assets/image-data`

**Leer una imagen como data URL**

Lee el archivo local indicado. `data_url` queda vacío si no existe.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `path` | query | string | sí | Ruta local de la imagen. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `data_url` | string | sí | Data URL o vacío. |

```json
{
  "data_url": "data:image/png;base64,iVBORw0..."
}
```

**Errores:** 400: Falta `path`. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/geometry/trace-image`

**⚠ Vectorizar una imagen**

⚠ **Lanza procesos o programas.**

Convierte la imagen en un dibujo ASS con Potrace (propiedades del nodo IMG to Shape).

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `image_path` | string | sí | Ruta local. |
| `mode` | string | no | Modo de trazado (Potrace). |
| `threshold` | integer | no | Umbral, por defecto 128. |
| `tolerance` | number | no | Por defecto 1.0. |
| `invert` | string | no | Normal o Inverted. |
| `invert_img` | string | no | Normal o Inverted (colores). |
| `bin_mode` | string | no | Por defecto Luminance. |
| `alphamax` | number | no | Suavizado de esquinas. |
| `opttoler` | number | no | Tolerancia de curvas. |
| `turnpolicy` | string | no | Por defecto minority. |
| `preview_frame` | integer | no | Fotograma del GIF (también `frame_idx`). |

```json
{
  "image_path": "/ruta/logo.png",
  "mode": "Potrace",
  "threshold": 128
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `shape` | string | sí | Comandos de dibujo. |
| `width` | number | no | Ancho. |
| `height` | number | no | Alto. |
| `points` | integer | no | Puntos. |
| `total_frames` | integer | no | Fotogramas (GIF). |
| `frame_index` | integer | no | Fotograma usado. |
| `preview_image_path` | string | no | Imagen trazada. |
| `shapes_array` | string | no | Todas las figuras. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "shape": "m 0 0 l 100 0 100 100 0 100",
  "width": 100.0,
  "height": 100.0,
  "points": 4,
  "total_frames": 1,
  "frame_index": 1
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/geometry/sample-pixels`

**Muestrear píxeles**

Coordenadas y color de los píxeles opacos (nodo IMG to pixels); como máximo unos 8000.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `image_path` | string | sí | Ruta local. |
| `step` | integer | no | Separación, por defecto 2. |
| `alpha_threshold` | integer | no | Alfa mínimo, por defecto 128. |
| `preview_frame` | integer | no | Fotograma (también `frame` o `frame_idx`). |

```json
{
  "image_path": "/ruta/logo.png",
  "step": 4
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `pixels_points` | array | sí | Listas [x, y, r, g, b, a]. |
| `total_pixels` | integer | sí | Píxeles que superan el alfa. |
| `total_frames` | integer | sí | Fotogramas. |
| `frame_index` | integer | sí | Fotograma usado. |
| `preview_image_path` | string | no | Imagen muestreada. |
| `img_width` | integer | no | Ancho. |
| `img_height` | integer | no | Alto. |
| `step` | integer | no | Paso pedido. |
| `preview_step` | integer | no | Paso aplicado. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "pixels_points": [
    [
      0.0,
      0.0,
      255,
      255,
      255,
      255
    ]
  ],
  "total_pixels": 1,
  "total_frames": 1,
  "frame_index": 1
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/animation/preview`

**Previsualizar una animación**

Resuelve las figuras de cada fotograma del nodo Animation.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `frames` | cualquiera | no | Definición de fotogramas del nodo. |
| `anchor` | string | no | relative (por defecto), center u origin. |
| `upstream_img_to_shape` | object | no | Propiedades de un IMG to Shape conectado (con image_path). |

```json
{
  "frames": "m 0 0 l 10 0 10 10",
  "anchor": "relative"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `frames` | array[string] | sí | Figura ASS por fotograma. |
| `total_frames` | integer | sí | Cantidad. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "frames": [
    "m 0 0 l 10 0 10 10"
  ],
  "total_frames": 1
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## FFmpeg

Disponibilidad y descarga de FFmpeg.

### `GET /api/v1/tools/ffmpeg/status`

**Comprobar FFmpeg**

Busca el FFmpeg incluido o el del sistema.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `available` | boolean | sí | Se encontró. |
| `path` | string | no | Ejecutable. |
| `bundled` | boolean | no | Es el de Pyxis. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "available": true,
  "path": "/usr/bin/ffmpeg",
  "bundled": false
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/tools/ffmpeg/download`

**⚠ Descargar FFmpeg**

⚠ **Envía o descarga datos por Internet. Escribe archivos en rutas indicadas por quien llama.**

Descarga y verifica FFmpeg en segundo plano.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "success": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/tools/ffmpeg/progress`

**Avance de la descarga**

Estado de la descarga de FFmpeg.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `status` | string | sí | idle, resolving, downloading, verifying, extracting, done o error. |
| `progress` | number | sí | Porcentaje. |
| `detail` | string | no | Texto de avance. |
| `error` | string | no | Motivo del fallo. |
| `target_path` | string | no | Archivo instalado. |

```json
{
  "status": "idle",
  "progress": 0,
  "detail": "",
  "error": "",
  "target_path": ""
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

## Vista previa

Video, audio, fuentes y guion ASS del reproductor.

### `POST /api/v1/preview/cache/invalidate-aegisub`

**Olvidar la caché del proyecto de Aegisub**

Descarta el proyecto analizado, sus fuentes y la última telemetría (detiene la medición en curso).

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `invalidated` | boolean | sí | true. |

```json
{
  "invalidated": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/prewarm`

**⚠ Precargar el proyecto de Aegisub**

⚠ **Lanza procesos o programas.**

Lo analiza en segundo plano.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `started` | boolean | sí | false si no hay proyecto o ya estaba preparado. |

```json
{
  "started": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/cache/invalidate-base`

**Olvidar la caché del guion de muestra**

Descarta lo leído de `preview_base.ass` y la última telemetría.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `invalidated` | boolean | sí | true. |

```json
{
  "invalidated": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/ensure-base`

**Asegurar preview_base.ass**

Copia el guion de muestra a los datos del usuario si falta. Devuelve una cadena con su ruta, o `null`.

**Respuesta 200** (`application/json`)

`string o null`: Ruta del archivo.

```json
"/home/usuario/.local/share/PyxisNodes/preview_base.ass"
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/info`

**⚠ Datos de la vista previa**

⚠ **Lanza procesos o programas.**

Resolución, tiempos, estilos, diálogos y medios.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `target_output_id` | cualquiera | no | Id (o lista de ids) del nodo Output a previsualizar. |
| `payload` | object | no | Grafo actual; ajusta el recorte de tiempo a esas salidas. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | sí | base o aegisub. |
| `has_aegisub` | boolean | no | Hay proyecto abierto. |
| `res_x` | integer | no | Ancho. |
| `res_y` | integer | no | Alto. |
| `fps` | number | no | Fotogramas por segundo. |
| `clip_start_sec` | number | no | Inicio del recorte. |
| `clip_end_sec` | number | no | Fin del recorte. |
| `styles` | object | no | Estilos ASS. |
| `dialogues` | array | no | Líneas. |
| `video_file` | string o null | no | Video real. |
| `audio_file` | string o null | no | Audio real. |
| `media_meta` | object | no | Datos de los flujos. |
| `aspect_ratio` | number | no | Relación de aspecto. |
| `frame_dur` | number | no | Duración de fotograma en ms. |
| `min_start_ms` | number | no | Primer inicio de línea. |
| `max_end_ms` | number | no | Último fin de línea. |
| `clip_start_ms` | number | no | Inicio del recorte en ms. |
| `clip_duration_sec` | number | no | Duración del recorte. |
| `render_start_sec` | number | no | Inicio del renderizado. |
| `font_size` | number | no | Tamaño de la fuente principal. |
| `storage_x` | number | no | Ancho almacenado. |
| `storage_y` | number | no | Alto almacenado. |
| `par` | number | no | Relación de píxel. |
| `video_x_correct_factor` | number | no | Corrección horizontal. |
| `has_custom_video` | boolean | no | El proyecto trae video. |
| `has_custom_audio` | boolean | no | El proyecto trae audio. |
| `has_real_video` | boolean | no | Hay archivo de video. |
| `has_real_audio` | boolean | no | Hay archivo de audio. |
| `is_synthetic_dummy` | boolean | no | El video es un fondo generado. |
| `is_audio_decoupled` | boolean | no | Audio aparte. |
| `scaled_border_and_shadow` | boolean | no | Bordes y sombras escalados. |
| `font_name` | string | no | Fuente principal. |
| `path` | string o null | no | Guion ASS de origen. |
| `clip_path` | string o null | no | Clip preparado. |
| `dummy_info` | object | no | Datos del video ficticio. |
| `real_video_file` | string o null | no | Igual que video_file. |
| `real_audio_file` | string o null | no | Igual que audio_file. |

```json
{
  "source": "base",
  "has_aegisub": false,
  "res_x": 1280,
  "res_y": 720,
  "fps": 23.976,
  "clip_start_sec": 0.0,
  "clip_end_sec": 15.0,
  "styles": {},
  "dialogues": []
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/video-url`

**⚠ URL del video**

⚠ **Lanza procesos o programas.**

Puede convertir el video con FFmpeg. La URL incluye el token.

Eventos que emite: `preview.loading`, `preview.progress`.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `target_output_id` | cualquiera | no | Id (o lista de ids) del nodo Output a previsualizar. |
| `payload` | object | no | Grafo actual; ajusta el recorte de tiempo a esas salidas. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `video_url` | string | sí | URL local, o vacío. |

```json
{
  "video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>"
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/audio-url`

**⚠ URL del audio**

⚠ **Lanza procesos o programas.**

Puede convertir el audio con FFmpeg. Vacío si no hay audio aparte.

Eventos que emite: `preview.loading`, `preview.progress`.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `target_output_id` | cualquiera | no | Id (o lista de ids) del nodo Output a previsualizar. |
| `payload` | object | no | Grafo actual; ajusta el recorte de tiempo a esas salidas. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `audio_url` | string | sí | URL local, o vacío. |

```json
{
  "audio_url": ""
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/source-bundle`

**⚠ Todo lo que necesita el reproductor**

⚠ **Lanza procesos o programas.**

Datos, video, audio, fuentes y guion inicial juntos.

Eventos que emite: `preview.loading`, `preview.progress`.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `target_output_id` | cualquiera | no | Id (o lista de ids) del nodo Output a previsualizar. |
| `payload` | object | no | Grafo actual; ajusta el recorte de tiempo a esas salidas. |
| `last_fonts_hash` | string o null | no | Huella que ya tiene el cliente. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `info` | object o null | sí | Igual que /preview/info. |
| `video_url` | string | sí | Video. |
| `audio_url` | string | sí | Audio. |
| `fonts_map` | object o null | sí | null si el hash no cambió. |
| `fonts_hash` | string o null | sí | Huella de las fuentes. |
| `font_collisions` | array | no | Fuentes con el mismo nombre. |
| `base_ass` | string | sí | Guion ASS. |
| `cancelled` | boolean | sí | Se canceló. |

```json
{
  "info": {
    "source": "base"
  },
  "video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>",
  "audio_url": "",
  "fonts_map": {},
  "fonts_hash": "base:9f2c",
  "font_collisions": [],
  "base_ass": "[Script Info]\n...",
  "cancelled": false
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/preview/fonts`

**Fuentes de la vista previa**

Objeto cuyas claves son nombres de fuente.

**Parámetros**

| Nombre | En | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `source` | query | string | no | `base` (por defecto) o `aegisub`. |

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `<clave>` | object | no | http_url, path, mime y datos de identidad. |

```json
{
  "arial": {
    "http_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>",
    "path": "/usr/share/fonts/arial.ttf",
    "mime": "font/ttf"
  }
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/initial-ass`

**Guion ASS inicial**

Guion sin efectos, con la resolución ajustada.

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `target_output_id` | cualquiera | no | Id (o lista de ids) del nodo Output a previsualizar. |
| `payload` | object | no | Grafo actual; ajusta el recorte de tiempo a esas salidas. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `content` | string | sí | Texto ASS, o vacío. |

```json
{
  "content": "[Script Info]\nPlayResX: 1280\n..."
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/generate-ass`

**⚠ Generar el ASS de la vista previa**

⚠ **Lanza procesos o programas.**

Ejecuta el grafo (**incluido el código de sus scripts**) sin tocar el resultado de Aegisub. El cuerpo puede ser el grafo directamente. Emite `preview.progress`.

Eventos que emite: `preview.progress`.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `payload` | object | sí | Grafo. |
| `target_output_id` | cualquiera | no | Salida o lista de salidas. |
| `out_filename` | string | no | Nombre interno, por defecto preview_dummy.ass. |
| `preview_res_x` | integer | no | Ancho. |
| `preview_res_y` | integer | no | Alto. |
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `for_hardsub` | boolean | no | Desplazar tiempos al inicio del recorte. |

```json
{
  "payload": {
    "nodes": [
      {
        "id": 1,
        "type": "System/Output",
        "properties": {}
      }
    ],
    "links": []
  },
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `content` | string | no | Guion ASS. |
| `cancelled` | boolean | no | Se canceló. |
| `clip_start_sec` | number | no | Inicio. |
| `clip_end_sec` | number | no | Fin. |
| `clip_duration_sec` | number | no | Duración. |
| `clip_start_ms` | integer | no | Inicio. |
| `clip_end_ms` | integer | no | Fin. |

```json
{
  "success": true,
  "content": "[Script Info]\n...",
  "clip_start_sec": 0.0,
  "clip_end_sec": 15.0
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/cancel`

**Cancelar la vista previa**

Detiene la generación y los procesos FFmpeg de la vista previa.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true. |
| `cancelled` | boolean | sí | true. |

```json
{
  "success": true,
  "cancelled": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/preview/hardsub`

**⚠ Exportar un clip MP4 con subtítulos quemados**

⚠ **Abre un diálogo nativo. Lanza procesos o programas. Escribe archivos en rutas indicadas por quien llama.**

Renderiza con FFmpeg en `save_path` (lo sobrescribe); sin él abre el diálogo de guardar.

**Cuerpo** (obligatorio)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `payload` | object | sí | Grafo. |
| `save_path` | string | no | MP4 destino. |
| `target_output_id` | cualquiera | no | Salida o lista. |
| `out_filename` | string | no | Nombre sugerido. |
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `base_ass_path` | string | no | Guion base (solo con save_path). |

```json
{
  "payload": {
    "nodes": [
      {
        "id": 1,
        "type": "System/Output",
        "properties": {}
      }
    ],
    "links": []
  },
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |
| `saved_path` | string | no | Video escrito. |
| `data_url` | string | no | El MP4 en base64. |
| `cancelled` | boolean | no | Se canceló. |
| `message` | string | no | Detalle de la cancelación. |

```json
{
  "success": false,
  "cancelled": true,
  "message": "Rendering cancelled by user"
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

## Telemetría

Perfilado del coste de renderizado con libass.

### `POST /api/v1/telemetry/run`

**⚠ Medir el coste de renderizado**

⚠ **Lanza procesos o programas.**

Genera el guion si hace falta y lo mide con procesos `libass_profiler` (puede compilarlo si no está).

**Cuerpo** (opcional)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `payload` | object | no | Grafo. |
| `target_output_id` | cualquiera | no | Salida o lista. |
| `source` | string | no | `base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto). |
| `force_regenerate` | boolean | no | No reutilizar el último guion. |
| `clip_start_ms` | integer | no | Inicio. |
| `clip_end_ms` | integer | no | Fin. |

```json
{
  "source": "base"
}
```

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si hay un resultado. |
| `status` | string | no | ok o error. |
| `job_id` | integer | no | Número de ejecución. |
| `source` | string | no | base o aegisub. |
| `fps` | number | no | Fotogramas por segundo. |
| `frame_budget_ms` | number | no | Tiempo disponible por fotograma. |
| `clip_start_ms` | integer | no | Inicio del tramo medido. |
| `clip_end_ms` | integer | no | Fin del tramo medido. |
| `summary` | object | no | Resumen: peak_ms, avg_ms, p95_ms, budget_usage_pct, dropped_frames, peak_objects... |
| `frames` | array[object] | no | Métricas por fotograma. |
| `hotspots` | array[object] | no | Hasta 8 momentos más costosos. |
| `empty` | boolean | no | true si todavía no hay ninguna medición. |
| `cancelled` | boolean | no | true si se canceló. |
| `error` | string | no | Motivo del fallo. |
| `message` | string | no | Detalle cuando no se pudo medir. |

```json
{
  "success": true,
  "status": "ok",
  "source": "base",
  "fps": 23.976,
  "frame_budget_ms": 41.708,
  "summary": {
    "peak_ms": 12.4,
    "avg_ms": 3.1,
    "budget_usage_pct": 29.7,
    "dropped_frames": 0
  },
  "frames": [],
  "hotspots": []
}
```

**Errores:** 400: Cuerpo que no es JSON válido. · 401: Token ausente o incorrecto. · 500: Error interno.

### `GET /api/v1/telemetry/last`

**Última medición**

Sin mediciones responde `success: false, empty: true`.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si hay un resultado. |
| `status` | string | no | ok o error. |
| `job_id` | integer | no | Número de ejecución. |
| `source` | string | no | base o aegisub. |
| `fps` | number | no | Fotogramas por segundo. |
| `frame_budget_ms` | number | no | Tiempo disponible por fotograma. |
| `clip_start_ms` | integer | no | Inicio del tramo medido. |
| `clip_end_ms` | integer | no | Fin del tramo medido. |
| `summary` | object | no | Resumen: peak_ms, avg_ms, p95_ms, budget_usage_pct, dropped_frames, peak_objects... |
| `frames` | array[object] | no | Métricas por fotograma. |
| `hotspots` | array[object] | no | Hasta 8 momentos más costosos. |
| `empty` | boolean | no | true si todavía no hay ninguna medición. |
| `cancelled` | boolean | no | true si se canceló. |
| `error` | string | no | Motivo del fallo. |
| `message` | string | no | Detalle cuando no se pudo medir. |

```json
{
  "success": false,
  "empty": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `POST /api/v1/telemetry/cancel`

**Cancelar la medición**

Mata los procesos de medición.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "success": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.

### `DELETE /api/v1/telemetry/cache`

**⚠ Borrar la medición guardada**

⚠ **Borra o reemplaza datos.**

Descarta el resultado y el guion en memoria.

**Respuesta 200** (`application/json`)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `success` | boolean | sí | true si la operación se hizo. |
| `error` | string | no | Motivo del fallo. |

```json
{
  "success": true
}
```

**Errores:** 401: Token ausente o incorrecto. · 500: Error interno.
