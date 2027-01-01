/*
 * Pyxis Effector - Unified Core Canvas Kit
 * Shared measurement, logical text wrapping, coordinate normalization, right-side
 * reserve calculation, and faithful Canvas 2D drawing primitives supporting each
 * node's original visual accents and layout variants.
 */

(function(global) {
    "use strict";

    let _measureCanvasCtx = null;
    const _textWidthCache = new Map();
    const _TEXT_WIDTH_CACHE_MAX = 4096;

    function getTokens() {
        return global.PyxisUITokens;
    }

    function traceRoundedRect(ctx, x, y, w, h, r) {
        if (!ctx) return;
        ctx.beginPath();
        if (typeof ctx.roundRect === "function") {
            ctx.roundRect(x, y, w, h, r);
        } else {
            ctx.rect(x, y, w, h);
        }
    }

    function containsAssdrawDrawing(val) {
        if (!val || typeof val !== "string") return false;
        const str = val.trim();
        if (/^m\s+[-?\d]/i.test(str) || /^m\s*[-?\d]/i.test(str) || str.startsWith("m ") || str.startsWith("m-") || str.startsWith("m0")) {
            return true;
        }
        if (/\bm\s+[-?\d]/i.test(str) && (/\b[lbcs]\s+[-?\d]/i.test(str) || str.includes(" b ") || str.includes(" l ") || str.includes(" c ") || str.includes(" s "))) {
            return true;
        }
        if (str.includes("m ") && (str.includes(" l ") || str.includes(" b ") || str.includes(" c ") || str.includes(" s "))) {
            return true;
        }
        return false;
    }

    function splitLogicalUnits(line) {
        if (!line || typeof line !== "string") return [];
        const units = [];
        let current = "";
        for (let i = 0; i < line.length; i++) {
            const ch = line[i];
            const prev = i > 0 ? line[i - 1] : "";
            if (current.length > 0) {
                if (ch === "\\" && prev !== "\\" && prev !== " " && prev !== "\t") {
                    units.push(current);
                    current = "";
                } else if ((ch === "+" || ch === "-" || ch === "*" || ch === "/") && /[a-zA-Z0-9_.)]/.test(prev)) {
                    units.push(current);
                    current = "";
                }
            }
            current += ch;
            if (ch === " " || ch === "\t") {
                units.push(current);
                current = "";
            } else if (ch === "," || ch === ";") {
                const next = i + 1 < line.length ? line[i + 1] : "";
                if (next !== " " && next !== "\t" && next !== "," && next !== ";") {
                    units.push(current);
                    current = "";
                }
            }
        }
        if (current.length > 0) {
            units.push(current);
        }
        return units;
    }

    function getExactTextWidth(text, font) {
        if (!text) return 0;
        const strVal = String(text);
        let f = font || "bold 11px Consolas, monospace";
        if (f === "bold 11px monospace") f = "bold 11px Consolas, monospace";
        const cacheKey = strVal + "|" + f;
        const cached = _textWidthCache.get(cacheKey);
        if (cached !== undefined) return cached;

        let measured = 0;
        try {
            if (!_measureCanvasCtx && typeof document !== "undefined") {
                const canvas = document.createElement("canvas");
                _measureCanvasCtx = canvas.getContext("2d");
            }
            if (_measureCanvasCtx) {
                _measureCanvasCtx.font = f;
                measured = _measureCanvasCtx.measureText(strVal).width;
            } else {
                measured = strVal.length * 7.2;
            }
        } catch (_e) {
            measured = strVal.length * 7.2;
        }

        if (_textWidthCache.size >= _TEXT_WIDTH_CACHE_MAX) {
            const firstKey = _textWidthCache.keys().next().value;
            _textWidthCache.delete(firstKey);
        }
        _textWidthCache.set(cacheKey, measured);
        return measured;
    }

    function wrapTextToPixelWidth(text, maxPixelWidth, font, logicalBreak, maxLines) {
        if (!text || typeof text !== "string") return [""];
        const maxW = Math.max(20, maxPixelWidth || 300);
        const fontStr = font || "bold 12px Consolas, monospace";

        const rawLines = text.split("\n");
        const result = [];
        const maxResultLines = (typeof maxLines === "number" && maxLines > 0) ? maxLines : 200;

        for (let i = 0; i < rawLines.length; i++) {
            if (result.length >= maxResultLines) {
                result.push("...");
                break;
            }
            const line = rawLines[i];
            if (!line) {
                result.push("");
                continue;
            }
            if (getExactTextWidth(line, fontStr) <= maxW) {
                result.push(line);
                continue;
            }

            if (logicalBreak) {
                const units = splitLogicalUnits(line);
                let current = "";
                for (let j = 0; j < units.length; j++) {
                    if (result.length >= maxResultLines) {
                        current = "";
                        result.push("...");
                        break;
                    }
                    const unit = units[j];
                    const testLine = current + unit;
                    if (getExactTextWidth(testLine, fontStr) <= maxW) {
                        current = testLine;
                    } else {
                        if (current) {
                            result.push(current);
                            current = "";
                            if (result.length >= maxResultLines) {
                                result.push("...");
                                break;
                            }
                        }
                        if (getExactTextWidth(unit, fontStr) <= maxW) {
                            current = unit;
                        } else {
                            let sub = "";
                            for (let c = 0; c < unit.length; c++) {
                                if (result.length >= maxResultLines) {
                                    sub = "";
                                    result.push("...");
                                    break;
                                }
                                const ch = unit[c];
                                const nextSub = sub + ch;
                                if (sub && getExactTextWidth(nextSub, fontStr) > maxW) {
                                    result.push(sub);
                                    sub = ch;
                                } else {
                                    sub = nextSub;
                                }
                            }
                            current = sub;
                        }
                    }
                }
                if (current) {
                    result.push(current);
                }
                continue;
            }

            const tokens = line.split(" ");
            let current = "";
            for (let j = 0; j < tokens.length; j++) {
                if (result.length >= maxResultLines) {
                    current = "";
                    result.push("...");
                    break;
                }
                const token = tokens[j];
                if (token === "" && j > 0) {
                    const testSpace = current + " ";
                    if (getExactTextWidth(testSpace, fontStr) <= maxW) {
                        current = testSpace;
                    } else {
                        result.push(current);
                        current = "";
                    }
                    continue;
                }
                const testLine = current ? (current + " " + token) : token;
                if (getExactTextWidth(testLine, fontStr) <= maxW) {
                    current = testLine;
                } else {
                    if (current) {
                        result.push(current);
                        current = "";
                        if (result.length >= maxResultLines) {
                            result.push("...");
                            break;
                        }
                    }
                    if (getExactTextWidth(token, fontStr) <= maxW) {
                        current = token;
                    } else {
                        let sub = "";
                        for (let c = 0; c < token.length; c++) {
                            if (result.length >= maxResultLines) {
                                sub = "";
                                result.push("...");
                                break;
                            }
                            const ch = token[c];
                            const nextSub = sub + ch;
                            if (sub && getExactTextWidth(nextSub, fontStr) > maxW) {
                                result.push(sub);
                                sub = ch;
                            } else {
                                sub = nextSub;
                            }
                        }
                        current = sub;
                    }
                }
            }
            if (current) {
                result.push(current);
            }
        }

        return result.length > 0 ? result : [""];
    }

    function isFilePathPropOrVal(propKey, val) {
        if (!val || typeof val !== "string") return false;
        const p = String(propKey || "").toLowerCase();
        if (p === "text" || p === "texto" || p === "valor" || p === "value" || p === "formato" || p === "format" || p === "key" || p === "default" || p === "tag" || p === "variables" || p === "code" || p.startsWith("in")) {
            return false;
        }
        if (p === "image_path" || p === "audio_path" || p === "file_path" || p === "path" || p.includes("ruta")) {
            return true;
        }
        const str = val.trim();
        if (/^[a-zA-Z]:[\\\/]/.test(str) || /^\\\\[^\\\/]+[\\\/][^\\\/]+/.test(str) || str.startsWith("./") || str.startsWith("../")) {
            return true;
        }
        if ((str.includes("/") || str.includes("\\")) && /\.(png|jpg|jpeg|gif|webp|bmp|wav|mp3|ogg|flac|aac|ass|srt|txt|py|lua|json)$/i.test(str)) {
            return true;
        }
        return false;
    }

    function isCompactTextPropOrVal(propKey, val) {
        const p = String(propKey || "").toLowerCase();
        if (p === "formato" || p === "format" || p.includes("format")) return false;
        if (containsAssdrawDrawing(val)) {
            return false;
        }
        if (p === "shape" || p === "forma" || p === "frames" || p === "drawing" || p === "code" || p === "code_val" || p === "shp" || p === "shp_val" || p.includes("drawing") || p.includes("dibujo") || (p.includes("shape") && !p.includes("format"))) {
            return true;
        }
        if (!val || typeof val !== "string") return false;
        const str = val.trim();
        if (/^m\s+[-?\d]/i.test(str) || /^m\s*[-?\d]/i.test(str) || str.startsWith("m ") || str.startsWith("m-") || (str.includes(" b ") && str.startsWith("m"))) {
            return true;
        }
        return false;
    }

    function formatPathForDisplay(val, maxPxWidth, font) {
        if (!val) return "";
        const fontStr = font || "bold 11px monospace";
        const availableWidth = maxPxWidth || 100;
        if (getExactTextWidth(val, fontStr) <= availableWidth) return val;

        const parts = String(val).replace(/\\/g, "/").split("/");
        const filename = parts[parts.length - 1] || val;
        const shortText = ".../" + filename;
        if (getExactTextWidth(shortText, fontStr) <= availableWidth) {
            return shortText;
        }
        let sub = filename;
        while (sub.length > 4 && getExactTextWidth("..." + sub, fontStr) > availableWidth) {
            sub = sub.substring(1);
        }
        return "..." + sub;
    }

    function getNodeRightReserve(node) {
        const T = getTokens();
        const G = T ? T.GEOMETRY : {
            defaultRightReserveEmpty: 20,
            defaultRightReservePad: 38,
            outputRightReserve: 95,
            previewerRightReserve: 182
        };
        if (!node) return G.defaultRightReserveEmpty;
        const isSalidaNode = !!(node.title === "Output" || (node.type && String(node.type).includes("Output")));
        if (isSalidaNode) {
            return G.outputRightReserve;
        }
        const isPreviewNode = !!((node.type && (String(node.type).toLowerCase().includes("preview") || String(node.type).toLowerCase().includes("previsualizador"))) || (node.title && String(node.title).toLowerCase().includes("previsualizador")));
        if (isPreviewNode) {
            return G.previewerRightReserve;
        }
        let maxOutW = 0;
        const outputs = node.outputs || [];
        outputs.forEach(out => {
            if (out && (out.name || out.label)) {
                let outText = out.label != null ? out.label : out.name;
                if (outText && global.PyxisI18n && outText !== " ") {
                    outText = global.PyxisI18n.translateSlot(outText);
                }
                const ow = getExactTextWidth(outText, "11px Arial, sans-serif");
                if (ow > maxOutW) maxOutW = ow;
            }
        });
        return maxOutW > 0 ? Math.ceil(maxOutW + G.defaultRightReservePad) : G.defaultRightReserveEmpty;
    }

    function isVec2(v) {
        return Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2);
    }

    function getSafeLocalPos(node, rawPos, evt) {
        if (evt && typeof evt.canvasX === "number" && typeof evt.canvasY === "number" && node && node.pos) {
            return [evt.canvasX - node.pos[0], evt.canvasY - node.pos[1]];
        }
        if (!rawPos) return [0, 0];
        return [rawPos[0], rawPos[1]];
    }

    function drawHeaderBadge(ctx, rect, text, styleOpts) {
        if (!ctx || !rect) return;
        const T = getTokens();
        const opts = styleOpts || {};
        const bg = opts.bg || T.COLORS.headerPillBg;
        const border = opts.border || T.COLORS.controlBorder;
        const textColor = opts.textColor || T.COLORS.controlText;
        const font = opts.font || T.FONTS.headerPill;
        const lineWidth = opts.lineWidth !== undefined ? opts.lineWidth : 1.2;
        const radius = opts.radius !== undefined ? opts.radius : T.GEOMETRY.pillR;
        const baselineY = opts.baselineY !== undefined ? opts.baselineY : (rect.y + 14);

        ctx.save();
        ctx.fillStyle = bg;
        ctx.strokeStyle = border;
        ctx.lineWidth = lineWidth;
        traceRoundedRect(ctx, rect.x, rect.y, rect.w, rect.h, radius);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = textColor;
        ctx.font = font;
        ctx.textAlign = opts.textAlign || "center";
        if (opts.textBaseline) ctx.textBaseline = opts.textBaseline;
        const tx = opts.textX !== undefined ? opts.textX : (rect.x + rect.w / 2);
        ctx.fillText(String(text || ""), tx, baselineY);
        ctx.restore();
    }

    function drawExpandPair(ctx, opts) {
        if (!ctx || !opts) return;
        const T = getTokens();
        const variant = opts.variant || "translucent";
        const canRemove = Boolean(opts.canRemove);
        const plus = opts.plus;
        const minus = opts.minus;
        const radius = opts.radius !== undefined ? opts.radius : (variant === "slate" ? 4 : 5);
        const lineWidth = opts.lineWidth !== undefined ? opts.lineWidth : (variant === "slate" ? 1 : 1.2);
        const textYOffset = opts.textYOffset !== undefined ? opts.textYOffset : (variant === "slate" ? 4 : 13);

        ctx.save();
        if (opts.font) ctx.font = opts.font;
        if (opts.textAlign) ctx.textAlign = opts.textAlign;

        if (variant === "slate") {
            const s = T.COLORS.accents.slateButton;
            const activeBorder = opts.activeBorder || "rgba(255, 255, 255, 0.25)";
            const disabledBorder = opts.disabledBorder || s.border;
            // Plus button
            ctx.fillStyle = s.bg;
            ctx.strokeStyle = activeBorder;
            ctx.lineWidth = lineWidth;
            traceRoundedRect(ctx, plus.x, plus.y, plus.w, plus.h, radius);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = s.plusText;
            ctx.fillText("+", plus.x + plus.w / 2, plus.y + plus.h / 2 + textYOffset);

            // Minus button
            ctx.fillStyle = canRemove ? s.bg : (opts.disabledBg || "#0f172a");
            ctx.strokeStyle = canRemove ? activeBorder : disabledBorder;
            ctx.lineWidth = lineWidth;
            traceRoundedRect(ctx, minus.x, minus.y, minus.w, minus.h, radius);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = canRemove ? s.minusText : s.disabledText;
            ctx.fillText("-", minus.x + minus.w / 2, minus.y + minus.h / 2 + textYOffset);
        } else {
            const em = T.COLORS.accents.emerald;
            const dg = T.COLORS.accents.danger;
            // Plus button
            ctx.fillStyle = T.COLORS.headerPillBg;
            ctx.strokeStyle = em.border;
            ctx.lineWidth = lineWidth;
            traceRoundedRect(ctx, plus.x, plus.y, plus.w, plus.h, radius);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = em.text;
            ctx.fillText("+", plus.x + plus.w / 2, plus.y + textYOffset);

            // Minus button
            ctx.fillStyle = T.COLORS.headerPillBg;
            ctx.strokeStyle = canRemove ? dg.border : dg.disabledBorder;
            ctx.lineWidth = lineWidth;
            traceRoundedRect(ctx, minus.x, minus.y, minus.w, minus.h, radius);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = canRemove ? dg.text : dg.disabledText;
            ctx.fillText("-", minus.x + minus.w / 2, minus.y + textYOffset);
        }
        ctx.restore();
    }

    function drawCanvasScrollbar(ctx, trackRect, ratio, visibleRatio, isDragging) {
        if (!ctx || !trackRect) return null;
        const T = getTokens();
        const barW = isDragging ? 5.5 : 4.5;
        const trackX = trackRect.x + trackRect.w - barW - 2;
        const trackY = trackRect.y + 4;
        const trackH = Math.max(12, trackRect.h - 8);
        const clampedVis = Math.max(0.08, Math.min(1, Number(visibleRatio) || 1));
        const thumbH = Math.max(12, Math.min(trackH, trackH * clampedVis));
        const maxTravel = Math.max(0, trackH - thumbH);
        const clampedRatio = Math.max(0, Math.min(1, Number(ratio) || 0));
        const thumbY = trackY + maxTravel * clampedRatio;

        ctx.save();
        ctx.fillStyle = isDragging ? T.COLORS.scrollbarTrackDrag : T.COLORS.scrollbarTrackIdle;
        traceRoundedRect(ctx, trackX, trackY, barW, trackH, barW / 2);
        ctx.fill();

        ctx.fillStyle = isDragging ? T.COLORS.scrollbarThumbDrag : T.COLORS.scrollbarThumbIdle;
        traceRoundedRect(ctx, trackX, thumbY, barW, thumbH, barW / 2);
        ctx.fill();
        ctx.restore();

        return {
            trackX,
            trackY,
            trackW: barW,
            trackH,
            thumbY,
            thumbH,
            maxTravel
        };
    }

    function drawFooterCounter(ctx, node, text) {
        if (!ctx || !node || !text) return;
        const T = getTokens();
        const w = (node.size && node.size[0]) ? node.size[0] : 200;
        const h = (node.size && node.size[1]) ? node.size[1] : 100;
        ctx.save();
        ctx.font = T.FONTS.footer;
        ctx.fillStyle = T.COLORS.labelMuted;
        ctx.textAlign = "center";
        ctx.textBaseline = "alphabetic";
        ctx.fillText(String(text), w / 2, h - T.GEOMETRY.footerBaselineOffset);
        ctx.restore();
    }

    global.PyxisUICanvasKit = Object.freeze({
        traceRoundedRect,
        containsAssdrawDrawing,
        splitLogicalUnits,
        getExactTextWidth,
        wrapTextToPixelWidth,
        isFilePathPropOrVal,
        isCompactTextPropOrVal,
        formatPathForDisplay,
        getNodeRightReserve,
        isVec2,
        getSafeLocalPos,
        drawHeaderBadge,
        drawExpandPair,
        drawCanvasScrollbar,
        drawFooterCounter
    });
})(typeof window !== "undefined" ? window : globalThis);
