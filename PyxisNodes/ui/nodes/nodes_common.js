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
 * @file nodes_common.js
 * @description Core node infrastructure, dynamic mode routing, inline text widgets, and LiteGraph node registration.
 * @module PyxisNodesCommon
 * @author Pyxis Effector Team
 * @license GPL-3.0-or-later
 */

        function isFilePathPropOrVal(propKey, val) {
            return window.PyxisUICanvasKit.isFilePathPropOrVal(propKey, val);
        }

        function isCompactTextPropOrVal(propKey, val) {
            return window.PyxisUICanvasKit.isCompactTextPropOrVal(propKey, val);
        }

        function getExactTextWidth(text, font) {
            return window.PyxisUICanvasKit.getExactTextWidth(text, font);
        }

        function formatPathForDisplay(val, maxPxWidth, font) {
            return window.PyxisUICanvasKit.formatPathForDisplay(val, maxPxWidth, font);
        }

        function getNodeRightReserve(node) {
            return window.PyxisUICanvasKit.getNodeRightReserve(node);
        }

        function getInlineBoxWidth(node, widget, titleName, propertyName, width) {
            if (widget && widget._boxW !== undefined) {
                return widget._boxW;
            }
            const propKey = propertyName || (widget ? widget.property : null);
            const curVal = String((node && node.properties && propKey && node.properties[propKey] !== undefined)
                ? node.properties[propKey]
                : (widget && widget.value !== undefined ? widget.value : ""));
            const nodeW = (node && node.size && node.size[0]) ? node.size[0] : (width || 200);

            const isFormatDinamico = node && (node.type === "Dynamic Format" || (node.title && String(node.title).includes("Format Din")));
            if (isFormatDinamico) {
                const rightReserve = (typeof getNodeRightReserve === "function") ? getNodeRightReserve(node) : 24;
                return Math.max(80, nodeW - 24 - rightReserve);
            }

            const isValueUnitNode = !!(node && (
                node.type === "String" || node.type === "Number" || node.type === "Número" || node.type === "Texto" ||
                (node.title && (node.title === "String" || node.title === "Number" || node.title === "Número" || node.title === "Texto"))
            ));
            if (isValueUnitNode) {
                const rightReserve = (typeof getNodeRightReserve === "function") ? getNodeRightReserve(node) : 24;
                const margin = (widget && widget._boxX !== undefined) ? widget._boxX : 28;
                return Math.max(65, nodeW - margin - rightReserve);
            }

            const isSalidaNode = !!(node && (node.title === "Output" || (node.type && String(node.type).includes("Output"))));
            const margin = isFormatDinamico ? 12 : 22;
            const rightReserve = getNodeRightReserve(node);

            const rawDisp = (widget ? widget.name : titleName) || "";
            let dispText = curVal.length > 0 ? curVal : ((window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(rawDisp) : rawDisp);
            const isPathProp = isFilePathPropOrVal(propKey, curVal);
            const isCompactProp = !isFormatDinamico && isCompactTextPropOrVal(propKey, curVal);
            const isAssdraw = typeof containsAssdrawDrawing === "function" && containsAssdrawDrawing(curVal);

            const minBoxW = isSalidaNode ? 75 : 65;
            let textWidth = 0;
            if (curVal.length > 0 && isPathProp) {
                const parts = curVal.replace(/\\/g, "/").split("/");
                dispText = ".../" + (parts[parts.length - 1] || curVal);
                textWidth = Math.min(65, getExactTextWidth(dispText, "bold 11px Consolas, monospace"));
            } else if (curVal.length > 0 && isCompactProp) {
                dispText = curVal.length > 10 ? (curVal.substring(0, 10) + "...") : curVal;
                textWidth = Math.min(65, getExactTextWidth(dispText, "bold 11px Consolas, monospace"));
            } else if (curVal.length > 0 && isAssdraw) {
                const targetW = (node && node.size && node.size[0] > 0) ? (node.size[0] - margin - rightReserve) : 260;
                textWidth = Math.max(minBoxW, targetW - 28);
            } else {
                textWidth = getExactTextWidth(dispText, "bold 11px Consolas, monospace");
            }

            const calcW = Math.max(minBoxW, Math.ceil(textWidth + 28));
            const isPreviewNode = !!(node && ((node.type && (String(node.type).toLowerCase().includes("preview") || String(node.type).toLowerCase().includes("previsualizador"))) || (node.title && String(node.title).toLowerCase().includes("previsualizador"))));
            if (isPreviewNode) {
                return Math.max(80, calcW);
            }
            const isImgNode = !!(node && (node.type === "IMG to Shape" || node.type === "Shape/IMG to Shape" || node.type === "IMG to pixels" || node.type === "Functions/IMG to pixels" || node.type === "Animation" || node.type === "Functions/Animation" || (node.title && (node.title.includes("IMG to") || node.title.includes("Animation")))));
            const numOutputs = (node && node.outputs) ? node.outputs.length : 0;
            const widgetRow = (widget && widget._visualRow !== undefined) ? widget._visualRow : 0;
            const rowHasOutput = (numOutputs > 0 && widgetRow < numOutputs);
            const effectiveRightReserve = rowHasOutput ? rightReserve : 18;
            const cardReserve = isImgNode ? (rightReserve + 150 + 35) : effectiveRightReserve;
            const maxW = Math.max(minBoxW, nodeW - margin - cardReserve);
            return Math.min(maxW, calcW);
        }

        function openInlineSingleLineEditor(node, widget, propertyName, titleName, event) {
            const existing = document.getElementById("pyxis-inline-text-editor");
            if (existing) {
                if (typeof existing._saveAndClose === "function") existing._saveAndClose();
                else existing.remove();
            }

            const canvas = LGraphCanvas.active_canvas;
            if (!canvas || !canvas.canvas) return;

            const propKey = propertyName || widget.property;
            const curVal = String((node.properties && propKey && node.properties[propKey] !== undefined)
                ? node.properties[propKey]
                : (widget.value !== undefined ? widget.value : ""));

            const drawY = (widget.last_y !== undefined) ? widget.last_y : ((widget.y !== undefined) ? widget.y : 11);
            const isFormatDinamico = node && (node.type === "Dynamic Format" || (node.title && String(node.title).includes("Format Din")));
            const margin = (widget && widget._boxX !== undefined) ? widget._boxX : (isFormatDinamico ? 12 : 22);
            const isSalidaNode = !!(node && (node.title === "Output" || (node.type && String(node.type).includes("Output"))));
            const textPadLeft = (widget && widget._boxX !== undefined) ? 6 : (isSalidaNode ? 6 : (isFormatDinamico ? 6 : 8));

            const rect = canvas.canvas.getBoundingClientRect();
            const scale = canvas.ds ? canvas.ds.scale : 1.0;
            const offset = canvas.ds ? canvas.ds.offset : [0, 0];

            const nodeW = (node && node.size && node.size[0]) ? node.size[0] : 200;
            const wWidth = getInlineBoxWidth(node, widget, titleName, propertyName, nodeW);
            const wHeight = 18;

            const halfStroke = 0.75 * scale;
            const screenX = rect.left + (node.pos[0] + margin + offset[0]) * scale - halfStroke;
            const screenY = rect.top + (node.pos[1] + drawY + offset[1]) * scale - halfStroke;
            const screenW = (wWidth * scale) + (1.5 * scale);
            const screenH = (wHeight * scale) + (1.5 * scale);

            if (widget) widget._is_inline_editing = true;
            if (canvas.draw) canvas.draw(true, true);

            const inputEl = document.createElement("input");
            inputEl.type = "text";
            inputEl.id = "pyxis-inline-text-editor";
            inputEl.name = "pyxis-inline-text-editor";
            inputEl.autocorrect = "off";
            inputEl.autocapitalize = "off";
            inputEl.value = curVal;
            const rawPlaceholder = (widget && widget._crossCol) ? "0" : (widget.name || titleName || "");
            inputEl.placeholder = (widget && widget._crossCol) ? "0" : ((window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(rawPlaceholder) : rawPlaceholder);
            
            inputEl.style.position = "fixed";
            inputEl.style.left = screenX + "px";
            inputEl.style.top = screenY + "px";
            inputEl.style.width = screenW + "px";
            inputEl.style.height = screenH + "px";
            inputEl.style.boxSizing = "border-box";
            inputEl.style.borderRadius = (5 * scale) + "px";
            inputEl.style.background = "#12161f";
            inputEl.style.border = (1.5 * scale) + "px solid #8b5cf6";
            inputEl.style.color = "#a7f3d0";
            inputEl.style.fontFamily = "Consolas, monospace";
            inputEl.style.fontSize = (11 * scale) + "px";
            inputEl.style.fontWeight = "bold";
            inputEl.style.letterSpacing = "0px";
            inputEl.style.fontFeatureSettings = "'liga' 0, 'calt' 0";
            inputEl.style.fontVariantLigatures = "none";
            inputEl.style.webkitFontSmoothing = "antialiased";
            inputEl.style.mozOsxFontSmoothing = "grayscale";
            inputEl.style.textRendering = "optimizeLegibility";
            inputEl.style.margin = "0";
            
            const padLeftPx = Math.max(0, (textPadLeft - 1.5) * scale);
            const padRightPx = Math.max(0, 4.5 * scale);
            inputEl.style.padding = `0px ${padRightPx}px 0px ${padLeftPx}px`;
            inputEl.style.lineHeight = (screenH - 3 * scale) + "px";
            inputEl.style.zIndex = "90000";
            inputEl.style.outline = "none";
            inputEl.style.boxShadow = "0 0 10px rgba(139, 92, 246, 0.6)";

            document.body.appendChild(inputEl);
            let isMounting = true;
            setTimeout(() => {
                isMounting = false;
                inputEl.focus();
                inputEl.setSelectionRange(0, inputEl.value.length);
            }, 30);

            inputEl.oninput = function() {
                const cleanVal = String(inputEl.value || "").replace(/[\r\n]+/g, " ");
                if (node.properties && propKey) node.properties[propKey] = cleanVal;
                if (widget) widget.value = cleanVal;

                if (typeof node.computeSize === "function") {
                    const minSz = node.computeSize();
                    const isVec2 = (window.PyxisUICanvasKit && typeof window.PyxisUICanvasKit.isVec2 === "function")
                        ? window.PyxisUICanvasKit.isVec2
                        : (v => Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2));
                    if (isVec2(minSz)) {
                        const isPreview = !!((node.type && (String(node.type).toLowerCase().includes("preview") || String(node.type).toLowerCase().includes("previsualizador"))) || (node.title && String(node.title).toLowerCase().includes("previsualizador")));
                        const isAnimNode = Boolean(
                            (node.type && (node.type === "Animation" || node.type === "Functions/Animation")) ||
                            (node.title && String(node.title).includes("Animation"))
                        );
                        if (isPreview && node.size) {
                            const keepW = Math.max(node.size[0] || 0, minSz[0]);
                            const keepH = node.size[1] || 330;
                            node.size = [keepW, keepH];

                            const pMgr = window.PyxisNodePlayerManager;
                            const p = (pMgr && pMgr.activePlayers && node.id !== undefined) ? pMgr.activePlayers[String(node.id)] : null;
                            if (p) {
                                p.lastW = keepW;
                                p.lastH = keepH;
                                const unscaledW = Math.max(100, keepW - 20);
                                const unscaledH = Math.max(100, keepH - 56);
                                if (p.wrapper && !p.isPinned) {
                                    p.wrapper.style.width = unscaledW + 'px';
                                    p.wrapper.style.height = unscaledH + 'px';
                                }
                                if (p.art && typeof p.art.resize === 'function') {
                                    try { p.art.resize(); } catch (e) {}
                                }
                                if (p.jassub && typeof p.jassub.resize === 'function') {
                                    try { p.jassub.resize(); } catch (e) {}
                                }
                                if (typeof p.applyTransform === 'function') {
                                    p.applyTransform();
                                }
                            }
                        } else if (isAnimNode || isVec2(node._customSize)) {
                            const curW = Math.max(
                                (isVec2(node._customSize) && node._customSize[0] > 0) ? node._customSize[0] : 0,
                                (node._manual_width !== undefined) ? node._manual_width : 0,
                                (isVec2(node.size) && node.size[0] > 0) ? node.size[0] : 0
                            );
                            const curH = Math.max(
                                (isVec2(node._customSize) && node._customSize[1] > 0) ? node._customSize[1] : 0,
                                (node._manual_height !== undefined) ? node._manual_height : 0,
                                (isVec2(node.size) && node.size[1] > 0) ? node.size[1] : 0
                            );
                            const finalW = Math.max(curW, minSz[0]);
                            const finalH = Math.max(curH, minSz[1]);
                            node.size = [finalW, finalH];
                            node._customSize = [finalW, finalH];
                            if (node._manual_width !== undefined) node._manual_width = finalW;
                            if (node._manual_height !== undefined) node._manual_height = finalH;
                        } else {
                            // Never shrink or reset a user-resized node while editing inline text; only grow if needed.
                            const curW = (isVec2(node.size) && node.size[0] > 0) ? node.size[0] : 0;
                            const curH = (isVec2(node.size) && node.size[1] > 0) ? node.size[1] : 0;
                            node.size = [Math.max(curW, minSz[0]), Math.max(curH, minSz[1])];
                        }
                    }
                }

                if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                if (canvas.draw) canvas.draw(true, true);

                const newRect = canvas.canvas.getBoundingClientRect();
                const newScale = canvas.ds ? canvas.ds.scale : 1.0;
                const newOffset = canvas.ds ? canvas.ds.offset : [0, 0];
                const newW = getInlineBoxWidth(node, widget, titleName, propertyName, (node.size && node.size[0]) ? node.size[0] : 200);

                const newHalfStroke = 0.75 * newScale;
                const newScreenX = newRect.left + (node.pos[0] + margin + newOffset[0]) * newScale - newHalfStroke;
                const newScreenY = newRect.top + (node.pos[1] + drawY + newOffset[1]) * newScale - newHalfStroke;
                const newScreenW = (newW * newScale) + (1.5 * newScale);
                const newScreenH = (18 * newScale) + (1.5 * newScale);

                inputEl.style.left = newScreenX + "px";
                inputEl.style.top = newScreenY + "px";
                inputEl.style.width = newScreenW + "px";
                inputEl.style.height = newScreenH + "px";
                inputEl.style.borderRadius = (5 * newScale) + "px";
                inputEl.style.border = (1.5 * newScale) + "px solid #8b5cf6";
                inputEl.style.fontSize = (11 * newScale) + "px";
                const curPadLeftPx = Math.max(0, (textPadLeft - 1.5) * newScale);
                const curPadRightPx = Math.max(0, 4.5 * newScale);
                inputEl.style.padding = `0px ${curPadRightPx}px 0px ${curPadLeftPx}px`;
                inputEl.style.lineHeight = (newScreenH - 3 * newScale) + "px";
            };

            inputEl.onkeyup = function() {};

            function saveAndClose() {
                if (widget) delete widget._is_inline_editing;
                const cleanVal = String(inputEl.value || "").replace(/[\r\n]+/g, " ");
                if (node.properties && propKey) node.properties[propKey] = cleanVal;
                widget.value = cleanVal;
                if (typeof node.computeSize === "function") {
                    const minSz = node.computeSize();
                    const isVec2 = (window.PyxisUICanvasKit && typeof window.PyxisUICanvasKit.isVec2 === "function")
                        ? window.PyxisUICanvasKit.isVec2
                        : (v => Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2));
                    if (isVec2(minSz)) {
                        const isPreview = !!((node.type && (String(node.type).toLowerCase().includes("preview") || String(node.type).toLowerCase().includes("previsualizador"))) || (node.title && String(node.title).toLowerCase().includes("previsualizador")));
                        const isAnimNode = Boolean(
                            (node.type && (node.type === "Animation" || node.type === "Functions/Animation")) ||
                            (node.title && String(node.title).includes("Animation"))
                        );
                        if (isPreview && node.size) {
                            const keepW = Math.max(node.size[0] || 0, minSz[0]);
                            const keepH = node.size[1] || 330;
                            node.size = [keepW, keepH];

                            const pMgr = window.PyxisNodePlayerManager;
                            const p = (pMgr && pMgr.activePlayers && node.id !== undefined) ? pMgr.activePlayers[String(node.id)] : null;
                            if (p) {
                                p.lastW = keepW;
                                p.lastH = keepH;
                                const unscaledW = Math.max(100, keepW - 20);
                                const unscaledH = Math.max(100, keepH - 56);
                                if (p.wrapper && !p.isPinned) {
                                    p.wrapper.style.width = unscaledW + 'px';
                                    p.wrapper.style.height = unscaledH + 'px';
                                }
                                if (p.art && typeof p.art.resize === 'function') {
                                    try { p.art.resize(); } catch (e) {}
                                }
                                if (p.jassub && typeof p.jassub.resize === 'function') {
                                    try { p.jassub.resize(); } catch (e) {}
                                }
                                if (typeof p.applyTransform === 'function') {
                                    p.applyTransform();
                                }
                            }
                        } else if (isAnimNode || isVec2(node._customSize)) {
                            const curW = Math.max(
                                (isVec2(node._customSize) && node._customSize[0] > 0) ? node._customSize[0] : 0,
                                (node._manual_width !== undefined) ? node._manual_width : 0,
                                (isVec2(node.size) && node.size[0] > 0) ? node.size[0] : 0
                            );
                            const curH = Math.max(
                                (isVec2(node._customSize) && node._customSize[1] > 0) ? node._customSize[1] : 0,
                                (node._manual_height !== undefined) ? node._manual_height : 0,
                                (isVec2(node.size) && node.size[1] > 0) ? node.size[1] : 0
                            );
                            const finalW = Math.max(curW, minSz[0]);
                            const finalH = Math.max(curH, minSz[1]);
                            node.size = [finalW, finalH];
                            node._customSize = [finalW, finalH];
                            if (node._manual_width !== undefined) node._manual_width = finalW;
                            if (node._manual_height !== undefined) node._manual_height = finalH;
                        } else {
                            // Never shrink or reset a user-resized node when committing inline text; only grow if needed.
                            const curW = (isVec2(node.size) && node.size[0] > 0) ? node.size[0] : 0;
                            const curH = (isVec2(node.size) && node.size[1] > 0) ? node.size[1] : 0;
                            node.size = [Math.max(curW, minSz[0]), Math.max(curH, minSz[1])];
                        }
                    }
                }
                if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                if (canvas.draw) canvas.draw(true, true);
                if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("inline-text-edit");
                if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                inputEl.onblur = null;
                inputEl.remove();
            }
            inputEl._saveAndClose = saveAndClose;

            inputEl.onkeydown = function(e) {
                if (e.key === "Enter") {
                    e.preventDefault();
                    e.stopPropagation();
                    saveAndClose();
                } else if (e.key === "Escape") {
                    e.preventDefault();
                    e.stopPropagation();
                    if (node.properties && propKey) node.properties[propKey] = curVal;
                    if (widget) {
                        widget.value = curVal;
                        delete widget._is_inline_editing;
                    }
                    if (typeof node.computeSize === "function" && !node._manual_width && !node._manual_height) {
                        const minSz = node.computeSize();
                        if (minSz && Array.isArray(minSz)) node.size = [minSz[0], minSz[1]];
                    }
                    inputEl.onblur = null;
                    inputEl.remove();
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                }
            };

            inputEl.onblur = function() {
                if (isMounting) {
                    inputEl.focus();
                    return;
                }
                saveAndClose();
            };
        }

        function setupSingleLineTextWidget(node, widget, titleName, propertyName) {
            if (!widget) return;

            widget.type = "custom";
            if (propertyName) widget.property = propertyName;

            widget.isPointInside = function(x, y, n) {
                const targetNode = n || node;
                const isFormatDinamico = targetNode && (targetNode.type === "Dynamic Format" || (targetNode.title && String(targetNode.title).includes("Format Din")));
                const margin = (widget._boxX !== undefined) ? widget._boxX : (isFormatDinamico ? 12 : 22);
                const nodeWidth = (targetNode && targetNode.size && targetNode.size[0]) ? targetNode.size[0] : 200;
                const wWidth = getInlineBoxWidth(targetNode, widget, titleName, propertyName, nodeWidth);
                const drawY = (widget.last_y !== undefined) ? widget.last_y : ((widget.y !== undefined) ? widget.y : 0);
                const wHeight = 18;
                return x >= margin && x <= margin + wWidth && y >= drawY && y <= drawY + wHeight;
            };

            widget.mouse = function(event, pos, node) {
                if (event.type === "mousedown" || event.type === "click") {
                    if (pos && widget.isPointInside && !widget.isPointInside(pos[0], pos[1], node)) {
                        return false;
                    }
                    const propKey = propertyName || widget.property;
                    openInlineSingleLineEditor(node, widget, propKey, titleName, event);
                    return true;
                }
            };

            widget.callback = function(value, canvas, node, pos, event) {
                const propKey = propertyName || widget.property;
                openInlineSingleLineEditor(node, widget, propKey, titleName, event);
            };

            widget.computeSize = function(width) {
                const wWidth = getInlineBoxWidth(node, widget, titleName, propertyName, width);
                return [wWidth + 22, 18];
            };

            widget.draw = function(ctx, node, width, y, height) {
                const drawY = (widget.last_y !== undefined) ? widget.last_y : ((widget.y !== undefined) ? widget.y : y);
                const propKey = propertyName || widget.property;
                const curVal = String((node.properties && propKey && node.properties[propKey] !== undefined)
                    ? node.properties[propKey]
                    : (widget.value !== undefined ? widget.value : ""));
                
                const isFormatDinamico = node && (node.type === "Dynamic Format" || (node.title && String(node.title).includes("Format Din")));
                const isSalidaNode = !!(node && (node.title === "Output" || (node.type && String(node.type).includes("Output"))));
                const margin = (widget._boxX !== undefined) ? widget._boxX : (isFormatDinamico ? 12 : 22);
                const wWidth = getInlineBoxWidth(node, widget, titleName, propertyName, width);
                const rawDisp = widget.name || titleName || "";
                let dispText = curVal.length > 0 ? curVal : (widget._crossCol ? "0" : ((window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(rawDisp) : rawDisp));

                if (curVal.length > 0 && isFilePathPropOrVal(propKey, curVal)) {
                    dispText = formatPathForDisplay(curVal, wWidth - 16, "bold 11px Consolas, monospace");
                } else if (curVal.length > 0 && !isFormatDinamico && isCompactTextPropOrVal(propKey, curVal)) {
                    dispText = curVal.length > 10 ? (curVal.substring(0, 10) + "...") : curVal;
                }

                const wHeight = 18;
                widget._boxH = wHeight;
                const borderRadius = 5;

                ctx.save();
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = "#8b5cf6";
                ctx.lineWidth = 1.5;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, margin, drawY, wWidth, wHeight, borderRadius);
                ctx.fill();
                if (!widget._is_inline_editing) {
                    ctx.stroke();
                }

                window.PyxisUICanvasKit.traceRoundedRect(ctx, margin + 2, drawY + 2, wWidth - 4, wHeight - 4, Math.max(4, borderRadius - 2));
                ctx.clip();

                if (!widget._is_inline_editing) {
                    ctx.fillStyle = curVal.length > 0 ? "#a7f3d0" : "#64748b";
                    ctx.font = "bold 11px Consolas, monospace";
                    ctx.textAlign = "left";

                    const textPadLeft = (widget._boxX !== undefined) ? 6 : (isSalidaNode ? 6 : (isFormatDinamico ? 6 : 8));
                    ctx.fillText(dispText, margin + textPadLeft, drawY + 13);
                }
                ctx.restore();
            };
        }

        const ORDER_MODES_MULTI_CONCENTRIC = [
            { full: "normal", short: "Normal", i18nKey: "nodes.modes.order_concentric.normal" },
            { full: "invert", short: "Invert", i18nKey: "nodes.modes.order_concentric.invert" },
            { full: "odd_even", short: "Odd/Even", i18nKey: "nodes.modes.order.odd_even" },
            { full: "rand", short: "Rand", i18nKey: "nodes.modes.order.rand" }
        ];

        const ORDER_MODES_MULTI_STRIPES = [
            { full: "79", short: "79 (TL->BR)", i18nKey: "nodes.modes.order_stripes.79" },
            { full: "31", short: "31 (BR->TL)", i18nKey: "nodes.modes.order_stripes.31" },
            { full: "5", short: "5 (Center)", i18nKey: "nodes.modes.order_stripes.5" },
            { full: "-5", short: "-5 (Edges)", i18nKey: "nodes.modes.order_stripes.neg5" },
            { full: "odd_even", short: "Odd/Even", i18nKey: "nodes.modes.order.odd_even" },
            { full: "rand", short: "Rand", i18nKey: "nodes.modes.order.rand" }
        ];

        const ORDER_MODES_MULTI_BORDER = [
            { full: "normal", short: "Normal", i18nKey: "nodes.modes.order_border.normal" },
            { full: "invert", short: "Invert", i18nKey: "nodes.modes.order_border.invert" },
            { full: "5", short: "5 (Center)", i18nKey: "nodes.modes.order_border.5" },
            { full: "-5", short: "-5 (Edges)", i18nKey: "nodes.modes.order_border.neg5" },
            { full: "odd_even", short: "Odd/Even", i18nKey: "nodes.modes.order.odd_even" },
            { full: "rand", short: "Rand", i18nKey: "nodes.modes.order.rand" }
        ];

        const ORDER_MODES_MULTI_ROSETTE = [
            { full: "cw", short: "CW", i18nKey: "nodes.modes.order_radial.cw" },
            { full: "ccw", short: "CCW", i18nKey: "nodes.modes.order_radial.ccw" },
            { full: "5", short: "5 (Center)", i18nKey: "nodes.modes.order_radial.5" },
            { full: "odd_even", short: "Odd/Even", i18nKey: "nodes.modes.order.odd_even" },
            { full: "rand", short: "Rand", i18nKey: "nodes.modes.order.rand" }
        ];

        const ORDER_MODES_MULTI_TUNNEL = [
            { full: "normal", short: "Normal", i18nKey: "nodes.modes.order_tunnel.normal" },
            { full: "invert", short: "Invert", i18nKey: "nodes.modes.order_tunnel.invert" },
            { full: "odd_even", short: "Odd/Even", i18nKey: "nodes.modes.order.odd_even" },
            { full: "rand", short: "Rand", i18nKey: "nodes.modes.order.rand" }
        ];

        const ORDER_MODES_2D = [
            { full: "79", short: "79 (TL->BR)" },
            { full: "97", short: "97 (TR->BL)" },
            { full: "13", short: "13 (BL->TR)" },
            { full: "31", short: "31 (BR->TL)" },
            { full: "71", short: "71 (TL->BL)" },
            { full: "17", short: "17 (BL->TL)" },
            { full: "93", short: "93 (TR->BR)" },
            { full: "39", short: "39 (BR->TR)" },
            { full: "5", short: "5 (Radial)" },
            { full: "-5", short: "-5 (Implos)" },
            { full: "cw", short: "cw (CW)" },
            { full: "ccw", short: "ccw (CCW)" },
            { full: "rand", short: "Rand" }
        ];

        const ORDER_MODES_2D_PATH = [
            ...ORDER_MODES_2D,
            { full: "path", short: "Path" },
            { full: "path_inv", short: "PathInv" }
        ];

        const DYNAMIC_NODE_MODES = {
            "Shape/Reveal": {
                propKey: "mode",
                modes: [
                    { full: "wipe", short: "Wipe" },
                    { full: "split_center", short: "Split" },
                    { full: "blinds", short: "Blinds" },
                    { full: "radial", short: "Radial" },
                    { full: "clock", short: "Clock" },
                    { full: "shaped_iris", short: "Iris" },
                    { full: "ink_drops", short: "Ink" },
                    { full: "noise_dissolve", short: "Noise" },
                    { full: "halftone", short: "Halftone" },
                    { full: "blocks", short: "Blocks" },
                    { full: "voronoi", short: "Voronoi" },
                    { full: "brush_path", short: "Brush" },
                    { full: "islands", short: "Islands" }
                ]
            },
            "Builder": {
                propKey: "mode",
                modes: [
                    { full: "text", short: "TEXT" },
                    { full: "shape", short: "SHAPE" }
                ],
                secondaryPropKey: "sub_mode",
                secondaryModes: [
                    { full: "splitter", short: "SPLIT" },
                    { full: "multi", short: "MULTI" },
                    { full: "custom", short: "CUSTOM" }
                ]
            },
            "Basics/Builder": {
                propKey: "mode",
                modes: [
                    { full: "text", short: "TEXT" },
                    { full: "shape", short: "SHAPE" }
                ],
                secondaryPropKey: "sub_mode",
                secondaryModes: [
                    { full: "splitter", short: "SPLIT" },
                    { full: "multi", short: "MULTI" },
                    { full: "custom", short: "CUSTOM" }
                ]
            },
            "Time to Frame": {
                propKey: "mode",
                modes: [
                    { full: "Duration (Ceil)", short: "Ceil" },
                    { full: "Position (Floor)", short: "Floor" },
                    { full: "Nearest (Round)", short: "Round" }
                ],
                secondaryPropKey: "source",
                secondaryModes: [
                    { full: "Custom", short: "Custom" },
                    { full: "Start Time", short: "Start" },
                    { full: "End Time", short: "End" },
                    { full: "Duration", short: "Dur" }
                ]
            },
            "Time/Time to Frame": {
                propKey: "mode",
                modes: [
                    { full: "Duration (Ceil)", short: "Ceil" },
                    { full: "Position (Floor)", short: "Floor" },
                    { full: "Nearest (Round)", short: "Round" }
                ],
                secondaryPropKey: "source",
                secondaryModes: [
                    { full: "Custom", short: "Custom" },
                    { full: "Start Time", short: "Start" },
                    { full: "End Time", short: "End" },
                    { full: "Duration", short: "Dur" }
                ]
            },
            "Frame to Time": {
                propKey: "format",
                modes: [
                    { full: "Milliseconds (ms)", short: "MS" },
                    { full: "ASS Timestamp (HMS)", short: "HMS" },
                    { full: "Seconds (s)", short: "SEC" }
                ],
                secondaryPropKey: "source",
                secondaryModes: [
                    { full: "Custom", short: "Custom" },
                    { full: "Iterator", short: "Iter" },
                    { full: "Index (i)", short: "i" }
                ]
            },
            "Time/Frame to Time": {
                propKey: "format",
                modes: [
                    { full: "Milliseconds (ms)", short: "MS" },
                    { full: "ASS Timestamp (HMS)", short: "HMS" },
                    { full: "Seconds (s)", short: "SEC" }
                ],
                secondaryPropKey: "source",
                secondaryModes: [
                    { full: "Custom", short: "Custom" },
                    { full: "Iterator", short: "Iter" },
                    { full: "Index (i)", short: "i" }
                ]
            },
            "Benchmark Math": {
                propKey: "complexity",
                modes: [
                    { full: "Heavy Math (Trig + Sqrt)", short: "Math" },
                    { full: "Matrix Multiply", short: "Matrix" },
                    { full: "Prime Factorization", short: "Prime" }
                ]
            },
            "Manipulator": {
                propKey: "mode",
                modes: [
                    { full: "Scale", short: "Scale" },
                    { full: "Borders", short: "Borders" },
                    { full: "Deform", short: "Deform" },
                    { full: "Position", short: "Position" },
                    { full: "Redraw", short: "Redraw" },
                    { full: "3D Rotate", short: "3D Rotate" },
                    { full: "Reflect", short: "Reflect" },
                    { full: "Matrix", short: "Matrix" }
                ]
            },
            "Filter": {
                propKey: "mode",
                modes: [
                    { full: "Vertices", short: "Vertices" },
                    { full: "Group", short: "Group" },
                    { full: "Noise", short: "Noise" }
                ]
            },
            "Transform": {
                propKey: "mode",
                modes: [
                    { full: "Inflate", short: "Inflate" },
                    { full: "Skew", short: "Skew" },
                    { full: "Round Corners", short: "Round" },
                    { full: "Flexor", short: "Flexor" },
                    { full: "Distort", short: "Distort" },
                    { full: "Distort2", short: "Distort2" },
                    { full: "Distort3", short: "Distort3" }
                ]
            },
            "Animation": {
                propKey: "mode",
                modes: [
                    { full: "fbf", short: "FBF" },
                    { full: "alpha", short: "Alpha" }
                ],
                secondaryPropKey: "order",
                secondaryModes: [
                    { full: "sequential", short: "SEQ" },
                    { full: "reverse", short: "REV" },
                    { full: "pingpong", short: "PONG" },
                    { full: "random", short: "RAND" }
                ]
            },
            "Functions/Animation": {
                propKey: "mode",
                modes: [
                    { full: "fbf", short: "FBF" },
                    { full: "alpha", short: "Alpha" }
                ],
                secondaryPropKey: "order",
                secondaryModes: [
                    { full: "sequential", short: "SEQ" },
                    { full: "reverse", short: "REV" },
                    { full: "pingpong", short: "PONG" },
                    { full: "random", short: "RAND" }
                ]
            },
            "IMG to Shape": {
                propKey: "mode",
                modes: [
                    { full: "Potrace", short: "Potrace" },
                    { full: "Polygon", short: "Polygon" },
                    { full: "Borders", short: "Borders" }
                ],
                secondaryPropKey: "anchor",
                secondaryModesMap: {
                    "Potrace": [
                        { full: "Center", short: "Center" },
                        { full: "Origin", short: "Origin" },
                        { full: "Absolute", short: "Absolute" }
                    ],
                    "Polygon": [
                        { full: "Center", short: "Center" },
                        { full: "Origin", short: "Origin" },
                        { full: "Absolute", short: "Absolute" }
                    ],
                    "Borders": [
                        { full: "Center", short: "Center" },
                        { full: "Origin", short: "Origin" },
                        { full: "Absolute", short: "Absolute" }
                    ]
                },
                tertiaryPropKey: "invert",
                tertiaryModes: [
                    { full: "Normal", short: "Normal" },
                    { full: "Inverted", short: "Inverted" }
                ]
            },
            "Concatenate": {
                propKey: "mode",
                modes: [
                    { full: "basic", short: "BASIC" },
                    { full: "zip", short: "ZIP" }
                ],
                secondaryPropKey: "separator",
                secondaryModes: [
                    { full: "nil", short: "NIL" },
                    { full: "space", short: "SPACE" },
                    { full: "comma", short: "," },
                    { full: "semicolon", short: ";" },
                    { full: "newline", short: "ENTER" }
                ]
            },
            "Basics/Concatenate": {
                propKey: "mode",
                modes: [
                    { full: "basic", short: "BASIC" },
                    { full: "zip", short: "ZIP" }
                ],
                secondaryPropKey: "separator",
                secondaryModes: [
                    { full: "nil", short: "NIL" },
                    { full: "space", short: "SPACE" },
                    { full: "comma", short: "," },
                    { full: "semicolon", short: ";" },
                    { full: "newline", short: "ENTER" }
                ]
            },
            "Kana Transliteration": [
                { full: "Romaji to Hiragana", short: "Romaji" },
                { full: "Romaji to Katakana", short: "Katakana" },
                { full: "Hiragana to Romaji", short: "Hira→Rom" },
                { full: "Katakana to Romaji", short: "Kata→Rom" }
            ],
            "Bezier Curve": [
                { full: "Cubic 2D", short: "Cubic" },
                { full: "Quadratic 2D", short: "Quadratic" },
                { full: "N-Degree", short: "N-Degree" },
                { full: "Constant Speed", short: "Constant" },
                { full: "Shape Contour", short: "Contour" },
                { full: "Subdivide", short: "Subdiv" },
                { full: "Trajectory", short: "Trajectory" }
            ],
            "Particles": [
                { full: "Outline", short: "Outline" },
                { full: "Inner Fill", short: "Fill" }
            ],
            "Text on Path": {
                propKey: "mode",
                modes: [
                    { full: "Center", short: "Center" },
                    { full: "Left", short: "Left" },
                    { full: "Right", short: "Right" },
                    { full: "Justified", short: "Justified" },
                    { full: "Animated", short: "Animated" }
                ]
            },
            "Basics/Math": {
                propKey: "category",
                modes: [
                    { full: "basic", short: "BASIC" },
                    { full: "numeric", short: "NUMERIC" },
                    { full: "sequence", short: "SEQUENCE" },
                    { full: "geometry", short: "GEOMETRY" },
                    { full: "algebra", short: "ALGEBRA" },
                    { full: "data", short: "DATA" }
                ],
                secondaryPropKey: "operation",
                secondaryModesMap: {
                    "basic": [
                        { full: "add", short: "Add" },
                        { full: "sub", short: "Sub" },
                        { full: "mul", short: "Mul" },
                        { full: "div", short: "Div" },
                        { full: "mod", short: "Mod" },
                        { full: "pow", short: "Pow" },
                        { full: "min", short: "Min" },
                        { full: "max", short: "Max" },
                        { full: "avg", short: "Avg" }
                    ],
                    "numeric": [
                        { full: "round", short: "Round" },
                        { full: "clamp", short: "Clamp" },
                        { full: "rand", short: "Rand" },
                        { full: "factk", short: "FactK" },
                        { full: "to16", short: "To16" },
                        { full: "equality", short: "Equality" },
                        { full: "between", short: "Between" }
                    ],
                    "sequence": [
                        { full: "i", short: "Seq i" },
                        { full: "count", short: "Count" },
                        { full: "normalize", short: "Normalize" },
                        { full: "ipol", short: "Ipol" }
                    ],
                    "geometry": [
                        { full: "angle", short: "Angle" },
                        { full: "polar", short: "Polar" },
                        { full: "distance", short: "Distance" },
                        { full: "intersect", short: "Intersect" },
                        { full: "circle", short: "Circle" },
                        { full: "rotate", short: "Rotate" }
                    ],
                    "algebra": [
                        { full: "quadratic", short: "Quadratic" },
                        { full: "cubic", short: "Cubic" },
                        { full: "resolve", short: "Resolve" },
                        { full: "equation", short: "Equation" },
                        { full: "evaluate", short: "Evaluate" },
                        { full: "gauss", short: "Gauss" },
                        { full: "matrix", short: "Matrix" }
                    ],
                    "data": [
                        { full: "getpair", short: "GetPair" },
                        { full: "getnumbers", short: "GetNums" },
                        { full: "format", short: "Format" }
                    ]
                }
            },
            "Tag Oscillator": {
                propKey: "mode",
                modes: [
                    { full: "wave", short: "WAVE" },
                    { full: "steps", short: "STEPS" },
                    { full: "noise", short: "NOISE" },
                    { full: "pulses", short: "PULSE" },
                    { full: "flashes", short: "STROBE" },
                    { full: "rhythmic", short: "RHYTHM" },
                    { full: "custom", short: "CUSTOM" }
                ],
                secondaryPropKey: "order_mode",
                secondaryModes: [
                    { full: "sequential", short: "SEQ" },
                    { full: "pingpong", short: "PONG" },
                    { full: "random", short: "RAND" },
                    { full: "shuffle", short: "SHUFF" }
                ]
            },
            "Functions/Tag Oscillator": {
                propKey: "mode",
                modes: [
                    { full: "wave", short: "WAVE" },
                    { full: "steps", short: "STEPS" },
                    { full: "noise", short: "NOISE" },
                    { full: "pulses", short: "PULSE" },
                    { full: "flashes", short: "STROBE" },
                    { full: "rhythmic", short: "RHYTHM" },
                    { full: "custom", short: "CUSTOM" }
                ],
                secondaryPropKey: "order_mode",
                secondaryModes: [
                    { full: "sequential", short: "SEQ" },
                    { full: "pingpong", short: "PONG" },
                    { full: "random", short: "RAND" },
                    { full: "shuffle", short: "SHUFF" }
                ]
            },
            "Tag Manipulator": {
                propKey: "mode",
                modes: [
                    { full: "invert", short: "INV" },
                    { full: "reset", short: "RESET" },
                    { full: "extractor", short: "EXTRACT" }
                ]
            },
            "Functions/Tag Manipulator": {
                propKey: "mode",
                modes: [
                    { full: "invert", short: "INV" },
                    { full: "reset", short: "RESET" },
                    { full: "extractor", short: "EXTRACT" }
                ]
            },
            "Retime": {
                propKey: "phase",
                modes: [
                    { full: "syl", short: "SYL" },
                    { full: "presyl", short: "PRESYL" },
                    { full: "postsyl", short: "POSTSYL" },
                    { full: "line", short: "LINE" },
                    { full: "preline", short: "PRELINE" },
                    { full: "postline", short: "POSTLINE" },
                    { full: "start2syl", short: "START2SYL" },
                    { full: "syl2end", short: "SYL2END" },
                    { full: "abs", short: "ABS" },
                    { full: "sylpct", short: "SYLPCT" }
                ]
            },
            "Time/Retime": {
                propKey: "phase",
                modes: [
                    { full: "syl", short: "SYL" },
                    { full: "presyl", short: "PRESYL" },
                    { full: "postsyl", short: "POSTSYL" },
                    { full: "line", short: "LINE" },
                    { full: "preline", short: "PRELINE" },
                    { full: "postline", short: "POSTLINE" },
                    { full: "start2syl", short: "START2SYL" },
                    { full: "syl2end", short: "SYL2END" },
                    { full: "abs", short: "ABS" },
                    { full: "sylpct", short: "SYLPCT" }
                ]
            },
            "Synced": {
                propKey: "mode",
                modes: [
                    { full: "order", short: "ORDER" },
                    { full: "style", short: "STYLE" },
                    { full: "actor", short: "ACTOR" },
                    { full: "layer", short: "LAYER" },
                    { full: "effect", short: "EFFECT" }
                ]
            },
            "Time/Synced": {
                propKey: "mode",
                modes: [
                    { full: "order", short: "ORDER" },
                    { full: "style", short: "STYLE" },
                    { full: "actor", short: "ACTOR" },
                    { full: "layer", short: "LAYER" },
                    { full: "effect", short: "EFFECT" }
                ]
            },
            "Glitter": {
                propKey: "mode",
                modes: [
                    { full: "flashes", short: "Flashes" },
                    { full: "pulses", short: "Pulses" },
                    { full: "waves", short: "Waves" },
                    { full: "noise", short: "Noise" }
                ]
            },
            "Functions/Glitter": {
                propKey: "mode",
                modes: [
                    { full: "flashes", short: "Flashes" },
                    { full: "pulses", short: "Pulses" },
                    { full: "waves", short: "Waves" },
                    { full: "noise", short: "Noise" }
                ]
            },
            "MaxLoop": [
                { full: "normal", short: "NORM" },
                { full: "fbf", short: "FBF" }
            ],
            "Loops/MaxLoop": [
                { full: "normal", short: "NORM" },
                { full: "fbf", short: "FBF" }
            ],
            "Memory": [
                { full: "remember", short: "SAVE" },
                { full: "retrieve", short: "LOAD" }
            ],
            "Variables/Memory": [
                { full: "remember", short: "SAVE" },
                { full: "retrieve", short: "LOAD" }
            ],
            "Sys Var": {
                propKey: "var_name",
                modes: ALL_SYS_VARS_LIST.map(v => ({ full: v, short: v }))
            },
            "Variables/Sys Var": {
                propKey: "var_name",
                modes: ALL_SYS_VARS_LIST.map(v => ({ full: v, short: v }))
            },
            "MultiTag": {
                propKey: "tag_type",
                modes: Object.keys(TAG_DEFINITIONS).map(t => ({ full: t, short: t }))
            },
            "Basics/MultiTag": {
                propKey: "tag_type",
                modes: Object.keys(TAG_DEFINITIONS).map(t => ({ full: t, short: t }))
            },
            "MultiRandom": [
                { full: "R", short: "R" },
                { full: "Rs", short: "Rs" },
                { full: "Rr", short: "Rr" },
                { full: "Rc", short: "Rc" },
                { full: "Rd", short: "Rd" },
                { full: "Rm", short: "Rm" },
                { full: "Rds", short: "Rds" },
                { full: "Rcs", short: "Rcs" },
                { full: "Rms", short: "Rms" },
                { full: "Re", short: "Re" },
                { full: "Rfake", short: "Rfake" },
                { full: "Rcolor", short: "Rcolor" },
                { full: "R2d", short: "R2d" },
                { full: "Rbool", short: "Rbool" },
                { full: "Rstep", short: "Rstep" }
            ],
            "Basics/MultiRandom": [
                { full: "R", short: "R" },
                { full: "Rs", short: "Rs" },
                { full: "Rr", short: "Rr" },
                { full: "Rc", short: "Rc" },
                { full: "Rd", short: "Rd" },
                { full: "Rm", short: "Rm" },
                { full: "Rds", short: "Rds" },
                { full: "Rcs", short: "Rcs" },
                { full: "Rms", short: "Rms" },
                { full: "Re", short: "Re" },
                { full: "Rfake", short: "Rfake" },
                { full: "Rcolor", short: "Rcolor" },
                { full: "R2d", short: "R2d" },
                { full: "Rbool", short: "Rbool" },
                { full: "Rstep", short: "Rstep" }
            ],
            "Slicer": {
                propKey: "mode",
                secondaryPropKey: "loop_mode",
                modes: [
                    { full: "Grid 1D/2D", short: "Grid" },
                    { full: "hex", short: "Hex" },
                    { full: "tri", short: "Tri" },
                    { full: "dia", short: "Diamond" },
                    { full: "ring", short: "Rings" },
                    { full: "voronoi", short: "Voronoi" },
                    { full: "delaunay", short: "Delaunay" },
                    { full: "brick", short: "Brick" },
                    { full: "jigsaw", short: "Jigsaw" },
                    { full: "circuit", short: "Circuit" },
                    { full: "kagome", short: "Kagome" },
                    { full: "rhombille", short: "Cubes" },
                    { full: "herringbone", short: "Herringbone" },
                    { full: "mondrian", short: "Mondrian" },
                    { full: "truchet", short: "Truchet" },
                    { full: "scallop", short: "Scallop" },
                    { full: "ashlar", short: "Ashlar" },
                    { full: "bez", short: "Bezier" },
                    { full: "octagon", short: "Octagon" },
                    { full: "ray", short: "Rays" },
                    { full: "web", short: "Web" },
                    { full: "quad", short: "Quad" },
                    { full: "pattern", short: "Modular" }
                ],
                secondaryModes: [
                    { full: "Loops", short: "Loops" },
                    { full: "Shape", short: "Shape" }
                ]
            },
            "Concentric Borders": {
                propKey: "out_mode",
                modes: [
                    { full: "Shape", short: "Shape" },
                    { full: "Clip", short: "\\clip" },
                    { full: "iClip", short: "\\iclip" }
                ]
            },
            "Walker": {
                propKey: "mode",
                modes: [
                    { full: "Global (Continuous)", short: "Global" },
                    { full: "Per Outline (Parallel)", short: "Outline" }
                ],
                secondaryPropKey: "invert",
                secondaryModes: [
                    { full: "0", short: "Normal" },
                    { full: "1", short: "Invert" }
                ]
            },
            "Clip Gradient": {
                propKey: "out_mode",
                modes: [
                    { full: "clip", short: "\\clip" },
                    { full: "iclip", short: "\\iclip" },
                    { full: "shape", short: "Shape" }
                ]
            },
            "Functions/Clip Gradient": {
                propKey: "out_mode",
                modes: [
                    { full: "clip", short: "\\clip" },
                    { full: "iclip", short: "\\iclip" },
                    { full: "shape", short: "Shape" }
                ]
            },
            "Move by Tags": {
                propKey: "mode",
                modes: [
                    { full: "advanced", short: "ADVANCED" },
                    { full: "trajectory", short: "TRAJECTORY" },
                    { full: "jitter", short: "JITTER" }
                ]
            },
            "Move by Return": {
                propKey: "mode",
                modes: [
                    { full: "advanced", short: "ADVANCED" },
                    { full: "trajectory", short: "TRAJECTORY" },
                    { full: "jitter", short: "JITTER" }
                ]
            },
            "Move by Shadtrick": {
                propKey: "mode",
                modes: [
                    { full: "advanced", short: "ADVANCED" },
                    { full: "trajectory", short: "TRAJECTORY" },
                    { full: "jitter", short: "JITTER" }
                ]
            },
            "Functions/Move by Tags": {
                propKey: "mode",
                modes: [
                    { full: "advanced", short: "ADVANCED" },
                    { full: "trajectory", short: "TRAJECTORY" },
                    { full: "jitter", short: "JITTER" }
                ]
            },
            "Functions/Move by Shadtrick": {
                propKey: "mode",
                modes: [
                    { full: "advanced", short: "ADVANCED" },
                    { full: "trajectory", short: "TRAJECTORY" },
                    { full: "jitter", short: "JITTER" }
                ]
            },
            "Modulator": {
                propKey: "mode",
                modes: [
                    { full: "rms", short: "RMS" },
                    { full: "peak", short: "Peak" },
                    { full: "bass", short: "Bass" },
                    { full: "mids", short: "Mids" },
                    { full: "highs", short: "Highs" },
                    { full: "custom", short: "Custom" }
                ]
            },
            "Waveform": {
                propKey: "mode",
                modes: [
                    { full: "oscilloscope", short: "Oscillo" },
                    { full: "fftbars", short: "Bars" },
                    { full: "filledwave", short: "Filled" },
                    { full: "radial", short: "Radial" },
                    { full: "points", short: "Points" }
                ]
            },
            "Text": {
                propKey: "operation",
                modes: [
                    { full: "Strip Tags", short: "Strip Tags" },
                    { full: "Upper", short: "Upper" },
                    { full: "Lower", short: "Lower" },
                    { full: "Replace", short: "Replace" },
                    { full: "Substring", short: "Substring" },
                    { full: "Length", short: "Length" },
                    { full: "Contains", short: "Contains" },
                    { full: "Kana", short: "Kana" },
                    { full: "Romaji to Karaoke", short: "To Kara" }
                ]
            },
            "Array": {
                propKey: "out_mode",
                secondaryPropKey: "mode",
                modes: [
                    { full: "Loops", short: "LOOPS" },
                    { full: "Shape", short: "SHAPE" }
                ],
                secondaryModes: [
                    { full: "Grid", short: "GRID" },
                    { full: "Formation", short: "FORM" },
                    { full: "Rings", short: "RINGS" },
                    { full: "Spiral", short: "SPIRAL" },
                    { full: "Scatter", short: "SCATTER" },
                    { full: "Hex", short: "HEX" }
                ]
            },
            "Union & Divide": {
                propKey: "mode",
                modes: [
                    { full: "Divide (PolyTree)", short: "DIVIDE" },
                    { full: "Union (Merge/Union)", short: "UNION" },
                    { full: "Divide (Sub-paths)", short: "SUB-PATHS" }
                ]
            },
            "Multi": {
                propKey: "mode",
                secondaryPropKey: "loop_mode",
                modes: [
                    { full: "Concentric Squares", short: "Squares" },
                    { full: "Diagonal Stripes", short: "Stripes" },
                    { full: "Concentric Rings", short: "Rings" },
                    { full: "Polygonal Mosaic", short: "Mosaic" },
                    { full: "Multi-Shape Mosaic", short: "MultiShape" },
                    { full: "Segmented Border", short: "Border" },
                    { full: "Radial Rosette", short: "Rosette" },
                    { full: "Tunnel / Cascade", short: "Tunnel" },
                    { full: "Banner", short: "Banner" },
                    { full: "Gear", short: "Gear" }
                ],
                secondaryModes: [
                    { full: "Shape", short: "Shape" },
                    { full: "Loops", short: "Loops" }
                ]
            },
            "Clipper": {
                propKey: "mode",
                modes: [
                    { full: "difference", short: "DIFF" },
                    { full: "intersection", short: "INTER" },
                    { full: "union", short: "UNION" },
                    { full: "xor", short: "XOR" },
                    { full: "offset", short: "OFFSET" },
                    { full: "minkowski_sum", short: "MINK +" },
                    { full: "minkowski_diff", short: "MINK -" }
                ]
            }
        };


        function getSafeLocalPos(node, raw_pos, e) {
            return window.PyxisUICanvasKit.getSafeLocalPos(node, raw_pos, e);
        }

        function getTitleModeInfo(node) {
            if (!node) return null;
            const title = String(node.title || node.type || "");
            const typeStr = String(node.type || "");
            if (title.includes("IMG to pixels") || typeStr.includes("IMG to pixels")) return null;

            function nodeMatchesKey(key, title, typeStr) {
                if (key === "Basics/Math") return typeStr === "Basics/Math" || title === "Math" || title === "Mates";
                if (key === "Text") return title === "Text" || typeStr === "Text" || typeStr.endsWith("/Text");
                if (key === "Text on Path") return title === "Text on Path" || typeStr === "Text on Path" || typeStr.endsWith("/Text on Path");
                if (key === "Bezier Curve") return title.includes("Bezier") || title.includes("Curva") || typeStr.includes("Bezier");
                if (key === "Time to Frame") return title === "Time to Frame" || title === "Tiempo a Frame" || typeStr === "Time/Time to Frame" || typeStr === "Time to Frame";
                if (key === "Frame to Time") return title === "Frame to Time" || title === "Frame a Tiempo" || typeStr === "Time/Frame to Time" || typeStr === "Frame to Time";
                if (key === "Move by Tags") return title === "Move by Tags" || title === "Mover por Tags" || typeStr.endsWith("/Move by Tags") || typeStr === "Move by Tags";
                if (key === "Move by Return") return title === "Move by Return" || title === "Mover por Return" || typeStr.endsWith("/Move by Return") || typeStr === "Move by Return";
                if (key === "Move by Shadtrick") return title === "Move by Shadtrick" || title === "Mover por Shadtrick" || typeStr.endsWith("/Move by Shadtrick") || typeStr === "Move by Shadtrick";
                return title === key || typeStr === key || typeStr.endsWith("/" + key);
            }

            for (const key in DYNAMIC_NODE_MODES) {
                if (nodeMatchesKey(key, title, typeStr)) {
                    const entry = DYNAMIC_NODE_MODES[key];
                    const modeList = Array.isArray(entry) ? entry : (entry.modes || []);
                    const propKey = Array.isArray(entry) ? "mode" : (entry.propKey || "mode");
                    const currentFull = String(node.properties ? (node.properties[propKey] || modeList[0].full) : modeList[0].full);
                    
                    let foundIdx = modeList.findIndex(m => m.full === currentFull || m.short === currentFull);
                    if (foundIdx < 0) foundIdx = 0;

                    const res = {
                        key: key,
                        propKey: propKey,
                        modeList: modeList,
                        currentIdx: foundIdx,
                        currentShort: modeList[foundIdx].short,
                        currentFull: modeList[foundIdx].full,
                        isSlicer: key === "Slicer",
                        isShapesLib: key === "Library"
                    };

                    if (!Array.isArray(entry) && entry.secondaryPropKey && (entry.secondaryModes || entry.secondaryModesMap)) {
                        const secProp = entry.secondaryPropKey;
                        const secModesMap = entry.secondaryModesMap;
                        const secModes = secModesMap ? (secModesMap[res.currentFull] || secModesMap[res.currentShort] || Object.values(secModesMap)[0]) : entry.secondaryModes;
                        const secFull = String(node.properties ? (node.properties[secProp] || secModes[0].full) : secModes[0].full);
                        let secIdx = secModes.findIndex(m => m.full === secFull || m.short === secFull);
                        if (secIdx < 0) secIdx = 0;
                        res.secondaryPropKey = secProp;
                        res.secondaryModes = secModes;
                        res.secondaryIdx = secIdx;
                        res.secondaryShort = secModes[secIdx].short;
                        res.secondaryFull = secModes[secIdx].full;
                    }

                    if (!Array.isArray(entry) && entry.tertiaryPropKey && entry.tertiaryModes) {
                        const terProp = entry.tertiaryPropKey;
                        const terModes = entry.tertiaryModes;
                        const terFull = String(node.properties ? (node.properties[terProp] || terModes[0].full) : terModes[0].full);
                        let terIdx = terModes.findIndex(m => m.full === terFull || m.short === terFull);
                        if (terIdx < 0) terIdx = 0;
                        res.tertiaryPropKey = terProp;
                        res.tertiaryModes = terModes;
                        res.tertiaryIdx = terIdx;
                        res.tertiaryShort = terModes[terIdx].short;
                        res.tertiaryFull = terModes[terIdx].full;
                    }

                    return res;
                }
            }
            return null;
        }

        const MODE_INPUT_SPECS = {
            "Animation": {
                "DEFAULT": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" }
                ],
                "fbf": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" }
                ],
                "alpha": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" },
                    { name: "Alpha Tag", default: "\\alpha", property: "alpha_tag", type: "button" },
                    { name: "base", default: "0", property: "base" }
                ]
            },
            "Functions/Animation": {
                "DEFAULT": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" }
                ],
                "fbf": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" }
                ],
                "alpha": [
                    { name: "Shape list", default: "", property: "frames" },
                    { name: "Step (ms)", default: "41.7", property: "step_ms" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" },
                    { name: "Alpha Tag", default: "\\alpha", property: "alpha_tag", type: "button" },
                    { name: "base", default: "0", property: "base" }
                ]
            },
            "Time to Frame": {
                "DEFAULT": [
                    { name: "Time (ms)", default: "0", property: "time" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Custom": [
                    { name: "Time (ms)", default: "0", property: "time" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Start Time": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "End Time": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Duration": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ]
            },
            "Time/Time to Frame": {
                "DEFAULT": [
                    { name: "Time (ms)", default: "0", property: "time" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Custom": [
                    { name: "Time (ms)", default: "0", property: "time" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Start Time": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "End Time": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Duration": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ]
            },
            "Frame to Time": {
                "DEFAULT": [
                    { name: "Frames (f)", default: "1", property: "frames" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Custom": [
                    { name: "Frames (f)", default: "1", property: "frames" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Iterator": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Iter": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Loop (j)": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Loop (J)": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Index (i)": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ]
            },
            "Time/Frame to Time": {
                "DEFAULT": [
                    { name: "Frames (f)", default: "1", property: "frames" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Custom": [
                    { name: "Frames (f)", default: "1", property: "frames" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Iterator": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Iter": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Loop (j)": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Loop (J)": [
                    { name: "Iterator", default: "", property: "iter_name" },
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ],
                "Index (i)": [
                    { name: "Frame Dur (ms)", default: "", property: "frame_dur" }
                ]
            },
            "Basics/Math": {
                "add": [
                    { name: "In1", default: "0", property: "in1" },
                    { name: "In2", default: "0", property: "in2" }
                ],
                "sub": [
                    { name: "In1", default: "0", property: "in1" },
                    { name: "In2", default: "0", property: "in2" }
                ],
                "mul": [
                    { name: "In1", default: "1", property: "in1" },
                    { name: "In2", default: "1", property: "in2" }
                ],
                "div": [
                    { name: "In1", default: "1", property: "in1" },
                    { name: "In2", default: "1", property: "in2" }
                ],
                "mod": [
                    { name: "In1", default: "1", property: "in1" },
                    { name: "In2", default: "1", property: "in2" }
                ],
                "pow": [
                    { name: "In1", default: "1", property: "in1" },
                    { name: "In2", default: "2", property: "in2" }
                ],
                "min": [
                    { name: "In1", default: "0", property: "in1" },
                    { name: "In2", default: "0", property: "in2" }
                ],
                "max": [
                    { name: "In1", default: "0", property: "in1" },
                    { name: "In2", default: "0", property: "in2" }
                ],
                "avg": [
                    { name: "In1", default: "0", property: "in1" },
                    { name: "In2", default: "0", property: "in2" }
                ],
                "round": [
                    { name: "Value", default: "0", property: "value" },
                    { name: "Decimals", default: "0", property: "decimal" }
                ],
                "clamp": [
                    { name: "Value", default: "0.5", property: "num" },
                    { name: "Min", default: "0", property: "min_val" },
                    { name: "Max", default: "1", property: "max_val" },
                    { name: "Cycle", default: false, property: "cycle", type: "button", no_socket: true }
                ],
                "rand": [
                    { name: "Min", default: "0", property: "num1" },
                    { name: "Max", default: "100", property: "num2" },
                    { name: "Step", default: "1", property: "step" },
                    { name: "Range", default: "", property: "range" },
                    { name: "Random Sign", default: false, property: "sign", type: "button", no_socket: true }
                ],
                "factk": [
                    { name: "N", default: "5", property: "n" }
                ],
                "to16": [
                    { name: "Number", default: "255", property: "num" }
                ],
                "equality": [
                    { name: "A", default: "0", property: "n1" },
                    { name: "B", default: "0", property: "n2" },
                    { name: "Tolerance", default: "5", property: "tolerance" }
                ],
                "between": [
                    { name: "Value", default: "5", property: "num" },
                    { name: "Min", default: "0", property: "n1" },
                    { name: "Max", default: "10", property: "n2" }
                ],
                "i": [
                    { name: "Counter (i)", default: "syl.i", property: "counter" },
                    { name: "Algorithm", default: "+,-", property: "seq_mode", type: "button", no_socket: true },
                    { name: "A", default: "1", property: "a" },
                    { name: "B", default: "2", property: "b" },
                    { name: "C", default: "1", property: "c" }
                ],
                "count": [
                    { name: "Init", default: "1", property: "init" },
                    { name: "Step", default: "1", property: "step" },
                    { name: "Seq Mode", default: "none", property: "seq_mode", type: "button", no_socket: true },
                    { name: "A", default: "1", property: "a" },
                    { name: "B", default: "1", property: "b" },
                    { name: "C", default: "1", property: "c" }
                ],
                "normalize": [
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Accel", default: "1", property: "accel" },
                    { name: "Shape", default: "", property: "shape" }
                ],
                "ipol": [
                    { name: "Values", default: "0, 100", property: "values" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Accel", default: "1", property: "accel" },
                    { name: "Shape", default: "", property: "shape" },
                    { name: "Size", default: "", property: "size" }
                ],
                "angle": [
                    { name: "P1", default: "0, 0", property: "p1" },
                    { name: "P2", default: "10, 0", property: "p2" },
                    { name: "P3", default: "", property: "p3" }
                ],
                "polar": [
                    { name: "Angle", default: "45", property: "angle" },
                    { name: "Radius", default: "10", property: "radius" },
                    { name: "Get", default: "xy", property: "get", type: "button", no_socket: true }
                ],
                "distance": [
                    { name: "P1", default: "0, 0", property: "p1" },
                    { name: "P2", default: "3, 4", property: "p2" }
                ],
                "intersect": [
                    { name: "Segment 1", default: "2 7 11 3", property: "s1" },
                    { name: "Segment 2", default: "4 3 6 8", property: "s2" }
                ],
                "circle": [
                    { name: "P1", default: "0, 0", property: "p1" },
                    { name: "P2", default: "10, 0", property: "p2" },
                    { name: "P3", default: "5, 7", property: "p3" }
                ],
                "rotate": [
                    { name: "Point / Shape", default: "10, 0, 0", property: "p" },
                    { name: "Angle", default: "45", property: "angle" },
                    { name: "Axis", default: "z", property: "axis", type: "button", no_socket: true }
                ],
                "quadratic": [
                    { name: "c1 (x^2)", default: "1", property: "c1" },
                    { name: "c2 (x)", default: "-3", property: "c2" },
                    { name: "c3 (1)", default: "2", property: "c3" }
                ],
                "cubic": [
                    { name: "c1 (x^3)", default: "1", property: "c1" },
                    { name: "c2 (x^2)", default: "-3", property: "c2" },
                    { name: "c3 (x)", default: "-9", property: "c3" },
                    { name: "c4 (1)", default: "-5", property: "c4" }
                ],
                "resolve": [
                    { name: "Coefficients", default: "1, -3, -9, -5", property: "coefficients" }
                ],
                "equation": [
                    { name: "Coefficients", default: "-5, -9, -3, 1", property: "coefficients" },
                    { name: "Reals Only", default: true, property: "reals", type: "button", no_socket: true }
                ],
                "evaluate": [
                    { name: "Coefficients", default: "5, -7", property: "coefficients" },
                    { name: "t", default: "2", property: "t" }
                ],
                "gauss": [
                    { name: "Matrix", default: "5, -3, -1; 2, 1, 4", property: "matrix" }
                ],
                "matrix": [
                    { name: "Matrix Op", default: "mul", property: "matrix_op", type: "button", no_socket: true },
                    { name: "Matrix A", default: "1, 0, 0, 1", property: "matrix_a" },
                    { name: "Matrix B", default: "1, 0, 0, 1", property: "matrix_b" },
                    { name: "Angles (x,y,z)", default: "0, 0, 45", property: "angles" },
                    { name: "Is Row", default: false, property: "is_row", type: "button", no_socket: true }
                ],
                "getpair": [
                    { name: "Values", default: "", property: "val" },
                    { name: "Default X", default: "0", property: "defx" },
                    { name: "Default Y", default: "0", property: "defy" }
                ],
                "getnumbers": [
                    { name: "Input", default: "", property: "val" }
                ],
                "format": [
                    { name: "Format", default: "%s", property: "fmt" },
                    { name: "Values", default: "1", property: "values" }
                ]
            },
            "Text": {
                "Strip Tags": [{ name: "Text", default: "" }],
                "Upper": [{ name: "Text", default: "" }],
                "Lower": [{ name: "Text", default: "" }],
                "Replace": [{ name: "Text", default: "" }, { name: "Search", default: "" }, { name: "Replace With", default: "" }],
                "Substring": [{ name: "Text", default: "" }, { name: "Start", default: "0" }, { name: "Length", default: "10" }],
                "Length": [{ name: "Text", default: "" }],
                "Contains": [{ name: "Text", default: "" }, { name: "Search", default: "" }],
                "Kana": [
                    { name: "Text", default: "", property: "text" },
                    { name: "Kana Mode", default: "Romaji to Hiragana", property: "mode", type: "button", no_socket: true }
                ],
                "Romaji to Karaoke": [
                    { name: "Text", default: "", property: "text" },
                    { name: "K Mode", default: "k", property: "k_mode", type: "button", no_socket: true },
                    { name: "Duration (cs)", default: "", property: "duration" }
                ],
                "To Kara": [
                    { name: "Text", default: "", property: "text" },
                    { name: "K Mode", default: "k", property: "k_mode", type: "button", no_socket: true },
                    { name: "Duration (cs)", default: "", property: "duration" }
                ]
            },
            "Library": {
                "DEFAULT": []
            },
            "Stroke": {
                "DEFAULT": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Width (px)", default: "4.0", property: "width" },
                    { name: "Vertex Mode", default: "Round", property: "join_mode", type: "button", no_socket: true },
                    { name: "Cap Mode", default: "Bezier", property: "cap_mode", type: "button", no_socket: true }
                ]
            },
            "IMG to Shape": {
                "DEFAULT": [
                    { name: "Image Path", default: "", property: "image_path" },
                    { name: "Frame (j)", default: "1", property: "frame_idx" },
                    { name: "Threshold", default: "128", property: "threshold" },
                    { name: "Tolerance", default: "1.0", property: "tolerance" },
                    { name: "Smoothing", default: "1.0", property: "alphamax" },
                    { name: "Optimization", default: "0.2", property: "opttoler" },
                    { name: "Scale Out", default: "1.0", property: "out_scale" },
                    { name: "Width Out", default: "0.0", property: "out_w" },
                    { name: "Height Out", default: "0.0", property: "out_h" },
                    { name: "Offset X", default: "0.0", property: "offset_x" },
                    { name: "Offset Y", default: "0.0", property: "offset_y" },
                    { name: "Image Scale", default: "1.0", property: "img_scale" },
                    { name: "Binarize Mode", default: "luminance", property: "bin_mode", type: "button" }
                ]
            },
            "Waveform": {
                "DEFAULT": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Thickness (px)", default: "2", property: "thickness" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "oscilloscope": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Thickness (px)", default: "2", property: "thickness" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Oscilloscope": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Thickness (px)", default: "2", property: "thickness" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "fftbars": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples / Bars", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "16000", property: "max_hz" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "FFT Bars": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples / Bars", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "16000", property: "max_hz" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "filledwave": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Filled Wave": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "radial": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "400", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "16000", property: "max_hz" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Circular Radial": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "400", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "16000", property: "max_hz" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "points": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Thickness (px)", default: "2", property: "thickness" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Points": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Width (px)", default: "400", property: "width" },
                    { name: "Height (px)", default: "60", property: "height" },
                    { name: "Samples", default: "32", property: "samples" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Thickness (px)", default: "2", property: "thickness" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ]
            },
            "Modulator": {
                "DEFAULT": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "rms": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "RMS (Volume)": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "peak": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "Peak": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "bass": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "Bass (20-250Hz)": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "mids": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "Mids (250-4kHz)": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "highs": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "Highs (4-16kHz)": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "custom": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "250", property: "max_hz" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ],
                "Custom Band": [
                    { name: "Audio Path", default: "", property: "audio_path" },
                    { name: "Tag", default: "fscy", property: "tag_name" },
                    { name: "Min Val", default: "100", property: "min_val" },
                    { name: "Max Val", default: "160", property: "max_val" },
                    { name: "Gain", default: "1.0", property: "gain" },
                    { name: "Step ms", default: "41.7", property: "step_ms" },
                    { name: "Smoothing", default: "0.2", property: "smoothing" },
                    { name: "Min Hz", default: "20", property: "min_hz" },
                    { name: "Max Hz", default: "250", property: "max_hz" },
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" }
                ]
            },
            "Benchmark Math": {
                "DEFAULT": [
                    { name: "Iterations", default: "10000", property: "iterations" }
                ]
            },
            "Text on Path": {
                "DEFAULT": [
                    { name: "Path / Shape", default: "", property: "shape" },
                    { name: "Offset", default: "0", property: "offset" },
                    { name: "Extra Angle", default: "0", property: "extra_angle" },
                    { name: "Subdivs", default: "30", property: "subdivs" }
                ]
            },
            "Ipol": {
                "DEFAULT": [
                    { name: "Duration (ms)", default: "syl.duration", property: "dur" },
                    { name: "Points / Values", default: "0, 100", property: "points" },
                    { name: "Acceleration", default: "1.0", property: "accel" }
                ]
            },
            "Synced": {
                "DEFAULT": [
                    { name: "Mode:", default: "order", property: "mode", type: "combo", values: ["order", "style", "actor", "layer", "effect"] },
                    { name: "Constant", default: "0", property: "progression_const" },
                    { name: "Fade (ms)", default: "300", property: "fade_dur" },
                    { name: "Max Extra", default: "2000", property: "max_added_time" },
                    { name: "Delay Line", default: "250", property: "delay_ms" },
                    { name: "Threshold", default: "3000", property: "max_gap_threshold" }
                ]
            },
            "Time/Synced": {
                "DEFAULT": [
                    { name: "Mode:", default: "order", property: "mode", type: "combo", values: ["order", "style", "actor", "layer", "effect"] },
                    { name: "Constant", default: "0", property: "progression_const" },
                    { name: "Fade (ms)", default: "300", property: "fade_dur" },
                    { name: "Max Extra", default: "2000", property: "max_added_time" },
                    { name: "Delay Line", default: "250", property: "delay_ms" },
                    { name: "Threshold", default: "3000", property: "max_gap_threshold" }
                ]
            },
            "Concentric Borders": {
                "DEFAULT": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Base Mode", default: "Hollow (borders)", property: "mode", type: "button" },
                    { name: "Max Rings", default: "5", property: "loop_count" },
                    { name: "Separation (px)", default: "5", property: "separation" },
                    { name: "Overlap (px)", default: "0.5", property: "overlap" },
                    { name: "Anchor", default: "relative", property: "anchor", type: "button" }
                ]
            },
            "Clip Gradient": {
                "DEFAULT": [
                    { name: "Cols", default: "5", property: "cols", visualRow: 0 },
                    { name: "Rows", default: "1", property: "rows", visualRow: 1 },
                    { name: "Angle (°)", default: "0", property: "angle", visualRow: 2 },
                    { name: "Pad Top", default: "0", property: "pad_top", no_socket: true, visualRow: 3, crossCol: "center" },
                    { name: "Pad Left", default: "0", property: "pad_left", no_socket: true, visualRow: 4, crossCol: "left" },
                    { name: "Padding (px)", default: "0", property: "padding", no_socket: true, visualRow: 4, crossCol: "center" },
                    { name: "Pad Right", default: "0", property: "pad_right", no_socket: true, visualRow: 4, crossCol: "right" },
                    { name: "Pad Bottom", default: "0", property: "pad_bottom", no_socket: true, visualRow: 5, crossCol: "center" },
                    { name: "Overlap (px)", default: "0.5", property: "overlap", visualRow: 6 },
                    { name: "Order", default: "79", property: "order", type: "button", visualRow: 7 }
                ]
            },
            "Functions/Clip Gradient": {
                "DEFAULT": [
                    { name: "Cols", default: "5", property: "cols", visualRow: 0 },
                    { name: "Rows", default: "1", property: "rows", visualRow: 1 },
                    { name: "Angle (°)", default: "0", property: "angle", visualRow: 2 },
                    { name: "Pad Top", default: "0", property: "pad_top", no_socket: true, visualRow: 3, crossCol: "center" },
                    { name: "Pad Left", default: "0", property: "pad_left", no_socket: true, visualRow: 4, crossCol: "left" },
                    { name: "Padding (px)", default: "0", property: "padding", no_socket: true, visualRow: 4, crossCol: "center" },
                    { name: "Pad Right", default: "0", property: "pad_right", no_socket: true, visualRow: 4, crossCol: "right" },
                    { name: "Pad Bottom", default: "0", property: "pad_bottom", no_socket: true, visualRow: 5, crossCol: "center" },
                    { name: "Overlap (px)", default: "0.5", property: "overlap", visualRow: 6 },
                    { name: "Order", default: "79", property: "order", type: "button", visualRow: 7 }
                ]
            },
            "Interpolator": {
                "DEFAULT": [
                    { name: "Iterator", default: "i", property: "iterator" },
                    { name: "Total", default: "N", property: "total" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "V1", default: "0", property: "v1" },
                    { name: "V2", default: "1", property: "v2" }
                ]
            },
            "Interpolador": {
                "DEFAULT": [
                    { name: "Iterator", default: "i", property: "iterator" },
                    { name: "Total", default: "N", property: "total" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "V1", default: "0", property: "v1" },
                    { name: "V2", default: "1", property: "v2" }
                ]
            },
            "Functions/Interpolator": {
                "DEFAULT": [
                    { name: "Iterator", default: "i", property: "iterator" },
                    { name: "Total", default: "N", property: "total" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "V1", default: "0", property: "v1" },
                    { name: "V2", default: "1", property: "v2" }
                ]
            },
            "Main Loop": {
                "DEFAULT": []
            },
            "Loops/Main Loop": {
                "DEFAULT": []
            },
            "MaxLoop": {
                "DEFAULT": [
                    { name: "Loop In", default: "", property: "loop_in" },
                    { name: "Start", default: "start_time", property: "start_time" },
                    { name: "End", default: "end_time", property: "end_time" }
                ],
                "normal": [
                    { name: "Loop In", default: "", property: "loop_in" }
                ],
                "fbf": [
                    { name: "Loop In", default: "", property: "loop_in" },
                    { name: "Start", default: "start_time", property: "start_time" },
                    { name: "End", default: "end_time", property: "end_time" }
                ]
            },
            "Loops/MaxLoop": {
                "DEFAULT": [
                    { name: "Loop In", default: "", property: "loop_in" },
                    { name: "Start", default: "start_time", property: "start_time" },
                    { name: "End", default: "end_time", property: "end_time" }
                ],
                "normal": [
                    { name: "Loop In", default: "", property: "loop_in" }
                ],
                "fbf": [
                    { name: "Loop In", default: "", property: "loop_in" },
                    { name: "Start", default: "start_time", property: "start_time" },
                    { name: "End", default: "end_time", property: "end_time" }
                ]
            },
            "Module": {
                "DEFAULT": [
                    { name: "Iterator (i)", default: "i", property: "iter" },
                    { name: "Total (N)", default: "N", property: "total" },
                    { name: "Sub-step (m)", default: "0", property: "sub_m" }
                ]
            },
            "Loops/Module": {
                "DEFAULT": [
                    { name: "Iterator (i)", default: "i", property: "iter" },
                    { name: "Total (N)", default: "N", property: "total" },
                    { name: "Sub-step (m)", default: "0", property: "sub_m" }
                ]
            },
            "Sys Var": {
                "DEFAULT": []
            },
            "Variables/Sys Var": {
                "DEFAULT": []
            },
            "Get Var": {
                "DEFAULT": []
            },
            "Variables/Get Var": {
                "DEFAULT": []
            },
            "Define Vars": {
                "DEFAULT": [
                    { name: "In", default: "", property: "in" }
                ]
            },
            "Variables/Define Vars": {
                "DEFAULT": [
                    { name: "In", default: "", property: "in" }
                ]
            },
            "Memory": {
                "DEFAULT": [
                    { name: "Key", default: "ref", property: "key" },
                    { name: "Value", default: "", property: "value" }
                ]
            },
            "Variables/Memory": {
                "DEFAULT": [
                    { name: "Key", default: "ref", property: "key" },
                    { name: "Value", default: "", property: "value" }
                ]
            },
            "MultiTag": {
                "DEFAULT": [
                    { name: "X", default: "0", property: "x" },
                    { name: "Y", default: "0", property: "y" }
                ]
            },
            "Basics/MultiTag": {
                "DEFAULT": [
                    { name: "X", default: "0", property: "x" },
                    { name: "Y", default: "0", property: "y" }
                ]
            },
            "MultiRandom": {
                "DEFAULT": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "R": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rs": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rr": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rc": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rd": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rm": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rds": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rcs": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rms": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Re": [
                    { name: "Options", default: "opc1, opc2, opc3", property: "options" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rfake": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Counter", default: "i", property: "counter" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rcolor": [
                    { name: "Color 1", default: "&HFFFFFF&", property: "min" },
                    { name: "Color 2", default: "&H000000&", property: "max" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "R2d": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rbool": [
                    { name: "Probability (%)", default: "50", property: "min" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rstep": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "360", property: "max" },
                    { name: "Step", default: "45", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ]
            },
            "Basics/MultiRandom": {
                "DEFAULT": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "R": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rs": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rr": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rc": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rd": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rm": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rds": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rcs": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rms": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Re": [
                    { name: "Options", default: "opc1, opc2, opc3", property: "options" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rfake": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Counter", default: "i", property: "counter" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rcolor": [
                    { name: "Color 1", default: "&HFFFFFF&", property: "min" },
                    { name: "Color 2", default: "&H000000&", property: "max" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "R2d": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "100", property: "max" },
                    { name: "Step", default: "", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rbool": [
                    { name: "Probability (%)", default: "50", property: "min" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ],
                "Rstep": [
                    { name: "Min", default: "0", property: "min" },
                    { name: "Max", default: "360", property: "max" },
                    { name: "Step", default: "45", property: "step" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Iterator", default: "", property: "iterator" }
                ]
            },
            "Manipulator": {
                "Scale": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Scale X", default: "100", property: "scale_x" },
                    { name: "Scale Y", default: "100", property: "scale_y" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Borders": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Offset (px)", default: "2.0", property: "offset_border" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Deform": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Offset X", default: "0", property: "offset_x" },
                    { name: "Offset Y", default: "0", property: "offset_y" },
                    { name: "Def Factor", default: "100", property: "factor" }
                ],
                "Position": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Offset X", default: "0", property: "offset_x" },
                    { name: "Offset Y", default: "0", property: "offset_y" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Redraw": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Density / Step", default: "2.0", property: "density" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "3D Rotate": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Rotate X", default: "0", property: "angle_x" },
                    { name: "Rotate Y", default: "0", property: "angle_y" },
                    { name: "Rotate Z", default: "0", property: "angle_z" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Reflect": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Axis", default: "y", property: "axis", type: "button" },
                    { name: "Offset X", default: "0", property: "offset_x" },
                    { name: "Offset Y", default: "0", property: "offset_y" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Matrix": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Scale X", default: "100", property: "scale_x" },
                    { name: "Scale Y", default: "100", property: "scale_y" },
                    { name: "Skew X", default: "0", property: "skew_x" },
                    { name: "Skew Y", default: "0", property: "skew_y" },
                    { name: "Rotate X", default: "0", property: "angle_x" },
                    { name: "Rotate Y", default: "0", property: "angle_y" },
                    { name: "Rotate Z", default: "0", property: "angle_z" },
                    { name: "Offset X", default: "0", property: "offset_x" },
                    { name: "Offset Y", default: "0", property: "offset_y" },
                    { name: "Offset Border", default: "0", property: "offset_border" },
                    { name: "Axis", default: "none", property: "axis", type: "button" },
                    { name: "Density", default: "0", property: "density" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ]
            },
            "Filter": {
                "Vertices": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Expr X", default: "x", property: "expr_x" },
                    { name: "Expr Y", default: "y", property: "expr_y" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Subdivs", default: "0", property: "subdivs" }
                ],
                "Group": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Rotation Step", default: "0", property: "rot_step" },
                    { name: "Scale Step", default: "100", property: "scale_step" },
                    { name: "Offset X", default: "0", property: "offset_x" },
                    { name: "Offset Y", default: "0", property: "offset_y" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Noise": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Radius X", default: "5.0", property: "radius_x" },
                    { name: "Radius Y", default: "5.0", property: "radius_y" },
                    { name: "Subdivs", default: "2.0", property: "subdivs" },
                    { name: "Seed", default: "0", property: "seed" }
                ]
            },
            "Transform": {
                "Inflate": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Ratio", default: "1.0", property: "ratio" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Skew": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Angle X", default: "0", property: "angle_x" },
                    { name: "Angle Y", default: "0", property: "angle_y" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Round Corners": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Radius (px)", default: "10.0", property: "radius" },
                    { name: "Corner Mode", default: "Round", property: "corner_mode", type: "button", no_socket: true },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Flexor": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Curve / Angle", default: "30", property: "curve" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Distort": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Target Shape", default: "", property: "target_shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Interp Mode", default: "linear", property: "interp_mode", type: "button" },
                    { name: "Energy", default: "0.35", property: "energy" },
                    { name: "Step (px)", default: "0", property: "step_px" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Distort2": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Mid Shape", default: "", property: "mid_shape" },
                    { name: "Target Shape", default: "", property: "target_shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Interp Mode", default: "linear", property: "interp_mode", type: "button" },
                    { name: "Energy", default: "0.35", property: "energy" },
                    { name: "Step (px)", default: "0", property: "step_px" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ],
                "Distort3": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Target Shape", default: "", property: "target_shape" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Cut Engine", default: "voronoi_seeded", property: "cut_mode", type: "button" },
                    { name: "Split Side", default: "auto", property: "split_side", type: "button" },
                    { name: "Interp Mode", default: "linear", property: "interp_mode", type: "button" },
                    { name: "Energy", default: "0.35", property: "energy" },
                    { name: "Step (px)", default: "0", property: "step_px" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" }
                ]
            },
            "Multi": {
                "Concentric Squares": [
                    { name: "Size", default: "100.0", property: "size" },
                    { name: "Thickness (px)", default: "4", property: "px" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "normal", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_CONCENTRIC },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Diagonal Stripes": [
                    { name: "Width", default: "70.0", property: "width" },
                    { name: "Height", default: "50.0", property: "height" },
                    { name: "Stripe Thickness", default: "6", property: "px" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_STRIPES },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Concentric Rings": [
                    { name: "Base Shape", default: "", property: "shape" },
                    { name: "Size", default: "100.0", property: "size" },
                    { name: "Border Thickness", default: "4", property: "bord" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "normal", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_CONCENTRIC },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Polygonal Mosaic": [
                    { name: "Size", default: "64.0", property: "size" },
                    { name: "Sides", default: "6", property: "sides" },
                    { name: "Rings", default: "1", property: "rings" },
                    { name: "Layers (N)", default: "25", property: "n_layers" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Multi-Shape Mosaic": [
                    { name: "Shapes", default: "", property: "shape" },
                    { name: "Width", default: "60.0", property: "width" },
                    { name: "Height", default: "50.0", property: "height" },
                    { name: "Spacing X", default: "0.0", property: "dx" },
                    { name: "Spacing Y", default: "0.0", property: "dy" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Segmented Border": [
                    { name: "Base Shape", default: "", property: "shape" },
                    { name: "Width", default: "104.0", property: "width" },
                    { name: "Height", default: "104.0", property: "height" },
                    { name: "Border Thickness", default: "4.0", property: "bord" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Segment Length", default: "20.0", property: "length" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "normal", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_BORDER },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Radial Rosette": [
                    { name: "Slices", default: "12", property: "parts" },
                    { name: "Outer Radius", default: "50.0", property: "r_out" },
                    { name: "Inner Radius", default: "0.0", property: "r_in" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "cw", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_ROSETTE },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Tunnel / Cascade": [
                    { name: "Base Shape", default: "", property: "shape" },
                    { name: "Start Size", default: "100.0", property: "size1" },
                    { name: "End Size", default: "10.0", property: "size2" },
                    { name: "Loop Steps", default: "8", property: "loop" },
                    { name: "Separation", default: "0.0", property: "separation" },
                    { name: "Angle", default: "0.0", property: "angle" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "normal", property: "order", type: "button", order_modes: ORDER_MODES_MULTI_TUNNEL },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Banner": [
                    { name: "Width", default: "200.0", property: "width" },
                    { name: "Height", default: "50.0", property: "height" },
                    { name: "Terminal", default: "Arrow", property: "tip_style", type: "button" },
                    { name: "Fold Width", default: "0.0", property: "fold_w" },
                    { name: "Border", default: "0.0", property: "bord" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Gear": [
                    { name: "Teeth Count", default: "8", property: "parts" },
                    { name: "Outer Radius", default: "60.0", property: "r_out" },
                    { name: "Root Radius", default: "45.0", property: "r_in" },
                    { name: "Hole Radius", default: "15.0", property: "r_hole" },
                    { name: "Tooth Slant", default: "0.35", property: "slant" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ]
            },
            "Walker": {
                "DEFAULT": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Progress (t)", default: "1.0", property: "progress" },
                    { name: "Start (t)", default: "0.0", property: "start_t" },
                    { name: "Subdivs", default: "30", property: "subdivs" },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true }
                ]
            },
            "Shape/Walker": {
                "DEFAULT": [
                    { name: "Shape / Text", default: "", property: "shape" },
                    { name: "Progress (t)", default: "1.0", property: "progress" },
                    { name: "Start (t)", default: "0.0", property: "start_t" },
                    { name: "Subdivs", default: "30", property: "subdivs" },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true }
                ]
            },
            "Color Gradient": {
                "DEFAULT": [
                    { name: "Progress (0-1)", default: "char.i / char.n", property: "prog" },
                    { name: "Color List", default: "#95E648,#3E750C,#ED38CA", property: "colors_str" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Tag", default: "\\1c", property: "tag_type", type: "button", no_socket: true }
                ]
            },
            "Functions/Color Gradient": {
                "DEFAULT": [
                    { name: "Progress (0-1)", default: "char.i / char.n", property: "prog" },
                    { name: "Color List", default: "#95E648,#3E750C,#ED38CA", property: "colors_str" },
                    { name: "Total (N)", default: "1", property: "total" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Tag", default: "\\1c", property: "tag_type", type: "button", no_socket: true }
                ]
            },
            "Tag Manipulator": {
                "invert": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "reset": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "extractor": [
                    { name: "Tags In", default: "", property: "tags" },
                    { name: "Target Tag", default: "frz", property: "target_tag" }
                ],
                "Invert": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "Reset": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "Extractor": [
                    { name: "Tags In", default: "", property: "tags" },
                    { name: "Target Tag", default: "frz", property: "target_tag" }
                ],
                "DEFAULT": [
                    { name: "Tags In", default: "", property: "tags" }
                ]
            },
            "Functions/Tag Manipulator": {
                "invert": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "reset": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "extractor": [
                    { name: "Tags In", default: "", property: "tags" },
                    { name: "Target Tag", default: "frz", property: "target_tag" }
                ],
                "Invert": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "Reset": [
                    { name: "Tags In", default: "", property: "tags" }
                ],
                "Extractor": [
                    { name: "Tags In", default: "", property: "tags" },
                    { name: "Target Tag", default: "frz", property: "target_tag" }
                ],
                "DEFAULT": [
                    { name: "Tags In", default: "", property: "tags" }
                ]
            },
            "Retime": {
                "DEFAULT": [
                    { name: "Tags or \\t", default: "", property: "tags" },
                    { name: "Offset In (ms)", default: "0", property: "offset_in" },
                    { name: "Offset Out (ms)", default: "0", property: "offset_out" },
                    { name: "Accel", default: "1.0", property: "accel" }
                ]
            },
            "Time/Retime": {
                "DEFAULT": [
                    { name: "Tags or \\t", default: "", property: "tags" },
                    { name: "Offset In (ms)", default: "0", property: "offset_in" },
                    { name: "Offset Out (ms)", default: "0", property: "offset_out" },
                    { name: "Accel", default: "1.0", property: "accel" }
                ]
            },
            "Synced": {
                "DEFAULT": [
                    { name: "Constant", default: "0", property: "progression_const" },
                    { name: "Fade (ms)", default: "300", property: "fade_dur" },
                    { name: "Max Extra", default: "2000", property: "max_added_time" },
                    { name: "Delay Line", default: "250", property: "delay_ms" },
                    { name: "Threshold", default: "3000", property: "max_gap_threshold" }
                ]
            },
            "Time/Synced": {
                "DEFAULT": [
                    { name: "Constant", default: "0", property: "progression_const" },
                    { name: "Fade (ms)", default: "300", property: "fade_dur" },
                    { name: "Max Extra", default: "2000", property: "max_added_time" },
                    { name: "Delay Line", default: "250", property: "delay_ms" },
                    { name: "Threshold", default: "3000", property: "max_gap_threshold" }
                ]
            },
            "Concatenate": {
                "DEFAULT": [
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ]
            },
            "Bezier Curve": {
                "Cubic 2D": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "P0", default: "0,0", property: "p0" },
                    { name: "P1", default: "50,100", property: "p1" },
                    { name: "P2", default: "150,100", property: "p2" },
                    { name: "P3", default: "200,0", property: "p3" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Subdivs", default: "100", property: "subdivs" }
                ],
                "Quadratic 2D": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "P0", default: "0,0", property: "p0" },
                    { name: "P1", default: "50,100", property: "p1" },
                    { name: "P2", default: "100,0", property: "p2" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Subdivs", default: "100", property: "subdivs" }
                ],
                "N-Degree": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "Points", default: "0,0; 50,100; 150,100; 200,0", property: "points" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Subdivs", default: "100", property: "subdivs" }
                ],
                "Constant Speed": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "P0", default: "0,0", property: "p0" },
                    { name: "P1", default: "50,100", property: "p1" },
                    { name: "P2", default: "150,100", property: "p2" },
                    { name: "P3", default: "200,0", property: "p3" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Subdivs", default: "100", property: "subdivs" }
                ],
                "Shape Contour": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "Shape", default: "", property: "shape" },
                    { name: "t", default: "0.5", property: "t" },
                    { name: "Subdivs", default: "100", property: "subdivs" }
                ],
                "Subdivide": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "P0", default: "0,0", property: "p0" },
                    { name: "P1", default: "50,100", property: "p1" },
                    { name: "P2", default: "150,100", property: "p2" },
                    { name: "P3", default: "200,0", property: "p3" },
                    { name: "t", default: "0.5", property: "t" }
                ],
                "Trajectory": [
                    { name: "Origin", default: "", property: "origin" },
                    { name: "Trajectory Mode", default: "Free Wander", property: "traj_mode", type: "button", no_socket: true },
                    { name: "Dist Range", default: "50,120", property: "dist_range" },
                    { name: "Seed", default: "1", property: "seed" },
                    { name: "Loops", default: "8", property: "loops" },
                    { name: "t", default: "0.5", property: "t" }
                ]
            },
            "Tag Oscillator": {
                "DEFAULT": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "wave": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "steps": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "noise": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Wave": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Pulses": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "0.5", property: "duty_cycle" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "pulses": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "0.5", property: "duty_cycle" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Flashes": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "flashes": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Rhythmic": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Rhythm Pattern", default: "100,50,200,50", property: "rhythm_pattern" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "rhythmic": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Rhythm Pattern", default: "100,50,200,50", property: "rhythm_pattern" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Custom": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "", property: "duty_cycle" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Dilate Step", default: "0.0", property: "dilat_step_ms" },
                    { name: "Dilate Trans", default: "0.0", property: "dilat_trans_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" },
                    { name: "Rhythm Pattern", default: "", property: "rhythm_pattern" }
                ],
                "custom": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "", property: "duty_cycle" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Dilate Step", default: "0.0", property: "dilat_step_ms" },
                    { name: "Dilate Trans", default: "0.0", property: "dilat_trans_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" },
                    { name: "Rhythm Pattern", default: "", property: "rhythm_pattern" }
                ]
            },
            "Functions/Tag Oscillator": {
                "DEFAULT": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "wave": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "steps": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "noise": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Wave": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Pulses": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "0.5", property: "duty_cycle" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "pulses": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "0.5", property: "duty_cycle" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Flashes": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "flashes": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\1c&HFF0000&,\\1c&H00FF00&,\\1c&H0000FF&", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "100.0", property: "step_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Rhythmic": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Rhythm Pattern", default: "100,50,200,50", property: "rhythm_pattern" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "rhythmic": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Rhythm Pattern", default: "100,50,200,50", property: "rhythm_pattern" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" }
                ],
                "Custom": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "", property: "duty_cycle" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Dilate Step", default: "0.0", property: "dilat_step_ms" },
                    { name: "Dilate Trans", default: "0.0", property: "dilat_trans_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" },
                    { name: "Rhythm Pattern", default: "", property: "rhythm_pattern" }
                ],
                "custom": [
                    { name: "Start Time", default: "", property: "start_time" },
                    { name: "End Time", default: "", property: "end_time" },
                    { name: "Tags", default: "\\frz30\\fry20,\\frz-20\\fry-20", property: "tags" },
                    { name: "Custom Trans In Mid", default: "", property: "custom_trans_in_mid" },
                    { name: "Step (ms)", default: "200.0", property: "step_ms" },
                    { name: "Trans (ms)", default: "", property: "trans_ms" },
                    { name: "Duty Cycle", default: "", property: "duty_cycle" },
                    { name: "Accel", default: "1.0", property: "accel" },
                    { name: "Dilate Step", default: "0.0", property: "dilat_step_ms" },
                    { name: "Dilate Trans", default: "0.0", property: "dilat_trans_ms" },
                    { name: "Seq Offset", default: "0.0", property: "offset_seq_ms" },
                    { name: "Rhythm Pattern", default: "", property: "rhythm_pattern" }
                ]
            },
            "Particles": {
                "Outline": [
                    { name: "Path / Origin", default: "", property: "shape" },
                    { name: "Particle", default: "", property: "particle_shape" },
                    { name: "Density", default: "5.0", property: "density" },
                    { name: "RedrawDist", default: "0", property: "redraw_dist" },
                    { name: "Seed", default: "0", property: "seed" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true },
                    { name: "Ignore Holes", default: false, property: "outer_only", type: "button", no_socket: true }
                ],
                "Inner Fill": [
                    { name: "Path / Origin", default: "", property: "shape" },
                    { name: "Particle", default: "", property: "particle_shape" },
                    { name: "Density", default: "5.0", property: "density" },
                    { name: "RedrawDist", default: "0", property: "redraw_dist" },
                    { name: "Seed", default: "0", property: "seed" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true }
                ]
            },
            "Functions/Particles": {
                "Outline": [
                    { name: "Path / Origin", default: "", property: "shape" },
                    { name: "Particle", default: "", property: "particle_shape" },
                    { name: "Density", default: "5.0", property: "density" },
                    { name: "RedrawDist", default: "0", property: "redraw_dist" },
                    { name: "Seed", default: "0", property: "seed" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true },
                    { name: "Ignore Holes", default: false, property: "outer_only", type: "button", no_socket: true }
                ],
                "Inner Fill": [
                    { name: "Path / Origin", default: "", property: "shape" },
                    { name: "Particle", default: "", property: "particle_shape" },
                    { name: "Density", default: "5.0", property: "density" },
                    { name: "RedrawDist", default: "0", property: "redraw_dist" },
                    { name: "Seed", default: "0", property: "seed" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Close Path", default: false, property: "close_path", type: "button", no_socket: true }
                ]
            },
            "IMG to pixels": {
                "DEFAULT": [
                    { name: "Image Path", default: "", property: "image_path" },
                    { name: "Particle", default: "", property: "particle_shape" },
                    { name: "Frame", default: "1", property: "frame" },
                    { name: "Step", default: "2", property: "step" },
                    { name: "Alpha", default: "128", property: "alpha_threshold" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Anchor", default: "Center", property: "anchor", type: "button" },
                    { name: "Numpad Order", default: "79", property: "order", type: "button" }
                ]
            },
            "Kana Transliteration": {
                "Romaji to Hiragana": [{ name: "Text", default: "" }],
                "Romaji to Katakana": [{ name: "Text", default: "" }],
                "Hiragana to Romaji": [{ name: "Text", default: "" }],
                "Katakana to Romaji": [{ name: "Text", default: "" }]
            },
            "Slicer": {
                "Grid 1D/2D": [
                    { name: "Shape", default: "", property: "shape" },
                    { name: "Cols", default: "2", property: "cols" },
                    { name: "Rows", default: "2", property: "rows" },
                    { name: "Angle", default: "0", property: "angle" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Accel X", default: "1.0", property: "accel" },
                    { name: "Accel Y", default: "1.0", property: "accel_y" },
                    { name: "Text Scale", default: "1.0", property: "text_scale" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "hex": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "tri": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "dia": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "ring": [
                    { name: "Shape", default: "" },
                    { name: "Ring Width", default: "10" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "ray": [
                    { name: "Shape", default: "" },
                    { name: "Step Angle", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "quad": [
                    { name: "Shape", default: "" },
                    { name: "Min Size", default: "10" },
                    { name: "Stop Prob", default: "0.45" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "bez": [
                    { name: "Shape", default: "" },
                    { name: "Grid Size", default: "20" },
                    { name: "Amplitude", default: "1.5" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "voronoi": [
                    { name: "Shape", default: "" },
                    { name: "Cell Size", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "ashlar": [
                    { name: "Shape", default: "" },
                    { name: "Min Width", default: "10" },
                    { name: "Max Width", default: "40" },
                    { name: "Row Height", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "brick": [
                    { name: "Shape", default: "" },
                    { name: "Width", default: "30" },
                    { name: "Height", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "mondrian": [
                    { name: "Shape", default: "" },
                    { name: "Min Size", default: "12" },
                    { name: "Stop Prob", default: "0.45" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "herringbone": [
                    { name: "Shape", default: "" },
                    { name: "Length", default: "30" },
                    { name: "Thickness", default: "10" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "delaunay": [
                    { name: "Shape", default: "" },
                    { name: "Cell Size", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "scallop": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "12" },
                    { name: "Angle", default: "0" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "web": [
                    { name: "Shape", default: "" },
                    { name: "Rings", default: "5" },
                    { name: "Rays", default: "12" },
                    { name: "Chaos", default: "0.2" },
                    { name: "Center X", default: "0" },
                    { name: "Center Y", default: "0" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "rhombille": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "octagon": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "kagome": [
                    { name: "Shape", default: "" },
                    { name: "Radius", default: "15" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "jigsaw": [
                    { name: "Shape", default: "" },
                    { name: "Piece Size", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "truchet": [
                    { name: "Shape", default: "" },
                    { name: "Cell Size", default: "20" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "circuit": [
                    { name: "Shape", default: "" },
                    { name: "Cell Size", default: "20" },
                    { name: "Trace Width", default: "5" },
                    { name: "Via Prob", default: "0.2" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ],
                "pattern": [
                    { name: "Shape", default: "" },
                    { name: "Pattern Shape", default: "m 50 0 b 22 0 0 22 0 50 b 0 78 22 100 50 100 b 78 100 100 78 100 50 b 100 22 78 0 50 0" },
                    { name: "Cell Size", default: "20" },
                    { name: "Shape Size", default: "16" },
                    { name: "Stagger", default: "false" },
                    { name: "Positive Mode", default: "false" },
                    { name: "Text Scale", default: "1.0" },
                    { name: "Pre-Offset", default: "0", property: "pre_offset" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" },
                    { name: "Bleed", default: "0", property: "overlap" },
                    { name: "Order", default: "79", property: "order", type: "button" }
                ]
            },
            "Array": {
                "Grid": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Cols", default: "5", property: "cols" },
                    { name: "Rows", default: "3", property: "rows" },
                    { name: "Spacing X", default: "0", property: "spacing_x" },
                    { name: "Spacing Y", default: "0", property: "spacing_y" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Formation": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Formation", default: "", property: "formation" },
                    { name: "Explosion", default: "0", property: "explosion" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Rings": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Rings", default: "3", property: "rings" },
                    { name: "Count / Ring", default: "", property: "count_per_ring" },
                    { name: "Radius", default: "50", property: "radius" },
                    { name: "Radius Step", default: "30", property: "radius_step" },
                    { name: "Rotate Step", default: "0", property: "rotate_step" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Spiral": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Count", default: "20", property: "count" },
                    { name: "Turns", default: "2.0", property: "turns" },
                    { name: "Max Radius", default: "100", property: "max_radius" },
                    { name: "Angle Step", default: "0", property: "angle_step" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Scatter": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Count", default: "20", property: "count" },
                    { name: "Width", default: "150", property: "area_width" },
                    { name: "Height", default: "100", property: "area_height" },
                    { name: "Seed", default: "1", property: "seed" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ],
                "Hex": [
                    { name: "Particle", default: "", property: "particle" },
                    { name: "Cols", default: "5", property: "cols" },
                    { name: "Rows", default: "3", property: "rows" },
                    { name: "Spacing", default: "0", property: "spacing" },
                    { name: "Scale", default: "1.0", property: "scale" },
                    { name: "Factor (t)", default: "1.0", property: "t" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button" },
                    { name: "Tags", default: "", property: "tags" }
                ]
            },
            "Union & Divide": {
                "Divide (PolyTree)": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Fill Rule", default: "EvenOdd", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "DIVIDE": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Fill Rule", default: "EvenOdd", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "Dividir (PolyTree)": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Fill Rule", default: "EvenOdd", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "Union (Merge/Union)": [
                    { name: "Shape In (A)", default: "", property: "shape" },
                    { name: "Shape In (B)", default: "", property: "shape_b" },
                    { name: "Fill Rule", default: "NonZero", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" }
                ],
                "UNION": [
                    { name: "Shape In (A)", default: "", property: "shape" },
                    { name: "Shape In (B)", default: "", property: "shape_b" },
                    { name: "Fill Rule", default: "NonZero", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" }
                ],
                "Unir (Merge/Union)": [
                    { name: "Shape In (A)", default: "", property: "shape" },
                    { name: "Shape In (B)", default: "", property: "shape_b" },
                    { name: "Fill Rule", default: "NonZero", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" }
                ],
                "Divide (Sub-paths)": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "SUB-PATHS": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "Dividir (Sub-rutas)": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ],
                "DEFAULT": [
                    { name: "Shape In", default: "", property: "shape" },
                    { name: "Fill Rule", default: "EvenOdd", property: "fill_type", type: "button" },
                    { name: "Auto-Intersect", default: "1", property: "clean_self_intersect", type: "button" },
                    { name: "Anchor", default: "pieces", property: "anchor", type: "button" },
                    { name: "Order", default: "79", property: "order", type: "button", order_modes: ORDER_MODES_2D_PATH }
                ]
            },
            "Clipper": {
                "difference": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "DIFF": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "intersection": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "INTER": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "union": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "UNION": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "xor": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "XOR": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "offset": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Delta (px)", default: "0.0", property: "delta" },
                    { name: "Join Mode", default: "round", property: "join_type", type: "button" },
                    { name: "End Mode", default: "closed_polygon", property: "end_type", type: "button" },
                    { name: "Miter Limit", default: "2.0", property: "miter_limit" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "OFFSET": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Delta (px)", default: "0.0", property: "delta" },
                    { name: "Join Mode", default: "round", property: "join_type", type: "button" },
                    { name: "End Mode", default: "closed_polygon", property: "end_type", type: "button" },
                    { name: "Miter Limit", default: "2.0", property: "miter_limit" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "minkowski_sum": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "MINK +": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "minkowski_diff": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "MINK -": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ],
                "DEFAULT": [
                    { name: "Shape A (Subject)", default: "", property: "shape_a" },
                    { name: "Shape B (Clip)", default: "", property: "shape_b" },
                    { name: "Delta (px)", default: "0.0", property: "delta" },
                    { name: "Subj Fill", default: "evenodd", property: "subj_fill", type: "button" },
                    { name: "Clip Fill", default: "evenodd", property: "clip_fill", type: "button" },
                    { name: "Join Mode", default: "round", property: "join_type", type: "button" },
                    { name: "End Mode", default: "closed_polygon", property: "end_type", type: "button" },
                    { name: "Miter Limit", default: "2.0", property: "miter_limit" },
                    { name: "Post-Offset", default: "", property: "post_offset" },
                    { name: "Clean Dist", default: "0.0", property: "clean_dist" },
                    { name: "Strictly Simple", default: "0", property: "strictly_simple", type: "button" },
                    { name: "Reverse Subj", default: "0", property: "reverse_subj", type: "button" },
                    { name: "Reverse Clip", default: "0", property: "reverse_clip", type: "button" },
                    { name: "Anchor", default: "center", property: "anchor", type: "button" },
                    { name: "Output Type", default: "Shape", property: "out_mode", type: "button" }
                ]
            },
            "Builder": {
                "DEFAULT": [
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_splitter": [
                    { name: "Split By", default: "syl", property: "split_by", type: "button", no_socket: true },
                    { name: "Source", default: "active_unit", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_splitter_field": [
                    { name: "Split By", default: "syl", property: "split_by", type: "button", no_socket: true },
                    { name: "Source", default: "text_field", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_multi": [
                    { name: "Source", default: "active_unit", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_multi_field": [
                    { name: "Source", default: "text_field", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_custom": [
                    { name: "Delim", default: ",", property: "delim", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_splitter": [
                    { name: "Split Mode", default: "subpaths", property: "shape_split_mode", type: "button", no_socket: true },
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_multi": [
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_custom": [
                    { name: "Delim", default: ",", property: "delim", type: "button", no_socket: true },
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ]
            },
            "Basics/Builder": {
                "DEFAULT": [
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_splitter": [
                    { name: "Split By", default: "syl", property: "split_by", type: "button", no_socket: true },
                    { name: "Source", default: "active_unit", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_splitter_field": [
                    { name: "Split By", default: "syl", property: "split_by", type: "button", no_socket: true },
                    { name: "Source", default: "text_field", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_multi": [
                    { name: "Source", default: "active_unit", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_multi_field": [
                    { name: "Source", default: "text_field", property: "source", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "text_custom": [
                    { name: "Delim", default: ",", property: "delim", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Text", default: "", property: "custom_text", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_splitter": [
                    { name: "Split Mode", default: "subpaths", property: "shape_split_mode", type: "button", no_socket: true },
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_multi": [
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Repeat", default: "2", property: "repeat", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ],
                "shape_custom": [
                    { name: "Delim", default: ",", property: "delim", type: "button", no_socket: true },
                    { name: "Layout", default: "auto", property: "shape_layout", type: "button", no_socket: true },
                    { name: "Reset \\r", default: "true", property: "inject_r", type: "button", no_socket: true },
                    { name: "Tags", default: "", property: "Tags" },
                    { name: "In1", default: "", property: "In1" },
                    { name: "In2", default: "", property: "In2" }
                ]
            }
        };

        const ANCHOR_PROFILES = {
            shape: [
                { full: "center", short: "Center" },
                { full: "origin", short: "Origin" },
                { full: "relative", short: "Relative" },
                { full: "absolute", short: "Absolute" }
            ],
            piece: [
                { full: "pieces", short: "Pieces" },
                { full: "relative", short: "Relative" },
                { full: "relative2", short: "Relative2" },
                { full: "origin", short: "Origin" },
                { full: "center", short: "Center" },
                { full: "parent_org", short: "Parent Org" },
                { full: "pos", short: "Pos" },
                { full: "absolute", short: "Absolute" }
            ],
            anim: [
                { full: "relative", short: "Relative" },
                { full: "center", short: "Center" },
                { full: "origin", short: "Origin" }
            ],
            trajectory: [
                { full: "center", short: "Center" },
                { full: "origin", short: "Origin" },
                { full: "first_point", short: "First Pt" }
            ],
            cardinal: [
                { full: "center", short: "Center" },
                { full: "topleft", short: "TopLeft" },
                { full: "topright", short: "TopRight" },
                { full: "bottomleft", short: "BottomLeft" },
                { full: "bottomright", short: "BottomRight" }
            ]
        };

        const SLICER_ANCHOR_MODES = ANCHOR_PROFILES.piece;
        const GEOMETRIC_ANCHOR_MODES = ANCHOR_PROFILES.shape;
        const SHAPE_ANCHOR_MODES = ANCHOR_PROFILES.shape;
        const ANCHOR_MODES = SLICER_ANCHOR_MODES;

        const OUT_MODES = [
            { full: "shape", short: "Shape" },
            { full: "clip", short: "\\clip" },
            { full: "iclip", short: "\\iclip" },
            { full: "loops", short: "Loops" },
            { full: "pieces", short: "Pieces" }
        ];

        function getSpecFromSpecsTable(nodeKey, modeKey) {
            if (!nodeKey) return null;
            const cleanKey = String(nodeKey).replace(/^[^/]+\//, "").trim();
            const spec = MODE_INPUT_SPECS[cleanKey] || MODE_INPUT_SPECS[nodeKey];
            if (spec) {
                if (Array.isArray(spec)) return spec;
                if (modeKey && Array.isArray(spec[modeKey])) return spec[modeKey];
                if (Array.isArray(spec["DEFAULT"])) return spec["DEFAULT"];
                const val = Object.values(spec)[0];
                return Array.isArray(val) ? val : null;
            }
            return null;
        }

        function updateNodeModeInputs(node) {
            if (!node) return;

            // Strict single-owner guard: custom nodes manage their own slots, widgets, and size
            if (window.PyxisUINodeLifecycle && typeof window.PyxisUINodeLifecycle.isCustomSlotOwner === "function") {
                if (window.PyxisUINodeLifecycle.isCustomSlotOwner(node)) {
                    window.PyxisUINodeLifecycle.reconcileNode(node);
                    return;
                }
            }

            const modeInfo = getTitleModeInfo(node);
            const title = String(node.title || node.type || "");
            const nodeKey = modeInfo ? modeInfo.key : (node.type || title);

            let specList = null;
            const isSysVar = title.includes("Sys Var") || title.includes("SysVar");
            if (isSysVar) {
                const varName = String((node.properties ? (node.properties.var_name || node.properties.variable) : "") || "").trim();
                const cleanV = varName.toLowerCase().replace("fx.", "");
                if (MODE_INPUT_SPECS["Sys Var"] && MODE_INPUT_SPECS["Sys Var"][cleanV]) {
                    specList = MODE_INPUT_SPECS["Sys Var"][cleanV];
                } else if (MODE_INPUT_SPECS["Variables/Sys Var"] && MODE_INPUT_SPECS["Variables/Sys Var"][cleanV]) {
                    specList = MODE_INPUT_SPECS["Variables/Sys Var"][cleanV];
                } else if (MODE_INPUT_SPECS["Sys Var"] && MODE_INPUT_SPECS["Sys Var"][varName]) {
                    specList = MODE_INPUT_SPECS["Sys Var"][varName];
                } else {
                    specList = [];
                }
            } else if (modeInfo) {
                const curMode = modeInfo.currentFull;
                if (nodeKey === "Basics/Math") {
                    const catMode = String(node.properties ? (node.properties["category"] || "basic") : "basic").toLowerCase();
                    if (!node.properties) node.properties = {};
                    node.properties.expandable = (catMode === "basic");
                    const secMode = String(node.properties ? (node.properties["operation"] || (catMode === "basic" ? "add" : "round")) : "add").toLowerCase();
                    specList = (MODE_INPUT_SPECS["Basics/Math"] && MODE_INPUT_SPECS["Basics/Math"][secMode]) || MODE_INPUT_SPECS["Basics/Math"]["add"];
                    const MATH_OUTPUT_SPECS = {
                        "polar": [{ name: "X", type: "data" }, { name: "Y", type: "data" }],
                        "intersect": [{ name: "X", type: "data" }, { name: "Y", type: "data" }, { name: "t", type: "data" }],
                        "circle": [{ name: "Center X", type: "data" }, { name: "Center Y", type: "data" }, { name: "Radius", type: "data" }],
                        "rotate": [{ name: "Out", type: "data" }, { name: "X", type: "data" }, { name: "Y", type: "data" }, { name: "Z", type: "data" }],
                        "quadratic": [{ name: "Roots", type: "data" }],
                        "cubic": [{ name: "Roots", type: "data" }],
                        "resolve": [{ name: "Roots", type: "data" }],
                        "equation": [{ name: "Roots", type: "data" }],
                        "gauss": [{ name: "Solutions", type: "data" }],
                        "matrix": [{ name: "Out", type: "data" }, { name: "Det", type: "data" }],
                        "getpair": [{ name: "X", type: "data" }, { name: "Y", type: "data" }]
                    };
                    const reqOut = MATH_OUTPUT_SPECS[secMode] || [{ name: "Out", type: "data" }];
                    const curOutNames = (node.outputs || []).map(o => o.name).join("|");
                    const reqOutNames = reqOut.map(o => o.name).join("|");
                    if (curOutNames !== reqOutNames) {
                        window.PyxisUINodeLifecycle.reconcileSlotsByProperty(node, null, reqOut);
                    }
                } else if (nodeKey === "Array") {
                    const secMode = node.properties ? (node.properties["mode"] || "Grid") : "Grid";
                    specList = (MODE_INPUT_SPECS["Array"] && MODE_INPUT_SPECS["Array"][secMode]) || MODE_INPUT_SPECS["Array"]["Grid"];
                } else if (nodeKey === "Time to Frame" || nodeKey === "Time/Time to Frame" || nodeKey === "Tiempo a Frame") {
                    const secMode = node.properties ? (node.properties["source"] || "Custom") : "Custom";
                    specList = (MODE_INPUT_SPECS[nodeKey] && MODE_INPUT_SPECS[nodeKey][secMode]) || (MODE_INPUT_SPECS["Time to Frame"] && MODE_INPUT_SPECS["Time to Frame"][secMode]) || MODE_INPUT_SPECS["Time to Frame"]["DEFAULT"];
                } else if (nodeKey === "Frame to Time" || nodeKey === "Time/Frame to Time" || nodeKey === "Frame a Tiempo") {
                    const secMode = node.properties ? (node.properties["source"] || "Custom") : "Custom";
                    specList = (MODE_INPUT_SPECS[nodeKey] && MODE_INPUT_SPECS[nodeKey][secMode]) || (MODE_INPUT_SPECS["Frame to Time"] && MODE_INPUT_SPECS["Frame to Time"][secMode]) || MODE_INPUT_SPECS["Frame to Time"]["DEFAULT"];
                } else if (nodeKey === "Builder" || nodeKey === "Basics/Builder" || title.includes("Builder") || title.includes("Constructor")) {
                    const secMode = String(node.properties ? (node.properties["sub_mode"] || "splitter") : "splitter").toLowerCase();
                    const curM = String((modeInfo ? modeInfo.currentFull : (node.properties ? node.properties.mode : "text")) || "text").toLowerCase();
                    const combinedKey = `${curM}_${secMode}`;
                    const srcVal = String(node.properties ? (node.properties.source || "active_unit") : "active_unit").toLowerCase();
                    if ((combinedKey === "text_splitter" || combinedKey === "text_multi") && srcVal === "text_field") {
                        const fieldKey = `${combinedKey}_field`;
                        specList = (MODE_INPUT_SPECS["Builder"] && MODE_INPUT_SPECS["Builder"][fieldKey]) || (MODE_INPUT_SPECS["Builder"] && MODE_INPUT_SPECS["Builder"][combinedKey]);
                    } else {
                        specList = (MODE_INPUT_SPECS["Builder"] && (MODE_INPUT_SPECS["Builder"][combinedKey] || MODE_INPUT_SPECS["Builder"][secMode])) || (MODE_INPUT_SPECS["Builder"] && MODE_INPUT_SPECS["Builder"]["DEFAULT"]);
                    }
                } else {
                    specList = getSpecFromSpecsTable(nodeKey, curMode);
                }

                if ((nodeKey === "Transform" || nodeKey === "Shape/Transform") && String(curMode).toLowerCase() === "distort3" && Array.isArray(specList)) {
                    const DISTORT3_ROW_SIZE_SPECS = {
                        "voronoi_seeded": [],
                        "path_segments": [
                            { name: "Segments", default: "", property: "cut_size_x" },
                            { name: "Gap (px)", default: "", property: "cut_size_y" }
                        ],
                        "grid": [
                            { name: "Cols", default: "", property: "cut_size_x" },
                            { name: "Rows", default: "", property: "cut_size_y" }
                        ],
                        "hex": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "tri": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "diamond": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "rings": [{ name: "Ring Width", default: "", property: "cut_size_x" }],
                        "rays": [{ name: "Step Angle", default: "", property: "cut_size_x" }],
                        "voronoi": [{ name: "Cell Size", default: "", property: "cut_size_x" }],
                        "delaunay": [{ name: "Cell Size", default: "", property: "cut_size_x" }],
                        "cubes": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "octagon": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "kagome": [{ name: "Radius", default: "", property: "cut_size_x" }],
                        "jigsaw": [{ name: "Piece Size", default: "", property: "cut_size_x" }],
                        "truchet": [{ name: "Cell Size", default: "", property: "cut_size_x" }],
                        "brick": [
                            { name: "Width", default: "", property: "cut_size_x" },
                            { name: "Height", default: "", property: "cut_size_y" }
                        ],
                        "herringbone": [
                            { name: "Length", default: "", property: "cut_size_x" },
                            { name: "Thickness", default: "", property: "cut_size_y" }
                        ],
                        "web": [
                            { name: "Rings", default: "", property: "cut_size_x" },
                            { name: "Rays", default: "", property: "cut_size_y" }
                        ],
                        "quad": [
                            { name: "Min Size", default: "", property: "cut_size_x" },
                            { name: "Stop Prob", default: "", property: "cut_size_y" }
                        ],
                        "mondrian": [
                            { name: "Min Size", default: "", property: "cut_size_x" },
                            { name: "Stop Prob", default: "", property: "cut_size_y" }
                        ],
                        "bezier": [
                            { name: "Grid Size", default: "", property: "cut_size_x" },
                            { name: "Amplitude", default: "", property: "cut_size_y" }
                        ],
                        "scallop": [
                            { name: "Radius", default: "", property: "cut_size_x" },
                            { name: "Angle", default: "", property: "cut_size_y" }
                        ],
                        "ashlar": [
                            { name: "Min Width", default: "", property: "cut_size_x" },
                            { name: "Row Height", default: "", property: "cut_size_y" }
                        ],
                        "circuit": [
                            { name: "Cell Size", default: "", property: "cut_size_x" },
                            { name: "Trace Width", default: "", property: "cut_size_y" }
                        ],
                        "modular": [
                            { name: "Cell Size", default: "", property: "cut_size_x" },
                            { name: "Shape Size", default: "", property: "cut_size_y" },
                            { name: "Cut Shape", default: "", property: "cut_pattern_shape" }
                        ]
                    };
                    const curCutMode = String((node.properties && node.properties.cut_mode) || "voronoi_seeded").toLowerCase();
                    const extraRows = DISTORT3_ROW_SIZE_SPECS[curCutMode] || [];
                    if (extraRows.length > 0) {
                        const cutIdx = specList.findIndex(s => s && s.property === "cut_mode");
                        if (cutIdx !== -1) {
                            const updated = specList.slice(0, cutIdx + 1).concat(extraRows, specList.slice(cutIdx + 1));
                            specList = updated;
                        }
                    }
                }

                if (nodeKey === "MultiRandom") {
                    if (!node.properties) node.properties = {};
                    if (curMode === "Rcolor") {
                        if (node.properties.min === "0" || node.properties.min === "50" || node.properties.min === undefined) {
                            node.properties.min = "&HFFFFFF&";
                        }
                        if (node.properties.max === "100" || node.properties.max === "360" || node.properties.max === undefined) {
                            node.properties.max = "&H000000&";
                        }
                    } else if (curMode === "Rstep") {
                        if (node.properties.max === "100" || node.properties.max === "&H000000&") {
                            node.properties.max = "360";
                        }
                        if (node.properties.step === "" || node.properties.step === undefined) {
                            node.properties.step = "45";
                        }
                        if (node.properties.min && (node.properties.min.startsWith("&H") || node.properties.min.startsWith("#"))) {
                            node.properties.min = "0";
                        }
                    } else if (curMode === "Rbool") {
                        if (node.properties.min === "0" || (node.properties.min && (node.properties.min.startsWith("&H") || node.properties.min.startsWith("#")))) {
                            node.properties.min = "50";
                        }
                    } else if (curMode === "Re") {
                        if (node.properties.options === undefined || node.properties.options === "") {
                            node.properties.options = "opc1, opc2, opc3";
                        }
                    } else if (curMode === "Rfake") {
                        if (node.properties.counter === undefined || node.properties.counter === "") {
                            node.properties.counter = "i";
                        }
                        if (node.properties.min && (node.properties.min.startsWith("&H") || node.properties.min.startsWith("#"))) {
                            node.properties.min = "0";
                        }
                        if (node.properties.max && (node.properties.max.startsWith("&H") || node.properties.max.startsWith("#"))) {
                            node.properties.max = "100";
                        }
                    } else {
                        if (node.properties.min && (node.properties.min.startsWith("&H") || node.properties.min.startsWith("#"))) {
                            node.properties.min = "0";
                        }
                        if (node.properties.max && (node.properties.max.startsWith("&H") || node.properties.max.startsWith("#") || node.properties.max === "360")) {
                            node.properties.max = "100";
                        }
                    }
                }
                if (nodeKey === "Manipulator" || nodeKey === "Shape/Manipulator" || title.includes("Manipulator") || title.includes("Manipulador")) {
                    if (curMode === "Matrix" || curMode === "Matriz") {
                        if (node.properties.axis === undefined || node.properties.axis === "y") {
                            node.properties.axis = "none";
                        }
                        if (node.properties.offset_border === undefined || node.properties.offset_border === "0.0") {
                            node.properties.offset_border = "0";
                        }
                    }
                }
                if (nodeKey === "Union & Divide" || nodeKey === "Shape/Union & Divide" || title.includes("Union & Divide") || title.includes("Unir y Dividir")) {
                    if (!node.properties) node.properties = {};
                    const curModeLower = String(curMode || "").toLowerCase();
                    const curAnchorLower = String(node.properties.anchor || "").trim().toLowerCase();
                    if (curModeLower.includes("union")) {
                        if (!["center", "origin", "relative", "absolute"].includes(curAnchorLower)) {
                            node.properties.anchor = "center";
                        }
                    } else {
                        if (!["pieces", "relative", "relative2", "parent_org", "pos", "absolute"].includes(curAnchorLower)) {
                            node.properties.anchor = "pieces";
                        }
                    }
                }
                if (nodeKey === "Tag Manipulator" || nodeKey === "Functions/Tag Manipulator" || nodeKey === "Tags/Tag Manipulator" || title.includes("Tag Manipulator") || title.includes("Manipulador de Tags")) {
                    if (curMode === "Extractor") {
                        window.PyxisUINodeLifecycle.reconcileSlotsByProperty(node, null, [
                            { name: "String", type: "data", label: "String" },
                            { name: "Value", type: "data", label: "Value" },
                            { name: "Raw String", type: "data", label: "Raw String" }
                        ]);
                    } else {
                        window.PyxisUINodeLifecycle.reconcileSlotsByProperty(node, null, [
                            { name: "Tags Out", type: "data", label: "Tags Out" }
                        ]);
                    }
                }
                if (nodeKey === "Retime" || nodeKey === "Time/Retime" || title.includes("Retime")) {
                    const reqRetimeOutputs = [
                        { name: "\\t Out", type: "data", label: "\\t Out" },
                        { name: "Start Time", type: "data", label: "Start Time" },
                        { name: "End Time", type: "data", label: "End Time" },
                        { name: "Duration", type: "data", label: "Duration" }
                    ];
                    window.PyxisUINodeLifecycle.reconcileSlotsByProperty(node, null, reqRetimeOutputs);
                }
                if (nodeKey === "Animation" || nodeKey === "Functions/Animation" || title.includes("Animation")) {
                    const isAlpha = (curMode === "alpha" || (node.properties && String(node.properties.mode).toLowerCase() === "alpha"));
                    const reqAnimationOutputs = isAlpha ? [
                        { name: "Shape Out", type: "data", label: "Shape Out" },
                        { name: "Tags", type: "data", label: "Tags" },
                        { name: "Frame", type: "data", label: "Frame" },
                        { name: "Frames List", type: "data", label: "Frames List" }
                    ] : [
                        { name: "Shape", type: "data", label: "Shape" },
                        { name: "Frame", type: "data", label: "Frame" },
                        { name: "Frames List", type: "data", label: "Frames List" }
                    ];
                    window.PyxisUINodeLifecycle.reconcileSlotsByProperty(node, null, reqAnimationOutputs);
                }
            }

            if (!specList) {
                specList = getSpecFromSpecsTable(title, modeInfo ? modeInfo.currentFull : null) || 
                           (node.type ? getSpecFromSpecsTable(node.type, modeInfo ? modeInfo.currentFull : null) : null);
            }

            if (!Array.isArray(specList)) {
                if (node.inputs && node.inputs.length > 0) {
                    specList = node.inputs.map(inp => {
                        const name = inp.name;
                        const propKey = inp.property || (inp.name && inp.name.startsWith("In") ? inp.name : name.toLowerCase());
                        const defVal = (node.properties && node.properties[propKey] !== undefined) ? String(node.properties[propKey]) : "";
                        return { name: name, default: defVal, property: propKey };
                    });
                }
            }

            if (!Array.isArray(specList) || specList.length === 0) return;

            const oldInputs = node.inputs ? [...node.inputs] : [];
            node.inputs = [];
            node.widgets = [];

            const fullSpecList = [...specList];
            if (node.properties && node.properties.expandable) {
                const existingNames = new Set(fullSpecList.map(s => s.name));
                oldInputs.forEach(oldInp => {
                    if (oldInp && oldInp.name && !existingNames.has(oldInp.name) && (oldInp.name.startsWith("In") || oldInp.name.startsWith("in"))) {
                        existingNames.add(oldInp.name);
                        const pKey = oldInp.property || oldInp.name;
                        const defVal = (node.properties && node.properties[pKey] !== undefined) ? String(node.properties[pKey]) : "";
                        fullSpecList.push({ name: oldInp.name, default: defVal, property: pKey });
                    }
                });
            }

            const graph = node.graph || (window.LGraphCanvas && window.LGraphCanvas.active_canvas ? window.LGraphCanvas.active_canvas.graph : null);
            const remainingOldInputs = [...oldInputs];

            const isTagManip = (nodeKey === "Tag Manipulator" || nodeKey === "Functions/Tag Manipulator" || nodeKey === "Tags/Tag Manipulator" || title.includes("Tag Manipulator") || title.includes("Manipulador de Tags"));
            const startY = isTagManip ? 15 : 11;
            const isExpandable = Boolean(node.properties && node.properties.expandable);
            const headerSpecs = isExpandable ? fullSpecList.filter(s => !(s.name && (s.name.startsWith("In") || s.name.startsWith("in")))) : fullSpecList;
            const inSpecs = isExpandable ? fullSpecList.filter(s => s.name && (s.name.startsWith("In") || s.name.startsWith("in"))) : [];

            fullSpecList.forEach((spec, idx) => {
                const portName = spec.name;
                const propKey = spec.property || portName;
                if (!node.properties) node.properties = {};
                if (node.properties[propKey] === undefined) {
                    node.properties[propKey] = spec.default;
                }
                
                const oldInpIdx = remainingOldInputs.findIndex(i => (i && i.property && i.property === propKey) || (i && i.name && (i.name === portName || i.name === propKey)));
                let linkId = null;
                if (oldInpIdx !== -1) {
                    const oldInp = remainingOldInputs[oldInpIdx];
                    linkId = oldInp.link;
                    remainingOldInputs.splice(oldInpIdx, 1);
                }

                let rowIdx = (spec.visualRow !== undefined) ? spec.visualRow : idx;
                if (isExpandable) {
                    const isInputSlot = Boolean(spec.name && (spec.name.startsWith("In") || spec.name.startsWith("in")));
                    if (isInputSlot) {
                        const inIdx = inSpecs.indexOf(spec);
                        rowIdx = headerSpecs.length + 1 + inIdx;
                    } else {
                        const hIdx = headerSpecs.indexOf(spec);
                        rowIdx = (hIdx !== -1) ? hIdx : idx;
                    }
                }
                const yPos = startY + rowIdx * 23;
                const isNoSocket = !!spec.no_socket;

                if (!isNoSocket) {
                    if (linkId !== null && linkId !== undefined && graph && graph.links && graph.links[linkId]) {
                        const linkObj = graph.links[linkId];
                        if (Array.isArray(linkObj)) {
                            linkObj[4] = node.inputs.length;
                        } else if (typeof linkObj === "object") {
                            linkObj.target_slot = node.inputs.length;
                        }
                    }

                    const dotY = yPos + 9;
                    node.inputs.push({
                        name: portName,
                        type: 0,
                        link: linkId,
                        pos: [10, dotY],
                        label: " ",
                        property: propKey
                    });
                }

                const curVal = String(node.properties[propKey] !== undefined ? node.properties[propKey] : spec.default);
                const w = node.addWidget("text", portName, curVal, function(val) {
                    const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                    if (node.properties) {
                        node.properties[propKey] = cleanVal;
                    }
                    if (node.computeSize) {
                        const sz = node.computeSize();
                        const isAnimNode = Boolean(
                            nodeKey === "Animation" || 
                            nodeKey === "Functions/Animation" || 
                            (node.type && (node.type === "Animation" || node.type === "Functions/Animation")) ||
                            (title && title.includes("Animation"))
                        );
                        if (isAnimNode) {
                            const curW = Math.max(
                                (node._customSize && node._customSize[0] > 0) ? node._customSize[0] : 0,
                                (node._manual_width !== undefined) ? node._manual_width : 0,
                                (node.size && node.size[0] > 0) ? node.size[0] : 0
                            );
                            const curH = Math.max(
                                (node._customSize && node._customSize[1] > 0) ? node._customSize[1] : 0,
                                (node._manual_height !== undefined) ? node._manual_height : 0,
                                (node.size && node.size[1] > 0) ? node.size[1] : 0
                            );
                            node.size[0] = Math.max(curW, sz[0]);
                            node.size[1] = Math.max(curH, sz[1]);
                            node._customSize = [node.size[0], node.size[1]];
                            if (node._manual_width !== undefined) node._manual_width = node.size[0];
                            if (node._manual_height !== undefined) node._manual_height = node.size[1];
                        } else {
                            const manualW = (node._manual_width !== undefined) ? node._manual_width : 0;
                            node.size[0] = manualW > 0 ? Math.max(manualW, sz[0]) : sz[0];
                            node.size[1] = sz[1];
                        }
                    }
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                });
                w.property = propKey;
                w._visualRow = rowIdx;
                if (spec.crossCol) {
                    w._crossCol = spec.crossCol;
                    w._boxW = 28;
                    w._boxX = spec.crossCol === "left" ? 14 : (spec.crossCol === "right" ? 78 : 46);
                }
                w.last_y = yPos;
                w.y = yPos;

                if (spec.type === "button" || portName === "Order" || portName === "Numpad Order" || propKey === "order" || propKey === "numpad_order") {
                    w.type = "custom";
                    w.isCyclicButtonWidget = true;
                    w.isPointInside = function(x, y, node) {
                        const drawY = (w.last_y !== undefined) ? w.last_y : (w.y || 0);
                        const bX = (w._btnX !== undefined) ? w._btnX : 20;
                        const bW = (w._btnW !== undefined) ? w._btnW : 75;
                        return x >= bX - 2 && x <= bX + bW + 2 && y >= drawY - 2 && y <= drawY + 20;
                    };
                    if (portName === "Binarize Mode") {
                        const BIN_MODES = [
                            { full: "luminance", short: "Luminance", i18nKey: "nodes.modes.luminance" },
                            { full: "silhouette", short: "Silhouette", i18nKey: "nodes.modes.silhouette" },
                            { full: "borders", short: "Borders", i18nKey: "nodes.modes.borders" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curB = String((n.properties && n.properties.bin_mode) ? n.properties.bin_mode : (w.value || "luminance")).toLowerCase();
                            const bObj = BIN_MODES.find(m => m.full.toLowerCase() === curB || m.short.toLowerCase() === curB || (curB.includes("lumin") && m.full === "luminance") || (curB.includes("gris") && m.full === "luminance") || (curB.includes("sil") && m.full === "silhouette") || (curB.includes("bord") && m.full === "borders")) || BIN_MODES[0];

                            let displayTxt = bObj.short;
                            if (bObj.i18nKey) {
                                if (window.t) displayTxt = window.t(bObj.i18nKey);
                                else if (window.PyxisI18n && window.PyxisI18n.t) displayTxt = window.PyxisI18n.t(bObj.i18nKey);
                            }

                            ctx.save();
                            ctx.font = "bold 11px monospace";

                            const textW = ctx.measureText(displayTxt).width;
                            const btnX = 22;
                            const btnW = Math.max(75, Math.round(textW + 18));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(displayTxt, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curB = String((node.properties && node.properties.bin_mode) ? node.properties.bin_mode : "luminance").toLowerCase();
                            const curIdx = BIN_MODES.findIndex(m => m.full.toLowerCase() === curB || m.short.toLowerCase() === curB || (curB.includes("lumin") && m.full === "luminance") || (curB.includes("gris") && m.full === "luminance") || (curB.includes("sil") && m.full === "silhouette") || (curB.includes("bord") && m.full === "borders"));
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % BIN_MODES.length);
                            const nextObj = BIN_MODES[nextIdx];
                            node.properties.bin_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("bin_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);

                            if (window.PyxisApiClient && window.PyxisApiClient.hasMethod('trace_image_api')) {
                                node._isTracing = true;
                                window.PyxisApiClient.assets.traceImage(node.properties).then(res => {
                                    node._isTracing = false;
                                    if (res && res.shape) {
                                        node._lastTracedShape = res.shape;
                                    }
                                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                                }).catch(() => { node._isTracing = false; });
                            }
                        };
                    } else if (portName === "Relative" || portName === "Relativo" || portName === "Relative Mode" || portName === "Modo Relativo") {
                        const REL_MODES = [
                            { full: "1", short: "Relativo" },
                            { full: "0", short: "Absoluto" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curR = String((n.properties && n.properties.relative !== undefined) ? n.properties.relative : (w.value || "1")).trim();
                            const rObj = REL_MODES.find(m => m.full === curR || m.short.toLowerCase() === curR.toLowerCase()) || REL_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(rObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curR = String((node.properties && node.properties.relative !== undefined) ? node.properties.relative : "1").trim();
                            const curIdx = REL_MODES.findIndex(m => m.full === curR || m.short.toLowerCase() === curR.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % REL_MODES.length);
                            const nextObj = REL_MODES[nextIdx];
                            node.properties.relative = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("relative-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Split Axis" || portName === "Eje de División") {
                        const AXIS_MODES = [
                            { full: "both", short: "Ambos" },
                            { full: "x", short: "Solo X" },
                            { full: "y", short: "Solo Y" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curA = String((n.properties && n.properties.axis) ? n.properties.axis : (w.value || "both")).trim().toLowerCase();
                            const aObj = AXIS_MODES.find(m => m.full.toLowerCase() === curA || m.short.toLowerCase() === curA) || AXIS_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(aObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curA = String((node.properties && node.properties.axis) ? node.properties.axis : "both").trim().toLowerCase();
                            const curIdx = AXIS_MODES.findIndex(m => m.full.toLowerCase() === curA || m.short.toLowerCase() === curA);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % AXIS_MODES.length);
                            const nextObj = AXIS_MODES[nextIdx];
                            node.properties.axis = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("axis-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Terminal" || portName === "Tip Style" || portName === "Terminal Style") {
                        const BANNER_TERMINAL_MODES = [
                            { full: "Arrow", short: "Arrow" },
                            { full: "Notch", short: "Notch" },
                            { full: "Flat", short: "Flat" },
                            { full: "Round", short: "Round" },
                            { full: "Concave", short: "Concave" },
                            { full: "Chamfer", short: "Chamfer" },
                            { full: "Slant", short: "Slant" },
                            { full: "Backslant", short: "Backslant" },
                            { full: "Trapezoid", short: "Trapezoid" },
                            { full: "Brace", short: "Brace" },
                            { full: "Fishtail", short: "Fishtail" },
                            { full: "Crown", short: "Crown" },
                            { full: "Shield", short: "Shield" },
                            { full: "Wave", short: "Wave" },
                            { full: "Sawtooth", short: "Sawtooth" },
                            { full: "Step", short: "Step" },
                            { full: "Hexagon", short: "Hexagon" },
                            { full: "Ticket", short: "Ticket" },
                            { full: "Diamond", short: "Diamond" },
                            { full: "Pennant", short: "Pennant" },
                            { full: "BannerCut", short: "BannerCut" },
                            { full: "Scroll", short: "Scroll" },
                            { full: "Flame", short: "Flame" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curT = String((n.properties && n.properties.tip_style) ? n.properties.tip_style : (w.value || "Arrow")).trim();
                            const tObj = BANNER_TERMINAL_MODES.find(m => m.full.toLowerCase() === curT.toLowerCase() || m.short.toLowerCase() === curT.toLowerCase()) || BANNER_TERMINAL_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            const btnX = 22;
                            const btnW = 85;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(tObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curT = String((node.properties && node.properties.tip_style) ? node.properties.tip_style : (w.value || "Arrow")).trim();
                            const curIdx = BANNER_TERMINAL_MODES.findIndex(m => m.full.toLowerCase() === curT.toLowerCase() || m.short.toLowerCase() === curT.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % BANNER_TERMINAL_MODES.length);
                            const nextObj = BANNER_TERMINAL_MODES[nextIdx];
                            node.properties.tip_style = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("tip_style-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Anchor" || portName === "Anclaje") {
                        function getAnchorListAndDef(targetNode) {
                            const t = String((targetNode && (targetNode.title || targetNode.type)) || "");
                            if (t.includes("Animation") || (targetNode.type && String(targetNode.type).includes("Animation"))) {
                                return { list: ANCHOR_PROFILES.anim, def: "relative" };
                            }
                            if (t.includes("IMG to pixels") || (targetNode.type && String(targetNode.type).includes("IMG to pixels"))) {
                                return { list: ANCHOR_PROFILES.cardinal, def: "center" };
                            }
                            if (t.includes("Move by Tags") || t.includes("Move by Return") || t.includes("Move by Shadtrick") || (targetNode.type && (String(targetNode.type).includes("Move by Tags") || String(targetNode.type).includes("Move by Return") || String(targetNode.type).includes("Move by Shadtrick")))) {
                                return { list: ANCHOR_PROFILES.trajectory, def: "center" };
                            }
                            const isMulti = t.includes("Multi") || (targetNode.type && String(targetNode.type).includes("Multi"));
                            if (isMulti) {
                                const isLoop = String((targetNode.properties && (targetNode.properties.loop_mode || targetNode.properties.out_mode)) || "").toLowerCase().includes("loop");
                                if (isLoop) {
                                    return { list: ANCHOR_PROFILES.piece, def: "pieces" };
                                }
                                return { list: ANCHOR_PROFILES.shape, def: "center" };
                            }
                            const isUnionDivide = t.includes("Union & Divide") || t.includes("Unir y Dividir") || (targetNode.type && (String(targetNode.type).includes("Union & Divide") || String(targetNode.type).includes("Unir y Dividir")));
                            if (isUnionDivide) {
                                const isUnionMode = String((targetNode.properties && targetNode.properties.mode) || "").toLowerCase().includes("union");
                                if (isUnionMode) {
                                    return { list: ANCHOR_PROFILES.shape, def: "center" };
                                }
                                return { list: ANCHOR_PROFILES.piece, def: "pieces" };
                            }
                            const isSlicerLike = t.includes("Slicer") || t.includes("Array") || t.includes("Concentric Borders") || t.includes("Particles") || (targetNode.type && (String(targetNode.type).includes("Slicer") || String(targetNode.type).includes("Array") || String(targetNode.type).includes("Concentric Borders") || String(targetNode.type).includes("Particles")));
                            if (isSlicerLike) {
                                return { list: ANCHOR_PROFILES.piece, def: t.includes("Concentric") ? "relative" : "pieces" };
                            }
                            if (t.includes("Clipper") || (targetNode.type && String(targetNode.type).includes("Clipper"))) {
                                return { list: ANCHOR_PROFILES.shape, def: "relative" };
                            }
                            // Monolithic shapes (Manipulator, Transform, Filter, Multi in Shape mode, IMG to Shape)
                            return { list: ANCHOR_PROFILES.shape, def: "center" };
                        }

                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const { list: anchorList, def: defAnchor } = getAnchorListAndDef(n);
                            const curA = String((n.properties && n.properties.anchor) ? n.properties.anchor : (w.value || defAnchor)).trim();
                            const aObj = anchorList.find(m => m.full.toLowerCase() === curA.toLowerCase() || m.short.toLowerCase() === curA.toLowerCase()) || anchorList[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";

                            const isImgToPx = (n.title && n.title.includes("IMG to pixels")) || (n.type && String(n.type).includes("IMG to pixels"));
                            const textW = ctx.measureText(aObj.short).width;
                            const btnX = 22;
                            const btnW = isImgToPx ? 85 : Math.max(75, Math.round(textW + 18));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(aObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const { list: anchorList, def: defAnchor } = getAnchorListAndDef(node);
                            const curA = String((node.properties && node.properties.anchor) ? node.properties.anchor : (w.value || defAnchor)).trim();
                            const curIdx = anchorList.findIndex(m => m.full.toLowerCase() === curA.toLowerCase() || m.short.toLowerCase() === curA.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % anchorList.length);
                            const nextObj = anchorList[nextIdx];
                            node.properties.anchor = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("anchor-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Output Type") {
                        function getOutModesList(n) {
                            return [
                                { full: "Shape", short: "Shape" },
                                { full: "Clip", short: "\\clip" },
                                { full: "iClip", short: "\\iclip" }
                            ];
                        }
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const modes = getOutModesList(n);
                            const defVal = modes[0] ? modes[0].full : "Shape";
                            const curO = (n.properties && n.properties.out_mode) ? n.properties.out_mode : (w.value || defVal);
                            const oObj = modes.find(m => m.full.toLowerCase() === String(curO).toLowerCase()) || modes[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";

                            const textW = ctx.measureText(oObj.short).width;
                            const btnX = 22;
                            const btnW = Math.max(75, Math.round(textW + 18));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(oObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const modes = getOutModesList(node);
                            const defVal = modes[0] ? modes[0].full : "Shape";
                            const curO = (node.properties && node.properties.out_mode) ? node.properties.out_mode : defVal;
                            const curIdx = modes.findIndex(m => m.full.toLowerCase() === String(curO).toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % modes.length);
                            const nextObj = modes[nextIdx];
                            node.properties.out_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("out_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Base Mode" || portName === "Modo Anillo") {
                        const BORDER_BASE_MODES = [
                            { full: "Hollow (borders)", short: "Hollow" },
                            { full: "Filled Base (filled_borders)", short: "Filled" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curM = (n.properties && n.properties.mode) ? n.properties.mode : (w.value || "Hollow (borders)");
                            const mObj = BORDER_BASE_MODES.find(m => m.full === curM || (String(curM).includes("Hueco") && m.full.includes("Hollow")) || (String(curM).includes("Relleno") && m.full.includes("Filled"))) || BORDER_BASE_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const modeLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Mode:") : "Mode:";
                            ctx.fillText(modeLabel, 22, drawY + 13);

                            const modoLabelW = ctx.measureText(modeLabel).width;
                            const btnX = Math.round(22 + modoLabelW + 4);
                            const btnW = 68;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curM = (node.properties && node.properties.mode) ? node.properties.mode : "Hollow (borders)";
                            const curIdx = BORDER_BASE_MODES.findIndex(m => m.full === curM || m.short === curM || m.full.toLowerCase() === String(curM).toLowerCase() || (String(curM).includes("Hueco") && m.full.includes("Hollow")) || (String(curM).includes("Relleno") && m.full.includes("Filled")));
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % BORDER_BASE_MODES.length);
                            const nextObj = BORDER_BASE_MODES[nextIdx];
                            node.properties.mode = nextObj.full;
                            if (node.properties.modo !== undefined) delete node.properties.modo;
                            w.value = nextObj.full;
                            if (node.computeSize) node.size = node.computeSize();
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("border-mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Order" || portName === "Numpad Order" || propKey === "order" || propKey === "numpad_order") {
                        const ORDER_MODES_1D = [
                            { full: "normal", short: "Normal", i18nKey: "nodes.modes.order_1d.normal" },
                            { full: "reverse", short: "Invert", i18nKey: "nodes.modes.order_1d.reverse" },
                            { full: "center_to_edges", short: "Center", i18nKey: "nodes.modes.order_1d.center_to_edges" },
                            { full: "edges_to_center", short: "Edges", i18nKey: "nodes.modes.order_1d.edges_to_center" },
                            { full: "random", short: "Rand", i18nKey: "nodes.modes.order_1d.random" }
                        ];

                        function get1DOrderObj(val) {
                            const s = String(val || "normal").trim().toLowerCase();
                            if (s === "normal" || s === "0") return ORDER_MODES_1D[0];
                            if (s === "reverse" || s === "invert" || s.includes("invert") || s.includes("rev")) return ORDER_MODES_1D[1];
                            if (s === "center_to_edges" || (s.startsWith("centr") && (s.includes("extremo") || s.includes("edge") || s.includes("end") || s.includes("out")))) return ORDER_MODES_1D[2];
                            if (s === "edges_to_center" || ((s.startsWith("extrem") || s.startsWith("edge") || s.startsWith("out")) && (s.includes("centr") || s.includes("center")))) return ORDER_MODES_1D[3];
                            if (s === "center" || s === "centro" || s.startsWith("centr")) return ORDER_MODES_1D[2];
                            if (s === "edges" || s === "extremos" || s.startsWith("extrem") || s.startsWith("edge")) return ORDER_MODES_1D[3];
                            if (s === "random" || s.includes("aleat") || s.includes("rand")) return ORDER_MODES_1D[4];
                            return ORDER_MODES_1D.find(m => m.full.toLowerCase() === s || m.short.toLowerCase() === s) || ORDER_MODES_1D[0];
                        }

                        function get2DOrderObj(val) {
                            const s = String(val || "79").trim().toLowerCase();
                            return ORDER_MODES_2D.find(m => m.full.toLowerCase() === s || m.short.toLowerCase() === s) || ORDER_MODES_2D[0];
                        }

                        function getCustomOrderObj(val, modes) {
                            const s = String(val || (modes[0] ? modes[0].full : "normal")).trim().toLowerCase();
                            const found = modes.find(m => m.full.toLowerCase() === s || m.short.toLowerCase() === s);
                            if (found) return found;
                            if (s === "reverse" || s.includes("invert") || s.includes("rev")) {
                                const inv = modes.find(m => m.full.includes("invert") || m.full.includes("reverse") || m.full === "31" || m.full === "ccw");
                                if (inv) return inv;
                            }
                            if (s.includes("odd") || s.includes("even") || s.includes("par")) {
                                const oe = modes.find(m => m.full.includes("odd"));
                                if (oe) return oe;
                            }
                            if (s.includes("rand") || s.includes("aleat")) {
                                const rd = modes.find(m => m.full.includes("rand"));
                                if (rd) return rd;
                            }
                            return modes[0] || { full: "normal", short: "Normal" };
                        }

                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const propKeyToUse = w.property || "order";
                            const is1D = (spec && spec.order_dim === "1d");
                            const customModes = (spec && spec.order_modes) ? spec.order_modes : (w.spec && w.spec.order_modes ? w.spec.order_modes : null);
                            const activeModes = customModes || (is1D ? ORDER_MODES_1D : ORDER_MODES_2D);
                            const defaultVal = activeModes[0] ? activeModes[0].full : (is1D ? "normal" : "79");
                            const rawO = (n.properties && n.properties[propKeyToUse] !== undefined) ? n.properties[propKeyToUse] : (w.value || defaultVal);
                            const oObj = customModes ? getCustomOrderObj(rawO, customModes) : (is1D ? get1DOrderObj(rawO) : get2DOrderObj(rawO));

                            let displayTxt = oObj.short;
                            if (oObj.i18nKey) {
                                if (window.t) displayTxt = window.t(oObj.i18nKey);
                                else if (window.PyxisI18n && window.PyxisI18n.t) displayTxt = window.PyxisI18n.t(oObj.i18nKey);
                            }

                            ctx.save();
                            ctx.font = "bold 11px monospace";

                            const btnX = 22;
                            const textW = ctx.measureText(displayTxt).width;
                            const btnW = Math.max(75, Math.round(textW + 16));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(displayTxt, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const propKeyToUse = w.property || "order";
                            const is1D = (w.spec && w.spec.order_dim === "1d");
                            const customModes = (w.spec && w.spec.order_modes) ? w.spec.order_modes : ((spec && spec.order_modes) ? spec.order_modes : null);
                            const activeModes = customModes || (is1D ? ORDER_MODES_1D : ORDER_MODES_2D);
                            const defaultVal = activeModes[0] ? activeModes[0].full : (is1D ? "normal" : "79");

                            const rawO = (node.properties && node.properties[propKeyToUse] !== undefined) ? node.properties[propKeyToUse] : (w.value || defaultVal);
                            const curObj = customModes ? getCustomOrderObj(rawO, customModes) : (is1D ? get1DOrderObj(rawO) : get2DOrderObj(rawO));
                            const curIdx = activeModes.indexOf(curObj);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % activeModes.length);
                            const nextObj = activeModes[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties[propKeyToUse] = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("order-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Vertex Mode" || portName === "Union Mode" || portName === "Join Mode" || propKey === "join_mode" || propKey === "join_type") {
                        const JOIN_MODES = [
                            { full: "round", short: "Round" },
                            { full: "miter", short: "Miter" },
                            { full: "square", short: "Square" },
                            { full: "bevel", short: "Bevel" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curKey = (n.properties && n.properties.join_type !== undefined) ? "join_type" : (propKey || "join_mode");
                            const curJ = (n.properties && n.properties[curKey]) ? n.properties[curKey] : (w.value || "round");
                            const jObj = JOIN_MODES.find(m => m.full.toLowerCase() === String(curJ).toLowerCase() || m.short.toLowerCase() === String(curJ).toLowerCase()) || JOIN_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const jLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Join:") : "Join:";
                            ctx.fillText(jLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(jLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(jObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curKey = (node.properties && node.properties.join_type !== undefined) ? "join_type" : (propKey || "join_mode");
                            const curJ = (node.properties && node.properties[curKey]) ? node.properties[curKey] : "round";
                            let curIdx = JOIN_MODES.findIndex(m => m.full.toLowerCase() === String(curJ).toLowerCase() || m.short.toLowerCase() === String(curJ).toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % JOIN_MODES.length);
                            const nextObj = JOIN_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties[curKey] = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("join_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "End Mode" || propKey === "end_type") {
                        const END_MODES = [
                            { full: "closed_polygon", short: "Closed Poly" },
                            { full: "closed_line", short: "Closed Line" },
                            { full: "open_round", short: "Open Round" },
                            { full: "open_square", short: "Open Square" },
                            { full: "open_butt", short: "Open Butt" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curE = String((n.properties && n.properties.end_type) ? n.properties.end_type : (w.value || "closed_polygon")).trim().toLowerCase();
                            const eObj = END_MODES.find(m => m.full.toLowerCase() === curE || m.short.toLowerCase() === curE) || END_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const eLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("End:") : "End:";
                            ctx.fillText(eLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(eLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 85;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(eObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curE = String((node.properties && node.properties.end_type) ? node.properties.end_type : "closed_polygon").trim().toLowerCase();
                            const curIdx = END_MODES.findIndex(m => m.full.toLowerCase() === curE || m.short.toLowerCase() === curE);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % END_MODES.length);
                            const nextObj = END_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.end_type = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("end_type-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Subj Fill" || portName === "Clip Fill" || propKey === "subj_fill" || propKey === "clip_fill") {
                        const FILL_MODES = [
                            { full: "evenodd", short: "EvenOdd" },
                            { full: "nonzero", short: "NonZero" },
                            { full: "positive", short: "Positive" },
                            { full: "negative", short: "Negative" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curKey = propKey || (portName.includes("Subj") ? "subj_fill" : "clip_fill");
                            const curF = String((n.properties && n.properties[curKey]) ? n.properties[curKey] : (w.value || "evenodd")).trim().toLowerCase();
                            const fObj = FILL_MODES.find(m => m.full.toLowerCase() === curF || m.short.toLowerCase() === curF) || FILL_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const isSubj = (curKey === "subj_fill" || portName.includes("Subj"));
                            const rawLabel = isSubj ? "Subj Fill:" : "Clip Fill:";
                            const fLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(rawLabel) : rawLabel;
                            ctx.fillText(fLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(fLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(fObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curKey = propKey || (portName.includes("Subj") ? "subj_fill" : "clip_fill");
                            const curF = String((node.properties && node.properties[curKey]) ? node.properties[curKey] : (w.value || "evenodd")).trim().toLowerCase();
                            const curIdx = FILL_MODES.findIndex(m => m.full.toLowerCase() === curF || m.short.toLowerCase() === curF);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % FILL_MODES.length);
                            const nextObj = FILL_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties[curKey] = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("fill-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Strictly Simple" || portName === "Reverse Subj" || portName === "Reverse Clip" ||
                               propKey === "strictly_simple" || propKey === "reverse_subj" || propKey === "reverse_clip") {
                        const curKey = propKey || (portName.toLowerCase().replace(/\s+/g, "_"));
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = (n.properties && n.properties[curKey] !== undefined) ? n.properties[curKey] : (w.value || "0");
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            let rawLabel = "Simple:";
                            if (curKey === "reverse_subj" || portName.includes("Subj")) rawLabel = "Rev Subj:";
                            else if (curKey === "reverse_clip" || portName.includes("Clip")) rawLabel = "Rev Clip:";
                            const bLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(rawLabel) : rawLabel;
                            ctx.fillText(bLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(bLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 55;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = isChecked ? "#1e3a8a" : "#12161f";
                            ctx.strokeStyle = isChecked ? "#38bdf8" : "#475569";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = isChecked ? "#7dd3fc" : "#94a3b8";
                            ctx.textAlign = "center";
                            ctx.fillText(isChecked ? "TRUE" : "FALSE", btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = (node.properties && node.properties[curKey] !== undefined) ? node.properties[curKey] : "0";
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                            const nextVal = !isChecked ? "1" : "0";
                            if (!node.properties) node.properties = {};
                            node.properties[curKey] = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState(`${curKey}-change`);
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Cap Mode" || propKey === "cap_mode") {
                        const CAP_MODES = [
                            { full: "Bezier", short: "Bezier" },
                            { full: "Square", short: "Square" },
                            { full: "Flat", short: "Flat" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curC = (n.properties && n.properties.cap_mode) ? n.properties.cap_mode : (w.value || "Bezier");
                            const cObj = CAP_MODES.find(m => m.full.toLowerCase() === curC.toLowerCase() || (curC.toLowerCase() === "round" && m.full === "Bezier")) || CAP_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const cLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Cap:") : "Cap:";
                            ctx.fillText(cLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(cLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 68;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(cObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curC = (node.properties && node.properties.cap_mode) ? node.properties.cap_mode : "Bezier";
                            let curIdx = CAP_MODES.findIndex(m => m.full.toLowerCase() === curC.toLowerCase());
                            if (curIdx === -1 && curC.toLowerCase() === "round") curIdx = 0;
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % CAP_MODES.length);
                            const nextObj = CAP_MODES[nextIdx];
                            node.properties.cap_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("cap_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (node.type === "Basics/Math" && (propKey === "cycle" || propKey === "sign" || propKey === "reals" || propKey === "is_row")) {
                        const defaultBool = (propKey === "reals");
                        const labelText = portName + ":";
                        const computeBoolBtnMetrics = function() {
                            const trLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(labelText) : labelText;
                            const labelW = getExactTextWidth(trLabel, "bold 11px monospace");
                            const btnX = Math.round(22 + labelW + 8);
                            w._btnX = btnX;
                            w._btnW = 32;
                            return { trLabel, btnX };
                        };
                        computeBoolBtnMetrics();
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = (n.properties && n.properties[propKey] !== undefined) ? n.properties[propKey] : (w.value !== undefined ? w.value : defaultBool);
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const trLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(labelText) : labelText;
                            ctx.fillText(trLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(trLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const boxSize = 16;
                            w._btnX = btnX; w._btnW = 32;

                            ctx.fillStyle = isChecked ? "#0f766e" : "#12161f";
                            ctx.strokeStyle = isChecked ? "#2dd4bf" : "#475569";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY + 1, boxSize, boxSize, 4);
                            ctx.fill();
                            ctx.stroke();

                            if (isChecked) {
                                ctx.fillStyle = "#ffffff";
                                ctx.textAlign = "center";
                                ctx.font = "bold 11px sans-serif";
                                ctx.fillText("✓", btnX + boxSize / 2, drawY + 13);
                            }
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = (node.properties && node.properties[propKey] !== undefined) ? node.properties[propKey] : defaultBool;
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                            const nextVal = !isChecked;
                            if (!node.properties) node.properties = {};
                            node.properties[propKey] = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("math_" + propKey + "-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (node.type === "Basics/Math" && (propKey === "seq_mode" || propKey === "get" || propKey === "axis" || propKey === "matrix_op")) {
                        const getCycleList = function(n) {
                            if (propKey === "seq_mode") {
                                const op = String((n.properties && n.properties.operation) || "i").toLowerCase();
                                return op === "count"
                                    ? ["none", "+,-", "A,B", "mxA", "A>B", "ABA", "ABB", "ABC", "ACB", "N,n"]
                                    : ["+,-", "A,B", "mxA", "A>B", "ABA", "ABB", "ABC", "ACB", "N,n"];
                            }
                            if (propKey === "get") return ["xy", "x", "y"];
                            if (propKey === "axis") return ["z", "x", "y"];
                            return ["mul", "add", "sub", "neg", "det", "inverse", "identity", "rotate", "eq", "toarray"];
                        };
                        const labelText = portName + ":";
                        const computeCycleBtnMetrics = function(n) {
                            const list = getCycleList(n);
                            const curRaw = String((n.properties && n.properties[propKey] !== undefined) ? n.properties[propKey] : (w.value || list[0]));
                            const curVal = list.find(v => v.toLowerCase() === curRaw.toLowerCase()) || list[0];
                            const trLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(labelText) : labelText;
                            const labelW = getExactTextWidth(trLabel, "bold 11px monospace");
                            const valW = getExactTextWidth(curVal, "bold 11px monospace");
                            w._btnX = Math.round(22 + labelW + 6);
                            w._btnW = Math.max(48, Math.round(valW + 18));
                        };
                        computeCycleBtnMetrics(node);
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const list = getCycleList(n);
                            const curRaw = String((n.properties && n.properties[propKey] !== undefined) ? n.properties[propKey] : (w.value || list[0]));
                            const curVal = list.find(v => v.toLowerCase() === curRaw.toLowerCase()) || list[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const trLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(labelText) : labelText;
                            ctx.fillText(trLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(trLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const valW = ctx.measureText(curVal).width;
                            const btnW = Math.max(48, Math.round(valW + 18));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#14b8a6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#99f6e4";
                            ctx.textAlign = "center";
                            ctx.fillText(curVal, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const list = getCycleList(node);
                            const curRaw = String((node.properties && node.properties[propKey] !== undefined) ? node.properties[propKey] : list[0]);
                            const curIdx = list.findIndex(v => v.toLowerCase() === curRaw.toLowerCase());
                            const nextVal = list[(curIdx === -1 ? 0 : (curIdx + 1) % list.length)];
                            if (!node.properties) node.properties = {};
                            node.properties[propKey] = nextVal;
                            w.value = nextVal;
                            computeCycleBtnMetrics(node);
                            if (node.computeSize) {
                                const sz = node.computeSize();
                                const manualW = (node._manual_width !== undefined) ? node._manual_width : 0;
                                node.size = [manualW > 0 ? Math.max(manualW, sz[0]) : sz[0], sz[1]];
                            }
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("math_" + propKey + "-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Close Path" || portName === "Cerrar Trazo" || propKey === "close_path") {
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = (n.properties && n.properties.close_path !== undefined) ? n.properties.close_path : (w.value || false);
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const closeLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Close Path:") : "Close Path:";
                            ctx.fillText(closeLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(closeLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const boxSize = 16;
                            const btnW = 32;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = isChecked ? "#0f766e" : "#12161f";
                            ctx.strokeStyle = isChecked ? "#2dd4bf" : "#475569";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY + 1, boxSize, boxSize, 4);
                            ctx.fill();
                            ctx.stroke();

                            if (isChecked) {
                                ctx.fillStyle = "#ffffff";
                                ctx.textAlign = "center";
                                ctx.font = "bold 11px sans-serif";
                                ctx.fillText("✓", btnX + boxSize / 2, drawY + 13);
                            }
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = (node.properties && node.properties.close_path !== undefined) ? node.properties.close_path : false;
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                            const nextVal = !isChecked;
                            if (!node.properties) node.properties = {};
                            node.properties.close_path = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("close_path-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Ignore Holes" || propKey === "outer_only") {
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = (n.properties && n.properties.outer_only !== undefined) ? n.properties.outer_only : (w.value || false);
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const ignoreLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Ignore Holes:") : "Ignore Holes:";
                            ctx.fillText(ignoreLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(ignoreLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const boxSize = 16;
                            const btnW = 32;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = isChecked ? "#0f766e" : "#12161f";
                            ctx.strokeStyle = isChecked ? "#2dd4bf" : "#475569";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY + 1, boxSize, boxSize, 4);
                            ctx.fill();
                            ctx.stroke();

                            if (isChecked) {
                                ctx.fillStyle = "#ffffff";
                                ctx.textAlign = "center";
                                ctx.font = "bold 11px sans-serif";
                                ctx.fillText("✓", btnX + boxSize / 2, drawY + 13);
                            }
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = (node.properties && node.properties.outer_only !== undefined) ? node.properties.outer_only : false;
                            const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                            const nextVal = !isChecked;
                            if (!node.properties) node.properties = {};
                            node.properties.outer_only = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("outer_only-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Cut Engine" || propKey === "cut_mode") {
                        const CUT_SHORT_LABELS = {
                            "voronoi_seeded": "Voronoi*",
                            "path_segments": "Path Seg",
                            "grid": "Grid",
                            "hex": "Hex",
                            "tri": "Tri",
                            "diamond": "Diamond",
                            "rings": "Rings",
                            "voronoi": "Voronoi",
                            "delaunay": "Delaunay",
                            "brick": "Brick",
                            "jigsaw": "Jigsaw",
                            "circuit": "Circuit",
                            "kagome": "Kagome",
                            "cubes": "Cubes",
                            "herringbone": "Chevron",
                            "mondrian": "Mondrian",
                            "truchet": "Truchet",
                            "scallop": "Scallop",
                            "ashlar": "Ashlar",
                            "bezier": "Bezier",
                            "octagon": "Octagon",
                            "rays": "Rays",
                            "web": "Web",
                            "quad": "Quad",
                            "modular": "Modular"
                        };
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curCut = String((n.properties && n.properties.cut_mode) ? n.properties.cut_mode : (w.value || "voronoi_seeded")).toLowerCase();
                            const shortText = CUT_SHORT_LABELS[curCut] || curCut;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const cLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Cut:") : "Cut:";
                            ctx.fillText(cLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(cLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = Math.max(72, Math.ceil(ctx.measureText(shortText).width + 16));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(shortText, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            if (typeof window.openMeshGridPicker === "function") {
                                window.openMeshGridPicker(node, w, null, { propKey: "cut_mode", includeSeeded: true });
                            }
                        };
                    } else if (portName === "Split Side" || propKey === "split_side") {
                        const SPLIT_SIDES = ["auto", "target", "source"];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curS = String((n.properties && n.properties.split_side) ? n.properties.split_side : (w.value || "auto")).toLowerCase();
                            const key = SPLIT_SIDES.includes(curS) ? curS : "auto";
                            const disp = window.t ? window.t("nodes.distort3.side." + key) : key;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const sLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Side:") : "Side:";
                            ctx.fillText(sLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(sLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = Math.max(68, Math.ceil(ctx.measureText(disp).width + 16));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(disp, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curS = String((node.properties && node.properties.split_side) ? node.properties.split_side : "auto").toLowerCase();
                            const curIdx = SPLIT_SIDES.indexOf(curS);
                            const nextVal = SPLIT_SIDES[(curIdx === -1) ? 0 : ((curIdx + 1) % SPLIT_SIDES.length)];
                            node.properties.split_side = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("split_side-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Interp Mode" || propKey === "interp_mode") {
                        const INTERP_MODES = ["linear", "rigid_blend", "intrinsic", "arap", "sdf"];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curI = String((n.properties && n.properties.interp_mode) ? n.properties.interp_mode : (w.value || "linear")).toLowerCase();
                            const key = INTERP_MODES.includes(curI) ? curI : "linear";
                            const disp = window.t ? window.t("nodes.transform.interp." + key) : key;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const iLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Interp:") : "Interp:";
                            ctx.fillText(iLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(iLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = Math.max(72, Math.ceil(ctx.measureText(disp).width + 16));
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(disp, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curI = String((node.properties && node.properties.interp_mode) ? node.properties.interp_mode : "linear").toLowerCase();
                            const curIdx = INTERP_MODES.indexOf(curI);
                            const nextVal = INTERP_MODES[(curIdx === -1) ? 0 : ((curIdx + 1) % INTERP_MODES.length)];
                            node.properties.interp_mode = nextVal;
                            w.value = nextVal;
                            if (typeof node.computeSize === "function") {
                                const sz = node.computeSize();
                                if (window.PyxisUICanvasKit && window.PyxisUICanvasKit.isVec2(sz)) {
                                    node.setSize([Math.max(node.size[0], sz[0]), sz[1]]);
                                }
                            }
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("interp_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Corner Mode" || propKey === "corner_mode") {
                        const CORNER_MODES = [
                            { full: "Round", short: "Bezier" },
                            { full: "Bevel", short: "Bevel" },
                            { full: "Miter", short: "Lowpoly" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curC = (n.properties && n.properties.corner_mode) ? n.properties.corner_mode : (w.value || "Round");
                            const cObj = CORNER_MODES.find(m => m.full.toLowerCase() === curC.toLowerCase() || (m.short.toLowerCase() === curC.toLowerCase())) || CORNER_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const cLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Corner:") : "Corner:";
                            ctx.fillText(cLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(cLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 68;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(cObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curC = (node.properties && node.properties.corner_mode) ? node.properties.corner_mode : "Round";
                            let curIdx = CORNER_MODES.findIndex(m => m.full.toLowerCase() === curC.toLowerCase() || m.short.toLowerCase() === curC.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % CORNER_MODES.length);
                            const nextObj = CORNER_MODES[nextIdx];
                            node.properties.corner_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("corner_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "K Mode" || propKey === "k_mode") {
                        const K_MODES = [
                            { full: "k", short: "\\k" },
                            { full: "kf", short: "\\kf" },
                            { full: "ko", short: "\\ko" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curK = (n.properties && n.properties.k_mode) ? n.properties.k_mode : (w.value || "k");
                            const kObj = K_MODES.find(m => m.full.toLowerCase() === String(curK).toLowerCase().replace("\\", "")) || K_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const kLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Tag:") : "Tag:";
                            ctx.fillText(kLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(kLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 48;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#0d9488";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#2dd4bf";
                            ctx.textAlign = "center";
                            ctx.fillText(kObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curK = (node.properties && node.properties.k_mode) ? node.properties.k_mode : "k";
                            let curIdx = K_MODES.findIndex(m => m.full.toLowerCase() === String(curK).toLowerCase().replace("\\", ""));
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % K_MODES.length);
                            const nextObj = K_MODES[nextIdx];
                            node.properties.k_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("k_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Kana Mode" || portName === "Modo Kana" || (portName === "Mode" && node.properties && (String(node.properties.operation).toLowerCase() === "kana")) || propKey === "kana_mode" || (propKey === "mode" && node.properties && (String(node.properties.operation).toLowerCase() === "kana"))) {
                        const KANA_MODES = [
                            { full: "Romaji to Hiragana", short: "Rom → Hira" },
                            { full: "Romaji to Katakana", short: "Rom → Kata" },
                            { full: "Hiragana to Katakana", short: "Hira → Kata" },
                            { full: "Katakana to Hiragana", short: "Kata → Hira" },
                            { full: "Kana to Romaji", short: "Kana → Rom" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curM = (n.properties && n.properties.mode) ? n.properties.mode : (w.value || "Romaji to Hiragana");
                            const mObj = KANA_MODES.find(m => m.full.toLowerCase() === String(curM).toLowerCase() || m.short.toLowerCase() === String(curM).toLowerCase()) || KANA_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const mLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Kana:") : "Kana:";
                            ctx.fillText(mLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(mLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 76;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#0d9488";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#2dd4bf";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curM = (node.properties && node.properties.mode) ? node.properties.mode : "Romaji to Hiragana";
                            let curIdx = KANA_MODES.findIndex(m => m.full.toLowerCase() === String(curM).toLowerCase() || m.short.toLowerCase() === String(curM).toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % KANA_MODES.length);
                            const nextObj = KANA_MODES[nextIdx];
                            node.properties.mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("kana_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Axis" || portName === "Axis Mode" || portName === "Eje" || portName === "Modo Eje" || propKey === "axis") {
                        const AXIS_MODES = [
                            { full: "none", short: (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("None") : "None" },
                            { full: "x", short: (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Axis X") : "Axis X" },
                            { full: "y", short: (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Axis Y") : "Axis Y" },
                            { full: "xy", short: (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Both") : "Both" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curAxis = String((n.properties && n.properties.axis !== undefined) ? n.properties.axis : (w.value || "none")).toLowerCase();
                            const aObj = AXIS_MODES.find(m => m.full.toLowerCase() === curAxis || m.short.toLowerCase() === curAxis) || AXIS_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const axisLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Refl.:") : "Refl.:";
                            ctx.fillText(axisLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(axisLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 60;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(aObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curAxis = String((node.properties && node.properties.axis !== undefined) ? node.properties.axis : "none").toLowerCase();
                            const curIdx = AXIS_MODES.findIndex(m => m.full.toLowerCase() === curAxis || m.short.toLowerCase() === curAxis);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % AXIS_MODES.length);
                            const nextObj = AXIS_MODES[nextIdx];
                            node.properties.axis = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("axis-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Tag" || propKey === "tag_type" || portName === "Tag Type") {
                        const COLOR_TAG_OPTIONS = [
                            { full: "\\1c", short: "\\1c" },
                            { full: "\\2c", short: "\\2c" },
                            { full: "\\3c", short: "\\3c" },
                            { full: "\\4c", short: "\\4c" },
                            { full: "\\12c", short: "\\12c" },
                            { full: "\\13c", short: "\\13c" },
                            { full: "\\14c", short: "\\14c" },
                            { full: "\\23c", short: "\\23c" },
                            { full: "\\24c", short: "\\24c" },
                            { full: "\\34c", short: "\\34c" },
                            { full: "\\123c", short: "\\123c" },
                            { full: "\\124c", short: "\\124c" },
                            { full: "\\134c", short: "\\134c" },
                            { full: "\\234c", short: "\\234c" },
                            { full: "\\1234c", short: "\\1234c" },
                            { full: "\\c", short: "\\c" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            let curTag = String((n.properties && n.properties.tag_type) ? n.properties.tag_type : (w.value || "\\1c")).trim();
                            if (!curTag.startsWith("\\")) curTag = "\\" + curTag;
                            const tObj = COLOR_TAG_OPTIONS.find(t => t.full.toLowerCase() === curTag.toLowerCase()) || COLOR_TAG_OPTIONS[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const tagLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Tag:") : "Tag:";
                            ctx.fillText(tagLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(tagLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 58;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.font = "bold 11px monospace";
                            ctx.textAlign = "center";
                            ctx.fillText(tObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            let curTag = String((node.properties && node.properties.tag_type) ? node.properties.tag_type : "\\1c").trim();
                            if (!curTag.startsWith("\\")) curTag = "\\" + curTag;
                            const curIdx = COLOR_TAG_OPTIONS.findIndex(t => t.full.toLowerCase() === curTag.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % COLOR_TAG_OPTIONS.length);
                            const nextObj = COLOR_TAG_OPTIONS[nextIdx];
                            node.properties.tag_type = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("tag_type-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Alpha Tag" || portName === "Tag Alpha" || propKey === "alpha_tag") {
                        const ALPHA_TAG_OPTIONS = [
                            { full: "\\alpha", short: "\\alpha" },
                            { full: "\\1a", short: "\\1a" },
                            { full: "\\2a", short: "\\2a" },
                            { full: "\\3a", short: "\\3a" },
                            { full: "\\4a", short: "\\4a" },
                            { full: "\\12a", short: "\\12a" },
                            { full: "\\13a", short: "\\13a" },
                            { full: "\\14a", short: "\\14a" },
                            { full: "\\23a", short: "\\23a" },
                            { full: "\\24a", short: "\\24a" },
                            { full: "\\34a", short: "\\34a" },
                            { full: "\\123a", short: "\\123a" },
                            { full: "\\124a", short: "\\124a" },
                            { full: "\\134a", short: "\\134a" },
                            { full: "\\234a", short: "\\234a" },
                            { full: "\\1234a", short: "\\1234a" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            let curTag = String((n.properties && n.properties.alpha_tag) ? n.properties.alpha_tag : (w.value || "\\alpha")).trim();
                            if (!curTag.startsWith("\\")) curTag = "\\" + curTag;
                            const tObj = ALPHA_TAG_OPTIONS.find(t => t.full.toLowerCase() === curTag.toLowerCase()) || ALPHA_TAG_OPTIONS[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            const btnX = 22;
                            const btnW = 58;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(tObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            let curTag = String((node.properties && node.properties.alpha_tag) ? node.properties.alpha_tag : "\\alpha").trim();
                            if (!curTag.startsWith("\\")) curTag = "\\" + curTag;
                            const curIdx = ALPHA_TAG_OPTIONS.findIndex(t => t.full.toLowerCase() === curTag.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % ALPHA_TAG_OPTIONS.length);
                            const nextObj = ALPHA_TAG_OPTIONS[nextIdx];
                            node.properties.alpha_tag = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("alpha_tag-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Fill Rule" || propKey === "fill_type") {
                        const FILL_RULE_MODES = [
                            { full: "EvenOdd", short: "EvenOdd" },
                            { full: "NonZero", short: "NonZero" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curF = (n.properties && n.properties.fill_type) ? n.properties.fill_type : (w.value || "EvenOdd");
                            const fObj = FILL_RULE_MODES.find(m => m.full.toLowerCase() === curF.toLowerCase()) || FILL_RULE_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const fillLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Rule:") : "Rule:";
                            ctx.fillText(fillLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(fillLabel).width;
                            const btnX = Math.round(22 + labelW + 8);
                            const btnW = 68;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(fObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curF = (node.properties && node.properties.fill_type) ? node.properties.fill_type : "EvenOdd";
                            const curIdx = FILL_RULE_MODES.findIndex(m => m.full.toLowerCase() === curF.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % FILL_RULE_MODES.length);
                            const nextObj = FILL_RULE_MODES[nextIdx];
                            node.properties.fill_type = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("fill_type-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Auto-Intersect" || portName === "Auto-Intersecc." || propKey === "clean_self_intersect") {
                        const AUTO_CLEAN_MODES = [
                            { full: "1", short: "Auto (1)" },
                            { full: "0", short: "Off (0)" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curC = String((n.properties && n.properties.clean_self_intersect !== undefined) ? n.properties.clean_self_intersect : (w.value !== undefined ? w.value : "1"));
                            const cObj = AUTO_CLEAN_MODES.find(m => m.full === curC) || AUTO_CLEAN_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const autoLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Clean:") : "Clean:";
                            ctx.fillText(autoLabel, 22, drawY + 13);

                            const btnX = 76;
                            const btnW = 68;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(cObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curC = String((node.properties && node.properties.clean_self_intersect !== undefined) ? node.properties.clean_self_intersect : "1");
                            const curIdx = AUTO_CLEAN_MODES.findIndex(m => m.full === curC);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % AUTO_CLEAN_MODES.length);
                            const nextObj = AUTO_CLEAN_MODES[nextIdx];
                            node.properties.clean_self_intersect = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("clean_self_intersect-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Trajectory Mode" || propKey === "traj_mode" || propKey === "trajectory_mode") {
                        const TRAJ_MODES = [
                            { full: "Free Wander", short: "Free" },
                            { full: "Bounded", short: "Bounded" },
                            { full: "Closed Loop", short: "Closed" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curM = (n.properties && (n.properties.traj_mode || n.properties.trajectory_mode)) ? (n.properties.traj_mode || n.properties.trajectory_mode) : (w.value || "Free Wander");
                            const mObj = TRAJ_MODES.find(m => m.full.toLowerCase() === String(curM).toLowerCase() || m.short.toLowerCase() === String(curM).toLowerCase()) || TRAJ_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const mLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Mode:") : "Mode:";
                            ctx.fillText(mLabel, 22, drawY + 13);

                            const btnX = 58;
                            const btnW = 86;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a78bfa";
                            ctx.textAlign = "center";
                            const shortTranslated = (window.PyxisI18n && window.PyxisI18n.translateMode) ? window.PyxisI18n.translateMode(mObj.full) : mObj.short;
                            ctx.fillText(shortTranslated || mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curM = (node.properties && (node.properties.traj_mode || node.properties.trajectory_mode)) ? (node.properties.traj_mode || node.properties.trajectory_mode) : "Free Wander";
                            let curIdx = TRAJ_MODES.findIndex(m => m.full.toLowerCase() === String(curM).toLowerCase() || m.short.toLowerCase() === String(curM).toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % TRAJ_MODES.length);
                            const nextObj = TRAJ_MODES[nextIdx];
                            node.properties.traj_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("traj_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Tag Mode" || propKey === "tagmode") {
                        const TAG_MODES = [
                            { full: "ipol", short: "ipol" },
                            { full: "line", short: "line" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curM = String((n.properties && n.properties.tagmode) ? n.properties.tagmode : (w.value || "ipol")).toLowerCase();
                            const mObj = TAG_MODES.find(m => m.full === curM) || TAG_MODES[0];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            ctx.fillText("tagmode:", 22, drawY + 13);

                            const labelW = ctx.measureText("tagmode:").width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 54;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curM = String((node.properties && node.properties.tagmode) ? node.properties.tagmode : "ipol").toLowerCase();
                            const curIdx = TAG_MODES.findIndex(m => m.full === curM);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % TAG_MODES.length);
                            const nextObj = TAG_MODES[nextIdx];
                            node.properties.tagmode = nextObj.full;
                            w.value = nextObj.full;
                            updateNodeModeInputs(node);
                            if (node.computeSize) node.size = node.computeSize();
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("tagmode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Split" || portName === "División" || propKey === "split_mode") {
                        const isEs = !!(window.PyxisI18n && window.PyxisI18n.currentLang === "es");
                        const SPLIT_MODES = [
                            { full: "islands", short: isEs ? "Isla" : "Islands" },
                            { full: "path", short: "Path" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curM = String((n.properties && n.properties.split_mode) ? n.properties.split_mode : (w.value || "islands")).toLowerCase();
                            const isPath = (curM === "path" || curM === "subpaths" || curM === "subpath");
                            const isEsLang = !!(window.PyxisI18n && window.PyxisI18n.currentLang === "es");
                            const mObj = isPath ? { full: "path", short: "Path" } : { full: "islands", short: isEsLang ? "Isla" : "Islands" };

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const splitLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Split:") : "Split:";
                            ctx.fillText(splitLabel, 22, drawY + 13);

                            const labelW = ctx.measureText(splitLabel).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = 58;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#a7f3d0";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curM = String((node.properties && node.properties.split_mode) ? node.properties.split_mode : "islands").toLowerCase();
                            const isPath = (curM === "path" || curM === "subpaths" || curM === "subpath");
                            const nextObj = isPath ? SPLIT_MODES[0] : SPLIT_MODES[1];
                            node.properties.split_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("split_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Split By" || propKey === "split_by") {
                        const SPLIT_BY_MODES = [
                            { full: "syl", short: "Syl" },
                            { full: "char", short: "Char" },
                            { full: "word", short: "Word" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = String((n.properties && n.properties.split_by) ? n.properties.split_by : (w.value || "syl")).toLowerCase();
                            const mObj = SPLIT_BY_MODES.find(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal) || SPLIT_BY_MODES[0];

                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = String((node.properties && node.properties.split_by) ? node.properties.split_by : "syl").toLowerCase();
                            const curIdx = SPLIT_BY_MODES.findIndex(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % SPLIT_BY_MODES.length);
                            const nextObj = SPLIT_BY_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.split_by = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("split_by-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Source" || propKey === "source") {
                        const SOURCE_MODES = [
                            { full: "active_unit", short: "Unit" },
                            { full: "line", short: "Line" },
                            { full: "text_field", short: "Field" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = String((n.properties && n.properties.source) ? n.properties.source : (w.value || "active_unit")).toLowerCase();
                            const mObj = SOURCE_MODES.find(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal) || SOURCE_MODES[0];

                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = String((node.properties && node.properties.source) ? node.properties.source : "active_unit").toLowerCase();
                            const curIdx = SOURCE_MODES.findIndex(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % SOURCE_MODES.length);
                            const nextObj = SOURCE_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.source = nextObj.full;
                            w.value = nextObj.full;
                            updateNodeModeInputs(node);
                            if (node.computeSize) node.size = node.computeSize();
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("source-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Split Mode" || propKey === "shape_split_mode") {
                        const SHAPE_SPLIT_MODES = [
                            { full: "subpaths", short: "Subpaths" },
                            { full: "islands", short: "Islands" },
                            { full: "raw_subpaths", short: "Raw" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = String((n.properties && n.properties.shape_split_mode) ? n.properties.shape_split_mode : (w.value || "subpaths")).toLowerCase();
                            const mObj = SHAPE_SPLIT_MODES.find(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal) || SHAPE_SPLIT_MODES[0];

                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = String((node.properties && node.properties.shape_split_mode) ? node.properties.shape_split_mode : "subpaths").toLowerCase();
                            const curIdx = SHAPE_SPLIT_MODES.findIndex(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % SHAPE_SPLIT_MODES.length);
                            const nextObj = SHAPE_SPLIT_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.shape_split_mode = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("shape_split_mode-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Layout" || propKey === "shape_layout") {
                        const SHAPE_LAYOUT_MODES = [
                            { full: "auto", short: "Auto" },
                            { full: "embedded_pos", short: "EmbedPos" },
                            { full: "advance", short: "Advance" },
                            { full: "stack", short: "Stack" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = String((n.properties && n.properties.shape_layout) ? n.properties.shape_layout : (w.value || "auto")).toLowerCase();
                            const mObj = SHAPE_LAYOUT_MODES.find(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal) || SHAPE_LAYOUT_MODES[0];

                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = String((node.properties && node.properties.shape_layout) ? node.properties.shape_layout : "auto").toLowerCase();
                            const curIdx = SHAPE_LAYOUT_MODES.findIndex(m => m.full.toLowerCase() === curVal || m.short.toLowerCase() === curVal);
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % SHAPE_LAYOUT_MODES.length);
                            const nextObj = SHAPE_LAYOUT_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.shape_layout = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("shape_layout-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Delim" || propKey === "delim") {
                        const DELIM_MODES = [
                            { full: ",", short: "Comma" },
                            { full: ";", short: "Semicolon" },
                            { full: "|", short: "Pipe" },
                            { full: "newline", short: "Newline" },
                            { full: "space", short: "Space" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const curVal = String((n.properties && n.properties.delim !== undefined) ? n.properties.delim : (w.value || ","));
                            const mObj = DELIM_MODES.find(m => m.full === curVal || m.short.toLowerCase() === curVal.toLowerCase()) || DELIM_MODES[0];

                            const btnX = 22;
                            const btnW = 75;
                            const btnH = 18;
                            w._btnX = btnX; w._btnW = btnW;

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#12161f";
                            ctx.strokeStyle = "#8b5cf6";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = "#38bdf8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const curVal = String((node.properties && node.properties.delim !== undefined) ? node.properties.delim : ",");
                            const curIdx = DELIM_MODES.findIndex(m => m.full === curVal || m.short.toLowerCase() === curVal.toLowerCase());
                            const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % DELIM_MODES.length);
                            const nextObj = DELIM_MODES[nextIdx];
                            if (!node.properties) node.properties = {};
                            node.properties.delim = nextObj.full;
                            w.value = nextObj.full;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("delim-change");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    } else if (portName === "Reset \\r" || portName === "Reset \\r:" || propKey === "inject_r") {
                        const INJECT_R_MODES = [
                            { full: "true", short: "ON" },
                            { full: "false", short: "OFF" }
                        ];
                        w.draw = function(ctx, n, width, y, height) {
                            const drawY = (w.last_y !== undefined) ? w.last_y : y;
                            const rawProp = (n.properties && n.properties.inject_r !== undefined) ? n.properties.inject_r : (w.value !== undefined ? w.value : true);
                            const isTrue = (rawProp === true || String(rawProp).toLowerCase() === "true" || String(rawProp) === "1" || String(rawProp).toLowerCase() === "on");
                            const mObj = isTrue ? INJECT_R_MODES[0] : INJECT_R_MODES[1];

                            ctx.save();
                            ctx.font = "bold 11px monospace";
                            ctx.fillStyle = "#94a3b8";
                            ctx.textAlign = "left";
                            const lText = "\\r:";
                            ctx.fillText(lText, 22, drawY + 13);

                            const labelW = ctx.measureText(lText).width;
                            const btnX = Math.round(22 + labelW + 6);
                            const btnW = Math.max(45, 97 - btnX);
                            const btnH = 18;
                            w._btnX = 22; w._btnW = (btnX + btnW) - 22;

                            ctx.fillStyle = isTrue ? "#12161f" : "#181a20";
                            ctx.strokeStyle = isTrue ? "#10b981" : "#64748b";
                            ctx.lineWidth = 1.5;
                            window.PyxisUICanvasKit.traceRoundedRect(ctx, btnX, drawY, btnW, btnH, 5);
                            ctx.fill();
                            ctx.stroke();

                            ctx.fillStyle = isTrue ? "#34d399" : "#94a3b8";
                            ctx.textAlign = "center";
                            ctx.fillText(mObj.short, btnX + btnW / 2, drawY + 13);
                            ctx.restore();
                        };
                        w.onClick = function(canvas) {
                            const rawProp = (node.properties && node.properties.inject_r !== undefined) ? node.properties.inject_r : true;
                            const isTrue = (rawProp === true || String(rawProp).toLowerCase() === "true" || String(rawProp) === "1" || String(rawProp).toLowerCase() === "on");
                            const nextVal = !isTrue;
                            if (!node.properties) node.properties = {};
                            node.properties.inject_r = nextVal;
                            w.value = nextVal;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            if (canvas && canvas.draw) canvas.draw(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("builder-inject-r-toggle");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        };
                    }
                } else {
                    setupSingleLineTextWidget(node, w, portName, propKey);
                }
            });

            if (node.properties && node.properties.expandable) {
                if (node.widgets) {
                    node.widgets = node.widgets.filter(w => w.name !== "add_sub_buttons" && w.name !== "+ / -");
                }
                const addSubRow = headerSpecs.length;
                const addSubY = startY + addSubRow * 23;
                const addSubWidget = {
                    name: "add_sub_buttons",
                    type: "custom",
                    width: 100,
                    _visualRow: addSubRow,
                    y: addSubY,
                    last_y: addSubY,
                    draw: function(ctx, n, width, y, H) {
                        const drawY = (this.last_y !== undefined) ? this.last_y : y;
                        const plusBtnX = 22;
                        const plusBtnW = 26;
                        const minusBtnX = 54;
                        const minusBtnW = 26;
                        const btnH = 18;
                        const borderRadius = 5;

                        ctx.save();
                        ctx.lineWidth = 1.5;

                        // "+" Button (styled identically to Concatenate)
                        ctx.fillStyle = "#12161f";
                        ctx.strokeStyle = "#10b981";
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, plusBtnX, drawY, plusBtnW, btnH, borderRadius);
                        ctx.fill();
                        ctx.stroke();

                        ctx.fillStyle = "#a7f3d0";
                        ctx.font = "bold 12px monospace";
                        ctx.textAlign = "center";
                        ctx.fillText("+", plusBtnX + plusBtnW / 2, drawY + 13);

                        // "-" Button (styled identically to Concatenate)
                        const inCount = (n.inputs || []).filter(inp => inp && inp.name && (inp.name.startsWith("In") || inp.name.startsWith("in"))).length;
                        const canRemove = inCount > 2;

                        ctx.fillStyle = "#12161f";
                        ctx.strokeStyle = canRemove ? "#ef4444" : "#475569";
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, minusBtnX, drawY, minusBtnW, btnH, borderRadius);
                        ctx.fill();
                        ctx.stroke();

                        ctx.fillStyle = canRemove ? "#fca5a5" : "#64748b";
                        ctx.fillText("-", minusBtnX + minusBtnW / 2, drawY + 13);

                        ctx.restore();
                    },
                    callback: (w, canvas, n, pos, event) => {
                        const targetNode = n || (canvas && canvas.title ? canvas : node);
                        const localX = pos ? pos[0] : 0;
                        const plusBtnX = 22, plusBtnW = 26;
                        const minusBtnX = 54, minusBtnW = 26;

                        if (localX >= plusBtnX - 2 && localX <= plusBtnX + plusBtnW + 2) {
                            const inputs = targetNode.inputs || [];
                            let inCount = 0;
                            for (let inp of inputs) {
                                if (inp.name && (inp.name.startsWith("In") || inp.name.startsWith("in"))) {
                                    const num = parseInt(inp.name.replace(/^[a-zA-Z\s_]+/, ""));
                                    if (!isNaN(num) && num > inCount) inCount = num;
                                }
                            }
                            const nextName = "In" + (inCount > 0 ? (inCount + 1) : 1);
                            targetNode.addInput(nextName, 0);
                            if (!targetNode.properties) targetNode.properties = {};
                            targetNode.properties[nextName] = "";
                            updateNodeModeInputs(targetNode);
                            if (targetNode.computeSize) targetNode.size = targetNode.computeSize();
                            const activeCanvas = LGraphCanvas.active_canvas || canvas;
                            if (activeCanvas) activeCanvas.setDirty(true, true);
                            if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("add-input");
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                            return true;
                        } else if (localX >= minusBtnX - 2 && localX <= minusBtnX + minusBtnW + 2) {
                            const inputs = targetNode.inputs || [];
                            const inInputs = inputs.filter(inp => inp && inp.name && (inp.name.startsWith("In") || inp.name.startsWith("in")));
                            if (inInputs.length > 2) {
                                let lastInIdx = -1;
                                for (let i = inputs.length - 1; i >= 0; i--) {
                                    if (inputs[i] && inputs[i].name && (inputs[i].name.startsWith("In") || inputs[i].name.startsWith("in"))) {
                                        lastInIdx = i;
                                        break;
                                    }
                                }
                                if (lastInIdx !== -1) {
                                    const lastInp = inputs[lastInIdx];
                                    const lastProp = lastInp ? (lastInp.property || lastInp.name) : null;
                                    targetNode.removeInput(lastInIdx);
                                    if (lastProp && targetNode.properties && targetNode.properties[lastProp] !== undefined) {
                                        delete targetNode.properties[lastProp];
                                    }
                                    updateNodeModeInputs(targetNode);
                                    if (targetNode.computeSize) targetNode.size = targetNode.computeSize();
                                    const activeCanvas = LGraphCanvas.active_canvas || canvas;
                                    if (activeCanvas) activeCanvas.setDirty(true, true);
                                    if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("remove-input");
                                    if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                                    return true;
                                }
                            }
                        }
                        return false;
                    }
                };
                node.addWidget("custom", "add_sub_buttons", null, null, addSubWidget);
                const addedW = node.widgets[node.widgets.length - 1];
                addedW.draw = addSubWidget.draw;
                addedW.callback = addSubWidget.callback;
                addedW._visualRow = addSubRow;
                addedW.y = addSubY;
                addedW.last_y = addSubY;

                const curIdx = node.widgets.indexOf(addedW);
                if (curIdx !== -1 && curIdx !== headerSpecs.length) {
                    node.widgets.splice(curIdx, 1);
                    node.widgets.splice(headerSpecs.length, 0, addedW);
                }
            }

            remainingOldInputs.forEach(unmatchedInp => {
                if (unmatchedInp && unmatchedInp.link !== null && unmatchedInp.link !== undefined) {
                    const oldLinkId = unmatchedInp.link;
                    if (graph && graph.links && graph.links[oldLinkId]) {
                        if (graph.removeLink) {
                            graph.removeLink(oldLinkId);
                        } else {
                            delete graph.links[oldLinkId];
                        }
                    }
                }
            });

            if (node.computeSize) {
                const isAnimNode = Boolean(
                    nodeKey === "Animation" || 
                    nodeKey === "Functions/Animation" || 
                    (node.type && (node.type === "Animation" || node.type === "Functions/Animation")) ||
                    (title && title.includes("Animation"))
                );
                const curW = Math.max(
                    (node._customSize && node._customSize[0] > 0) ? node._customSize[0] : 0,
                    (node.size && node.size[0] > 0) ? node.size[0] : 0
                );
                const curH = Math.max(
                    (node._customSize && node._customSize[1] > 0) ? node._customSize[1] : 0,
                    (node.size && node.size[1] > 0) ? node.size[1] : 0
                );
                const sz = node.computeSize();
                if (isAnimNode) {
                    const finalW = Math.max(curW, sz[0]);
                    const finalH = Math.max(curH, sz[1]);
                    node.size = [finalW, finalH];
                    node._customSize = [finalW, finalH];
                } else {
                    const manualW = (node._manual_width !== undefined) ? node._manual_width : 0;
                    node.size = [manualW > 0 ? Math.max(manualW, sz[0]) : sz[0], sz[1]];
                }
            }
        }

        const CONCATENATE_MODES = [
            { full: "basic", short: "BASIC" },
            { full: "zip", short: "ZIP" }
        ];
        window.CONCATENATE_MODES = CONCATENATE_MODES;

        const CONCATENATE_SEPARATORS = [
            { full: "nil", short: "NIL" },
            { full: "space", short: "SPACE" },
            { full: "comma", short: "," },
            { full: "semicolon", short: ";" },
            { full: "newline", short: "ENTER" }
        ];
        window.CONCATENATE_SEPARATORS = CONCATENATE_SEPARATORS;


