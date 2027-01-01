/*
 * Pyxis Effector - Unified Core Inline Editor Kit
 * Provides the three canonical inline editor engines used across Pyxis nodes:
 *   1. openSingleLineOverlay      (single-line fields & composite cells)
 *   2. openLogicalMultilineOverlay (contenteditable plaintext-only with <wbr> cap)
 *   3. openInlineAceOverlay        (Dracula Ace editor with scroll-line sync)
 */

(function(global) {
    "use strict";

    const LOGICAL_MAX_CHARS = 4000;
    const LOGICAL_MAX_UNITS = 1000;

    function getTokens() {
        return global.PyxisUITokens || {
            FONTS: { field: "bold 11px Consolas, monospace", codeCard: "bold 12px Consolas, monospace" },
            COLORS: { controlBg: "#12161f", controlBorder: "#8b5cf6", controlText: "#a7f3d0", placeholder: "#64748b" },
            Z_INDEX: { inlineEditor: 90000 }
        };
    }

    function getCanvasKit() {
        return global.PyxisUICanvasKit || null;
    }

    function closeAllActiveNodeEditors(save) {
        if (typeof document === "undefined") return;
        const ids = [
            "pyxis-inline-text-editor",
            "pyxis-inline-vars-editor-container",
            "pyxis-inline-cell-editor"
        ];
        for (let i = 0; i < ids.length; i++) {
            const el = document.getElementById(ids[i]);
            if (!el) continue;
            if (save !== false && typeof el._saveAndClose === "function") {
                el._saveAndClose();
            } else if (typeof el._cancelAndClose === "function") {
                el._cancelAndClose();
            } else if (typeof el.remove === "function") {
                el.remove();
            }
        }
        if (typeof document.querySelectorAll === "function") {
            const extras = document.querySelectorAll(".pyxis-inline-editor");
            if (extras && extras.length) {
                for (let j = 0; j < extras.length; j++) {
                    const ex = extras[j];
                    if (save !== false && typeof ex._saveAndClose === "function") ex._saveAndClose();
                    else if (typeof ex.remove === "function") ex.remove();
                }
            }
        }
    }

    function isVec2(v) {
        const kit = getCanvasKit();
        if (kit && typeof kit.isVec2 === "function") return kit.isVec2(v);
        return Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2);
    }

    function screenRectForCanvasBox(canvasObj, node, localX, localY, localW, localH, strokePx) {
        const rect = (canvasObj && canvasObj.canvas && typeof canvasObj.canvas.getBoundingClientRect === "function")
            ? canvasObj.canvas.getBoundingClientRect()
            : { left: 0, top: 0 };
        const ds = (canvasObj && canvasObj.ds) ? canvasObj.ds : { scale: 1.0, offset: [0, 0] };
        const scale = (typeof ds.scale === "number" && Number.isFinite(ds.scale) && ds.scale > 0) ? ds.scale : 1.0;
        const offset = isVec2(ds.offset) ? ds.offset : [0, 0];
        const pos = (node && isVec2(node.pos)) ? node.pos : [0, 0];
        const stroke = typeof strokePx === "number" ? strokePx : 1.5;
        const halfStroke = (stroke * 0.5) * scale;

        return {
            scale,
            left: rect.left + (pos[0] + localX + offset[0]) * scale - halfStroke,
            top: rect.top + (pos[1] + localY + offset[1]) * scale - halfStroke,
            width: (localW * scale) + (stroke * scale),
            height: (localH * scale) + (stroke * scale)
        };
    }

    function openSingleLineOverlay(opts) {
        if (!opts || typeof document === "undefined") return null;
        const T = getTokens();
        const canvasObj = opts.canvas || (global.LGraphCanvas && global.LGraphCanvas.active_canvas) || global.canvas || global.graphcanvas;
        if (!canvasObj || !canvasObj.canvas) return null;

        closeAllActiveNodeEditors(true);

        const localX = typeof opts.x === "number" ? opts.x : 22;
        const localY = typeof opts.y === "number" ? opts.y : 11;
        const localW = Math.max(24, typeof opts.w === "number" ? opts.w : 80);
        const localH = Math.max(16, typeof opts.h === "number" ? opts.h : 18);
        const sr = screenRectForCanvasBox(canvasObj, opts.node, localX, localY, localW, localH, opts.strokePx !== undefined ? opts.strokePx : 1.5);

        const input = document.createElement("input");
        input.type = "text";
        input.id = opts.id || "pyxis-inline-text-editor";
        if (opts.name) input.name = String(opts.name);
        input.className = "pyxis-inline-editor";
        input.value = opts.value !== undefined && opts.value !== null ? String(opts.value) : "";
        if (opts.placeholder) input.placeholder = String(opts.placeholder);

        const st = input.style;
        st.position = "fixed";
        st.left = sr.left + "px";
        st.top = sr.top + "px";
        st.width = sr.width + "px";
        st.height = sr.height + "px";
        st.boxSizing = "border-box";
        st.background = opts.bg || T.COLORS.controlBg;
        st.color = opts.color || T.COLORS.controlText;
        st.border = (1.5 * sr.scale) + "px solid " + (opts.border || T.COLORS.controlBorder);
        st.borderRadius = (5 * sr.scale) + "px";
        st.padding = typeof opts.padding === "function" ? opts.padding(sr.scale) : (opts.padding || ("0 " + (6 * sr.scale) + "px"));
        st.fontFamily = opts.fontFamily || "Consolas, monospace";
        st.fontWeight = opts.fontWeight || "bold";
        st.fontSize = (opts.fontSizeMin !== undefined ? Math.max(opts.fontSizeMin, Math.round((opts.fontSize || 11) * sr.scale)) : ((opts.fontSize || 11) * sr.scale)) + "px";
        if (opts.lineHeight !== undefined) st.lineHeight = typeof opts.lineHeight === "function" ? opts.lineHeight(sr) : String(opts.lineHeight);
        if (opts.textIndent !== undefined) st.textIndent = String(opts.textIndent);
        if (opts.textAlign !== undefined) st.textAlign = String(opts.textAlign);
        if (opts.boxShadow) st.boxShadow = String(opts.boxShadow);
        if (opts.overflow) st.overflow = String(opts.overflow);
        st.outline = "none";
        st.zIndex = String(T.Z_INDEX.inlineEditor);

        let closed = false;
        let isMounting = Number(opts.mountGuardMs) > 0;
        function finalize(commit) {
            if (closed) return;
            closed = true;
            const finalVal = input.value;
            input.onblur = null;
            if (typeof input.remove === "function") input.remove();
            if (commit) {
                if (typeof opts.onCommit === "function") opts.onCommit(finalVal);
            } else if (typeof opts.onCancel === "function") {
                opts.onCancel();
            }
            if (opts.autoDirty !== false && opts.node && typeof opts.node.setDirtyCanvas === "function") {
                opts.node.setDirtyCanvas(true, true);
            }
        }

        function applyBox(lx, ly, lw, lh) {
            const nsr = screenRectForCanvasBox(canvasObj, opts.node, lx, ly, lw, lh, opts.strokePx !== undefined ? opts.strokePx : 1.5);
            st.left = nsr.left + "px";
            st.top = nsr.top + "px";
            st.width = nsr.width + "px";
            st.height = nsr.height + "px";
            st.borderRadius = (5 * nsr.scale) + "px";
            st.border = (1.5 * nsr.scale) + "px solid " + (opts.border || T.COLORS.controlBorder);
            st.fontSize = (opts.fontSizeMin !== undefined ? Math.max(opts.fontSizeMin, Math.round((opts.fontSize || 11) * nsr.scale)) : ((opts.fontSize || 11) * nsr.scale)) + "px";
            if (typeof opts.padding === "function") st.padding = opts.padding(nsr.scale);
            if (typeof opts.lineHeight === "function") st.lineHeight = opts.lineHeight(nsr);
            return nsr;
        }

        input._saveAndClose = () => finalize(true);
        input._cancelAndClose = () => finalize(false);

        input.addEventListener("input", () => {
            if (typeof opts.onInput === "function") {
                opts.onInput(input.value, input, { scale: sr.scale, applyBox });
            }
            if (typeof opts.onResize === "function") {
                const nextW = opts.onResize(input.value, input, sr.scale);
                if (typeof nextW === "number" && Number.isFinite(nextW) && nextW > 0) {
                    st.width = (nextW * sr.scale + 1.5 * sr.scale) + "px";
                }
            }
        });

        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                e.stopPropagation();
                finalize(true);
            } else if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                finalize(false);
            }
        });

        input.onblur = () => {
            if (isMounting) {
                if (typeof input.focus === "function") input.focus();
                return;
            }
            finalize(true);
        };

        document.body.appendChild(input);
        if (isMounting && typeof setTimeout === "function") {
            setTimeout(() => {
                isMounting = false;
                if (!closed) {
                    if (typeof input.focus === "function") input.focus();
                    if (opts.selectAll !== false && typeof input.setSelectionRange === "function") {
                        input.setSelectionRange(0, input.value.length);
                    } else if (opts.selectAll !== false && typeof input.select === "function") {
                        input.select();
                    }
                }
            }, Number(opts.mountGuardMs));
        } else {
            if (typeof input.focus === "function") input.focus();
            if (opts.selectAll !== false && typeof input.select === "function") input.select();
        }
        return input;
    }

    function renderLogicalUnitsToEl(el, text) {
        if (!el) return { usedWbr: false, unitCount: 0, charCount: 0 };
        const raw = String(text || "");
        const charCount = raw.length;
        const kit = getCanvasKit();
        const splitFn = (kit && typeof kit.splitLogicalUnits === "function")
            ? kit.splitLogicalUnits
            : (global.splitLogicalUnits || ((line) => [line]));

        // Performance safety guard (2026-12-21): avoid injecting tens of thousands of <wbr>
        // elements into WebView2 when editing massive ASSDraw strings (e.g. 180 KB+).
        if (charCount > LOGICAL_MAX_CHARS) {
            el.textContent = raw;
            return { usedWbr: false, unitCount: 1, charCount };
        }

        const lines = raw.split("\n");
        let totalUnits = 0;
        const unitLines = lines.map((line) => {
            const units = splitFn(line);
            totalUnits += units.length;
            return units;
        });

        if (totalUnits > LOGICAL_MAX_UNITS || typeof document.createDocumentFragment !== "function") {
            el.textContent = raw;
            return { usedWbr: false, unitCount: totalUnits, charCount };
        }

        el.innerHTML = "";
        const frag = document.createDocumentFragment();
        for (let li = 0; li < unitLines.length; li++) {
            const units = unitLines[li];
            for (let ui = 0; ui < units.length; ui++) {
                frag.appendChild(document.createTextNode(units[ui]));
                if (ui < units.length - 1) {
                    frag.appendChild(document.createElement("wbr"));
                }
            }
            if (li < unitLines.length - 1) {
                frag.appendChild(document.createTextNode("\n"));
            }
        }
        el.appendChild(frag);
        return { usedWbr: true, unitCount: totalUnits, charCount };
    }

    function openLogicalMultilineOverlay(opts) {
        if (!opts || typeof document === "undefined") return null;
        const T = getTokens();
        const canvasObj = opts.canvas || (global.LGraphCanvas && global.LGraphCanvas.active_canvas) || global.canvas || global.graphcanvas;
        if (!canvasObj || !canvasObj.canvas) return null;

        closeAllActiveNodeEditors(true);

        const localX = typeof opts.x === "number" ? opts.x : 28;
        const localY = typeof opts.y === "number" ? opts.y : 11;
        const localW = Math.max(40, typeof opts.w === "number" ? opts.w : 140);
        const localH = Math.max(24, typeof opts.h === "number" ? opts.h : 38);
        const sr = screenRectForCanvasBox(canvasObj, opts.node, localX, localY, localW, localH, 1.5);

        const el = document.createElement("div");
        el.id = opts.id || "pyxis-inline-text-editor";
        el.className = "pyxis-inline-editor pyxis-logical-multiline-editor";
        el.setAttribute("contenteditable", "plaintext-only");

        const st = el.style;
        st.position = "fixed";
        st.left = sr.left + "px";
        st.top = sr.top + "px";
        st.width = sr.width + "px";
        st.height = sr.height + "px";
        st.boxSizing = "border-box";
        st.overflowY = "auto";
        st.whiteSpace = "pre-wrap";
        st.background = opts.bg || T.COLORS.controlBg;
        st.color = opts.color || T.COLORS.controlText;
        st.border = (1.5 * sr.scale) + "px solid " + (opts.border || T.COLORS.controlBorder);
        st.borderRadius = (5 * sr.scale) + "px";
        st.fontFamily = opts.fontFamily || "Consolas, monospace";
        st.fontWeight = "bold";
        st.fontSize = (11 * sr.scale) + "px";
        st.lineHeight = (16 * sr.scale) + "px";
        st.padding = typeof opts.padding === "function"
            ? opts.padding(sr.scale)
            : (opts.padding || ("2px " + (6 * sr.scale) + "px"));
        st.outline = "none";
        st.zIndex = String(T.Z_INDEX.inlineEditor);

        const renderInfo = renderLogicalUnitsToEl(el, opts.value || "");
        el._lastRenderInfo = renderInfo;
        if (typeof opts.initialScrollTop === "number" && Number.isFinite(opts.initialScrollTop)) {
            el.scrollTop = opts.initialScrollTop;
        }

        let closed = false;
        function readText() {
            return (el.innerText !== undefined) ? String(el.innerText) : String(el.textContent || "");
        }
        function finalize(commit) {
            if (closed) return;
            closed = true;
            el.onblur = null;
            const outText = readText();
            const finalScrollTop = Number(el.scrollTop) || 0;
            if (typeof el.remove === "function") el.remove();
            if (commit) {
                if (typeof opts.onCommit === "function") opts.onCommit(outText, finalScrollTop);
            } else if (typeof opts.onCancel === "function") {
                opts.onCancel(finalScrollTop);
            }
        }

        el._saveAndClose = () => finalize(true);
        el._cancelAndClose = () => finalize(false);
        el.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                finalize(false);
            }
        });
        el.onblur = () => finalize(true);

        document.body.appendChild(el);
        if (typeof el.focus === "function") el.focus();
        return el;
    }

    function openInlineAceOverlay(opts) {
        if (!opts || typeof document === "undefined") return null;
        const T = getTokens();
        const canvasObj = opts.canvas || (global.LGraphCanvas && global.LGraphCanvas.active_canvas) || global.canvas || global.graphcanvas;
        if (!canvasObj || !canvasObj.canvas) return null;

        closeAllActiveNodeEditors(true);

        const localX = typeof opts.x === "number" ? opts.x : 12;
        const localY = typeof opts.y === "number" ? opts.y : 48;
        const localW = Math.max(120, typeof opts.w === "number" ? opts.w : 196);
        const localH = Math.max(28, typeof opts.h === "number" ? opts.h : 54);
        const sr = screenRectForCanvasBox(canvasObj, opts.node, localX, localY, localW, localH, 0);

        const container = document.createElement("div");
        container.id = opts.id || "pyxis-inline-vars-editor-container";
        container.className = "pyxis-inline-editor";
        const st = container.style;
        st.position = "fixed";
        st.left = sr.left + "px";
        st.top = sr.top + "px";
        st.width = sr.width + "px";
        st.height = sr.height + "px";
        st.zIndex = String(T.Z_INDEX.inlineEditor);

        const lineH = (typeof opts.lineHeight === "number" && opts.lineHeight > 0) ? opts.lineHeight : 20;
        const startScrollLine = Math.max(0, Number(opts.initialScrollLine) || 0);
        let editor = null;
        let currentValue = opts.value !== undefined && opts.value !== null ? String(opts.value) : "";

        if (global.ace && typeof global.ace.edit === "function") {
            const editorDiv = document.createElement("div");
            editorDiv.style.width = "100%";
            editorDiv.style.height = "100%";
            container.appendChild(editorDiv);
            document.body.appendChild(container);
            editor = global.ace.edit(editorDiv);
            editor.setTheme("ace/theme/dracula");
            editor.session.setMode(opts.mode || "ace/mode/python");
            editor.setValue(currentValue, -1);
            if (editor.session && typeof editor.session.setScrollTop === "function") {
                editor.session.setScrollTop(Math.round(startScrollLine * lineH * sr.scale));
            }
            if (typeof global.patchAceAutocompleteShiftEnter === "function") {
                global.patchAceAutocompleteShiftEnter();
            }
        } else {
            document.body.appendChild(container);
            container._scrollTop = Math.round(startScrollLine * lineH);
        }

        let closed = false;
        function readScrollLine() {
            if (editor && editor.session && typeof editor.session.getScrollTop === "function") {
                return Math.max(0, Math.round(editor.session.getScrollTop() / Math.max(1, lineH * sr.scale)));
            }
            return Math.max(0, Math.round((Number(container._scrollTop) || 0) / lineH));
        }

        function finalize(commit) {
            if (closed) return;
            closed = true;
            const outVal = editor ? editor.getValue() : currentValue;
            const scrollLine = readScrollLine();
            if (editor && typeof editor.destroy === "function") {
                try { editor.destroy(); } catch (_e) {}
            }
            if (typeof container.remove === "function") container.remove();
            if (commit) {
                if (typeof opts.onCommit === "function") opts.onCommit(outVal, scrollLine);
            } else if (typeof opts.onCancel === "function") {
                opts.onCancel(scrollLine);
            }
        }

        container._editor = editor;
        container._setValue = (v) => {
            currentValue = String(v || "");
            if (editor) editor.setValue(currentValue, -1);
        };
        container._saveAndClose = () => finalize(true);
        container._cancelAndClose = () => finalize(false);
        return container;
    }

    global.closeAllActiveNodeEditors = closeAllActiveNodeEditors;
    global.PyxisUIEditorKit = Object.freeze({
        LOGICAL_MAX_CHARS,
        LOGICAL_MAX_UNITS,
        closeAllActiveNodeEditors,
        screenRectForCanvasBox,
        renderLogicalUnitsToEl,
        openSingleLineOverlay,
        openLogicalMultilineOverlay,
        openInlineAceOverlay
    });
})(typeof window !== "undefined" ? window : globalThis);
