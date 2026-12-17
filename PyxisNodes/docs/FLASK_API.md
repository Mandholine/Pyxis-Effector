# Pyxis Effector — Flask REST API Reference

Documentación técnica completa de la **API REST en Flask** de Pyxis Effector, sus clientes HTTP oficiales (Python y JavaScript), contratos de respuesta, manejo de errores, referencia de los **68 endpoints únicos (72 operaciones + `/api/health`)** y guía de ejecución y pruebas.

---

## 1. Arquitectura General

Pyxis Effector expone toda su lógica de aplicación (anteriormente invocada mediante `window.pywebview.api.*` o llamadas directas sobre `PyxisAPI`) a través de una API REST modular en **Flask**, servida tanto en modo **standalone** (`api_server.py`) como **embebido** dentro de la aplicación de escritorio (`main.py` + PyWebView).

```mermaid
flowchart LR
    UI["Frontend Web (LiteGraph / ArtPlayer)<br/>web/*.js"] -->|"fetch() HTTP"| JSClient["window.PyxisApiClient<br/>(web/api_client.js)"]
    PyCaller["Python Callers<br/>(main.py, pyxis_daemon.py, scripts)"] -->|"requests HTTP"| PyClient["PyxisAPIClient<br/>(src/api_client.py)"]
    JSClient --> Flask["Flask REST API<br/>(src/api/app.py · create_app)"]
    PyClient --> Flask
    Flask --> BP["9 Blueprints<br/>(src/api/routes/*.py)"]
    BP --> Services["PyxisAPI / 9 Application Services<br/>(src/application/services/*.py)"]
```

### Componentes principales

| Archivo / Paquete | Responsabilidad |
|---|---|
| `PyxisNodes/api_server.py` | Lanzador CLI standalone del servidor Flask (`--host`, `--port`, `--debug`, `--no-web`). |
| `PyxisNodes/src/api/app.py` | App Factory `create_app()`, configuración de CORS (`flask-cors`), `/api/health`, manejadores globales de errores, servidor de archivos estáticos `web/` y wrapper multi-hilo `FlaskAPIServer` (`start_api_server`). |
| `PyxisNodes/src/api/helpers.py` | Helpers compartidos: `get_service()`, `get_json_body()`, `ok()`, `err()`. |
| `PyxisNodes/src/api/routes/` | 9 Blueprints de dominio: `session.py`, `config.py`, `docs.py`, `fonts.py`, `images.py`, `telemetry.py`, `graph.py`, `media.py`, `preview.py`. |
| `PyxisNodes/src/api_client.py` & `PyxisNodes/api_client.py` | Cliente HTTP en Python (`PyxisAPIClient` + `PyxisAPIError`) basado en `requests.Session`, con paridad 1:1 de los 72 métodos + `health()`. |
| `PyxisNodes/web/api_client.js` | Cliente HTTP en JavaScript (`window.PyxisApiClient`) basado en `fetch()`, con paridad 1:1 y evento de inicialización `pyxisapiready`. |

---

## 2. Configuración de URL Base (`PYXIS_API_URL`)

### Servidor Flask (`api_server.py` y `main.py`)
- **`PYXIS_API_URL`**: URL completa opcional (p. ej. `http://127.0.0.1:5000`).
- **`PYXIS_API_HOST`**: host de enlace (default: `127.0.0.1`).
- **`PYXIS_API_PORT`**: puerto TCP de enlace (default: `5000`; en modo embebido `main.py` recurre automáticamente a un puerto libre si el `5000` está ocupado).

### Cliente Python (`PyxisAPIClient`)
1. Argumento explícito `PyxisAPIClient(base_url="...")`.
2. Variable de entorno `PYXIS_API_URL`.
3. Valor por defecto: `http://127.0.0.1:5000`.

### Cliente JavaScript (`window.PyxisApiClient`)
Prioridad de resolución en `web/api_client.js`:
1. `window.PYXIS_API_URL`
2. `<meta name="pyxis-api-url" content="...">`
3. `localStorage.getItem("PYXIS_API_URL")`
4. `window.location.origin` (cuando el frontend se sirve directamente desde Flask por `http://` o `https://`)
5. Fallback: `http://127.0.0.1:5000`

---

## 3. Formato de Respuesta, Códigos HTTP y Manejo de Errores

### Respuesta Exitosa (HTTP `200 OK`)
Todos los endpoints de operación devuelven un sobre JSON uniforme:
```json
{
  "ok": true,
  "result": "<valor de retorno original del servicio>"
}
```
> **Nota:** `GET /api/health` devuelve un objeto plano de estado (`{"ok": true, "status": "ok", ...}`). Tanto `PyxisAPIClient` como `window.PyxisApiClient` desenvuelven automáticamente el campo `result` en las llamadas normales, preservando la firma y el valor de retorno esperados por los consumidores.

### Respuesta de Error (HTTP `400`, `404`, `405`, `500`)
```json
{
  "ok": false,
  "error": "Descripción legible del error"
}
```

| Código HTTP | Cuándo se devuelve |
|---|---|
| `200 OK` | Operación ejecutada correctamente. |
| `400 Bad Request` | JSON malformado, cuerpo faltante cuando es obligatorio, parámetro requerido ausente o `ValueError` de validación. |
| `404 Not Found` | Ruta `/api/...` inexistente o `FileNotFoundError`. |
| `405 Method Not Allowed` | Verbo HTTP no soportado en la ruta solicitada. |
| `500 Internal Server Error` | Excepción inesperada del servidor (se registra el traceback en stdout). |

### CORS
Habilitado globalmente vía `flask-cors` (`origins="*"`) para permitir consumo desde PyWebView, navegadores locales y herramientas externas.

---

## 4. Referencia Completa de Endpoints

### 4.1 Health & Static Web (`app.py`)

| Método | Ruta | Operación | Parámetros | Descripción |
|---|---|---|---|---|
| `GET` | `/api/health` | `health()` | — | Estado del servidor, versión (`version`, `full_version`), `pid` y `endpoints_count`. |
| `GET` | `/` | Static UI | — | Sirve `PyxisNodes/web/index.html` con headers `no-cache`. |
| `GET` | `/<path:filename>` | Static Asset | `filename` (path) | Sirve assets estáticos de `PyxisNodes/web/` (excluyendo `/api/*`). |

---

### 4.2 Session, Templates, Console Logs & System (`session_bp` — 22 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query / JSON Body) |
|---|---|---|---|
| `GET` | `/api/session/graph` | `get_session_graph()` | — |
| `POST` | `/api/session/save` | `save_session(payload)` | Body: `{"payload": <graph>}` (o el grafo directo) |
| `GET` | `/api/session/manifest` | `get_manifest()` | — |
| `GET` | `/api/session/version` | `get_version_info()` | — |
| `GET` | `/api/session/logs` | `get_console_logs()` | — |
| `DELETE` / `POST` | `/api/session/logs` / `/api/session/logs/clear` | `clear_console_logs()` | — |
| `POST` | `/api/session/logs/js-error` | `log_js_error(msg)` | Body: `{"msg": "<string>"}` *(requerido)* |
| `POST` | `/api/session/logs/js-info` | `log_js_info(msg)` | Body: `{"msg": "<string>"}` *(requerido)* |
| `POST` | `/api/session/logs/player-event` | `log_player_event(msg)` | Body: `{"msg": "<string>"}` *(requerido)* |
| `GET` | `/api/templates` | `list_templates()` | — |
| `GET` | `/api/templates/<template_id>` | `load_template(template_id)` | Path: `template_id` |
| `POST` | `/api/templates` | `save_template(name, comment, payload, template_id=None)` | Body: `{"name": "...", "comment": "", "payload": {...}, "template_id": null}` |
| `POST` | `/api/templates/save-as` | `save_template_as(payload, default_name=None)` | Body: `{"payload": {...}, "default_name": "..."}` |
| `DELETE` | `/api/templates/<template_id>` | `delete_template(template_id)` | Path: `template_id` |
| `POST` | `/api/templates/<template_id>/favorite` | `toggle_favorite(template_id)` | Path: `template_id` |
| `POST` | `/api/templates/<template_id>/export` | `export_template(template_id)` | Path: `template_id` |
| `POST` | `/api/templates/import` | `import_template()` | — |
| `POST` | `/api/system/bug-report` | `send_bug_report(payload)` | Body: `{"payload": {...}}` |
| `POST` | `/api/system/open-url` | `open_external_url(url)` | Body: `{"url": "https://..."}` *(requerido)* |
| `POST` | `/api/system/release-lock` | `release_lock()` | — |
| `POST` | `/api/system/complete-and-hide` | `complete_and_hide()` | — |
| `POST` | `/api/system/shutdown-daemon` | `shutdown_daemon()` | — |

---

### 4.3 Config, Custom Themes, Code Templates, Script Syntax & Cache (`config_bp` — 15 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query / JSON Body) |
|---|---|---|---|
| `GET` | `/api/config/user` | `get_user_config()` | — |
| `PUT` / `POST` | `/api/config/user` | `save_user_config(payload)` | Body: `{"payload": {...}}` |
| `GET` | `/api/config/themes` | `get_custom_themes()` | — |
| `POST` | `/api/config/themes` | `save_custom_theme(payload)` | Body: `{"payload": {...}}` |
| `PUT` | `/api/config/themes` | `save_custom_themes(payload)` | Body: `{"payload": {...}}` |
| `DELETE` | `/api/config/themes/<theme_id>` | `delete_custom_theme(theme_id)` | Path: `theme_id` |
| `POST` | `/api/config/themes/export` | `export_theme_dialog(payload)` | Body: `{"payload": {...}}` |
| `POST` | `/api/config/themes/import` | `import_theme_dialog()` | — |
| `GET` | `/api/config/code-templates` | `get_code_templates()` | — |
| `PUT` / `POST` | `/api/config/code-templates` | `save_code_templates(payload)` | Body: `{"payload": {...}}` |
| `GET` | `/api/config/bg-image` | `get_bg_image_data()` | — |
| `GET` | `/api/config/bg-media` | `get_bg_media_data()` | — |
| `POST` | `/api/config/validate-script` | `validate_script_syntax(script, language="Python")` | Body: `{"script": "...", "language": "Python"\|"Lua"}` |
| `POST` | `/api/config/cache/clean` | `clean_temp_cache(max_age_hours=72, force_all=False)` | Body: `{"max_age_hours": 72, "force_all": false}` |
| `POST` | `/api/config/cache/cleanup-temp` | `cleanup_temp_files(max_age_hours=72, force_all=False)` | Body: `{"max_age_hours": 72, "force_all": false}` |

---

### 4.4 Documentation (`docs_bp` — 4 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query) |
|---|---|---|---|
| `GET` | `/api/docs/toc` | `get_docs_toc(lang=None)` | `?lang=es\|en` |
| `GET` | `/api/docs/chapter` | `get_doc_chapter(filename, lang=None)` | `?filename=<archivo.md>&lang=es\|en` *(filename requerido)* |
| `GET` | `/api/docs/image` | `get_doc_image(name)` | `?name=<imagen.png>` *(requerido)* |
| `GET` | `/api/docs/node` | `get_node_doc(node_type, lang=None)` | `?node_type=<tipo>&lang=es\|en` *(node_type requerido)* |

---

### 4.5 Fonts (`fonts_bp` — 1 operación)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query) |
|---|---|---|---|
| `GET` | `/api/fonts/preview-map` | `get_preview_fonts_map(source="base")` | `?source=base\|aegisub` |

---

### 4.6 Images (`images_bp` — 5 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query / JSON Body) |
|---|---|---|---|
| `POST` | `/api/images/trace` | `trace_image_api(node_props)` | Body: `{"node_props": {...}}` |
| `POST` | `/api/images/sample-pixels` | `sample_pixels_api(node_props)` | Body: `{"node_props": {...}}` |
| `POST` | `/api/images/preview-animation` | `preview_animation_api(node_props)` | Body: `{"node_props": {...}}` |
| `GET` / `POST` | `/api/images/data-url` | `get_image_file_data_url(file_path)` | Query `?file_path=...` o Body `{"file_path": "..."}` *(requerido)* |
| `POST` | `/api/images/select-dialog` | `select_image_dialog()` | — |

---

### 4.7 ASS Rendering Telemetry (`telemetry_bp` — 4 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (JSON Body) |
|---|---|---|---|
| `POST` | `/api/telemetry/run` | `run_ass_telemetry(...)` | Body: `{"payload": null, "target_output_id": null, "source": "base", "force_regenerate": false, "clip_start_ms": null, "clip_end_ms": null}` |
| `GET` | `/api/telemetry/last` | `get_last_telemetry()` | — |
| `POST` | `/api/telemetry/cancel` | `cancel_ass_telemetry()` | — |
| `POST` / `DELETE` | `/api/telemetry/clear` / `/api/telemetry` | `clear_ass_telemetry()` | — |

---

### 4.8 Graph Engine (`graph_bp` — 4 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (JSON Body) |
|---|---|---|---|
| `POST` | `/api/graph/process` | `process_graph(payload)` | Body: `{"payload": <graph>}` |
| `POST` | `/api/graph/validate` | `validate_graph(payload)` | Body: `{"payload": <graph>}` |
| `POST` | `/api/graph/estimate` | `estimate_workload_api(graph_payload)` | Body: `{"graph_payload": <graph>}` |
| `POST` | `/api/graph/cancel` | `cancel_generation()` | — |

---

### 4.9 Media & FFmpeg (`media_bp` — 5 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (JSON Body) |
|---|---|---|---|
| `GET` | `/api/media/ffmpeg/status` | `check_ffmpeg_status()` | — |
| `POST` | `/api/media/ffmpeg/download` | `start_ffmpeg_download()` | — |
| `GET` | `/api/media/ffmpeg/download-progress` | `get_ffmpeg_download_progress()` | — |
| `POST` | `/api/media/select-bg-image` | `select_bg_image()` | — |
| `POST` | `/api/media/select-bg-media` | `select_bg_media(convert_video=True)` | Body: `{"convert_video": true}` |

---

### 4.10 Preview & Hardsub (`preview_bp` — 12 operaciones)

| Método | Ruta | Método `PyxisAPI` | Parámetros (Query / JSON Body) |
|---|---|---|---|
| `GET` / `POST` | `/api/preview/info` | `get_preview_info(source="base", target_output_id=None, payload=None)` | Query o Body: `source`, `target_output_id`, `payload` |
| `POST` | `/api/preview/source-bundle` | `get_preview_source_bundle(source="base", target_output_id=None, payload=None, last_fonts_hash=None)` | Body: `source`, `target_output_id`, `payload`, `last_fonts_hash` |
| `GET` / `POST` | `/api/preview/base-ass` | `get_initial_base_ass(source="base", target_output_id=None, payload=None)` | Query o Body: `source`, `target_output_id`, `payload` |
| `POST` | `/api/preview/ensure-base-ass` | `ensure_preview_base_ass()` | — |
| `POST` | `/api/preview/generate-ass` | `generate_preview_ass(payload, target_output_id=None, out_filename="preview_dummy.ass", preview_res_x=None, preview_res_y=None, source="base", for_hardsub=False)` | Body con los parámetros nombrados |
| `POST` | `/api/preview/cancel-ass` | `cancel_preview_ass()` | — |
| `GET` / `POST` | `/api/preview/video-url` | `get_preview_video_data_url(source="base", target_output_id=None, payload=None)` | Query o Body: `source`, `target_output_id`, `payload` |
| `GET` / `POST` | `/api/preview/audio-url` | `get_preview_audio_data_url(source="base", target_output_id=None, payload=None)` | Query o Body: `source`, `target_output_id`, `payload` |
| `POST` | `/api/preview/render-hardsub` | `render_preview_hardsub(payload, target_output_id=None, out_filename=None, source="base")` | Body: `payload`, `target_output_id`, `out_filename`, `source` |
| `POST` | `/api/preview/prewarm-aegisub` | `prewarm_aegisub_preview()` | — |
| `POST` | `/api/preview/cache/invalidate-aegisub` | `invalidate_aegisub_cache()` | — |
| `POST` | `/api/preview/cache/invalidate-base` | `invalidate_preview_base_cache()` | — |

---

## 5. Ejemplos Prácticos de Uso

### `curl`
```bash
# 1. Health check
curl -s http://127.0.0.1:5000/api/health

# 2. Validar sintaxis de un script Python
curl -s -X POST http://127.0.0.1:5000/api/config/validate-script \
  -H "Content-Type: application/json" \
  -d '{"script": "x = 1 + 2", "language": "Python"}'

# 3. Estimar carga de un grafo
curl -s -X POST http://127.0.0.1:5000/api/graph/estimate \
  -H "Content-Type: application/json" \
  -d '{"graph_payload": {"nodes": [], "links": []}}'

# 4. Consultar tabla de contenidos de documentación en español
curl -s "http://127.0.0.1:5000/api/docs/toc?lang=es"
```

### Python (`PyxisAPIClient`)
```python
import os
from api_client import PyxisAPIClient, PyxisAPIError

# Opcional: os.environ["PYXIS_API_URL"] = "http://127.0.0.1:5000"
client = PyxisAPIClient()

try:
    print("Health:", client.health())
    print("Version:", client.get_version_info())
    print("Config:", client.get_user_config())
    print("Syntax:", client.validate_script_syntax("y = x * 2", language="Python"))
    print("Estimate:", client.estimate_workload_api({"nodes": [], "links": []}))
except PyxisAPIError as exc:
    print(f"API Error ({exc.status_code}): {exc}")
finally:
    client.close()
```

### JavaScript (`window.PyxisApiClient`)
```javascript
// Asegurar que api_client.js esté cargado en index.html
const health = await window.PyxisApiClient.health();
const version = await window.PyxisApiClient.get_version_info();
const validation = await window.PyxisApiClient.validate_graph(graph.serialize());
const toc = await window.PyxisApiClient.get_docs_toc("es");
```

---

## 6. Guía de Ejecución y Tests

### Instalar dependencias
```powershell
cd C:\Users\hime\code\Pyxis-Effector\PyxisNodes
.\python\python.exe -m pip install -r requirements.txt
```

### Ejecutar el servidor Flask standalone (API + UI web en navegador)
```powershell
cd C:\Users\hime\code\Pyxis-Effector\PyxisNodes
.\python\python.exe api_server.py --host 127.0.0.1 --port 5000
```
- UI web disponible en `http://127.0.0.1:5000/`
- Health check en `http://127.0.0.1:5000/api/health`
- Usa `--no-web` si solo deseas exponer la API REST sin servir archivos estáticos.

### Ejecutar la aplicación de escritorio (PyWebView + Flask embebido)
```powershell
cd C:\Users\hime\code\Pyxis-Effector\PyxisNodes
.\python\python.exe main.py
```

### Ejecutar la suite completa de tests (`unittest`)
```powershell
$env:PYTHONPATH = "C:\Users\hime\code\Pyxis-Effector\PyxisNodes\src"

# Tests core + arquitectura limpia + API Flask E2E
.\python\python.exe -m unittest discover -s tests\core -v

# Tests de nodos
.\python\python.exe -m unittest discover -s tests\nodes -v
```
