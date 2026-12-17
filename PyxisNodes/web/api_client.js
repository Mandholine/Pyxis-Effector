/**
 * Pyxis Effector — Frontend HTTP API Client (Flask REST API)
 *
 * Replaces direct window.pywebview.api.* bridge calls with HTTP fetch() calls
 * against the Pyxis Flask REST API.
 *
 * Base URL resolution priority:
 *   1. window.PYXIS_API_URL (if explicitly set)
 *   2. <meta name="pyxis-api-url" content="...">
 *   3. localStorage.getItem("PYXIS_API_URL")
 *   4. Same origin (when served directly by the Flask API server over http/https)
 *   5. Fallback "http://127.0.0.1:5000"
 */
(function (global) {
    "use strict";

    function resolveBaseUrl() {
        if (typeof global.PYXIS_API_URL === "string" && global.PYXIS_API_URL.trim()) {
            return global.PYXIS_API_URL.trim().replace(/\/+$/, "");
        }
        try {
            const meta = document.querySelector('meta[name="pyxis-api-url"]');
            if (meta && meta.content && meta.content.trim()) {
                return meta.content.trim().replace(/\/+$/, "");
            }
        } catch (_e) {}
        try {
            const stored = global.localStorage && global.localStorage.getItem("PYXIS_API_URL");
            if (stored && stored.trim()) {
                return stored.trim().replace(/\/+$/, "");
            }
        } catch (_e) {}
        if (global.location && /^https?:$/i.test(global.location.protocol)) {
            return global.location.origin.replace(/\/+$/, "");
        }
        return "http://127.0.0.1:5000";
    }

    function buildUrl(path, query) {
        const base = resolveBaseUrl();
        const url = new URL(path, base + "/");
        if (query && typeof query === "object") {
            Object.keys(query).forEach(function (key) {
                const val = query[key];
                if (val !== undefined && val !== null) {
                    url.searchParams.set(key, String(val));
                }
            });
        }
        return url.toString();
    }

    async function request(method, path, options) {
        const opts = options || {};
        const url = buildUrl(path, opts.query);
        const fetchOpts = {
            method: method,
            headers: {
                Accept: "application/json",
            },
        };
        if (opts.body !== undefined) {
            fetchOpts.headers["Content-Type"] = "application/json";
            fetchOpts.body = JSON.stringify(opts.body);
        }

        const resp = await fetch(url, fetchOpts);
        const text = await resp.text();
        let data = null;
        if (text) {
            try {
                data = JSON.parse(text);
            } catch (_e) {
                data = text;
            }
        }

        if (!resp.ok || (data && typeof data === "object" && data.ok === false)) {
            const errMsg =
                data && typeof data === "object" && data.error
                    ? data.error
                    : "HTTP " + resp.status + " " + resp.statusText;
            const err = new Error(errMsg);
            err.status = resp.status;
            err.payload = data;
            throw err;
        }

        if (opts.unwrap === false) {
            return data;
        }
        if (data && typeof data === "object" && data.ok === true && "result" in data) {
            return data.result;
        }
        return data;
    }

    const enc = encodeURIComponent;

    const PyxisApiClient = {
        getBaseUrl: resolveBaseUrl,
        setBaseUrl: function (url) {
            global.PYXIS_API_URL = String(url || "").trim().replace(/\/+$/, "");
        },

        // --- Health ---
        health: function () {
            return request("GET", "/api/health", { unwrap: false });
        },

        // --- Session, Templates, Logs & System ---
        get_session_graph: function () {
            return request("GET", "/api/session/graph");
        },
        save_session: function (payload) {
            return request("POST", "/api/session/save", { body: { payload: payload } });
        },
        get_manifest: function () {
            return request("GET", "/api/session/manifest");
        },
        get_version_info: function () {
            return request("GET", "/api/session/version");
        },
        get_console_logs: function () {
            return request("GET", "/api/session/logs");
        },
        clear_console_logs: function () {
            return request("DELETE", "/api/session/logs");
        },
        log_js_error: function (msg) {
            return request("POST", "/api/session/logs/js-error", { body: { msg: msg } });
        },
        log_js_info: function (msg) {
            return request("POST", "/api/session/logs/js-info", { body: { msg: msg } });
        },
        log_player_event: function (msg) {
            return request("POST", "/api/session/logs/player-event", { body: { msg: msg } });
        },
        list_templates: function () {
            return request("GET", "/api/templates");
        },
        load_template: function (templateId) {
            return request("GET", "/api/templates/" + enc(templateId));
        },
        save_template: function (name, comment, payload, templateId) {
            return request("POST", "/api/templates", {
                body: {
                    name: name,
                    comment: comment === undefined ? "" : comment,
                    payload: payload,
                    template_id: templateId === undefined ? null : templateId,
                },
            });
        },
        save_template_as: function (payload, defaultName) {
            return request("POST", "/api/templates/save-as", {
                body: {
                    payload: payload,
                    default_name: defaultName === undefined ? null : defaultName,
                },
            });
        },
        delete_template: function (templateId) {
            return request("DELETE", "/api/templates/" + enc(templateId));
        },
        toggle_favorite: function (templateId) {
            return request("POST", "/api/templates/" + enc(templateId) + "/favorite");
        },
        export_template: function (templateId) {
            return request("POST", "/api/templates/" + enc(templateId) + "/export");
        },
        import_template: function () {
            return request("POST", "/api/templates/import");
        },
        send_bug_report: function (payload) {
            return request("POST", "/api/system/bug-report", { body: { payload: payload } });
        },
        open_external_url: function (url) {
            return request("POST", "/api/system/open-url", { body: { url: url } });
        },
        release_lock: function () {
            return request("POST", "/api/system/release-lock");
        },
        complete_and_hide: function () {
            return request("POST", "/api/system/complete-and-hide");
        },
        shutdown_daemon: function () {
            return request("POST", "/api/system/shutdown-daemon");
        },

        // --- Config, Themes, Code Templates, Script Syntax & Cache ---
        get_user_config: function () {
            return request("GET", "/api/config/user");
        },
        save_user_config: function (payload) {
            return request("PUT", "/api/config/user", { body: { payload: payload } });
        },
        get_custom_themes: function () {
            return request("GET", "/api/config/themes");
        },
        save_custom_theme: function (payload) {
            return request("POST", "/api/config/themes", { body: { payload: payload } });
        },
        save_custom_themes: function (payload) {
            return request("PUT", "/api/config/themes", { body: { payload: payload } });
        },
        delete_custom_theme: function (themeId) {
            return request("DELETE", "/api/config/themes/" + enc(themeId));
        },
        export_theme_dialog: function (payload) {
            return request("POST", "/api/config/themes/export", { body: { payload: payload } });
        },
        import_theme_dialog: function () {
            return request("POST", "/api/config/themes/import");
        },
        get_code_templates: function () {
            return request("GET", "/api/config/code-templates");
        },
        save_code_templates: function (payload) {
            return request("PUT", "/api/config/code-templates", { body: { payload: payload } });
        },
        get_bg_image_data: function () {
            return request("GET", "/api/config/bg-image");
        },
        get_bg_media_data: function () {
            return request("GET", "/api/config/bg-media");
        },
        validate_script_syntax: function (script, language) {
            return request("POST", "/api/config/validate-script", {
                body: { script: script, language: language || "Python" },
            });
        },
        clean_temp_cache: function (maxAgeHours, forceAll) {
            return request("POST", "/api/config/cache/clean", {
                body: {
                    max_age_hours: maxAgeHours === undefined ? 72 : maxAgeHours,
                    force_all: Boolean(forceAll),
                },
            });
        },
        cleanup_temp_files: function (maxAgeHours, forceAll) {
            return request("POST", "/api/config/cache/cleanup-temp", {
                body: {
                    max_age_hours: maxAgeHours === undefined ? 72 : maxAgeHours,
                    force_all: Boolean(forceAll),
                },
            });
        },

        // --- Documentation ---
        get_docs_toc: function (lang) {
            return request("GET", "/api/docs/toc", { query: { lang: lang } });
        },
        get_doc_chapter: function (filename, lang) {
            return request("GET", "/api/docs/chapter", { query: { filename: filename, lang: lang } });
        },
        get_doc_image: function (name) {
            return request("GET", "/api/docs/image", { query: { name: name } });
        },
        get_node_doc: function (nodeType, lang) {
            return request("GET", "/api/docs/node", { query: { node_type: nodeType, lang: lang } });
        },

        // --- Fonts ---
        get_preview_fonts_map: function (source) {
            return request("GET", "/api/fonts/preview-map", { query: { source: source || "base" } });
        },

        // --- Images ---
        trace_image_api: function (nodeProps) {
            return request("POST", "/api/images/trace", { body: { node_props: nodeProps } });
        },
        sample_pixels_api: function (nodeProps) {
            return request("POST", "/api/images/sample-pixels", { body: { node_props: nodeProps } });
        },
        preview_animation_api: function (nodeProps) {
            return request("POST", "/api/images/preview-animation", { body: { node_props: nodeProps } });
        },
        get_image_file_data_url: function (filePath) {
            return request("POST", "/api/images/data-url", { body: { file_path: filePath } });
        },
        select_image_dialog: function () {
            return request("POST", "/api/images/select-dialog");
        },

        // --- Telemetry ---
        run_ass_telemetry: function (payload, targetOutputId, source, forceRegenerate, clipStartMs, clipEndMs) {
            return request("POST", "/api/telemetry/run", {
                body: {
                    payload: payload === undefined ? null : payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    source: source || "base",
                    force_regenerate: Boolean(forceRegenerate),
                    clip_start_ms: clipStartMs === undefined ? null : clipStartMs,
                    clip_end_ms: clipEndMs === undefined ? null : clipEndMs,
                },
            });
        },
        get_last_telemetry: function () {
            return request("GET", "/api/telemetry/last");
        },
        cancel_ass_telemetry: function () {
            return request("POST", "/api/telemetry/cancel");
        },
        clear_ass_telemetry: function () {
            return request("POST", "/api/telemetry/clear");
        },

        // --- Graph ---
        process_graph: function (payload) {
            return request("POST", "/api/graph/process", { body: { payload: payload } });
        },
        validate_graph: function (payload) {
            return request("POST", "/api/graph/validate", { body: { payload: payload } });
        },
        estimate_workload_api: function (graphPayload) {
            return request("POST", "/api/graph/estimate", { body: { graph_payload: graphPayload } });
        },
        cancel_generation: function () {
            return request("POST", "/api/graph/cancel");
        },

        // --- Media & FFmpeg ---
        check_ffmpeg_status: function () {
            return request("GET", "/api/media/ffmpeg/status");
        },
        start_ffmpeg_download: function () {
            return request("POST", "/api/media/ffmpeg/download");
        },
        get_ffmpeg_download_progress: function () {
            return request("GET", "/api/media/ffmpeg/download-progress");
        },
        select_bg_image: function () {
            return request("POST", "/api/media/select-bg-image");
        },
        select_bg_media: function (convertVideo) {
            return request("POST", "/api/media/select-bg-media", {
                body: { convert_video: convertVideo === undefined ? true : Boolean(convertVideo) },
            });
        },

        // --- Preview ---
        get_preview_info: function (source, targetOutputId, payload) {
            return request("POST", "/api/preview/info", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                },
            });
        },
        get_preview_source_bundle: function (source, targetOutputId, payload, lastFontsHash) {
            return request("POST", "/api/preview/source-bundle", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                    last_fonts_hash: lastFontsHash === undefined ? null : lastFontsHash,
                },
            });
        },
        get_initial_base_ass: function (source, targetOutputId, payload) {
            return request("POST", "/api/preview/base-ass", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                },
            });
        },
        ensure_preview_base_ass: function () {
            return request("POST", "/api/preview/ensure-base-ass");
        },
        generate_preview_ass: function (
            payload,
            targetOutputId,
            outFilename,
            previewResX,
            previewResY,
            source,
            forHardsub
        ) {
            return request("POST", "/api/preview/generate-ass", {
                body: {
                    payload: payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    out_filename: outFilename || "preview_dummy.ass",
                    preview_res_x: previewResX === undefined ? null : previewResX,
                    preview_res_y: previewResY === undefined ? null : previewResY,
                    source: source || "base",
                    for_hardsub: Boolean(forHardsub),
                },
            });
        },
        cancel_preview_ass: function () {
            return request("POST", "/api/preview/cancel-ass");
        },
        get_preview_video_data_url: function (source, targetOutputId, payload) {
            return request("POST", "/api/preview/video-url", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                },
            });
        },
        get_preview_audio_data_url: function (source, targetOutputId, payload) {
            return request("POST", "/api/preview/audio-url", {
                body: {
                    source: source || "base",
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    payload: payload === undefined ? null : payload,
                },
            });
        },
        render_preview_hardsub: function (payload, targetOutputId, outFilename, source) {
            return request("POST", "/api/preview/render-hardsub", {
                body: {
                    payload: payload,
                    target_output_id: targetOutputId === undefined ? null : targetOutputId,
                    out_filename: outFilename === undefined ? null : outFilename,
                    source: source || "base",
                },
            });
        },
        prewarm_aegisub_preview: function () {
            return request("POST", "/api/preview/prewarm-aegisub");
        },
        invalidate_aegisub_cache: function () {
            return request("POST", "/api/preview/cache/invalidate-aegisub");
        },
        invalidate_preview_base_cache: function () {
            return request("POST", "/api/preview/cache/invalidate-base");
        },
    };

    global.PyxisApiClient = PyxisApiClient;

    // Dispatch a ready event when DOM is ready so standalone browser sessions initialize seamlessly
    // without waiting for PyWebView's native 'pywebviewready' event.
    function emitApiReady() {
        try {
            global.dispatchEvent(new CustomEvent("pyxisapiready", { detail: { baseUrl: resolveBaseUrl() } }));
        } catch (_e) {}
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", emitApiReady, { once: true });
    } else {
        setTimeout(emitApiReady, 0);
    }
})(window);
