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
 * @file functions_nodes.js
 * @description UI setups and visual configurations for Functions category nodes.
 * @module PyxisFunctionsNodes
 * @author Pyxis Effector Team
 * @license GPL-3.0-or-later
 */

        function setupTagMasterNode(node) {
            if (!node.properties) node.properties = {};
            if (!node.properties.tag_type) node.properties.tag_type = "pos";
            node.widgets_up = true;

            function migrateTagProperties(props) {
                if (!props) return;
                const keys = Object.keys(props);
                for (const k of keys) {
                    if (k === "tag_type") continue;
                    const lk = k.toLowerCase();
                    if (lk !== k) {
                        if (props[lk] === undefined) {
                            props[lk] = props[k];
                        }
                        delete props[k];
                    }
                }
            }
            migrateTagProperties(node.properties);

            function resolveTagDefKey(rawType) {
                const raw = String(rawType || "pos").trim();
                if (typeof TAG_DEFINITIONS !== "undefined") {
                    if (TAG_DEFINITIONS[raw]) return raw;
                    const low = raw.toLowerCase();
                    const found = Object.keys(TAG_DEFINITIONS).find(k => k.toLowerCase() === low);
                    if (found) return found;
                }
                return raw.toLowerCase();
            }

            node.computeSize = function() {
                const props = this.properties || node.properties || {};
                const tagKey = resolveTagDefKey(props.tag_type);
                const tagDef = TAG_DEFINITIONS[tagKey] || { params: ["Value"] };
                const reqParams = tagDef.params || ["Value"];
                
                let base_w = 210;
                let text_req_w = 0;
                for (const p in props) {
                    if (p === "tag_type") continue;
                    const val = String(props[p] || "");
                    if (val.length > 0) {
                        const tw = getExactTextWidth(val, "bold 11px Consolas, monospace");
                        if (tw > text_req_w) text_req_w = tw;
                    }
                }
                const right_space = getNodeRightReserve(this);
                const boxW = Math.max(65, Math.ceil(text_req_w + 28));
                return [Math.max(base_w, 22 + boxW + right_space), 11 + reqParams.length * 23 + 58];
            };

            node.updateTagInputs = updateTagInputs;

            function updateTagInputs() {
                const tagKey = resolveTagDefKey(node.properties.tag_type);
                const tagDef = TAG_DEFINITIONS[tagKey] || { params: ["Value"], defaults: { Valor: "" } };
                const reqParams = tagDef.params || ["Value"];
                
                const currentInputNames = (node.inputs || []).map(inp => inp.name);
                const matches = currentInputNames.length === reqParams.length &&
                                reqParams.every((p, idx) => currentInputNames[idx] === p);

                if (!matches) {
                    const oldLinks = {};
                    if (node.inputs) {
                        node.inputs.forEach((inp) => {
                            if (inp.link !== null && inp.link !== undefined) {
                                oldLinks[inp.name] = inp.link;
                            }
                        });
                    }

                    if (!node.inputs) node.inputs = [];

                    while (node.inputs.length > reqParams.length) {
                        node.removeInput(node.inputs.length - 1);
                    }

                    while (node.inputs.length < reqParams.length) {
                        const idx = node.inputs.length;
                        node.addInput(reqParams[idx], "data");
                    }

                    reqParams.forEach((paramName, idx) => {
                        const inputSlot = node.inputs[idx];
                        inputSlot.name = paramName;
                        inputSlot.type = "data";
                        inputSlot.label = " ";
                        inputSlot.pos = [10, 20 + idx * 23];

                        if (inputSlot.link === null || inputSlot.link === undefined) {
                            if (oldLinks[paramName] !== undefined && node.graph && node.graph.links) {
                                const linkId = oldLinks[paramName];
                                if (node.graph.links[linkId]) {
                                    inputSlot.link = linkId;
                                }
                            }
                        }
                    });
                } else {
                    node.inputs.forEach((inp, idx) => {
                        inp.label = " ";
                        inp.pos = [10, 20 + idx * 23];
                    });
                }

                if (node.widgets) {
                    node.widgets = node.widgets.filter(w => w.property === "tag_type");
                } else {
                    node.widgets = [];
                }

                reqParams.forEach((paramName, idx) => {
                    const tagDefault = (tagDef.defaults && tagDef.defaults[paramName] !== undefined)
                        ? tagDef.defaults[paramName]
                        : "";
                    if (node.properties[paramName] === undefined || node.properties[paramName] === "" || ((tagKey === "pos" || tagKey === "org") && node.properties[paramName] === "0")) {
                        node.properties[paramName] = tagDefault;
                    }

                    const curVal = String(node.properties[paramName] !== undefined ? node.properties[paramName] : tagDefault);
                    const w = node.addWidget("text", paramName, curVal, function(val) {
                        const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                        node.properties[paramName] = cleanVal;
                        if (node.computeSize) {
                            node.size = node.computeSize();
                        }
                        if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    });
                    w.property = paramName;
                    w.last_y = 11 + idx * 23;
                    w.y = 11 + idx * 23;
                    setupSingleLineTextWidget(node, w, paramName, paramName);
                });

                if (node.computeSize) {
                    node.size = node.computeSize();
                } else {
                    node.size = [195, 11 + reqParams.length * 23 + 70];
                }

                if (node.setDirtyCanvas && node.graph) {
                    node.setDirtyCanvas(true, true);
                }
            }

            const tagWidget = node.widgets ? node.widgets.find(w => w.property === "tag_type") : null;
            if (tagWidget) {
                const origCb = tagWidget.callback;
                tagWidget.callback = function(val) {
                    if (origCb) origCb.call(this, val);
                    node.properties.tag_type = val;
                    updateTagInputs();
                };
                tagWidget.onClick = function(w, n, event) {
                    openTagGridPicker(n, w, event);
                };
            }

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (local_pos && local_pos[1] < 0) { // Click inside Title Bar area
                    const modeInfo = getTitleModeInfo(this);
                    if (modeInfo) {
                        const btnText = modeInfo.currentShort;
                        const font = "bold 10px monospace";
                        let textW = 50;
                        if (canvas && canvas.ctx) {
                            canvas.ctx.font = font;
                            textW = canvas.ctx.measureText(btnText).width;
                        }
                        const btnW = Math.max(55, textW + 14);
                        const btnX = this.size[0] - btnW - 8;

                        if (local_pos[0] >= btnX - 4 && local_pos[0] <= btnX + btnW + 6) {
                            openTagGridPicker(this, null, e);
                            return true;
                        }
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            node.onDblClick = function(e, pos) {
                openTagGridPicker(this, null, e);
                return true;
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                const modeInfo = getTitleModeInfo(this);
                if (modeInfo) {
                    const btnText = modeInfo.currentShort;
                    ctx.save();
                    ctx.font = "bold 10px monospace";
                    const textW = ctx.measureText(btnText).width;
                    const btnW = Math.max(55, textW + 14);
                    const btnH = 20;
                    const btnX = this.size[0] - btnW - 8;
                    const btnY = -25;

                    window.PyxisUICanvasKit.drawHeaderBadge(ctx, { x: btnX, y: btnY, w: btnW, h: btnH }, btnText, {
                        bg: window.PyxisUITokens.COLORS.headerPillBg,
                        border: window.PyxisUITokens.COLORS.controlBorder,
                        textColor: window.PyxisUITokens.COLORS.controlText,
                        font: window.PyxisUITokens.FONTS.headerPill
                    });
                    ctx.restore();
                }

                if (this.inputs && this.widgets) {
                    this.inputs.forEach((inp, idx) => {
                        inp.label = " ";
                        const w = this.widgets.find(widget => widget.property === inp.name);
                        if (w && w.last_y !== undefined) {
                            inp.pos = [10, w.last_y + 9];
                        } else {
                            inp.pos = [10, 11 + idx * 23 + 9];
                        }
                    });
                }

                const tagKey = resolveTagDefKey(this.properties.tag_type);
                let previewStr = "\\" + tagKey;
                
                const tagDef = TAG_DEFINITIONS[tagKey] || { params: ["Value"] };
                const params = tagDef.params || ["Value"];
                
                const vals = params.map(p => {
                    const raw = getParamValueForPreview(this, p);
                    return formatPreviewVal(tagKey, raw);
                }).filter(v => v !== "");
                
                if (["pos", "move", "org", "fad", "fade", "clip", "iclip", "t"].includes(tagKey) || tagKey.endsWith("R")) {
                    previewStr += "(" + vals.join(",") + ")";
                } else if (tagKey.endsWith("~")) {
                    previewStr = "\\" + tagKey;
                } else if (vals.length > 0) {
                    previewStr += vals.join("");
                }

                ctx.save();
                ctx.font = "italic 11px sans-serif";
                ctx.fillStyle = "#94a3b8";
                ctx.textAlign = "left";
                
                let desc = (window.PyxisI18n && window.PyxisI18n.getTagDesc) ? window.PyxisI18n.getTagDesc(tagKey) : tagDef.desc;
                if (!desc) desc = tagDef.desc || "parámetro";
                ctx.fillText(desc, 12, this.size[1] - 44);

                ctx.font = "bold 13px monospace";
                ctx.fillStyle = "#a7f3d0";
                
                let dispText = previewStr;
                const maxW = this.size[0] - 24;
                if (ctx.measureText(previewStr).width > maxW) {
                    let truncated = previewStr;
                    while (truncated.length > 0 && ctx.measureText(truncated + "...").width > maxW) {
                        truncated = truncated.slice(0, -1);
                    }
                    dispText = truncated + "...";
                }
                
                ctx.fillText(dispText, 12, this.size[1] - 28);
                ctx.restore();
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                migrateTagProperties(this.properties);
                if (oldConfigure) oldConfigure.call(this, info);
                migrateTagProperties(this.properties);
                updateTagInputs();
            };

            updateTagInputs();
        }


        function setupInlineSlotWidgetsNode(node) {
            if (!node) return;
            node.widgets_up = true;

            let widget_offset = 0;
            if (node.widgets) {
                for (let i = 0; i < node.widgets.length; i++) {
                    const w = node.widgets[i];
                    if (w && w.type === "combo") {
                        w.last_y = 6 + i * 30;
                        widget_offset++;
                    }
                }
            }

            if (node.inputs) {
                node.inputs.forEach((inp, idx) => {
                    inp.label = " ";
                    inp.pos = [0, 19 + (idx + widget_offset) * 30];
                });
            }

            if (node.widgets) {
                let text_idx = 0;
                node.widgets.forEach((w) => {
                    if (!w) return;
                    if (w.type === "combo") return;
                    
                    const slot_idx = text_idx + widget_offset;
                    w.last_y = 6 + slot_idx * 30;
                    text_idx++;

                    if (w.type === "text" && w.property) {
                        setupSingleLineTextWidget(node, w, w.name, w.property);
                    }
                });
            }

            node.computeSize = function() {
                let num_in = this.inputs ? this.inputs.length : 0;
                let num_wid = this.widgets ? this.widgets.length : 0;
                let rows = Math.max(num_in + widget_offset, num_wid, 1);

                let title_text = this.title || "";
                let base_w = Math.max(150, title_text.length * 8.5 + 40);

                if (this.properties) {
                    for (const p in this.properties) {
                        const val = String(this.properties[p] || "");
                        if (val.length > 0) {
                            const tw = (typeof getExactTextWidth === "function") ? getExactTextWidth(val, "bold 11px Consolas, monospace") : (val.length * 8.5);
                            base_w = Math.max(base_w, Math.ceil(tw + 60));
                        }
                    }
                }
                if (this.widgets) {
                    for (let i = 0; i < this.widgets.length; i++) {
                        const w = this.widgets[i];
                        if (w && w.value !== undefined && w.value !== null) {
                            const val = String(w.value || "");
                            if (val.length > 0) {
                                const tw = (typeof getExactTextWidth === "function") ? getExactTextWidth(val, "bold 11px Consolas, monospace") : (val.length * 8.5);
                                base_w = Math.max(base_w, Math.ceil(tw + 60));
                            }
                        }
                    }
                }

                let base_h = 12 + rows * 30;
                return [base_w, base_h];
            };

            if (node.computeSize) {
                node.size = node.computeSize();
            }
        }


        function setupConditionerNode(node) {
            if (!node.properties) node.properties = {};
            if (node.properties.condition === undefined) node.properties.condition = "True";
            if (node.properties.if_true === undefined) node.properties.if_true = "";
            if (node.properties.if_false === undefined) node.properties.if_false = "";
            delete node.properties.total;
            delete node.properties.condicion;
            delete node.properties.si_verdadero;
            delete node.properties.si_falso;
            node.widgets_up = true;

            const _canvasKit = window.PyxisUICanvasKit;
            const _lifecycle = window.PyxisUINodeLifecycle;

            node.computeSize = function() {
                let base_w = 195;
                let text_req_w = 0;
                const props = this.properties || node.properties || {};
                for (const p in props) {
                    const val = String(props[p] || "");
                    if (val.length > 0) {
                        const tw = _canvasKit.getExactTextWidth(val, "bold 11px Consolas, monospace");
                        if (tw > text_req_w) text_req_w = tw;
                    }
                }
                const right_space = _canvasKit.getNodeRightReserve(this);
                const boxW = Math.max(65, Math.ceil(text_req_w + 28));
                return [Math.max(base_w, 22 + boxW + right_space), 11 + 3 * 23 + 22];
            };

            function updateCondicionadorInputs() {
                const reqInputs = ["Condition", "If True", "If False"];

                const currentInputNames = (node.inputs || []).map(inp => inp.name);
                const matches = currentInputNames.length === reqInputs.length &&
                                reqInputs.every((p, idx) => currentInputNames[idx] === p);

                if (!matches) {
                    const oldLinks = {};
                    if (node.inputs) {
                        node.inputs.forEach((inp) => {
                            if (inp.link !== null && inp.link !== undefined) {
                                oldLinks[inp.name] = inp.link;
                            }
                        });
                    }

                    if (!node.inputs) node.inputs = [];

                    while (node.inputs.length > reqInputs.length) {
                        node.removeInput(node.inputs.length - 1);
                    }

                    while (node.inputs.length < reqInputs.length) {
                        const idx = node.inputs.length;
                        node.addInput(reqInputs[idx], "data");
                    }

                    reqInputs.forEach((paramName, idx) => {
                        const inputSlot = node.inputs[idx];
                        inputSlot.name = paramName;
                        inputSlot.type = "data";
                        inputSlot.label = " ";
                        inputSlot.pos = [10, 20 + idx * 23];

                        if (inputSlot.link === null || inputSlot.link === undefined) {
                            if (oldLinks[paramName] !== undefined && node.graph && node.graph.links) {
                                const linkId = oldLinks[paramName];
                                if (node.graph.links[linkId]) {
                                    inputSlot.link = linkId;
                                }
                            }
                        }
                    });
                } else {
                    node.inputs.forEach((inp, idx) => {
                        inp.label = " ";
                        inp.pos = [10, 20 + idx * 23];
                    });
                }

                if (!node.outputs || node.outputs.length === 0) {
                    node.addOutput("String", "data");
                }
                while (node.outputs && node.outputs.length > 1) {
                    node.removeOutput(node.outputs.length - 1);
                }

                node.widgets = [];

                reqInputs.forEach((paramName, idx) => {
                    let propKey = "condition";
                    if (paramName === "If True") propKey = "if_true";
                    else if (paramName === "If False") propKey = "if_false";

                    if (node.properties[propKey] === undefined) {
                        if (propKey === "condition") node.properties[propKey] = "True";
                        else node.properties[propKey] = "";
                    }

                    const curVal = String(node.properties[propKey] !== undefined ? node.properties[propKey] : "");
                    const w = node.addWidget("text", paramName, curVal, function(val) {
                        const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                        node.properties[propKey] = cleanVal;
                        node.properties[paramName] = cleanVal;
                        _lifecycle.commitNodeState(node, { saveDelay: false });
                    });
                    w.property = propKey;
                    w.last_y = 11 + idx * 23;
                    w.y = 11 + idx * 23;
                    setupSingleLineTextWidget(node, w, paramName, propKey);
                });

                if (node.computeSize) {
                    node.size = node.computeSize();
                } else {
                    node.size = [195, 11 + reqInputs.length * 23 + 26];
                }
                if (node.setDirtyCanvas && node.graph) node.setDirtyCanvas(true, true);
            }

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                if (this.inputs && this.widgets) {
                    this.inputs.forEach((inp, idx) => {
                        inp.label = " ";
                        inp.pos = [10, 11 + idx * 23 + 9];
                    });
                }
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                updateCondicionadorInputs();
            };

            updateCondicionadorInputs();
        }


        function setupPolarToCartesianNode(node) {
            if (!node.properties) node.properties = {};
            if (node.properties.x === undefined) node.properties.x = "0";
            if (node.properties.y === undefined) node.properties.y = "0";
            if (node.properties.angle === undefined) node.properties.angle = "0";
            if (node.properties.radius === undefined) node.properties.radius = "100";

            const _canvasKit = window.PyxisUICanvasKit;
            const _lifecycle = window.PyxisUINodeLifecycle;

            node.widgets_up = true;

            const reqInputs = [
                { name: "Origin X", type: "data", label: " " },
                { name: "Origin Y", type: "data", label: " " },
                { name: "Angle (°)", type: "data", label: " " },
                { name: "Radius", type: "data", label: " " }
            ];

            const reqOutputs = [
                { name: "\\pos Tag", type: "data" },
                { name: "X", type: "data" },
                { name: "Y", type: "data" },
                { name: "dX", type: "data" },
                { name: "dY", type: "data" }
            ];

            function updatePolaresInputs() {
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

                if (!node.outputs) node.outputs = [];
                reqOutputs.forEach((req, idx) => {
                    if (idx >= node.outputs.length) {
                        node.addOutput(req.name, req.type);
                    }
                    const out = node.outputs[idx];
                    out.name = req.name;
                    out.type = req.type;
                });

                node.widgets = [];

                const propsConfig = [
                    { name: "Origin X", prop: "x", aliases: ["x", "Origin X"], default: "0", y: 11, dotY: 20 },
                    { name: "Origin Y", prop: "y", aliases: ["y", "Origin Y"], default: "0", y: 34, dotY: 43 },
                    { name: "Angle (°)", prop: "angle", aliases: ["angle", "Angle (°)", "Angle", "ang"], default: "0", y: 57, dotY: 66 },
                    { name: "Radius", prop: "radius", aliases: ["radius", "Radius", "rad", "r"], default: "100", y: 80, dotY: 89 }
                ];

                propsConfig.forEach((item, idx) => {
                    let foundVal = undefined;
                    for (const a of item.aliases) {
                        if (node.properties[a] !== undefined && node.properties[a] !== null) {
                            foundVal = node.properties[a];
                            break;
                        }
                    }
                    const curVal = String(foundVal !== undefined ? foundVal : item.default);
                    node.properties[item.prop] = curVal;
                    item.aliases.forEach(a => { node.properties[a] = curVal; });

                    const w = node.addWidget("text", item.name, curVal, function(val) {
                        const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                        node.properties[item.prop] = cleanVal;
                        item.aliases.forEach(a => { node.properties[a] = cleanVal; });
                        _lifecycle.commitNodeState(node, { saveDelay: 50 });
                    });
                    w.property = item.prop;
                    w.last_y = item.y;
                    w.y = item.y;
                    setupSingleLineTextWidget(node, w, item.name, item.prop);

                    if (node.inputs[idx]) {
                        node.inputs[idx].label = " ";
                        node.inputs[idx].pos = [10, item.dotY];
                    }
                });

                if (node.computeSize) {
                    node.size = node.computeSize();
                }
                if (node.setDirtyCanvas && node.graph) node.setDirtyCanvas(true, true);
            }

            node.computeSize = function() {
                let base_w = 205;
                let text_req_w = 0;
                if (node.properties) {
                    ["x", "y", "angle", "radius"].forEach(k => {
                        const val = String(node.properties[k] || "");
                        if (val.length > 0) {
                            const tw = _canvasKit.getExactTextWidth(val, "bold 11px Consolas, monospace");
                            if (tw > text_req_w) text_req_w = tw;
                        }
                    });
                }
                const right_space = _canvasKit.getNodeRightReserve(this);
                const boxW = Math.max(65, Math.ceil(text_req_w + 28));
                return [Math.max(base_w, 22 + boxW + right_space), 126];
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                if (this.widgets && this.widgets.length >= 4) {
                    this.widgets[0].y = 11; this.widgets[0].last_y = 11;
                    this.widgets[1].y = 34; this.widgets[1].last_y = 34;
                    this.widgets[2].y = 57; this.widgets[2].last_y = 57;
                    this.widgets[3].y = 80; this.widgets[3].last_y = 80;
                }

                if (this.inputs && this.inputs.length >= 4) {
                    this.inputs[0].label = " "; this.inputs[0].pos = [10, 20];
                    this.inputs[1].label = " "; this.inputs[1].pos = [10, 43];
                    this.inputs[2].label = " "; this.inputs[2].pos = [10, 66];
                    this.inputs[3].label = " "; this.inputs[3].pos = [10, 89];
                }
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                updatePolaresInputs();
            };

            updatePolaresInputs();
        }


        function setupImgToPixelsNode(node) {
            if (!node.properties) node.properties = {};
            if (node.properties.image_path === undefined) node.properties.image_path = "";
            if (!node.properties.particle_shape) node.properties.particle_shape = "";
            if (!node.properties.frame) node.properties.frame = "1";
            if (!node.properties.step) node.properties.step = "2";
            if (!node.properties.alpha_threshold) node.properties.alpha_threshold = "128";
            if (!node.properties.scale) node.properties.scale = "1.0";
            if (!node.properties.anchor) node.properties.anchor = "Center";
            if (!node.properties.order) node.properties.order = "79";
            if (!node.properties.view_mode) node.properties.view_mode = "Overlay";

            if (node.widgets) {
                node.widgets.forEach(w => {
                    if (w.property && node.properties[w.property] !== undefined) {
                        w.value = node.properties[w.property];
                    }
                });
            }

            node.widgets_up = true;
            setupDynamicInlineNode(node);

            const scheduleSampling = (nObj, targetFrame) => {
                if (!window.PyxisApiClient || !window.PyxisApiClient.hasMethod('sample_pixels_api')) return;
                const imgPath = String(nObj.properties ? (nObj.properties.image_path || "") : "").trim();
                if (!imgPath) return;
                
                const curF = targetFrame !== undefined ? targetFrame : ((nObj._pendingFrame !== undefined && nObj._pendingFrame !== null) ? nObj._pendingFrame : (nObj._currentFrame || 1));
                nObj._currentFrame = curF;
                if (nObj.setDirtyCanvas) nObj.setDirtyCanvas(true, true);

                if (nObj._isTracing) {
                    nObj._pendingFrame = curF;
                    nObj._pendingResample = true;
                    return;
                }

                nObj._isTracing = true;
                nObj._pendingFrame = null;
                nObj._pendingResample = false;
                nObj._sampledPathKey = imgPath;
                const propsCopy = Object.assign({}, nObj.properties, { preview_frame: curF });

                window.PyxisApiClient.assets.samplePixels(propsCopy).then(res => {
                    nObj._isTracing = false;
                    nObj._lastSampledFrame = curF;
                    if (res) {
                        if (res.pixels_points) nObj._lastSampledPoints = res.pixels_points;
                        if (res.total_pixels !== undefined) nObj._totalPixels = res.total_pixels;
                        if (res.img_width) nObj._imgWidth = res.img_width;
                        if (res.img_height) nObj._imgHeight = res.img_height;
                        if (res.preview_step) nObj._previewStep = res.preview_step;
                        if (res.total_frames) {
                            const prevTot = nObj._totalFrames;
                            nObj._totalFrames = res.total_frames;
                            if (nObj.properties) nObj.properties._total_frames = res.total_frames;
                            if (prevTot !== res.total_frames && window.__pyxis_schedule_save) {
                                window.__pyxis_schedule_save(50);
                            }
                        }
                        if (res.frame_index) {
                            const prevCur = nObj._currentFrame;
                            nObj._currentFrame = res.frame_index;
                            if (nObj.properties) nObj.properties._current_frame = res.frame_index;
                            if (prevCur !== res.frame_index && window.__pyxis_schedule_save) {
                                window.__pyxis_schedule_save(50);
                            }
                        }
                        if (nObj.computeSize) {
                            const sz = nObj.computeSize();
                            if (nObj.size) {
                                nObj.size[0] = Math.max(nObj.size[0], sz[0]);
                                nObj.size[1] = Math.max(nObj.size[1], sz[1]);
                            }
                        }
                    }
                    if (res && res.preview_image_path) {
                        loadPreviewImage(nObj, res.preview_image_path);
                    } else if (nObj.setDirtyCanvas) {
                        nObj.setDirtyCanvas(true, true);
                    }

                    if (nObj._pendingResample || (nObj._pendingFrame !== null && nObj._pendingFrame !== nObj._currentFrame)) {
                        const nextF = nObj._pendingFrame !== null ? nObj._pendingFrame : nObj._currentFrame;
                        nObj._pendingFrame = null;
                        nObj._pendingResample = false;
                        scheduleSampling(nObj, nextF);
                    }
                }).catch(() => {
                    nObj._isTracing = false;
                    if (nObj.setDirtyCanvas) nObj.setDirtyCanvas(true, true);
                    if (nObj._pendingResample || (nObj._pendingFrame !== null && nObj._pendingFrame !== nObj._currentFrame)) {
                        const nextF = nObj._pendingFrame !== null ? nObj._pendingFrame : nObj._currentFrame;
                        nObj._pendingFrame = null;
                        nObj._pendingResample = false;
                        scheduleSampling(nObj, nextF);
                    }
                });
            };

            const oldPropertyChanged = node.onPropertyChanged;
            node.onPropertyChanged = function(property, value, prev_value) {
                if (oldPropertyChanged) oldPropertyChanged.call(this, property, value, prev_value);
                if (property === "_total_frames" || property === "_current_frame") return;
                if (property === "image_path" && value !== prev_value) {
                    this._currentFrame = 1;
                    this._totalFrames = 1;
                    if (this.properties) {
                        this.properties._current_frame = 1;
                        this.properties._total_frames = 1;
                    }
                    if (typeof resetImgPreviewTransform === "function") {
                        resetImgPreviewTransform(this, false);
                    }
                }
                this._pendingFrame = undefined;
                scheduleSampling(this);
            };

            const PIXEL_LAYOUT_OPTS = { mode: "segmented", thirdSegId: "view_particles" };

            const openImagePickerForPixels = (selfNode) => {
                const updateImagePath = (filePath) => {
                    if (!filePath) return;
                    const prev = selfNode.properties["image_path"];
                    selfNode.properties["image_path"] = filePath;
                    if (selfNode.widgets) {
                        selfNode.widgets.forEach(w => {
                            if (w.property === "image_path" || (w.name && (w.name.includes("Shape") || w.name.includes("Ruta") || w.name.includes("image_path")))) {
                                w.value = filePath;
                            }
                        });
                    }
                    selfNode._currentFrame = 1;
                    selfNode._totalFrames = 1;
                    if (selfNode.properties) {
                        selfNode.properties._current_frame = 1;
                        selfNode.properties._total_frames = 1;
                    }
                    if (typeof resetImgPreviewTransform === "function") {
                        resetImgPreviewTransform(selfNode, false);
                    }
                    if (typeof selfNode.onPropertyChanged === "function") {
                        selfNode.onPropertyChanged("image_path", filePath, prev);
                    } else {
                        scheduleSampling(selfNode);
                    }
                    if (selfNode.computeSize) selfNode.size = selfNode.computeSize();
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                    if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                };

                if (window.PyxisApiClient && window.PyxisApiClient.hasMethod('select_image_dialog')) {
                    window.PyxisApiClient.assets.selectImageDialog().then(filePath => {
                        updateImagePath(filePath);
                    });
                    return true;
                }
                const fileInput = document.createElement("input");
                fileInput.type = "file";
                fileInput.id = "pyxis-file-input-shape";
                fileInput.name = "pyxis-file-input-shape";
                fileInput.accept = "image/png, image/jpeg, image/webp, image/gif, image/*";
                fileInput.onchange = (evt) => {
                    if (evt.target.files && evt.target.files[0]) {
                        const fileObj = evt.target.files[0];
                        const filePath = fileObj.path || fileObj.name;
                        updateImagePath(filePath);
                    }
                };
                fileInput.click();
                return true;
            };

            const oldMouseMove = node.onMouseMove;
            node.onMouseMove = function(e, local_pos, canvas) {
                if (local_pos) {
                    const [lx, ly] = getSafeLocalPos(this, local_pos, e, canvas);
                    const layout = getUnifiedPreviewCardLayout(this, PIXEL_LAYOUT_OPTS);
                    const target = hitTestUnifiedPreviewCard(layout, lx, ly, PIXEL_LAYOUT_OPTS);
                    if (this._hoverTarget !== target) {
                        this._hoverTarget = target;
                        this._tooltipReady = false;
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                    }
                    scheduleImgPreviewTooltip(this, e);
                    updateImgPreviewCursor(this, canvas, target);
                }
                if (oldMouseMove) return oldMouseMove.call(this, e, local_pos, canvas);
            };

            const oldMouseLeave = node.onMouseLeave;
            node.onMouseLeave = function(e, canvas) {
                clearImgPreviewTooltipDelay(this);
                if (this._hoverTarget || this._pressedTarget) {
                    this._hoverTarget = null;
                    this._pressedTarget = null;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
                updateImgPreviewCursor(this, canvas, null);
                if (oldMouseLeave) return oldMouseLeave.call(this, e, canvas);
            };

            const oldMouseUp = node.onMouseUp;
            node.onMouseUp = function(e, local_pos, canvas) {
                if (this._pressedTarget) {
                    this._pressedTarget = null;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
                if (oldMouseUp) return oldMouseUp.call(this, e, local_pos, canvas);
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (local_pos) {
                    const [lx, ly] = getSafeLocalPos(this, local_pos, e, canvas);
                    const layout = getUnifiedPreviewCardLayout(this, PIXEL_LAYOUT_OPTS);
                    const target = hitTestUnifiedPreviewCard(layout, lx, ly, PIXEL_LAYOUT_OPTS);
                    clearImgPreviewTooltipDelay(this);

                    if (target) {
                        this._pressedTarget = target;
                        bindImgPreviewReleaseCleanup(this);
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                    }

                    if (target === "open_btn") {
                        openImagePickerForPixels(this);
                        return true;
                    }

                    if (target === "reset_zoom_btn") {
                        if (typeof resetImgPreviewTransform === "function") {
                            resetImgPreviewTransform(this, true);
                        }
                        return true;
                    }

                    if (target === "prev_frame") {
                        const curF = this._currentFrame || 1;
                        const totF = this._totalFrames || 1;
                        if (totF > 1) {
                            const newFrame = curF > 1 ? (curF - 1) : totF;
                            scheduleSampling(this, newFrame);
                        }
                        return true;
                    }

                    if (target === "next_frame") {
                        const curF = this._currentFrame || 1;
                        const totF = this._totalFrames || 1;
                        if (totF > 1) {
                            const newFrame = curF < totF ? (curF + 1) : 1;
                            scheduleSampling(this, newFrame);
                        }
                        return true;
                    }

                    if (target === "scrub_track") {
                        const selfNode = this;
                        const updateFrameFromEvent = (eMove) => {
                            const canvasObj = canvas || LGraphCanvas.active_canvas || window.canvas || window.graphcanvas;
                            if (!canvasObj || !canvasObj.canvas) return;
                            const rect = canvasObj.canvas.getBoundingClientRect();
                            const scale = (canvasObj.ds && canvasObj.ds.scale) ? canvasObj.ds.scale : 1.0;
                            const tx = (canvasObj.ds && canvasObj.ds.offset) ? canvasObj.ds.offset[0] : 0;
                            const graphX = (eMove.clientX - rect.left) / scale - tx;
                            const nodeLocalX = graphX - selfNode.pos[0];

                            const ratio = Math.max(0, Math.min(1, (nodeLocalX - layout.trackX) / Math.max(1, layout.trackW)));
                            const newFrame = Math.round(1 + ratio * ((selfNode._totalFrames || 1) - 1));
                            if (newFrame !== selfNode._currentFrame) {
                                scheduleSampling(selfNode, newFrame);
                            }
                        };

                        updateFrameFromEvent(e);

                        const onWindowMove = (eMove) => { updateFrameFromEvent(eMove); };
                        const onWindowUp = () => {
                            if (selfNode._pressedTarget) {
                                selfNode._pressedTarget = null;
                                if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, false);
                            }
                            window.removeEventListener("pointermove", onWindowMove);
                            window.removeEventListener("pointerup", onWindowUp);
                            window.removeEventListener("mousemove", onWindowMove);
                            window.removeEventListener("mouseup", onWindowUp);
                        };

                        window.addEventListener("pointermove", onWindowMove);
                        window.addEventListener("pointerup", onWindowUp);
                        window.addEventListener("mousemove", onWindowMove);
                        window.addEventListener("mouseup", onWindowUp);

                        return true;
                    }

                    if (target === "view_overlay" || target === "view_image" || target === "view_particles") {
                        const modeMap = {
                            "view_overlay": "Overlay",
                            "view_image": "Image",
                            "view_particles": "Particles"
                        };
                        const nextMode = modeMap[target] || "Overlay";
                        if (!this.properties) this.properties = {};
                        if (this.properties.view_mode !== nextMode) {
                            this.properties.view_mode = nextMode;
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                            window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "view_mode-select-pixels", saveDelay: false });
                        }
                        return true;
                    }

                    if (target === "refresh_btn") {
                        const imgPath = String(this.properties ? (this.properties.image_path || "") : "").trim();
                        if (!imgPath) {
                            this._missingImgFlash = Date.now();
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                            if (typeof showPyxisToast === "function") {
                                const isEs = window.PyxisI18n && PyxisI18n.currentLang === "es";
                                showPyxisToast(isEs ? "Por favor selecciona una imagen primero" : "Please select an image first", "warning");
                            }
                            return true;
                        }
                        if (this._isTracing) return true;
                        this._pendingFrame = undefined;
                        scheduleSampling(this);
                        return true;
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                if (this.properties) {
                    if (this.properties._total_frames && !this._totalFrames) {
                        this._totalFrames = Number(this.properties._total_frames) || 1;
                    }
                    if (this.properties._current_frame && !this._currentFrame) {
                        this._currentFrame = Number(this.properties._current_frame) || 1;
                    }
                }
                const sz = this.computeSize ? this.computeSize() : [410, 296];
                if (info && info.size && Array.isArray(info.size)) {
                    this._customSize = [info.size[0], info.size[1]];
                    this.size = [Math.max(info.size[0], sz[0]), Math.max(info.size[1], sz[1])];
                } else {
                    this.size[0] = Math.max(this.size[0] || 0, sz[0]);
                    this.size[1] = Math.max(this.size[1] || 0, sz[1]);
                }
                scheduleSampling(this);
            };

            const oldResize = node.onResize;
            node.onResize = function(size) {
                if (oldResize) oldResize.call(this, size);
                if (size && size[0] > 0 && size[1] > 0) {
                    this._customSize = [size[0], size[1]];
                }
            };

            node.onDblClick = function(e, local_pos, canvas) {
                if (!local_pos) return false;
                const [lx, ly] = getSafeLocalPos(this, local_pos, e, canvas);
                const layout = getUnifiedPreviewCardLayout(this, PIXEL_LAYOUT_OPTS);
                const target = hitTestUnifiedPreviewCard(layout, lx, ly, PIXEL_LAYOUT_OPTS);

                if (target === "card") {
                    return openImagePickerForPixels(this);
                }
                return false;
            };

            node.computeSize = function() {
                let max_in_text_w = 0;
                if (this.properties) {
                    for (const k in this.properties) {
                        if (k === "anchor" || k === "order" || k === "view_mode" || k.startsWith("_")) continue;
                        let val = String(this.properties[k] || "");
                        if (k === "image_path") val = "...image.png";
                        if (val.length > 0) {
                            const tw = Math.min(85, getExactTextWidth(val, "bold 11px monospace"));
                            if (tw > max_in_text_w) max_in_text_w = tw;
                        }
                    }
                }

                let max_out_w = 0;
                (this.outputs || []).forEach(out => {
                    if (out.name) {
                        const ow = getExactTextWidth(out.name, "10px sans-serif");
                        if (ow > max_out_w) max_out_w = ow;
                    }
                });

                const num_in = this.inputs ? this.inputs.length : 8;
                const left_box_w = Math.max(70, max_in_text_w + 16);
                const left_col_end = 22 + left_box_w;
                const card_w = 184;
                const right_col_w = max_out_w > 0 ? (max_out_w + 38) : 20;
                const side_margin = 20;

                const titleW = getExactTextWidth(String(this.title || "IMG to pixels"), "bold 12px sans-serif");
                const req_w = Math.max(410, left_col_end + side_margin + card_w + side_margin + right_col_w, 25 + titleW + 40);
                const extraTopH = (this._totalFrames && this._totalFrames > 1) ? 28 : 0;
                const req_h = Math.max(296 + extraTopH, 11 + num_in * 23 + 28);

                return [req_w, req_h];
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) {
                    this._activeImgTip = null;
                    return;
                }
                ensureImgPreviewTooltipOverlay();

                const isTracing = Boolean(this._isTracing);
                if (isTracing || (this._missingImgFlash && Date.now() - this._missingImgFlash < 800)) {
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }

                const layout = getUnifiedPreviewCardLayout(this, PIXEL_LAYOUT_OPTS);
                const { cardX, cardY, cardW, cardH, cardCenterX, cardCenterY } = layout;
                let viewMode = (this.properties && this.properties.view_mode) ? this.properties.view_mode : "Overlay";
                if (viewMode === "Superposición") viewMode = "Overlay";
                if (viewMode === "Imagen") viewMode = "Image";
                if (viewMode === "Partículas") viewMode = "Particles";

                const tFn = (k, fallback) => (window.PyxisI18n && PyxisI18n.t) ? PyxisI18n.t(k, fallback) : fallback;

                drawUnifiedPreviewTopScrubber(ctx, this, layout);
                drawUnifiedPreviewBottomBar(ctx, this, layout, {
                    activeMode: viewMode,
                    segments: [
                        { id: "view_overlay", mode: "Overlay", label: tFn("img_shape.view_overlay", "Overlay"), shortLabel: tFn("img_shape.view_overlay_short", "Mix") },
                        { id: "view_image", mode: "Image", label: tFn("img_shape.view_image", "Image"), shortLabel: tFn("img_shape.view_image_short", "Img") },
                        { id: "view_particles", mode: "Particles", label: tFn("img_pixels.view_particles", "Pixels"), shortLabel: tFn("img_pixels.view_particles_short", "Pts") }
                    ]
                });

                const isCardHover = this._hoverTarget === "card";
                let cardStroke = "rgba(139, 92, 246, 0.7)";
                if (this._missingImgFlash && Date.now() - this._missingImgFlash < 800) {
                    const elapsed = Date.now() - this._missingImgFlash;
                    const pulse = 0.5 + 0.5 * Math.sin((elapsed / 800) * Math.PI * 4);
                    cardStroke = `rgba(251, 191, 36, ${0.4 + 0.6 * pulse})`;
                } else if (isCardHover) {
                    cardStroke = "rgba(52, 211, 153, 0.85)";
                } else if (isTracing) {
                    cardStroke = "rgba(251, 191, 36, 0.9)";
                }

                ctx.save();
                ctx.fillStyle = "rgba(18, 22, 31, 0.95)";
                ctx.strokeStyle = cardStroke;
                ctx.lineWidth = (isCardHover || (this._missingImgFlash && Date.now() - this._missingImgFlash < 800)) ? 2.0 : 1.6;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX, cardY, cardW, cardH, 10);
                ctx.fill();
                ctx.stroke();

                const imagePath = String(this.properties ? (this.properties.image_path || "") : "").trim();
                if (imagePath && !this._isTracing && this._sampledPathKey !== imagePath) {
                    this._sampledPathKey = imagePath;
                    scheduleSampling(this);
                }
                if (imagePath && (this._imgPathKey !== imagePath || (!this._imgObj && !this._imgLoadedPath))) {
                    this._imgPathKey = imagePath;
                    this._imgLoadedPath = null;
                    const img = new Image();
                    img.onload = () => {
                        if (!this._imgLoadedPath) {
                            this._imgObj = img;
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                        }
                    };
                    if (window.PyxisApiClient && window.PyxisApiClient.hasMethod('get_image_file_data_url')) {
                        window.PyxisApiClient.assets.getImageFileDataUrl(imagePath).then(uri => {
                            if (uri && !this._imgLoadedPath) img.src = uri;
                        }).catch(() => {});
                    } else {
                        if (!this._imgLoadedPath) {
                            img.src = imagePath.startsWith("http") ? imagePath : ("file:///" + imagePath.replace(/\\/g, "/"));
                        }
                    }
                } else if (!imagePath) {
                    this._imgObj = null;
                    this._imgLoadedPath = null;
                    this._sampledPathKey = null;
                }

                const cardZoom = (typeof this._cardZoom === "number" && !isNaN(this._cardZoom) && this._cardZoom > 0) ? this._cardZoom : 1.0;
                const cardPanX = (typeof this._cardPanX === "number" && !isNaN(this._cardPanX)) ? this._cardPanX : 0;
                const cardPanY = (typeof this._cardPanY === "number" && !isNaN(this._cardPanY)) ? this._cardPanY : 0;

                const iw = (this._imgObj && (this._imgObj.naturalWidth || this._imgObj.width)) || this._imgWidth || 200;
                const ih = (this._imgObj && (this._imgObj.naturalHeight || this._imgObj.height)) || this._imgHeight || 200;
                const fitScale = Math.min((cardW - 8) / iw, (cardH - 8) / ih);
                const drawW = iw * fitScale;
                const drawH = ih * fitScale;
                const drawX = cardX + (cardW - drawW) / 2;
                const drawY = cardY + (cardH - drawH) / 2;

                if (this._imgObj && (viewMode === "Overlay" || viewMode === "Image" || viewMode === "Superposición" || viewMode === "Imagen")) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX + 2, cardY + 2, cardW - 4, cardH - 4, 8);
                    ctx.clip();

                    ctx.translate(cardCenterX + cardPanX, cardCenterY + cardPanY);
                    ctx.scale(cardZoom, cardZoom);
                    ctx.translate(-cardCenterX, -cardCenterY);

                    ctx.drawImage(this._imgObj, drawX, drawY, drawW, drawH);
                    ctx.restore();
                }

                const pts = this._lastSampledPoints || [];
                if ((viewMode === "Overlay" || viewMode === "Particles" || viewMode === "Superposición") && pts.length > 0) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX + 2, cardY + 2, cardW - 4, cardH - 4, 8);
                    ctx.clip();

                    ctx.translate(cardCenterX + cardPanX, cardCenterY + cardPanY);
                    ctx.scale(cardZoom, cardZoom);
                    ctx.translate(-cardCenterX, -cardCenterY);

                    const actualStep = this._previewStep || Number(this.properties ? (this.properties.step || 2) : 2);
                    const pSize = Math.max(1.0 / cardZoom, actualStep * fitScale + 0.05);

                    const maxGridX = Math.floor((iw - 1) / actualStep) * actualStep;
                    const maxGridY = Math.floor((ih - 1) / actualStep) * actualStep;
                    const totalGridW = maxGridX + actualStep;
                    const totalGridH = maxGridY + actualStep;
                    const offX = (iw - totalGridW) / 2.0;
                    const offY = (ih - totalGridH) / 2.0;

                    // Offscreen pre-rendered buffer check
                    const bufferKey = `${pts.length}_${drawW.toFixed(1)}_${drawH.toFixed(1)}_${actualStep}_${iw}_${ih}`;
                    if (!this._particlesBuffer || this._particlesBufferKey !== bufferKey) {
                        const offCanvas = document.createElement("canvas");
                        offCanvas.width = Math.max(1, Math.round(drawW));
                        offCanvas.height = Math.max(1, Math.round(drawH));
                        const offCtx = offCanvas.getContext("2d");
                        if (offCtx) {
                            const bStepScale = fitScale;
                            const bPSize = Math.max(1.0, actualStep * bStepScale + 0.05);
                            for (let i = 0; i < pts.length; i++) {
                                const pt = pts[i];
                                const px = (pt[0] + offX) * bStepScale;
                                const py = (pt[1] + offY) * bStepScale;
                                const r = pt[2], g = pt[3], b = pt[4], a = (pt[5] !== undefined ? pt[5] / 255.0 : 1.0);
                                offCtx.fillStyle = `rgba(${r},${g},${b},${a})`;
                                offCtx.fillRect(px, py, bPSize, bPSize);
                            }
                            this._particlesBuffer = offCanvas;
                            this._particlesBufferKey = bufferKey;
                        }
                    }

                    if (this._particlesBuffer) {
                        ctx.drawImage(this._particlesBuffer, drawX, drawY);
                    } else {
                        for (let i = 0; i < pts.length; i++) {
                            const pt = pts[i];
                            const px = drawX + (pt[0] + offX) * fitScale;
                            const py = drawY + (pt[1] + offY) * fitScale;
                            const r = pt[2], g = pt[3], b = pt[4], a = (pt[5] !== undefined ? pt[5] / 255.0 : 1.0);
                            ctx.fillStyle = `rgba(${r},${g},${b},${a})`;
                            ctx.fillRect(px, py, pSize, pSize);
                        }
                    }
                    ctx.restore();
                }

                if (isTracing) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX + 2, cardY + 2, cardW - 4, cardH - 4, 8);
                    ctx.fillStyle = "rgba(18, 22, 31, 0.65)";
                    ctx.fill();

                    const ringAngle = (Date.now() / 120) % (Math.PI * 2);
                    ctx.strokeStyle = "#34d399";
                    ctx.lineWidth = 2.5;
                    ctx.beginPath();
                    ctx.arc(cardCenterX, cardCenterY - 6, 16, ringAngle, ringAngle + 1.25 * Math.PI);
                    ctx.stroke();

                    ctx.fillStyle = "#fbbf24";
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    const curF = this._currentFrame || 1;
                    const totF = this._totalFrames || 1;
                    const isEs = window.PyxisI18n && PyxisI18n.currentLang === "es";
                    const statusText = totF > 1 ? ("Frame " + curF + "/" + totF + "...") : (isEs ? "Muestreando..." : "Sampling...");
                    ctx.fillText(statusText, cardCenterX, cardCenterY + 18);
                    ctx.restore();
                } else if (!this._imgObj && viewMode !== "Particles" && pts.length === 0) {
                    ctx.save();
                    ctx.fillStyle = isCardHover ? "#34d399" : "rgba(167, 243, 208, 0.75)";
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillText("IMG -> PIXELS", cardCenterX, cardCenterY - 10);
                    ctx.fillStyle = isCardHover ? "#e0e7ff" : "rgba(148, 163, 184, 0.85)";
                    ctx.font = "10px sans-serif";
                    const isEs = window.PyxisI18n && PyxisI18n.currentLang === "es";
                    ctx.fillText(isCardHover ? (isEs ? "Doble clic para elegir" : "Double-click to choose") : (isEs ? "Muestreador Partículas" : "Particle Sampler"), cardCenterX, cardCenterY + 10);
                    ctx.restore();
                }
                drawUnifiedPreviewResetZoomBtn(ctx, this, layout);
                updateImgPreviewHoverTooltip(this, layout, PIXEL_LAYOUT_OPTS);
                ctx.restore();
            };

            const initSz = node.computeSize();
            if (!node.size || node.size[0] <= 0 || node.size[1] <= 0) {
                node.size = [initSz[0], initSz[1]];
            } else {
                node.size[0] = Math.max(node.size[0], initSz[0]);
                node.size[1] = Math.max(node.size[1], initSz[1]);
            }
        }


        function openGlitterInlineEditor(node, rowIndex, colType) {
            const _editorKit = window.PyxisUIEditorKit;
            const _lifecycle = window.PyxisUINodeLifecycle;

            const canvas = LGraphCanvas.active_canvas;
            if (!canvas || !canvas.canvas) return;

            const curVal = String(
                colType === "start_time" ? (node.properties.start_time !== undefined ? node.properties.start_time : "0") :
                colType === "end_time" ? (node.properties.end_time !== undefined ? node.properties.end_time : "fx.dur") :
                colType === "density" ? (node.properties.density !== undefined ? node.properties.density : "1.0") :
                colType === "tag" ? (node.properties.tags[rowIndex] || "\\fscx") :
                colType === "min" ? (node.properties.mins[rowIndex] || "150") :
                (node.properties.maxs[rowIndex] || "250")
            );

            const placeholder =
                colType === "start_time" ? "0" :
                colType === "end_time" ? "fx.dur" :
                colType === "density" ? "1.0" :
                colType === "tag" ? "\\fscx" : (colType === "min" ? "150" : "250");

            const textColor =
                (colType === "start_time" || colType === "end_time" || colType === "density" || colType === "tag") ? "#a7f3d0" :
                (colType === "min" ? "#38bdf8" : "#f472b6");

            const applyCellVal = (valStr) => {
                if (colType === "start_time") {
                    node.properties.start_time = valStr;
                } else if (colType === "end_time") {
                    node.properties.end_time = valStr;
                } else if (colType === "density") {
                    node.properties.density = valStr;
                } else if (colType === "tag") {
                    node.properties.tags[rowIndex] = valStr;
                    node.properties["tag_" + rowIndex] = valStr;
                } else if (colType === "min") {
                    node.properties.mins[rowIndex] = valStr;
                    node.properties["min_" + rowIndex] = valStr;
                } else if (colType === "max") {
                    node.properties.maxs[rowIndex] = valStr;
                    node.properties["max_" + rowIndex] = valStr;
                }
            };

            const applyMinWidth = () => {
                if (typeof node.computeSize === "function") {
                    const minSz = node.computeSize();
                    if (minSz && Array.isArray(minSz)) {
                        node.size = [Math.max(node.size ? node.size[0] : 252, minSz[0]), minSz[1]];
                    }
                }
            };

            node._editing_cell = { row: rowIndex, col: colType };
            if (canvas.draw) canvas.draw(true, true);

            const boxCoords = node.getBoxCoords(rowIndex, colType);
            _editorKit.openSingleLineOverlay({
                canvas,
                node,
                id: "pyxis-inline-text-editor",
                name: "pyxis-glitter-text-editor",
                x: boxCoords.x,
                y: boxCoords.y,
                w: boxCoords.w,
                h: boxCoords.h,
                strokePx: 0,
                value: curVal,
                placeholder,
                bg: "#12161f",
                color: textColor,
                border: "#8b5cf6",
                boxShadow: "0 0 10px rgba(139, 92, 246, 0.6)",
                overflow: "hidden",
                textIndent: "0px",
                textAlign: "left",
                fontFamily: "Consolas, monospace",
                fontWeight: "bold",
                fontSize: 11,
                fontSizeMin: 9,
                padding: (sc) => "0 " + Math.max(2, Math.round(6 * sc)) + "px 0 " + Math.max(4, Math.round(8 * sc)) + "px",
                lineHeight: (nsr) => (nsr.height - 3 * nsr.scale) + "px",
                mountGuardMs: 30,
                autoDirty: false,
                onInput(val, _inputEl, helpers) {
                    const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                    applyCellVal(cleanVal);
                    applyMinWidth();
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                    const nextCoords = node.getBoxCoords(rowIndex, colType);
                    if (nextCoords && helpers && typeof helpers.applyBox === "function") {
                        helpers.applyBox(nextCoords.x, nextCoords.y, nextCoords.w, nextCoords.h);
                    }
                },
                onCommit(finalVal) {
                    delete node._editing_cell;
                    applyCellVal(String(finalVal || "").replace(/[\r\n]+/g, " "));
                    applyMinWidth();
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                    _lifecycle.commitNodeState(node, { resize: false, dirty: false, undoTag: "glitter-edit-" + colType, saveDelay: 50 });
                },
                onCancel() {
                    delete node._editing_cell;
                    applyCellVal(curVal);
                    applyMinWidth();
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                }
            });
        }

        function setupGlitterNode(node) {
            if (!node.properties) node.properties = {};
            const legacyModeMap = {
                "destellos": "flashes",
                "pulsos": "pulses",
                "oleaje": "waves",
                "ruido": "noise",
                "destello": "flashes",
                "pulso": "pulses",
                "onda": "waves"
            };
            let currentMode = String(node.properties.mode || "flashes").toLowerCase().trim();
            if (legacyModeMap[currentMode]) {
                currentMode = legacyModeMap[currentMode];
            }
            node.properties.mode = currentMode;
            if (node.properties.modo_oscilacion !== undefined) delete node.properties.modo_oscilacion;
            if (node.properties.modo !== undefined) delete node.properties.modo;
            if (node.properties.start_time === undefined) node.properties.start_time = "0";
            if (node.properties.end_time === undefined) node.properties.end_time = "fx.dur";
            if (node.properties.density === undefined) node.properties.density = "1.0";
            if (node.properties.seed === undefined) node.properties.seed = "0";

            if (!Array.isArray(node.properties.tags) || node.properties.tags.length === 0) {
                node.properties.tags = ["\\fscx"];
                node.properties.mins = ["150"];
                node.properties.maxs = ["250"];
            }
            if (!Array.isArray(node.properties.mins)) node.properties.mins = ["150"];
            if (!Array.isArray(node.properties.maxs)) node.properties.maxs = ["250"];

            node.getRowBoxWidths = function() {
                const numRows = (this.properties.tags && Array.isArray(this.properties.tags)) ? this.properties.tags.length : 1;
                let maxTagW = 60;
                let maxMinW = 46;
                let maxMaxW = 46;

                for (let i = 0; i < numRows; i++) {
                    const tagText = String((this.properties.tags && this.properties.tags[i] !== undefined) ? this.properties.tags[i] : "\\fscx");
                    const minText = String((this.properties.mins && this.properties.mins[i] !== undefined) ? this.properties.mins[i] : "150");
                    const maxText = String((this.properties.maxs && this.properties.maxs[i] !== undefined) ? this.properties.maxs[i] : "250");

                    const tw1 = getExactTextWidth(tagText.trim() || "\\fscx", "bold 11px Consolas, monospace");
                    const tw2 = getExactTextWidth(minText.trim() || "150", "bold 11px Consolas, monospace");
                    const tw3 = getExactTextWidth(maxText.trim() || "250", "bold 11px Consolas, monospace");

                    const w1 = Math.max(60, Math.ceil(tw1 + 24));
                    const w2 = Math.max(46, Math.ceil(tw2 + 24));
                    const w3 = Math.max(46, Math.ceil(tw3 + 24));

                    if (w1 > maxTagW) maxTagW = w1;
                    if (w2 > maxMinW) maxMinW = w2;
                    if (w3 > maxMaxW) maxMaxW = w3;
                }

                const stVal = String(this.properties.start_time !== undefined ? this.properties.start_time : "0");
                const etVal = String(this.properties.end_time !== undefined ? this.properties.end_time : "fx.dur");
                const densVal = String(this.properties.density !== undefined ? this.properties.density : "1.0");

                const stW = Math.max(80, Math.ceil(getExactTextWidth(stVal.trim() || "0", "bold 11px Consolas, monospace") + 24));
                const etW = Math.max(80, Math.ceil(getExactTextWidth(etVal.trim() || "fx.dur", "bold 11px Consolas, monospace") + 24));
                const densW = Math.max(60, Math.ceil(getExactTextWidth(densVal.trim() || "1.0", "bold 11px Consolas, monospace") + 24));

                const combinedTagRowW = maxTagW + 6 + maxMinW + 6 + maxMaxW;
                const upperW = Math.max(stW, etW, densW);

                return { tagW: maxTagW, minW: maxMinW, maxW: maxMaxW, startW: upperW, endW: upperW, densW: upperW, combinedTagRowW: combinedTagRowW };
            };

            node.getBoxCoords = function(rowIndex, colType) {
                const widths = this.getRowBoxWidths ? this.getRowBoxWidths() : { tagW: 60, minW: 46, maxW: 46, startW: 80, endW: 80, densW: 80, combinedTagRowW: 178 };
                const h = 18;

                if (colType === "start_time") {
                    return { x: 24, y: 32, w: widths.startW, h: h };
                }
                if (colType === "end_time") {
                    return { x: 24, y: 55, w: widths.endW, h: h };
                }
                if (colType === "density") {
                    return { x: 24, y: 78, w: widths.densW, h: h };
                }

                const tagStartY = 101;
                const rowH = 23;
                const y = tagStartY + rowIndex * rowH;

                const box1X = 24;
                const box1W = widths.tagW;
                const box2X = box1X + box1W + 6;
                const box2W = widths.minW;
                const box3X = box2X + box2W + 6;
                const box3W = widths.maxW;

                if (colType === "tag") return { x: box1X, y: y, w: box1W, h: h };
                if (colType === "min") return { x: box2X, y: y, w: box2W, h: h };
                return { x: box3X, y: y, w: box3W, h: h };
            };

            node.syncSlotsWithRows = function() {
                const numRows = (this.properties.tags && Array.isArray(this.properties.tags)) ? this.properties.tags.length : 1;

                for (let i = 0; i < numRows; i++) {
                    this.properties["tag_" + i] = this.properties.tags[i] || "\\fscx";
                    this.properties["min_" + i] = this.properties.mins[i] || "150";
                    this.properties["max_" + i] = this.properties.maxs[i] || "250";
                }

                const totalInputs = 3 + numRows;
                while (this.inputs && this.inputs.length < totalInputs) {
                    this.addInput(" ", "data");
                }
                while (this.inputs && this.inputs.length > totalInputs) {
                    this.removeInput(this.inputs.length - 1);
                }
                if (this.inputs && this.inputs[0]) {
                    this.inputs[0].name = "Start";
                    this.inputs[0].label = " ";
                }
                if (this.inputs && this.inputs[1]) {
                    this.inputs[1].name = "End";
                    this.inputs[1].label = " ";
                }
                if (this.inputs && this.inputs[2]) {
                    this.inputs[2].name = "Density";
                    this.inputs[2].label = " ";
                }
                for (let i = 0; i < numRows; i++) {
                    if (this.inputs && this.inputs[3 + i]) {
                        this.inputs[3 + i].name = "In " + (i + 1);
                        this.inputs[3 + i].label = " ";
                    }
                }

                const listLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("List") : "List";
                if (!this.outputs || this.outputs.length === 0) {
                    this.addOutput(listLabel, "data");
                } else {
                    this.outputs[0].name = listLabel;
                    this.outputs[0].label = listLabel;
                }
                while (this.outputs.length < numRows + 1) {
                    const idx = this.outputs.length;
                    this.addOutput("TAG " + idx, "data");
                }
                while (this.outputs.length > numRows + 1) {
                    this.removeOutput(this.outputs.length - 1);
                }

                const nodeW = this.size ? this.size[0] : 260;
                const tagStartY = 101;
                const rowH = 23;

                if (this.outputs && this.outputs[0]) {
                    this.outputs[0].pos = [nodeW - 10, 13];
                }
                if (this.inputs && this.inputs[0]) {
                    this.inputs[0].pos = [10, 32 + 9];
                }
                if (this.inputs && this.inputs[1]) {
                    this.inputs[1].pos = [10, 55 + 9];
                }
                if (this.inputs && this.inputs[2]) {
                    this.inputs[2].pos = [10, 78 + 9];
                }
                for (let i = 0; i < numRows; i++) {
                    const centerY = tagStartY + i * rowH + 9;
                    if (this.inputs && this.inputs[3 + i]) {
                        this.inputs[3 + i].pos = [10, centerY];
                    }
                    if (this.outputs && this.outputs[i + 1]) {
                        this.outputs[i + 1].pos = [nodeW - 10, centerY];
                    }
                }

                if (this.computeSize) {
                    const sz = this.computeSize();
                    this.size = [Math.max(this.size ? this.size[0] : 260, sz[0]), sz[1]];
                }
                if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
            };

            node.syncSlotsWithRows();

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                this.syncSlotsWithRows();
            };

            const oldDrawForeground = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDrawForeground) oldDrawForeground.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                const nodeW = this.size ? this.size[0] : 260;
                const numRows = (this.properties.tags && Array.isArray(this.properties.tags)) ? this.properties.tags.length : 1;
                const tagStartY = 101;
                const rowH = 23;

                if (this.outputs && this.outputs[0]) {
                    this.outputs[0].pos = [nodeW - 10, 13];
                }
                if (this.inputs && this.inputs[0]) {
                    this.inputs[0].pos = [10, 32 + 9];
                    this.inputs[0].name = "Start";
                    this.inputs[0].label = " ";
                }
                if (this.inputs && this.inputs[1]) {
                    this.inputs[1].pos = [10, 55 + 9];
                    this.inputs[1].name = "End";
                    this.inputs[1].label = " ";
                }
                if (this.inputs && this.inputs[2]) {
                    this.inputs[2].pos = [10, 78 + 9];
                    this.inputs[2].name = "Density";
                    this.inputs[2].label = " ";
                }
                for (let i = 0; i < numRows; i++) {
                    const centerY = tagStartY + i * rowH + 9;
                    if (this.inputs && this.inputs[3 + i]) {
                        this.inputs[3 + i].pos = [10, centerY];
                        this.inputs[3 + i].name = "In " + (i + 1);
                        this.inputs[3 + i].label = " ";
                    }
                    if (this.outputs && this.outputs[i + 1]) {
                        this.outputs[i + 1].pos = [nodeW - 10, centerY];
                    }
                }

                ctx.save();

                const rawMode = this.properties.mode || "flashes";
                const modeText = (window.PyxisI18n && window.PyxisI18n.translateMode) ? window.PyxisI18n.translateMode(rawMode) : rawMode;
                ctx.font = "bold 10px monospace";
                const modeTextW = ctx.measureText(modeText).width;
                const modeBtnW = Math.max(55, modeTextW + 14);
                const modeBtnH = 20;
                const modeBtnX = nodeW - modeBtnW - 8;
                const modeBtnY = -25;

                window.PyxisUICanvasKit.drawHeaderBadge(ctx, { x: modeBtnX, y: modeBtnY, w: modeBtnW, h: modeBtnH }, modeText, {
                    bg: "rgba(18, 22, 31, 0.85)",
                    border: "#8b5cf6",
                    textColor: "#a7f3d0",
                    font: "bold 10px monospace",
                    lineWidth: 1.2,
                    radius: 10,
                    textBaseline: "middle",
                    baselineY: modeBtnY + 10
                });

                const cx = Math.floor(nodeW / 2);
                const btnAddX = cx - 24;
                const btnAddY = 5;
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = "#8b5cf6";
                ctx.lineWidth = 1.4;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, btnAddX, btnAddY, 20, 18, 5);
                ctx.fill();
                ctx.stroke();

                ctx.strokeStyle = "#a7f3d0";
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.moveTo(btnAddX + 5, btnAddY + 9);
                ctx.lineTo(btnAddX + 15, btnAddY + 9);
                ctx.moveTo(btnAddX + 10, btnAddY + 4);
                ctx.lineTo(btnAddX + 10, btnAddY + 14);
                ctx.stroke();

                const btnRemX = cx + 4;
                const btnRemY = 5;
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = numRows > 1 ? "#8b5cf6" : "#334155";
                ctx.lineWidth = 1.4;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, btnRemX, btnRemY, 20, 18, 5);
                ctx.fill();
                ctx.stroke();

                ctx.strokeStyle = numRows > 1 ? "#f472b6" : "#64748b";
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.moveTo(btnRemX + 5, btnRemY + 9);
                ctx.lineTo(btnRemX + 15, btnRemY + 9);
                ctx.stroke();

                const stCoords = this.getBoxCoords(0, "start_time");
                const stVal = String(this.properties.start_time !== undefined ? this.properties.start_time : "0");
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = (this._editing_cell && this._editing_cell.col === "start_time") ? "#8b5cf6" : "#475569";
                ctx.lineWidth = 1.5;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, stCoords.x, stCoords.y, stCoords.w, stCoords.h, 5);
                ctx.fill();
                ctx.stroke();

                const isEditingSt = this._editing_cell && this._editing_cell.col === "start_time";
                if (!isEditingSt) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, stCoords.x + 2, stCoords.y + 2, stCoords.w - 4, stCoords.h - 4, 3);
                    ctx.clip();

                    ctx.font = "bold 11px Consolas, monospace";
                    ctx.fillStyle = stVal.trim() ? "#a7f3d0" : "#64748b";
                    ctx.textAlign = "left";
                    ctx.textBaseline = "middle";
                    ctx.fillText(stVal.trim() || "0", stCoords.x + 8, stCoords.y + 9);
                    ctx.restore();
                }

                const etCoords = this.getBoxCoords(0, "end_time");
                const etVal = String(this.properties.end_time !== undefined ? this.properties.end_time : "fx.dur");
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = (this._editing_cell && this._editing_cell.col === "end_time") ? "#8b5cf6" : "#475569";
                ctx.lineWidth = 1.5;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, etCoords.x, etCoords.y, etCoords.w, etCoords.h, 5);
                ctx.fill();
                ctx.stroke();

                const isEditingEt = this._editing_cell && this._editing_cell.col === "end_time";
                if (!isEditingEt) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, etCoords.x + 2, etCoords.y + 2, etCoords.w - 4, etCoords.h - 4, 3);
                    ctx.clip();

                    ctx.font = "bold 11px Consolas, monospace";
                    ctx.fillStyle = etVal.trim() ? "#a7f3d0" : "#64748b";
                    ctx.textAlign = "left";
                    ctx.textBaseline = "middle";
                    ctx.fillText(etVal.trim() || "fx.dur", etCoords.x + 8, etCoords.y + 9);
                    ctx.restore();
                }

                const densCoords = this.getBoxCoords(0, "density");
                const densVal = String(this.properties.density !== undefined ? this.properties.density : "1.0");
                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = (this._editing_cell && this._editing_cell.col === "density") ? "#8b5cf6" : "#475569";
                ctx.lineWidth = 1.5;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, densCoords.x, densCoords.y, densCoords.w, densCoords.h, 5);
                ctx.fill();
                ctx.stroke();

                const isEditingDens = this._editing_cell && this._editing_cell.col === "density";
                if (!isEditingDens) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, densCoords.x + 2, densCoords.y + 2, densCoords.w - 4, densCoords.h - 4, 3);
                    ctx.clip();

                    ctx.font = "bold 11px Consolas, monospace";
                    ctx.fillStyle = densVal.trim() ? "#a7f3d0" : "#64748b";
                    ctx.textAlign = "left";
                    ctx.textBaseline = "middle";
                    ctx.fillText(densVal.trim() || "1.0", densCoords.x + 8, densCoords.y + 9);
                    ctx.restore();
                }

                const widths = this.getRowBoxWidths ? this.getRowBoxWidths() : { tagW: 60, minW: 46, maxW: 46, startW: 80, endW: 80, densW: 80, combinedTagRowW: 178 };
                const box1X = 24;
                const box1W = widths.tagW;
                const box2X = box1X + box1W + 6;
                const box2W = widths.minW;
                const box3X = box2X + box2W + 6;
                const box3W = widths.maxW;

                for (let i = 0; i < numRows; i++) {
                    const rowY = tagStartY + i * rowH;
                    const tagVal = String(this.properties.tags[i] !== undefined ? this.properties.tags[i] : "\\fscx");
                    const minVal = String(this.properties.mins[i] !== undefined ? this.properties.mins[i] : "150");
                    const maxVal = String(this.properties.maxs[i] !== undefined ? this.properties.maxs[i] : "250");

                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = "#8b5cf6";
                    ctx.lineWidth = 1.5;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, box1X, rowY, box1W, 18, 5);
                    ctx.fill();
                    ctx.stroke();

                    const isEditingTag = this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "tag";
                    if (!isEditingTag) {
                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, box1X + 2, rowY + 2, box1W - 4, 14, 3);
                        ctx.clip();

                        ctx.font = "bold 11px Consolas, monospace";
                        ctx.fillStyle = tagVal.trim() ? "#a7f3d0" : "#64748b";
                        ctx.textAlign = "left";
                        ctx.textBaseline = "middle";
                        ctx.fillText(tagVal.trim() || "\\fscx", box1X + 8, rowY + 9);
                        ctx.restore();
                    }

                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = (this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "min") ? "#8b5cf6" : "#475569";
                    ctx.lineWidth = 1.5;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, box2X, rowY, box2W, 18, 5);
                    ctx.fill();
                    ctx.stroke();

                    const isEditingMin = this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "min";
                    if (!isEditingMin) {
                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, box2X + 2, rowY + 2, box2W - 4, 14, 3);
                        ctx.clip();

                        ctx.font = "bold 11px Consolas, monospace";
                        ctx.fillStyle = minVal.trim() ? "#38bdf8" : "#64748b";
                        ctx.textAlign = "left";
                        ctx.textBaseline = "middle";
                        ctx.fillText(minVal.trim() || "150", box2X + 8, rowY + 9);
                        ctx.restore();
                    }

                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = (this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "max") ? "#8b5cf6" : "#475569";
                    ctx.lineWidth = 1.5;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, box3X, rowY, box3W, 18, 5);
                    ctx.fill();
                    ctx.stroke();

                    const isEditingMax = this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "max";
                    if (!isEditingMax) {
                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, box3X + 2, rowY + 2, box3W - 4, 14, 3);
                        ctx.clip();

                        ctx.font = "bold 11px Consolas, monospace";
                        ctx.fillStyle = maxVal.trim() ? "#f472b6" : "#64748b";
                        ctx.textAlign = "left";
                        ctx.textBaseline = "middle";
                        ctx.fillText(maxVal.trim() || "250", box3X + 8, rowY + 9);
                        ctx.restore();
                    }
                }

                ctx.restore();
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (local_pos) {
                    const nodeW = this.size ? this.size[0] : 260;
                    const lx = local_pos[0];
                    const ly = local_pos[1];

                    if (ly < 0) {
                        const rawMode = this.properties.mode || "flashes";
                        const modeText = (window.PyxisI18n && window.PyxisI18n.translateMode) ? window.PyxisI18n.translateMode(rawMode) : rawMode;
                        const activeCanvas = canvas || LGraphCanvas.active_canvas;
                        const textW = (activeCanvas && activeCanvas.ctx ? activeCanvas.ctx.measureText(modeText).width : 50);
                        const modeBtnW = Math.max(55, textW + 14);
                        const modeBtnX = nodeW - modeBtnW - 8;
                        const modeBtnY = -25;
                        if (lx >= modeBtnX - 4 && lx <= modeBtnX + modeBtnW + 4 && ly >= modeBtnY - 2 && ly <= modeBtnY + 22) {
                            const modes = ["flashes", "pulses", "waves", "noise"];
                            let curIdx = modes.indexOf(this.properties.mode || "flashes");
                            if (curIdx < 0) curIdx = 0;
                            const nextIdx = (curIdx + 1) % modes.length;
                            this.properties.mode = modes[nextIdx];
                            if (this.properties.modo_oscilacion !== undefined) delete this.properties.modo_oscilacion;
                            if (this.properties.modo !== undefined) delete this.properties.modo;
                            if (this.computeSize) {
                                const sz = this.computeSize();
                                const keepH = (this.size && this.size[1] > 0) ? this.size[1] : sz[1];
                                this.size = [Math.max(this.size ? this.size[0] : 260, sz[0]), keepH];
                            }
                            window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "glitter-mode-cycle", saveDelay: 50 });
                            return true;
                        }
                    }

                    const cx = Math.floor(nodeW / 2);

                    if (lx >= cx - 26 && lx <= cx - 2 && ly >= 3 && ly <= 24) {
                        if (!Array.isArray(this.properties.tags)) this.properties.tags = ["\\fscx"];
                        if (!Array.isArray(this.properties.mins)) this.properties.mins = ["150"];
                        if (!Array.isArray(this.properties.maxs)) this.properties.maxs = ["250"];

                        this.properties.tags.push("\\fscx");
                        this.properties.mins.push("150");
                        this.properties.maxs.push("250");
                        this.syncSlotsWithRows();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "glitter-add-row", saveDelay: false });
                        return true;
                    }
                    if (lx >= cx + 2 && lx <= cx + 26 && ly >= 3 && ly <= 24) {
                        if (Array.isArray(this.properties.tags) && this.properties.tags.length > 1) {
                            this.properties.tags.pop();
                            this.properties.mins.pop();
                            this.properties.maxs.pop();
                            this.syncSlotsWithRows();
                            window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "glitter-rem-row", saveDelay: false });
                            return true;
                        }
                    }

                    const stCoords = this.getBoxCoords(0, "start_time");
                    if (ly >= stCoords.y && ly <= stCoords.y + stCoords.h && lx >= stCoords.x && lx <= stCoords.x + stCoords.w) {
                        openGlitterInlineEditor(this, 0, "start_time");
                        return true;
                    }

                    const etCoords = this.getBoxCoords(0, "end_time");
                    if (ly >= etCoords.y && ly <= etCoords.y + etCoords.h && lx >= etCoords.x && lx <= etCoords.x + etCoords.w) {
                        openGlitterInlineEditor(this, 0, "end_time");
                        return true;
                    }

                    const densCoords = this.getBoxCoords(0, "density");
                    if (ly >= densCoords.y && ly <= densCoords.y + densCoords.h && lx >= densCoords.x && lx <= densCoords.x + densCoords.w) {
                        openGlitterInlineEditor(this, 0, "density");
                        return true;
                    }

                    const numRows = (this.properties.tags && Array.isArray(this.properties.tags)) ? this.properties.tags.length : 1;
                    const tagStartY = 101;
                    const rowH = 23;
                    const widths = this.getRowBoxWidths ? this.getRowBoxWidths() : { tagW: 60, minW: 46, maxW: 46 };
                    const box1X = 24;
                    const box1W = widths.tagW;
                    const box2X = box1X + box1W + 6;
                    const box2W = widths.minW;
                    const box3X = box2X + box2W + 6;
                    const box3W = widths.maxW;

                    for (let i = 0; i < numRows; i++) {
                        const rowY = tagStartY + i * rowH;
                        if (ly >= rowY && ly <= rowY + 18) {
                            if (lx >= box1X && lx <= box1X + box1W) {
                                openGlitterInlineEditor(this, i, "tag");
                                return true;
                            }
                            if (lx >= box2X && lx <= box2X + box2W) {
                                openGlitterInlineEditor(this, i, "min");
                                return true;
                            }
                            if (lx >= box3X && lx <= box3X + box3W) {
                                openGlitterInlineEditor(this, i, "max");
                                return true;
                            }
                        }
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            const oldComputeSize = node.computeSize;
            node.computeSize = function() {
                let max_out_w = 0;
                (this.outputs || []).forEach(out => {
                    if (out.name) {
                        const ow = getExactTextWidth(out.name, "10px sans-serif");
                        if (ow > max_out_w) max_out_w = ow;
                    }
                });

                const numRows = (this.properties.tags && Array.isArray(this.properties.tags)) ? this.properties.tags.length : 1;
                const widths = this.getRowBoxWidths ? this.getRowBoxWidths() : { tagW: 60, minW: 46, maxW: 46, startW: 80, endW: 80, densW: 80, combinedTagRowW: 178 };
                const boxes_end = 24 + widths.combinedTagRowW;
                const upper_end = 24 + widths.startW;
                const right_space = Math.max(45, max_out_w + 22);

                const rawMode = this.properties.mode || "flashes";
                const modeText = (window.PyxisI18n && window.PyxisI18n.translateMode) ? window.PyxisI18n.translateMode(rawMode) : rawMode;
                const modeW = Math.max(55, getExactTextWidth(modeText, "bold 10px monospace") + 16);
                const titleW = getExactTextWidth(String(this.title || "Glitter"), "bold 12px sans-serif");
                const req_w = Math.max(252, boxes_end + right_space, upper_end + right_space, titleW + modeW + 35);
                const req_h = Math.max(145, 101 + numRows * 23 + 24);

                return [req_w, req_h];
            };

            if (node.size && Array.isArray(node.size)) {
                node.size[0] = Math.max(node.size[0], 252);
            }
        }

        const MOVETEXT_ORDERS = ["normal", "invert", "5", "-5", "odd_even", "rand", "pingpong"];

        function _mtT(key, fallback) {
            if (window.PyxisI18n && typeof window.PyxisI18n.t === "function") {
                const v = window.PyxisI18n.t(key);
                if (v && v !== key) return v;
            }
            return fallback;
        }

        function _mtSplitTopLevelCommas(raw) {
            const s = String(raw || "");
            const parts = [];
            let buf = "";
            let depth = 0;
            for (let i = 0; i < s.length; i++) {
                const ch = s[i];
                if (ch === "(" || ch === "[") {
                    depth++;
                    buf += ch;
                } else if (ch === ")" || ch === "]") {
                    if (depth > 0) depth--;
                    buf += ch;
                } else if (ch === "," && depth === 0) {
                    const tok = buf.trim();
                    if (tok) parts.push(tok);
                    buf = "";
                } else {
                    buf += ch;
                }
            }
            const tail = buf.trim();
            if (tail) parts.push(tail);
            return parts;
        }

        function _mtCountStaticSegments(pathData) {
            const s = String(pathData || "").trim();
            if (!s) return 0;
            // Ignore standalone shape presets that cannot be statically counted.
            if (/^shape\.[a-z0-9_]+$/i.test(s)) {
                return 0;
            }
            if (/^m\s+-?\d/i.test(s) || /\b[mlbc]\s+-?\d/i.test(s)) {
                const toks = s.split(/\s+/);
                let cmd = "m";
                let i = 0;
                let pts = 0;
                while (i < toks.length) {
                    const tok = toks[i].toLowerCase();
                    if (tok === "m" || tok === "l" || tok === "b" || tok === "s" || tok === "p" || tok === "c") {
                        cmd = tok;
                        i++;
                        continue;
                    }
                    if (cmd === "m" || cmd === "l") {
                        if (!isNaN(parseFloat(toks[i])) && !isNaN(parseFloat(toks[i + 1]))) {
                            pts++;
                            i += 2;
                        } else i++;
                    } else if (cmd === "b") {
                        if (!isNaN(parseFloat(toks[i + 4])) && !isNaN(parseFloat(toks[i + 5]))) {
                            pts++;
                            i += 6;
                        } else i++;
                    } else i++;
                }
                return Math.max(0, pts - 1);
            }
            if (s.includes(";")) {
                const segs = s.split(";").map(p => p.trim()).filter(Boolean);
                return Math.max(0, segs.length - 1);
            }
            // Count flat comma-separated coordinate/expression pairs (matching backend _split_top_level_commas).
            const exprTokens = _mtSplitTopLevelCommas(s);
            if (exprTokens.length >= 4) {
                return Math.max(0, Math.floor(exprTokens.length / 2) - 1);
            }
            return 0;
        }

        function openMoveTextInlineEditor(node, rowIndex, colType) {
            const _editorKit = window.PyxisUIEditorKit;
            const _lifecycle = window.PyxisUINodeLifecycle;

            const canvas = LGraphCanvas.active_canvas;
            if (!canvas || !canvas.canvas) return;

            const props = node.properties || (node.properties = {});
            const getCellVal = () => {
                if (colType === "text") return String(props.text !== undefined ? props.text : "");
                if (colType === "path_data") return String(props.path_data !== undefined ? props.path_data : "");
                if (colType === "sample_value") return String(props.sample_value !== undefined ? props.sample_value : "0");
                if (colType === "start_time") return String(props.start_time !== undefined ? props.start_time : "0");
                if (colType === "t1_row") return String((props.t1_list && props.t1_list[rowIndex] !== undefined) ? props.t1_list[rowIndex] : "0");
                if (colType === "t2_row") return String((props.t2_list && props.t2_list[rowIndex] !== undefined) ? props.t2_list[rowIndex] : "fx.dur");
                if (colType === "acc_row") return String((props.accel_list && props.accel_list[rowIndex] !== undefined) ? props.accel_list[rowIndex] : "1.0");
                if (colType === "ext_row") return String((props.extra_tags_list && props.extra_tags_list[rowIndex] !== undefined) ? props.extra_tags_list[rowIndex] : "");
                return String(props[colType] !== undefined ? props[colType] : "");
            };
            const curVal = getCellVal();

            const placeholder = (typeof node.getMoveTextPlaceholder === "function")
                ? node.getMoveTextPlaceholder(colType)
                : "";

            const applyCellVal = (valStr) => {
                if (colType === "sample_value" && String(props.path_sample_mode || "step").toLowerCase() === "points") {
                    const digitsOnly = String(valStr || "").replace(/[^\d]/g, "");
                    props.sample_value = digitsOnly === "" ? "0" : digitsOnly;
                } else if (colType === "text") props.text = valStr;
                else if (colType === "path_data") props.path_data = valStr;
                else if (colType === "sample_value") props.sample_value = valStr;
                else if (colType === "start_time") props.start_time = valStr;
                else if (colType === "t1_row") {
                    if (!Array.isArray(props.t1_list)) props.t1_list = ["0"];
                    props.t1_list[rowIndex] = valStr;
                } else if (colType === "t2_row") {
                    if (!Array.isArray(props.t2_list)) props.t2_list = ["fx.dur"];
                    props.t2_list[rowIndex] = valStr;
                } else if (colType === "acc_row") {
                    if (!Array.isArray(props.accel_list)) props.accel_list = ["1.0"];
                    props.accel_list[rowIndex] = valStr;
                } else if (colType === "ext_row") {
                    if (!Array.isArray(props.extra_tags_list)) props.extra_tags_list = [""];
                    props.extra_tags_list[rowIndex] = valStr;
                } else {
                    props[colType] = valStr;
                }
            };

            node._editing_cell = { row: rowIndex, col: colType };
            if (canvas.draw) canvas.draw(true, true);

            const boxCoords = node.getMoveTextBoxCoords(rowIndex, colType);
            if (!boxCoords) {
                delete node._editing_cell;
                return;
            }

            _editorKit.openSingleLineOverlay({
                canvas,
                node,
                id: "pyxis-inline-text-editor",
                name: "pyxis-movetext-text-editor",
                x: boxCoords.x,
                y: boxCoords.y,
                w: boxCoords.w,
                h: boxCoords.h,
                strokePx: 0,
                value: curVal,
                placeholder,
                bg: "#12161f",
                color: "#a7f3d0",
                border: "#8b5cf6",
                boxShadow: "0 0 10px rgba(139, 92, 246, 0.6)",
                overflow: "hidden",
                textIndent: "0px",
                textAlign: "left",
                fontFamily: "Consolas, monospace",
                fontWeight: "bold",
                fontSize: 11,
                fontSizeMin: 9,
                padding: (sc) => "0 " + Math.max(2, Math.round(5 * sc)) + "px 0 " + Math.max(4, Math.round(7 * sc)) + "px",
                lineHeight: (nsr) => (nsr.height - 3 * nsr.scale) + "px",
                mountGuardMs: 30,
                autoDirty: false,
                onInput(val, inputEl, helpers) {
                    const cleanVal = String(val || "").replace(/[\r\n]+/g, " ");
                    if (colType === "sample_value" && String(props.path_sample_mode || "step").toLowerCase() === "points") {
                        const digitsOnly = cleanVal.replace(/[^\d]/g, "");
                        if (inputEl.value !== digitsOnly) inputEl.value = digitsOnly;
                        applyCellVal(digitsOnly);
                    } else {
                        applyCellVal(cleanVal);
                    }
                    if (typeof node.syncMoveTextSlots === "function") {
                        node.syncMoveTextSlots();
                    } else if (typeof node.computeSize === "function") {
                        const minSz = node.computeSize();
                        if (minSz && Array.isArray(minSz)) {
                            node.size = [Math.max(node.size ? node.size[0] : 280, minSz[0]), minSz[1]];
                        }
                    }
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                    const nextCoords = node.getMoveTextBoxCoords(rowIndex, colType);
                    if (nextCoords && helpers && typeof helpers.applyBox === "function") {
                        helpers.applyBox(nextCoords.x, nextCoords.y, nextCoords.w, nextCoords.h);
                    }
                },
                onCommit(finalVal) {
                    delete node._editing_cell;
                    const cleanVal = String(finalVal || "").replace(/[\r\n]+/g, " ");
                    applyCellVal(cleanVal);
                    if (typeof node.syncMoveTextSlots === "function") node.syncMoveTextSlots();
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                    _lifecycle.commitNodeState(node, { resize: false, dirty: false, undoTag: "movetext-edit-" + colType, saveDelay: 50 });
                },
                onCancel() {
                    delete node._editing_cell;
                    applyCellVal(curVal);
                    if (typeof node.syncMoveTextSlots === "function") node.syncMoveTextSlots();
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.setDirtyCanvas) canvas.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                }
            });
        }

        function setupMoveFamilyNode(node, moveConfig) {
            const _canvasKit = window.PyxisUICanvasKit;
            const _lifecycle = window.PyxisUINodeLifecycle;
            const cfg = moveConfig || {};
            const kind = cfg.kind || "return";
            const defaultMode = cfg.defaultMode || (kind === "tags" ? "trajectory" : (kind === "shadtrick" ? "shadtrick" : "advanced"));
            const primaryProp = cfg.primaryProp || (kind === "tags" ? "tags" : "text");
            const primaryLabel = cfg.primaryLabel || (kind === "tags" ? "Tags" : "Text");
            const primaryPlaceholderKey = cfg.primaryPlaceholderKey || (kind === "tags" ? "nodes.movetag.tags_placeholder" : "nodes.movetext.text_placeholder");
            const primaryPlaceholderFallback = cfg.primaryPlaceholderFallback || (kind === "tags" ? "Base tags" : "Text or default");
            const defaultTitle = cfg.defaultTitle || (kind === "tags" ? "Move by Tags" : "Move by Return");
            const footerLabel = cfg.footerText || (kind === "tags" ? "mtg_i, mtg_n" : "mt_i, mt_n");
            const includeMinShad = Boolean(cfg.includeMinShad);

            if (!node.properties) node.properties = {};
            const p = node.properties;
            if (!p.mode || p.mode === "linear" || p.mode === "shadtrick" || p.mode === "waypoints") p.mode = defaultMode;
            p.mode = String(p.mode).toLowerCase().trim();
            if (!p.input_interpret) p.input_interpret = "trajectory";
            if (!p.path_sample_mode) p.path_sample_mode = "step";
            if (!p.order) p.order = "normal";
            if (p[primaryProp] === undefined) p[primaryProp] = "";
            if (p.path_data === undefined) p.path_data = "";
            if (includeMinShad && p.min_shad === undefined) p.min_shad = "0.01";
            if (p.sample_value === undefined) p.sample_value = "0";
            if (p.start_time === undefined) p.start_time = "0";
            if (!Array.isArray(p.t1_list) || p.t1_list.length === 0) p.t1_list = ["0"];
            if (!Array.isArray(p.t2_list) || p.t2_list.length === 0) p.t2_list = ["fx.dur"];
            if (!Array.isArray(p.accel_list) || p.accel_list.length === 0) p.accel_list = ["1.0"];
            if (!Array.isArray(p.extra_tags_list) || p.extra_tags_list.length === 0) p.extra_tags_list = [""];
            if (p.dx === undefined) p.dx = "10.0";
            if (p.dy === undefined) p.dy = "10.0";
            if (p.dur === undefined) p.dur = "50";
            if (p.seed === undefined) p.seed = "0";
            if (p.t1 === undefined) p.t1 = "0";
            if (p.t2 === undefined) p.t2 = "fx.dur";
            if (p.accel === undefined) p.accel = "1.0";
            if (p.extra_tags === undefined) p.extra_tags = "";
            if (p.close_path === undefined) p.close_path = false;

            setupDynamicInlineNode(node);

            const baseMouseDown = node.onMouseDown;
            const baseConfigure = node.onConfigure;

            const getMode = () => String((node.properties && node.properties.mode) || "advanced").toLowerCase().trim();
            const getInterp = () => String((node.properties && node.properties.input_interpret) || "trajectory").toLowerCase().trim();
            const getSampleMode = () => String((node.properties && node.properties.path_sample_mode) || "step").toLowerCase().trim();

            const getTargetRowCount = () => {
                if (getMode() !== "advanced") return 0;
                if (getInterp() === "path") {
                    if (getSampleMode() === "points") {
                        const sv = String(node.properties.sample_value || "0").trim();
                        if (/^\d+$/.test(sv)) {
                            const n = parseInt(sv, 10);
                            return n >= 2 ? (n - 1) : 1;
                        }
                    }
                    return 1;
                }
                const staticSegs = _mtCountStaticSegments(node.properties.path_data);
                return staticSegs >= 1 ? staticSegs : 1;
            };

            const ensureRowArrays = (count) => {
                const props = node.properties;
                if (!Array.isArray(props.t1_list)) props.t1_list = ["0"];
                if (!Array.isArray(props.t2_list)) props.t2_list = ["fx.dur"];
                if (!Array.isArray(props.accel_list)) props.accel_list = ["1.0"];
                if (!Array.isArray(props.extra_tags_list)) props.extra_tags_list = [""];
                while (props.t1_list.length < count) props.t1_list.push("");
                while (props.t2_list.length < count) props.t2_list.push("");
                while (props.accel_list.length < count) props.accel_list.push("1.0");
                while (props.extra_tags_list.length < count) props.extra_tags_list.push("");
                if (props.t1_list.length > count) props.t1_list.length = count;
                if (props.t2_list.length > count) props.t2_list.length = count;
                if (props.accel_list.length > count) props.accel_list.length = count;
                if (props.extra_tags_list.length > count) props.extra_tags_list.length = count;
            };

            const getHeaderButtons = () => {
                const nodeW = node.size ? node.size[0] : 286;
                const modeKey = getMode();
                const modeFallback = modeKey === "advanced" ? "Advanced" : (modeKey === "trajectory" ? "Trajectory" : "Jitter");
                const modeText = _mtT("nodes.modes." + modeKey, modeFallback);
                const modeW = Math.max(62, Math.ceil(_canvasKit.getExactTextWidth(modeText, "bold 10px monospace") + 16));
                const modeRect = { x: nodeW - modeW - 8, y: -25, w: modeW, h: 20, text: modeText };

                let interpRect = null;
                if (modeKey === "advanced") {
                    const isPath = getInterp() === "path";
                    const interpText = isPath ? _mtT("nodes.modes.movetext.path", "Path") : _mtT("nodes.modes.movetext.tray", "Tray.");
                    const interpW = Math.max(46, Math.ceil(_canvasKit.getExactTextWidth(interpText, "bold 10px monospace") + 14));
                    interpRect = { x: modeRect.x - interpW - 6, y: -25, w: interpW, h: 20, text: interpText };
                }
                return { modeRect, interpRect };
            };

            const trSlot = (lbl) => (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot(lbl) : lbl;

            node.getMoveTextPlaceholder = function(key) {
                if (key === primaryProp) return _mtT(primaryPlaceholderKey, primaryPlaceholderFallback);
                if (key === "text") return _mtT("nodes.movetext.text_placeholder", "Text or default");
                if (key === "tags") return _mtT("nodes.movetag.tags_placeholder", "Base tags");
                if (key === "path_data") return _mtT("nodes.movetext.path_placeholder", "List or shape");
                if (key === "min_shad") return _mtT("nodes.moveshadtrick.min_shad_placeholder", "Min Shad");
                if (key === "sample_value") return getSampleMode() === "points" ? _mtT("nodes.modes.movetext.points", "Points") : _mtT("nodes.modes.movetext.step", "Step");
                if (key === "start_time") return _mtT("nodes.movetext.start_placeholder", "Start time");
                if (key === "t1_row") return "T1";
                if (key === "t2_row") return "T2";
                if (key === "acc_row") return "Accel";
                if (key === "ext_row" || key === "extra_tags") return _mtT("nodes.movetext.extra_placeholder", "Extra tags");
                const slotMap = {
                    dx: "Amplitude X (dx)",
                    dy: "Amplitude Y (dy)",
                    dur: "Step Dur (ms)",
                    seed: "Random Seed",
                    t1: "Start Time (t1)",
                    t2: "End Time (t2)",
                    accel: "Acceleration"
                };
                return trSlot(slotMap[key] || key);
            };

            const measureBox = (txt, fallback, minW, extraPad) => {
                const display = String(txt || "").trim() || fallback;
                return Math.max(minW, Math.ceil(_canvasKit.getExactTextWidth(display, "bold 11px Consolas, monospace") + (extraPad || 16)));
            };

            const measureBtn = (txt, minW) => {
                return Math.max(minW, Math.ceil(_canvasKit.getExactTextWidth(String(txt || ""), "bold 11px monospace") + 16));
            };

            node.getMoveTextLayout = function() {
                const mode = getMode();
                const padL = 22;
                const padR = 12;
                const h = 18;
                const rowGap = 23;
                const outReserveW = _canvasKit.getNodeRightReserve(this);
                const layout = { mode, fields: {}, buttons: {}, rows: [], footerY: 0, reqW: 210, reqH: 120 };

                if (mode === "advanced") {
                    const isPath = getInterp() === "path";
                    const nRows = getTargetRowCount();
                    ensureRowArrays(nRows);

                    const textPh = this.getMoveTextPlaceholder(primaryProp);
                    const pathPh = this.getMoveTextPlaceholder("path_data");
                    const startPh = this.getMoveTextPlaceholder("start_time");
                    const extPh = this.getMoveTextPlaceholder("ext_row");
                    const ordText = String(this.properties.order || "normal");

                    let wT1 = 36, wT2 = 46, wAcc = 38, wExt = 68;
                    for (let i = 0; i < nRows; i++) {
                        wT1 = Math.max(wT1, measureBox(this.properties.t1_list[i], this.getMoveTextPlaceholder("t1_row"), 36, 16));
                        wT2 = Math.max(wT2, measureBox(this.properties.t2_list[i], this.getMoveTextPlaceholder("t2_row"), 46, 16));
                        wAcc = Math.max(wAcc, measureBox(this.properties.accel_list[i], this.getMoveTextPlaceholder("acc_row"), 38, 16));
                        wExt = Math.max(wExt, measureBox(this.properties.extra_tags_list[i], extPh, 68, 16));
                    }
                    const rowTotalW = wT1 + 4 + wT2 + 4 + wAcc + 4 + wExt;

                    const textW = measureBox(this.properties[primaryProp], textPh, 65, 16);
                    const pathW = measureBox(this.properties.path_data, pathPh, 65, 16);
                    const minShadW = includeMinShad ? measureBox(this.properties.min_shad, this.getMoveTextPlaceholder("min_shad"), 52, 16) : 0;
                    const startW = measureBox(this.properties.start_time, startPh, 48, 16);
                    const ordBtnW = measureBtn(ordText, 56);

                    const sampleModeLabel = getSampleMode() === "points" ? _mtT("nodes.modes.movetext.points", "Points") : _mtT("nodes.modes.movetext.step", "Step");
                    const sampleBtnW = measureBtn(sampleModeLabel, 48);
                    const samplePh = this.getMoveTextPlaceholder("sample_value");
                    const sampleW = measureBox(this.properties.sample_value, samplePh, 52, 16);

                    const { modeRect, interpRect } = getHeaderButtons();
                    const titleText = String(this.title || defaultTitle);
                    const transTitle = (window.PyxisI18n && window.PyxisI18n.translateNodeTitle) ? window.PyxisI18n.translateNodeTitle(titleText) : titleText;
                    const titleW = Math.max(_canvasKit.getExactTextWidth(titleText, "bold 14px Arial, sans-serif"), _canvasKit.getExactTextWidth(transTitle, "bold 14px Arial, sans-serif"));
                    // 30px left dot/padding + titleW + 10px gap + pills + 8px right margin
                    const minHeaderW = 30 + Math.ceil(titleW) + 10 + (interpRect ? interpRect.w + 6 : 0) + modeRect.w + 8;

                    const topMaxW = Math.max(textW, pathW, minShadW, isPath ? (sampleW + 5 + sampleBtnW) : 0);
                    const nodeW = Math.max(
                        padL + topMaxW + outReserveW,
                        padL + rowTotalW + padR,
                        padL + ordBtnW + padR,
                        padL + startW + padR,
                        minHeaderW
                    );

                    let y = 10;
                    layout.fields[primaryProp] = { x: padL, y, w: textW, h, slotProp: primaryProp, label: primaryLabel };
                    y += rowGap;
                    layout.fields.path_data = { x: padL, y, w: pathW, h, slotProp: "path_data", label: "Path / List" };
                    y += rowGap;
                    if (includeMinShad) {
                        layout.fields.min_shad = { x: padL, y, w: minShadW, h, slotProp: "min_shad", label: "Min Shad" };
                        y += rowGap;
                    }

                    if (isPath) {
                        layout.fields.sample_value = { x: padL, y, w: sampleW, h, slotProp: "sample_value", label: "Step / Points" };
                        layout.buttons.sample_mode = { x: padL + sampleW + 5, y, w: sampleBtnW, h };
                        y += rowGap;
                    }

                    layout.buttons.order = { x: padL, y, w: ordBtnW, h };
                    y += rowGap;

                    layout.fields.start_time = { x: padL, y, w: startW, h, slotProp: "start_time", label: "Start Time" };
                    y += rowGap + 2;

                    for (let i = 0; i < nRows; i++) {
                        let rx = padL;
                        const t1b = { x: rx, y, w: wT1, h }; rx += wT1 + 4;
                        const t2b = { x: rx, y, w: wT2, h }; rx += wT2 + 4;
                        const acb = { x: rx, y, w: wAcc, h }; rx += wAcc + 4;
                        const exb = { x: rx, y, w: wExt, h };
                        layout.rows.push({ index: i, y, t1_row: t1b, t2_row: t2b, acc_row: acb, ext_row: exb });
                        y += rowGap;
                    }

                    const closeLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Close Path:") : "Close Path:";
                    const closeLabelW = Math.ceil(_canvasKit.getExactTextWidth(closeLabel, "bold 11px monospace"));
                    layout.closePath = { x: padL, y: y, w: closeLabelW + 8 + 16, h: 18, label: closeLabel, boxX: padL + closeLabelW + 8, boxSize: 16 };
                    y += rowGap;
                    const finalW = Math.max(nodeW, padL + layout.closePath.w + padR);
                    layout.footerY = y + 2;
                    layout.reqW = finalW;
                    layout.reqH = layout.footerY + 20;
                    return layout;
                }

                if (mode === "trajectory") {
                    const textW = measureBox(this.properties[primaryProp], this.getMoveTextPlaceholder(primaryProp), 65, 16);
                    const pathW = measureBox(this.properties.path_data, this.getMoveTextPlaceholder("path_data"), 65, 16);
                    const minShadW = includeMinShad ? measureBox(this.properties.min_shad, this.getMoveTextPlaceholder("min_shad"), 52, 16) : 0;
                    const sampleModeLabel = getSampleMode() === "points" ? _mtT("nodes.modes.movetext.points", "Points") : _mtT("nodes.modes.movetext.step", "Step");
                    const sampleBtnW = measureBtn(sampleModeLabel, 48);
                    const sampleW = measureBox(this.properties.sample_value, this.getMoveTextPlaceholder("sample_value"), 52, 16);
                    const t1W = measureBox(this.properties.t1, this.getMoveTextPlaceholder("t1"), 54, 16);
                    const t2W = measureBox(this.properties.t2, this.getMoveTextPlaceholder("t2"), 54, 16);
                    const accW = measureBox(this.properties.accel, this.getMoveTextPlaceholder("accel"), 54, 16);

                    const { modeRect } = getHeaderButtons();
                    const titleText = String(this.title || defaultTitle);
                    const transTitle = (window.PyxisI18n && window.PyxisI18n.translateNodeTitle) ? window.PyxisI18n.translateNodeTitle(titleText) : titleText;
                    const titleW = Math.max(_canvasKit.getExactTextWidth(titleText, "bold 14px Arial, sans-serif"), _canvasKit.getExactTextWidth(transTitle, "bold 14px Arial, sans-serif"));
                    const minHeaderW = 30 + Math.ceil(titleW) + 10 + modeRect.w + 8;

                    const contentW = Math.max(textW, pathW, minShadW, sampleW + 5 + sampleBtnW, t1W, t2W, accW);
                    const nodeW = Math.max(padL + contentW + outReserveW, minHeaderW) + 10;
                    let y = 10;
                    layout.fields[primaryProp] = { x: padL, y, w: textW, h, slotProp: primaryProp, label: primaryLabel }; y += rowGap;
                    layout.fields.path_data = { x: padL, y, w: pathW, h, slotProp: "path_data", label: "Path / List" }; y += rowGap;
                    if (includeMinShad) {
                        layout.fields.min_shad = { x: padL, y, w: minShadW, h, slotProp: "min_shad", label: "Min Shad" }; y += rowGap;
                    }
                    layout.fields.sample_value = { x: padL, y, w: sampleW, h, slotProp: "sample_value", label: "Step / Points" };
                    layout.buttons.sample_mode = { x: padL + sampleW + 5, y, w: sampleBtnW, h }; y += rowGap;
                    layout.fields.t1 = { x: padL, y, w: t1W, h, slotProp: "t1", label: "Start Time (t1)" }; y += rowGap;
                    layout.fields.t2 = { x: padL, y, w: t2W, h, slotProp: "t2", label: "End Time (t2)" }; y += rowGap;
                    layout.fields.accel = { x: padL, y, w: accW, h, slotProp: "accel", label: "Acceleration" }; y += rowGap;
                    const closeLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot) ? window.PyxisI18n.translateSlot("Close Path:") : "Close Path:";
                    const closeLabelW = Math.ceil(_canvasKit.getExactTextWidth(closeLabel, "bold 11px monospace"));
                    layout.closePath = { x: padL, y: y, w: closeLabelW + 8 + 16, h: 18, label: closeLabel, boxX: padL + closeLabelW + 8, boxSize: 16 };
                    y += rowGap;
                    layout.footerY = y + 2;
                    layout.reqW = Math.max(nodeW, padL + layout.closePath.w + padR);
                    layout.reqH = layout.footerY + 20;
                    return layout;
                }

                // jitter mode
                const jSpecs = [
                    [primaryProp, primaryLabel, 65],
                    ...(includeMinShad ? [["min_shad", "Min Shad", 54]] : []),
                    ["dx", "Amplitude X (dx)", 54],
                    ["dy", "Amplitude Y (dy)", 54],
                    ["dur", "Step Dur (ms)", 54],
                    ["seed", "Random Seed", 54],
                    ["t1", "Start Time (t1)", 54],
                    ["t2", "End Time (t2)", 54],
                    ["accel", "Acceleration", 54],
                    ["extra_tags", "Extra Tags", 65]
                ];
                let maxW = 65;
                let y = 10;
                for (const [propKey, label, minW] of jSpecs) {
                    const fw = measureBox(this.properties[propKey], this.getMoveTextPlaceholder(propKey), minW, 16);
                    if (fw > maxW) maxW = fw;
                    layout.fields[propKey] = { x: padL, y, w: fw, h, slotProp: propKey, label };
                    y += rowGap;
                }
                const { modeRect } = getHeaderButtons();
                const titleText = String(this.title || defaultTitle);
                const transTitle = (window.PyxisI18n && window.PyxisI18n.translateNodeTitle) ? window.PyxisI18n.translateNodeTitle(titleText) : titleText;
                const titleW = Math.max(getExactTextWidth(titleText, "bold 14px Arial, sans-serif"), getExactTextWidth(transTitle, "bold 14px Arial, sans-serif"));
                const minHeaderW = 30 + Math.ceil(titleW) + 10 + modeRect.w + 8;
                const nodeW = Math.max(padL + maxW + outReserveW, minHeaderW) + 10;
                layout.footerY = y + 2;
                layout.reqW = nodeW;
                layout.reqH = layout.footerY + 20;
                return layout;
            };

            node.getMoveTextBoxCoords = function(rowIndex, colType) {
                const layout = this.getMoveTextLayout();
                if (colType === "t1_row" || colType === "t2_row" || colType === "acc_row" || colType === "ext_row") {
                    const row = layout.rows[rowIndex];
                    return row ? row[colType] : null;
                }
                return layout.fields[colType] || null;
            };

            node.syncMoveTextSlots = function() {
                const layout = this.getMoveTextLayout();
                const graph = this.graph || (window.LGraphCanvas && LGraphCanvas.active_canvas ? LGraphCanvas.active_canvas.graph : null);

                // Snapshot existing links keyed strictly by canonical property name.
                const savedLinksByProp = {};
                if (Array.isArray(this.inputs)) {
                    for (const inp of this.inputs) {
                        if (inp && inp.property && inp.link != null) {
                            savedLinksByProp[inp.property] = inp.link;
                        }
                    }
                }

                const desired = [];
                if (layout.mode === "advanced") {
                    desired.push({ name: primaryLabel, property: primaryProp, pos: [10, layout.fields[primaryProp].y + 9] });
                    desired.push({ name: "Path / List", property: "path_data", pos: [10, layout.fields.path_data.y + 9] });
                    if (layout.fields.min_shad) {
                        desired.push({ name: "Min Shad", property: "min_shad", pos: [10, layout.fields.min_shad.y + 9] });
                    }
                    desired.push({ name: "Start Time", property: "start_time", pos: [10, layout.fields.start_time.y + 9] });
                    if (layout.fields.sample_value) {
                        desired.push({ name: "Step / Points", property: "sample_value", pos: [10, layout.fields.sample_value.y + 9] });
                    }
                    for (const row of layout.rows) {
                        desired.push({ name: "\\t " + (row.index + 1), property: "tags_in_" + row.index, pos: [10, row.y + 9] });
                    }
                } else {
                    for (const propKey of Object.keys(layout.fields)) {
                        const f = layout.fields[propKey];
                        desired.push({ name: f.label, property: propKey, pos: [10, f.y + 9] });
                    }
                }

                this.widgets = [];
                const newInputs = [];
                for (let idx = 0; idx < desired.length; idx++) {
                    const spec = desired[idx];
                    const linkId = savedLinksByProp[spec.property] !== undefined ? savedLinksByProp[spec.property] : null;
                    newInputs.push({
                        name: spec.name,
                        label: " ",
                        type: "data",
                        property: spec.property,
                        link: linkId,
                        pos: spec.pos
                    });
                    if (linkId != null && graph && graph.links && graph.links[linkId]) {
                        graph.links[linkId].target_slot = idx;
                    }
                }
                this.inputs = newInputs;

                if (!this.outputs || this.outputs.length === 0) {
                    this.addOutput("Data", "data");
                } else {
                    this.outputs[0].name = "Data";
                    this.outputs[0].label = "Data";
                }

                const sz = [layout.reqW, layout.reqH];
                this.size = [sz[0], sz[1]];
                if (this.outputs && this.outputs[0]) {
                    this.outputs[0].pos = [this.size[0] - 10, 13];
                }
                if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
            };

            node.computeSize = function() {
                const layout = this.getMoveTextLayout();
                return [layout.reqW, layout.reqH];
            };

            node.onDrawForeground = function(ctx) {
                if (this.flags && this.flags.collapsed) return;
                const layout = this.getMoveTextLayout();
                const nodeW = this.size ? this.size[0] : layout.reqW;

                if (this.outputs && this.outputs[0]) {
                    this.outputs[0].pos = [nodeW - 10, 13];
                }

                ctx.save();

                // Header buttons (canonical Pyxis pill style matching Slicer)
                const { modeRect, interpRect } = getHeaderButtons();
                const drawHeaderPill = (rect, label) => {
                    _canvasKit.drawHeaderBadge(ctx, rect, label, {
                        bg: "rgba(18, 22, 31, 0.85)",
                        border: "#8b5cf6",
                        textColor: "#a7f3d0",
                        font: "bold 10px monospace",
                        lineWidth: 1.2,
                        radius: 10,
                        textBaseline: "middle",
                        baselineY: rect.y + rect.h / 2 + 0.5
                    });
                };
                drawHeaderPill(modeRect, modeRect.text);
                if (interpRect) {
                    drawHeaderPill(interpRect, interpRect.text);
                }

                // Canonical Pyxis body button style (borderRadius=5, #8b5cf6 stroke, #a7f3d0 text)
                const drawBodyBtn = (rect, label) => {
                    if (!rect) return;
                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = "#8b5cf6";
                    ctx.lineWidth = 1.5;
                    _canvasKit.traceRoundedRect(ctx, rect.x, rect.y, rect.w, rect.h, 5);
                    ctx.fill();
                    ctx.stroke();
                    ctx.fillStyle = "#a7f3d0";
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillText(label, rect.x + rect.w / 2, rect.y + rect.h / 2 + 0.5);
                };

                // Canonical Pyxis inline input cell style (matching setupDynamicInlineNode)
                const drawCell = (coords, valStr, placeholderStr, isEditing) => {
                    if (!coords) return;
                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = "#8b5cf6";
                    ctx.lineWidth = 1.5;
                    _canvasKit.traceRoundedRect(ctx, coords.x, coords.y, coords.w, coords.h, 5);
                    ctx.fill();
                    if (!isEditing) {
                        ctx.stroke();
                        ctx.save();
                        _canvasKit.traceRoundedRect(ctx, coords.x + 2, coords.y + 2, coords.w - 4, coords.h - 4, 4);
                        ctx.clip();
                        ctx.font = "bold 11px Consolas, monospace";
                        const hasText = String(valStr || "").trim().length > 0;
                        ctx.fillStyle = hasText ? "#a7f3d0" : "#64748b";
                        ctx.textAlign = "left";
                        ctx.textBaseline = "alphabetic";
                        ctx.fillText(hasText ? String(valStr).trim() : placeholderStr, coords.x + 8, coords.y + 13);
                        ctx.restore();
                    }
                };

                const isEditing = (row, col) => Boolean(this._editing_cell && this._editing_cell.row === row && this._editing_cell.col === col);

                // Standard fields
                for (const key of Object.keys(layout.fields)) {
                    const f = layout.fields[key];
                    const val = this.properties[key] !== undefined ? this.properties[key] : "";
                    const ph = this.getMoveTextPlaceholder(key);
                    drawCell(f, val, ph, isEditing(0, key));
                }

                // Cyclic Step/Points button
                if (layout.buttons.sample_mode) {
                    const label = getSampleMode() === "points" ? _mtT("nodes.modes.movetext.points", "Points") : _mtT("nodes.modes.movetext.step", "Step");
                    drawBodyBtn(layout.buttons.sample_mode, label);
                }

                // Order cyclic button (canonical value only, no redundant "Order:" prefix)
                if (layout.buttons.order) {
                    const ordLabel = String(this.properties.order || "normal");
                    drawBodyBtn(layout.buttons.order, ordLabel);
                }

                // Dynamic \t rows (advanced mode)
                for (const row of layout.rows) {
                    const i = row.index;
                    drawCell(row.t1_row, this.properties.t1_list[i], this.getMoveTextPlaceholder("t1_row"), isEditing(i, "t1_row"));
                    drawCell(row.t2_row, this.properties.t2_list[i], this.getMoveTextPlaceholder("t2_row"), isEditing(i, "t2_row"));
                    drawCell(row.acc_row, this.properties.accel_list[i], this.getMoveTextPlaceholder("acc_row"), isEditing(i, "acc_row"));
                    drawCell(row.ext_row, this.properties.extra_tags_list[i], this.getMoveTextPlaceholder("ext_row"), isEditing(i, "ext_row"));
                }

                // Canonical Pyxis Close Path checkbox (matching Walker / nodes_common.js)
                if (layout.closePath) {
                    const cp = layout.closePath;
                    const curVal = (this.properties && this.properties.close_path !== undefined) ? this.properties.close_path : false;
                    const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                    ctx.font = "bold 11px monospace";
                    ctx.fillStyle = "#94a3b8";
                    ctx.textAlign = "left";
                    ctx.textBaseline = "alphabetic";
                    ctx.fillText(cp.label, cp.x, cp.y + 13);

                    ctx.fillStyle = isChecked ? "#0f766e" : "#12161f";
                    ctx.strokeStyle = isChecked ? "#2dd4bf" : "#475569";
                    ctx.lineWidth = 1.5;
                    _canvasKit.traceRoundedRect(ctx, cp.boxX, cp.y + 1, cp.boxSize, cp.boxSize, 4);
                    ctx.fill();
                    ctx.stroke();

                    if (isChecked) {
                        ctx.fillStyle = "#ffffff";
                        ctx.textAlign = "center";
                        ctx.font = "bold 11px sans-serif";
                        ctx.fillText("✓", cp.boxX + cp.boxSize / 2, cp.y + 13);
                    }
                }

                // Centered italic context footer matching canonical Pyxis footer style
                ctx.font = "italic 11px monospace";
                ctx.fillStyle = "#94a3b8";
                ctx.textAlign = "center";
                ctx.textBaseline = "alphabetic";
                ctx.fillText(footerLabel, nodeW / 2, (this.size ? this.size[1] : layout.reqH) - 6);

                ctx.restore();
            };

            node.onMouseDown = function(e, local_pos, canvas) {
                if (!local_pos) return baseMouseDown ? baseMouseDown.call(this, e, local_pos, canvas) : false;
                const lx = local_pos[0];
                const ly = local_pos[1];

                // Header clicks
                if (ly < 0) {
                    const { modeRect, interpRect } = getHeaderButtons();
                    if (interpRect && lx >= interpRect.x && lx <= interpRect.x + interpRect.w && ly >= interpRect.y && ly <= interpRect.y + interpRect.h) {
                        this.properties.input_interpret = getInterp() === "path" ? "trajectory" : "path";
                        _lifecycle.commitNodeState(this, { reconcile: true, resize: false, dirty: false, undoTag: "movetext-interpret", saveDelay: 50 });
                        return true;
                    }
                    if (lx >= modeRect.x && lx <= modeRect.x + modeRect.w && ly >= modeRect.y && ly <= modeRect.y + modeRect.h) {
                        const modeList = ["advanced", "trajectory", "jitter"];
                        const nextIdx = (modeList.indexOf(getMode()) + 1) % modeList.length;
                        this.properties.mode = modeList[nextIdx];
                        _lifecycle.commitNodeState(this, { reconcile: true, resize: false, dirty: false, undoTag: "movetext-mode", saveDelay: 50 });
                        return true;
                    }
                    return baseMouseDown ? baseMouseDown.call(this, e, local_pos, canvas) : false;
                }

                const layout = this.getMoveTextLayout();

                // Close Path checkbox click (matching Walker)
                if (layout.closePath) {
                    const cp = layout.closePath;
                    if (lx >= cp.x && lx <= cp.x + cp.w + 6 && ly >= cp.y && ly <= cp.y + cp.h) {
                        const curVal = (this.properties && this.properties.close_path !== undefined) ? this.properties.close_path : false;
                        const isChecked = (curVal === true || curVal === "true" || curVal === "1" || curVal === 1);
                        this.properties.close_path = !isChecked;
                        _lifecycle.commitNodeState(this, { resize: false, undoTag: "close_path-change", saveDelay: 50 });
                        return true;
                    }
                }

                // Cyclic Step/Points button
                if (layout.buttons.sample_mode) {
                    const b = layout.buttons.sample_mode;
                    if (lx >= b.x && lx <= b.x + b.w && ly >= b.y && ly <= b.y + b.h) {
                        this.properties.path_sample_mode = getSampleMode() === "points" ? "step" : "points";
                        _lifecycle.commitNodeState(this, { reconcile: true, resize: false, dirty: false, undoTag: "movetext-sample-mode", saveDelay: 50 });
                        return true;
                    }
                }

                // Order cyclic button
                if (layout.buttons.order) {
                    const b = layout.buttons.order;
                    if (lx >= b.x && lx <= b.x + b.w && ly >= b.y && ly <= b.y + b.h) {
                        const cur = String(this.properties.order || "normal").toLowerCase();
                        const nextIdx = (MOVETEXT_ORDERS.indexOf(cur) + 1) % MOVETEXT_ORDERS.length;
                        this.properties.order = MOVETEXT_ORDERS[nextIdx];
                        _lifecycle.commitNodeState(this, { resize: false, undoTag: "movetext-order", saveDelay: 50 });
                        return true;
                    }
                }

                // Standard fields
                for (const key of Object.keys(layout.fields)) {
                    const f = layout.fields[key];
                    if (lx >= f.x && lx <= f.x + f.w && ly >= f.y && ly <= f.y + f.h) {
                        openMoveTextInlineEditor(this, 0, key);
                        return true;
                    }
                }

                // Dynamic \t rows
                for (const row of layout.rows) {
                    if (ly >= row.y && ly <= row.y + 18) {
                        for (const colKey of ["t1_row", "t2_row", "acc_row", "ext_row"]) {
                            const c = row[colKey];
                            if (lx >= c.x && lx <= c.x + c.w) {
                                openMoveTextInlineEditor(this, row.index, colKey);
                                return true;
                            }
                        }
                    }
                }

                return baseMouseDown ? baseMouseDown.call(this, e, local_pos, canvas) : false;
            };

            node.onConfigure = function(info) {
                if (baseConfigure) baseConfigure.call(this, info);
                if (!this.properties) this.properties = {};
                if (!this.properties.mode || this.properties.mode === "linear" || this.properties.mode === "shadtrick" || this.properties.mode === "waypoints") {
                    this.properties.mode = defaultMode;
                }
                this.widgets = [];
                this.syncMoveTextSlots();
            };

            node.syncMoveTextSlots();
        }

        function setupMoveTextNode(node) {
            return setupMoveFamilyNode(node, {
                kind: "return", defaultMode: "advanced", primaryProp: "text", primaryLabel: "Text",
                primaryPlaceholderKey: "nodes.movetext.text_placeholder", primaryPlaceholderFallback: "Text or default",
                defaultTitle: "Move by Return", footerText: "mt_i, mt_n", includeMinShad: false
            });
        }

        function setupMoveTagNode(node) {
            return setupMoveFamilyNode(node, {
                kind: "tags", defaultMode: "trajectory", primaryProp: "tags", primaryLabel: "Tags",
                primaryPlaceholderKey: "nodes.movetag.tags_placeholder", primaryPlaceholderFallback: "Base tags",
                defaultTitle: "Move by Tags", footerText: "mtg_i, mtg_n", includeMinShad: false
            });
        }

        function setupMoveShadtrickNode(node) {
            return setupMoveFamilyNode(node, {
                kind: "shadtrick", defaultMode: "trajectory", primaryProp: "tags", primaryLabel: "Tags",
                primaryPlaceholderKey: "nodes.movetag.tags_placeholder", primaryPlaceholderFallback: "Base tags",
                defaultTitle: "Move by Shadtrick", footerText: "sh_i, sh_n", includeMinShad: true
            });
        }

        function setupAnimationNode(node) {
            if (!node.properties) node.properties = {};
            if (!node.properties.mode) node.properties.mode = "fbf";
            if (node.properties.frames === undefined) node.properties.frames = "";
            if (!node.properties.step_ms) node.properties.step_ms = "41.7";
            if (node.properties.start_time === undefined) node.properties.start_time = "";
            if (node.properties.end_time === undefined) node.properties.end_time = "";
            if (!node.properties.alpha_tag) node.properties.alpha_tag = "\\alpha";
            if (!node.properties.order) node.properties.order = "sequential";
            if (!node.properties.anchor) node.properties.anchor = "relative";
            if (node.properties.base === undefined) node.properties.base = "0";

            if (node.outputs && node.outputs.length > 0) {
                node.outputs.forEach(out => { delete out.pos; });
            }

            if (node.widgets) {
                node.widgets.forEach(w => {
                    if (w.property && node.properties[w.property] !== undefined) {
                        w.value = node.properties[w.property];
                    }
                });
            }

            node.widgets_up = true;
            setupDynamicInlineNode(node);

            const resolveClientSideFrames = (rawStr) => {
                if (!rawStr || typeof rawStr !== "string") return [];
                const s = rawStr.trim();
                if (!s) return [];
                const tokens = s.includes(";") ? s.split(";") : (s.includes("|") ? s.split("|") : (s.includes(",") ? s.split(",") : [s]));
                const out = [];
                for (let tok of tokens) {
                    const t = tok.trim();
                    if (!t) continue;
                    if (/^m\s*[-?\d]/i.test(t)) {
                        out.push(t);
                    } else if (typeof getShapeDefinition === "function") {
                        const cleanKey = t.toLowerCase().replace(/^shape\./, "");
                        if (typeof SHAPES_LIB_GALLERY_DEFINITIONS !== "undefined" && SHAPES_LIB_GALLERY_DEFINITIONS[cleanKey]) {
                            const def = getShapeDefinition(cleanKey);
                            if (def && def.path) out.push(def.path);
                        }
                    }
                }
                return out;
            };

            const buildAnimationPreviewPayload = (selfNode, targetFrame) => {
                const curF = targetFrame !== undefined ? targetFrame : ((selfNode._pendingFrame !== undefined && selfNode._pendingFrame !== null) ? selfNode._pendingFrame : (selfNode._currentFrame || 1));
                const payload = Object.assign({}, selfNode.properties || {}, { preview_frame: curF });
                let upstreamKey = "";

                if (selfNode.graph && selfNode.inputs && selfNode.inputs[0] && selfNode.inputs[0].link != null) {
                    const linkObj = selfNode.graph.links ? selfNode.graph.links[selfNode.inputs[0].link] : null;
                    const originNode = linkObj && selfNode.graph.getNodeById ? selfNode.graph.getNodeById(linkObj.origin_id) : null;
                    if (originNode) {
                        const origType = String(originNode.type || originNode.title || "");
                        const origProps = originNode.properties || {};
                        if (origType.includes("IMG to Shape")) {
                            payload.upstream_img_to_shape = Object.assign({}, origProps);
                            upstreamKey = "img_to_shape:" + JSON.stringify(origProps);
                        } else if (origType.includes("Library")) {
                            if (!String(payload.frames || "").trim() && origProps.shape) {
                                payload.frames = String(origProps.shape);
                            }
                            upstreamKey = "lib:" + String(origProps.shape || "");
                        } else if (origType.includes("Text to Shape")) {
                            if (!String(payload.frames || "").trim() && origProps.text) {
                                payload.frames = String(origProps.text);
                            }
                            if (origProps.font_name) payload.font_name = origProps.font_name;
                            if (origProps.font_size) payload.font_size = origProps.font_size;
                            if (origProps.scale) payload.scale = origProps.scale;
                            upstreamKey = "txt_shape:" + JSON.stringify(origProps);
                        } else if (!String(payload.frames || "").trim()) {
                            const fallbackVal = origProps.value !== undefined ? origProps.value : (origProps.text !== undefined ? origProps.text : (origProps.shape !== undefined ? origProps.shape : ""));
                            if (fallbackVal) {
                                payload.frames = String(fallbackVal);
                                upstreamKey = "str:" + String(fallbackVal);
                            }
                        }
                    }
                }
                payload._upstreamKey = upstreamKey;
                return payload;
            };

            const mapPlaybackStepToFrameIndex = (stepIdxZeroBased, numFrames, orderMode) => {
                if (numFrames <= 1) return 1;
                const ord = String(orderMode || "sequential").trim().toLowerCase();
                if (ord === "reverse") {
                    return numFrames - (stepIdxZeroBased % numFrames);
                }
                if (ord === "pingpong") {
                    const cycleLen = 2 * numFrames - 2;
                    if (cycleLen <= 0) return 1;
                    const pos = stepIdxZeroBased % cycleLen;
                    const idx0 = pos < numFrames ? pos : (cycleLen - pos);
                    return idx0 + 1;
                }
                if (ord === "random") {
                    const x = Math.sin(stepIdxZeroBased * 12.9898 + 78.233) * 43758.5453;
                    const frac = x - Math.floor(x);
                    return Math.floor(frac * numFrames) + 1;
                }
                return (stepIdxZeroBased % numFrames) + 1;
            };

            const hasPlayableAnimation = (selfNode) => {
                const totF = selfNode._totalFrames || 0;
                const framesArr = selfNode._animFrames;
                return Boolean(totF > 1 && Array.isArray(framesArr) && framesArr.length > 1);
            };

            const stopPlaybackLoop = (selfNode) => {
                selfNode._isPlaying = false;
                if (selfNode._playRafId) {
                    cancelAnimationFrame(selfNode._playRafId);
                    selfNode._playRafId = null;
                }
            };

            const startPlaybackLoop = (selfNode) => {
                if (selfNode._playRafId) {
                    cancelAnimationFrame(selfNode._playRafId);
                    selfNode._playRafId = null;
                }
                const tick = (now) => {
                    if (!selfNode._isPlaying || !selfNode.graph || !hasPlayableAnimation(selfNode)) {
                        stopPlaybackLoop(selfNode);
                        if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                        return;
                    }
                    const totF = selfNode._totalFrames || 1;
                    const rawStep = parseFloat(selfNode.properties && selfNode.properties.step_ms);
                    const stepMs = (!isNaN(rawStep) && rawStep >= 15) ? rawStep : 41.7;
                    if (!selfNode._lastPlayTick) selfNode._lastPlayTick = now;
                    if (now - selfNode._lastPlayTick >= stepMs) {
                        selfNode._lastPlayTick = now;
                        selfNode._playStepIdx = ((typeof selfNode._playStepIdx === "number") ? selfNode._playStepIdx : 0) + 1;
                        const nextFrame = mapPlaybackStepToFrameIndex(
                            selfNode._playStepIdx,
                            totF,
                            selfNode.properties ? selfNode.properties.order : "sequential"
                        );
                        selfNode._currentFrame = nextFrame;
                        if (Array.isArray(selfNode._animFrames) && selfNode._animFrames.length >= nextFrame) {
                            selfNode._lastTracedShape = selfNode._animFrames[nextFrame - 1] || "";
                        }
                        if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, false);
                        const cObj = (typeof LGraphCanvas !== "undefined" && LGraphCanvas.active_canvas) || window.canvas || window.graphcanvas;
                        if (cObj && typeof cObj.draw === "function") {
                            cObj.draw(true, false);
                        }
                    }
                    selfNode._playRafId = requestAnimationFrame(tick);
                };
                selfNode._playRafId = requestAnimationFrame(tick);
            };

            const scheduleAnimationPreview = (selfNode, targetFrame) => {
                const payload = buildAnimationPreviewPayload(selfNode, targetFrame);
                const curF = payload.preview_frame || 1;
                selfNode._currentFrame = curF;

                const rawFramesStr = String(payload.frames || "").trim();
                const hasUpstreamImg = Boolean(payload.upstream_img_to_shape && String(payload.upstream_img_to_shape.image_path || "").trim());
                selfNode._previewSourceKey = rawFramesStr + "|" + (payload._upstreamKey || "");

                if (!rawFramesStr && !hasUpstreamImg) {
                    selfNode._animFrames = [];
                    selfNode._lastTracedShape = "";
                    selfNode._totalFrames = 1;
                    selfNode._currentFrame = 1;
                    stopPlaybackLoop(selfNode);
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                    return;
                }

                const computeSeqDims = (frames) => {
                    if (!Array.isArray(frames) || frames.length === 0) return { maxW: 0, maxH: 0 };
                    let maxSeqW = 0;
                    let maxSeqH = 0;
                    for (let fi = 0; fi < frames.length; fi++) {
                        const fShp = frames[fi];
                        if (fShp && typeof fShp === "string") {
                            const b = getAssPathBBox(fShp);
                            if (b && b.w > maxSeqW) maxSeqW = b.w;
                            if (b && b.h > maxSeqH) maxSeqH = b.h;
                        }
                    }
                    return { maxW: maxSeqW, maxH: maxSeqH };
                };

                // Instant client-side resolution if frames are known presets or raw ASSdraw paths
                if (!hasUpstreamImg && rawFramesStr) {
                    const localFrames = resolveClientSideFrames(rawFramesStr);
                    if (localFrames.length > 0) {
                        selfNode._animFrames = localFrames;
                        selfNode._totalFrames = localFrames.length;
                        const seqDims = computeSeqDims(localFrames);
                        selfNode._cachedSeqFramesRef = localFrames;
                        selfNode._cachedSeqW = seqDims.maxW;
                        selfNode._cachedSeqH = seqDims.maxH;
                        const clampedF = Math.max(1, Math.min(curF, localFrames.length));
                        selfNode._currentFrame = clampedF;
                        selfNode._lastTracedShape = localFrames[clampedF - 1] || "";
                        if (localFrames.length <= 1) {
                            stopPlaybackLoop(selfNode);
                        }
                    }
                }

                if (!window.PyxisApiClient || !window.PyxisApiClient.hasMethod("preview_animation_api")) {
                    if (!hasPlayableAnimation(selfNode)) {
                        stopPlaybackLoop(selfNode);
                    }
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                    return;
                }

                if (selfNode._isTracing) {
                    selfNode._pendingFrame = curF;
                    selfNode._pendingRetrace = true;
                    return;
                }

                selfNode._isTracing = true;
                selfNode._pendingFrame = null;
                selfNode._pendingRetrace = false;

                window.PyxisApiClient.assets.previewAnimation(payload).then(res => {
                    selfNode._isTracing = false;
                    if (res) {
                        if (Array.isArray(res.frames)) {
                            selfNode._animFrames = res.frames;
                            const seqDims = computeSeqDims(res.frames);
                            selfNode._cachedSeqFramesRef = res.frames;
                            selfNode._cachedSeqW = seqDims.maxW;
                            selfNode._cachedSeqH = seqDims.maxH;
                        }
                        if (res.total_frames !== undefined) {
                            const prevTot = selfNode._totalFrames;
                            selfNode._totalFrames = Math.max(1, Number(res.total_frames) || 1);
                            if (selfNode.properties) selfNode.properties._total_frames = selfNode._totalFrames;
                            if (prevTot !== selfNode._totalFrames && window.__pyxis_schedule_save) {
                                window.__pyxis_schedule_save(50);
                            }
                        }
                        if (res.frame_index !== undefined) {
                            selfNode._currentFrame = Math.max(1, Math.min(Number(res.frame_index) || 1, selfNode._totalFrames || 1));
                            if (selfNode.properties) selfNode.properties._current_frame = selfNode._currentFrame;
                        }
                        if (res.shape !== undefined) {
                            selfNode._lastTracedShape = res.shape;
                        } else if (selfNode._animFrames && selfNode._animFrames.length > 0) {
                            selfNode._lastTracedShape = selfNode._animFrames[(selfNode._currentFrame || 1) - 1] || "";
                        }
                    }
                    if (!hasPlayableAnimation(selfNode)) {
                        stopPlaybackLoop(selfNode);
                    } else if (selfNode._startPlayWhenReady) {
                        selfNode._startPlayWhenReady = false;
                        selfNode._isPlaying = true;
                        selfNode._lastPlayTick = performance.now();
                        if (typeof selfNode._playStepIdx !== "number") {
                            selfNode._playStepIdx = Math.max(0, (selfNode._currentFrame || 1) - 1);
                        }
                        startPlaybackLoop(selfNode);
                    }
                    selfNode._startPlayWhenReady = false;
                    if (selfNode.computeSize) {
                        const sz = selfNode.computeSize();
                        const curW = Math.max(
                            (selfNode._customSize && selfNode._customSize[0] > 0) ? selfNode._customSize[0] : 0,
                            (selfNode._manual_width !== undefined) ? selfNode._manual_width : 0,
                            (selfNode.size && selfNode.size[0] > 0) ? selfNode.size[0] : 0
                        );
                        const curH = Math.max(
                            (selfNode._customSize && selfNode._customSize[1] > 0) ? selfNode._customSize[1] : 0,
                            (selfNode._manual_height !== undefined) ? selfNode._manual_height : 0,
                            (selfNode.size && selfNode.size[1] > 0) ? selfNode.size[1] : 0
                        );
                        selfNode.size[0] = Math.max(curW, sz[0]);
                        selfNode.size[1] = Math.max(curH, sz[1]);
                        selfNode._customSize = [selfNode.size[0], selfNode.size[1]];
                        if (selfNode._manual_width !== undefined) selfNode._manual_width = selfNode.size[0];
                        if (selfNode._manual_height !== undefined) selfNode._manual_height = selfNode.size[1];
                    }
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);

                    if (selfNode._pendingRetrace || (selfNode._pendingFrame !== null && selfNode._pendingFrame !== selfNode._currentFrame)) {
                        const nextF = selfNode._pendingFrame !== null ? selfNode._pendingFrame : selfNode._currentFrame;
                        selfNode._pendingFrame = null;
                        selfNode._pendingRetrace = false;
                        scheduleAnimationPreview(selfNode, nextF);
                    }
                }).catch(() => {
                    selfNode._isTracing = false;
                    selfNode._startPlayWhenReady = false;
                    if (!hasPlayableAnimation(selfNode)) {
                        stopPlaybackLoop(selfNode);
                    }
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                });
            };

            const selectFrameIndex = (selfNode, targetFrame) => {
                const totF = selfNode._totalFrames || 1;
                const clamped = Math.max(1, Math.min(targetFrame, totF));
                selfNode._currentFrame = clamped;
                if (selfNode.properties) selfNode.properties._current_frame = clamped;
                if (Array.isArray(selfNode._animFrames) && selfNode._animFrames.length >= clamped) {
                    selfNode._lastTracedShape = selfNode._animFrames[clamped - 1] || "";
                    if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, true);
                } else {
                    scheduleAnimationPreview(selfNode, clamped);
                }
            };

            const oldPropertyChanged = node.onPropertyChanged;
            node.onPropertyChanged = function(property, value, prev_value) {
                if (oldPropertyChanged) oldPropertyChanged.call(this, property, value, prev_value);
                if (property === "_total_frames" || property === "_current_frame") return;
                if (property === "frames" && value !== prev_value) {
                    this._currentFrame = 1;
                    this._playStepIdx = 0;
                    if (typeof resetImgPreviewTransform === "function") {
                        resetImgPreviewTransform(this, false);
                    }
                    scheduleAnimationPreview(this, 1);
                } else if (property === "mode" || property === "order") {
                    updateNodeModeInputs(this);
                    if (this.computeSize) {
                        const sz = this.computeSize();
                        const curW = Math.max(
                            (this._customSize && this._customSize[0] > 0) ? this._customSize[0] : 0,
                            (this._manual_width !== undefined) ? this._manual_width : 0,
                            (this.size && this.size[0] > 0) ? this.size[0] : 0
                        );
                        const curH = Math.max(
                            (this._customSize && this._customSize[1] > 0) ? this._customSize[1] : 0,
                            (this._manual_height !== undefined) ? this._manual_height : 0,
                            (this.size && this.size[1] > 0) ? this.size[1] : 0
                        );
                        const finalW = Math.max(curW, sz[0]);
                        const finalH = Math.max(curH, sz[1]);
                        this.size = [finalW, finalH];
                        this._customSize = [finalW, finalH];
                        if (this._manual_width !== undefined) this._manual_width = finalW;
                        if (this._manual_height !== undefined) this._manual_height = finalH;
                    }
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                }
            };

            const oldConnectionsChange = node.onConnectionsChange;
            node.onConnectionsChange = function(type, slot, connected, link_info, input_info) {
                if (oldConnectionsChange) oldConnectionsChange.call(this, type, slot, connected, link_info, input_info);
                if (slot === 0) {
                    this._currentFrame = 1;
                    this._playStepIdx = 0;
                    scheduleAnimationPreview(this, 1);
                }
            };

            const ANIM_LAYOUT_OPTS = { mode: "playback" };

            const oldMouseMove = node.onMouseMove;
            node.onMouseMove = function(e, local_pos, canvas) {
                if (local_pos) {
                    const [lx, ly] = getSafeLocalPos(this, local_pos, e, canvas);
                    const layout = getUnifiedPreviewCardLayout(this, ANIM_LAYOUT_OPTS);
                    const target = hitTestUnifiedPreviewCard(layout, lx, ly, ANIM_LAYOUT_OPTS);
                    if (this._hoverTarget !== target) {
                        this._hoverTarget = target;
                        this._tooltipReady = false;
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                    }
                    scheduleImgPreviewTooltip(this, e);
                    updateImgPreviewCursor(this, canvas, target);
                }
                if (oldMouseMove) return oldMouseMove.call(this, e, local_pos, canvas);
            };

            const oldMouseLeave = node.onMouseLeave;
            node.onMouseLeave = function(e, canvas) {
                clearImgPreviewTooltipDelay(this);
                if (this._hoverTarget || this._pressedTarget) {
                    this._hoverTarget = null;
                    this._pressedTarget = null;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
                updateImgPreviewCursor(this, canvas, null);
                if (oldMouseLeave) return oldMouseLeave.call(this, e, canvas);
            };

            const oldMouseUp = node.onMouseUp;
            node.onMouseUp = function(e, local_pos, canvas) {
                if (this._pressedTarget) {
                    this._pressedTarget = null;
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }
                if (oldMouseUp) return oldMouseUp.call(this, e, local_pos, canvas);
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (local_pos) {
                    const [lx, ly] = getSafeLocalPos(this, local_pos, e, canvas);
                    const layout = getUnifiedPreviewCardLayout(this, ANIM_LAYOUT_OPTS);
                    const target = hitTestUnifiedPreviewCard(layout, lx, ly, ANIM_LAYOUT_OPTS);
                    clearImgPreviewTooltipDelay(this);

                    if (target) {
                        this._pressedTarget = target;
                        bindImgPreviewReleaseCleanup(this);
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                    }

                    if (target === "reset_zoom_btn") {
                        if (typeof resetImgPreviewTransform === "function") {
                            resetImgPreviewTransform(this, true);
                        }
                        return true;
                    }

                    if (target === "prev_frame") {
                        stopPlaybackLoop(this);
                        const curF = this._currentFrame || 1;
                        const totF = this._totalFrames || 1;
                        if (totF > 1) {
                            const newFrame = curF > 1 ? (curF - 1) : totF;
                            selectFrameIndex(this, newFrame);
                        }
                        return true;
                    }

                    if (target === "next_frame") {
                        stopPlaybackLoop(this);
                        const curF = this._currentFrame || 1;
                        const totF = this._totalFrames || 1;
                        if (totF > 1) {
                            const newFrame = curF < totF ? (curF + 1) : 1;
                            selectFrameIndex(this, newFrame);
                        }
                        return true;
                    }

                    if (target === "scrub_track") {
                        stopPlaybackLoop(this);
                        const selfNode = this;
                        const updateFrameFromEvent = (eMove) => {
                            const canvasObj = canvas || LGraphCanvas.active_canvas || window.canvas || window.graphcanvas;
                            if (!canvasObj || !canvasObj.canvas) return;
                            const rect = canvasObj.canvas.getBoundingClientRect();
                            const scale = (canvasObj.ds && canvasObj.ds.scale) ? canvasObj.ds.scale : 1.0;
                            const tx = (canvasObj.ds && canvasObj.ds.offset) ? canvasObj.ds.offset[0] : 0;
                            const graphX = (eMove.clientX - rect.left) / scale - tx;
                            const nodeLocalX = graphX - selfNode.pos[0];

                            const ratio = Math.max(0, Math.min(1, (nodeLocalX - layout.trackX) / Math.max(1, layout.trackW)));
                            const newFrame = Math.round(1 + ratio * ((selfNode._totalFrames || 1) - 1));
                            if (newFrame !== selfNode._currentFrame) {
                                selectFrameIndex(selfNode, newFrame);
                            }
                        };

                        updateFrameFromEvent(e);

                        const onWindowMove = (eMove) => { updateFrameFromEvent(eMove); };
                        const onWindowUp = () => {
                            if (selfNode._pressedTarget) {
                                selfNode._pressedTarget = null;
                                if (selfNode.setDirtyCanvas) selfNode.setDirtyCanvas(true, false);
                            }
                            window.removeEventListener("pointermove", onWindowMove);
                            window.removeEventListener("pointerup", onWindowUp);
                            window.removeEventListener("mousemove", onWindowMove);
                            window.removeEventListener("mouseup", onWindowUp);
                        };

                        window.addEventListener("pointermove", onWindowMove);
                        window.addEventListener("pointerup", onWindowUp);
                        window.addEventListener("mousemove", onWindowMove);
                        window.addEventListener("mouseup", onWindowUp);

                        return true;
                    }

                    if (target === "play_btn") {
                        if (this._isPlaying) {
                            stopPlaybackLoop(this);
                            this._startPlayWhenReady = false;
                            if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                            return true;
                        }

                        const payloadCheck = buildAnimationPreviewPayload(this, this._currentFrame || 1);
                        const curKey = String(payloadCheck.frames || "").trim() + "|" + (payloadCheck._upstreamKey || "");
                        if (this._previewSourceKey !== curKey) {
                            scheduleAnimationPreview(this, this._currentFrame || 1);
                        }

                        if (hasPlayableAnimation(this)) {
                            this._isPlaying = true;
                            this._lastPlayTick = performance.now();
                            if (typeof this._playStepIdx !== "number") {
                                this._playStepIdx = Math.max(0, (this._currentFrame || 1) - 1);
                            }
                            startPlaybackLoop(this);
                        } else if (this._isTracing && curKey !== "|") {
                            this._startPlayWhenReady = true;
                        } else {
                            stopPlaybackLoop(this);
                            this._missingFramesFlash = true;
                            setTimeout(() => {
                                this._missingFramesFlash = false;
                                if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                            }, 500);
                        }
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                        return true;
                    }

                    if (target === "refresh_btn") {
                        scheduleAnimationPreview(this, this._currentFrame || 1);
                        return true;
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            const oldResize = node.onResize;
            node.onResize = function(size) {
                if (oldResize) oldResize.call(this, size);
                if (size && size[0] > 0 && size[1] > 0) {
                    this._customSize = [size[0], size[1]];
                    this._manual_width = size[0];
                    this._manual_height = size[1];
                }
            };

            node.onDblClick = function(e, local_pos) {
                if (!local_pos) return false;
                const [lx, ly] = getSafeLocalPos(this, local_pos);
                const layout = getImgNodePreviewLayout(this);
                const target = hitTestImgPreview(layout, lx, ly);
                if (target === "card") {
                    return true;
                }
                return false;
            };

            node.computeSize = function() {
                const canvas = (this.graph && this.graph.canvas) || (typeof LGraphCanvas !== "undefined" && LGraphCanvas.active_canvas);
                const isResizingThis = !!(canvas && canvas.resizing_node === this);

                const modeInfo = getTitleModeInfo(this);
                let modeW = 0;
                if (modeInfo) {
                    modeW = Math.max(35, getExactTextWidth(modeInfo.currentShort, "bold 10px monospace") + 12);
                    if (modeInfo.secondaryModes) {
                        modeW += Math.max(35, getExactTextWidth(modeInfo.secondaryShort, "bold 10px monospace") + 12);
                    }
                }

                let max_in_text_w = 0;
                if (this.properties) {
                    for (const k in this.properties) {
                        if (k === "mode" || k === "order" || k === "alpha_tag" || k.startsWith("_")) continue;
                        let val = String(this.properties[k] || "");
                        if (k === "frames") {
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
                (this.outputs || []).forEach(out => {
                    if (out.name) {
                        const ow = getExactTextWidth(out.name, "10px sans-serif");
                        if (ow > max_out_w) max_out_w = ow;
                    }
                });

                const num_in = this.inputs ? this.inputs.length : 5;
                const left_box_w = Math.max(70, max_in_text_w + 16);
                const left_col_end = 22 + left_box_w;
                const card_w = 184;
                const right_col_w = max_out_w > 0 ? (max_out_w + 38) : 20;
                const side_margin = 20;

                const titleW = getExactTextWidth(String(this.title || "Animation"), "bold 12px sans-serif");
                const base_w = Math.max(410, left_col_end + side_margin + card_w + side_margin + right_col_w, 25 + titleW + 20 + modeW + 14);
                const req_w = Math.round(base_w * 1.1);
                const extraTopH = (this._totalFrames && this._totalFrames > 1) ? 28 : 0;
                const req_h = Math.max(264 + extraTopH, 11 + num_in * 23 + 32);

                if (isResizingThis) {
                    return [req_w, req_h];
                }

                const curW = Math.max(
                    (this._customSize && this._customSize[0] > 0) ? this._customSize[0] : 0,
                    (this._manual_width !== undefined) ? this._manual_width : 0,
                    (this.size && this.size[0] > 0) ? this.size[0] : 0
                );
                const curH = Math.max(
                    (this._customSize && this._customSize[1] > 0) ? this._customSize[1] : 0,
                    (this._manual_height !== undefined) ? this._manual_height : 0,
                    (this.size && this.size[1] > 0) ? this.size[1] : 0
                );

                return [Math.max(req_w, curW), Math.max(req_h, curH)];
            };

            const oldConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfigure) oldConfigure.call(this, info);
                if (this.outputs && this.outputs.length > 0) {
                    this.outputs.forEach(out => { delete out.pos; });
                }
                if (this.properties) {
                    if (this.properties._total_frames && !this._totalFrames) {
                        this._totalFrames = Number(this.properties._total_frames) || 1;
                    }
                    if (this.properties._current_frame && !this._currentFrame) {
                        this._currentFrame = Number(this.properties._current_frame) || 1;
                    }
                }
                const sz = this.computeSize();
                if (info && info.size && Array.isArray(info.size)) {
                    const confW = Math.max(info.size[0], sz[0]);
                    const confH = Math.max(info.size[1], sz[1]);
                    this._customSize = [confW, confH];
                    this._manual_width = confW;
                    this._manual_height = confH;
                    this.size = [confW, confH];
                } else {
                    this.size[0] = Math.max(this.size[0] || 0, sz[0]);
                    this.size[1] = Math.max(this.size[1] || 0, sz[1]);
                    this._customSize = [this.size[0], this.size[1]];
                    this._manual_width = this.size[0];
                    this._manual_height = this.size[1];
                }
                scheduleAnimationPreview(this);
            };

            const oldDraw = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldDraw) oldDraw.call(this, ctx);
                if (this.flags && this.flags.collapsed) {
                    this._activeImgTip = null;
                    return;
                }
                ensureImgPreviewTooltipOverlay();

                // Auto-resolve if source changed or not yet resolved (including when cleared to empty)
                const payloadCheck = buildAnimationPreviewPayload(this, this._currentFrame || 1);
                const curKey = String(payloadCheck.frames || "").trim() + "|" + (payloadCheck._upstreamKey || "");
                if (!this._isTracing && this._previewSourceKey !== curKey) {
                    scheduleAnimationPreview(this, this._currentFrame || 1);
                }

                if (this._isPlaying && !hasPlayableAnimation(this)) {
                    stopPlaybackLoop(this);
                }

                const isTracing = Boolean(this._isTracing);

                if (isTracing) {
                    if (this.setDirtyCanvas) this.setDirtyCanvas(true, false);
                }

                const layout = getUnifiedPreviewCardLayout(this, ANIM_LAYOUT_OPTS);
                const { cardX, cardY, cardW, cardH, cardCenterX, cardCenterY } = layout;
                const curF = this._currentFrame || 1;
                const isEs = window.PyxisI18n && PyxisI18n.currentLang === "es";
                const isPlaying = Boolean(this._isPlaying);
                const tFn = (k, fallback) => (window.PyxisI18n && PyxisI18n.t) ? PyxisI18n.t(k, fallback) : fallback;

                drawUnifiedPreviewTopScrubber(ctx, this, layout);
                drawUnifiedPreviewBottomBar(ctx, this, layout, {
                    isPlaying,
                    playLabel: isPlaying ? tFn("anim_preview.pause", "Pause") : tFn("anim_preview.play", "Play")
                });

                const isCardHover = this._hoverTarget === "card";
                let cardStroke = "rgba(139, 92, 246, 0.7)";
                if (this._missingFramesFlash) {
                    cardStroke = "#f43f5e";
                } else if (isPlaying) {
                    cardStroke = "rgba(52, 211, 153, 0.9)";
                } else if (isCardHover) {
                    cardStroke = "rgba(52, 211, 153, 0.85)";
                } else if (isTracing) {
                    cardStroke = "rgba(251, 191, 36, 0.9)";
                }

                ctx.save();
                ctx.fillStyle = "rgba(18, 22, 31, 0.95)";
                ctx.strokeStyle = cardStroke;
                ctx.lineWidth = (isCardHover || isPlaying || this._missingFramesFlash) ? 2.0 : 1.6;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX, cardY, cardW, cardH, 10);
                ctx.fill();
                ctx.stroke();

                const cardZoom = (typeof this._cardZoom === "number" && !isNaN(this._cardZoom) && this._cardZoom > 0) ? this._cardZoom : 1.0;
                const cardPanX = (typeof this._cardPanX === "number" && !isNaN(this._cardPanX)) ? this._cardPanX : 0;
                const cardPanY = (typeof this._cardPanY === "number" && !isNaN(this._cardPanY)) ? this._cardPanY : 0;

                const activeShape = (Array.isArray(this._animFrames) && this._animFrames.length >= curF)
                    ? this._animFrames[curF - 1]
                    : (this._lastTracedShape || "");

                if (activeShape && typeof activeShape === "string" && activeShape.trim().length > 0) {
                    const cachedPath = (typeof getOrCreateAssPath2D === "function")
                        ? getOrCreateAssPath2D(activeShape)
                        : (this._cachedShapePath && this._cachedShapeKey === activeShape ? this._cachedShapePath : new Path2D(assPathToSvg(activeShape)));

                    // Retrieve sequence dimensions precomputed when frames were populated
                    let seqW = this._cachedSeqW || 0;
                    let seqH = this._cachedSeqH || 0;
                    if ((!seqW || !seqH) && Array.isArray(this._animFrames) && this._animFrames.length > 0) {
                        if (this._cachedSeqFramesRef !== this._animFrames) {
                            let maxSeqW = 0;
                            let maxSeqH = 0;
                            for (let fi = 0; fi < this._animFrames.length; fi++) {
                                const fShp = this._animFrames[fi];
                                if (fShp && typeof fShp === "string") {
                                    const b = getAssPathBBox(fShp);
                                    if (b && b.w > maxSeqW) maxSeqW = b.w;
                                    if (b && b.h > maxSeqH) maxSeqH = b.h;
                                }
                            }
                            this._cachedSeqFramesRef = this._animFrames;
                            this._cachedSeqW = maxSeqW;
                            this._cachedSeqH = maxSeqH;
                        }
                        seqW = this._cachedSeqW || 0;
                        seqH = this._cachedSeqH || 0;
                    }

                    const bbox = getAssPathBBox(activeShape);
                    if (cachedPath && bbox && bbox.w > 0 && bbox.h > 0) {
                        const availW = Math.max(10, cardW - 24);
                        const availH = Math.max(10, cardH - 24);
                        const refW = Math.max(bbox.w, seqW);
                        const refH = Math.max(bbox.h, seqH);
                        const scale = Math.min(availW / refW, availH / refH);
                        const effScale = scale * cardZoom;

                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX + 2, cardY + 2, cardW - 4, cardH - 4, 8);
                        ctx.clip();

                        // Anchor at \an7 (Top-Left of the preview card interior)
                        const anchorX = cardX + 12 + cardPanX;
                        const anchorY = cardY + 12 + cardPanY;
                        ctx.translate(anchorX, anchorY);
                        ctx.scale(effScale, effScale);
                        ctx.translate(-bbox.minX, -bbox.minY);

                        ctx.fillStyle = "rgba(139, 92, 246, 0.35)";
                        ctx.strokeStyle = "#a7f3d0";
                        ctx.lineWidth = 1.6 / Math.max(0.1, effScale);
                        ctx.lineJoin = "round";
                        ctx.lineCap = "round";
                        ctx.fill(cachedPath);
                        ctx.stroke(cachedPath);
                        ctx.restore();
                    }
                } else if (!isTracing) {
                    ctx.save();
                    ctx.fillStyle = "rgba(167, 243, 208, 0.75)";
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillText("ANIMATION", cardCenterX, cardCenterY - 10);
                    ctx.fillStyle = "rgba(148, 163, 184, 0.85)";
                    ctx.font = "10px sans-serif";
                    ctx.fillText(isEs ? "Secuencia Vectorial" : "Vector Sequence", cardCenterX, cardCenterY + 10);
                    ctx.restore();
                }

                if (isTracing) {
                    ctx.save();
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, cardX + 2, cardY + 2, cardW - 4, cardH - 4, 8);
                    ctx.fillStyle = "rgba(18, 22, 31, 0.65)";
                    ctx.fill();

                    const ringAngle = (Date.now() / 120) % (Math.PI * 2);
                    ctx.strokeStyle = "#34d399";
                    ctx.lineWidth = 2.5;
                    ctx.beginPath();
                    ctx.arc(cardCenterX, cardCenterY - 6, 16, ringAngle, ringAngle + 1.25 * Math.PI);
                    ctx.stroke();

                    ctx.fillStyle = "#fbbf24";
                    ctx.font = "bold 11px monospace";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillText(isEs ? "Cargando Frames..." : "Loading Frames...", cardCenterX, cardCenterY + 18);
                    ctx.restore();
                }

                drawUnifiedPreviewResetZoomBtn(ctx, this, layout);
                updateImgPreviewHoverTooltip(this, layout, ANIM_LAYOUT_OPTS);
                ctx.restore();
            };

            const initSz = node.computeSize();
            if (!node.size || node.size[0] <= 0 || node.size[1] <= 0) {
                node.size = [initSz[0], initSz[1]];
            } else {
                node.size[0] = Math.max(node.size[0], initSz[0]);
                node.size[1] = Math.max(node.size[1], initSz[1]);
            }
            node._customSize = [node.size[0], node.size[1]];
            node._manual_width = node.size[0];
            node._manual_height = node.size[1];
            scheduleAnimationPreview(node);
        }

        const COLORSET_TAG_OPTIONS = [
            "\\1c", "\\2c", "\\3c", "\\4c",
            "\\12c", "\\13c", "\\14c", "\\23c", "\\24c", "\\34c",
            "\\123c", "\\124c", "\\134c", "\\234c", "\\1234c", "\\c"
        ];

        function getColorsetPlaceholder(colType) {
            const tFn = (window.PyxisI18n && typeof window.PyxisI18n.t === "function")
                ? window.PyxisI18n.t
                : null;
            if (colType === "time") {
                return tFn ? tFn("nodes.colorset.hint_time", null, "global time") : "global time";
            }
            return tFn ? tFn("nodes.colorset.hint_smooth", null, "t dur") : "t dur";
        }

        function formatColorsetTimeDisplay(rawVal) {
            const text = String(rawVal === undefined || rawVal === null ? "" : rawVal).trim();
            if (!text) return "";
            let totalMs = null;
            const m = text.match(/^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:\.(\d+))?$/);
            if (m) {
                const hours = m[1] !== undefined ? parseInt(m[1], 10) : 0;
                const mins = parseInt(m[2], 10);
                const secs = parseInt(m[3], 10);
                const frac = m[4] || "";
                let ms = 0;
                if (frac.length === 1) ms = parseInt(frac, 10) * 100;
                else if (frac.length === 2) ms = parseInt(frac, 10) * 10;
                else if (frac.length >= 3) ms = parseInt(frac.slice(0, 3), 10);
                totalMs = ((hours * 3600) + (mins * 60) + secs) * 1000 + ms;
            } else if (/^\d+(?:\.\d+)?$/.test(text)) {
                totalMs = Math.round(parseFloat(text));
            }
            if (totalMs === null || !Number.isFinite(totalMs) || totalMs < 0) return text;
            const h = Math.floor(totalMs / 3600000);
            const rem1 = totalMs % 3600000;
            const mi = Math.floor(rem1 / 60000);
            const rem2 = rem1 % 60000;
            const s = Math.floor(rem2 / 1000);
            const msOut = Math.floor(rem2 % 1000);
            return `${h}:${String(mi).padStart(2, "0")}:${String(s).padStart(2, "0")}.${String(msOut).padStart(3, "0")}`;
        }

        function openColorsetInlineEditor(node, rowIndex, colType) {
            const _editorKit = window.PyxisUIEditorKit;
            const _lifecycle = window.PyxisUINodeLifecycle;

            const canvas = LGraphCanvas.active_canvas;
            if (!canvas || !canvas.canvas) return;
            const stops = Array.isArray(node.properties.stops) ? node.properties.stops : [];
            const stop = stops[rowIndex];
            if (!stop) return;

            const curVal = String(colType === "time" ? (stop.time !== undefined ? stop.time : "") : (stop.smooth !== undefined ? stop.smooth : ""));
            const placeholder = getColorsetPlaceholder(colType);

            node._editing_cell = { row: rowIndex, col: colType };
            if (canvas.draw) canvas.draw(true, true);

            const boxCoords = node.getColorsetBoxCoords(rowIndex, colType);
            _editorKit.openSingleLineOverlay({
                canvas,
                node,
                id: "pyxis-inline-text-editor",
                name: "pyxis-colorset-text-editor",
                x: boxCoords.x,
                y: boxCoords.y,
                w: boxCoords.w,
                h: boxCoords.h,
                strokePx: 0,
                value: curVal,
                placeholder,
                bg: "#12161f",
                color: "#a7f3d0",
                border: "#8b5cf6",
                boxShadow: "0 0 10px rgba(139, 92, 246, 0.6)",
                overflow: "hidden",
                textAlign: "center",
                fontFamily: "Consolas, monospace",
                fontWeight: "bold",
                fontSize: 11,
                fontSizeMin: 9,
                padding: (sc) => "0 " + Math.max(2, Math.round(6 * sc)) + "px",
                lineHeight: (nsr) => (nsr.height - 3 * nsr.scale) + "px",
                mountGuardMs: 10,
                autoDirty: false,
                onCommit(finalVal) {
                    const raw = String(finalVal || "").trim();
                    if (colType === "time") {
                        stop.time = formatColorsetTimeDisplay(raw);
                    } else if (!raw) {
                        stop.smooth = "";
                    } else {
                        const parsed = parseFloat(raw);
                        stop.smooth = (Number.isFinite(parsed) && parsed >= 0) ? String(Math.round(parsed)) : "";
                    }
                    if (node.syncColorsetPorts) node.syncColorsetPorts();
                    _lifecycle.commitNodeState(node, { resize: false, dirty: false, undoTag: "colorset-edit-cell", saveDelay: 50 });
                    node._editing_cell = null;
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                },
                onCancel() {
                    node._editing_cell = null;
                    if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                    if (canvas.draw) canvas.draw(true, true);
                }
            });
        }

        function setupColorsetNode(node) {
            if (!node.properties) node.properties = {};
            if (!Array.isArray(node.properties.stops) || node.properties.stops.length === 0) {
                node.properties.stops = [{ color: "#FFFFFF", time: "", smooth: "" }];
            }
            if (typeof node.properties.tag_type !== "string" || !node.properties.tag_type.trim()) {
                node.properties.tag_type = "\\1c";
            }

            const ROW_START_Y = 8;
            const ROW_STEP_Y = 24;
            const BOX_H = 20;
            const SWATCH_X = 24;
            const SWATCH_W = 20;

            node.getColorsetWidths = function() {
                const stops = Array.isArray(this.properties.stops) && this.properties.stops.length > 0
                    ? this.properties.stops
                    : [{ color: "#FFFFFF", time: "", smooth: "" }];
                const timeHint = getColorsetPlaceholder("time");
                const smoothHint = getColorsetPlaceholder("smooth");
                let maxTimeW = Math.max(92, Math.ceil(getExactTextWidth(timeHint, "bold 11px Consolas, monospace") + 18));
                let maxSmoothW = Math.max(52, Math.ceil(getExactTextWidth(smoothHint, "bold 11px Consolas, monospace") + 18));
                for (let i = 0; i < stops.length; i++) {
                    const tRaw = String(stops[i].time !== undefined ? stops[i].time : "").trim();
                    const sRaw = String(stops[i].smooth !== undefined ? stops[i].smooth : "").trim();
                    const tText = tRaw || timeHint;
                    const sText = sRaw || smoothHint;
                    const tw = Math.ceil(getExactTextWidth(tText, "bold 11px Consolas, monospace") + 18);
                    const sw = Math.ceil(getExactTextWidth(sText, "bold 11px Consolas, monospace") + 18);
                    if (tw > maxTimeW) maxTimeW = tw;
                    if (sw > maxSmoothW) maxSmoothW = sw;
                }
                return { timeW: maxTimeW, smoothW: maxSmoothW };
            };

            node.getColorsetBoxCoords = function(rowIndex, colType) {
                const widths = this.getColorsetWidths();
                const y = ROW_START_Y + rowIndex * ROW_STEP_Y;
                const timeX = SWATCH_X + SWATCH_W + 6;
                const smoothX = timeX + widths.timeW + 6;
                if (colType === "swatch") return { x: SWATCH_X, y: y, w: SWATCH_W, h: BOX_H };
                if (colType === "time") return { x: timeX, y: y, w: widths.timeW, h: BOX_H };
                return { x: smoothX, y: y, w: widths.smoothW, h: BOX_H };
            };

            node.getColorsetHeaderButtons = function(nodeWOverride) {
                // Place Color Picker style '+' / '-' buttons in the title bar (right-aligned)
                const nodeW = nodeWOverride || (this.size ? this.size[0] : 260);
                const btnW = 30;
                const btnH = 20;
                const btnY = -25;
                const remX = nodeW - 8 - btnW;
                const addX = remX - 6 - btnW;
                return {
                    add: { x: addX, y: btnY, w: btnW, h: btnH },
                    rem: { x: remX, y: btnY, w: btnW, h: btnH }
                };
            };

            node.getColorsetTagPillCoords = function() {
                const stops = Array.isArray(this.properties.stops) && this.properties.stops.length > 0
                    ? this.properties.stops : [{}];
                const footerY = ROW_START_Y + stops.length * ROW_STEP_Y + 6;
                const tagLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot)
                    ? window.PyxisI18n.translateSlot("Tag:")
                    : "Tag:";
                const labelX = 34;
                const labelW = Math.ceil(getExactTextWidth(tagLabel, "bold 11px monospace"));
                const pillX = labelX + labelW + 8;
                const pillW = 58;
                const pillH = 18;
                return { labelX, footerY, pillX, pillY: footerY, pillW, pillH, tagLabel };
            };

            node.syncColorsetPorts = function() {
                if (!Array.isArray(this.properties.stops) || this.properties.stops.length === 0) {
                    this.properties.stops = [{ color: "#FFFFFF", time: "0:00:00.000", smooth: "0" }];
                }
                const numRows = this.properties.stops.length;

                if (!this.inputs) this.inputs = [];
                while (this.inputs.length < numRows) {
                    this.addInput("Color " + (this.inputs.length + 1), "data");
                }
                while (this.inputs.length > numRows) {
                    this.removeInput(this.inputs.length - 1);
                }
                for (let i = 0; i < numRows; i++) {
                    this.inputs[i].name = "Color " + (i + 1);
                    this.inputs[i].label = " ";
                    this.inputs[i].pos = [10, ROW_START_Y + i * ROW_STEP_Y + BOX_H / 2];
                }

                const tagsLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot)
                    ? window.PyxisI18n.translateSlot("Tags") : "Tags";

                if (!this.outputs) this.outputs = [];
                while (this.outputs.length < 2) {
                    this.addOutput(this.outputs.length === 0 ? "ASS Color" : "Tags", "data");
                }
                while (this.outputs.length > 2) {
                    this.removeOutput(this.outputs.length - 1);
                }
                this.outputs[0].name = "ASS Color";
                this.outputs[0].label = "Color";
                this.outputs[1].name = "Tags";
                this.outputs[1].label = tagsLabel;

                const sz = this.computeSize();
                this.size = [sz[0], sz[1]];
                this.outputs[0].pos = [sz[0] - 10, ROW_START_Y + BOX_H / 2];
                this.outputs[1].pos = [sz[0] - 10, ROW_START_Y + BOX_H / 2 + 20];

                if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
            };

            node.computeSize = function() {
                const stops = Array.isArray(this.properties.stops) && this.properties.stops.length > 0
                    ? this.properties.stops
                    : [{ color: "#FFFFFF", time: "0:00:00.000", smooth: "0" }];
                const numRows = stops.length;
                const widths = this.getColorsetWidths();

                const tagsLabel = (window.PyxisI18n && window.PyxisI18n.translateSlot)
                    ? window.PyxisI18n.translateSlot("Tags") : "Tags";
                const maxOutW = Math.max(
                    getExactTextWidth("Color", "11px sans-serif"),
                    getExactTextWidth(tagsLabel, "11px sans-serif")
                );
                const outColW = Math.ceil(maxOutW + 26);

                const rowWithOutW = SWATCH_X + SWATCH_W + 6 + widths.timeW + 6 + widths.smoothW + 10 + outColW;
                const titleTextW = getExactTextWidth(String(this.title || "Colorset"), "bold 12px sans-serif");
                const titleMinW = Math.ceil(36 + titleTextW + 16 + 30 + 6 + 30 + 10);

                const tagCoords = this.getColorsetTagPillCoords();
                const footerMinW = tagCoords.pillX + tagCoords.pillW + 10 + outColW;

                const reqW = Math.max(260, rowWithOutW, titleMinW, footerMinW);
                // Match Color Gradient / Color Picker bottom clearance for the '?' help button
                const reqH = ROW_START_Y + numRows * ROW_STEP_Y + 50;
                return [reqW, reqH];
            };

            const oldOnConfigure = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldOnConfigure) oldOnConfigure.call(this, info);
                this.syncColorsetPorts();
            };

            const oldOnDrawForeground = node.onDrawForeground;
            node.onDrawForeground = function(ctx) {
                if (oldOnDrawForeground) oldOnDrawForeground.call(this, ctx);
                if (this.flags && this.flags.collapsed) return;

                const stops = Array.isArray(this.properties.stops) && this.properties.stops.length > 0
                    ? this.properties.stops
                    : [{ color: "#FFFFFF", time: "0:00:00.000", smooth: "0" }];
                const numRows = stops.length;
                const nodeW = this.size ? this.size[0] : 260;

                for (let i = 0; i < numRows; i++) {
                    if (this.inputs && this.inputs[i]) {
                        this.inputs[i].pos = [10, ROW_START_Y + i * ROW_STEP_Y + BOX_H / 2];
                        this.inputs[i].label = " ";
                    }
                }
                if (this.outputs && this.outputs[0]) {
                    this.outputs[0].pos = [nodeW - 10, ROW_START_Y + BOX_H / 2];
                    this.outputs[0].label = "Color";
                }
                if (this.outputs && this.outputs[1]) {
                    this.outputs[1].pos = [nodeW - 10, ROW_START_Y + BOX_H / 2 + 20];
                }

                const btns = this.getColorsetHeaderButtons(nodeW);
                const canMinus = numRows > 1;

                ctx.save();

                // Draw '+' / '-' buttons in title bar (Color Picker standard)
                ctx.textBaseline = "middle";
                window.PyxisUICanvasKit.drawExpandPair(ctx, {
                    variant: "slate",
                    plus: btns.add,
                    minus: btns.rem,
                    canRemove: canMinus,
                    radius: 4,
                    lineWidth: 1,
                    font: "bold 14px sans-serif",
                    textAlign: "center",
                    textYOffset: 0,
                    disabledBorder: "rgba(255, 255, 255, 0.1)"
                });

                // Draw dynamic colour stop rows (Pyxis standard #12161f / #8b5cf6 / #a7f3d0)
                for (let i = 0; i < numRows; i++) {
                    const stop = stops[i];
                    const sw = this.getColorsetBoxCoords(i, "swatch");
                    const tm = this.getColorsetBoxCoords(i, "time");
                    const sm = this.getColorsetBoxCoords(i, "smooth");
                    const isConnected = Boolean(this.inputs && this.inputs[i] && this.inputs[i].link != null);

                    // Swatch
                    ctx.fillStyle = stop.color || "#FFFFFF";
                    ctx.strokeStyle = isConnected ? "#8b5cf6" : "rgba(255, 255, 255, 0.25)";
                    ctx.lineWidth = isConnected ? 1.8 : 1.2;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, sw.x, sw.y, sw.w, sw.h, 4);
                    ctx.fill();
                    ctx.stroke();

                    // Time box (standard Pyxis inline input)
                    const editingTime = this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "time";
                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = "#8b5cf6";
                    ctx.lineWidth = 1.5;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, tm.x, tm.y, tm.w, tm.h, 5);
                    ctx.fill();
                    ctx.stroke();

                    if (!editingTime) {
                        const rawTime = String(stop.time !== undefined ? stop.time : "").trim();
                        const hasTime = rawTime.length > 0;
                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, tm.x + 2, tm.y + 2, tm.w - 4, tm.h - 4, 3);
                        ctx.clip();
                        ctx.font = "bold 11px Consolas, monospace";
                        ctx.fillStyle = hasTime ? "#a7f3d0" : "#64748b";
                        ctx.textAlign = "center";
                        ctx.textBaseline = "middle";
                        ctx.fillText(hasTime ? rawTime : getColorsetPlaceholder("time"), tm.x + tm.w / 2, tm.y + tm.h / 2);
                        ctx.restore();
                    }

                    // Smoothing box (standard Pyxis inline input)
                    const editingSmooth = this._editing_cell && this._editing_cell.row === i && this._editing_cell.col === "smooth";
                    ctx.fillStyle = "#12161f";
                    ctx.strokeStyle = "#8b5cf6";
                    ctx.lineWidth = 1.5;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, sm.x, sm.y, sm.w, sm.h, 5);
                    ctx.fill();
                    ctx.stroke();

                    if (!editingSmooth) {
                        const rawSmooth = String(stop.smooth !== undefined ? stop.smooth : "").trim();
                        const hasSmooth = rawSmooth.length > 0;
                        ctx.save();
                        window.PyxisUICanvasKit.traceRoundedRect(ctx, sm.x + 2, sm.y + 2, sm.w - 4, sm.h - 4, 3);
                        ctx.clip();
                        ctx.font = "bold 11px Consolas, monospace";
                        ctx.fillStyle = hasSmooth ? "#a7f3d0" : "#64748b";
                        ctx.textAlign = "center";
                        ctx.textBaseline = "middle";
                        ctx.fillText(hasSmooth ? rawSmooth : getColorsetPlaceholder("smooth"), sm.x + sm.w / 2, sm.y + sm.h / 2);
                        ctx.restore();
                    }
                }

                // Draw footer Tag selector (exact Color Gradient standard)
                const tagCoords = this.getColorsetTagPillCoords();
                ctx.font = "bold 11px monospace";
                ctx.fillStyle = "#94a3b8";
                ctx.textAlign = "left";
                ctx.textBaseline = "middle";
                ctx.fillText(tagCoords.tagLabel, tagCoords.labelX, tagCoords.pillY + tagCoords.pillH / 2);

                ctx.fillStyle = "#12161f";
                ctx.strokeStyle = "#8b5cf6";
                ctx.lineWidth = 1.5;
                window.PyxisUICanvasKit.traceRoundedRect(ctx, tagCoords.pillX, tagCoords.pillY, tagCoords.pillW, tagCoords.pillH, 5);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = "#38bdf8";
                ctx.font = "bold 11px monospace";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.fillText(String(this.properties.tag_type || "\\1c"), tagCoords.pillX + tagCoords.pillW / 2, tagCoords.pillY + tagCoords.pillH / 2);

                ctx.restore();
            };

            const oldMouseDown = node.onMouseDown;
            node.onMouseDown = function(e, local_pos, canvas) {
                if (e.button === 0 && !(this.flags && this.flags.collapsed)) {
                    const pos = (typeof getSafeLocalPos === "function") ? getSafeLocalPos(this, local_pos, e, canvas) : local_pos;
                    const lx = pos[0];
                    const ly = pos[1];
                    const btns = this.getColorsetHeaderButtons();

                    // Add row '+'
                    if (lx >= btns.add.x && lx <= btns.add.x + btns.add.w && ly >= btns.add.y && ly <= btns.add.y + btns.add.h) {
                        this.properties.stops.push({ color: "#FFFFFF", time: "", smooth: "" });
                        this.syncColorsetPorts();
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "colorset-add-row", saveDelay: 50 });
                        return true;
                    }

                    // Remove row '-'
                    if (lx >= btns.rem.x && lx <= btns.rem.x + btns.rem.w && ly >= btns.rem.y && ly <= btns.rem.y + btns.rem.h) {
                        if (this.properties.stops.length > 1) {
                            this.properties.stops.pop();
                            this.syncColorsetPorts();
                            window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "colorset-rem-row", saveDelay: 50 });
                        }
                        return true;
                    }

                    // Per-row interactive targets
                    const stops = this.properties.stops;
                    for (let i = 0; i < stops.length; i++) {
                        const sw = this.getColorsetBoxCoords(i, "swatch");
                        if (lx >= sw.x && lx <= sw.x + sw.w && ly >= sw.y && ly <= sw.y + sw.h) {
                            if (typeof showProColorPickerModal === "function") {
                                const curColor = stops[i].color || "#FFFFFF";
                                showProColorPickerModal(
                                    curColor,
                                    null,
                                    "Colorset #" + (i + 1),
                                    (newHex) => {
                                        stops[i].color = newHex;
                                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, undoTag: "colorset-color-pick", saveDelay: 50 });
                                    },
                                    e,
                                    (liveHex) => {
                                        stops[i].color = liveHex;
                                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                                    }
                                );
                            }
                            return true;
                        }

                        const tm = this.getColorsetBoxCoords(i, "time");
                        if (lx >= tm.x && lx <= tm.x + tm.w && ly >= tm.y && ly <= tm.y + tm.h) {
                            openColorsetInlineEditor(this, i, "time");
                            return true;
                        }

                        const sm = this.getColorsetBoxCoords(i, "smooth");
                        if (lx >= sm.x && lx <= sm.x + sm.w && ly >= sm.y && ly <= sm.y + sm.h) {
                            openColorsetInlineEditor(this, i, "smooth");
                            return true;
                        }
                    }

                    // Tag selector pill (cyclic button matching Color Gradient)
                    const tagCoords = this.getColorsetTagPillCoords();
                    if (lx >= tagCoords.pillX && lx <= tagCoords.pillX + tagCoords.pillW && ly >= tagCoords.pillY && ly <= tagCoords.pillY + tagCoords.pillH) {
                        let curTag = String((this.properties && this.properties.tag_type) ? this.properties.tag_type : "\\1c").trim();
                        if (!curTag.startsWith("\\")) curTag = "\\" + curTag;
                        const curIdx = COLORSET_TAG_OPTIONS.findIndex(t => t.toLowerCase() === curTag.toLowerCase());
                        const nextIdx = (curIdx === -1) ? 0 : ((curIdx + 1) % COLORSET_TAG_OPTIONS.length);
                        this.properties.tag_type = COLORSET_TAG_OPTIONS[nextIdx];
                        if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
                        if (canvas && canvas.draw) canvas.draw(true, true);
                        window.PyxisUINodeLifecycle.commitNodeState(this, { resize: false, dirty: false, undoTag: "colorset-tag-change", saveDelay: 50 });
                        return true;
                    }
                }
                if (oldMouseDown) return oldMouseDown.call(this, e, local_pos, canvas);
            };

            node.syncColorsetPorts();
        }

        window.setupCondicionadorNode = setupConditionerNode;
        window.setupConditionerNode = setupConditionerNode;
        window.setupPolaresNode = setupPolarToCartesianNode;
        window.setupPolarToCartesianNode = setupPolarToCartesianNode;
        window.setupAnimationNode = setupAnimationNode;
        window.setupColorsetNode = setupColorsetNode;
        window.setupMoveFamilyNode = setupMoveFamilyNode;
        window.setupMoveShadtrickNode = setupMoveShadtrickNode;


