/*
 * Pyxis Effector - Plugin for Aegisub
 * Copyright (C) 2026 @mandholine, @effector2, @pholguinc
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation version 3.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 * For any question you can visit: https://discord.gg/fsxRESeQZN
 */

/**
 * @file system_nodes.js
 * @description UI setups and geometry calculators for System category nodes.
 * @module PyxisSystemNodes
 * @author Pyxis Effector Team
 * @license GPL-3.0-or-later
 */

        /**
         * Resolves the canonical aspect ratio for a System/Previewer node following the
         * strict 3-tier Aspect Ratio Precedence Hierarchy:
         *
         * 1. Restored / Persisted Node Property (`node.properties.preview_aspect_ratio` or
         *    `node.preview_aspect_ratio` when `node._hasRestoredAspectRatio === true`):
         *    Prevails over synthetic dummy video streams (`is_synthetic_dummy: true` or no
         *    `real_video_file`) and whenever custom viewport framing (`viewport_custom`) is active.
         * 2. Active Real Media Stream (`p.art.template.$video` with a physical `real_video_file`
         *    and `is_synthetic_dummy === false` when `!viewport_custom`):
         *    Adopts the probed Display Aspect Ratio (`display_aspect_ratio`) or native video frame ratio.
         * 3. Source Configuration & Default Fallback (`PyxisPreviewConfigBase`, `PyxisPreviewConfigAegi`,
         *    or `16 / 9`).
         *
         * @param {Object|null} node - The LiteGraph System/Previewer node instance.
         * @returns {number} Positive aspect ratio (width / height).
         */
        function getNodePreviewAspectRatio(node) {
            if (node) {
                const nodeIdStr = String(node.id !== undefined ? node.id : "");
                const p = (nodeIdStr && window.PyxisNodePlayerManager && window.PyxisNodePlayerManager.activePlayers) 
                    ? window.PyxisNodePlayerManager.activePlayers[nodeIdStr] 
                    : null;

                const isCustomViewport = Boolean(
                    (p && p.transformState && p.transformState.isCustom) ||
                    (node.properties && node.properties.viewport_custom)
                );
                const savedPropAspect = (node.properties && Number(node.properties.preview_aspect_ratio) > 0.1)
                    ? Number(node.properties.preview_aspect_ratio)
                    : ((node._hasRestoredAspectRatio && Number(node.preview_aspect_ratio) > 0.1)
                        ? Number(node.preview_aspect_ratio)
                        : 0);

                if (p && p.art && p.art.template && p.art.template.$video) {
                    const vid = p.art.template.$video;
                    const curSrc = (node.properties && node.properties.preview_source) || "base";
                    const pInfo = (p.previewInfo) || ((curSrc === "aegisub" && window.PyxisPreviewConfigAegi) 
                        ? window.PyxisPreviewConfigAegi 
                        : ((curSrc === "base" && window.PyxisPreviewConfigBase) ? window.PyxisPreviewConfigBase : window.PyxisPreviewConfig)) || {};
                    const isSyntheticDummy = Boolean(pInfo.is_synthetic_dummy || !pInfo.real_video_file);
                    const hasRealVideo = Boolean(!isSyntheticDummy && pInfo.real_video_file && vid.videoWidth > 0 && vid.videoHeight > 0);
                    if (hasRealVideo && !isCustomViewport) {
                        const probedDar = (pInfo.media_meta && Number(pInfo.media_meta.display_aspect_ratio) > 0)
                            ? Number(pInfo.media_meta.display_aspect_ratio)
                            : 0;
                        const vidAspect = probedDar > 0 ? probedDar : (vid.videoWidth / vid.videoHeight);
                        node.preview_aspect_ratio = vidAspect;
                        if (node.properties) node.properties.preview_aspect_ratio = vidAspect;
                        return vidAspect;
                    }
                }

                if (savedPropAspect > 0.1) {
                    node.preview_aspect_ratio = savedPropAspect;
                    return savedPropAspect;
                }
                if (node.preview_aspect_ratio && !isNaN(node.preview_aspect_ratio) && node.preview_aspect_ratio > 0.1) {
                    return Number(node.preview_aspect_ratio);
                }

                const curSrc = (node.properties && node.properties.preview_source) || "base";
                if (curSrc === "base" && window.PyxisPreviewConfigBase && window.PyxisPreviewConfigBase.aspect_ratio) {
                    return window.PyxisPreviewConfigBase.aspect_ratio;
                }
                if (curSrc === "aegisub" && window.PyxisPreviewConfigAegi && window.PyxisPreviewConfigAegi.aspect_ratio) {
                    return window.PyxisPreviewConfigAegi.aspect_ratio;
                }
            }

            if (window.PyxisPreviewConfigBase && window.PyxisPreviewConfigBase.aspect_ratio) {
                return window.PyxisPreviewConfigBase.aspect_ratio;
            }
            if (window.PyxisPreviewConfig && window.PyxisPreviewConfig.aspect_ratio && !isNaN(window.PyxisPreviewConfig.aspect_ratio) && window.PyxisPreviewConfig.aspect_ratio > 0) {
                return window.PyxisPreviewConfig.aspect_ratio;
            }

            return 16 / 9;
        }

        function getDynamicMinPreviewWidth(aspect) {
            let a = aspect;
            if (!a || isNaN(a) || a <= 0) {
                a = getNodePreviewAspectRatio(null);
            }
            if (a < 0.75) {
                return 365;
            } else if (a < 1.15) {
                return 380;
            } else if (a < 1.5) {
                return 420;
            } else {
                return 440;
            }
        }

        function normalizeOutputApplyTo(rawVal) {
            const val = String(rawVal || "Sel. Lines").trim().toLowerCase();
            if (val === "all" || val === "all lines" || val === "all_lines" || val === "todas") return "All Lines";
            if (val === "style" || val === "style lines" || val === "style_lines" || val === "estilo") return "Style Lines";
            return "Sel. Lines";
        }

        function calculatePrevisualizadorNodeHeight(w, customAspect) {
            const sideMargin = 10;
            const topOffset = 46;
            const bottomMargin = 10;
            const controlsHeight = 68;
            
            let aspect = customAspect;
            if (!aspect || isNaN(aspect) || aspect <= 0) {
                aspect = getNodePreviewAspectRatio(null);
            }

            const playerW = Math.max(100, w - (sideMargin * 2));
            const videoH = Math.round(playerW / aspect);
            const wrapperH = videoH + controlsHeight;
            return wrapperH + topOffset + bottomMargin;
        }

        /**
         * Initialises a System/Previewer node instance in LiteGraph.
         *
         * Canonical Previewer Lifecycle & Initialisation Order:
         * - Phase 1 (Synchronous Instantiation): `setupPreviewerNode(node)` runs inside
         *   `LiteGraph.createNode("System/Previewer")` before `node.onConfigure(info)`.
         *   It establishes default properties and initial dimensions without overwriting
         *   any existing property values.
         * - Phase 2 (Synchronous Deserialisation): `node.onConfigure(info)` hydrates
         *   `node.properties` from the saved template or session JSON (`is_pinned`,
         *   `pinned_width`, `preview_aspect_ratio`, `previewer_width`, `previewer_height`,
         *   `floating_x`, `floating_y`, `floating_width`, `floating_height`, `viewport_custom`)
         *   and sets `node._hasRestoredAspectRatio = true` when a saved aspect ratio exists.
         * - Phase 3 (Pre-Initialisation Window): While `activePlayers[id]` is null or
         *   `!activePlayers[id].isInitialized`, `node.properties` is the Single Source of Truth (SSOT).
         * - Phase 4 (Asynchronous Player Creation): `createInNodePlayer` hydrates `isPinned`
         *   synchronously on `activePlayers[id]` before its first `await`, preserves the restored
         *   aspect ratio when backed by the synthetic dummy clip, and transfers SSOT ownership
         *   to `activePlayers[id]` only after setting `isInitialized = true`.
         *
         * @param {Object} node - The LiteGraph System/Previewer node instance.
         */
        function setupPreviewerNode(node) {
            if (!node.properties) node.properties = {};
            if (node.properties.output_ids === undefined) node.properties.output_ids = "";
            if (node.properties.preview_source === undefined) node.properties.preview_source = "base";
            if (node.properties.render_mode !== "mpv" && node.properties.render_mode !== "typesetting") {
                node.properties.render_mode = "typesetting";
            }
            if (!Array.isArray(node.properties.disabled_outputs)) {
                node.properties.disabled_outputs = [];
            }
            if (!node._pyxis_tab_strip_state) {
                node._pyxis_tab_strip_state = {
                    hoverProgress: 0,
                    isHovered: false,
                    hoveredTabIdx: -1,
                    hoveredToggleIdx: -1,
                    scrollOffset: 0,
                    soloBackup: null,
                    tabRects: [],
                    zoneRect: null,
                    lastAnimTime: 0
                };
            }
            if (node._hasRestoredAspectRatio === undefined) {
                node._hasRestoredAspectRatio = Boolean(
                    node.properties && Number(node.properties.preview_aspect_ratio) > 0.1
                );
            }

            node.widgets_up = true;

            if (!node.inputs || node.inputs.length === 0) {
                node.inputs = [{ name: "Output", type: "data", multiple: true, label: " ", pos: [10, 23] }];
            } else {
                while (node.inputs.length > 1) {
                    node.removeInput(node.inputs.length - 1);
                }
                node.inputs[0].name = "Output";
                node.inputs[0].type = "data";
                node.inputs[0].multiple = true;
                node.inputs[0].label = " ";
                node.inputs[0].pos = [10, 23];
            }

            node.widgets = [];
            let curVal = String(node.properties.output_ids !== undefined ? node.properties.output_ids : "");
            const w = node.addWidget("text", "Output IDs", curVal, function(val) {
                const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                node.properties.output_ids = cleanVal;
                window.PyxisUINodeLifecycle.commitNodeState(node, { resize: false, saveDelay: 50 });
                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function" && node.id !== undefined) {
                    window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(null, node.id);
                }
            });
            w.property = "output_ids";
            w.last_y = 14;
            w.y = 14;
            setupSingleLineTextWidget(node, w, "Output IDs", "output_ids");

            node.resizable = true;
            if (!node.flags) node.flags = {};
            node.flags.resizable = true;

            node.computeSize = function() {
                let text_req_w = 0;
                const props = this.properties || node.properties || {};
                const w = (this.widgets && this.widgets.length > 0) ? this.widgets.find(w => w && (w.name === "Output IDs" || w.property === "output_ids")) : null;
                const val = w ? String(w.value !== undefined ? w.value : (props.output_ids || "")) : String(props.output_ids !== undefined ? props.output_ids : "");
                if (val.length > 0) {
                    text_req_w = window.PyxisUICanvasKit.getExactTextWidth(val, "bold 11px Consolas, monospace");
                }
                const curAspect = getNodePreviewAspectRatio(this);
                const dynMinW = getDynamicMinPreviewWidth(curAspect);
                let boxW = 80;
                if (w && typeof getInlineBoxWidth === 'function') {
                    boxW = getInlineBoxWidth(this, w, "Output IDs", "output_ids", 300);
                } else {
                    boxW = Math.max(76, Math.ceil(text_req_w + 24));
                }
                const pMgr = window.PyxisNodePlayerManager;
                const p = (pMgr && pMgr.activePlayers && this.id !== undefined) ? pMgr.activePlayers[String(this.id)] : null;
                const isPinned = Boolean(
                    (p && p.isPinned) ||
                    ((!p || !p.isInitialized) && props && props.is_pinned)
                );
                if (isPinned) {
                    const compactPinnedW = Math.max(270, 22 + boxW + 8 + 164 + 10);
                    return [compactPinnedW, 54];
                }
                const minReqW = Math.max(dynMinW, 22 + boxW + 205);
                const isZoomed = Boolean((p && p.transformState && p.transformState.isCustom) || (props && props.viewport_custom));
                const effectiveW = minReqW;
                const effectiveH = isZoomed ? 140 : calculatePrevisualizadorNodeHeight(effectiveW, curAspect);
                return [effectiveW, effectiveH];
            };

            const curAspect = getNodePreviewAspectRatio(node);
            const dynMinW = getDynamicMinPreviewWidth(curAspect);
            const curSrc = (node.properties && node.properties.preview_source) || "base";
            const cfg = (curSrc === "aegisub" && window.PyxisPreviewConfigAegi)
                ? window.PyxisPreviewConfigAegi
                : (window.PyxisPreviewConfigBase || window.PyxisPreviewConfig);

            let initialW = 520;
            if (cfg && cfg.res_x && cfg.res_x > 0) {
                const scaled = Math.round(cfg.res_x * 0.50);
                initialW = Math.max(dynMinW, Math.min(1280, scaled));
            }
            if (node.properties && node.properties.previewer_width) {
                initialW = Math.max(dynMinW, Number(node.properties.previewer_width));
            } else if (node.size && node.size[0] && node.size[0] > dynMinW && node.size[0] !== 520) {
                initialW = node.size[0];
            }
            const isPinnedInit = Boolean((node.properties && node.properties.is_pinned) || (node.flags && node.flags.pinned));
            const isCustomZoomInit = Boolean(node.properties && node.properties.viewport_custom);
            let initialH;
            if (isPinnedInit) {
                let text_req_w = 0;
                const props = node.properties || {};
                const val = String(props.output_ids !== undefined ? props.output_ids : "");
                if (val.length > 0) {
                    text_req_w = window.PyxisUICanvasKit.getExactTextWidth(val, "bold 11px Consolas, monospace");
                }
                let boxW = 80;
                if (node.widgets && node.widgets.length > 0 && typeof getInlineBoxWidth === 'function') {
                    const wOut = node.widgets.find(w => w && (w.name === "Output IDs" || w.property === "output_ids"));
                    if (wOut) boxW = getInlineBoxWidth(node, wOut, "Output IDs", "output_ids", 300);
                } else {
                    boxW = Math.max(76, Math.ceil(text_req_w + 24));
                }
                initialH = 54;
                const compactW = Math.max(270, 22 + boxW + 8 + 164 + 10);
                const savedPinnedW = (props && props.pinned_width) ? Number(props.pinned_width) : 0;
                initialW = (savedPinnedW >= compactW) ? savedPinnedW : compactW;
            } else if (isCustomZoomInit && node.properties && node.properties.previewer_height && Number(node.properties.previewer_height) >= 140) {
                initialH = Number(node.properties.previewer_height);
            } else {
                initialH = calculatePrevisualizadorNodeHeight(initialW, curAspect);
            }
            node.size = [initialW, initialH];

            node.onResize = function(size) {
                const curAspect = getNodePreviewAspectRatio(this);
                const dynMinW = getDynamicMinPreviewWidth(curAspect);
                const minSz = (typeof this.computeSize === 'function') ? this.computeSize() : [dynMinW, 0];
                const reqMinW = minSz ? minSz[0] : dynMinW;
                const pMgr = window.PyxisNodePlayerManager;
                const p = (pMgr && pMgr.activePlayers && this.id !== undefined) ? pMgr.activePlayers[String(this.id)] : null;
                if (p && typeof p.cancelResetAnimation === 'function') {
                    p.cancelResetAnimation();
                }
                const isPinned = Boolean(
                    (p && p.isPinned) ||
                    ((!p || !p.isInitialized) && this.properties && this.properties.is_pinned)
                );
                if (isPinned) {
                    const minSz = (typeof this.computeSize === 'function') ? this.computeSize() : [270, 54];
                    const minW = minSz ? minSz[0] : 270;
                    size[0] = Math.max(minW, Math.round(size[0]));
                    size[1] = 54;
                    this.size[0] = size[0];
                    this.size[1] = 54;
                    this.lastW = size[0];
                    this.lastH = 54;
                    if (!this.properties) this.properties = {};
                    this.properties.pinned_width = size[0];
                    if (typeof window.updateTemplateUIState === "function") {
                        window.updateTemplateUIState();
                    }
                    if (window.__pyxis_schedule_save) {
                        window.__pyxis_schedule_save(50);
                    }
                    return;
                }
                const isZoomed = Boolean(
                    (p && p.transformState && p.transformState.isCustom) ||
                    (this.properties && this.properties.viewport_custom)
                );

                let w, h;
                if (isZoomed) {
                    w = Math.max(reqMinW, Math.round(size[0]));
                    h = Math.max(140, Math.round(size[1]));
                    const customPlayerW = Math.max(100, w - 20);
                    const customVideoH = Math.max(40, h - 124);
                    const customAspect = customPlayerW / customVideoH;
                    if (customAspect > 0.1 && isFinite(customAspect)) {
                        this.preview_aspect_ratio = customAspect;
                        this._hasRestoredAspectRatio = true;
                        if (!this.properties) this.properties = {};
                        this.properties.preview_aspect_ratio = customAspect;
                    }
                } else {
                    // Retracted zoom (locked aspect ratio):
                    // Direct 2D orthogonal projection of the mouse vector (size[0], size[1])
                    // onto the aspect ratio ray. Both axes (X and Y) contribute smoothly
                    // and simultaneously to the resizing in proportion to mouse movement.
                    const mouseEffX = Math.max(0, size[0] - 20);
                    const mouseEffY = Math.max(0, size[1] - 124);
                    const A = curAspect;
                    const xProj = (A * (A * mouseEffX + mouseEffY)) / (A * A + 1);
                    w = Math.max(reqMinW, Math.round(20 + xProj));
                    h = calculatePrevisualizadorNodeHeight(w, curAspect);
                }

                size[0] = w;
                size[1] = h;
                this.size[0] = w;
                this.size[1] = h;
                this.lastW = w;
                this.lastH = h;

                if (!this.properties) this.properties = {};
                this.properties.previewer_width = w;
                this.properties.previewer_height = h;
                if (this.preview_aspect_ratio && Number(this.preview_aspect_ratio) > 0.1) {
                    this.properties.preview_aspect_ratio = Number(this.preview_aspect_ratio);
                }

                if (p) {
                    p.isResizing = true;
                    if (p.wrapper && !p.isPinned) {
                        p.wrapper.style.width = Math.max(100, w - 20) + 'px';
                        p.wrapper.style.height = Math.max(100, h - 56) + 'px';
                    }
                }
                if (typeof window.updateTemplateUIState === "function") {
                    window.updateTemplateUIState();
                }
                if (window.__pyxis_schedule_save) {
                    window.__pyxis_schedule_save(50);
                }
            };

            const oldConfigure = node.onConfigure;
            /**
             * Deserialises and restores the System/Previewer state from a saved template or session JSON.
             *
             * Canonical Execution Contract (Phase 2):
             * 1. Hydrates `this.preview_aspect_ratio` and `this._hasRestoredAspectRatio = true` from
             *    `info.properties.preview_aspect_ratio` (or infers it from saved `previewer_width` /
             *    `previewer_height` when loading legacy templates that omitted `preview_aspect_ratio`).
             * 2. If `is_pinned === true`, collapses the canvas node to `[pinned_width, 54]` whilst
             *    strictly preserving the unpinned `previewer_width`, `previewer_height`, and floating
             *    window coordinates (`floating_x`, `floating_y`, `floating_width`, `floating_height`).
             * 3. If `is_pinned === false`, restores `[previewer_width, previewer_height]` respecting
             *    the restored aspect ratio and `viewport_custom` state.
             *
             * @param {Object} info - Serialised LiteGraph node representation.
             */
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                if (!this.properties) this.properties = {};
                this.properties.render_mode = (this.properties.render_mode === "mpv") ? "mpv" : "typesetting";
                if (this.id !== undefined && window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.updateRenderModeButtonUI === "function") {
                    window.PyxisNodePlayerManager.updateRenderModeButtonUI(String(this.id), this.properties.render_mode);
                }

                const savedAspect = Number(this.properties.preview_aspect_ratio);
                if (savedAspect > 0.1 && isFinite(savedAspect)) {
                    this.preview_aspect_ratio = savedAspect;
                    this._hasRestoredAspectRatio = true;
                } else {
                    const candidateW = Number(this.properties.previewer_width) || ((info && Array.isArray(info.size)) ? Number(info.size[0]) : 0);
                    const candidateH = Number(this.properties.previewer_height) || ((info && Array.isArray(info.size)) ? Number(info.size[1]) : 0);
                    if (candidateW >= 200 && candidateH >= 140) {
                        const inferredAspect = Math.max(100, candidateW - 20) / Math.max(40, candidateH - 124);
                        if (inferredAspect > 0.1 && isFinite(inferredAspect)) {
                            this.preview_aspect_ratio = inferredAspect;
                            this.properties.preview_aspect_ratio = inferredAspect;
                            this._hasRestoredAspectRatio = true;
                        }
                    }
                }

                const isPinned = Boolean((this.properties && this.properties.is_pinned) || (info && info.flags && info.flags.pinned));
                if (isPinned) {
                    this.properties.is_pinned = true;
                    const minSz = (typeof this.computeSize === 'function') ? this.computeSize() : [270, 54];
                    const minW = minSz ? minSz[0] : 270;
                    const savedPinnedW = (this.properties && this.properties.pinned_width)
                        ? Number(this.properties.pinned_width)
                        : ((info && Array.isArray(info.size) && info.size[0] > 0 && info.size[1] <= 60) ? Number(info.size[0]) : minW);
                    const w = (savedPinnedW >= minW) ? savedPinnedW : minW;
                    this.properties.pinned_width = w;

                    // Ensure unpinned dimensions remain valid (>= 140px height) for future unpinning.
                    const curAspect = getNodePreviewAspectRatio(this);
                    const dynMinW = getDynamicMinPreviewWidth(curAspect);
                    const unpinnedW = (Number(this.properties.previewer_width) >= dynMinW)
                        ? Number(this.properties.previewer_width)
                        : Math.max(dynMinW, 520);
                    const unpinnedH = (Number(this.properties.previewer_height) >= 140)
                        ? Number(this.properties.previewer_height)
                        : calculatePrevisualizadorNodeHeight(unpinnedW, curAspect);
                    this.properties.previewer_width = unpinnedW;
                    this.properties.previewer_height = unpinnedH;

                    this.size = [w, 54];
                    this.lastW = w;
                    this.lastH = 54;
                    return;
                }
                const isCustomZoom = Boolean(this.properties && this.properties.viewport_custom);
                const curAspect = getNodePreviewAspectRatio(this);
                const dynMinW = getDynamicMinPreviewWidth(curAspect);
                let w = (this.properties && this.properties.previewer_width)
                    ? Math.max(dynMinW, Number(this.properties.previewer_width))
                    : ((info && Array.isArray(info.size) && info.size[0] > 0) ? Math.max(dynMinW, Number(info.size[0])) : 520);
                
                let h;
                if (isCustomZoom && this.properties && this.properties.previewer_height && Number(this.properties.previewer_height) >= 140) {
                    h = Number(this.properties.previewer_height);
                } else if (isCustomZoom && info && Array.isArray(info.size) && Number(info.size[1]) >= 140) {
                    h = Number(info.size[1]);
                } else {
                    h = calculatePrevisualizadorNodeHeight(w, curAspect);
                }
                this.size = [w, h];
                this.lastW = w;
                this.lastH = h;
                if (!this.properties) this.properties = {};
                this.properties.previewer_width = w;
                this.properties.previewer_height = h;
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                if (this.widgets && this.widgets.length >= 1) {
                    this.widgets[0].y = 14; this.widgets[0].last_y = 14;
                }
                if (this.inputs && this.inputs[0]) {
                    this.inputs[0].label = " ";
                    this.inputs[0].pos = [10, 23];
                }

                // Draw Previewer title-bar output tab strip (3px glow line -> 22px browser tabs on hover)
                const entries = resolvePreviewerOutputEntries(this);
                const ts = this._pyxis_tab_strip_state || (this._pyxis_tab_strip_state = {
                    hoverProgress: 0, isHovered: false, hoveredTabIdx: -1, hoveredToggleIdx: -1,
                    scrollOffset: 0, soloBackup: null, tabRects: [], zoneRect: null, lastAnimTime: 0
                });
                ts.tabRects = [];
                if (!entries.length) {
                    ts.zoneRect = null;
                    return;
                }

                const titleText = (window.PyxisI18n && typeof window.PyxisI18n.getNodeTitle === "function")
                    ? String(window.PyxisI18n.getNodeTitle(this) || this.title || "Previewer")
                    : String(this.title || "Previewer");
                ctx.save();
                ctx.font = "bold 14px Arial, sans-serif";
                const titleW = ctx.measureText(titleText).width;
                // Reserve bullet dot + translated title text + padding so tabs never overlap "Previsualizador"
                const leftX = Math.max(118, 30 + titleW + 18);
                const rightX = (this.size[0] || 270) - 34;
                const availW = rightX - leftX;
                if (availW < 36) {
                    ts.zoneRect = null;
                    ctx.restore();
                    return;
                }

                const now = (typeof performance !== "undefined" && typeof performance.now === "function") ? performance.now() : Date.now();
                const dt = ts.lastAnimTime ? Math.min(80, Math.max(0, now - ts.lastAnimTime)) : 16;
                ts.lastAnimTime = now;
                const targetP = ts.isHovered ? 1 : 0;
                const reduced = Boolean(window.pyxisReducedAnimations);
                const animMs = reduced ? 100 : 220;
                if (Math.abs(ts.hoverProgress - targetP) > 0.005) {
                    const step = dt / animMs;
                    ts.hoverProgress = targetP > ts.hoverProgress
                        ? Math.min(1, ts.hoverProgress + step)
                        : Math.max(0, ts.hoverProgress - step);
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                } else {
                    ts.hoverProgress = targetP;
                }

                const eased = 1 - Math.pow(1 - ts.hoverProgress, 3);
                const tabH = 3 + 19 * eased;
                const baseLineY = -1;
                const tabY = baseLineY - tabH;
                const gap = 3;
                const n = entries.length;

                // Browser-style adaptive tab sizing (Chrome / VS Code):
                // Fit all tabs at IDEAL_W (104px) when possible; compress uniformly down to MIN_W (48px);
                // only scroll horizontally if even MIN_W exceeds available title bar width.
                const IDEAL_TAB_W = 104;
                const MIN_TAB_W = 48;
                const idealTotal = n * IDEAL_TAB_W + Math.max(0, n - 1) * gap;
                let tabW = IDEAL_TAB_W;
                if (idealTotal > availW) {
                    tabW = Math.max(MIN_TAB_W, (availW - Math.max(0, n - 1) * gap) / n);
                }
                const totalContentW = n * tabW + Math.max(0, n - 1) * gap;
                const hasOverflow = totalContentW > availW + 1;
                const arrowW = hasOverflow ? 14 : 0;
                const clipLeft = leftX + arrowW;
                const clipW = Math.max(20, availW - arrowW * 2);
                const maxScroll = Math.max(0, totalContentW - clipW);
                ts.scrollOffset = Math.max(0, Math.min(maxScroll, ts.scrollOffset || 0));
                ts.maxScroll = maxScroll;
                ts.hasOverflow = hasOverflow;
                ts.leftArrowRect = hasOverflow ? { x: leftX, y: -26, w: arrowW, h: 25 } : null;
                ts.rightArrowRect = hasOverflow ? { x: rightX - arrowW, y: -26, w: arrowW, h: 25 } : null;
                ts.zoneRect = { x: leftX, y: -28, w: Math.min(availW, totalContentW + arrowW * 2), h: 28 };

                ctx.save();
                ctx.beginPath();
                ctx.rect(clipLeft, -29, clipW, 29);
                ctx.clip();

                if (eased < 0.05) {
                    // Ultra-thin 3px segmented glow strip matching exact expanded tab width & X positions
                    for (let i = 0; i < n; i++) {
                        const en = entries[i];
                        const sx = clipLeft + i * (tabW + gap) - ts.scrollOffset;
                        if (sx + tabW < clipLeft - 2 || sx > clipLeft + clipW + 2) continue;
                        ctx.save();
                        ctx.shadowOffsetX = 0;
                        ctx.shadowOffsetY = 0;
                        if (en.enabled) {
                            ctx.shadowColor = en.color;
                            ctx.shadowBlur = 6;
                            ctx.globalAlpha = 0.92;
                        } else {
                            ctx.shadowBlur = 0;
                            ctx.globalAlpha = 0.24;
                        }
                        ctx.fillStyle = en.color;
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, sx, tabY, tabW, tabH, 1.5);
                        ctx.fill();
                        ctx.restore();
                        ts.tabRects.push({ key: en.key, x: sx, y: -26, w: tabW, h: 25 });
                    }
                } else {
                    // Expanded browser-style tabs rising directly from their matching 3px bar
                    const panelBg = (typeof getComputedStyle === "function" && typeof document !== "undefined" && document.documentElement)
                        ? (getComputedStyle(document.documentElement).getPropertyValue("--bg-panel").trim() || "rgba(15, 18, 28, 0.92)")
                        : "rgba(15, 18, 28, 0.92)";
                    for (let i = 0; i < n; i++) {
                        const en = entries[i];
                        const tx = clipLeft + i * (tabW + gap) - ts.scrollOffset;
                        if (tx + tabW < clipLeft - 2 || tx > clipLeft + clipW + 2) continue;
                        const isHov = (ts.hoveredTabIdx === i);

                        ctx.save();
                        ctx.shadowOffsetX = 0;
                        ctx.shadowOffsetY = 0;
                        // Tab body (top rounded, flat bottom)
                        ctx.beginPath();
                        const r = Math.min(5, tabH * 0.4);
                        ctx.moveTo(tx, baseLineY);
                        ctx.lineTo(tx, tabY + r);
                        ctx.quadraticCurveTo(tx, tabY, tx + r, tabY);
                        ctx.lineTo(tx + tabW - r, tabY);
                        ctx.quadraticCurveTo(tx + tabW, tabY, tx + tabW, tabY + r);
                        ctx.lineTo(tx + tabW, baseLineY);
                        ctx.closePath();

                        // 4-level intensity ramp matching enabled x hover:
                        // 1: ON + hover (1.0), 2: ON (0.7), 3: OFF + hover (0.5), 4: OFF (0.3)
                        const borderLevel = en.enabled ? (isHov ? 1.0 : 0.7) : (isHov ? 0.5 : 0.3);

                        // Outer centered neon glow rendered before the fill so it never washes over the interior
                        if (en.enabled && eased > 0.6) {
                            ctx.save();
                            ctx.lineWidth = isHov ? 1.5 : 1.25;
                            ctx.strokeStyle = en.color;
                            ctx.globalAlpha = (isHov ? 0.65 : 0.30) * eased;
                            ctx.shadowColor = en.color;
                            ctx.shadowBlur = isHov ? 7 : 3;
                            ctx.stroke();
                            ctx.restore();
                        }

                        ctx.shadowBlur = 0;
                        ctx.shadowColor = "transparent";
                        ctx.fillStyle = panelBg;
                        ctx.globalAlpha = Math.min(0.96, 0.78 + 0.18 * eased);
                        ctx.fill();

                        ctx.lineWidth = isHov ? 1.5 : 1.25;
                        ctx.strokeStyle = en.color;
                        ctx.globalAlpha = borderLevel * (0.85 + 0.15 * eased);
                        ctx.stroke();
                        ctx.restore();

                        if (eased > 0.35) {
                            const textAlpha = Math.min(1, (eased - 0.35) / 0.5);
                            const compact = tabW < 72;
                            const badgeW = compact ? 8 : 24;
                            const badgeH = compact ? 8 : 13;
                            const badgeX = tx + tabW - badgeW - 5;
                            const badgeY = tabY + (tabH - badgeH) * 0.5;
                            const labelMaxW = Math.max(8, badgeX - (tx + 5) - 3);

                            const badgeLevel = en.enabled ? (isHov ? 1.0 : 0.7) : (isHov ? 0.65 : 0.45);
                            ctx.save();
                            ctx.globalAlpha = textAlpha;
                            ctx.font = compact ? "600 9.5px Consolas, monospace" : "600 10px Consolas, monospace";
                            ctx.fillStyle = en.enabled ? (isHov ? "#ffffff" : "#cbd5e1") : (isHov ? "#94a3b8" : "#64748b");
                            ctx.textAlign = "left";
                            ctx.textBaseline = "middle";
                            let lbl = en.label;
                            if (ctx.measureText(lbl).width > labelMaxW) {
                                while (lbl.length > 1 && ctx.measureText(lbl + "...").width > labelMaxW) {
                                    lbl = lbl.slice(0, -1);
                                }
                                lbl = lbl + "...";
                            }
                            ctx.fillText(lbl, tx + 5, tabY + tabH * 0.5 + 0.5);

                            if (compact) {
                                // Compact status dot when tabs are squeezed narrow
                                ctx.beginPath();
                                ctx.arc(badgeX + badgeW * 0.5, badgeY + badgeH * 0.5, 3.2, 0, Math.PI * 2);
                                if (en.enabled) {
                                    ctx.fillStyle = en.color;
                                    ctx.fill();
                                } else {
                                    ctx.strokeStyle = "#64748b";
                                    ctx.lineWidth = 1.2;
                                    ctx.stroke();
                                }
                            } else {
                                // Crisp ON/OFF status badge (whole tab is clickable)
                                ctx.fillStyle = en.enabled ? en.color : "rgba(18, 22, 31, 0.92)";
                                ctx.globalAlpha = en.enabled ? textAlpha * (isHov ? 0.24 : 0.14) : textAlpha * 0.92;
                                window.PyxisUICanvasKit.traceRoundedRect(ctx, badgeX, badgeY, badgeW, badgeH, 4);
                                ctx.fill();
                                ctx.globalAlpha = textAlpha * badgeLevel;
                                ctx.strokeStyle = en.enabled ? en.color : "#64748b";
                                ctx.lineWidth = 1;
                                ctx.stroke();

                                ctx.globalAlpha = textAlpha * badgeLevel;
                                ctx.font = "bold 8.5px Consolas, monospace";
                                ctx.fillStyle = en.enabled ? en.color : "#94a3b8";
                                ctx.textAlign = "center";
                                ctx.textBaseline = "middle";
                                ctx.fillText(en.enabled ? "ON" : "OFF", badgeX + badgeW * 0.5, badgeY + badgeH * 0.5 + 0.5);
                            }
                            ctx.restore();
                        }

                        ts.tabRects.push({ key: en.key, label: en.label, enabled: en.enabled, x: tx, y: tabY, w: tabW, h: tabH });
                    }
                }
                ctx.restore();

                // Overflow chevron scroll buttons when tabs exceed bar even at MIN_TAB_W
                if (hasOverflow && eased > 0.25) {
                    const arrowAlpha = Math.min(1, (eased - 0.25) / 0.5);
                    ctx.save();
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.globalAlpha = ts.scrollOffset > 0 ? arrowAlpha : arrowAlpha * 0.25;
                    ctx.fillStyle = "#e2e8f0";
                    ctx.fillText("<", leftX + arrowW * 0.5, tabY + tabH * 0.5 + 0.5);
                    ctx.globalAlpha = ts.scrollOffset < maxScroll ? arrowAlpha : arrowAlpha * 0.25;
                    ctx.fillText(">", rightX - arrowW * 0.5, tabY + tabH * 0.5 + 0.5);
                    ctx.restore();
                }

                ctx.restore();
            };

            const oldPreviewMouseMove = node.onMouseMove;
            node.onMouseMove = function(e, pos) {
                if (oldPreviewMouseMove && oldPreviewMouseMove.apply(this, arguments)) return true;
                if (this.flags && this.flags.collapsed) return;
                const ts = this._pyxis_tab_strip_state;
                if (!ts) return;
                const zr = ts.zoneRect;
                const inZone = Boolean(zr && pos[0] >= zr.x && pos[0] <= zr.x + zr.w && pos[1] >= zr.y && pos[1] <= zr.y + zr.h);
                let hovIdx = -1;
                if (inZone && ts.tabRects) {
                    for (let i = 0; i < ts.tabRects.length; i++) {
                        const r = ts.tabRects[i];
                        if (pos[0] >= r.x && pos[0] <= r.x + r.w && pos[1] >= -28 && pos[1] <= 0) {
                            hovIdx = i;
                            break;
                        }
                    }
                }
                if (ts.isHovered !== inZone || ts.hoveredTabIdx !== hovIdx) {
                    ts.isHovered = inZone;
                    ts.hoveredTabIdx = hovIdx;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
            };

            const oldPreviewMouseLeave = node.onMouseLeave;
            node.onMouseLeave = function() {
                if (oldPreviewMouseLeave) oldPreviewMouseLeave.apply(this, arguments);
                const ts = this._pyxis_tab_strip_state;
                if (ts && (ts.isHovered || ts.hoveredTabIdx !== -1)) {
                    ts.isHovered = false;
                    ts.hoveredTabIdx = -1;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
            };

            const oldPreviewMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, pos) {
                if (this.flags && this.flags.collapsed) {
                    return oldPreviewMouseDown ? oldPreviewMouseDown.apply(this, arguments) : false;
                }
                const ts = this._pyxis_tab_strip_state;
                if (ts && ts.zoneRect) {
                    const zr = ts.zoneRect;
                    if (pos[0] >= zr.x && pos[0] <= zr.x + zr.w && pos[1] >= zr.y && pos[1] <= zr.y + zr.h) {
                        if (ts.leftArrowRect && pos[0] >= ts.leftArrowRect.x && pos[0] <= ts.leftArrowRect.x + ts.leftArrowRect.w) {
                            ts.scrollOffset = Math.max(0, (ts.scrollOffset || 0) - 96);
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                            return true;
                        }
                        if (ts.rightArrowRect && pos[0] >= ts.rightArrowRect.x && pos[0] <= ts.rightArrowRect.x + ts.rightArrowRect.w) {
                            ts.scrollOffset = Math.min(ts.maxScroll || 0, (ts.scrollOffset || 0) + 96);
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                            return true;
                        }
                        for (let i = 0; i < (ts.tabRects || []).length; i++) {
                            const r = ts.tabRects[i];
                            if (pos[0] >= r.x && pos[0] <= r.x + r.w && pos[1] >= -28 && pos[1] <= 0) {
                                togglePreviewerOutputKey(this, r.key, Boolean(e && e.altKey));
                                return true;
                            }
                        }
                        return true;
                    }
                }
                return oldPreviewMouseDown ? oldPreviewMouseDown.apply(this, arguments) : false;
            };

            const oldPreviewConnChange = node.onConnectionsChange;
            node.onConnectionsChange = function() {
                if (oldPreviewConnChange) oldPreviewConnChange.apply(this, arguments);
                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function" && this.id !== undefined) {
                    window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(null, this.id);
                }
            };

            const oldPreviewPropChanged = node.onPropertyChanged;
            node.onPropertyChanged = function(name) {
                if (oldPreviewPropChanged) oldPreviewPropChanged.apply(this, arguments);
                if (name === "output_ids" && window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function" && this.id !== undefined) {
                    window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(null, this.id);
                }
            };
        }


        function resolvePreviewerOutputEntries(previewNode) {
            if (!previewNode) return [];
            const g = previewNode.graph || window.graph;
            const entries = [];
            const seenKeys = new Set();
            const disabled = (previewNode.properties && Array.isArray(previewNode.properties.disabled_outputs))
                ? previewNode.properties.disabled_outputs
                : [];
            const disabledSet = new Set(disabled);

            function getOutputSlotIndex(outNode) {
                if (!g || !g._nodes) return 0;
                const outs = g._nodes
                    .filter(n => n && (n.type === "System/Output" || n.type === "Output"))
                    .sort((a, b) => Number(a.id || 0) - Number(b.id || 0));
                const idx = outs.findIndex(n => n.id === outNode.id);
                return idx >= 0 ? idx : 0;
            }

            function getOutputLabel(outNode) {
                const props = (outNode && outNode.properties) || {};
                const qid = String(props.queue_id || props.output_id || "").trim();
                if (qid) return qid;
                const rawTitle = String((outNode && outNode.title) || "").trim();
                if (rawTitle && rawTitle.toLowerCase() !== "output") return rawTitle;
                return "#" + String(outNode.id);
            }

            function addOutputNode(outNode) {
                if (!outNode) return;
                const key = "node:" + String(outNode.id);
                if (seenKeys.has(key)) return;
                seenKeys.add(key);
                const slotIdx = getOutputSlotIndex(outNode);
                const color = (window.resolveOutputAccentColor)
                    ? window.resolveOutputAccentColor(outNode, slotIdx)
                    : "#2dd4bf";
                entries.push({
                    key: key,
                    node: outNode,
                    nodeId: outNode.id,
                    label: getOutputLabel(outNode),
                    color: color,
                    enabled: !disabledSet.has(key)
                });
            }

            function findOutputNodeByToken(tok) {
                if (!g || !g._nodes) return null;
                const clean = String(tok || "").trim();
                if (!clean) return null;
                const lower = clean.toLowerCase();
                for (let i = 0; i < g._nodes.length; i++) {
                    const n = g._nodes[i];
                    if (!n || (n.type !== "System/Output" && n.type !== "Output")) continue;
                    const props = n.properties || {};
                    if (String(n.id) === clean) return n;
                    if (props.queue_id && String(props.queue_id).trim().toLowerCase() === lower) return n;
                    if (props.output_id && String(props.output_id).trim().toLowerCase() === lower) return n;
                    const t = String(n.title || "").trim();
                    if (t && t.toLowerCase() !== "output" && t.toLowerCase() === lower) return n;
                }
                return null;
            }

            // Build reverse adjacency directly from g.links (SSOT) so empty inp.links=[]
            // on Concatenate/router nodes never drops upstream Output branches.
            const reverseAdj = new Map();
            function addEdge(targetId, originId) {
                if (targetId === undefined || targetId === null || originId === undefined || originId === null) return;
                const tKey = String(targetId);
                if (!reverseAdj.has(tKey)) reverseAdj.set(tKey, new Set());
                reverseAdj.get(tKey).add(originId);
            }
            if (g && g.links) {
                if (g.links instanceof Map) {
                    g.links.forEach((lk) => { if (lk) addEdge(lk.target_id, lk.origin_id); });
                } else {
                    const vals = Object.values(g.links);
                    for (let i = 0; i < vals.length; i++) {
                        if (vals[i]) addEdge(vals[i].target_id, vals[i].origin_id);
                    }
                }
            }
            const allNodesList = (g && g._nodes) ? g._nodes : [];
            for (let nIdx = 0; nIdx < allNodesList.length; nIdx++) {
                const nd = allNodesList[nIdx];
                if (!nd || !nd.inputs) continue;
                for (let i = 0; i < nd.inputs.length; i++) {
                    const inp = nd.inputs[i];
                    if (!inp) continue;
                    if (Array.isArray(inp.links) && inp.links.length > 0) {
                        for (let j = 0; j < inp.links.length; j++) {
                            const lk = g && g.links && g.links[inp.links[j]];
                            if (lk) addEdge(nd.id, lk.origin_id);
                        }
                    }
                    if (inp.link !== null && inp.link !== undefined) {
                        const lk = g && g.links && g.links[inp.link];
                        if (lk) addEdge(nd.id, lk.origin_id);
                    }
                }
            }

            const visited = new Set([String(previewNode.id)]);
            function traceUpstream(originId) {
                const key = String(originId);
                if (!g || visited.has(key)) return;
                visited.add(key);
                const target = (typeof g.getNodeById === "function") ? g.getNodeById(originId) : (g._nodes_by_id && g._nodes_by_id[originId]);
                if (!target) return;
                const nType = String(target.type || "").toLowerCase();
                if (nType.includes("output") || String(target.title || "").toLowerCase() === "output" || target.kind === "output") {
                    addOutputNode(target);
                    return;
                }
                const origins = reverseAdj.get(key);
                if (origins) {
                    origins.forEach((oid) => traceUpstream(oid));
                }
            }

            const rootOrigins = reverseAdj.get(String(previewNode.id));
            if (rootOrigins) {
                rootOrigins.forEach((oid) => traceUpstream(oid));
            }

            const textIdsStr = String((previewNode.properties && previewNode.properties.output_ids) || "");
            if (textIdsStr.trim()) {
                const tokens = textIdsStr.split(/[,\s;]+/).map(s => s.trim()).filter(Boolean);
                for (let i = 0; i < tokens.length; i++) {
                    const tok = tokens[i];
                    if (tok.toLowerCase() === "all" || tok === "*") continue;
                    const matched = findOutputNodeByToken(tok);
                    if (matched) {
                        addOutputNode(matched);
                    } else {
                        const key = "token:" + tok;
                        if (!seenKeys.has(key)) {
                            seenKeys.add(key);
                            const color = (window.resolveOutputAccentColor)
                                ? window.resolveOutputAccentColor(null, entries.length)
                                : "#2dd4bf";
                            entries.push({
                                key: key,
                                node: null,
                                nodeId: null,
                                label: tok,
                                color: color,
                                enabled: !disabledSet.has(key)
                            });
                        }
                    }
                }
            }

            // Deterministic browser tab ordering matching Queue Order, then node ID
            entries.sort((a, b) => {
                const qa = a.node && a.node.properties ? (Number(a.node.properties.queue_order) || 0) : 9999;
                const qb = b.node && b.node.properties ? (Number(b.node.properties.queue_order) || 0) : 9999;
                if (qa !== qb) return qa - qb;
                return Number(a.nodeId || 0) - Number(b.nodeId || 0);
            });

            return entries;
        }

        function togglePreviewerOutputKey(previewNode, key, isSolo) {
            if (!previewNode || !key) return;
            if (!previewNode.properties) previewNode.properties = {};
            if (!Array.isArray(previewNode.properties.disabled_outputs)) {
                previewNode.properties.disabled_outputs = [];
            }
            const entries = resolvePreviewerOutputEntries(previewNode);
            const ts = previewNode._pyxis_tab_strip_state || (previewNode._pyxis_tab_strip_state = {});
            let disabled = new Set(previewNode.properties.disabled_outputs);

            if (isSolo) {
                const enabledKeys = entries.filter(e => !disabled.has(e.key)).map(e => e.key);
                if (enabledKeys.length === 1 && enabledKeys[0] === key && Array.isArray(ts.soloBackup)) {
                    disabled = new Set(ts.soloBackup);
                    ts.soloBackup = null;
                } else {
                    ts.soloBackup = Array.from(disabled);
                    disabled = new Set(entries.map(e => e.key).filter(k => k !== key));
                }
            } else {
                ts.soloBackup = null;
                if (disabled.has(key)) disabled.delete(key);
                else disabled.add(key);
            }

            previewNode.properties.disabled_outputs = Array.from(disabled);
            if (window.PyxisUINodeLifecycle && typeof window.PyxisUINodeLifecycle.commitNodeState === "function") {
                window.PyxisUINodeLifecycle.commitNodeState(previewNode, { resize: false, undoTag: "toggle_previewer_output_tab", saveDelay: 50 });
            } else if (window.__pyxis_schedule_save) {
                window.__pyxis_schedule_save(50);
            }
            if (previewNode.setDirtyCanvas) previewNode.setDirtyCanvas(true, true);
            if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncFloatingHeaderTabs === "function" && previewNode.id !== undefined) {
                window.PyxisNodePlayerManager.syncFloatingHeaderTabs(String(previewNode.id));
            }
        }

        window.resolvePreviewerOutputEntries = resolvePreviewerOutputEntries;
        window.togglePreviewerOutputKey = togglePreviewerOutputKey;

        function setupOutputNode(node) {
            if (!node.properties) node.properties = {};
            node.properties.apply_to = normalizeOutputApplyTo(node.properties.apply_to);
            if (node.properties.queue_id === undefined) node.properties.queue_id = "";
            if (node.properties.queue_order === undefined) node.properties.queue_order = "";
            if (node.properties.origin_align === undefined) node.properties.origin_align = 5;
            if (node.properties.enabled === undefined) node.properties.enabled = true;
            if (node.properties.tree_folded === undefined) node.properties.tree_folded = false;

            node.widgets_up = true;
            node._hovered_align_point = null;
            node._pyxis_last_drag_pos = null;
            node._gen_switch_anim = node.properties.enabled ? 1 : 0;
            node._gen_switch_bounds = null;
            node._fold_badge_bounds = null;

            const ALIGN_POINTS = {
                7: { col: 0, row: 0, name: "Top-Left" },
                8: { col: 1, row: 0, name: "Top-Center" },
                9: { col: 2, row: 0, name: "Top-Right" },
                4: { col: 0, row: 1, name: "Mid-Left" },
                5: { col: 1, row: 1, name: "Center" },
                6: { col: 2, row: 1, name: "Mid-Right" },
                1: { col: 0, row: 2, name: "Bottom-Left" },
                2: { col: 1, row: 2, name: "Bottom-Center" },
                3: { col: 2, row: 2, name: "Bottom-Right" }
            };

            function getGridPointCoords(n, alignNum) {
                const info = ALIGN_POINTS[alignNum] || ALIGN_POINTS[5];
                const cx = (n.size[0] || 200) - 55;
                const cy = 82;
                const sp = 33;
                return {
                    x: cx + (info.col - 1) * sp,
                    y: cy + (info.row - 1) * sp,
                    align: alignNum,
                    name: info.name
                };
            }

            const reqInputs = [
                { name: "Loop / Domain", type: "loop", label: "Loop / Domain" },
                { name: "Layer", type: "data", label: "Layer" },
                { name: "Start Time", type: "data", label: "Start Time" },
                { name: "End Time", type: "data", label: "End Time" },
                { name: "Tags", type: "data", label: "Tags" },
                { name: "Return", type: "data", label: "Return" },
                { name: "Queue ID", type: "data", label: " " },
                { name: "Queue Order", type: "data", label: " " }
            ];

            node.computeSize = function() {
                let base_w = 224;
                let text_req_w = 0;
                const props = this.properties || node.properties || {};
                ["queue_id", "queue_order"].forEach(k => {
                    const val = String(props[k] || "");
                    if (val.length > 0) {
                        const tw = window.PyxisUICanvasKit.getExactTextWidth(val, "bold 11px Consolas, monospace");
                        if (tw > text_req_w) text_req_w = tw;
                    }
                });
                const rightReserve = window.PyxisUICanvasKit.getNodeRightReserve(this);
                const boxW = Math.max(75, Math.ceil(text_req_w + 28));
                return [Math.max(base_w, 22 + boxW + rightReserve), 214];
            };

            function updateSalidaInputs() {
                if (!node.inputs) node.inputs = [];
                reqInputs.forEach((req, idx) => {
                    if (idx >= node.inputs.length) {
                        node.addInput(req.name, req.type);
                    }
                    const inp = node.inputs[idx];
                    inp.name = req.name;
                    inp.type = req.type;
                    inp.label = req.label;
                });

                node.widgets = [];

                const curQueueId = String(node.properties.queue_id !== undefined ? node.properties.queue_id : "");
                const w1 = node.addWidget("text", "Queue ID", curQueueId, function(val) {
                    const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                    node.properties.queue_id = cleanVal;
                    window.PyxisUINodeLifecycle.commitNodeState(node, { saveDelay: 50 });
                    if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function") {
                        window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(node);
                    }
                });
                w1.property = "queue_id";
                w1.last_y = 145;
                w1.y = 145;
                setupSingleLineTextWidget(node, w1, "Queue ID", "queue_id");

                const curQueueOrder = String(node.properties.queue_order !== undefined ? node.properties.queue_order : "");
                const w2 = node.addWidget("text", "Queue Order", curQueueOrder, function(val) {
                    const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                    node.properties.queue_order = cleanVal;
                    window.PyxisUINodeLifecycle.commitNodeState(node, { saveDelay: 50 });
                });
                w2.property = "queue_order";
                w2.last_y = 168;
                w2.y = 168;
                setupSingleLineTextWidget(node, w2, "Queue Order", "queue_order");

                if (node.inputs.length >= 8) {
                    node.inputs[6].label = " ";
                    node.inputs[6].pos = [10, 154];
                    node.inputs[7].label = " ";
                    node.inputs[7].pos = [10, 177];
                }

                if (node.computeSize) {
                    node.size = node.computeSize();
                }
                if (node.setDirtyCanvas && node.graph) node.setDirtyCanvas(true, true);
            }

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                // Track dragging delta ONLY while the user is actively dragging this folded Output node
                if (this.pos) {
                    const gCanvas = (this.graph && this.graph.list_of_graphcanvas && this.graph.list_of_graphcanvas[0]) || (typeof LGraphCanvas !== "undefined" ? LGraphCanvas.active_canvas : null);
                    const isActivelyDragged = Boolean(
                        gCanvas && (gCanvas.node_dragged === this || (gCanvas.dragging_canvas === false && gCanvas.selected_nodes && gCanvas.selected_nodes[this.id] && gCanvas.node_dragged))
                    );
                    if (isActivelyDragged && this._pyxis_last_drag_pos && this.properties && this.properties.tree_folded) {
                        const ddx = this.pos[0] - this._pyxis_last_drag_pos[0];
                        const ddy = this.pos[1] - this._pyxis_last_drag_pos[1];
                        if ((Math.abs(ddx) > 0.01 || Math.abs(ddy) > 0.01) && window.PyxisTreeFoldManager) {
                            window.PyxisTreeFoldManager.translateExclusiveHiddenNodes(this, ddx, ddy);
                        }
                    }
                    this._pyxis_last_drag_pos = [this.pos[0], this.pos[1]];
                }

                if (this.widgets && this.widgets.length >= 2) {
                    this.widgets[0].y = 145;
                    this.widgets[0].last_y = 145;
                    this.widgets[1].y = 168;
                    this.widgets[1].last_y = 168;
                }

                if (this.inputs && this.inputs.length >= 8) {
                    this.inputs[6].label = " ";
                    this.inputs[6].pos = [10, 154];
                    this.inputs[7].label = " ";
                    this.inputs[7].pos = [10, 177];
                }

                const isEnabled = this.properties.enabled !== false;
                const isFolded = Boolean(this.properties.tree_folded);
                const upstreamCount = Number(this._pyxis_upstream_count || 0);
                const hiddenCount = Number(this._pyxis_folded_hidden_count || 0);

                // Stacked deck indicator on left edge when tree is folded
                if (isFolded) {
                    const accentHex = (typeof getComputedStyle === "function" && typeof document !== "undefined" && document.documentElement)
                        ? (getComputedStyle(document.documentElement).getPropertyValue("--accent-primary").trim() || "#2dd4bf")
                        : "#2dd4bf";
                    const cardH = Math.max(40, (this.size[1] || 214) - 16);
                    ctx.save();
                    ctx.lineWidth = 2;
                    ctx.strokeStyle = accentHex;
                    ctx.globalAlpha = 0.42;
                    ctx.beginPath();
                    ctx.moveTo(-4, 12);
                    ctx.quadraticCurveTo(-7, 12 + cardH * 0.5, -4, 12 + cardH - 8);
                    ctx.stroke();
                    ctx.globalAlpha = 0.20;
                    ctx.beginPath();
                    ctx.moveTo(-8, 18);
                    ctx.quadraticCurveTo(-11, 12 + cardH * 0.5, -8, 12 + cardH - 14);
                    ctx.stroke();
                    ctx.restore();
                }

                ctx.save();

                const applyTo = String(this.properties.apply_to || "Sel. Lines");
                let applyText = window.PyxisI18n ? (window.PyxisI18n.getOutputBadgeText ? window.PyxisI18n.getOutputBadgeText(applyTo) : window.PyxisI18n.getSalidaBadgeText(applyTo)) : "SEL.";
                if (!window.PyxisI18n) {
                    if (applyTo === "Style Lines") applyText = "STYLE";
                    else if (applyTo === "All Lines") applyText = "ALL";
                    else if (applyTo === "Sel. Lines") applyText = "SEL.";
                    else applyText = applyTo.toUpperCase();
                }

                ctx.font = "bold 10px monospace";
                const applyTextW = ctx.measureText(applyText).width;
                const applyBadgeW = Math.max(54, applyTextW + 14);
                const badgeH = 20;
                const applyBadgeX = this.size[0] - applyBadgeW - 8;
                const badgeY = -25;

                this._apply_badge_bounds = { x: applyBadgeX, y: badgeY, w: applyBadgeW, h: badgeH };

                window.PyxisUICanvasKit.drawHeaderBadge(ctx, this._apply_badge_bounds, applyText, {
                    bg: "rgba(18, 22, 31, 0.85)",
                    border: "#0ea5e9",
                    textColor: "#38bdf8",
                    font: "bold 10px monospace",
                    lineWidth: 1.2,
                    radius: 10,
                    baselineY: badgeY + 14
                });

                // Tree Fold capsule immediately to the left of the apply_to badge
                const foldAccent = (typeof getComputedStyle === "function" && typeof document !== "undefined" && document.documentElement)
                    ? (getComputedStyle(document.documentElement).getPropertyValue("--accent-primary").trim() || "#2dd4bf")
                    : "#2dd4bf";
                const countStr = isFolded ? String(hiddenCount > 0 ? hiddenCount : upstreamCount) : "";
                ctx.font = "bold 10px monospace";
                const foldW = isFolded ? Math.max(38, 22 + ctx.measureText(countStr).width + 6) : 22;
                const foldX = applyBadgeX - foldW - 6;
                this._fold_badge_bounds = { x: foldX, y: badgeY, w: foldW, h: badgeH };

                const nowPerf = (typeof performance !== "undefined" && typeof performance.now === "function") ? performance.now() : Date.now();
                const pulseActive = Boolean(this._pyxis_fold_pulse_until && this._pyxis_fold_pulse_until > nowPerf);
                if (pulseActive && this.setDirtyCanvas) {
                    this.setDirtyCanvas(true, false);
                }

                ctx.save();
                ctx.globalAlpha = upstreamCount === 0 && !isFolded ? 0.28 : 1;
                if (pulseActive) {
                    ctx.shadowColor = foldAccent;
                    ctx.shadowBlur = 10;
                }
                window.PyxisUICanvasKit.traceRoundedRect(ctx, foldX, badgeY, foldW, badgeH, 10);
                ctx.fillStyle = "rgba(18, 22, 31, 0.88)";
                ctx.fill();
                ctx.lineWidth = isFolded ? 1.4 : 1.1;
                ctx.strokeStyle = isFolded ? foldAccent : "rgba(148, 163, 184, 0.45)";
                ctx.stroke();

                // Geometric fold chevron icon
                const icX = foldX + 11;
                const icY = badgeY + badgeH * 0.5;
                ctx.strokeStyle = isFolded ? foldAccent : "#cbd5e1";
                ctx.lineWidth = 1.6;
                ctx.lineCap = "round";
                ctx.lineJoin = "round";
                ctx.beginPath();
                if (isFolded) {
                    ctx.moveTo(icX - 2.5, icY - 3.5);
                    ctx.lineTo(icX + 2, icY);
                    ctx.lineTo(icX - 2.5, icY + 3.5);
                } else {
                    ctx.moveTo(icX + 2.5, icY - 3.5);
                    ctx.lineTo(icX - 2, icY);
                    ctx.lineTo(icX + 2.5, icY + 3.5);
                }
                ctx.stroke();

                if (isFolded && countStr) {
                    ctx.font = "bold 10px monospace";
                    ctx.fillStyle = "#e2e8f0";
                    ctx.textAlign = "left";
                    ctx.textBaseline = "middle";
                    ctx.fillText(countStr, foldX + 19, badgeY + badgeH * 0.5 + 0.5);
                }
                ctx.restore();

                const cx = (this.size[0] || 200) - 55;
                const cy = 82;
                const sp = 33;

                ctx.save();
                ctx.strokeStyle = "rgba(255, 255, 255, 0.16)";
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                for (let r = 0; r < 3; r++) {
                    const y = cy + (r - 1) * sp;
                    ctx.moveTo(cx - sp, y);
                    ctx.lineTo(cx + sp, y);
                }
                for (let c = 0; c < 3; c++) {
                    const x = cx + (c - 1) * sp;
                    ctx.moveTo(x, cy - sp);
                    ctx.lineTo(x, cy + sp);
                }
                ctx.stroke();
                ctx.restore();

                const hoveredAlign = this._hovered_align_point;
                for (let a = 1; a <= 9; a++) {
                    const pt = getGridPointCoords(this, a);
                    ctx.save();
                    ctx.beginPath();
                    if (hoveredAlign === a) {
                        ctx.arc(pt.x, pt.y, 5.0, 0, Math.PI * 2);
                        ctx.fillStyle = "#FFFFFF";
                        ctx.shadowColor = "rgba(16, 185, 129, 0.95)";
                        ctx.shadowBlur = 10;
                        ctx.fill();
                    } else {
                        ctx.arc(pt.x, pt.y, 3.5, 0, Math.PI * 2);
                        ctx.fillStyle = "rgba(156, 163, 175, 0.65)";
                        ctx.shadowBlur = 0;
                        ctx.fill();
                    }
                    ctx.restore();
                }

                const activeAlign = Number(this.properties.origin_align || 5);
                const targetPt = getGridPointCoords(this, activeAlign);

                if (this._anim_ball_x === undefined || this._anim_ball_y === undefined || this._last_cx !== cx || this._last_cy !== cy) {
                    this._anim_ball_x = targetPt.x;
                    this._anim_ball_y = targetPt.y;
                    this._last_cx = cx;
                    this._last_cy = cy;
                } else {
                    const dx = targetPt.x - this._anim_ball_x;
                    const dy = targetPt.y - this._anim_ball_y;
                    if (Math.abs(dx) > 0.1 || Math.abs(dy) > 0.1) {
                        this._anim_ball_x += dx * 0.28;
                        this._anim_ball_y += dy * 0.28;
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                    } else {
                        this._anim_ball_x = targetPt.x;
                        this._anim_ball_y = targetPt.y;
                    }
                }

                const bx = this._anim_ball_x;
                const by = this._anim_ball_y;

                ctx.save();
                ctx.shadowColor = "transparent";
                ctx.shadowBlur = 0;
                const glowGrad = ctx.createRadialGradient(bx, by, 0, bx, by, 18);
                glowGrad.addColorStop(0, "rgba(34, 197, 94, 0.70)");
                glowGrad.addColorStop(0.40, "rgba(16, 185, 129, 0.30)");
                glowGrad.addColorStop(1, "rgba(16, 185, 129, 0)");
                ctx.fillStyle = glowGrad;
                ctx.beginPath();
                ctx.arc(bx, by, 18, 0, Math.PI * 2);
                ctx.fill();

                ctx.beginPath();
                ctx.arc(bx, by, 6.8, 0, Math.PI * 2);
                ctx.fillStyle = "#10B981";
                ctx.fill();

                ctx.lineWidth = 1.8;
                ctx.strokeStyle = "#F3F4F6";
                ctx.stroke();
                ctx.restore();

                ctx.save();
                ctx.font = "bold 10px sans-serif";
                ctx.fillStyle = "rgba(156, 163, 175, 0.75)";
                ctx.textAlign = "center";
                var alignLabel = window.PyxisI18n ? window.PyxisI18n.getAlignTitle() : "Align";
                ctx.fillText(alignLabel, cx, cy + sp + 15);
                ctx.restore();

                // Minimalist Line Generator ON/OFF pill switch in bottom-right free area
                if (typeof this._drawGeneratorSwitch === "function") {
                    this._drawGeneratorSwitch(ctx);
                }

                ctx.restore();
            };

            node._drawGeneratorSwitch = function(ctx) {
                const cx = (this.size[0] || 224) - 55;
                const isEnabled = this.properties && this.properties.enabled !== false;
                const swW = 32;
                const swH = 16;
                const swX = Math.round(cx - swW * 0.5);
                const swY = 160;
                this._gen_switch_bounds = { x: swX - 4, y: swY - 4, w: swW + 8, h: swH + 20 };

                const targetSw = isEnabled ? 1 : 0;
                if (this._gen_switch_anim === undefined) this._gen_switch_anim = targetSw;
                if (window.pyxisReducedAnimations) {
                    this._gen_switch_anim = targetSw;
                } else if (Math.abs(this._gen_switch_anim - targetSw) > 0.01) {
                    this._gen_switch_anim += (targetSw - this._gen_switch_anim) * 0.30;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                } else {
                    this._gen_switch_anim = targetSw;
                }

                const swAccent = "#10B981";
                ctx.save();
                window.PyxisUICanvasKit.traceRoundedRect(ctx, swX, swY, swW, swH, swH * 0.5);
                ctx.fillStyle = isEnabled ? "rgba(16, 185, 129, 0.35)" : "rgba(18, 22, 31, 0.90)";
                ctx.fill();
                ctx.lineWidth = 1.2;
                ctx.strokeStyle = isEnabled ? swAccent : "#475569";
                ctx.stroke();

                const knobX = swX + 8 + this._gen_switch_anim * (swW - 16);
                ctx.beginPath();
                ctx.arc(knobX, swY + swH * 0.5, 5.2, 0, Math.PI * 2);
                ctx.fillStyle = isEnabled ? "#ffffff" : "#94a3b8";
                ctx.fill();

                ctx.font = "bold 9px monospace";
                ctx.fillStyle = isEnabled ? "#a7f3d0" : "#94a3b8";
                ctx.textAlign = "center";
                ctx.textBaseline = "top";
                ctx.fillText(isEnabled ? "ON" : "OFF", cx, swY + swH + 4);
                ctx.restore();
            };

            const oldMouseMove = node.onMouseMove;
            node.onMouseMove = function(e, pos, canvas) {
                if (oldMouseMove && oldMouseMove.call(this, e, pos, canvas)) return true;
                if (this.flags && this.flags.collapsed) return;

                let closestAlign = null;
                let minDist = 15;
                for (let a = 1; a <= 9; a++) {
                    const pt = getGridPointCoords(this, a);
                    const dist = Math.hypot(pos[0] - pt.x, pos[1] - pt.y);
                    if (dist < minDist) {
                        minDist = dist;
                        closestAlign = a;
                    }
                }

                if (this._hovered_align_point !== closestAlign) {
                    this._hovered_align_point = closestAlign;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                }
            };

            const oldMouseLeave = node.onMouseLeave;
            node.onMouseLeave = function(e) {
                if (oldMouseLeave) oldMouseLeave.call(this, e);
                if (this._hovered_align_point !== null) {
                    this._hovered_align_point = null;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                }
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, pos, canvas) {
                if (oldMouseDown && oldMouseDown.call(this, e, pos, canvas)) return true;

                if (this._fold_badge_bounds) {
                    const fb = this._fold_badge_bounds;
                    if (pos[0] >= fb.x && pos[0] <= fb.x + fb.w &&
                        pos[1] >= fb.y && pos[1] <= fb.y + fb.h) {
                        if (window.PyxisTreeFoldManager && typeof window.PyxisTreeFoldManager.toggleOutputFold === "function") {
                            window.PyxisTreeFoldManager.toggleOutputFold(this);
                        }
                        return true;
                    }
                }

                if (this._gen_switch_bounds) {
                    const sb = this._gen_switch_bounds;
                    if (pos[0] >= sb.x && pos[0] <= sb.x + sb.w &&
                        pos[1] >= sb.y && pos[1] <= sb.y + sb.h) {
                        this.properties.enabled = (this.properties.enabled === false);
                        if (window.PyxisTreeFoldManager && typeof window.PyxisTreeFoldManager.recomputeVisibility === "function") {
                            window.PyxisTreeFoldManager.recomputeVisibility(this.graph || window.graph);
                        }
                        if (this.graph) this.graph.change();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "toggle_output_enabled", saveDelay: 50 });
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                        return true;
                    }
                }

                if (this._apply_badge_bounds) {
                    const b = this._apply_badge_bounds;
                    if (pos[0] >= b.x && pos[0] <= b.x + b.w &&
                        pos[1] >= b.y && pos[1] <= b.y + b.h) {

                        const modes = ["Sel. Lines", "Style Lines", "All Lines"];
                        const curMode = normalizeOutputApplyTo(this.properties.apply_to);
                        let idx = modes.indexOf(curMode);
                        if (idx === -1) idx = 0;
                        const nextIdx = (idx + 1) % modes.length;
                        this.properties.apply_to = modes[nextIdx];

                        if (this.graph) this.graph.change();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "change_output_apply_to", saveDelay: 50 });
                        if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function") {
                            window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(this);
                        }
                        return true;
                    }
                }

                let closestClick = null;
                let minClickDist = 16;
                for (let a = 1; a <= 9; a++) {
                    const pt = getGridPointCoords(this, a);
                    const dist = Math.hypot(pos[0] - pt.x, pos[1] - pt.y);
                    if (dist < minClickDist) {
                        minClickDist = dist;
                        closestClick = a;
                    }
                }

                if (closestClick !== null) {
                    if (this.properties.origin_align !== closestClick) {
                        this.properties.origin_align = closestClick;
                        if (this.graph) this.graph.change();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "change_origin_align", saveDelay: 50 });
                    }
                    return true;
                }
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                if (!this.properties) this.properties = {};
                this.properties.apply_to = normalizeOutputApplyTo(this.properties.apply_to);
                if (this.pos) {
                    this._pyxis_last_drag_pos = [this.pos[0], this.pos[1]];
                }
                updateSalidaInputs();
            };

            const oldPropChanged = node.onPropertyChanged;
            node.onPropertyChanged = function(name, value) {
                if (oldPropChanged) oldPropChanged.apply(this, arguments);
                if (name === "apply_to") {
                    this.properties.apply_to = normalizeOutputApplyTo(value);
                }
                if (name === "apply_to" || name === "queue_id" || name === "output_id") {
                    if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function") {
                        window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(this);
                    }
                }
            };

            const oldConnChange = node.onConnectionsChange;
            node.onConnectionsChange = function() {
                if (oldConnChange) oldConnChange.apply(this, arguments);
                if (window.PyxisTreeFoldManager && typeof window.PyxisTreeFoldManager.recomputeVisibility === "function") {
                    window.PyxisTreeFoldManager.recomputeVisibility(this.graph);
                }
                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function") {
                    window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(this);
                }
            };

            const oldRemoved = node.onRemoved;
            node.onRemoved = function() {
                if (oldRemoved) oldRemoved.apply(this, arguments);
                if (window.PyxisTreeFoldManager && typeof window.PyxisTreeFoldManager.recomputeVisibility === "function") {
                    window.PyxisTreeFoldManager.recomputeVisibility(this.graph || window.graph, { clearAnims: true });
                }
                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange === "function") {
                    window.PyxisNodePlayerManager.syncPreviewWindowsForGraphChange(null);
                }
            };

            updateSalidaInputs();
        }

        window.setupSalidaNode = setupOutputNode;
        window.setupOutputNode = setupOutputNode;
        window.setupPrevisualizadorNode = setupPreviewerNode;
        window.setupPreviewerNode = setupPreviewerNode;


