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
 * @file loop_nodes.js
 * @description UI setups and iteration counter inspectors for Loops category nodes.
 * @module PyxisLoopNodes
 * @author Pyxis Effector Team
 * @license GPL-3.0-or-later
 */

        function setupMainLoopNode(node) {
            if (!node.properties) node.properties = {};
            if (!node.properties.iterator) node.properties.iterator = "syl";
            if (!node.properties.blank_mode) node.properties.blank_mode = "No Blank (Ignorar Espacios)";
            if (node.properties.preserve_tags === undefined) node.properties.preserve_tags = true;
            if (node.properties.iterador !== undefined) delete node.properties.iterador;
            if (node.properties.noblank !== undefined) delete node.properties.noblank;

            node.widgets = [];

            node.computeSize = function() {
                return [255, 82];
            };
            if (node.size) {
                node.size[0] = Math.max(node.size[0] || 255, 255);
                node.size[1] = 82;
            }

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                if (info && info.size && Array.isArray(info.size)) {
                    this.size = [Math.max(info.size[0], 255), info.size[1]];
                } else {
                    this.size = this.computeSize();
                }
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                ctx.save();
                ctx.font = "bold 10px monospace";
                const badgeH = 20;
                const badgeY = -25;

                const iter = String(this.properties.iterator || "syl");
                const unitText = iter.toUpperCase();
                const unitTextW = ctx.measureText(unitText).width;
                const unitBadgeW = Math.max(48, unitTextW + 14);
                const unitBadgeX = this.size[0] - unitBadgeW - 8;

                this._unit_badge_bounds = { x: unitBadgeX, y: badgeY, w: unitBadgeW, h: badgeH };

                const T = window.PyxisUITokens;
                const CK = window.PyxisUICanvasKit;
                CK.drawHeaderBadge(ctx, { x: unitBadgeX, y: badgeY, w: unitBadgeW, h: badgeH }, unitText, {
                    bg: T.COLORS.headerPillBg,
                    border: T.COLORS.accents.cyan.border,
                    textColor: T.COLORS.accents.cyan.text,
                    font: T.FONTS.headerPill
                });

                const isNoBlank = !String(this.properties.noblank || "").includes("Con") && !String(this.properties.noblank || "").includes("With");
                const blankText = window.PyxisI18n ? window.PyxisI18n.getBlankBadgeText(isNoBlank) : (isNoBlank ? "NO BLANK" : "WITH BLANK");
                const blankTextW = ctx.measureText(blankText).width;
                const blankBadgeW = Math.max(68, blankTextW + 14);
                const blankBadgeX = unitBadgeX - blankBadgeW - 6;

                this._blank_badge_bounds = { x: blankBadgeX, y: badgeY, w: blankBadgeW, h: badgeH };

                CK.drawHeaderBadge(ctx, { x: blankBadgeX, y: badgeY, w: blankBadgeW, h: badgeH }, blankText, {
                    bg: T.COLORS.headerPillBg,
                    border: isNoBlank ? T.COLORS.accents.emerald.border : T.COLORS.placeholder,
                    textColor: isNoBlank ? T.COLORS.accents.emerald.text : T.COLORS.labelMuted,
                    font: T.FONTS.headerPill
                });

                // Interactive checkbox-pill for Preserve Tags
                const isPreserve = this.properties.preserve_tags !== false;
                const pillX = 12;
                const pillY = 18;
                const pillW = 128;
                const pillH = 24;
                this._preserve_pill_bounds = { x: pillX, y: pillY, w: pillW, h: pillH };

                CK.traceRoundedRect(ctx, pillX, pillY, pillW, pillH, 6);
                ctx.fillStyle = isPreserve ? T.COLORS.accents.emerald.bg : T.COLORS.accents.inactive.bg;
                ctx.fill();
                ctx.strokeStyle = isPreserve ? T.COLORS.accents.emerald.border : T.COLORS.accents.inactive.border;
                ctx.lineWidth = 1.2;
                ctx.stroke();

                const checkX = pillX + 6;
                const checkY = pillY + 4;
                const checkSize = 16;
                CK.traceRoundedRect(ctx, checkX, checkY, checkSize, checkSize, 4);
                ctx.fillStyle = isPreserve ? T.COLORS.accents.emerald.solid : T.COLORS.accents.inactive.checkboxBg;
                ctx.fill();
                ctx.strokeStyle = isPreserve ? T.COLORS.accents.emerald.brightBorder : T.COLORS.placeholder;
                ctx.lineWidth = 1.2;
                ctx.stroke();

                if (isPreserve) {
                    ctx.strokeStyle = T.COLORS.white;
                    ctx.lineWidth = 2.0;
                    ctx.beginPath();
                    ctx.moveTo(checkX + 3.5, checkY + 8);
                    ctx.lineTo(checkX + 6.5, checkY + 11.5);
                    ctx.lineTo(checkX + 12.5, checkY + 4.5);
                    ctx.stroke();
                }

                ctx.font = "bold 9.5px sans-serif";
                ctx.fillStyle = isPreserve ? T.COLORS.accents.emerald.brightText : T.COLORS.labelMuted;
                ctx.textAlign = "left";
                const pillText = window.PyxisI18n ? window.PyxisI18n.t("nodes.badges.keep_tags") : "KEEP TAGS";
                ctx.fillText(pillText, checkX + checkSize + 7, pillY + 16);

                const iterStr = String(this.properties.iterator || "syl").toLowerCase();
                CK.drawFooterCounter(ctx, this, `${iterStr}.i, ${iterStr}.n`);

                ctx.restore();
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, pos, canvas) {
                if (oldMouseDown && oldMouseDown.call(this, e, pos, canvas)) return true;

                if (this._unit_badge_bounds) {
                    const b = this._unit_badge_bounds;
                    if (pos[0] >= b.x && pos[0] <= b.x + b.w &&
                        pos[1] >= b.y && pos[1] <= b.y + b.h) {

                        const units = ["syl", "line", "word", "char"];
                        let idx = units.indexOf(this.properties.iterator || "syl");
                        if (idx === -1) idx = 0;
                        const nextIdx = (idx + 1) % units.length;
                        const nextUnit = units[nextIdx];
                        this.properties.iterator = nextUnit;
                        if (this.properties.iterador !== undefined) delete this.properties.iterador;

                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false });
                        return true;
                    }
                }

                if (this._blank_badge_bounds) {
                    const b = this._blank_badge_bounds;
                    if (pos[0] >= b.x && pos[0] <= b.x + b.w &&
                        pos[1] >= b.y && pos[1] <= b.y + b.h) {

                        const isNoBlank = !String(this.properties.blank_mode || this.properties.noblank || "").includes("Con") && !String(this.properties.blank_mode || this.properties.noblank || "").includes("With");
                        const nextBlank = isNoBlank ? "With Blanks (All)" : "No Blank (Ignorar Espacios)";
                        this.properties.blank_mode = nextBlank;
                        this.properties.noblank = nextBlank;

                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false });
                        return true;
                    }
                }

                if (this._preserve_pill_bounds) {
                    const b = this._preserve_pill_bounds;
                    if (pos[0] >= b.x && pos[0] <= b.x + b.w &&
                        pos[1] >= b.y && pos[1] <= b.y + b.h) {

                        this.properties.preserve_tags = !(this.properties.preserve_tags !== false);
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false });
                        return true;
                    }
                }
            };
        }

        const MAXLOOP_MODES = [
            { full: "Normal", short: "NORMAL" },
            { full: "FBF", short: "FBF" }
        ];


        function setupMaxLoopNode(node) {
            if (!node.properties) node.properties = {};
            if (node.properties.mode === undefined) node.properties.mode = "Normal";
            if (node.properties.iterations === undefined) node.properties.iterations = "3";
            if (node.properties.modo !== undefined) delete node.properties.modo;
            if (node.properties.veces !== undefined) delete node.properties.veces;
            if (node.properties.step_ms === undefined) node.properties.step_ms = "41.7";
            if (node.properties.start_time === undefined) node.properties.start_time = "start_time";
            if (node.properties.end_time === undefined) node.properties.end_time = "end_time";
            if (node.properties.var_name === undefined) node.properties.var_name = "j";

            node.widgets_up = true;

            function updateMaxLoopInputs() {
                const curMode = String(node.properties.mode || "Normal");
                const isFBF = (curMode.toLowerCase() === "fbf");

                const oldInputs = node.inputs ? [...node.inputs] : [];

                if (isFBF) {
                    const reqInputs = [
                        { name: "Loop In", type: "loop", label: "Loop In", pos: [10, 18] },
                        { name: "Start", type: "data", label: " ", pos: [10, 66], property: "start_time" },
                        { name: "End", type: "data", label: " ", pos: [10, 89], property: "end_time" }
                    ];

                    node.inputs = [];
                    reqInputs.forEach((req, idx) => {
                        const oldInp = oldInputs.find(i => i && (i.name === req.name || i.property === req.property)) || oldInputs[idx];
                        const linkId = oldInp ? oldInp.link : null;
                        node.inputs.push({
                            name: req.name,
                            type: req.type,
                            label: req.label,
                            pos: req.pos,
                            link: linkId,
                            property: req.property
                        });
                    });
                } else {
                    const link0 = (oldInputs && oldInputs.length > 0 && oldInputs[0]) ? oldInputs[0].link : null;
                    node.inputs = [{ name: "Loop In", type: "loop", label: "Loop In", pos: [10, 18], link: link0 }];
                }

                const varName = String(node.properties.var_name || "j").trim() || "j";
                if (!node.outputs || node.outputs.length < 3) {
                    node.outputs = [
                        { name: "Loop Out", type: "loop" },
                        { name: "Counter", type: "data" },
                        { name: "Total", type: "data" }
                    ];
                } else {
                    node.outputs[1].name = "Counter";
                    node.outputs[2].name = "Total";
                }

                node.widgets = [];

                const propsConfig = isFBF ? [
                    { name: "Step (ms)", prop: "step_ms", default: "41.7", y: 34 },
                    { name: "Inicio (ms)", prop: "start_time", default: "start_time", y: 57 },
                    { name: "Fin (ms)", prop: "end_time", default: "end_time", y: 80 },
                    { name: "Var Name (j)", prop: "var_name", default: "j", y: 103 }
                ] : [
                    { name: "Iterations (N)", prop: "iterations", default: "3", y: 34 },
                    { name: "Var Name (j)", prop: "var_name", default: "j", y: 57 }
                ];

                propsConfig.forEach((item) => {
                    const curVal = String(node.properties[item.prop] !== undefined ? node.properties[item.prop] : item.default);
                    const w = node.addWidget("text", item.name, curVal, function(val) {
                        const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                        node.properties[item.prop] = cleanVal;
                        if (item.prop === "var_name") {
                            updateMaxLoopInputs();
                        }
                        if (node.computeSize) {
                            const req = node.computeSize();
                            const isVec2 = (window.PyxisUICanvasKit && typeof window.PyxisUICanvasKit.isVec2 === "function")
                                ? window.PyxisUICanvasKit.isVec2
                                : (v => Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2));
                            if (isVec2(req)) {
                                node.size = isVec2(node.size)
                                    ? [Math.max(node.size[0], req[0]), Math.max(node.size[1], req[1])]
                                    : req;
                            }
                        }
                        if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                        if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                    });
                    w.property = item.prop;
                    w.last_y = item.y;
                    w.y = item.y;
                    setupSingleLineTextWidget(node, w, item.name, item.prop);
                });

                if (node.computeSize) {
                    const req = node.computeSize();
                    const isVec2 = (window.PyxisUICanvasKit && typeof window.PyxisUICanvasKit.isVec2 === "function")
                        ? window.PyxisUICanvasKit.isVec2
                        : (v => Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2));
                    if (isVec2(req)) {
                        node.size = isVec2(node.size)
                            ? [Math.max(node.size[0], req[0]), Math.max(node.size[1], req[1])]
                            : req;
                    }
                }
                if (node.setDirtyCanvas && node.graph) node.setDirtyCanvas(true, true);
            }

            node.computeSize = function() {
                const curMode = String(this.properties ? (this.properties.mode || "Normal") : "Normal");
                const isFBF = (curMode.toLowerCase() === "fbf");
                let base_w = isFBF ? 215 : 195;
                let text_req_w = 0;
                if (this.properties) {
                    ["iterations", "step_ms", "start_time", "end_time", "var_name"].forEach(k => {
                        const val = String(this.properties[k] || "");
                        if (val.length > 0) {
                            const tw = getExactTextWidth(val, "bold 11px Consolas, monospace");
                            text_req_w = Math.max(text_req_w, tw);
                        }
                    });
                }
                const right_space = getNodeRightReserve(this);
                const boxW = Math.max(65, Math.ceil(text_req_w + 28));
                const req_h = isFBF ? 150 : 104;
                return [Math.max(base_w, 22 + boxW + right_space), req_h];
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (local_pos && local_pos[1] < 0) {
                    const curMode = String(this.properties ? (this.properties.mode || "Normal") : "Normal");
                    let curIdx = MAXLOOP_MODES.findIndex(m => m.full.toLowerCase() === curMode.toLowerCase() || m.short.toLowerCase() === curMode.toLowerCase());
                    if (curIdx < 0) curIdx = 0;
                    const btnText = MAXLOOP_MODES[curIdx].short;
                    const font = "bold 10px monospace";
                    let textW = 50;
                    if (canvas && canvas.ctx) {
                        canvas.ctx.font = font;
                        textW = canvas.ctx.measureText(btnText).width;
                    }
                    const btnW = Math.max(55, textW + 14);
                    const btnX = this.size[0] - btnW - 8;

                    if (local_pos[0] >= btnX - 4 && local_pos[0] <= btnX + btnW + 6) {
                        const nextIdx = (curIdx + 1) % MAXLOOP_MODES.length;
                        const nextMode = MAXLOOP_MODES[nextIdx].full;
                        this.properties.mode = nextMode;
                        if (this.properties.modo !== undefined) delete this.properties.modo;
                        updateMaxLoopInputs();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "maxloop-mode-change" });
                        return true;
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            node.onDrawForeground = function(ctx) {
                if (this.flags && this.flags.collapsed) return;
                const nodeW = this.size[0];

                const curMode = String(this.properties ? (this.properties.mode || "Normal") : "Normal");
                const mObj = MAXLOOP_MODES.find(m => m.full.toLowerCase() === curMode.toLowerCase() || m.short.toLowerCase() === curMode.toLowerCase()) || MAXLOOP_MODES[0];
                const isFBF = (mObj.short === "FBF");

                ctx.save();
                ctx.font = "bold 10px monospace";
                const textW = ctx.measureText(mObj.short).width;
                const btnW = Math.max(50, textW + 14);
                const btnH = 20;
                const btnX = this.size[0] - btnW - 8;
                const btnY = -25;

                const T = window.PyxisUITokens;
                const CK = window.PyxisUICanvasKit;
                CK.drawHeaderBadge(ctx, { x: btnX, y: btnY, w: btnW, h: btnH }, mObj.short, {
                    bg: isFBF ? T.COLORS.accents.emerald.darkBg : T.COLORS.headerPillBg,
                    border: isFBF ? T.COLORS.accents.emerald.border : T.COLORS.controlBorder,
                    textColor: isFBF ? "#6ee7b7" : T.COLORS.controlText,
                    font: T.FONTS.headerPill
                });
                ctx.restore();

                if (isFBF) {
                    if (this.widgets && this.widgets.length >= 4) {
                        this.widgets[0].y = 34; this.widgets[0].last_y = 34;
                        this.widgets[1].y = 57; this.widgets[1].last_y = 57;
                        this.widgets[2].y = 80; this.widgets[2].last_y = 80;
                        this.widgets[3].y = 103; this.widgets[3].last_y = 103;
                    }
                    if (this.inputs && this.inputs.length >= 3) {
                        this.inputs[0].label = "Loop In";
                        this.inputs[0].pos = [10, 18];
                        this.inputs[1].label = " ";
                        this.inputs[1].pos = [10, 66];
                        this.inputs[2].label = " ";
                        this.inputs[2].pos = [10, 89];
                    }
                } else {
                    if (this.widgets && this.widgets.length >= 2) {
                        this.widgets[0].y = 34; this.widgets[0].last_y = 34;
                        this.widgets[1].y = 57; this.widgets[1].last_y = 57;
                    }
                    if (this.inputs && this.inputs.length >= 1) {
                        this.inputs[0].label = "Loop In";
                        this.inputs[0].pos = [10, 18];
                    }
                }

                const maxLoopCounterText = window.PyxisUINodeLifecycle.resolveNodeFooter(this);
                window.PyxisUICanvasKit.drawFooterCounter(ctx, this, maxLoopCounterText);
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                updateMaxLoopInputs();
            };

            updateMaxLoopInputs();
        }


