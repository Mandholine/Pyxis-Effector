# API_CONTRACT_REGISTRY — Registro Canónico de Contratos Locales de Pyxis Effector

> **Ámbito:** Contratos internos entre el cliente de interfaz local (`PyxisNodes/ui/api_client.js`), el puente Aegisub (`Pyxis_engine.lua`), la capa de servicios (`PyxisNodes/src/services/`), la capa shell (`PyxisNodes/src/shell/`) y el servidor IPC/HTTP local (`PyxisNodes/src/api/ipc_server.py` / `PyxisNodes/src/api/contracts.py`).
> **Mapa de Arquitectura:** Consultar [`ARCHITECTURE.md`](./ARCHITECTURE.md) para el diagrama de capas Clean Architecture, la Regla de Dependencia y el mapa de directorios.
> **Estado:** Catálogo consolidado y verificado por suite automatizada contra `PyxisNodes/src/api/contracts.py`.

---

## 1. Convenciones Generales de Transporte y Autenticación

* **Transporte base:** HTTP REST local sobre `127.0.0.1` (prefijo `/api/v1/`) y canal de eventos push (WebSocket/SSE).
* **Cabecera de autenticación de cliente:** `X-Pyxis-Client-Auth` con el token de sesión generado desde `PyxisNodes/src/version.py` (`PYXIS_CLIENT_AUTH`).
* **Formato de intercambio:** `application/json; charset=utf-8` (salvo endpoints binarios/streaming de medios y archivos `.ass`/imágenes).
* **Política de contratos canónicos:** Cada operación expone un único contrato canónico sin aliases redundantes.

---

## 2. Catálogo de Endpoints REST (` /api/v1/...`)

### 2.1. Diagnóstico, Logs, Ciclo de Sesión y Sistema (`LoggingService` / `DiagnosticsService` / `TempStorageService`)

| Método | Ruta | Servicio / Método Origen | Entrada (Request) | Salida (Response JSON) | Shell / Auth |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/system/version` | `version.get_version_info()` (`PyxisAPI.get_version_info`) | Sin cuerpo | `{"version": str, "stage": str, "full_version": str, "client_auth": str, ...}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/system/cleanup-temp` | `TempStorageService.cleanup_temp_files(max_age_hours, force_all)` | `{"max_age_hours"?: int, "force_all"?: bool}` | `{"cleaned_files": int, "freed_bytes": int, "error"?: str}` (unifica `clean_temp_cache`) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/diagnostics/logs` | `LoggingService.get_console_logs()` (`PyxisAPI.get_console_logs`) | Sin cuerpo | `{"success": bool, "logs": list[str]}` (si falla: `{"success": false, "error": str, "logs": []}`) | `auth_required=true`, sin diálogo |
| `DELETE` | `/api/v1/diagnostics/logs` | `LoggingService.clear_console_logs()` (`PyxisAPI.clear_console_logs`) | Sin cuerpo | `{"success": bool}` (si falla: `{"success": false, "error": str}`) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/diagnostics/client-log` | `LoggingService.log_js_error(msg)` / `log_js_info(msg)` | `{"level": "error" \| "info", "message": str}` | `{"ok": true}` (equivale a `bool` `True` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/diagnostics/player-event` | `LoggingService.log_player_event(msg)` | `{"message": str}` | `{"ok": true}` (equivale a `bool` `True` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/diagnostics/bug-report` | `DiagnosticsService.send_bug_report(payload)` | `{"intent": str, "failure": str, "image_base64"?: str, "resolution"?: str, "devtools_logs"?: list, "include_diagnostics"?: bool}` | `{"success": bool, "cooldown"?: bool, "error"?: str}` (cooldown 15 s) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/shell/open-url` | `IOsShell.open_external_url(url)` | `{"url": str}` (esquema `https://`) | `{"ok": bool}` | `auth_required=true`, Shell OS |
| `POST` | `/api/v1/session/complete` | `SessionService.release_lock` + `IOsShell.hide_window` / `shutdown_daemon` | Sin cuerpo | `{"ok": bool}` | `auth_required=true`, Shell ventana |
| `POST` | `/api/v1/session/shutdown` | `PyxisDaemonServer.shutdown()` | Sin cuerpo | `{"status": "shutting_down"}` | `auth_required=true`, Shell/Daemon |

### 2.2. Configuración, Zoom, Temas, Medios de Fondo y Snippets

| Método | Ruta | Servicio / Método Origen | Entrada (Request) | Salida (Response JSON) | Shell / Auth |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/config` | `ConfigService.get_user_config()` | Sin cuerpo | Objeto de configuración completo (`theme`, `grid_mode`, `undo_steps`, `bg_image_mode`, `bg_image_opacity`, `has_bg_image`, `bg_media_type`, `is_default_bg`, `convert_video`, `daemon_mode`, `language`, `ui_zoom`, `active_template_id`, `active_template_name`, `telemetry_scales`, `telemetry_active_metrics`, `window_state`) | `auth_required=true`, sin diálogo |
| `PATCH` | `/api/v1/config` | `ConfigService.save_user_config(payload)` | Subconjunto parcial de claves de configuración (opcional `remove_bg_media: bool`) | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/config/zoom` | `ConfigService.get_ui_zoom()` | Sin cuerpo | `{"ui_zoom": float}` (`0.5`–`2.5`) | `auth_required=true`, sin diálogo |
| `PUT` | `/api/v1/config/zoom` | `ConfigService.set_ui_zoom(zoom)` | `{"zoom": float}` | `{"success": true, "ui_zoom": float}`; emite evento `ui.zoom` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/config/zoom/step` | `ConfigService.step_ui_zoom(delta)` | `{"delta": int}` (`>0` acercar, `<0` alejar, `0` restablecer `1.0`) | `{"success": true, "ui_zoom": float}`; emite evento `ui.zoom` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/config/bg-media/image` | `MediaBackgroundService.get_bg_image_data()` | Sin cuerpo | `str` (Data URL de imagen de fondo o póster fallback) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/config/bg-media` | `MediaBackgroundService.get_bg_media_data()` | Sin cuerpo | `{"has_bg": bool, "media_type": "video" \| "image" \| "none", "video_url": str, "poster_url": str, "data_url": str, "is_default": bool}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/config/bg-media` | `MediaBackgroundService.apply_bg_media_from_path(file_path, convert_video)` | `{"file_path": str, "convert_video": bool}` | `{"success": bool, "media_type": str, "video_url"?: str, "poster_url"?: str, "data_url"?: str, "has_bg"?: bool, "converted"?: bool, "filename"?: str, "cancelled"?: bool, "error"?: str}` | `auth_required=true`, `IDialogProvider.open_file` en Shell |
| `GET` | `/api/v1/themes` | `ThemeService.get_custom_themes()` | Sin cuerpo | `dict[theme_id, ThemePayload]` (todos con `isCustom: true`) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/themes` | `ThemeService.save_custom_theme(payload)` | `ThemePayload` con `id` obligatorio | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `DELETE` | `/api/v1/themes/{theme_id}` | `ThemeService.delete_custom_theme(theme_id)` | Parámetro de ruta `theme_id` | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/themes/export` | `ThemeService.export_theme_to_path(payload, save_path)` | `{"theme": ThemePayload, "save_path": str}` | `{"success": bool, "path"?: str, "theme_name"?: str, "cancelled"?: bool, "error"?: str}` | `auth_required=true`, `IDialogProvider.save_file` en Shell |
| `POST` | `/api/v1/themes/import` | `ThemeService.import_theme_from_path(open_path)` | `{"open_path": str}` | `{"success": bool, "theme"?: ThemePayload, "cancelled"?: bool, "error"?: str}` | `auth_required=true`, `IDialogProvider.open_file` en Shell |
| `GET` | `/api/v1/code-templates` | `CodeTemplateService.get_code_templates()` | Sin cuerpo | `dict[str, Any]` | `auth_required=true`, sin diálogo |
| `PUT` | `/api/v1/code-templates` | `CodeTemplateService.save_code_templates(payload)` | `dict[str, Any]` | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |

### 2.3. Plantillas, Documentación, Reportes y Herramientas

| Método | Ruta | Servicio / Método Origen | Entrada (Request) | Salida (Response JSON) | Shell / Auth |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/diagnostics/bug-report` | `DiagnosticsService.send_bug_report(payload)` | `{"intent": str, "failure": str, "image_base64"?: str, "resolution"?: str, "devtools_logs"?: list, "include_diagnostics"?: bool}` | `{"success": bool, "cooldown"?: bool, "error"?: str}` (cooldown 15 s) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/system/cleanup-temp` | `TempStorageService.cleanup_temp_files(max_age_hours, force_all)` | `{"max_age_hours"?: int, "force_all"?: bool}` | `{"cleaned_files": int, "freed_bytes": int, "error"?: str}` (unifica `clean_temp_cache`) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/tools/ffmpeg/status` | `MediaToolsService.check_ffmpeg_status()` | Sin cuerpo | `{"available": bool, ...}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/tools/ffmpeg/download` | `MediaToolsService.start_ffmpeg_download()` | Sin cuerpo | `{"success": bool, "error"?: str}` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/tools/ffmpeg/progress` | `MediaToolsService.get_ffmpeg_download_progress()` | Sin cuerpo | `{"status": str, "progress": int \| float, "error"?: str}` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/templates` | `TemplateService.list_templates()` | Sin cuerpo | `list[TemplateMetadata]` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/templates/{template_id}` | `TemplateService.load_template(template_id)` | Parámetro de ruta `template_id` | `{"metadata": dict, "graph": dict}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/templates` | `TemplateService.save_template(name, comment, payload, template_id)` | `{"name": str, "comment": str, "payload": dict, "template_id"?: str}` | `TemplateMetadata` | `auth_required=true`, sin diálogo |
| `DELETE` | `/api/v1/templates/{template_id}` | `TemplateService.delete_template(template_id)` | Parámetro de ruta `template_id` | `{"ok": true}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/templates/{template_id}/favorite` | `TemplateService.toggle_favorite(template_id)` | Parámetro de ruta `template_id` | `{"is_favorite": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/templates/export-file` | `TemplateService.save_template_payload_to_path(payload, save_path)` | `{"payload": dict, "save_path": str}` | `TemplateMetadata \| null` | `auth_required=true`, `IDialogProvider.save_file` en Shell |
| `GET` | `/api/v1/templates/{template_id}/export` | `TemplateService.export_template_to_path(template_id, save_path)` | `template_id` + query/body `save_path` | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, `IDialogProvider.save_file` en Shell |
| `POST` | `/api/v1/templates/import` | `TemplateService.import_template_from_path(load_path)` | `{"load_path": str}` | `TemplateMetadata \| null` | `auth_required=true`, `IDialogProvider.open_file` en Shell |
| `GET` | `/api/v1/docs/toc` | `DocsService.get_docs_toc(lang)` | Query `?lang=es\|en` | `{"success": bool, "toc": list[ChapterInfo], "error"?: str}` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/docs/chapter/{filename}` | `DocsService.get_doc_chapter(filename, lang)` | Ruta `filename` + query `?lang=es\|en` | `{"success": bool, "filename"?: str, "content"?: str, "error"?: str}` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/docs/node` | `DocsService.get_node_doc(node_type, lang)` | Query `?type=...&lang=es\|en` | `{"success": bool, "found": bool, "node_type"?: str, "chapter_file"?: str, "chapter_title"?: str, "section_title"?: str, "anchor"?: str, "content"?: str}` | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/docs/image/{name}` | `DocsService.get_doc_image(name)` | Parámetro de ruta `name` | `{"success": bool, "data_url"?: str, "error"?: str}` | `auth_required=true`, sin diálogo |

### 2.4. Sesión y Grafo

| Método | Ruta | Servicio / Método Origen | Entrada (Request) | Salida (Response JSON) | Shell / Auth |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/session/release-lock` | `SessionService.release_lock()` | Sin cuerpo | `{"ok": true}` (equivale a `None` en fachada actual) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/session/graph` | `SessionService.get_session_graph()` | Sin cuerpo | Cadena JSON serializada del grafo de sesión (`""` si no existe) | `auth_required=true`, sin diálogo |
| `PUT` | `/api/v1/session/graph` | `SessionService.save_session(payload)` | `GraphPayload` (`dict` o JSON string) | `{"ok": bool}` (equivale a `bool` en fachada actual) | `auth_required=true`, sin diálogo |
| `GET` | `/api/v1/nodes/manifest` | `GraphService.get_manifest()` | Sin cuerpo | JSON serializado `{"data_nodes": dict, "system_nodes": dict}` (`str` en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/graph/validate` | `GraphService.validate_graph(payload)` | `GraphPayload` (`dict` o JSON string) | `{"success": bool, "issues": list[dict], "has_critical": bool, "has_warning": bool, "total_issues": int, "error"?: str}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/graph/estimate` | `GraphService.estimate_workload(graph_payload)` | `GraphPayload` (`dict` o JSON string) | `{"estimated_lines": int, "input_lines": int, "base_units": int, "output_nodes_count": int, "complexity": str, "complexity_color": str, "is_heavy": bool, ...}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/graph/process` | `GraphService.process_graph(payload)` | `GraphPayload` (`dict` o JSON string) | `{"success": bool, "cancelled"?: bool, "lines_generated": int, "error"?: str}`; escribe `#PYXIS_USED_IDX` en `result_file` con `os.fsync`, libera lock y emite `generation.progress` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/graph/cancel` | `GraphService.cancel_generation()` | Sin cuerpo | `{"success": true, "cancelled": true}` | `auth_required=true`, sin diálogo |

### 2.5. Assets e Inspección de Scripts

| Método | Ruta | Servicio / Método Origen | Entrada (Request) | Salida (Response JSON) | Shell / Auth |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/graph/validate-script` | `ScriptValidationService.validate_script_syntax(script, language)` | `{"script": str, "language"?: "Python" \| "Lua"}` | `{"valid": bool, "line"?: int, "error": str \| null}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/assets/select-image` | `IDialogProvider.open_file` + `AssetPreviewService.get_image_file_data_url` | Sin cuerpo | `{"success": bool, "path"?: str, "data_url"?: str, "cancelled"?: bool}` | `auth_required=true`, `IDialogProvider.open_file` en Shell |
| `GET` | `/api/v1/assets/image-data` | `AssetPreviewService.get_image_file_data_url(file_path)` | Query `?path=<file_path>` | `{"data_url": str}` (equivale a `str` base64 data URL en fachada actual) | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/geometry/trace-image` | `AssetPreviewService.trace_image_api(node_props)` | `dict` de propiedades del nodo `Shape/IMG to Shape` | `{"shape": str, "width"?: int, "height"?: int, "points"?: int, "error"?: str}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/geometry/sample-pixels` | `AssetPreviewService.sample_pixels_api(node_props)` | `dict` de propiedades del nodo `Functions/IMG to pixels` | `{"pixels_points": list[[x,y,r,g,b,a]], "total_pixels": int, "total_frames": int, "frame_index": int, "img_width"?: int, "img_height"?: int, "step"?: int, "preview_step"?: int, "error"?: str}` | `auth_required=true`, sin diálogo |
| `POST` | `/api/v1/animation/preview` | `AssetPreviewService.preview_animation_api(node_props)` | `dict` de propiedades del nodo `Functions/Animation` (opcional `upstream_img_to_shape`) | `{"frames": list[str], "total_frames": int, "error"?: str}` | `auth_required=true`, sin diálogo |

### 2.6. Pipeline Multimedia y Fuentes

Servicios: [`PyxisNodes/src/services/media_pipeline_service.py`](./PyxisNodes/src/services/media_pipeline_service.py) (`MediaPipelineService`) y [`PyxisNodes/src/services/font_preview_service.py`](./PyxisNodes/src/services/font_preview_service.py) (`FontPreviewService`).

| Método | Ruta Canónica (`/api/v1/...`) | Handler Servicio | Entrada (Schema / Params) | Salida JSON | Efectos / Notas |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/preview/cache/invalidate-aegisub` | `MediaPipelineService.invalidate_aegisub_cache()` | `{}` | `{"invalidated": true}` | Limpia caché de proyecto Aegisub, mapas de fuentes `"aegisub"` y buffer de telemetría. |
| `POST` | `/api/v1/preview/prewarm` | `MediaPipelineService.prewarm_aegisub_preview()` | `{}` | `{"started": bool}` | Pre-parsea `temp_ass` y ejecuta FFprobe en hilo daemon tras validar `stat(st_mtime_ns, st_size)`. |
| `POST` | `/api/v1/preview/info` | `MediaPipelineService.get_preview_info(source, target_output_id, payload)` | `{"source"?: "base" \| "aegisub", "target_output_id"?: str \| int \| list, "payload"?: dict}` | `dict` (`res_x`, `res_y`, `aspect_ratio`, `fps`, `clip_start_sec`, `clip_end_sec`, `clip_duration_sec`, `styles`, `dialogues`, `media_meta`, ...) | Compila parámetros de proyecto, metadata FFprobe y rango efectivo de diálogos (`±2 s`). |
| `POST` | `/api/v1/preview/video-url` | `MediaPipelineService.get_preview_video_data_url(source, target_output_id, payload)` | `{"source"?: str, "target_output_id"?: Any, "payload"?: dict}` | `{"video_url": str}` | Resuelve URL HTTP `/media_file`, remuxeando audio incompatible a AAC MP4 o generando clip dummy fallback. |
| `POST` | `/api/v1/preview/audio-url` | `MediaPipelineService.get_preview_audio_data_url(source, target_output_id, payload)` | `{"source"?: str, "target_output_id"?: Any, "payload"?: dict}` | `{"audio_url": str}` | Resuelve URL HTTP `/media_file` de audio desacoplado o `""` si está unificado en vídeo. |
| `POST` | `/api/v1/preview/source-bundle` | `MediaPipelineService.get_preview_source_bundle(source, target_output_id, payload, last_fonts_hash)` | `{"source"?: str, "target_output_id"?: Any, "payload"?: dict, "last_fonts_hash"?: str \| null}` | `{"info": dict \| null, "video_url": str, "audio_url": str, "fonts_map": dict \| null, "fonts_hash": str \| null, "base_ass": str, "cancelled": bool}` | Resuelve atómicamente metadatos, URLs de streaming, fuentes (omitidas si `fonts_hash` coincide) y ASS inicial. |
| `GET` | `/api/v1/preview/fonts` | `FontPreviewService.get_preview_fonts_map(source)` | Query `?source=base\|aegisub` | `dict[str, {"http_url": str, "path": str, "mime": str}]` | Resuelve rutas de fuentes (Win32 GDI, Registro Windows, `font_resolver`) con caché por `source:hash`. |

### 2.7. Previsualización ASS y Telemetría

Servicios: [`PyxisNodes/src/services/preview_ass_service.py`](./PyxisNodes/src/services/preview_ass_service.py) (`PreviewAssService`) y [`PyxisNodes/src/services/telemetry_service.py`](./PyxisNodes/src/services/telemetry_service.py) (`TelemetryService`).

| Método | Ruta Canónica (`/api/v1/...`) | Handler Servicio | Entrada (Schema / Params) | Salida JSON | Efectos / Notas |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/preview/cache/invalidate-base` | `PreviewAssService.invalidate_preview_base_cache()` | `{}` | `{"invalidated": true}` | Limpia caché de `preview_base.ass`, mapas de fuentes `"base"` y buffer de telemetría. |
| `POST` | `/api/v1/preview/ensure-base` | `PreviewAssService.ensure_preview_base_ass()` | `{}` | `str \| null` | Inicializa o verifica la presencia de `preview_base.ass` en el directorio de datos de usuario. |
| `POST` | `/api/v1/preview/initial-ass` | `PreviewAssService.get_initial_base_ass(source, target_output_id, payload)` | `{"source"?: "base" \| "aegisub", "target_output_id"?: Any, "payload"?: dict}` | `{"content": str}` | Normaliza `PlayResX`/`PlayResY` del guion inicial activo para inicializar el reproductor. |
| `POST` | `/api/v1/preview/generate-ass` | `PreviewAssService.generate_preview_ass(payload, target_output_id, out_filename, preview_res_x, preview_res_y, source, for_hardsub)` | `{"payload": dict, "target_output_id"?: Any, "out_filename"?: str, "preview_res_x"?: int, "preview_res_y"?: int, "source"?: str, "for_hardsub"?: bool}` | `{"success": bool, "content"?: str, "clip_start_sec"?: float, "clip_end_sec"?: float, "clip_duration_sec"?: float, "clip_start_ms"?: int, "clip_end_ms"?: int, "cancelled"?: bool, "error"?: str}` | Ejecuta `GraphEngine` para preview, aplica desplazamiento temporal si `for_hardsub=true` y emite evento `preview.progress`. |
| `POST` | `/api/v1/preview/cancel` | `PreviewAssService.cancel_preview_ass()` | `{}` | `{"success": true, "cancelled": true}` | Aborta procesos FFmpeg activos, `GraphEngine` de preview y `abort_global_multiprocessing()`. |
| `POST` | `/api/v1/preview/hardsub` | `PreviewAssService.render_preview_hardsub_to_path(payload, save_path, target_output_id, out_filename, source, base_ass_path)` | `{"payload": dict, "save_path": str, "target_output_id"?: Any, "out_filename"?: str, "source"?: str, "base_ass_path"?: str}` | `{"success": bool, "saved_path"?: str, "data_url"?: str, "cancelled"?: bool, "error"?: str}` | Quema subtítulos ASS con FFmpeg sobre `save_path` (elegido previamente por `IDialogProvider.save_file`). |
| `POST` | `/api/v1/telemetry/run` | `TelemetryService.run_ass_telemetry(payload, target_output_id, source, force_regenerate, clip_start_ms, clip_end_ms)` | `{"payload"?: dict, "target_output_id"?: Any, "source"?: str, "force_regenerate"?: bool, "clip_start_ms"?: int, "clip_end_ms"?: int}` | `dict` (métricas por frame, memoria, picos de rasterización) o `{"success": false, "error": str}` | Ejecuta `GLOBAL_TELEMETRY_MANAGER.run_telemetry` sobre el ASS de preview activo o regenerado. |
| `GET` | `/api/v1/telemetry/last` | `TelemetryService.get_last_telemetry()` | `—` | `dict` o `{"success": false, "empty": true}` | Recupera el último resultado cacheado de telemetría. |
| `POST` | `/api/v1/telemetry/cancel` | `TelemetryService.cancel_ass_telemetry()` | `{}` | `{"success": bool, "error"?: str}` | Detiene los workers activos de `libass_profiler`. |
| `DELETE` | `/api/v1/telemetry/cache` | `TelemetryService.clear_ass_telemetry()` | `—` | `{"success": bool, "error"?: str}` | Purga caché de ASS de preview y resultado en memoria de `GLOBAL_TELEMETRY_MANAGER`. |

---

## 3. Contratos de Puertos Base y Shell (`IEventSink`, `IDialogProvider`, `IOsShell`)

Definidos en [`PyxisNodes/src/services/interfaces.py`](./PyxisNodes/src/services/interfaces.py):

### 3.1. `IDialogProvider` (Diálogos Nativos de Sistema)
| Operación | Firma Canónica | Retorno | Notas de Reconexión |
| :--- | :--- | :--- | :--- |
| `open_file` | `open_file(title="", file_types=None, initial_dir=None)` | `str \| None` | Retorna ruta absoluta seleccionada o `None` si el usuario cancela. Los servicios reciben la ruta resuelta sin invocar selectores UI. |
| `save_file` | `save_file(title="", default_filename="", file_types=None, initial_dir=None)` | `str \| None` | Retorna ruta destino o `None` si el usuario cancela. |

### 3.2. `IOsShell` (Acciones de Sistema y Ventana)
| Operación | Firma Canónica | Endpoint Futuro (si aplica) | Payload / Contrato |
| :--- | :--- | :--- | :--- |
| `open_external_url` | `open_external_url(url: str) -> bool` | `POST /api/v1/shell/open-url` | Entrada: `{"url": str}` (esquema validado `https://`). Salida: `{"ok": bool}`. |
| `hide_window` | `hide_window() -> None` | Interno de Shell | Oculta la ventana en modo daemon sin finalizar el proceso. |
| `close_window` | `close_window() -> None` | Interno de Shell | Cierra la ventana principal de la aplicación. |

### 3.3. `IEventSink` (Canal Push Backend -> Frontend)
* **Firma en Python:** `emit(event_name: str, payload: Any = None) -> None`
* **Implementación nula por defecto:** `NullEventSink` (para ejecución headless y pruebas unitarias).

| Evento Canónico | Productor | Payload JSON | Consumidor JS |
| :--- | :--- | :--- | :--- |
| `ui.zoom` | `ConfigService.set_ui_zoom` / `step_ui_zoom` | `{"zoom": float}` (`0.5`–`2.5`) | `window.__pyxis_apply_ui_zoom(zoom)` |
| `generation.progress` | `GraphService.process_graph` | `int` (`0..100`) o `{"percent": int, "phase"?: str, ...}` | `window.__pyxis_on_progress(data)` |
| `preview.loading` | `MediaPipelineService.report_audio_conversion_loading` | `{"is_loading": bool, "message_key": str}` | `window.__pyxis_set_preview_loading(is_loading, message_key)` |
| `preview.progress` | `MediaPipelineService.report_audio_conversion_progress` / `PreviewAssService.generate_preview_ass` | `{"percent": int, "speed"?: str}` o `int` | `window.__pyxis_on_preview_progress(data)` |
| `session.suspended` | `WindowManager` (`closing` en `daemon_mode=true`) | `null` | `window.PyxisNodePlayerManager.suspendForDaemon()` |
| `session.reopened` | `PyxisDaemonServer.reopen_session` / `PyWebViewEventSink` | `null` | `window.PyxisNodePlayerManager.resumeFromDaemon()` + `window.__pyxis_reload_subtitles()` |

### 3.4. Shell de Escritorio y Fachada
* **Puertos implementados en `PyxisNodes/src/shell/`:** `CompositeDialogProvider` / `PyWebViewDialogProvider` / `TkinterDialogProvider` (`dialog_provider.py`), `DesktopOsShell` (`os_shell.py`), `PyWebViewEventSink` (`event_sink.py`), `Win32ZoomGuard` y hooks Win32 (`win32_hooks.py`), y `WindowManager` (`window_manager.py`).
* **Fachada de compatibilidad:** `PyxisAPI` reside en [`PyxisNodes/src/api/facade.py`](./PyxisNodes/src/api/facade.py) preservando los 78 métodos públicos y delegando los 8 flujos con selector de archivo a `IDialogProvider` (`export_theme_dialog`, `import_theme_dialog`, `select_bg_media`, `select_image_dialog`, `save_template_as`, `export_template`, `import_template`, `_select_save_video_path`) y acciones de ventana/URL a `IOsShell`. [`PyxisNodes/src/main.py`](./PyxisNodes/src/main.py) actúa exclusivamente como bootstrapper mínimo.

### 3.5. Adaptador de Interfaz Local `PyxisApiClient`
* **Archivo:** [`PyxisNodes/ui/api_client.js`](./PyxisNodes/ui/api_client.js), cargado en [`PyxisNodes/ui/index.html`](./PyxisNodes/ui/index.html) inmediatamente después de `version.js` con query strings `?v=1.1.8` sincronizadas con `PyxisNodes/src/version.py`.
* **Ciclo de vida y bus de eventos:** `PyxisApiClient.ready(fn)`, `isAvailable()`, `hasMethod(name)`, `call(methodName, ...args)`, `on(eventName, handler)`, `off(eventName, handler)`, `emit(eventName, payload)`. Suscripciones reactivas soportadas: `generation.progress`, `preview.progress`, `preview.loading`, `ui.zoom`, `session.suspended`, `session.reopened`.
* **Módulos de dominio (12 espacios de nombres):** `system`, `config`, `session`, `graph`, `templates`, `themes`, `preview`, `telemetry`, `docs`, `assets`, `diagnostics`, `shell`.
* **Migración completa de consumidores UI:**
  * **Nodos y núcleo de lienzo:** `nodes/nodes_common.js`, `nodes/basics_nodes.js`, `nodes/shape_nodes.js`, `nodes/functions_nodes.js`, `canvas_controller.js`, `session_persistence.js`.
  * **Módulos de interfaz, preview, librerías y diagnóstico:** `preview_manager.js`, `template_library.js`, `theme_manager.js`, `code_editor.js`, `help_viewer.js`, `debug_console.js`, `bug_report.js`, `ui_modal_pickers.js`, `i18n.js` (0 referencias directas a `pywebview` fuera de `ui/api_client.js` y `ui/libs/`).

---

## 4. Endpoints del Daemon IPC (`src/api/ipc_server.py` `:28723`) y Puente Aegisub (`Pyxis_engine.lua`)

### 4.1. Rutas HTTP del Daemon Local (`127.0.0.1:28723`)

Todos los endpoints del daemon local validan obligatoriamente el token de cliente `PYXIS_CLIENT_AUTH` mediante la cabecera `X-Pyxis-Client-Auth` o el parámetro de consulta `?auth=<token>` (respondiendo `401 {"error": "unauthorized"}` ante ausencia o discrepancia). Los encabezados CORS solo reflejan orígenes locales (`http(s)://127.0.0.1`, `http(s)://localhost`, `http(s)://[::1]`) con `Vary: Origin`.

| Método | Ruta | Handler / Productor | Entrada / Auth | Salida / Efectos |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/status` | `PyxisDaemonHandler.do_GET` / `check_daemon_running()` | Cabecera `X-Pyxis-Client-Auth` (o `?auth=`) | `200 {"status": "ok", "version": str, "pid": int, "daemon_mode": bool}` |
| `GET` | `/media_file` | `PyxisDaemonHandler.do_GET` / `ArtPlayer` & `JASSUB` | Query `?path=<abs_path>&auth=<token>` + cabecera opcional `Range: bytes=start-end` | Stream binario (`200` o `206 Partial Content` con búfer de `65536` bytes); soporta vídeo/audio (`no-cache`) y fuentes (`max-age=3600`) |
| `GET` | `/bg_media/{filename}` | `PyxisDaemonHandler.do_GET` / lienzo de fondo | Ruta saneada bajo `<user_data_dir>/bg_media/` + `X-Pyxis-Client-Auth` (o `?auth=`) | Stream binario (`200` o `206 Partial Content`); rechaza path traversal (`404`) |
| `POST` | `/reopen` | `PyxisDaemonHandler.do_POST` -> `PyxisDaemonServer.reopen_session` | Cabecera `X-Pyxis-Client-Auth` + JSON `{temp_ass, result_file, lock_file, session_file, aegisub_version, aegisub_pid}` | Actualiza rutas/estado en `PyxisAPI`, invalida cachés Aegisub/base, restaura ventana, reaplica zoom y emite `session.reopened` vía `IEventSink`; responde `{"status": "reopened"}` |
| `POST` | `/shutdown` | `PyxisDaemonHandler.do_POST` -> `PyxisDaemonServer.shutdown` | Cabecera `X-Pyxis-Client-Auth` (o `?auth=`) | Responde `{"status": "shutting_down"}`, libera locks, cierra servidor HTTP y finaliza proceso |

### 4.2. Contrato CLI y Archivos de Puente (`Pyxis_engine.lua` $\leftrightarrow$ `main.py` / `SessionService`)

| Elemento | Contrato | Comportamiento Esperado |
| :--- | :--- | :--- |
| **Argumentos CLI** | `main.py <temp_ass> <result_file> <lock_file> <session_file> <aegisub_version> <aegisub_pid>` | `Pyxis_engine.lua` los envía tanto al arrancar proceso nuevo como en el JSON de `POST /reopen`. |
| **Control de Lock** | `<lock_file>` escrito por Lua (`"working"`) | `Pyxis_engine.lua` sondea cada 50 ms la existencia del lock (o `result_file_debug.log`). Python elimina el archivo al completar o cancelar en `SessionService.release_lock()`. |
| **Marcador de Lignes Usadas** | `#PYXIS_USED_IDX:<idx1>,<idx2>,...` en `result_file` | Escrito en cabecera por `GraphService.process_graph()` con `flush()` + `os.fsync()`. Lua comenta únicamente los diálogos fuente indexados. |
| **Continuidad de Sesión** | `<session_file>` (JSON serializado) | Lua guarda `last_Pyxis_session` antes de lanzar/reabrir; Python persiste el último estado validado atómicamente vía `atomic_write` y Lua lo recupera antes de borrar el temporal. |

---

## 5. Diagramas de Secuencia y Guía de Reconexión

### 5.1. Secuencia de Arranque / Reapertura con Daemon y Puente Aegisub

```mermaid
sequenceDiagram
    participant LUA as Pyxis_engine.lua (Aegisub)
    participant DAE as PyxisDaemonServer (:28723)
    participant SINK as IEventSink (EventSink)
    participant API as PyxisAPI / Services
    participant FE as PyxisApiClient (ui/)

    LUA->>LUA: Exporta temp_ass, crea lock_file y escribe session_file
    LUA->>DAE: POST /reopen (X-Pyxis-Client-Auth + payload JSON)
    alt Daemon activo y token válido
        DAE->>API: Actualiza temp_ass, result_file, lock_file, session_file e invalida cachés
        DAE->>DAE: Muestra ventana, restaura geometría y reaplica zoom
        DAE->>SINK: emit("session.reopened", null)
        SINK->>FE: Notifica resumeFromDaemon() y recarga de subtítulos
        DAE-->>LUA: 200 {"status": "reopened"}
    else Daemon inactivo
        LUA->>API: Lanza Python main.py argv[1..6]
        API->>FE: Carga ui/index.html -> PyxisApiClient.ready()
    end
```

### 5.2. Secuencia de Procesamiento de Grafo y Progreso Reactivo

```mermaid
sequenceDiagram
    participant FE as Canvas UI (canvas_controller.js)
    participant APIC as PyxisApiClient
    participant API as PyxisAPI / GraphService
    participant SINK as IEventSink
    participant LUA as Pyxis_engine.lua

    FE->>APIC: graph.process(serializedGraph)
    APIC->>API: process_graph(payload) -> POST /api/v1/graph/process
    loop Por unidad / capa procesada
        API->>SINK: emit("generation.progress", percent)
        SINK-->>APIC: __pyxis_on_progress(percent) / evento WS
    end
    API->>API: Escribe #PYXIS_USED_IDX + líneas ASS con os.fsync()
    API->>API: SessionService.release_lock()
    API-->>FE: {"success": true, "lines_generated": N}
    LUA-->>LUA: Detecta ausencia de lock_file, inyecta capas en subs y comenta orígenes
```

### 5.3. Secuencia de Operaciones con Diálogo Nativo (`IDialogProvider`)

```mermaid
sequenceDiagram
    participant FE as Interfaz Local UI (theme_manager / template_library / preview_manager)
    participant SH as Shell Desktop (IDialogProvider)
    participant SVC as Capa 2 Services

    FE->>SH: Solicitud RPC (ej. select_bg_media / export_theme_dialog / render_preview_hardsub)
    SH->>SH: Ejecuta IDialogProvider.open_file() o save_file()
    alt Usuario cancela selector
        SH-->>FE: {"success": false, "cancelled": true} (o null en plantillas)
    else Usuario selecciona ruta válida
        SH->>SVC: Invoca servicio puro con ruta resuelta (apply_bg_media_from_path / render_preview_hardsub_to_path)
        SVC-->>FE: Resultado JSON tipado (sin tocar tkinter ni diálogos desde Services)
    end
```

### 5.4. Guía Paso a Paso de Reconexión para la API Local Formal (`HTTP REST + WS`)

1. **Publicación de Rutas REST (`src/api/contracts.py`):**
   * Montar un router HTTP local en `127.0.0.1` usando `TRANSPORT_POLICY.api_prefix` (`/api/v1`).
   * Enlazar cada entrada de `REST_ENDPOINTS` directamente con el servicio inyectado correspondiente en Capa 2 (`ConfigService`, `SessionService`, `GraphService`, `MediaPipelineService`, `PreviewAssService`, `TelemetryService`, `TemplateService`, `ThemeService`, `MediaBackgroundService`, `CodeTemplateService`, `AssetPreviewService`, `ScriptValidationService`, `DocsService`, `DiagnosticsService`, `MediaToolsService`, `TempStorageService`, `LoggingService`).
2. **Validación de Autenticación y Origen Local:**
   * Aplicar un middleware único que verifique la cabecera `X-Pyxis-Client-Auth == PYXIS_CLIENT_AUTH` (o `?auth=` en descargas `<video>`/`<audio>`/`@font-face`), rechazando con `401` cualquier petición sin token.
   * Restringir las cabeceras CORS únicamente al origen loopback exacto (`127.0.0.1` / `localhost` / `::1`) conforme a `PyxisDaemonHandler._write_loopback_cors_headers`.
3. **Orquestación de Diálogos Nativos (`IDialogProvider`) y Shell (`IOsShell`):**
   * Mantener los 8 flujos marcados con `requires_shell_dialog=True` en `contracts.DIALOG_CONTRACTS` ejecutando `IDialogProvider` en el contenedor Shell antes de llamar al método puro de servicio, o recibiendo rutas explícitas desde el selector nativo del contenedor.
4. **Reconexión del Canal Push (`IEventSink`):**
   * Sustituir o complementar `PyWebViewEventSink` con un `WebSocketEventSink` que implemente exactamente `IEventSink.emit(event_name, payload)` enviando los 7 canales de `contracts.PUSH_EVENT_CONTRACTS` hacia el bus interno de frontend.
5. **Conmutación en un Único Archivo de Interfaz (`PyxisNodes/ui/api_client.js`):**
   * Reemplazar la función interna `call(methodName, ...args)` y `ready(fn)` en `ui/api_client.js` para apuntar a `fetch("http://127.0.0.1:<port>/api/v1/...", { headers: { "X-Pyxis-Client-Auth": token } })` y suscribirse al WebSocket de eventos reenviando cada mensaje a `PyxisApiClient.emit(eventName, payload)`. Ninguno de los 15 módulos consumidores en `ui/` requiere modificaciones adicionales.

### 5.5. Arquitectura Modular del Motor de Grafo (Capa 1: `PyxisNodes/src/domain/engine/`)

Los contratos de grafo expuestos por `GraphService` (`POST /api/v1/graph/process`, `POST /api/v1/graph/validate`, `POST /api/v1/graph/estimate`) delegan la evaluación DAG en `GraphEngine` (`PyxisNodes/src/domain/node_engine.py`), organizado en Capa 1 como Pure Python (sin imports de `webview` ni `tkinter`) mediante el paquete `PyxisNodes/src/domain/engine/`:

| Módulo | Responsabilidad en Capa 1 | Contratos Relacionados |
| :--- | :--- | :--- |
| `src/domain/engine/registry.py` | `NodeHandlerRegistry` con despacho $O(1)$ estricto por clave canónica `<Category>/<Node Name>` (sin aliases heredados ni fallbacks de nombre corto/sufijo) y `collect_node_kwargs()` para recolección uniforme de entradas/propiedades. | `GET /api/v1/nodes/manifest`, `POST /api/v1/graph/process` |
| `src/domain/engine/ass_tags.py` | Utilidades puras de filtrado de diálogos ASS (`normalize_apply_to`, `is_vetoed_dialogue_item`, `resolve_target_dialogue_indices`), mezcla de tags (`merge_ass_tags`) y formateo de items. | `POST /api/v1/preview/info`, `POST /api/v1/preview/ass`, `POST /api/v1/graph/process` |
| `src/domain/engine/context.py` | Contexto reactivo (`FxContext`, `AttrDict`, `ShapePresetsNamespace`), resolución de variables (`_eval_sys_var`), evaluación numérica AST con caché (`_eval_num_expr`) y protección de variables reservadas en `Define Vars`. | `POST /api/v1/graph/process`, `POST /api/v1/graph/validate` |
| `src/domain/engine/handlers/*.py` | Manejadores desacoplados por categoría canónica (`basics_handlers.py`, `shape_handlers.py`, `time_audio_handlers.py`, `function_handlers.py`, `variable_loop_handlers.py`, `system_handlers.py`) + fallback `evaluate_registered_custom_node` para `NODE_REGISTRY`. | `POST /api/v1/graph/process` |
