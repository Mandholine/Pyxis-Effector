"""OpenAPI 3 description of the local /api/v1 API, served at /openapi.json and /docs.

Paths, dialog and event metadata come from ``contracts.REST_ENDPOINTS``; what each
endpoint does, receives and returns is described in ``DOCS``, written from the
routes, the facade and the services. ``tools/build_api_docs.py`` renders the same
spec into ``PyxisNodes/docs/FLASK_API.md``.
"""

from __future__ import annotations

import os
import re

from flask import Blueprint, Response, current_app, jsonify, send_from_directory

from api.contracts import REST_ENDPOINTS, TRANSPORT_POLICY
from version import PYXIS_VERSION


class F:
    """One documented field: JSON type, meaning and whether it must be present."""

    def __init__(self, type_: str, desc: str, required: bool = False) -> None:
        self.type, self.desc, self.required = type_, desc, required


def R(type_: str, desc: str) -> F:
    """A required request field."""
    return F(type_, desc, True)


# Things that "Try it out" does for real on this machine.
RISKS = {
    "borra": "Borra o reemplaza datos",
    "cierra": "Cierra u oculta la aplicación",
    "dialogo": "Abre un diálogo nativo",
    "proceso": "Lanza procesos o programas",
    "escribe": "Escribe archivos en rutas indicadas por quien llama",
    "red": "Envía o descarga datos por Internet",
}

TAGS = {
    "Sistema": "Versión, limpieza de temporales y enlaces externos.",
    "Actualizaciones": "Aviso de versión nueva y actualización desde la app (solo en la versión compilada).",
    "Diagnóstico": "Estado del servidor, registros y reportes de errores.",
    "Sesión": "Grafo en edición, archivo de bloqueo de Aegisub y cierre.",
    "Eventos": "Notificaciones en vivo por Server-Sent Events.",
    "Configuración": "Preferencias del usuario, zoom y fondo multimedia.",
    "Temas": "Temas de color de la interfaz.",
    "Plantillas de código": "Fragmentos de script guardados por el usuario.",
    "Plantillas de grafo": "Biblioteca de grafos guardados.",
    "Manual": "Manual técnico integrado.",
    "Grafo": "Catálogo de nodos, validación y generación de líneas ASS.",
    "Recursos y geometría": "Imágenes, vectorizado, píxeles y animaciones.",
    "FFmpeg": "Disponibilidad y descarga de FFmpeg.",
    "Vista previa": "Video, audio, fuentes y guion ASS del reproductor.",
    "Telemetría": "Perfilado del coste de renderizado con libass.",
}

DESCRIPTION = f"""API local de Pyxis Effector {PYXIS_VERSION}. Escucha solo en `{TRANSPORT_POLICY.bind_host}`
(puerto 5000, u otro libre si está ocupado).

## Cómo probar un endpoint

1. Pulsa **Authorize** y pega el token.
2. Abre el endpoint, pulsa **Try it out** y luego **Execute**.

**Las pruebas son reales**: actúan sobre tu configuración, tus plantillas y la sesión abierta.
Los endpoints marcados con ⚠ borran datos, cierran la app, abren diálogos, lanzan procesos,
escriben archivos o usan Internet.

## Autenticación

Todo `/api/v1/*` exige la cabecera `{TRANSPORT_POLICY.auth_header}`. En las peticiones GET también
se acepta el parámetro `?{TRANSPORT_POLICY.auth_query_param}=`, salvo en `{TRANSPORT_POLICY.api_prefix}/update/*`, que
además no envía cabeceras CORS. La cabecera `Host` debe ser loopback (`127.0.0.1`, `localhost`, `[::1]`)
o la dirección de enlace configurada. El token no es un secreto por
instalación: se forma como `pyxis-<etapa en minúsculas>-<versión>-client`, con los valores
`PYXIS_STAGE_SHORT` y `PYXIS_VERSION` de `PyxisNodes/src/version.py`.

## Errores

Los errores de la API responden `{{"error": "mensaje"}}` con 400 (petición mal formada), 401 (token
ausente o incorrecto), 403 (`Host` no admitido), 404 (ruta o archivo inexistente), 405 (método no admitido) o 500.

Muchos fallos de la operación en sí responden **200** con `{{"success": false, "error": "..."}}`
o `{{"ok": false}}`: comprueba esos campos además del código HTTP.
"""

# ---------------------------------------------------------------------------
# Reusable field sets and examples
# ---------------------------------------------------------------------------

_OK = {"ok": F("boolean", "true si la operación se hizo.", True)}
_SUCCESS = {"success": F("boolean", "true si la operación se hizo.", True), "error": F("string", "Motivo del fallo.")}

_GRAPH = {
    "nodes": R("array[object]", "Nodos de LiteGraph (id, type, properties, inputs, outputs...)."),
    "links": F("array", "Enlaces entre puertos."),
}
_GRAPH_EXAMPLE = {"nodes": [{"id": 1, "type": "System/Output", "properties": {}}], "links": []}
_GRAPH_NOTE = (
    "El cuerpo es el grafo de LiteGraph. También se admite envuelto como `{\"payload\": grafo}`, "
    "o como texto JSON."
)

_SOURCE = F("string", "`base` (por defecto, el guion de muestra) o `aegisub` (el proyecto abierto).")
_PREVIEW_BODY = {
    "source": _SOURCE,
    "target_output_id": F("any", "Id (o lista de ids) del nodo Output a previsualizar."),
    "payload": F("object", "Grafo actual; ajusta el recorte de tiempo a esas salidas."),
}
_PREVIEW_EXAMPLE = {"source": "base"}

_UPDATE_STATE = {
    "phase": F("string", "idle, downloading, extracting, ready, installing o error.", True),
    "progress": F("integer", "Porcentaje de 0 a 100.", True),
    "error": F("string|null", "Motivo cuando phase es error.", True),
}

_BG = {
    "has_bg": F("boolean", "Hay un fondo activo."),
    "media_type": F("string", "image, video o none."),
    "video_url": F("string", "URL local del video, o vacío."),
    "poster_url": F("string", "URL local del fotograma de portada, o vacío."),
    "data_url": F("string", "Imagen en base64, o vacío."),
}

_TEMPLATE_META = {
    "template_id": F("string", "Identificador."),
    "name": F("string", "Nombre visible."),
    "comment": F("string", "Notas."),
    "created_at": F("string", "Fecha ISO 8601."),
    "updated_at": F("string", "Fecha ISO 8601."),
    "aegisub_version": F("string", "Versión de Aegisub al guardar."),
    "os": F("string", "Sistema operativo al guardar."),
    "pyxis_engine_version": F("string", "Versión del motor."),
    "node_count": F("integer", "Número de nodos."),
    "node_types": F("array[string]", "Tipos de nodo usados."),
    "is_favorite": F("boolean", "Marcada como favorita."),
}
_TEMPLATE_EXAMPLE = {
    "template_id": "20261015_144516_8e03fdb3",
    "name": "Example Simple Effect",
    "comment": "This is the basic sample effect in Pyxis Effector.",
    "created_at": "2026-10-15T14:45:16-03:00",
    "updated_at": "2026-10-15T14:45:16-03:00",
    "aegisub_version": "3.4.2",
    "os": "Windows 10 (AMD64)",
    "pyxis_engine_version": "1.1.0",
    "node_count": 22,
    "node_types": ["Basics/Number", "System/Output"],
    "is_favorite": False,
}
_TEMPLATE_ID = ("template_id", "path", "string", True, "Identificador devuelto por GET /api/v1/templates.")
_LANG = ("lang", "query", "string", False, "`es` (por defecto) o `en`.")

_THEME = {
    "id": R("string", "Identificador; sin él el tema no se guarda."),
    "name": F("string", "Nombre visible."),
    "canvasBg": F("string", "Color del lienzo."),
    "categories": F("object", "Colores por categoría de nodo."),
}
_THEME_EXAMPLE = {"id": "mi_tema", "name": "Mi tema", "canvasBg": "#101418"}

_CONFIG = {
    "theme": F("string", "Tema activo."),
    "language": F("string", "es o en."),
    "ui_zoom": F("number", "Zoom de la interfaz, de 0.5 a 2.5."),
    "grid_mode": F("integer", "Modo de la cuadrícula del lienzo."),
    "canvas_drag_mode": F("string", "select o pan."),
    "undo_steps": F("integer", "Pasos de deshacer."),
    "daemon_mode": F("boolean", "Al terminar, ocultar la ventana en vez de cerrar."),
    "reduced_canvas_animations": F("boolean", "Reducir animaciones del lienzo."),
    "bg_image_mode": F("string", "Ajuste del fondo (cover...)."),
    "bg_image_opacity": F("number", "Opacidad del fondo, de 0 a 1."),
    "convert_video": F("boolean", "Convertir los videos de fondo."),
    "active_template_id": F("string|null", "Plantilla cargada."),
    "active_template_name": F("string|null", "Nombre de la plantilla cargada."),
    "telemetry_scales": F("object", "Escala de cada métrica de telemetría."),
    "telemetry_active_metrics": F("object", "Métricas visibles."),
}

_TELEMETRY = {
    "success": F("boolean", "true si hay un resultado.", True),
    "status": F("string", "ok o error."),
    "job_id": F("integer", "Número de ejecución."),
    "source": F("string", "base o aegisub."),
    "fps": F("number", "Fotogramas por segundo."),
    "frame_budget_ms": F("number", "Tiempo disponible por fotograma."),
    "clip_start_ms": F("integer", "Inicio del tramo medido."),
    "clip_end_ms": F("integer", "Fin del tramo medido."),
    "summary": F("object", "Resumen: peak_ms, avg_ms, p95_ms, budget_usage_pct, dropped_frames, peak_objects..."),
    "frames": F("array[object]", "Métricas por fotograma."),
    "hotspots": F("array[object]", "Hasta 8 momentos más costosos."),
    "empty": F("boolean", "true si todavía no hay ninguna medición."),
    "cancelled": F("boolean", "true si se canceló."),
    "error": F("string", "Motivo del fallo."),
    "message": F("string", "Detalle cuando no se pudo medir."),
}
_TELEMETRY_EXAMPLE = {
    "success": True,
    "status": "ok",
    "source": "base",
    "fps": 23.976,
    "frame_budget_ms": 41.708,
    "summary": {"peak_ms": 12.4, "avg_ms": 3.1, "budget_usage_pct": 29.7, "dropped_frames": 0},
    "frames": [],
    "hotspots": [],
}


def E(tag, summary, description, response, example, *, params=(), body=None, body_example=None,
      body_required=True, errors=None, risks=()):
    """Documentation of one endpoint. ``response`` is a field dict or a single ``F`` for scalar/array bodies."""
    return {
        "tag": tag, "summary": summary, "description": description, "response": response, "example": example,
        "params": params, "body": body, "body_example": body_example, "body_required": body_required,
        "errors": errors or {}, "risks": risks,
    }


DOCS = {
    # --- Sistema ------------------------------------------------------------
    ("GET", "/api/v1/system/version"): E(
        "Sistema", "Versión instalada", "Identificadores de la versión en ejecución.",
        {"version": F("string", "Número de versión.", True), "stage": F("string", "Etapa (Beta...).", True),
         "version_string": F("string", "Versión con prefijo v.", True),
         "full_version": F("string", "Etapa y versión.", True), "app_id": F("string", "Id de la aplicación.", True)},
        {"version": PYXIS_VERSION, "stage": "Beta", "version_string": f"v{PYXIS_VERSION}",
         "full_version": f"Beta v{PYXIS_VERSION}", "app_id": f"Mandholine.Pyxis.NodeEngine.{PYXIS_VERSION}"},
    ),
    ("POST", "/api/v1/system/cleanup-temp"): E(
        "Sistema", "Limpiar archivos temporales",
        "Borra temporales, cachés de fuentes, audios convertidos y clips de vista previa del usuario.",
        {"cleaned_files": F("integer", "Archivos borrados.", True), "freed_bytes": F("integer", "Bytes liberados.", True),
         "error": F("string", "Motivo del fallo.")},
        {"cleaned_files": 12, "freed_bytes": 5242880},
        body={"max_age_hours": F("integer", "Antigüedad mínima para borrar. Por defecto 72."),
              "force_all": F("boolean", "Borrar sin mirar la antigüedad. Por defecto false.")},
        body_example={"max_age_hours": 72, "force_all": False}, body_required=False, risks=("borra",),
    ),
    ("POST", "/api/v1/shell/open-url"): E(
        "Sistema", "Abrir un enlace en el navegador",
        "Abre la URL con el programa del sistema. Solo admite `http://`, `https://` y `mailto:`.",
        _OK, {"ok": True}, body={"url": R("string", "Dirección a abrir.")},
        body_example={"url": "https://github.com/Mandholine/Pyxis-Effector"},
        errors={400: "Falta `url`."}, risks=("proceso",),
    ),
    # --- Actualizaciones ----------------------------------------------------
    ("GET", "/api/v1/update/check"): E(
        "Actualizaciones", "Buscar una versión nueva",
        "Consulta la última release en GitHub. En una copia de desarrollo responde `enabled: false` sin salir a la red. "
        "También entrega una vez el resultado de la última instalación y borra sus restos.",
        {"enabled": F("boolean", "El actualizador está disponible.", True),
         "available": F("boolean", "Hay una versión más nueva con todos sus archivos.", True),
         "current": F("string", "Versión instalada.", True), "latest": F("string|null", "Última publicada.", True),
         "notes_url": F("string|null", "Notas de la release.", True),
         "last_result": F("object|null", "Resultado de la última instalación: ok, version, error.", True),
         "error": F("string|null", "Fallo al consultar.", True)},
        {"enabled": True, "available": False, "current": PYXIS_VERSION, "latest": PYXIS_VERSION,
         "notes_url": f"https://github.com/Mandholine/Pyxis-Effector/releases/tag/v{PYXIS_VERSION}",
         "last_result": None, "error": None},
        risks=("red", "borra"),
    ),
    ("POST", "/api/v1/update/download"): E(
        "Actualizaciones", "Descargar y preparar la actualización",
        "Inicia en segundo plano la descarga, la verificación SHA-256 y la extracción. No instala nada. "
        "El avance se consulta en `/api/v1/update/status`.",
        _UPDATE_STATE, {"phase": "downloading", "progress": 0, "error": None}, risks=("red", "escribe"),
    ),
    ("GET", "/api/v1/update/status"): E(
        "Actualizaciones", "Estado de la actualización", "Fase y porcentaje de la descarga en curso.",
        _UPDATE_STATE, {"phase": "downloading", "progress": 42, "error": None},
    ),
    ("POST", "/api/v1/update/install"): E(
        "Actualizaciones", "Instalar y cerrar la aplicación",
        "Solo con `phase: ready`. Lanza un proceso que reemplaza la carpeta `PyxisNodes` y **cierra Pyxis**.",
        {"ok": F("boolean", "El instalador arrancó.", True), "error": F("string|null", "Motivo si no arrancó.", True)},
        {"ok": False, "error": "No update is ready to install."}, risks=("cierra", "proceso", "borra"),
    ),
    # --- Diagnóstico ----------------------------------------------------------
    ("GET", "/api/v1/health"): E(
        "Diagnóstico", "Estado del servidor", "Confirma que la API responde y quién la sirve.",
        {"status": F("string", "Siempre ok.", True), "service": F("string", "Nombre del servicio.", True),
         "version": F("string", "Versión.", True), "full_version": F("string", "Etapa y versión.", True),
         "pid": F("integer", "Proceso del servidor.", True),
         "endpoints_count": F("integer", "Rutas distintas bajo /api/v1.", True)},
        {"status": "ok", "service": "pyxis-effector-flask-api", "version": PYXIS_VERSION,
         "full_version": f"Beta v{PYXIS_VERSION}", "pid": 4312, "endpoints_count": 68},
    ),
    ("GET", "/api/v1/diagnostics/logs"): E(
        "Diagnóstico", "Leer los registros de consola", "Devuelve el búfer en memoria (hasta 3000 fragmentos).",
        {**_SUCCESS, "logs": F("array[string]", "Salida de consola acumulada.", True)},
        {"success": True, "logs": ["[Pyxis Flask API] Listening on http://127.0.0.1:5000 (PID: 4312)\n"]},
    ),
    ("DELETE", "/api/v1/diagnostics/logs"): E(
        "Diagnóstico", "Vaciar los registros de consola", "Descarta el búfer en memoria.",
        _SUCCESS, {"success": True}, risks=("borra",),
    ),
    ("POST", "/api/v1/diagnostics/client-log"): E(
        "Diagnóstico", "Registrar un mensaje del frontend", "Escribe el mensaje en la consola del servidor.",
        _OK, {"ok": True},
        body={"message": R("any", "Texto a registrar."), "level": F("string", "`error` o `info` (por defecto).")},
        body_example={"level": "info", "message": "Prueba desde /docs"}, errors={400: "Falta `message`."},
    ),
    ("POST", "/api/v1/diagnostics/player-event"): E(
        "Diagnóstico", "Registrar un evento del reproductor", "Guarda los últimos 500 eventos en memoria.",
        _OK, {"ok": True}, body={"message": R("any", "Descripción del evento.")},
        body_example={"message": "video loaded"}, errors={400: "Falta `message`."},
    ),
    ("POST", "/api/v1/diagnostics/bug-report"): E(
        "Diagnóstico", "Enviar un reporte de error",
        "**Envía datos fuera del equipo** a un servicio de Cloudflare: el texto, la captura, datos del sistema y, "
        "salvo que se desactive, los registros. Admite un envío correcto cada 15 segundos.",
        {**_SUCCESS, "cooldown": F("boolean", "true si hay que esperar.")}, {"success": True},
        body={"intent": R("string", "Qué intentabas hacer."), "failure": R("string", "Qué falló."),
              "image_base64": F("string", "Captura."), "resolution": F("string", "Resolución de pantalla."),
              "devtools_logs": F("array", "Registros del navegador."),
              "include_diagnostics": F("boolean", "Adjuntar registros. Por defecto true."),
              "worker_url": F("string", "Destino alternativo del reporte.")},
        body_example={"intent": "", "failure": "", "include_diagnostics": False}, risks=("red",),
    ),
    # --- Sesión y eventos -------------------------------------------------------
    ("POST", "/api/v1/session/release-lock"): E(
        "Sesión", "Liberar a Aegisub", "Borra el archivo de bloqueo, así Aegisub deja de esperar.",
        _OK, {"ok": True}, risks=("borra",),
    ),
    ("POST", "/api/v1/session/complete"): E(
        "Sesión", "Terminar y ocultar",
        "Libera el bloqueo y oculta la ventana (`daemon_mode`) o cierra la aplicación.",
        _OK, {"ok": True}, risks=("cierra",),
    ),
    ("POST", "/api/v1/session/shutdown"): E(
        "Sesión", "Cerrar la aplicación", "Libera el bloqueo y apaga Pyxis. La API deja de responder.",
        {"status": F("string", "Siempre shutting_down.", True)}, {"status": "shutting_down"}, risks=("cierra",),
    ),
    ("GET", "/api/v1/session/graph"): E(
        "Sesión", "Leer el grafo de la sesión",
        "Devuelve una **cadena JSON** cuyo contenido es el grafo serializado (hay que decodificarla otra vez). "
        "Cadena vacía si no hay sesión.",
        F("string", "Grafo serializado."), "{\"nodes\":[],\"links\":[]}",
    ),
    ("PUT", "/api/v1/session/graph"): E(
        "Sesión", "Guardar el grafo de la sesión", "Sobrescribe la sesión. " + _GRAPH_NOTE,
        _OK, {"ok": True}, body=_GRAPH, body_example=_GRAPH_EXAMPLE, risks=("borra",),
    ),
    ("GET", "/api/v1/events"): E(
        "Eventos", "Flujo de eventos (SSE)",
        "Conexión `text/event-stream` que no termina: emite `ui.zoom`, `generation.progress`, `preview.loading`, "
        "`preview.progress` y avisos de sesión. No la pruebes con *Try it out* (la petición queda abierta); "
        "usa `EventSource` con `?auth=`.",
        F("string", "Mensajes `event: <nombre>` y `data: <JSON>`."),
        "event: generation.progress\ndata: 50\n\n",
    ),
    # --- Configuración ----------------------------------------------------------
    ("GET", "/api/v1/config"): E(
        "Configuración", "Leer las preferencias", "Preferencias guardadas, completadas con los valores por defecto.",
        {**_CONFIG, "has_bg_image": F("boolean", "Hay fondo."), "bg_media_type": F("string", "image, video o none."),
         "is_default_bg": F("boolean", "El fondo es el que trae la app.")},
        {"theme": "teal", "language": "es", "ui_zoom": 1.0, "undo_steps": 30, "daemon_mode": True},
    ),
    ("PATCH", "/api/v1/config"): E(
        "Configuración", "Cambiar preferencias",
        "Solo cambia las claves enviadas; las desconocidas se descartan. `remove_bg_media: true` borra el fondo.",
        _OK, {"ok": True},
        body={**_CONFIG, "no_bg": F("boolean", "No mostrar fondo."),
              "remove_bg_media": F("boolean", "Borrar los archivos del fondo actual."),
              "window_state": F("object", "Tamaño y posición de la ventana.")},
        body_example={"language": "es"}, risks=("borra",),
    ),
    ("GET", "/api/v1/config/zoom"): E(
        "Configuración", "Leer el zoom", "Zoom actual de la interfaz.",
        {"ui_zoom": F("number", "Factor de 0.5 a 2.5.", True)}, {"ui_zoom": 1.0},
    ),
    ("PUT", "/api/v1/config/zoom"): E(
        "Configuración", "Fijar el zoom", "Limita el valor a 0.5..2.5, lo guarda y lo aplica a la ventana.",
        {"success": F("boolean", "true.", True), "ui_zoom": F("number", "Valor aplicado.", True)},
        {"success": True, "ui_zoom": 1.25},
        body={"zoom": R("number", "Factor deseado.")}, body_example={"zoom": 1.0}, errors={400: "Falta `zoom`."},
    ),
    ("POST", "/api/v1/config/zoom/step"): E(
        "Configuración", "Subir o bajar el zoom", "Avanza al siguiente paso de zoom.",
        {"success": F("boolean", "true.", True), "ui_zoom": F("number", "Valor aplicado.", True)},
        {"success": True, "ui_zoom": 1.1},
        body={"delta": R("integer", "Positivo acerca, negativo aleja, 0 vuelve a 1.0.")},
        body_example={"delta": 1}, errors={400: "Falta `delta`."},
    ),
    ("GET", "/api/v1/config/bg-media/image"): E(
        "Configuración", "Imagen de fondo en base64",
        "Devuelve una cadena con la data URL, vacía si el fondo es un video o no hay.",
        F("string", "Data URL."), "data:image/webp;base64,UklGR...",
    ),
    ("GET", "/api/v1/config/bg-media"): E(
        "Configuración", "Datos del fondo multimedia",
        "Las URL locales incluyen el token como parámetro `auth`.",
        {**_BG, "is_default": F("boolean", "Es el fondo que trae la app.")},
        {"has_bg": True, "media_type": "video",
         "video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>", "poster_url": "",
         "data_url": "", "is_default": False},
    ),
    ("POST", "/api/v1/config/bg-media"): E(
        "Configuración", "Cambiar el fondo",
        "Procesa la imagen o el video de `file_path` y **reemplaza** el fondo actual. "
        "Sin `file_path` abre un selector de archivos. Los videos se convierten con FFmpeg.",
        {**_SUCCESS, **_BG, "cancelled": F("boolean", "Sin archivo elegido o inexistente."),
         "converted": F("boolean", "Se recodificó el video."), "filename": F("string", "Nombre del archivo origen.")},
        {"success": False, "cancelled": True},
        body={"file_path": F("string", "Ruta local del archivo."),
              "convert_video": F("boolean", "Por defecto true.")},
        body_example={"file_path": "/ruta/fondo.png", "convert_video": True}, body_required=False,
        risks=("borra", "dialogo", "proceso"),
    ),
    # --- Temas ---------------------------------------------------------------------
    ("GET", "/api/v1/themes"): E(
        "Temas", "Listar temas propios", "Objeto cuyas claves son los id de tema.",
        {"<theme_id>": F("object", "Definición del tema, con isCustom: true.")},
        {"mi_tema": {**_THEME_EXAMPLE, "isCustom": True}},
    ),
    ("PUT", "/api/v1/themes"): E(
        "Temas", "Reemplazar todos los temas",
        "Sobrescribe el archivo de temas con el objeto enviado (claves: id de tema).",
        _OK, {"ok": True}, body={"<theme_id>": F("object", "Tema completo, con su `id`.")},
        body_example={"mi_tema": _THEME_EXAMPLE}, risks=("borra",),
    ),
    ("POST", "/api/v1/themes"): E(
        "Temas", "Guardar un tema", "Crea el tema o reemplaza el que tenga el mismo `id`.",
        _OK, {"ok": True}, body=_THEME, body_example=_THEME_EXAMPLE, risks=("borra",),
    ),
    ("DELETE", "/api/v1/themes/{theme_id}"): E(
        "Temas", "Borrar un tema", "Elimina el tema. Responde ok aunque el id no exista.",
        _OK, {"ok": True}, params=(("theme_id", "path", "string", True, "Id del tema."),), risks=("borra",),
    ),
    ("POST", "/api/v1/themes/export"): E(
        "Temas", "Exportar un tema a un archivo",
        "Escribe el JSON en `save_path`; sin él abre el diálogo de guardar. El cuerpo puede ser el tema directamente.",
        {**_SUCCESS, "path": F("string", "Archivo escrito."), "theme_name": F("string", "Nombre del tema."),
         "cancelled": F("boolean", "Diálogo cancelado.")},
        {"success": True, "path": "/ruta/mi_tema.json", "theme_name": "Mi tema"},
        body={"theme": F("object", "Tema a exportar."), "save_path": F("string", "Ruta destino.")},
        body_example={"theme": _THEME_EXAMPLE}, risks=("dialogo", "escribe"),
    ),
    ("POST", "/api/v1/themes/import"): E(
        "Temas", "Importar un tema", "Lee `open_path` y guarda el tema; sin ruta abre el selector.",
        {**_SUCCESS, "theme": F("object", "Tema importado."), "cancelled": F("boolean", "Sin archivo o inexistente.")},
        {"success": True, "theme": {**_THEME_EXAMPLE, "isCustom": True}},
        body={"open_path": F("string", "Archivo JSON del tema.")}, body_example={"open_path": "/ruta/mi_tema.json"},
        body_required=False, risks=("dialogo", "borra"),
    ),
    # --- Plantillas de código --------------------------------------------------------
    ("GET", "/api/v1/code-templates"): E(
        "Plantillas de código", "Leer fragmentos guardados", "Objeto libre tal como lo guardó la interfaz.",
        {"<clave>": F("any", "Fragmento guardado.")}, {},
    ),
    ("PUT", "/api/v1/code-templates"): E(
        "Plantillas de código", "Reemplazar los fragmentos",
        "Sobrescribe **todos** los fragmentos con el objeto enviado.",
        _OK, {"ok": True}, body={"<clave>": F("any", "Fragmento.")},
        body_example={"mi_fragmento": {"code": "x = 1"}}, risks=("borra",),
    ),
    # --- Plantillas de grafo -----------------------------------------------------------
    ("GET", "/api/v1/templates"): E(
        "Plantillas de grafo", "Listar plantillas", "Plantillas del sistema y del usuario.",
        F("array[object]", "Metadatos de cada plantilla, más file_name e is_system."),
        [{**_TEMPLATE_EXAMPLE, "file_name": "Example_Simple_Effect.json", "is_system": True}],
    ),
    ("GET", "/api/v1/templates/{template_id}"): E(
        "Plantillas de grafo", "Cargar una plantilla", "Metadatos y grafo. Un id desconocido responde 500.",
        {"metadata": F("object", "Metadatos.", True), "graph": F("object", "Grafo de LiteGraph.", True)},
        {"metadata": _TEMPLATE_EXAMPLE, "graph": _GRAPH_EXAMPLE}, params=(_TEMPLATE_ID,),
        errors={500: "`Template not found` o identificador no válido."},
    ),
    ("POST", "/api/v1/templates"): E(
        "Plantillas de grafo", "Guardar una plantilla",
        "Crea una plantilla de usuario, o actualiza la indicada por `template_id`.",
        _TEMPLATE_META, _TEMPLATE_EXAMPLE,
        body={"name": R("string", "Nombre visible."), "payload": R("object", "Grafo con al menos un nodo."),
              "comment": F("string", "Notas."), "template_id": F("string", "Plantilla a actualizar.")},
        body_example={"name": "Mi efecto", "comment": "", "payload": _GRAPH_EXAMPLE},
        errors={400: "Faltan `name` o `payload`, o el grafo no es válido.", 500: "Nombre vacío o grafo sin nodos."},
        risks=("borra",),
    ),
    ("POST", "/api/v1/templates/export-file"): E(
        "Plantillas de grafo", "Guardar un grafo como archivo",
        "Escribe el grafo como plantilla en `save_path`; sin él abre el diálogo de guardar. "
        "Responde `null` si se cancela.",
        _TEMPLATE_META, {**_TEMPLATE_EXAMPLE, "template_id": "external_1a2b3c4d", "name": "mi_efecto"},
        body={"payload": R("object", "Grafo a exportar."), "save_path": F("string", "Ruta destino."),
              "default_name": F("string", "Nombre sugerido en el diálogo.")},
        body_example={"payload": _GRAPH_EXAMPLE, "default_name": "mi_efecto"}, risks=("dialogo", "escribe"),
    ),
    ("DELETE", "/api/v1/templates/{template_id}"): E(
        "Plantillas de grafo", "Borrar una plantilla",
        "Borra una plantilla del usuario. Las del sistema no se pueden borrar (500).",
        _OK, {"ok": True}, params=(_TEMPLATE_ID,), errors={500: "No existe o es del sistema."}, risks=("borra",),
    ),
    ("POST", "/api/v1/templates/{template_id}/favorite"): E(
        "Plantillas de grafo", "Marcar o desmarcar favorita", "Alterna la marca de favorita.",
        {"is_favorite": F("boolean", "Estado resultante.", True)}, {"is_favorite": True},
        params=(_TEMPLATE_ID,), errors={500: "Plantilla inexistente."},
    ),
    ("GET", "/api/v1/templates/{template_id}/export"): E(
        "Plantillas de grafo", "Exportar una plantilla",
        "Aunque es GET, **escribe un archivo**: en `save_path`, o donde se elija en el diálogo.",
        _OK, {"ok": True},
        params=(_TEMPLATE_ID, ("save_path", "query", "string", False, "Ruta destino; sin ella abre el diálogo.")),
        risks=("dialogo", "escribe"),
    ),
    ("POST", "/api/v1/templates/import"): E(
        "Plantillas de grafo", "Importar una plantilla",
        "Lee `load_path` y la guarda como plantilla de usuario; sin ruta abre el selector. "
        "Responde `null` si se cancela o el archivo no existe.",
        _TEMPLATE_META, _TEMPLATE_EXAMPLE, body={"load_path": F("string", "Archivo JSON a importar.")},
        body_example={"load_path": "/ruta/plantilla.json"}, body_required=False,
        errors={400: "El archivo no es JSON válido o no contiene un grafo."}, risks=("dialogo",),
    ),
    # --- Manual ----------------------------------------------------------------------
    ("GET", "/api/v1/docs/toc"): E(
        "Manual", "Índice del manual", "Capítulos y nodos documentados.",
        {**_SUCCESS, "toc": F("array[object]", "file, chapter_num, title, node_count, nodes, search_text.", True)},
        {"success": True, "toc": [{"file": "03 Basics.md", "chapter_num": 3, "title": "Basics", "node_count": 0,
                                  "nodes": [], "search_text": "..."}]},
        params=(_LANG,),
    ),
    ("GET", "/api/v1/docs/chapter/{filename}"): E(
        "Manual", "Leer un capítulo", "Markdown del capítulo; si falta en el idioma pedido usa el español.",
        {**_SUCCESS, "filename": F("string", "Archivo leído."), "content": F("string", "Markdown.")},
        {"success": True, "filename": "03 Basics.md", "content": "# Basics\n..."},
        params=(("filename", "path", "string", True, "Nombre del capítulo según el índice."), _LANG),
    ),
    ("GET", "/api/v1/docs/node"): E(
        "Manual", "Documentación de un nodo", "Sección del manual que describe el nodo.",
        {**_SUCCESS, "found": F("boolean", "Hay documentación.", True), "node_type": F("string", "Tipo."),
         "chapter_file": F("string", "Capítulo."), "chapter_title": F("string", "Título del capítulo."),
         "section_title": F("string", "Título de la sección."), "anchor": F("string", "Ancla."),
         "content": F("string", "Markdown de la sección."), "message": F("string", "Aviso si no se encontró.")},
        {"success": True, "found": True, "node_type": "Basics/Number", "chapter_file": "03 Basics.md",
         "content": "## 1. Nodo `Basics/Number`..."},
        params=(("type", "query", "string", True, "Tipo de nodo (también `node_type`)."), _LANG),
        errors={400: "Falta `type`."},
    ),
    ("GET", "/api/v1/docs/image/{name}"): E(
        "Manual", "Imagen del manual", "Imagen en base64.",
        {**_SUCCESS, "data_url": F("string", "Data URL.")},
        {"success": True, "data_url": "data:image/png;base64,iVBORw0..."},
        params=(("name", "path", "string", True, "Nombre del archivo, por ejemplo `math.png`."),),
    ),
    # --- Grafo ------------------------------------------------------------------------
    ("GET", "/api/v1/nodes/manifest"): E(
        "Grafo", "Catálogo de nodos",
        "Devuelve una **cadena JSON** (hay que decodificarla otra vez) con `data_nodes` y `system_nodes`.",
        F("string", "Catálogo serializado."), "{\"data_nodes\": {}, \"system_nodes\": {}}",
    ),
    ("POST", "/api/v1/graph/validate"): E(
        "Grafo", "Validar el grafo", "Revisa conexiones y propiedades sin generar nada. " + _GRAPH_NOTE,
        {**_SUCCESS,
         "issues": F("array[object]", "severity, node_id, node_title, field, line, error_msg, suggestion...", True),
         "has_critical": F("boolean", "Hay errores que impiden generar.", True),
         "has_warning": F("boolean", "Hay advertencias.", True), "total_issues": F("integer", "Cantidad.", True)},
        {"success": True, "issues": [], "has_critical": False, "has_warning": False, "total_issues": 0},
        body=_GRAPH, body_example=_GRAPH_EXAMPLE,
    ),
    ("POST", "/api/v1/graph/validate-script"): E(
        "Grafo", "Comprobar la sintaxis de un script",
        "Admite las abreviaturas de unidades de Pyxis (`40ms`, `10f`...). Con Lua **no lo pruebes con código ajeno**: "
        "la comprobación lo carga en un intérprete.",
        {"valid": F("boolean", "La sintaxis es correcta.", True), "line": F("integer", "Línea del error."),
         "error": F("string|null", "Mensaje.", True)},
        {"valid": False, "line": 1, "error": "SyntaxError line 1: '(' was never closed"},
        body={"script": R("string", "Código."), "language": F("string", "`Python` (por defecto) o `Lua`.")},
        body_example={"script": "x = 40ms", "language": "Python"}, errors={400: "Falta `script`."},
        risks=("proceso",),
    ),
    ("POST", "/api/v1/graph/estimate"): E(
        "Grafo", "Estimar la carga de trabajo",
        "Calcula cuántas líneas saldrían. También admite `{\"graph_payload\": grafo}`. " + _GRAPH_NOTE,
        {"estimated_lines": F("integer", "Líneas estimadas.", True), "input_lines": F("integer", "Líneas de entrada."),
         "base_units": F("integer", "Unidades (líneas, palabras, sílabas...)."),
         "output_nodes_count": F("integer", "Nodos Output."), "complexity": F("string", "Nivel."),
         "complexity_color": F("string", "Color del nivel."), "is_heavy": F("boolean", "Conviene confirmar."),
         "complexity_key": F("string", "Clave de traducción del nivel."),
         "estimated_size_kb": F("number", "Tamaño estimado de la salida."),
         "expansion_ratio": F("number", "Líneas de salida por línea de entrada."),
         "peak_simultaneous_lines": F("integer", "Máximo de líneas a la vez."),
         "has_audio": F("boolean", "Usa audio."), "has_fbf": F("boolean", "Genera fotograma a fotograma."),
         "has_particles": F("boolean", "Usa partículas."), "has_scripts": F("boolean", "Usa nodos de script."),
         "has_slicer": F("boolean", "Usa Slicer."),
         "last_telemetry_peak_ms": F("number", "Pico de la última medición, si la hay."),
         "last_telemetry_budget_pct": F("number", "Porcentaje del presupuesto de la última medición."),
         "last_telemetry_peak_objects": F("integer", "Objetos en el pico de la última medición."),
         "error": F("string", "Motivo si no se pudo estimar.")},
        {"estimated_lines": 120, "input_lines": 4, "base_units": 24, "output_nodes_count": 1,
         "complexity": "Baja", "complexity_color": "#34d399", "is_heavy": False},
        body=_GRAPH, body_example=_GRAPH_EXAMPLE,
    ),
    ("POST", "/api/v1/graph/process"): E(
        "Grafo", "Generar las líneas para Aegisub",
        "Ejecuta el grafo (**incluido el código de sus nodos de script**), guarda la sesión, **sobrescribe el archivo "
        "de resultado** y libera a Aegisub. Emite `generation.progress`. " + _GRAPH_NOTE,
        {**_SUCCESS, "cancelled": F("boolean", "Se canceló."),
         "lines_generated": F("integer", "Líneas escritas.", True)},
        {"success": True, "cancelled": False, "lines_generated": 120},
        body=_GRAPH, body_example=_GRAPH_EXAMPLE, risks=("proceso", "borra"),
    ),
    ("POST", "/api/v1/graph/cancel"): E(
        "Grafo", "Cancelar la generación", "Detiene la generación y la vista previa en curso.",
        {"success": F("boolean", "true.", True), "cancelled": F("boolean", "true.", True)},
        {"success": True, "cancelled": True},
    ),
    # --- Recursos y geometría ---------------------------------------------------------
    ("POST", "/api/v1/assets/select-image"): E(
        "Recursos y geometría", "Elegir una imagen",
        "Abre el selector y devuelve una cadena con la ruta absoluta, vacía si se cancela.",
        F("string", "Ruta elegida."), "/ruta/imagen.png", risks=("dialogo",),
    ),
    ("GET", "/api/v1/assets/image-data"): E(
        "Recursos y geometría", "Leer una imagen como data URL",
        "Lee el archivo local indicado. `data_url` queda vacío si no existe.",
        {"data_url": F("string", "Data URL o vacío.", True)}, {"data_url": "data:image/png;base64,iVBORw0..."},
        params=(("path", "query", "string", True, "Ruta local de la imagen."),), errors={400: "Falta `path`."},
    ),
    ("POST", "/api/v1/geometry/trace-image"): E(
        "Recursos y geometría", "Vectorizar una imagen",
        "Convierte la imagen en un dibujo ASS con Potrace (propiedades del nodo IMG to Shape).",
        {"shape": F("string", "Comandos de dibujo.", True), "width": F("number", "Ancho."),
         "height": F("number", "Alto."), "points": F("integer", "Puntos."),
         "total_frames": F("integer", "Fotogramas (GIF)."), "frame_index": F("integer", "Fotograma usado."),
         "preview_image_path": F("string", "Imagen trazada."), "shapes_array": F("string", "Todas las figuras."),
         "error": F("string", "Motivo del fallo.")},
        {"shape": "m 0 0 l 100 0 100 100 0 100", "width": 100.0, "height": 100.0, "points": 4,
         "total_frames": 1, "frame_index": 1},
        body={"image_path": R("string", "Ruta local."), "mode": F("string", "Modo de trazado (Potrace)."),
              "threshold": F("integer", "Umbral, por defecto 128."), "tolerance": F("number", "Por defecto 1.0."),
              "invert": F("string", "Normal o Inverted."), "invert_img": F("string", "Normal o Inverted (colores)."),
              "bin_mode": F("string", "Por defecto Luminance."), "alphamax": F("number", "Suavizado de esquinas."),
              "opttoler": F("number", "Tolerancia de curvas."), "turnpolicy": F("string", "Por defecto minority."),
              "preview_frame": F("integer", "Fotograma del GIF (también `frame_idx`).")},
        body_example={"image_path": "/ruta/logo.png", "mode": "Potrace", "threshold": 128},
        risks=("proceso",),
    ),
    ("POST", "/api/v1/geometry/sample-pixels"): E(
        "Recursos y geometría", "Muestrear píxeles",
        "Coordenadas y color de los píxeles opacos (nodo IMG to pixels); como máximo unos 8000.",
        {"pixels_points": F("array", "Listas [x, y, r, g, b, a].", True),
         "total_pixels": F("integer", "Píxeles que superan el alfa.", True),
         "total_frames": F("integer", "Fotogramas.", True), "frame_index": F("integer", "Fotograma usado.", True),
         "preview_image_path": F("string", "Imagen muestreada."), "img_width": F("integer", "Ancho."),
         "img_height": F("integer", "Alto."), "step": F("integer", "Paso pedido."),
         "preview_step": F("integer", "Paso aplicado."), "error": F("string", "Motivo del fallo.")},
        {"pixels_points": [[0.0, 0.0, 255, 255, 255, 255]], "total_pixels": 1, "total_frames": 1, "frame_index": 1},
        body={"image_path": R("string", "Ruta local."), "step": F("integer", "Separación, por defecto 2."),
              "alpha_threshold": F("integer", "Alfa mínimo, por defecto 128."),
              "preview_frame": F("integer", "Fotograma (también `frame` o `frame_idx`).")},
        body_example={"image_path": "/ruta/logo.png", "step": 4},
    ),
    ("POST", "/api/v1/animation/preview"): E(
        "Recursos y geometría", "Previsualizar una animación",
        "Resuelve las figuras de cada fotograma del nodo Animation.",
        {"frames": F("array[string]", "Figura ASS por fotograma.", True),
         "total_frames": F("integer", "Cantidad.", True), "error": F("string", "Motivo del fallo.")},
        {"frames": ["m 0 0 l 10 0 10 10"], "total_frames": 1},
        body={"frames": F("any", "Definición de fotogramas del nodo."),
              "anchor": F("string", "relative (por defecto), center u origin."),
              "upstream_img_to_shape": F("object", "Propiedades de un IMG to Shape conectado (con image_path).")},
        body_example={"frames": "m 0 0 l 10 0 10 10", "anchor": "relative"},
    ),
    # --- FFmpeg ------------------------------------------------------------------------
    ("GET", "/api/v1/tools/ffmpeg/status"): E(
        "FFmpeg", "Comprobar FFmpeg", "Busca el FFmpeg incluido o el del sistema.",
        {"available": F("boolean", "Se encontró.", True), "path": F("string", "Ejecutable."),
         "bundled": F("boolean", "Es el de Pyxis."), "error": F("string", "Motivo del fallo.")},
        {"available": True, "path": "/usr/bin/ffmpeg", "bundled": False},
    ),
    ("POST", "/api/v1/tools/ffmpeg/download"): E(
        "FFmpeg", "Descargar FFmpeg", "Descarga y verifica FFmpeg en segundo plano.",
        _SUCCESS, {"success": True}, risks=("red", "escribe"),
    ),
    ("GET", "/api/v1/tools/ffmpeg/progress"): E(
        "FFmpeg", "Avance de la descarga", "Estado de la descarga de FFmpeg.",
        {"status": F("string", "idle, resolving, downloading, verifying, extracting, done o error.", True),
         "progress": F("number", "Porcentaje.", True), "detail": F("string", "Texto de avance."),
         "error": F("string", "Motivo del fallo."), "target_path": F("string", "Archivo instalado.")},
        {"status": "idle", "progress": 0, "detail": "", "error": "", "target_path": ""},
    ),
    # --- Vista previa ----------------------------------------------------------------------
    ("POST", "/api/v1/preview/cache/invalidate-aegisub"): E(
        "Vista previa", "Olvidar la caché del proyecto de Aegisub",
        "Descarta el proyecto analizado, sus fuentes y la última telemetría (detiene la medición en curso).",
        {"invalidated": F("boolean", "true.", True)}, {"invalidated": True},
    ),
    ("POST", "/api/v1/preview/prewarm"): E(
        "Vista previa", "Precargar el proyecto de Aegisub", "Lo analiza en segundo plano.",
        {"started": F("boolean", "false si no hay proyecto o ya estaba preparado.", True)}, {"started": True},
        risks=("proceso",),
    ),
    ("POST", "/api/v1/preview/cache/invalidate-base"): E(
        "Vista previa", "Olvidar la caché del guion de muestra",
        "Descarta lo leído de `preview_base.ass` y la última telemetría.",
        {"invalidated": F("boolean", "true.", True)}, {"invalidated": True},
    ),
    ("POST", "/api/v1/preview/ensure-base"): E(
        "Vista previa", "Asegurar preview_base.ass",
        "Copia el guion de muestra a los datos del usuario si falta. Devuelve una cadena con su ruta, o `null`.",
        F("string|null", "Ruta del archivo."), "/home/usuario/.local/share/PyxisNodes/preview_base.ass",
    ),
    ("POST", "/api/v1/preview/info"): E(
        "Vista previa", "Datos de la vista previa", "Resolución, tiempos, estilos, diálogos y medios.",
        {"source": F("string", "base o aegisub.", True), "has_aegisub": F("boolean", "Hay proyecto abierto."),
         "res_x": F("integer", "Ancho."), "res_y": F("integer", "Alto."), "fps": F("number", "Fotogramas por segundo."),
         "clip_start_sec": F("number", "Inicio del recorte."), "clip_end_sec": F("number", "Fin del recorte."),
         "styles": F("object", "Estilos ASS."), "dialogues": F("array", "Líneas."),
         "video_file": F("string|null", "Video real."), "audio_file": F("string|null", "Audio real."),
         "media_meta": F("object", "Datos de los flujos."),
         **{name: F("number", desc) for name, desc in (
             ("aspect_ratio", "Relación de aspecto."), ("frame_dur", "Duración de fotograma en ms."),
             ("min_start_ms", "Primer inicio de línea."), ("max_end_ms", "Último fin de línea."),
             ("clip_start_ms", "Inicio del recorte en ms."), ("clip_duration_sec", "Duración del recorte."),
             ("render_start_sec", "Inicio del renderizado."), ("font_size", "Tamaño de la fuente principal."),
             ("storage_x", "Ancho almacenado."), ("storage_y", "Alto almacenado."), ("par", "Relación de píxel."),
             ("video_x_correct_factor", "Corrección horizontal."))},
         **{name: F("boolean", desc) for name, desc in (
             ("has_custom_video", "El proyecto trae video."), ("has_custom_audio", "El proyecto trae audio."),
             ("has_real_video", "Hay archivo de video."), ("has_real_audio", "Hay archivo de audio."),
             ("is_synthetic_dummy", "El video es un fondo generado."), ("is_audio_decoupled", "Audio aparte."),
             ("scaled_border_and_shadow", "Bordes y sombras escalados."))},
         "font_name": F("string", "Fuente principal."), "path": F("string|null", "Guion ASS de origen."),
         "clip_path": F("string|null", "Clip preparado."), "dummy_info": F("object", "Datos del video ficticio."),
         "real_video_file": F("string|null", "Igual que video_file."),
         "real_audio_file": F("string|null", "Igual que audio_file.")},
        {"source": "base", "has_aegisub": False, "res_x": 1280, "res_y": 720, "fps": 23.976,
         "clip_start_sec": 0.0, "clip_end_sec": 15.0, "styles": {}, "dialogues": []},
        body=_PREVIEW_BODY, body_example=_PREVIEW_EXAMPLE, body_required=False, risks=("proceso",),
    ),
    ("POST", "/api/v1/preview/video-url"): E(
        "Vista previa", "URL del video", "Puede convertir el video con FFmpeg. La URL incluye el token.",
        {"video_url": F("string", "URL local, o vacío.", True)},
        {"video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>"},
        body=_PREVIEW_BODY, body_example=_PREVIEW_EXAMPLE, body_required=False, risks=("proceso",),
    ),
    ("POST", "/api/v1/preview/audio-url"): E(
        "Vista previa", "URL del audio", "Puede convertir el audio con FFmpeg. Vacío si no hay audio aparte.",
        {"audio_url": F("string", "URL local, o vacío.", True)}, {"audio_url": ""},
        body=_PREVIEW_BODY, body_example=_PREVIEW_EXAMPLE, body_required=False, risks=("proceso",),
    ),
    ("POST", "/api/v1/preview/source-bundle"): E(
        "Vista previa", "Todo lo que necesita el reproductor", "Datos, video, audio, fuentes y guion inicial juntos.",
        {"info": F("object|null", "Igual que /preview/info.", True), "video_url": F("string", "Video.", True),
         "audio_url": F("string", "Audio.", True), "fonts_map": F("object|null", "null si el hash no cambió.", True),
         "fonts_hash": F("string|null", "Huella de las fuentes.", True),
         "font_collisions": F("array", "Fuentes con el mismo nombre."), "base_ass": F("string", "Guion ASS.", True),
         "cancelled": F("boolean", "Se canceló.", True)},
        {"info": {"source": "base"}, "video_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>",
         "audio_url": "", "fonts_map": {}, "fonts_hash": "base:9f2c", "font_collisions": [],
         "base_ass": "[Script Info]\n...", "cancelled": False},
        body={**_PREVIEW_BODY, "last_fonts_hash": F("string|null", "Huella que ya tiene el cliente.")},
        body_example=_PREVIEW_EXAMPLE, body_required=False, risks=("proceso",),
    ),
    ("GET", "/api/v1/preview/fonts"): E(
        "Vista previa", "Fuentes de la vista previa", "Objeto cuyas claves son nombres de fuente.",
        {"<fuente>": F("object", "http_url, path, mime y datos de identidad.")},
        {"arial": {"http_url": "http://127.0.0.1:28723/media_file?path=...&auth=<token>",
                   "path": "/usr/share/fonts/arial.ttf", "mime": "font/ttf"}},
        params=(("source", "query", "string", False, "`base` (por defecto) o `aegisub`."),),
    ),
    ("POST", "/api/v1/preview/initial-ass"): E(
        "Vista previa", "Guion ASS inicial", "Guion sin efectos, con la resolución ajustada.",
        {"content": F("string", "Texto ASS, o vacío.", True)}, {"content": "[Script Info]\nPlayResX: 1280\n..."},
        body=_PREVIEW_BODY, body_example=_PREVIEW_EXAMPLE, body_required=False,
    ),
    ("POST", "/api/v1/preview/generate-ass"): E(
        "Vista previa", "Generar el ASS de la vista previa",
        "Ejecuta el grafo (**incluido el código de sus scripts**) sin tocar el resultado de Aegisub. "
        "El cuerpo puede ser el grafo directamente. Emite `preview.progress`.",
        {**_SUCCESS, "content": F("string", "Guion ASS."), "cancelled": F("boolean", "Se canceló."),
         "clip_start_sec": F("number", "Inicio."), "clip_end_sec": F("number", "Fin."),
         "clip_duration_sec": F("number", "Duración."), "clip_start_ms": F("integer", "Inicio."),
         "clip_end_ms": F("integer", "Fin.")},
        {"success": True, "content": "[Script Info]\n...", "clip_start_sec": 0.0, "clip_end_sec": 15.0},
        body={"payload": R("object", "Grafo."), "target_output_id": F("any", "Salida o lista de salidas."),
              "out_filename": F("string", "Nombre interno, por defecto preview_dummy.ass."),
              "preview_res_x": F("integer", "Ancho."), "preview_res_y": F("integer", "Alto."),
              "source": _SOURCE, "for_hardsub": F("boolean", "Desplazar tiempos al inicio del recorte.")},
        body_example={"payload": _GRAPH_EXAMPLE, "source": "base"}, risks=("proceso",),
    ),
    ("POST", "/api/v1/preview/cancel"): E(
        "Vista previa", "Cancelar la vista previa", "Detiene la generación y los procesos FFmpeg de la vista previa.",
        {"success": F("boolean", "true.", True), "cancelled": F("boolean", "true.", True)},
        {"success": True, "cancelled": True},
    ),
    ("POST", "/api/v1/preview/hardsub"): E(
        "Vista previa", "Exportar un clip MP4 con subtítulos quemados",
        "Renderiza con FFmpeg en `save_path` (lo sobrescribe); sin él abre el diálogo de guardar.",
        {**_SUCCESS, "saved_path": F("string", "Video escrito."), "data_url": F("string", "El MP4 en base64."),
         "cancelled": F("boolean", "Se canceló."), "message": F("string", "Detalle de la cancelación.")},
        {"success": False, "cancelled": True, "message": "Rendering cancelled by user"},
        body={"payload": R("object", "Grafo."), "save_path": F("string", "MP4 destino."),
              "target_output_id": F("any", "Salida o lista."), "out_filename": F("string", "Nombre sugerido."),
              "source": _SOURCE, "base_ass_path": F("string", "Guion base (solo con save_path).")},
        body_example={"payload": _GRAPH_EXAMPLE, "source": "base"}, risks=("dialogo", "proceso", "escribe"),
    ),
    # --- Telemetría ----------------------------------------------------------------------------
    ("POST", "/api/v1/telemetry/run"): E(
        "Telemetría", "Medir el coste de renderizado",
        "Genera el guion si hace falta y lo mide con procesos `libass_profiler` (puede compilarlo si no está).",
        _TELEMETRY, _TELEMETRY_EXAMPLE,
        body={"payload": F("object", "Grafo."), "target_output_id": F("any", "Salida o lista."), "source": _SOURCE,
              "force_regenerate": F("boolean", "No reutilizar el último guion."),
              "clip_start_ms": F("integer", "Inicio."), "clip_end_ms": F("integer", "Fin.")},
        body_example={"source": "base"}, body_required=False, risks=("proceso",),
    ),
    ("GET", "/api/v1/telemetry/last"): E(
        "Telemetría", "Última medición", "Sin mediciones responde `success: false, empty: true`.",
        _TELEMETRY, {"success": False, "empty": True},
    ),
    ("POST", "/api/v1/telemetry/cancel"): E(
        "Telemetría", "Cancelar la medición", "Mata los procesos de medición.", _SUCCESS, {"success": True},
    ),
    ("DELETE", "/api/v1/telemetry/cache"): E(
        "Telemetría", "Borrar la medición guardada", "Descarta el resultado y el guion en memoria.",
        _SUCCESS, {"success": True}, risks=("borra",),
    ),
}

# Served by flask_app.py itself, so they are not in the contract registry.
_APP_ENDPOINTS = (("GET", "/api/v1/health"), ("GET", "/api/v1/events"))

# ---------------------------------------------------------------------------
# Spec builder
# ---------------------------------------------------------------------------


def _schema(type_: str) -> dict:
    if type_ == "any":
        return {}
    if type_.endswith("|null"):
        return {**_schema(type_[:-5]), "nullable": True}
    if type_.startswith("array"):
        item = type_[6:-1] if type_.endswith("]") else ""
        return {"type": "array", "items": _schema(item) if item else {}}
    return {"type": type_}


def _field_schema(field: F) -> dict:
    return {**_schema(field.type), "description": field.desc}


def _object_schema(fields) -> dict:
    if isinstance(fields, F):
        return _field_schema(fields)
    # A "<name>" key documents a map with caller-chosen keys.
    named = {k: v for k, v in fields.items() if not k.startswith("<")}
    schema = {"type": "object"}
    if named:
        schema["properties"] = {k: _field_schema(v) for k, v in named.items()}
        required = [k for k, v in named.items() if v.required]
        if required:
            schema["required"] = required
    for key, value in fields.items():
        if key.startswith("<"):
            schema["additionalProperties"] = _field_schema(value)
    return schema


def _error(description: str) -> dict:
    return {
        "description": description,
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
    }


def _operation(method: str, path: str, doc: dict, contract) -> dict:
    risks = list(doc["risks"])
    description = doc["description"]
    if risks:
        description = f"⚠ **{'. '.join(RISKS[r] for r in risks)}.**\n\n{description}"
    if contract is not None and contract.emitted_events:
        description += f"\n\nEventos que emite: {', '.join(f'`{e}`' for e in contract.emitted_events)}."

    content_type = "text/event-stream" if path.endswith("/events") else "application/json"
    responses = {
        "200": {
            "description": "Respuesta correcta.",
            "content": {content_type: {"schema": _object_schema(doc["response"]), "example": doc["example"]}},
        }
    }
    # Endpoints that answer `null` when the user cancels.
    if path in ("/api/v1/templates/export-file", "/api/v1/templates/import"):
        responses["200"]["content"][content_type]["schema"]["nullable"] = True

    errors = dict(doc["errors"])
    if doc["body"] is not None:
        errors[400] = " ".join(filter(None, ["Cuerpo que no es JSON válido.", errors.get(400)]))
    errors.setdefault(500, "Error interno.")
    errors[401] = "Token ausente o incorrecto."
    for code in sorted(errors):
        responses[str(code)] = _error(errors[code])

    slug = re.sub(r"[^a-z0-9]+", "_", path.removeprefix(TRANSPORT_POLICY.api_prefix).lower()).strip("_")
    operation = {
        "tags": [doc["tag"]],
        "summary": ("⚠ " if risks else "") + doc["summary"],
        "description": description,
        "operationId": f"{method.lower()}_{slug}",
        "responses": responses,
    }
    if risks:
        operation["x-pyxis-risks"] = risks
    if doc["params"]:
        operation["parameters"] = [
            {"name": name, "in": where, "required": required, "description": desc, "schema": _schema(type_)}
            for name, where, type_, required, desc in doc["params"]
        ]
    if doc["body"] is not None:
        operation["requestBody"] = {
            "required": doc["body_required"],
            "content": {"application/json": {"schema": _object_schema(doc["body"]), "example": doc["body_example"]}},
        }
    return operation


def build_spec() -> dict:
    """Return the OpenAPI 3 document. It never contains the client token."""
    contracts = {(c.method, c.path): c for c in REST_ENDPOINTS}
    paths: dict = {}
    for key in [*contracts, *_APP_ENDPOINTS]:
        method, path = key
        paths.setdefault(path, {})[method.lower()] = _operation(method, path, DOCS[key], contracts.get(key))
    return {
        "openapi": "3.0.3",
        "info": {"title": "Pyxis Effector API", "version": PYXIS_VERSION, "description": DESCRIPTION},
        "servers": [{"url": "/"}],
        "security": [{"clientAuth": []}],
        "tags": [{"name": name, "description": desc} for name, desc in TAGS.items()],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "clientAuth": {"type": "apiKey", "in": "header", "name": TRANSPORT_POLICY.auth_header}
            },
            "schemas": {
                "Error": {"type": "object", "properties": {"error": {"type": "string"}}, "required": ["error"]}
            },
        },
    }


# ---------------------------------------------------------------------------
# /openapi.json and /docs (public: they describe the API, they do not call it)
# ---------------------------------------------------------------------------

DOCS_PATHS = ("/docs", "/openapi.json")
_ASSETS = ("swagger-ui.css", "swagger-ui-bundle.js")
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pyxis Effector API</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/docs/swagger-ui.css">
</head>
<body>
<div id="swagger-ui"></div>
<script src="/docs/swagger-ui-bundle.js"></script>
<script src="/docs/init.js"></script>
</body>
</html>
"""
# validatorUrl null: Swagger UI would otherwise send the spec URL to validator.swagger.io.
_INIT_JS = 'SwaggerUIBundle({ url: "/openapi.json", dom_id: "#swagger-ui", validatorUrl: null });\n'

openapi_bp = Blueprint("pyxis_openapi", __name__)


@openapi_bp.after_request
def _harden(response: Response) -> Response:
    response.headers["Content-Security-Policy"] = _CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@openapi_bp.route("/openapi.json", methods=["GET"])
def openapi_json():
    return jsonify(build_spec())


@openapi_bp.route("/docs", methods=["GET"])
def docs_page():
    return Response(_PAGE, mimetype="text/html")


@openapi_bp.route("/docs/init.js", methods=["GET"])
def docs_init():
    return Response(_INIT_JS, mimetype="text/javascript")


@openapi_bp.route("/docs/<any(%s):name>" % ", ".join(f'"{a}"' for a in _ASSETS), methods=["GET"])
def docs_asset(name: str):
    vendor = os.path.join(current_app.config["PYXIS_UI_DIR"], "vendor", "swagger-ui")
    return send_from_directory(vendor, name)
