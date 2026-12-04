/*
 * Pyxis Effector - Unified Frontend API Client & Event Bus Adapter
 * Centralizes all backend RPC invocations and push-event subscriptions.
 */

(function (globalScope) {
    "use strict";

    var _eventListeners = Object.create(null);

    function _getRawBridgeApi() {
        if (globalScope.pywebview && globalScope.pywebview.api) {
            return globalScope.pywebview.api;
        }
        return null;
    }

    function isAvailable() {
        return _getRawBridgeApi() !== null;
    }

    function hasMethod(methodName) {
        var raw = _getRawBridgeApi();
        return Boolean(raw && typeof raw[methodName] === "function");
    }

    function call(methodName) {
        var raw = _getRawBridgeApi();
        if (!raw || typeof raw[methodName] !== "function") {
            return Promise.reject(new Error("PyxisApiClient: backend method unavailable: " + String(methodName)));
        }
        var args = Array.prototype.slice.call(arguments, 1);
        try {
            return Promise.resolve(raw[methodName].apply(raw, args));
        } catch (err) {
            return Promise.reject(err);
        }
    }

    function ready(fn) {
        if (typeof fn !== "function") return;
        var invoked = false;

        function tryRun() {
            if (invoked) return;
            if (isAvailable()) {
                invoked = true;
                fn();
                return;
            }
            setTimeout(tryRun, 50);
        }

        if (typeof globalScope.addEventListener === "function") {
            globalScope.addEventListener("pywebviewready", tryRun);
        }
        tryRun();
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
