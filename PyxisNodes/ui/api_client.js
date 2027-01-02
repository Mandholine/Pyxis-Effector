/*
 * Pyxis Effector - Unified Frontend HTTP REST + SSE API Client & Event Bus Adapter
 * Centralizes all backend /api/v1 HTTP invocations and SSE push-event subscriptions.
 */

(function (globalScope) {
    "use strict";

    var _eventListeners = Object.create(null);
    var _sseSource = null;
    var _sseStarted = false;

    var _PUSH_EVENT_NAMES = [
        "ui.zoom",
        "generation.progress",
        "preview.loading",
        "preview.progress",
        "session.suspended",
        "session.reopened"
    ];

    function _resolveBaseUrl() {
        if (typeof globalScope.PYXIS_API_URL === "string" && globalScope.PYXIS_API_URL.trim()) {
            return globalScope.PYXIS_API_URL.trim().replace(/\/+$/, "");
        }
        try {
            if (typeof document !== "undefined") {
                var meta = document.querySelector('meta[name="pyxis-api-url"]');
                if (meta && meta.content && meta.content.trim()) {
                    return meta.content.trim().replace(/\/+$/, "");
                }
            }
        } catch (_e) {}
        try {
            var stored = globalScope.localStorage && globalScope.localStorage.getItem("PYXIS_API_URL");
            if (stored && stored.trim()) {
                return stored.trim().replace(/\/+$/, "");
            }
        } catch (_e) {}
        if (globalScope.location && /^https?:$/i.test(globalScope.location.protocol)) {
            return globalScope.location.origin.replace(/\/+$/, "");
        }
        return "http://127.0.0.1:5000";
    }

    function _resolveAuthToken() {
        if (typeof globalScope.PYXIS_CLIENT_AUTH === "string" && globalScope.PYXIS_CLIENT_AUTH.trim()) {
            return globalScope.PYXIS_CLIENT_AUTH.trim();
        }
        var stageShort = (typeof globalScope.PYXIS_STAGE_SHORT === "string" && globalScope.PYXIS_STAGE_SHORT)
            ? globalScope.PYXIS_STAGE_SHORT
            : "beta";
        var ver = (typeof globalScope.PYXIS_VERSION === "string" && globalScope.PYXIS_VERSION)
            ? globalScope.PYXIS_VERSION
            : "1.1.8";
        return "pyxis-" + stageShort + "-" + ver + "-client";
    }

    function _enc(val) {
        return encodeURIComponent(String(val === undefined || val === null ? "" : val));
    }

    function _buildUrl(path, query) {
        var base = _resolveBaseUrl();
        var url = new URL(path, base + "/");
        if (query && typeof query === "object") {
            Object.keys(query).forEach(function (key) {
                var val = query[key];
                if (val !== undefined && val !== null) {
                    url.searchParams.set(key, String(val));
                }
            });
        }
        return url.toString();
    }

    function _httpRequest(method, path, options) {
        var opts = options || {};
        var url = _buildUrl(path, opts.query);
        var headers = {
            Accept: "application/json",
            "X-Pyxis-Client-Auth": _resolveAuthToken()
        };
        var fetchOpts = {
            method: method,
            headers: headers
        };
        if (opts.body !== undefined) {
            headers["Content-Type"] = "application/json";
            fetchOpts.body = JSON.stringify(opts.body);
        }

        return fetch(url, fetchOpts).then(function (resp) {
            return resp.text().then(function (text) {
                var data = null;
                if (text) {
                    try {
                        data = JSON.parse(text);
                    } catch (_e) {
                        data = text;
                    }
                }
                if (!resp.ok) {
                    var msg = (data && typeof data === "object" && data.error)
                        ? data.error
                        : ("HTTP " + resp.status + " " + resp.statusText);
                    var err = new Error(msg);
                    err.status = resp.status;
                    err.payload = data;
                    throw err;
                }
                if (typeof opts.unwrap === "function") {
                    return opts.unwrap(data);
                }
                return data;
            });
        });
    }

    function _unwrapBoolOk(data) {
        if (data && typeof data === "object" && "ok" in data) {
            return Boolean(data.ok);
        }
        return Boolean(data);
    }

    var _HTTP_DISPATCH = {
        // System, Diagnostics, Shell & Session
        get_version_info: function () { return _httpRequest("GET", "/api/v1/system/version"); },
        cleanup_temp_files: function (maxAgeHours, forceAll) {
            return _httpRequest("POST", "/api/v1/system/cleanup-temp", {
                body: { max_age_hours: maxAgeHours === undefined ? 72 : maxAgeHours, force_all: Boolean(forceAll) }
            });
        },
        clean_temp_cache: function (maxAgeHours, forceAll) {
            return _httpRequest("POST", "/api/v1/system/cleanup-temp", {
                body: { max_age_hours: maxAgeHours === undefined ? 72 : maxAgeHours, force_all: Boolean(forceAll) }
            });
        },
        check_update: function () { return _httpRequest("GET", "/api/v1/update/check"); },
        download_update: function () { return _httpRequest("POST", "/api/v1/update/download"); },
        get_update_status: function () { return _httpRequest("GET", "/api/v1/update/status"); },
        install_update: function () { return _httpRequest("POST", "/api/v1/update/install"); },
        get_console_logs: function () { return _httpRequest("GET", "/api/v1/diagnostics/logs"); },
        clear_console_logs: function () { return _httpRequest("DELETE", "/api/v1/diagnostics/logs"); },
        log_js_error: function (msg) {
            return _httpRequest("POST", "/api/v1/diagnostics/client-log", {
                body: { level: "error", message: msg },
                unwrap: _unwrapBoolOk
            });
        },
        log_js_info: function (msg) {
            return _httpRequest("POST", "/api/v1/diagnostics/client-log", {
                body: { level: "info", message: msg },
                unwrap: _unwrapBoolOk
            });
        },
        log_player_event: function (msg) {
            return _httpRequest("POST", "/api/v1/diagnostics/player-event", {
                body: { message: msg },
                unwrap: _unwrapBoolOk
            });
        },
        send_bug_report: function (payload) {
            return _httpRequest("POST", "/api/v1/diagnostics/bug-report", { body: payload || {} });
        },
        open_external_url: function (url) {
            return _httpRequest("POST", "/api/v1/shell/open-url", {
                body: { url: url },
                unwrap: _unwrapBoolOk
            });
        },
        release_lock: function () {
            return _httpRequest("POST", "/api/v1/session/release-lock", { unwrap: function () { return null; } });
        },
        complete_and_hide: function () {
            return _httpRequest("POST", "/api/v1/session/complete", { unwrap: _unwrapBoolOk });
        },
        shutdown_daemon: function () {
            return _httpRequest("POST", "/api/v1/session/shutdown");
        },
        get_session_graph: function () {
            return _httpRequest("GET", "/api/v1/session/graph");
        },
        save_session: function (payload) {
            return _httpRequest("PUT", "/api/v1/session/graph", { body: payload, unwrap: _unwrapBoolOk });
        },

        // Config, Zoom, Background Media, Themes & Code Templates
        get_user_config: function () { return _httpRequest("GET", "/api/v1/config"); },
        save_user_config: function (payload) {
            return _httpRequest("PATCH", "/api/v1/config", { body: payload || {}, unwrap: _unwrapBoolOk });
        },
        get_ui_zoom: function () {
            return _httpRequest("GET", "/api/v1/config/zoom", {
                unwrap: function (d) { return (d && typeof d === "object" && "ui_zoom" in d) ? d.ui_zoom : d; }
            });
        },
        set_ui_zoom: function (zoom) {
            return _httpRequest("PUT", "/api/v1/config/zoom", { body: { zoom: zoom } });
        },
        step_ui_zoom: function (delta) {
            return _httpRequest("POST", "/api/v1/config/zoom/step", { body: { delta: delta } });
        },
        get_bg_image_data: function () { return _httpRequest("GET", "/api/v1/config/bg-media/image"); },
        get_bg_media_data: function () { return _httpRequest("GET", "/api/v1/config/bg-media"); },
        select_bg_media: function (convertVideo) {
            return _httpRequest("POST", "/api/v1/config/bg-media", {
                body: { convert_video: convertVideo === undefined ? true : Boolean(convertVideo) }
            });
        },
        select_bg_image: function () {
            return _httpRequest("POST", "/api/v1/config/bg-media", { body: { convert_video: true } });
        },
        get_custom_themes: function () { return _httpRequest("GET", "/api/v1/themes"); },
        save_custom_themes: function (payload) {
            return _httpRequest("PUT", "/api/v1/themes", { body: payload || {}, unwrap: _unwrapBoolOk });
        },
        save_custom_theme: function (payload) {
            return _httpRequest("POST", "/api/v1/themes", { body: payload || {}, unwrap: _unwrapBoolOk });
        },
        delete_custom_theme: function (themeId) {
            return _httpRequest("DELETE", "/api/v1/themes/" + _enc(themeId), { unwrap: _unwrapBoolOk });
        },
        export_theme_dialog: function (payload) {
            return _httpRequest("POST", "/api/v1/themes/export", { body: { theme: payload } });
        },
        import_theme_dialog: function () {
            return _httpRequest("POST", "/api/v1/themes/import", { body: {} });
        },
        get_code_templates: function () { return _httpRequest("GET", "/api/v1/code-templates"); },
        save_code_templates: function (payload) {
            return _httpRequest("PUT", "/api/v1/code-templates", { body: payload || {}, unwrap: _unwrapBoolOk });
        },

        // Templates & Docs
        list_templates: function () { return _httpRequest("GET", "/api/v1/templates"); },
        load_template: function (templateId) { return _httpRequest("GET", "/api/v1/templates/" + _enc(templateId)); },
        save_template: function (name, comment, payload, templateId) {
            return _httpRequest("POST", "/api/v1/templates", {
                body: {
                    name: name,
                    comment: comment === undefined ? "" : comment,
                    payload: payload,
                    template_id: templateId === undefined ? null : templateId
                }
            });
        },
        save_template_as: function (payload, defaultName) {
            return _httpRequest("POST", "/api/v1/templates/export-file", {
                body: { payload: payload, default_name: defaultName === undefined ? null : defaultName }
            });
        },
        delete_template: function (templateId) {
            return _httpRequest("DELETE", "/api/v1/templates/" + _enc(templateId), { unwrap: _unwrapBoolOk });
        },
        toggle_favorite: function (templateId) {
            return _httpRequest("POST", "/api/v1/templates/" + _enc(templateId) + "/favorite", {
                unwrap: function (d) { return (d && typeof d === "object" && "is_favorite" in d) ? Boolean(d.is_favorite) : Boolean(d); }
            });
        },
        export_template: function (templateId) {
            return _httpRequest("GET", "/api/v1/templates/" + _enc(templateId) + "/export", { unwrap: _unwrapBoolOk });
        },
        import_template: function () {
            return _httpRequest("POST", "/api/v1/templates/import", { body: {} });
        },
        get_docs_toc: function (lang) { return _httpRequest("GET", "/api/v1/docs/toc", { query: { lang: lang } }); },
        get_doc_chapter: function (filename, lang) {
            return _httpRequest("GET", "/api/v1/docs/chapter/" + _enc(filename), { query: { lang: lang } });
        },
        get_node_doc: function (nodeType, lang) {
            return _httpRequest("GET", "/api/v1/docs/node", { query: { type: nodeType, lang: lang } });
        },
        get_doc_image: function (name) {
            return _httpRequest("GET", "/api/v1/docs/image/" + _enc(name));
        },

        // Graph & Assets
        get_manifest: function () { return _httpRequest("GET", "/api/v1/nodes/manifest"); },
        validate_graph: function (payload) { return _httpRequest("POST", "/api/v1/graph/validate", { body: payload }); },
        validate_script_syntax: function (script, language) {
            return _httpRequest("POST", "/api/v1/graph/validate-script", {
                body: { script: script, language: language || "Python" }
            });
        },
        estimate_workload_api: function (payload) { return _httpRequest("POST", "/api/v1/graph/estimate", { body: payload }); },
        process_graph: function (payload) { return _httpRequest("POST", "/api/v1/graph/process", { body: payload }); },
        cancel_generation: function () { return _httpRequest("POST", "/api/v1/graph/cancel", { body: {} }); },
        select_image_dialog: function () { return _httpRequest("POST", "/api/v1/assets/select-image", { body: {} }); },
        get_image_file_data_url: function (filePath) {
            return _httpRequest("GET", "/api/v1/assets/image-data", {
                query: { path: filePath },
                unwrap: function (d) { return (d && typeof d === "object" && "data_url" in d) ? d.data_url : d; }
            });
        },
        trace_image_api: function (nodeProps) { return _httpRequest("POST", "/api/v1/geometry/trace-image", { body: nodeProps || {} }); },
        sample_pixels_api: function (nodeProps) { return _httpRequest("POST", "/api/v1/geometry/sample-pixels", { body: nodeProps || {} }); },
        preview_animation_api: function (nodeProps) { return _httpRequest("POST", "/api/v1/animation/preview", { body: nodeProps || {} }); },

        // Media Tools, Preview & Telemetry
        check_ffmpeg_status: function () { return _httpRequest("GET", "/api/v1/tools/ffmpeg/status"); },
        start_ffmpeg_download: function () { return _httpRequest("POST", "/api/v1/tools/ffmpeg/download", { body: {} }); },
        get_ffmpeg_download_progress: function () { return _httpRequest("GET", "/api/v1/tools/ffmpeg/progress"); },
        invalidate_aegisub_cache: function () { return _httpRequest("POST", "/api/v1/preview/cache/invalidate-aegisub", { body: {} }); },
        prewarm_aegisub_preview: function () { return _httpRequest("POST", "/api/v1/preview/prewarm", { body: {} }); },
        invalidate_preview_base_cache: function () { return _httpRequest("POST", "/api/v1/preview/cache/invalidate-base", { body: {} }); },
        ensure_preview_base_ass: function () { return _httpRequest("POST", "/api/v1/preview/ensure-base", { body: {} }); },
        get_preview_info: function (source, targetOutputId, payload) {
            return _httpRequest("POST", "/api/v1/preview/info", {
                body: { source: source || "base", target_output_id: targetOutputId === undefined ? null : targetOutputId, payload: payload === undefined ? null : payload }
            });
        },
        get_preview_video_data_url: function (source, targetOutputId, payload) {
            return _httpRequest("POST", "/api/v1/preview/video-url", {
                body: { source: source || "base", target_output_id: targetOutputId === undefined ? null : targetOutputId, payload: payload === undefined ? null : payload },
                unwrap: function (d) { return (d && typeof d === "object" && "video_url" in d) ? d.video_url : d; }
            });
        },
        get_preview_audio_data_url: function (source, targetOutputId, payload) {
            return _httpRequest("POST", "/api/v1/preview/audio-url", {
                body: { source: source || "base", target_output_id: targetOutputId === undefined ? null : targetOutputId, payload: payload === undefined ? null : payload },
                unwrap: function (d) { return (d && typeof d === "object" && "audio_url" in d) ? d.audio_url : d; }
            });
        },
        get_preview_source_bundle: function (source, targetOutputId, payload, lastFontsHash) {
            return _httpRequest("POST", "/api/v1/preview/source-bundle", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                    last_fonts_hash: lastFontsHash === undefined ? null : lastFontsHash
                }
            });
        },
        get_preview_fonts_map: function (source) {
            return _httpRequest("GET", "/api/v1/preview/fonts", { query: { source: source || "base" } });
        },
        get_initial_base_ass: function (source, targetOutputId, payload) {
            return _httpRequest("POST", "/api/v1/preview/initial-ass", {
                body: { source: source || "base", target_output_id: targetOutputId === undefined ? null : targetOutputId, payload: payload === undefined ? null : payload },
                unwrap: function (d) { return (d && typeof d === "object" && "content" in d) ? d.content : d; }
            });
        },
        generate_preview_ass: function (payload, targetOutputId, outFilename, previewResX, previewResY, source, forHardsub) {
            return _httpRequest("POST", "/api/v1/preview/generate-ass", {
                body: {
                    payload: payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    out_filename: outFilename || "preview_dummy.ass",
                    preview_res_x: previewResX === undefined ? null : previewResX,
                    preview_res_y: previewResY === undefined ? null : previewResY,
                    source: source || "base",
                    for_hardsub: Boolean(forHardsub)
                }
            });
        },
        cancel_preview_ass: function () { return _httpRequest("POST", "/api/v1/preview/cancel", { body: {} }); },
        render_preview_hardsub: function (payload, targetOutputId, outFilename, source) {
            return _httpRequest("POST", "/api/v1/preview/hardsub", {
                body: {
                    payload: payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    out_filename: outFilename === undefined ? null : outFilename,
                    source: source || "base"
                }
            });
        },
        run_ass_telemetry: function (payload, targetOutputId, source, forceRegenerate, clipStartMs, clipEndMs) {
            return _httpRequest("POST", "/api/v1/telemetry/run", {
                body: {
                    payload: payload === undefined ? null : payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    source: source || "base",
                    force_regenerate: Boolean(forceRegenerate),
                    clip_start_ms: clipStartMs === undefined ? null : clipStartMs,
                    clip_end_ms: clipEndMs === undefined ? null : clipEndMs
                }
            });
        },
        get_last_telemetry: function () { return _httpRequest("GET", "/api/v1/telemetry/last"); },
        cancel_ass_telemetry: function () { return _httpRequest("POST", "/api/v1/telemetry/cancel", { body: {} }); },
        clear_ass_telemetry: function () { return _httpRequest("DELETE", "/api/v1/telemetry/cache"); }
    };

    function _connectEventStream() {
        if (_sseStarted || typeof globalScope.EventSource !== "function") return;
        _sseStarted = true;
        try {
            var sseUrl = _buildUrl("/api/v1/events", { auth: _resolveAuthToken() });
            _sseSource = new globalScope.EventSource(sseUrl);
            _PUSH_EVENT_NAMES.forEach(function (evName) {
                _sseSource.addEventListener(evName, function (ev) {
                    var parsed = null;
                    if (ev && ev.data) {
                        try {
                            parsed = JSON.parse(ev.data);
                        } catch (_e) {
                            parsed = ev.data;
                        }
                    }
                    emit(evName, parsed);
                });
            });
        } catch (err) {
            console.warn("[PyxisApiClient] SSE push stream unavailable:", err);
        }
    }

    function isAvailable() {
        return typeof fetch === "function";
    }

    function hasMethod(methodName) {
        return typeof _HTTP_DISPATCH[methodName] === "function";
    }

    function call(methodName) {
        var handler = _HTTP_DISPATCH[methodName];
        if (typeof handler !== "function") {
            return Promise.reject(new Error("PyxisApiClient: backend method unavailable: " + String(methodName)));
        }
        var args = Array.prototype.slice.call(arguments, 1);
        try {
            return Promise.resolve(handler.apply(null, args));
        } catch (err) {
            return Promise.reject(err);
        }
    }

    function ready(fn) {
        if (typeof fn !== "function") return;
        _connectEventStream();
        if (typeof document !== "undefined" && document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", function () { fn(); }, { once: true });
        } else {
            setTimeout(fn, 0);
        }
    }

    function on(eventName, handler) {
        if (!eventName || typeof handler !== "function") return function () {};
        if (!_eventListeners[eventName]) {
            _eventListeners[eventName] = [];
        }
        if (_eventListeners[eventName].indexOf(handler) === -1) {
            _eventListeners[eventName].push(handler);
        }
        return function unsubscribe() {
            off(eventName, handler);
        };
    }

    function off(eventName, handler) {
        var list = _eventListeners[eventName];
        if (!list) return;
        var idx = list.indexOf(handler);
        if (idx !== -1) {
            list.splice(idx, 1);
        }
    }

    function emit(eventName, payload) {
        var list = _eventListeners[eventName];
        if (list && list.length > 0) {
            list.slice().forEach(function (fn) {
                try {
                    fn(payload);
                } catch (err) {
                    console.error("[PyxisApiClient] Event handler error for " + eventName, err);
                }
            });
        }
        if (eventName === "generation.progress" && typeof globalScope.__pyxis_on_progress === "function") {
            globalScope.__pyxis_on_progress(payload);
        } else if (eventName === "preview.progress" && typeof globalScope.__pyxis_on_preview_progress === "function") {
            globalScope.__pyxis_on_preview_progress(payload);
        } else if (eventName === "preview.loading" && typeof globalScope.__pyxis_set_preview_loading === "function") {
            var data = payload || {};
            globalScope.__pyxis_set_preview_loading(Boolean(data.is_loading), data.message_key || "preview.converting_audio");
        } else if (eventName === "ui.zoom" && typeof globalScope.__pyxis_apply_ui_zoom === "function") {
            var zoomVal = (payload && typeof payload === "object") ? payload.zoom : payload;
            globalScope.__pyxis_apply_ui_zoom(zoomVal);
        } else if (eventName === "session.suspended" && globalScope.PyxisNodePlayerManager && typeof globalScope.PyxisNodePlayerManager.suspendForDaemon === "function") {
            globalScope.PyxisNodePlayerManager.suspendForDaemon();
        } else if (eventName === "session.reopened") {
            if (globalScope.PyxisNodePlayerManager && typeof globalScope.PyxisNodePlayerManager.resumeFromDaemon === "function") {
                globalScope.PyxisNodePlayerManager.resumeFromDaemon();
            }
            if (typeof globalScope.__pyxis_reload_subtitles === "function") {
                globalScope.__pyxis_reload_subtitles();
            }
        }
    }

    var system = {
        getVersionInfo: function () { return call("get_version_info"); },
        cleanupTempFiles: function (maxAgeHours, forceAll) { return call("cleanup_temp_files", maxAgeHours, forceAll); },
        cleanTempCache: function (maxAgeHours, forceAll) { return call("clean_temp_cache", maxAgeHours, forceAll); }
    };

    var config = {
        getUserConfig: function () { return call("get_user_config"); },
        saveUserConfig: function (payload) { return call("save_user_config", payload); },
        getUiZoom: function () { return call("get_ui_zoom"); },
        setUiZoom: function (zoom) { return call("set_ui_zoom", zoom); },
        stepUiZoom: function (delta) { return call("step_ui_zoom", delta); },
        getBgImageData: function () { return call("get_bg_image_data"); },
        getBgMediaData: function () { return call("get_bg_media_data"); },
        selectBgMedia: function (convertVideo) { return call("select_bg_media", convertVideo); },
        selectBgImage: function () { return call("select_bg_image"); }
    };

    var session = {
        getGraph: function () { return call("get_session_graph"); },
        save: function (payload) { return call("save_session", payload); },
        completeAndHide: function () { return call("complete_and_hide"); },
        releaseLock: function () { return call("release_lock"); },
        shutdownDaemon: function () { return call("shutdown_daemon"); }
    };

    var update = {
        check: function () { return call("check_update"); },
        download: function () { return call("download_update"); },
        status: function () { return call("get_update_status"); },
        install: function () { return call("install_update"); }
    };

    var graph = {
        getManifest: function () { return call("get_manifest"); },
        validate: function (payload) { return call("validate_graph", payload); },
        validateScriptSyntax: function (script, language) { return call("validate_script_syntax", script, language); },
        estimateWorkload: function (payload) { return call("estimate_workload_api", payload); },
        process: function (payload) { return call("process_graph", payload); },
        cancelGeneration: function () { return call("cancel_generation"); }
    };

    var templates = {
        list: function () { return call("list_templates"); },
        load: function (templateId) { return call("load_template", templateId); },
        save: function (name, comment, payload, templateId) { return call("save_template", name, comment, payload, templateId); },
        saveAs: function (payload, defaultName) { return call("save_template_as", payload, defaultName); },
        delete: function (templateId) { return call("delete_template", templateId); },
        toggleFavorite: function (templateId) { return call("toggle_favorite", templateId); },
        export: function (templateId) { return call("export_template", templateId); },
        import: function () { return call("import_template"); },
        getCodeTemplates: function () { return call("get_code_templates"); },
        saveCodeTemplates: function (payload) { return call("save_code_templates", payload); }
    };

    var themes = {
        getCustom: function () { return call("get_custom_themes"); },
        saveCustomAll: function (payload) { return call("save_custom_themes", payload); },
        saveCustom: function (payload) { return call("save_custom_theme", payload); },
        deleteCustom: function (themeId) { return call("delete_custom_theme", themeId); },
        exportDialog: function (payload) { return call("export_theme_dialog", payload); },
        importDialog: function () { return call("import_theme_dialog"); }
    };

    var preview = {
        getInfo: function (source, targetOutputId, payload) { return call("get_preview_info", source, targetOutputId, payload); },
        getVideoDataUrl: function (source, targetOutputId, payload) { return call("get_preview_video_data_url", source, targetOutputId, payload); },
        getAudioDataUrl: function (source, targetOutputId, payload) { return call("get_preview_audio_data_url", source, targetOutputId, payload); },
        getSourceBundle: function (source, targetOutputId, payload, lastFontsHash) {
            return call("get_preview_source_bundle", source, targetOutputId, payload, lastFontsHash);
        },
        getFontsMap: function (source) { return call("get_preview_fonts_map", source); },
        getInitialBaseAss: function (source, targetOutputId, payload) { return call("get_initial_base_ass", source, targetOutputId, payload); },
        generateAss: function (payload, targetOutputId, outFilename, previewResX, previewResY, source, forHardsub) {
            return call("generate_preview_ass", payload, targetOutputId, outFilename, previewResX, previewResY, source, forHardsub);
        },
        cancelAss: function () { return call("cancel_preview_ass"); },
        renderHardsub: function (payload, targetOutputId, outFilename, source) {
            return call("render_preview_hardsub", payload, targetOutputId, outFilename, source);
        },
        prewarmAegisub: function () { return call("prewarm_aegisub_preview"); },
        invalidateAegisubCache: function () { return call("invalidate_aegisub_cache"); },
        invalidateBaseCache: function () { return call("invalidate_preview_base_cache"); }
    };

    var telemetry = {
        run: function (payload, targetOutputId, source, forceRegenerate, clipStartMs, clipEndMs) {
            return call("run_ass_telemetry", payload, targetOutputId, source, forceRegenerate, clipStartMs, clipEndMs);
        },
        getLast: function () { return call("get_last_telemetry"); },
        cancel: function () { return call("cancel_ass_telemetry"); },
        clear: function () { return call("clear_ass_telemetry"); }
    };

    var docs = {
        getToc: function (lang) { return call("get_docs_toc", lang); },
        getChapter: function (filename, lang) { return call("get_doc_chapter", filename, lang); },
        getNodeDoc: function (nodeType, lang) { return call("get_node_doc", nodeType, lang); },
        getImage: function (name) { return call("get_doc_image", name); }
    };

    var assets = {
        selectImageDialog: function () { return call("select_image_dialog"); },
        getImageFileDataUrl: function (filePath) { return call("get_image_file_data_url", filePath); },
        traceImage: function (nodeProps) { return call("trace_image_api", nodeProps); },
        samplePixels: function (nodeProps) { return call("sample_pixels_api", nodeProps); },
        previewAnimation: function (nodeProps) { return call("preview_animation_api", nodeProps); },
        checkFfmpegStatus: function () { return call("check_ffmpeg_status"); },
        startFfmpegDownload: function () { return call("start_ffmpeg_download"); },
        getFfmpegDownloadProgress: function () { return call("get_ffmpeg_download_progress"); }
    };

    var diagnostics = {
        getConsoleLogs: function () { return call("get_console_logs"); },
        clearConsoleLogs: function () { return call("clear_console_logs"); },
        logJsError: function (msg) { return call("log_js_error", msg); },
        logJsInfo: function (msg) { return call("log_js_info", msg); },
        logPlayerEvent: function (msg) { return call("log_player_event", msg); },
        sendBugReport: function (payload) { return call("send_bug_report", payload); }
    };

    var shell = {
        openExternalUrl: function (url) { return call("open_external_url", url); }
    };

    globalScope.PyxisApiClient = {
        getBaseUrl: _resolveBaseUrl,
        setBaseUrl: function (url) { globalScope.PYXIS_API_URL = String(url || "").trim().replace(/\/+$/, ""); },
        isAvailable: isAvailable,
        hasMethod: hasMethod,
        call: call,
        ready: ready,
        on: on,
        off: off,
        emit: emit,
        system: system,
        config: config,
        session: session,
        update: update,
        graph: graph,
        templates: templates,
        themes: themes,
        preview: preview,
        telemetry: telemetry,
        docs: docs,
        assets: assets,
        diagnostics: diagnostics,
        shell: shell
    };
})(window);
