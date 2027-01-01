/*
 * Pyxis Effector - Unified Core Preview Card Kit
 * Shared interactive preview card layout, top 24px scrubber, bottom segmented
 * / playback toolbar, reset-zoom button, delayed 1000ms tooltips, middle-drag
 * pan, and wheel zoom extracted verbatim from nodes_common.js.
 */

        const _PREVIEW_IMG_CACHE = {};
        function loadPreviewImage(nodeObj, pPath) {
            if (!pPath || !nodeObj) return;
            if (_PREVIEW_IMG_CACHE[pPath]) {
                nodeObj._imgObj = _PREVIEW_IMG_CACHE[pPath];
                nodeObj._imgLoadedPath = pPath;
                if (nodeObj.setDirtyCanvas) nodeObj.setDirtyCanvas(true, true);
                return;
            }
            const imgObj = new Image();
            imgObj.onload = () => {
                _PREVIEW_IMG_CACHE[pPath] = imgObj;
                nodeObj._imgObj = imgObj;
                nodeObj._imgLoadedPath = pPath;
                if (nodeObj.setDirtyCanvas) nodeObj.setDirtyCanvas(true, true);
            };
            if (window.PyxisApiClient && window.PyxisApiClient.hasMethod('get_image_file_data_url')) {
                window.PyxisApiClient.assets.getImageFileDataUrl(pPath).then(dataUri => {
                    if (dataUri) imgObj.src = dataUri;
                    else imgObj.src = (pPath.startsWith("http") || pPath.startsWith("file:")) ? pPath : ("file:///" + pPath.replace(/\\/g, "/"));
                }).catch(() => {
                    imgObj.src = (pPath.startsWith("http") || pPath.startsWith("file:")) ? pPath : ("file:///" + pPath.replace(/\\/g, "/"));
                });
            } else {
                imgObj.src = (pPath.startsWith("http") || pPath.startsWith("file:")) ? pPath : ("file:///" + pPath.replace(/\\/g, "/"));
            }
        }

        function getSafeLocalPos(node, raw_pos, e) {
            return window.PyxisUICanvasKit.getSafeLocalPos(node, raw_pos, e);
        }

        function getImgNodePreviewLayout(node) {
            const nodeW = node.size ? node.size[0] : 380;
            const nodeH = node.size ? node.size[1] : 230;

            let max_in_text_w = 0;
            if (node.properties) {
                for (const k in node.properties) {
                    if (k === "mode" || k === "modo" || k === "anchor" || k === "invert" || k === "view_mode" || k === "bin_mode" || k === "invert_img" || k === "order" || k === "alpha_tag" || k === "var_name" || k.startsWith("_")) continue;
                    let val = String(node.properties[k] || "");
                    if (k === "image_path") val = "...image.png";
                    else if (k === "frames") {
                        if (val.length === 0) {
                            val = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Shape list") : "Shape list";
                        }
                        if (val.length > 10) val = val.substring(0, 8) + "...";
                    }
                    if (val.length > 0) {
                        const tw = Math.min(85, getExactTextWidth(val, "bold 11px monospace"));
                        if (tw > max_in_text_w) max_in_text_w = tw;
                    }
                }
            }

            let max_out_w = 0;
            (node.outputs || []).forEach(out => {
                if (out.name) {
                    const ow = getExactTextWidth(out.name, "10px sans-serif");
                    if (ow > max_out_w) max_out_w = ow;
                }
            });

            const left_box_w = Math.max(70, max_in_text_w + 16);
            const left_col_end = 22 + left_box_w;
            const right_col_w = max_out_w > 0 ? (max_out_w + 38) : 20;
            const right_col_start = nodeW - right_col_w;

            const hasTopBar = Boolean(node._totalFrames && node._totalFrames > 1);
            // Strict vertical bounds: protect title bar (y <= 0) and footer iterator label (y >= nodeH - 22)
            const minCardY = hasTopBar ? 30 : 12;
            const maxCardBottom = nodeH - 52;

            const availW = Math.max(150, right_col_start - left_col_end - 24);
            const availH = Math.max(80, maxCardBottom - minCardY);
            const cardSize = Math.floor(Math.min(availW, availH));
            const cardW = cardSize;
            const cardH = cardSize;

            const cardX = Math.floor(left_col_end + (right_col_start - left_col_end - cardW) / 2);
            const cardY = Math.max(minCardY, Math.floor(minCardY + (maxCardBottom - minCardY - cardH) / 2));

            const barY = cardY + cardH + 8;
            const barH = 20;
            const btnH = 20;
            const barTotalW = 150;
            const barStartX = Math.floor(cardX + (cardW - barTotalW) / 2);
            const btnW = 118;
            const btnX = barStartX;
            const refreshW = 28;
            const refreshX = barStartX + 122;

            const topBarH = 18;
            const topBarY = cardY - 22;
            const stepBtnW = 18;
            const trackX = cardX + stepBtnW + 4;
            const trackW = cardW - 2 * stepBtnW - 8;

            return {
                nodeW, nodeH,
                cardX, cardY, cardW, cardH,
                cardCenterX: cardX + cardW / 2,
                cardCenterY: cardY + cardH / 2,
                barY, barH, btnH,
                btnX, btnW,
                refreshX, refreshW,
                hasTopBar, topBarY, topBarH, stepBtnW, trackX, trackW
            };
        }

        function hitTestImgPreview(layout, lx, ly) {
            if (!layout) return null;
            const pad = 5;

            if (layout.hasTopBar) {
                if (ly >= layout.topBarY - 3 && ly <= layout.topBarY + layout.topBarH + 3) {
                    if (lx >= layout.cardX - 3 && lx <= layout.cardX + layout.stepBtnW + 2) {
                        return "prev_frame";
                    }
                    if (lx >= layout.cardX + layout.cardW - layout.stepBtnW - 2 && lx <= layout.cardX + layout.cardW + 3) {
                        return "next_frame";
                    }
                    if (lx >= layout.trackX - 2 && lx <= layout.trackX + layout.trackW + 2) {
                        return "scrub_track";
                    }
                }
            }

            if (ly >= layout.barY - pad && ly <= layout.barY + layout.btnH + pad) {
                if (lx >= layout.btnX - pad && lx <= layout.btnX + layout.btnW + 2) {
                    return "view_btn";
                }
                if (lx >= layout.refreshX - 2 && lx <= layout.refreshX + layout.refreshW + pad) {
                    return "refresh_btn";
                }
            }

            if (lx >= layout.cardX && lx <= layout.cardX + layout.cardW && ly >= layout.cardY && ly <= layout.cardY + layout.cardH) {
                return "card";
            }

            return null;
        }

        function updateImgPreviewCursor(node, canvas, target) {
            const cObj = canvas || LGraphCanvas.active_canvas || window.canvas || window.graphcanvas;
            const cElem = cObj ? (cObj.canvas || cObj) : null;
            if (!cElem || !cElem.style) return;

            if (node && node._isCardPanning) {
                cElem.style.cursor = "grabbing";
                return;
            }

            const isAnimNode = Boolean(node && (node.type === "Functions/Animation" || node.title === "Animation"));
            if (
                target === "view_btn" ||
                target === "view_overlay" ||
                target === "view_image" ||
                target === "view_vector" ||
                target === "view_particles" ||
                target === "play_btn" ||
                target === "open_btn" ||
                target === "refresh_btn" ||
                target === "reset_zoom_btn" ||
                target === "prev_frame" ||
                target === "next_frame" ||
                target === "scrub_track" ||
                (target === "card" && !isAnimNode)
            ) {
                cElem.style.cursor = "pointer";
            } else {
                if (cElem.style.cursor === "pointer" || cElem.style.cursor === "grabbing") {
                    cElem.style.cursor = "default";
                }
            }
        }

        function ensureImgPreviewTooltipOverlay() {
            const cObj = (window.LGraphCanvas && window.LGraphCanvas.active_canvas) || window.canvas || window.graphcanvas;
            if (!cObj || cObj._pyxisImgTooltipOverlayHooked) return;
            cObj._pyxisImgTooltipOverlayHooked = true;
            const prevCanvasDrawFg = cObj.onDrawForeground;
            cObj.onDrawForeground = function(ctx, visibleRect) {
                if (prevCanvasDrawFg) prevCanvasDrawFg.call(this, ctx, visibleRect);
                const g = this.graph;
                if (!g || !Array.isArray(g._nodes)) return;
                for (let i = 0; i < g._nodes.length; i++) {
                    const n = g._nodes[i];
                    if (!n || !n._activeImgTip || (n.flags && n.flags.collapsed)) continue;
                    const tip = n._activeImgTip;
                    ctx.save();
                    ctx.font = "600 9.5px sans-serif";
                    const tw = ctx.measureText(tip.text).width;
                    const pillW = Math.ceil(tw + 14);
                    const pillH = 18;
                    const minX = n.pos[0] + 6;
                    const maxX = n.pos[0] + tip.nodeW - pillW - 6;
                    const pillX = Math.max(minX, Math.min(maxX, Math.round(n.pos[0] + tip.ax - pillW / 2)));
                    const pillY = Math.round(n.pos[1] + tip.ay - pillH / 2);
                    ctx.shadowColor = "rgba(0, 0, 0, 0.55)";
                    ctx.shadowBlur = 8;
                    ctx.shadowOffsetY = 2;
                    ctx.fillStyle = "rgba(9, 13, 22, 0.97)";
                    ctx.strokeStyle = "rgba(139, 92, 246, 0.65)";
                    ctx.lineWidth = 1.0;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, pillX, pillY, pillW, pillH, 5);
                    ctx.fill();
                    ctx.shadowColor = "transparent";
                    ctx.stroke();
                    ctx.fillStyle = "#f1f5f9";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillText(tip.text, pillX + pillW / 2, pillY + pillH / 2 + 0.5);
                    ctx.restore();
                }
            };
        }

        function clearImgPreviewTooltipDelay(node) {
            if (!node) return;
            if (node._hoverTipTimer) {
                clearTimeout(node._hoverTipTimer);
                node._hoverTipTimer = null;
            }
            node._tooltipReadyTarget = null;
            node._activeImgTip = null;
        }

        function scheduleImgPreviewTooltip(node, target, delayMs = 1000) {
            clearImgPreviewTooltipDelay(node);
            if (!node || !target || target === "card" || target === "scrub_track") return;
            node._hoverTipTimer = setTimeout(() => {
                node._hoverTipTimer = null;
                if (node._hoverTarget === target) {
                    node._tooltipReadyTarget = target;
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, false);
                }
            }, delayMs);
        }

        function bindImgPreviewReleaseCleanup(node) {
            if (!node || node._boundReleaseCleanup) return;
            const onRelease = () => {
                node._boundReleaseCleanup = false;
                window.removeEventListener("pointerup", onRelease, true);
                window.removeEventListener("mouseup", onRelease, true);
                window.removeEventListener("blur", onRelease);
                if (node._pressedTarget) {
                    node._pressedTarget = null;
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, false);
                }
            };
            node._boundReleaseCleanup = true;
            window.addEventListener("pointerup", onRelease, true);
            window.addEventListener("mouseup", onRelease, true);
            window.addEventListener("blur", onRelease);
        }

        function getUnifiedPreviewCardLayout(node, options) {
            const opts = options || {};
            const barMode = opts.mode || "segmented";
            const thirdSegId = opts.thirdSegId || "view_vector";
            const base = getImgNodePreviewLayout(node);
            const hasTopBar = Boolean(node._totalFrames && node._totalFrames > 1);
            const topBarH = 24;
            const barH = 26;
            const minCardY = hasTopBar ? (topBarH + 12) : 12;
            const maxCardBottom = base.nodeH - (barH + 28);

            const availW = Math.max(176, base.cardW);
            const availH = Math.max(80, maxCardBottom - minCardY);
            const cardSize = Math.floor(Math.min(availW, availH));
            const cardW = cardSize;
            const cardH = cardSize;
            const cardX = Math.floor(base.cardCenterX - cardW / 2);
            const cardY = Math.max(minCardY, Math.floor(minCardY + (maxCardBottom - minCardY - cardH) / 2));

            const barY = cardY + cardH + 8;
            const barTotalW = Math.max(178, Math.min(260, cardW));
            const barStartX = Math.floor(base.cardCenterX - barTotalW / 2);
            const actionBtnW = 26;
            const actionGap = 4;
            const dividerGap = 8;
            const refreshW = actionBtnW;
            const refreshX = barStartX + barTotalW - refreshW;

            let openX = 0, openW = 0, dividerX = 0, segGroupX = barStartX, segGroupW = 0, segW = 0;
            let playX = barStartX, playW = 0;
            if (barMode === "segmented") {
                openW = actionBtnW;
                openX = refreshX - actionGap - openW;
                dividerX = openX - Math.floor(dividerGap / 2);
                segGroupX = barStartX;
                segGroupW = Math.max(96, openX - dividerGap - segGroupX);
                segW = segGroupW / 3;
            } else {
                dividerX = refreshX - Math.floor(dividerGap / 2);
                playX = barStartX;
                playW = Math.max(96, refreshX - dividerGap - playX);
            }

            const stepBtnW = 24;
            const topBarY = cardY - topBarH - 6;
            const trackX = cardX + stepBtnW + 5;
            const trackW = Math.max(40, cardW - 2 * stepBtnW - 10);

            const cardZoom = (typeof node._cardZoom === "number" && !isNaN(node._cardZoom) && node._cardZoom > 0) ? node._cardZoom : 1.0;
            const cardPanX = (typeof node._cardPanX === "number" && !isNaN(node._cardPanX)) ? node._cardPanX : 0;
            const cardPanY = (typeof node._cardPanY === "number" && !isNaN(node._cardPanY)) ? node._cardPanY : 0;
            const hasZoomReset = (cardZoom > 1.01 || Math.abs(cardPanX) > 1 || Math.abs(cardPanY) > 1);
            const resetZoomSize = 24;
            const resetZoomX = cardX + cardW - resetZoomSize - 6;
            const resetZoomY = cardY + 6;

            return {
                barMode, thirdSegId,
                nodeW: base.nodeW,
                nodeH: base.nodeH,
                cardX, cardY, cardW, cardH,
                cardCenterX: cardX + cardW / 2,
                cardCenterY: cardY + cardH / 2,
                barY, barH, btnH: barH,
                barStartX, barTotalW,
                segGroupX, segGroupW, segW,
                playX, playW,
                dividerX,
                openX, openW,
                refreshX, refreshW,
                btnX: barMode === "segmented" ? segGroupX : playX,
                btnW: barMode === "segmented" ? segGroupW : playW,
                hasTopBar, topBarY, topBarH, stepBtnW, trackX, trackW,
                hasZoomReset, resetZoomX, resetZoomY, resetZoomSize
            };
        }

        function hitTestUnifiedPreviewCard(layout, lx, ly) {
            if (!layout) return null;
            const pad = 4;

            if (layout.hasTopBar) {
                if (ly >= layout.topBarY - pad && ly <= layout.topBarY + layout.topBarH + pad) {
                    if (lx >= layout.cardX - pad && lx <= layout.cardX + layout.stepBtnW + 2) {
                        return "prev_frame";
                    }
                    if (lx >= layout.cardX + layout.cardW - layout.stepBtnW - 2 && lx <= layout.cardX + layout.cardW + pad) {
                        return "next_frame";
                    }
                    if (lx >= layout.trackX - 2 && lx <= layout.trackX + layout.trackW + 2) {
                        return "scrub_track";
                    }
                }
            }

            if (ly >= layout.barY - pad && ly <= layout.barY + layout.barH + pad) {
                if (layout.barMode === "segmented") {
                    if (lx >= layout.segGroupX - 2 && lx < layout.segGroupX + layout.segGroupW + 2) {
                        const relX = lx - layout.segGroupX;
                        if (relX < layout.segW) return "view_overlay";
                        if (relX < layout.segW * 2) return "view_image";
                        return layout.thirdSegId;
                    }
                    if (lx >= layout.openX - 2 && lx <= layout.openX + layout.openW + 2) {
                        return "open_btn";
                    }
                } else {
                    if (lx >= layout.playX - 2 && lx <= layout.playX + layout.playW + 2) {
                        return "play_btn";
                    }
                }
                if (lx >= layout.refreshX - 2 && lx <= layout.refreshX + layout.refreshW + pad) {
                    return "refresh_btn";
                }
            }

            if (layout.hasZoomReset) {
                if (
                    lx >= layout.resetZoomX - 2 &&
                    lx <= layout.resetZoomX + layout.resetZoomSize + 2 &&
                    ly >= layout.resetZoomY - 2 &&
                    ly <= layout.resetZoomY + layout.resetZoomSize + 2
                ) {
                    return "reset_zoom_btn";
                }
            }

            if (lx >= layout.cardX && lx <= layout.cardX + layout.cardW && ly >= layout.cardY && ly <= layout.cardY + layout.cardH) {
                return "card";
            }

            return null;
        }

        function _drawPreviewRoundedRect(ctx, x, y, w, h, r) {
            window.PyxisUICanvasKit.traceRoundedRect(ctx, x, y, w, h, r);
        }

        function drawUnifiedPreviewTopScrubber(ctx, node, layout) {
            if (!layout || !layout.hasTopBar) return;
            ctx.save();
            const { cardX, cardW, topBarY, topBarH, stepBtnW, trackX, trackW } = layout;
            const curF = node._currentFrame || 1;
            const totF = node._totalFrames || 1;

            const drawStepBtn = (x, isNext, isHover, isPressed) => {
                const yOff = isPressed ? 1 : 0;
                ctx.fillStyle = isPressed
                    ? "rgba(109, 40, 217, 0.85)"
                    : (isHover ? "rgba(139, 92, 246, 0.28)" : "rgba(15, 20, 32, 0.94)");
                ctx.strokeStyle = totF > 1
                    ? (isPressed ? "#ddd6fe" : (isHover ? "#c4b5fd" : "rgba(148, 163, 184, 0.32)"))
                    : "rgba(71, 85, 105, 0.45)";
                ctx.lineWidth = isHover ? 1.3 : 1.0;
                _drawPreviewRoundedRect(ctx, x, topBarY + yOff, stepBtnW, topBarH, 6);
                ctx.fill();
                ctx.stroke();

                const cx = x + stepBtnW / 2;
                const cy = topBarY + topBarH / 2 + yOff;
                ctx.strokeStyle = totF > 1 ? (isHover || isPressed ? "#ffffff" : "#cbd5e1") : "#475569";
                ctx.lineWidth = 1.75;
                ctx.lineCap = "round";
                ctx.lineJoin = "round";
                ctx.beginPath();
                if (isNext) {
                    ctx.moveTo(cx - 2.5, cy - 4);
                    ctx.lineTo(cx + 2.5, cy);
                    ctx.lineTo(cx - 2.5, cy + 4);
                } else {
                    ctx.moveTo(cx + 2.5, cy - 4);
                    ctx.lineTo(cx - 2.5, cy);
                    ctx.lineTo(cx + 2.5, cy + 4);
                }
                ctx.stroke();
            };

            drawStepBtn(cardX, false, node._hoverTarget === "prev_frame", node._pressedTarget === "prev_frame");
            drawStepBtn(cardX + cardW - stepBtnW, true, node._hoverTarget === "next_frame", node._pressedTarget === "next_frame");

            const isTrackHover = node._hoverTarget === "scrub_track";
            const isTrackPressed = node._pressedTarget === "scrub_track";
            ctx.fillStyle = "rgba(15, 20, 32, 0.94)";
            ctx.strokeStyle = (isTrackHover || isTrackPressed) ? "#c4b5fd" : "rgba(148, 163, 184, 0.3)";
            ctx.lineWidth = (isTrackHover || isTrackPressed) ? 1.3 : 1.0;
            _drawPreviewRoundedRect(ctx, trackX, topBarY, trackW, topBarH, 6);
            ctx.fill();
            ctx.stroke();

            const fillRatio = (curF - 1) / Math.max(1, totF - 1);
            const innerPad = 3;
            const innerW = Math.max(4, trackW - innerPad * 2);
            const fillW = Math.max(6, fillRatio * innerW);
            ctx.fillStyle = (isTrackHover || isTrackPressed) ? "rgba(139, 92, 246, 0.45)" : "rgba(139, 92, 246, 0.3)";
            _drawPreviewRoundedRect(ctx, trackX + innerPad, topBarY + innerPad, fillW, topBarH - innerPad * 2, 4);
            ctx.fill();

            const knobX = trackX + innerPad + fillRatio * Math.max(0, innerW - 6) + 3;
            const knobR = (isTrackHover || isTrackPressed) ? 4.5 : 3.5;
            ctx.fillStyle = (isTrackHover || isTrackPressed) ? "#6ee7b7" : "#34d399";
            ctx.beginPath();
            ctx.arc(knobX, topBarY + topBarH / 2, knobR, 0, Math.PI * 2);
            ctx.fill();

            ctx.font = "bold 10px monospace";
            ctx.fillStyle = "#f1f5f9";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            const frameLabel = trackW >= 95 ? ("Frame " + curF + " / " + totF) : (curF + "/" + totF);
            ctx.fillText(frameLabel, trackX + trackW / 2, topBarY + topBarH / 2 + 0.5);
            ctx.restore();
        }

        function drawUnifiedPreviewBottomBar(ctx, node, layout, config) {
            const cfg = config || {};
            const isTracing = Boolean(node._isTracing);
            const { barY, barH, dividerX, refreshX, refreshW } = layout;

            ctx.save();
            if (layout.barMode === "segmented") {
                const { segGroupX, segGroupW, segW, openX, openW } = layout;
                const activeMode = cfg.activeMode || "Overlay";
                const segments = cfg.segments || [];

                ctx.fillStyle = "rgba(15, 20, 32, 0.94)";
                ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
                ctx.lineWidth = 1.0;
                _drawPreviewRoundedRect(ctx, segGroupX, barY, segGroupW, barH, 6);
                ctx.fill();
                ctx.stroke();

                const isCompactSeg = segW < 42;
                ctx.font = isCompactSeg ? "bold 9px sans-serif" : "600 9.5px sans-serif";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";

                segments.forEach((seg, idx) => {
                    const sx = segGroupX + idx * segW;
                    const isActive = activeMode === seg.mode;
                    const isHover = node._hoverTarget === seg.id;
                    const isPressed = node._pressedTarget === seg.id;
                    const yOff = isPressed ? 1 : 0;

                    if (isActive || isHover || isPressed) {
                        const inset = 2;
                        ctx.fillStyle = isActive
                            ? (isPressed ? "#6d28d9" : "#7c3aed")
                            : (isPressed ? "rgba(139, 92, 246, 0.38)" : "rgba(139, 92, 246, 0.2)");
                        _drawPreviewRoundedRect(ctx, sx + inset, barY + inset + yOff, segW - inset * 2, barH - inset * 2, 4);
                        ctx.fill();
                        if (isActive) {
                            ctx.strokeStyle = "rgba(221, 214, 254, 0.45)";
                            ctx.lineWidth = 1.0;
                            ctx.stroke();
                        }
                    }

                    if (idx > 0 && !isActive && activeMode !== segments[idx - 1].mode) {
                        ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
                        ctx.lineWidth = 1.0;
                        ctx.beginPath();
                        ctx.moveTo(sx, barY + 5);
                        ctx.lineTo(sx, barY + barH - 5);
                        ctx.stroke();
                    }

                    ctx.fillStyle = isActive ? "#ffffff" : (isHover ? "#f1f5f9" : "#94a3b8");
                    ctx.fillText(isCompactSeg ? seg.shortLabel : seg.label, sx + segW / 2, barY + barH / 2 + 0.5 + yOff);
                });

                ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
                ctx.lineWidth = 1.0;
                ctx.beginPath();
                ctx.moveTo(dividerX, barY + 4);
                ctx.lineTo(dividerX, barY + barH - 4);
                ctx.stroke();

                const isOpenHover = node._hoverTarget === "open_btn";
                const isOpenPressed = node._pressedTarget === "open_btn";
                const openYOff = isOpenPressed ? 1 : 0;
                ctx.fillStyle = isOpenPressed
                    ? "rgba(16, 185, 129, 0.35)"
                    : (isOpenHover ? "rgba(52, 211, 153, 0.2)" : "rgba(15, 20, 32, 0.94)");
                ctx.strokeStyle = isOpenPressed
                    ? "#6ee7b7"
                    : (isOpenHover ? "#34d399" : "rgba(148, 163, 184, 0.3)");
                ctx.lineWidth = isOpenHover ? 1.3 : 1.0;
                _drawPreviewRoundedRect(ctx, openX, barY + openYOff, openW, barH, 6);
                ctx.fill();
                ctx.stroke();

                ctx.save();
                ctx.translate(openX + openW / 2, barY + barH / 2 + openYOff);
                ctx.strokeStyle = (isOpenHover || isOpenPressed) ? "#ffffff" : "#cbd5e1";
                ctx.lineWidth = 1.4;
                ctx.lineJoin = "round";
                ctx.lineCap = "round";
                ctx.beginPath();
                ctx.moveTo(-5.5, -3.5);
                ctx.lineTo(-1.5, -3.5);
                ctx.lineTo(0, -1.8);
                ctx.lineTo(5.5, -1.8);
                ctx.lineTo(5.5, 4.2);
                ctx.lineTo(-5.5, 4.2);
                ctx.closePath();
                ctx.stroke();
                ctx.restore();
            } else {
                const { playX, playW } = layout;
                const isPlaying = Boolean(cfg.isPlaying);
                const isPlayHover = node._hoverTarget === "play_btn";
                const isPlayPressed = node._pressedTarget === "play_btn";
                const playYOff = isPlayPressed ? 1 : 0;

                ctx.fillStyle = isPlayPressed
                    ? (isPlaying ? "rgba(5, 150, 105, 0.85)" : "rgba(109, 40, 217, 0.85)")
                    : (isPlaying
                        ? (isPlayHover ? "rgba(16, 185, 129, 0.34)" : "rgba(16, 185, 129, 0.22)")
                        : (isPlayHover ? "rgba(139, 92, 246, 0.28)" : "rgba(15, 20, 32, 0.94)"));
                ctx.strokeStyle = isPlaying
                    ? (isPlayHover ? "#6ee7b7" : "#34d399")
                    : (isPlayPressed ? "#ddd6fe" : (isPlayHover ? "#c4b5fd" : "rgba(148, 163, 184, 0.32)"));
                ctx.lineWidth = (isPlayHover || isPlaying) ? 1.3 : 1.0;
                _drawPreviewRoundedRect(ctx, playX, barY + playYOff, playW, barH, 6);
                ctx.fill();
                ctx.stroke();

                const labelText = cfg.playLabel || (isPlaying ? "Pause" : "Play");
                ctx.font = "600 10px sans-serif";
                const labelW = ctx.measureText(labelText).width;
                const iconW = 9;
                const gap = 6;
                const contentStartX = playX + (playW - (iconW + gap + labelW)) / 2;
                const cy = barY + barH / 2 + playYOff;
                const fgColor = isPlaying ? "#6ee7b7" : ((isPlayHover || isPlayPressed) ? "#ffffff" : "#e2e8f0");

                ctx.fillStyle = fgColor;
                if (isPlaying) {
                    _drawPreviewRoundedRect(ctx, contentStartX + 1, cy - 4.5, 2.5, 9, 1);
                    ctx.fill();
                    _drawPreviewRoundedRect(ctx, contentStartX + 5.5, cy - 4.5, 2.5, 9, 1);
                    ctx.fill();
                } else {
                    ctx.beginPath();
                    ctx.moveTo(contentStartX + 1.5, cy - 4.8);
                    ctx.lineTo(contentStartX + 8.5, cy);
                    ctx.lineTo(contentStartX + 1.5, cy + 4.8);
                    ctx.closePath();
                    ctx.fill();
                }

                ctx.textAlign = "left";
                ctx.textBaseline = "middle";
                ctx.fillText(labelText, contentStartX + iconW + gap, cy + 0.5);

                ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
                ctx.lineWidth = 1.0;
                ctx.beginPath();
                ctx.moveTo(dividerX, barY + 4);
                ctx.lineTo(dividerX, barY + barH - 4);
                ctx.stroke();
            }

            const isRefHover = node._hoverTarget === "refresh_btn";
            const isRefPressed = node._pressedTarget === "refresh_btn";
            const refYOffset = isRefPressed ? 1 : 0;

            ctx.fillStyle = isRefPressed
                ? "rgba(109, 40, 217, 0.8)"
                : (isTracing ? "rgba(245, 158, 11, 0.18)" : (isRefHover ? "rgba(52, 211, 153, 0.2)" : "rgba(15, 20, 32, 0.94)"));
            ctx.strokeStyle = isTracing
                ? "#fbbf24"
                : (isRefPressed ? "#ddd6fe" : (isRefHover ? "#34d399" : "rgba(148, 163, 184, 0.3)"));
            ctx.lineWidth = (isRefHover || isTracing) ? 1.3 : 1.0;
            _drawPreviewRoundedRect(ctx, refreshX, barY + refYOffset, refreshW, barH, 6);
            ctx.fill();
            ctx.stroke();

            ctx.save();
            ctx.translate(refreshX + refreshW / 2, barY + barH / 2 + refYOffset);
            if (isTracing) {
                const spinAngle = (Date.now() / 120) % (Math.PI * 2);
                ctx.rotate(spinAngle);
            }
            ctx.strokeStyle = isTracing ? "#fbbf24" : ((isRefHover || isRefPressed) ? "#ffffff" : "#a7f3d0");
            ctx.fillStyle = isTracing ? "#fbbf24" : ((isRefHover || isRefPressed) ? "#ffffff" : "#a7f3d0");
            ctx.lineWidth = 1.6;
            ctx.lineCap = "round";

            const endAngle = 1.65 * Math.PI;
            ctx.beginPath();
            ctx.arc(0, 0, 4.6, 0.25 * Math.PI, endAngle, false);
            ctx.stroke();

            const endX = 4.6 * Math.cos(endAngle);
            const endY = 4.6 * Math.sin(endAngle);
            ctx.beginPath();
            ctx.moveTo(endX + 3.2, endY - 2.6);
            ctx.lineTo(endX - 1.6, endY - 3.6);
            ctx.lineTo(endX - 0.6, endY + 1.2);
            ctx.closePath();
            ctx.fill();
            ctx.restore();
            ctx.restore();
        }

        function drawUnifiedPreviewResetZoomBtn(ctx, node, layout) {
            if (!layout || !layout.hasZoomReset) return;
            const { resetZoomX, resetZoomY, resetZoomSize } = layout;
            const isRzHover = node._hoverTarget === "reset_zoom_btn";
            const isRzPressed = node._pressedTarget === "reset_zoom_btn";
            const rzYOff = isRzPressed ? 1 : 0;
            ctx.save();
            ctx.fillStyle = isRzPressed
                ? "rgba(109, 40, 217, 0.9)"
                : (isRzHover ? "rgba(139, 92, 246, 0.85)" : "rgba(15, 20, 32, 0.86)");
            ctx.strokeStyle = isRzHover ? "#ddd6fe" : "rgba(148, 163, 184, 0.4)";
            ctx.lineWidth = 1.1;
            _drawPreviewRoundedRect(ctx, resetZoomX, resetZoomY + rzYOff, resetZoomSize, resetZoomSize, 6);
            ctx.fill();
            ctx.stroke();

            const rcx = resetZoomX + resetZoomSize / 2;
            const rcy = resetZoomY + resetZoomSize / 2 + rzYOff;
            ctx.strokeStyle = "#ffffff";
            ctx.lineWidth = 1.4;
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            ctx.beginPath();
            ctx.moveTo(rcx - 4.5, rcy - 2);
            ctx.lineTo(rcx - 4.5, rcy - 4.5);
            ctx.lineTo(rcx - 2, rcy - 4.5);
            ctx.moveTo(rcx + 2, rcy - 4.5);
            ctx.lineTo(rcx + 4.5, rcy - 4.5);
            ctx.lineTo(rcx + 4.5, rcy - 2);
            ctx.moveTo(rcx + 4.5, rcy + 2);
            ctx.lineTo(rcx + 4.5, rcy + 4.5);
            ctx.lineTo(rcx + 2, rcy + 4.5);
            ctx.moveTo(rcx - 2, rcy + 4.5);
            ctx.lineTo(rcx - 4.5, rcy + 4.5);
            ctx.lineTo(rcx - 4.5, rcy + 2);
            ctx.stroke();
            ctx.restore();
        }

        function updateImgPreviewHoverTooltip(node, layout, tipMap) {
            const activeTip = (node._hoverTarget && node._tooltipReadyTarget === node._hoverTarget && tipMap)
                ? tipMap[node._hoverTarget]
                : null;
            node._activeImgTip = (activeTip && activeTip.text)
                ? { text: activeTip.text, ax: activeTip.ax, ay: activeTip.ay, nodeW: layout.nodeW }
                : null;
        }

        function resetImgPreviewTransform(node, animated = true) {
            if (!node) return;
            if (node._cardResetAnimId) {
                cancelAnimationFrame(node._cardResetAnimId);
                node._cardResetAnimId = null;
            }
            const startZoom = (typeof node._cardZoom === "number" && !isNaN(node._cardZoom)) ? node._cardZoom : 1.0;
            const startPanX = (typeof node._cardPanX === "number" && !isNaN(node._cardPanX)) ? node._cardPanX : 0;
            const startPanY = (typeof node._cardPanY === "number" && !isNaN(node._cardPanY)) ? node._cardPanY : 0;

            if (!animated || (Math.abs(startZoom - 1.0) < 0.001 && Math.abs(startPanX) < 0.5 && Math.abs(startPanY) < 0.5)) {
                node._cardZoom = 1.0;
                node._cardPanX = 0;
                node._cardPanY = 0;
                if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                return;
            }

            const duration = 220;
            const startTime = performance.now();
            const step = (now) => {
                const t = Math.min(1, (now - startTime) / duration);
                const ease = 1 - Math.pow(1 - t, 3);
                node._cardZoom = startZoom + (1.0 - startZoom) * ease;
                node._cardPanX = startPanX * (1 - ease);
                node._cardPanY = startPanY * (1 - ease);
                if (t < 1) {
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, false);
                    node._cardResetAnimId = requestAnimationFrame(step);
                } else {
                    node._cardResetAnimId = null;
                    node._cardZoom = 1.0;
                    node._cardPanX = 0;
                    node._cardPanY = 0;
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                }
            };
            node._cardResetAnimId = requestAnimationFrame(step);
        }

        (function initImgPreviewCardZoomPan() {
            function isImgPreviewNode(node) {
                if (!node || (node.flags && node.flags.collapsed)) return false;
                const t = String(node.type || "");
                const title = String(node.title || "");
                return (
                    t === "Shape/IMG to Shape" || t === "IMG to Shape" || title === "IMG to Shape" ||
                    t === "Functions/IMG to pixels" || t === "IMG to pixels" || title === "IMG to pixels" ||
                    t === "Functions/Animation" || t === "Animation" || title === "Animation"
                );
            }

            function getHoveredScrollableNodeWidget(e) {
                const cObj = (window.LGraphCanvas && window.LGraphCanvas.active_canvas) || window.canvas || window.graphcanvas;
                if (!cObj || !cObj.canvas || !cObj.graph) return null;
                if (e && e.target && e.target !== cObj.canvas) return null;

                const rect = cObj.canvas.getBoundingClientRect();
                const scale = (cObj.ds && cObj.ds.scale) ? cObj.ds.scale : 1.0;
                const offset = (cObj.ds && cObj.ds.offset) ? cObj.ds.offset : [0, 0];
                const graphX = (e.clientX - rect.left) / scale - offset[0];
                const graphY = (e.clientY - rect.top) / scale - offset[1];

                const node = cObj.graph.getNodeOnPos(graphX, graphY, cObj.visible_nodes, 5);
                if (!node || !node.pos || !node.widgets) return null;

                const lx = graphX - node.pos[0];
                const ly = graphY - node.pos[1];

                for (let i = 0; i < node.widgets.length; i++) {
                    const w = node.widgets[i];
                    if (w && w._scrollbar_info && w._max_scroll_lines > 0) {
                        const sb = w._scrollbar_info;
                        const boxX = sb.boxX !== undefined ? sb.boxX : 12;
                        const boxY = sb.boxY !== undefined ? sb.boxY : w.y;
                        const boxW = sb.boxW !== undefined ? sb.boxW : (node.size[0] - 24);
                        const boxH = sb.boxH !== undefined ? sb.boxH : 36;
                        if (lx >= boxX && lx <= boxX + boxW && ly >= boxY && ly <= boxY + boxH) {
                            return { node, widget: w, cObj };
                        }
                    }
                }
                return null;
            }

            function getHoveredImgPreviewCardFromEvent(e) {
                const cObj = (window.LGraphCanvas && window.LGraphCanvas.active_canvas) || window.canvas || window.graphcanvas;
                if (!cObj || !cObj.canvas || !cObj.graph) return null;
                if (e && e.target && e.target !== cObj.canvas) return null;

                const rect = cObj.canvas.getBoundingClientRect();
                const scale = (cObj.ds && cObj.ds.scale) ? cObj.ds.scale : 1.0;
                const offset = (cObj.ds && cObj.ds.offset) ? cObj.ds.offset : [0, 0];
                const graphX = (e.clientX - rect.left) / scale - offset[0];
                const graphY = (e.clientY - rect.top) / scale - offset[1];

                const node = cObj.graph.getNodeOnPos(graphX, graphY, cObj.visible_nodes, 5);
                if (!isImgPreviewNode(node) || !node.pos) return null;

                const lx = graphX - node.pos[0];
                const ly = graphY - node.pos[1];
                const layout = getImgNodePreviewLayout(node);
                const target = hitTestImgPreview(layout, lx, ly);
                if (target !== "card") return null;

                return { node, layout, lx, ly, scale, cObj };
            }

            window.addEventListener("wheel", function(e) {
                const scrollHit = getHoveredScrollableNodeWidget(e);
                if (scrollHit) {
                    let delta = 0;
                    if (e.deltaY != null && e.deltaY !== 0) delta = e.deltaY;
                    else if (e.wheelDeltaY != null && e.wheelDeltaY !== 0) delta = -e.wheelDeltaY;
                    else if (e.wheelDelta != null && e.wheelDelta !== 0) delta = -e.wheelDelta;
                    else if (e.detail != null && e.detail !== 0) delta = e.detail * 60;
                    if (delta !== 0) {
                        const step = delta > 0 ? 1 : -1;
                        const cur = scrollHit.widget._scroll_line || 0;
                        const next = Math.max(0, Math.min(cur + step, scrollHit.widget._max_scroll_lines));
                        if (next !== cur) {
                            scrollHit.widget._scroll_line = next;
                            if (scrollHit.node.setDirtyCanvas) scrollHit.node.setDirtyCanvas(true, true);
                            if (scrollHit.cObj && scrollHit.cObj.draw) scrollHit.cObj.draw(true, true);
                        }
                    }
                    e.preventDefault();
                    e.stopPropagation();
                    if (typeof e.stopImmediatePropagation === "function") {
                        e.stopImmediatePropagation();
                    }
                    return;
                }

                const hit = getHoveredImgPreviewCardFromEvent(e);
                if (!hit) return;

                if (typeof window.closeAllActiveNodeEditors === "function") {
                    window.closeAllActiveNodeEditors(true);
                }

                e.preventDefault();
                e.stopPropagation();
                if (typeof e.stopImmediatePropagation === "function") {
                    e.stopImmediatePropagation();
                }

                const { node, layout, lx, ly } = hit;
                if (node._cardResetAnimId) {
                    cancelAnimationFrame(node._cardResetAnimId);
                    node._cardResetAnimId = null;
                }

                let delta = 0;
                if (e.deltaY != null && e.deltaY !== 0) delta = -e.deltaY;
                else if (e.wheelDeltaY != null && e.wheelDeltaY !== 0) delta = e.wheelDeltaY;
                else if (e.wheelDelta != null && e.wheelDelta !== 0) delta = e.wheelDelta;
                else if (e.detail != null && e.detail !== 0) delta = e.detail * -60;
                if (delta === 0) return;

                const zoomFactor = delta > 0 ? 1.15 : (1 / 1.15);
                const curZoom = (typeof node._cardZoom === "number" && !isNaN(node._cardZoom) && node._cardZoom > 0) ? node._cardZoom : 1.0;
                const curPanX = (typeof node._cardPanX === "number" && !isNaN(node._cardPanX)) ? node._cardPanX : 0;
                const curPanY = (typeof node._cardPanY === "number" && !isNaN(node._cardPanY)) ? node._cardPanY : 0;

                const newZoom = Math.min(Math.max(curZoom * zoomFactor, 1.0), 15.0);
                if (newZoom <= 1.02 && delta < 0) {
                    resetImgPreviewTransform(node, true);
                    return;
                }

                const dx = lx - layout.cardCenterX;
                const dy = ly - layout.cardCenterY;
                const ratio = newZoom / curZoom;

                node._cardPanX = dx - (dx - curPanX) * ratio;
                node._cardPanY = dy - (dy - curPanY) * ratio;
                node._cardZoom = newZoom;

                if (node.setDirtyCanvas) node.setDirtyCanvas(true, false);
                if (hit.cObj && typeof hit.cObj.draw === "function") hit.cObj.draw(true, false);
            }, { capture: true, passive: false });

            let activePanSession = null;

            function onMiddleDown(e) {
                const isMiddle = (e.button === 1 || e.which === 2);
                if (!isMiddle) return;
                if (activePanSession) return;

                const hit = getHoveredImgPreviewCardFromEvent(e);
                if (!hit) return;

                if (typeof window.closeAllActiveNodeEditors === "function") {
                    window.closeAllActiveNodeEditors(true);
                }

                e.preventDefault();
                e.stopPropagation();
                if (typeof e.stopImmediatePropagation === "function") {
                    e.stopImmediatePropagation();
                }

                const { node, cObj } = hit;
                if (node._cardResetAnimId) {
                    cancelAnimationFrame(node._cardResetAnimId);
                    node._cardResetAnimId = null;
                }

                if (typeof node._cardZoom !== "number" || isNaN(node._cardZoom) || node._cardZoom <= 0) {
                    node._cardZoom = 1.0;
                }
                if (typeof node._cardPanX !== "number" || isNaN(node._cardPanX)) node._cardPanX = 0;
                if (typeof node._cardPanY !== "number" || isNaN(node._cardPanY)) node._cardPanY = 0;

                node._isCardPanning = true;
                updateImgPreviewCursor(node, cObj, "card");

                activePanSession = {
                    node: node,
                    cObj: cObj,
                    lastX: e.clientX,
                    lastY: e.clientY
                };

                const onWindowMove = (eMove) => {
                    if (!activePanSession) return;
                    eMove.preventDefault();
                    eMove.stopPropagation();
                    if (typeof eMove.stopImmediatePropagation === "function") {
                        eMove.stopImmediatePropagation();
                    }

                    const curScale = (activePanSession.cObj && activePanSession.cObj.ds && activePanSession.cObj.ds.scale)
                        ? activePanSession.cObj.ds.scale
                        : 1.0;
                    const dx = (eMove.clientX - activePanSession.lastX) / curScale;
                    const dy = (eMove.clientY - activePanSession.lastY) / curScale;
                    activePanSession.lastX = eMove.clientX;
                    activePanSession.lastY = eMove.clientY;

                    activePanSession.node._cardPanX = (activePanSession.node._cardPanX || 0) + dx;
                    activePanSession.node._cardPanY = (activePanSession.node._cardPanY || 0) + dy;

                    if (activePanSession.node.setDirtyCanvas) activePanSession.node.setDirtyCanvas(true, false);
                    if (activePanSession.cObj && typeof activePanSession.cObj.draw === "function") {
                        activePanSession.cObj.draw(true, false);
                    }
                };

                const onWindowUp = (eUp) => {
                    if (!activePanSession) return;
                    const targetNode = activePanSession.node;
                    const targetCanvas = activePanSession.cObj;
                    activePanSession = null;
                    targetNode._isCardPanning = false;
                    updateImgPreviewCursor(targetNode, targetCanvas, targetNode._hoverTarget || null);
                    if (targetNode.setDirtyCanvas) targetNode.setDirtyCanvas(true, false);

                    window.removeEventListener("pointermove", onWindowMove, true);
                    window.removeEventListener("mousemove", onWindowMove, true);
                    window.removeEventListener("pointerup", onWindowUp, true);
                    window.removeEventListener("mouseup", onWindowUp, true);
                    window.removeEventListener("pointercancel", onWindowUp, true);
                    window.removeEventListener("blur", onWindowUp);
                };

                window.addEventListener("pointermove", onWindowMove, true);
                window.addEventListener("mousemove", onWindowMove, true);
                window.addEventListener("pointerup", onWindowUp, true);
                window.addEventListener("mouseup", onWindowUp, true);
                window.addEventListener("pointercancel", onWindowUp, true);
                window.addEventListener("blur", onWindowUp);
            }

            window.addEventListener("pointerdown", onMiddleDown, { capture: true, passive: false });
            window.addEventListener("mousedown", onMiddleDown, { capture: true, passive: false });

            window.addEventListener("auxclick", function(e) {
                if (e.button === 1 || e.which === 2) {
                    const hit = getHoveredImgPreviewCardFromEvent(e);
                    if (hit) {
                        e.preventDefault();
                        e.stopPropagation();
                    }
                }
            }, true);

            window.addEventListener("keydown", function(e) {
                if (e.key !== "r" && e.key !== "R") return;
                if (e.ctrlKey || e.metaKey || e.altKey) return;

                const activeEl = document.activeElement;
                if (activeEl && (activeEl.tagName === "INPUT" || activeEl.tagName === "TEXTAREA" || activeEl.isContentEditable || (activeEl.classList && activeEl.classList.contains("ace_text-input")))) {
                    return;
                }

                const cObj = (window.LGraphCanvas && window.LGraphCanvas.active_canvas) || window.canvas || window.graphcanvas;
                if (!cObj || !cObj.graph || !Array.isArray(cObj.graph._nodes)) return;

                for (let i = cObj.graph._nodes.length - 1; i >= 0; i--) {
                    const n = cObj.graph._nodes[i];
                    if (isImgPreviewNode(n) && n.mouseOver && n._hoverTarget === "card") {
                        e.preventDefault();
                        e.stopPropagation();
                        resetImgPreviewTransform(n, true);
                        break;
                    }
                }
            });
        })();


window.PyxisUIPreviewCardKit = Object.freeze({
    loadPreviewImage,
    getImgNodePreviewLayout,
    hitTestImgPreview,
    updateImgPreviewCursor,
    clearImgPreviewTooltipDelay,
    scheduleImgPreviewTooltip,
    bindImgPreviewReleaseCleanup,
    getUnifiedPreviewCardLayout,
    hitTestUnifiedPreviewCard,
    drawUnifiedPreviewTopScrubber,
    drawUnifiedPreviewBottomBar,
    drawUnifiedPreviewResetZoomBtn,
    updateImgPreviewHoverTooltip,
    resetImgPreviewTransform
});
