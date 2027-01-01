/*
 * Pyxis Effector - Application Bootstrap & O(1) Node Constructor Factory
 * Houses LiteGraph node construction via NODE_UI_REGISTRY, manifest loading,
 * default graph preset, session/template restoration, background media loading,
 * and daemon subtitle reload (window.__pyxis_reload_subtitles).
 */

        function createNodeConstructor(category, node_name, definition, is_system) {
            const node_kind = definition.node_kind || "data";
            return function() {
                this.title = definition.name || node_name;
                this.type = category ? (category + "/" + (definition.name || node_name)) : (definition.name || node_name);
                addProperties(this, definition);
                this.resizable = true;

                const nodeCat = typeof window.getNodeCategory === "function" ? window.getNodeCategory(this) : category;
                const themeCategories = (window.PyxisThemeManager && window.PyxisThemeManager.THEMES && typeof window.PyxisThemeManager.getCurrentTheme === "function" && window.PyxisThemeManager.THEMES[window.PyxisThemeManager.getCurrentTheme()])
                    ? window.PyxisThemeManager.THEMES[window.PyxisThemeManager.getCurrentTheme()].categories
                    : {};
                const themeCatEntry = (window.CATEGORY_COLORS && window.CATEGORY_COLORS[nodeCat]) || (themeCategories && themeCategories[nodeCat]);
                const themeCatColor = typeof themeCatEntry === "object" && themeCatEntry !== null ? themeCatEntry.color : themeCatEntry;
                this.color = themeCatColor || definition.color || "#4b5563";
                this.boxcolor = (window.PYXIS_THEME && window.PYXIS_THEME.textMuted) || "#94a3b8";
                if (window.PYXIS_THEME && window.PYXIS_THEME.nodeBgGradient && window.PYXIS_THEME.nodeBgGradient.start) {
                    this.bgcolor = window.PYXIS_THEME.nodeBgGradient.start;
                }

                this.computeSize = function() {
                    let title_text = this.title || node_name || "";
                    let title_len = title_text.length;
                    
                    let num_in = this.inputs ? this.inputs.length : 0;
                    let num_out = this.outputs ? this.outputs.length : 0;
                    let max_slots = Math.max(num_in, num_out);
                    let num_wid = this.widgets ? this.widgets.length : 0;

                    let max_slot_label_len = 0;
                    let max_in_label_len = 0;
                    if (this.inputs) {
                        for (let i = 0; i < this.inputs.length; i++) {
                            if (this.inputs[i].name) {
                                max_slot_label_len = Math.max(max_slot_label_len, this.inputs[i].name.length);
                                max_in_label_len = Math.max(max_in_label_len, this.inputs[i].name.length);
                            }
                        }
                    }
                    let max_out_label_len = 0;
                    if (this.outputs) {
                        for (let i = 0; i < this.outputs.length; i++) {
                            if (this.outputs[i].name) {
                                max_slot_label_len = Math.max(max_slot_label_len, this.outputs[i].name.length);
                                max_out_label_len = Math.max(max_out_label_len, this.outputs[i].name.length);
                            }
                        }
                    }

                    let combined_slot_w = (max_in_label_len > 0 && max_out_label_len > 0) ? (max_in_label_len * 7 + max_out_label_len * 7 + 45) : (max_slot_label_len * 7 + 34);
                    let req_w = Math.max(105, title_len * 7.5 + 28, combined_slot_w);
                    if (num_wid > 0) {
                        if (node_name === "Concatenate") {
                            req_w = Math.max(145, title_len * 8.5 + 48, max_slot_label_len * 7.5 + 50);
                        } else if (node_name === "Output") {
                            req_w = Math.max(200, title_len * 8.5 + 48, max_slot_label_len * 7.5 + 50);
                        } else if (node_name === "Dynamic Format" || node_name === "Number" || node_name === "Text" || node_name === "Get Var") {
                            req_w = Math.max(130, title_len * 7.5 + 34, max_slot_label_len * 7 + 36);
                        } else if (node_name === "Define Vars") {
                            req_w = Math.max(220, title_len * 7.5 + 34);
                        } else {
                            req_w = Math.max(req_w, 150);
                        }
                    }
                    if (this.title === "Main Loop" || node_name === "Main Loop" || this.title === "Bucle Primario") req_w = 255;
                    if (num_wid === 0 && max_slots <= 1) {
                        req_w = Math.max(105, title_len * 7.2 + 24, max_slot_label_len * 7 + 28);
                    }

                    if (node_name === "Lead In" || node_name === "Lead Out" || node_name === "Middle 1" || node_name === "Middle 2" || node_name === "Loop 1" || node_name === "Loop 2") req_w = Math.max(req_w, 140);
                    else if (node_name === "Benchmark Math") req_w = Math.max(req_w, 225);
                    else if (node_name === "Slicer" || node_name === "Multi" || title_text === "Slicer" || title_text === "Multi") req_w = Math.max(req_w, 235);
                    else if (node_name.includes("Bordes") || title_text.includes("Bordes") || node_name.includes("Concentric") || title_text.includes("Concentric")) req_w = 235;
                    else if (node_name === "Modulator" || title_text === "Modulator" || title_text === "Modulador" || (this.type && this.type.includes("Audio"))) req_w = Math.max(req_w, 225);
                    else if (node_name.includes("MultiRandom") || node_name.includes("MultiTag")) req_w = Math.max(req_w, 210);
                    else if (node_name.includes("module") || title_text.includes("module")) req_w = Math.max(req_w, 145);
                    else if (node_name === "SquareWave" || node_name === "SineWave" || node_name === "SawtoothWave") req_w = Math.max(req_w, 150);
                    else if (node_name.startsWith("Flor Sakura") || node_name.startsWith("Sakura Flower")) req_w = Math.max(req_w, 145);
                    else if (node_name === "Seno" || node_name === "Coseno" || node_name === "Tangente" || node_name === "Sin" || node_name === "Cos" || node_name === "Tan") req_w = Math.max(req_w, 145);
                    else if (node_name === "RadToDeg" || node_name === "DegToRad" || node_name === "Radians" || node_name === "Degrees") req_w = Math.max(req_w, 135);
                    else if (node_name === "EaseIn" || node_name === "EaseOut" || node_name === "EaseInOut") req_w = Math.max(req_w, 155);
                    else if (node_name === "Parse ASS Time") req_w = Math.max(req_w, 205);
                    else if (node_name === "Format ASS Time") req_w = Math.max(req_w, 200);
                    else if (node_name === "Offset") req_w = Math.max(req_w, 200);
                    else if (node_name === "Duration" || node_name === "Duración" || node_name.includes("Duration") || node_name.includes("Duración") || node_name.includes("Duracion")) req_w = Math.max(req_w, 235);
                    else if (node_name === "Move by Tags" || node_name === "Mover por Tags" || node_name.includes("Move by Tags") || node_name.includes("Mover por Tags") || node_name === "Move by Return" || node_name === "Mover por Return" || node_name.includes("Move by Return") || node_name.includes("Mover por Return")) req_w = Math.max(req_w, 195);
                    else if (node_name === "Round Corners" || node_name === "Esquinas Redondeadas") req_w = Math.max(req_w, 185);
                    else if (node_name === "Heart Border" || node_name === "Corazón Borde") req_w = Math.max(req_w, 135);
                    else if (node_name.startsWith("Musical Note") || node_name.startsWith("Nota Musical")) req_w = Math.max(req_w, 140);
                    else if (node_name === "Lowercase" || node_name === "Minúsculas" || node_name === "Uppercase" || node_name === "Mayúsculas") req_w = Math.max(req_w, 120);

                    let multiline_extra_h = 0;
                    if (this.properties) {
                        for (const propKey in this.properties) {
                            if (propKey === "colors" || propKey === "formats" || propKey === "mode" || propKey === "k_mode" || propKey === "corner_mode" || propKey === "cap_mode" || propKey === "tag_type" || propKey === "alpha_tag" || propKey === "fill_rule" || propKey === "anchor" || propKey === "operation" || propKey === "axis") continue;
                            const propVal = this.properties[propKey];
                            if (propVal !== undefined && propVal !== null) {
                                const text = String(propVal);
                                if (text.length > 0) {
                                    const isAss = typeof containsAssdrawDrawing === "function" && containsAssdrawDrawing(text);
                                    let max_line_tw = 0;
                                    if (isAss) {
                                        max_line_tw = 150;
                                    } else {
                                        const lines = text.split('\n');
                                        lines.forEach(l => {
                                            const tw = getExactTextWidth(l, "bold 11px Consolas, monospace");
                                            if (tw > max_line_tw) max_line_tw = tw;
                                        });
                                    }
                                    if (max_line_tw > 0) {
                                        const right_space = getNodeRightReserve(this);
                                        const boxW = Math.max(65, Math.ceil(max_line_tw + 28));
                                        req_w = Math.max(req_w, 22 + boxW + right_space);
                                    }
                                    if (propKey === "variables" && !isAss) {
                                        const lines = text.split('\n');
                                        if (lines.length > 1) {
                                            multiline_extra_h = (lines.length - 1) * 22;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if (this.widgets) {
                        for (let i = 0; i < this.widgets.length; i++) {
                            const w = this.widgets[i];
                            if (!w) continue;
                            const isBtn = (w.type === "button" || w._isButton || (w.spec && w.spec.type === "button") || typeof w.onClick === "function");
                            if (isBtn) continue;
                            if (w && w.value !== undefined && w.value !== null) {
                                const wText = String(w.value);
                                if (wText.length > 0) {
                                    const isAss = typeof containsAssdrawDrawing === "function" && containsAssdrawDrawing(wText);
                                    let max_line_tw = 0;
                                    if (isAss) {
                                        max_line_tw = 150;
                                    } else {
                                        const lines = wText.split('\n');
                                        lines.forEach(l => {
                                            const tw = getExactTextWidth(l, "bold 11px Consolas, monospace");
                                            if (tw > max_line_tw) max_line_tw = tw;
                                        });
                                    }
                                    if (max_line_tw > 0) {
                                        const right_space = getNodeRightReserve(this);
                                        const boxW = Math.max(65, Math.ceil(max_line_tw + 28));
                                        req_w = Math.max(req_w, 22 + boxW + right_space);
                                    }
                                }
                            }
                        }
                    }

                    let slots_h = max_slots * 19;
                    let widgets_h = num_wid > 0 ? (num_wid * 22 + 2) : 0;
                    let req_h = 26 + slots_h + widgets_h + multiline_extra_h + (num_wid > 1 ? 12 : 6);
                    if (node_name === "Ipol" || node_name === "Interpolador" || node_name.endsWith("/Ipol")) req_h += 8;
                    if (category === "Time" || node_name === "Lead In" || node_name === "Lead Out" || node_name === "Middle 1" || node_name === "Middle 2" || node_name === "Loop 1" || node_name === "Loop 2" || node_name === "Offset" || node_name === "Parse ASS Time" || node_name === "Format ASS Time" || node_name === "Duration" || node_name === "Duración" || node_name === "Time to Frame" || node_name === "Frame to Time" || node_name === "Tiempo a Frame" || node_name === "Frame a Tiempo" || node_name === "Text" || node_name === "Texto" || node_name === "String" || node_name === "Number" || node_name === "Número") req_h += 12;
                    if (node_name === "Benchmark Math") req_h = Math.max(req_h, 65);

                    if (this.widgets_up) {
                        req_h = 26 + 22 + 6 + slots_h + 28 + 4;
                    }

                    if (num_wid === 0) {
                        req_h = 26 + slots_h + 4;
                    }

                    if (node_name === "Color Picker") {
                        const num_colors = (this.properties && this.properties.colors && Array.isArray(this.properties.colors)) ? this.properties.colors.length : 1;
                        req_w = Math.max(req_w, 210);
                        req_h = 30 + num_colors * 22 + 28;
                        return [req_w, req_h];
                    }

                    req_h += 12; // Extra surgical space for help '?' icon and resize handle

                    return [req_w, req_h];
                };

                this.updateMultilineSize = function() {
                    const sz = this.computeSize();
                    this.size = [Math.max(this.size ? this.size[0] : 250, sz[0]), sz[1]];
                };

                let initial_size = this.computeSize ? this.computeSize() : [200, 100];
                this.size = [initial_size[0], initial_size[1]];
                this.title_color = "#FFFFFF";

                this.onConfigure = function(info) {
                    let calc_size = this.computeSize ? this.computeSize() : [200, 100];
                    this.size = [
                        Math.max(calc_size[0], Number(this.size ? (this.size[0] || this.size["0"] || calc_size[0]) : calc_size[0])),
                        Math.max(calc_size[1], Number(this.size ? (this.size[1] || this.size["1"] || calc_size[1]) : calc_size[1]))
                    ];
                    if (this.widgets) {
                        for (let i = 0; i < this.widgets.length; ++i) {
                            let w = this.widgets[i];
                            if (w.property && this.properties[w.property] !== undefined) {
                                w.value = this.properties[w.property];
                            }
                        }
                    }
                    if (info.inputs) {
                        let current_inputs = this.inputs ? this.inputs.length : 0;
                        for (let i = current_inputs; i < info.inputs.length; ++i) {
                            this.addInput(info.inputs[i].name, info.inputs[i].type);
                        }
                    }
                };

                (definition.inputs || []).forEach((input_name, input_index) => {
                    let input_type = "data";
                    if (is_system) {
                        if (node_kind === "output" && input_index === 0) input_type = "loop";
                        else if (node_kind === "max_loop" && input_index === 0) input_type = "loop";
                        else if (node_kind === "set_vars" && input_index === 0) input_type = "loop";
                        else if (node_kind === "code_script" && input_index === 0) input_type = "loop";
                        else if (input_name === "Loop In" || input_name === "Loop / Domain" || input_name === "In (loop)" || input_name === "Loop") input_type = "loop";
                    }
                    this.addInput(input_name, input_type);
                });

                (definition.outputs || []).forEach((output_name, output_index) => {
                    let output_type = "data";
                    if (is_system && output_index === 0) {
                        if (node_kind === "main_loop") output_type = "loop";
                        else if (node_kind === "max_loop") output_type = "loop";
                        else if (node_kind === "set_vars") output_type = "loop";
                        else if (node_kind === "code_script") output_type = "loop";
                        else if (output_name === "Loop Out" || output_name === "Loop") output_type = "loop";
                    }
                    this.addOutput(output_name, output_type);
                });

                if (!is_system) {
                    this.addOutput("Data", "data");
                }
                const lc = window.PyxisUINodeLifecycle;
                const canonicalKey = (category && category !== 'Root') ? (category + '/' + (definition.name || node_name)) : (definition.name || node_name);
                const regEntry = (lc && typeof lc.getEntry === 'function') ? lc.getEntry(canonicalKey) : null;

                if (regEntry) {
                    if (regEntry.preloadWidgets) {
                        const allowCombo = regEntry.widgetTypes !== 'text';
                        (definition.widgets || []).forEach(widget => {
                            const property = widget.property;
                            const initialValue = this.properties[property] !== undefined ? this.properties[property] : (widget.default || '');
                            const callback = value => { this.properties[property] = value; };
                            let createdWidget = null;
                            if (allowCombo && widget.type === 'combo') {
                                createdWidget = this.addWidget('combo', widget.name, initialValue, callback, { values: widget.values || [] });
                            } else {
                                createdWidget = this.addWidget('text', widget.name, initialValue, callback);
                            }
                            if (createdWidget) createdWidget.property = property;
                        });
                    }
                    const setupHandler = window[regEntry.setupFn];
                    if (typeof setupHandler === 'function') {
                        setupHandler(this);
                    }
                } else {
                    (definition.widgets || []).forEach(widget => {
                        const property = widget.property;
                        const initialValue = this.properties[property] !== undefined ? this.properties[property] : (widget.default || '');
                        const callback = value => { this.properties[property] = value; };
                        let createdWidget = null;
                        if (widget.type === 'combo') {
                            createdWidget = this.addWidget('combo', widget.name, initialValue, callback, { values: widget.values || [] });
                        } else if (widget.type === 'toggle' || widget.type === 'checkbox') {
                            const boolVal = (initialValue === true || initialValue === 'true' || initialValue === '1' || initialValue === 1);
                            createdWidget = this.addWidget('toggle', widget.name, boolVal, callback);
                        } else if (widget.type === 'textarea') {
                            const btnName = widget.name ? ('Editar ' + widget.name) : 'Abrir Editor';
                            createdWidget = this.addWidget('button', btnName, null, () => openInlineMultilineEditor(this, property, widget.name));
                            this.onDblClick = function() { openInlineMultilineEditor(this, property, widget.name); return true; };
                            const oldDraw = this.onDrawForeground;
                            this.onDrawForeground = function(ctx) {
                                if (oldDraw) oldDraw.call(this, ctx);
                                if (this.flags && this.flags.collapsed) return;
                                const text = this.properties[property] || '';
                                if (!text.trim()) return;
                                ctx.fillStyle = '#a7f3d0';
                                ctx.font = '12px monospace';
                                const textLines = text.split('\n');
                                let y = 68;
                                for (let i = 0; i < textLines.length; i++) {
                                    if (y > this.size[1] - 10) { ctx.fillText('...', 14, y); break; }
                                    ctx.fillText(textLines[i], 14, y);
                                    y += 18;
                                }
                            };
                        } else {
                            createdWidget = this.addWidget('text', widget.name, initialValue, callback);
                            setupSingleLineTextWidget(this, createdWidget, widget.name, property);
                        }
                        if (createdWidget) createdWidget.property = property;
                    });
                }

                if (this.computeSize) {
                    const sz = this.computeSize();
                    if (regEntry && regEntry.minWidth > 0) {
                        sz[0] = Math.max(sz[0], regEntry.minWidth);
                    }
                    if (definition.properties && definition.properties.expandable && node_name !== 'Concatenate' && node_name !== 'Dynamic Format') {
                        sz[1] += 6;
                    }
                    this.size = sz;
                }
            };
        }

        const FALLBACK_SYSTEM_NODES = {
            "Audio": {
                "Modulator": {
                    "node_kind": "data",
                    "inputs": [
                        "Audio Path",
                        "Tag",
                        "Min Val",
                        "Max Val",
                        "Gain",
                        "Step ms",
                        "Smoothing",
                        "Start Time",
                        "End Time"
                    ],
                    "outputs": [
                        "Tags Out",
                        "Current Value",
                        "Values Array",
                        "Average RMS"
                    ],
                    "color": "#0284C7",
                    "properties": {
                        "audio_path": "",
                        "tag_name": "fscy",
                        "min_val": "100",
                        "max_val": "160",
                        "gain": "1.0",
                        "step_ms": "41.7",
                        "smoothing": "0.2",
                        "mode": "rms",
                        "min_hz": "20",
                        "max_hz": "250",
                        "start_time": "",
                        "end_time": ""
                    },
                    "widgets": []
                },
                "Waveform": {
                    "node_kind": "data",
                    "inputs": [
                        "Audio Path",
                        "Width",
                        "Height",
                        "Samples",
                        "Gain",
                        "Thickness",
                        "Scale",
                        "Smoothing",
                        "Start Time",
                        "End Time",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape Out",
                        "\\pos Tag",
                        "X Array",
                        "Y Array",
                        "Bands Array"
                    ],
                    "color": "#0284C7",
                    "properties": {
                        "audio_path": "",
                        "mode": "oscilloscope",
                        "width": "400",
                        "height": "60",
                        "samples": "32",
                        "gain": "1.0",
                        "thickness": "2",
                        "scale": "1.0",
                        "min_hz": "20",
                        "max_hz": "16000",
                        "smoothing": "0.2",
                        "start_time": "",
                        "end_time": "",
                        "anchor": "center"
                    },
                    "widgets": []
                }
            },
            "Basics": {
                "Builder": {
                    "node_kind": "data",
                    "inputs": [
                        "Tags",
                        "In1",
                        "In2"
                    ],
                    "outputs": [
                        "Return",
                        "Items Out"
                    ],
                    "color": "#4B4B4B",
                    "properties": {
                        "expandable": true,
                        "inject_r": true,
                        "mode": "text",
                        "sub_mode": "splitter",
                        "split_by": "syl",
                        "source": "active_unit",
                        "repeat": "2",
                        "custom_text": "",
                        "delim": ",",
                        "shape_layout": "auto",
                        "shape_split_mode": "subpaths"
                    },
                    "widgets": []
                },
                "Color Picker": {
                    "node_kind": "data",
                    "inputs": [],
                    "outputs": [
                        "Color List",
                        "ASS Color"
                    ],
                    "color": "#1A4A5F",
                    "properties": {
                        "colors": [
                            "#FFFFFF"
                        ],
                        "formats": [
                            "ASS"
                        ]
                    },
                    "widgets": []
                },
                "Concatenate": {
                    "node_kind": "data",
                    "inputs": [
                        "In1",
                        "In2"
                    ],
                    "outputs": [
                        "String"
                    ],
                    "color": "#4B4B4B",
                    "properties": {
                        "expandable": true,
                        "mode": "basic",
                        "separator": "nil"
                    },
                    "widgets": []
                },
                "Dynamic Format": {
                    "node_kind": "data",
                    "inputs": [
                        "In1"
                    ],
                    "outputs": [
                        "String"
                    ],
                    "color": "#4B4B4B",
                    "properties": {
                        "format": "%s",
                        "expandable": true
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Format",
                            "property": "format"
                        }
                    ]
                },
                "Math": {
                    "node_kind": "math",
                    "inputs": [
                        "In1",
                        "In2"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#0D9488",
                    "properties": {
                        "category": "basic",
                        "operation": "add",
                        "expandable": true,
                        "in1": "0",
                        "in2": "0"
                    },
                    "widgets": []
                },
                "MultiRandom": {
                    "node_kind": "data",
                    "inputs": [
                        "Min",
                        "Max",
                        "Step",
                        "Total (N)",
                        "Iterator"
                    ],
                    "outputs": [
                        "Data",
                        "Batch / List"
                    ],
                    "color": "#1A5F4C",
                    "properties": {
                        "mode": "R",
                        "min": "0",
                        "max": "100",
                        "step": "",
                        "options": "",
                        "counter": "",
                        "total": "1",
                        "iterator": ""
                    },
                    "widgets": []
                },
                "MultiTag": {
                    "node_kind": "tag_master",
                    "inputs": [
                        "X",
                        "Y"
                    ],
                    "outputs": [
                        "String"
                    ],
                    "color": "#2D5A7B",
                    "properties": {
                        "tag_type": "pos",
                        "x": "fx.pos_x",
                        "y": "fx.pos_y"
                    },
                    "widgets": []
                },
                "Number": {
                    "node_kind": "data",
                    "inputs": [],
                    "outputs": [
                        "Number"
                    ],
                    "color": "#1A5F4C",
                    "properties": {
                        "value": ""
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Value",
                            "property": "value"
                        }
                    ]
                },
                "Once": {
                    "node_kind": "data",
                    "inputs": [
                        "In"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#6366F1",
                    "properties": {
                        "mode": "line",
                        "iterator": "j"
                    },
                    "widgets": []
                },
                "Only": {
                    "node_kind": "data",
                    "inputs": [
                        "True",
                        "False"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#10B981",
                    "properties": {
                        "condition": "True",
                        "mode": "select"
                    },
                    "widgets": []
                },
                "String": {
                    "node_kind": "data",
                    "inputs": [],
                    "outputs": [
                        "String"
                    ],
                    "color": "#4B4B4B",
                    "properties": {
                        "value": ""
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Text",
                            "property": "value"
                        }
                    ]
                },
                "Text": {
                    "node_kind": "text",
                    "inputs": [
                        "Text"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "operation": "strip_tags"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Operation:",
                            "property": "operation",
                            "values": [
                                "strip_tags",
                                "uppercase",
                                "lowercase",
                                "clean_spaces",
                                "replace",
                                "substring",
                                "length",
                                "contains",
                                "kana",
                                "romaji_to_karaoke"
                            ]
                        }
                    ]
                }
            },
            "Functions": {
                "Animation": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape list",
                        "Step ms",
                        "Start Time",
                        "End Time",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape",
                        "Frame",
                        "Frames List"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "mode": "fbf",
                        "frames": "",
                        "step_ms": "41.7",
                        "start_time": "",
                        "end_time": "",
                        "alpha_tag": "\\alpha",
                        "order": "sequential",
                        "anchor": "relative",
                        "base": "0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "relative",
                                "center",
                                "origin"
                            ]
                        }
                    ]
                },
                "Bezier Curve": {
                    "node_kind": "data",
                    "inputs": [
                        "Origin",
                        "P0",
                        "P1",
                        "P2",
                        "P3",
                        "t",
                        "Subdivs",
                        "Shape",
                        "Points",
                        "Trajectory Mode",
                        "Dist Range",
                        "Seed",
                        "Loops"
                    ],
                    "outputs": [
                        "\\pos",
                        "X",
                        "Y",
                        "Tan",
                        "Norm",
                        "Spline",
                        "Spline L",
                        "Spline R"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "p0": "0,0",
                        "p1": "50,100",
                        "p2": "150,100",
                        "p3": "200,0",
                        "t": "0.5",
                        "subdivs": "100",
                        "mode": "cubic_2d",
                        "shape": "",
                        "points": "0,0; 50,100; 150,100; 200,0",
                        "origin": "",
                        "traj_mode": "free_wander",
                        "dist_range": "50,120",
                        "seed": "1",
                        "loops": "8"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "cubic_2d",
                                "quadratic_2d",
                                "n_degree",
                                "constant_speed",
                                "shape_contour",
                                "subdivide",
                                "trajectory"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Origin:",
                            "property": "origin"
                        },
                        {
                            "type": "text",
                            "name": "P0:",
                            "property": "p0"
                        },
                        {
                            "type": "text",
                            "name": "P1:",
                            "property": "p1"
                        },
                        {
                            "type": "text",
                            "name": "P2:",
                            "property": "p2"
                        },
                        {
                            "type": "text",
                            "name": "P3:",
                            "property": "p3"
                        },
                        {
                            "type": "text",
                            "name": "t:",
                            "property": "t"
                        },
                        {
                            "type": "text",
                            "name": "Subdivs:",
                            "property": "subdivs"
                        },
                        {
                            "type": "text",
                            "name": "Shape:",
                            "property": "shape"
                        },
                        {
                            "type": "text",
                            "name": "Points:",
                            "property": "points"
                        },
                        {
                            "type": "combo",
                            "name": "Trajectory Mode:",
                            "property": "traj_mode",
                            "values": [
                                "free_wander",
                                "bounded",
                                "closed_loop"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Dist Range:",
                            "property": "dist_range"
                        },
                        {
                            "type": "text",
                            "name": "Seed:",
                            "property": "seed"
                        },
                        {
                            "type": "text",
                            "name": "Loops:",
                            "property": "loops"
                        }
                    ]
                },
                "Clip Gradient": {
                    "node_kind": "data",
                    "inputs": [
                        "Cols",
                        "Rows",
                        "Angle",
                        "Overlap",
                        "Order"
                    ],
                    "outputs": [
                        "Output",
                        "Progress (0-1)",
                        "Index",
                        "Total",
                        "Col",
                        "Row"
                    ],
                    "color": "#5B2C6F",
                    "properties": {
                        "cols": "5",
                        "rows": "1",
                        "angle": "0",
                        "padding": "0",
                        "pad_top": "0",
                        "pad_bottom": "0",
                        "pad_left": "0",
                        "pad_right": "0",
                        "overlap": "0.5",
                        "order": "79",
                        "out_mode": "clip"
                    },
                    "widgets": []
                },
                "Color Gradient": {
                    "node_kind": "data",
                    "inputs": [
                        "Progress (0-1)",
                        "Color List",
                        "Total (N)",
                        "Accel"
                    ],
                    "outputs": [
                        "ASS Color",
                        "Color List",
                        "Tags"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "prog": "char.i / char.n",
                        "colors_str": "#95E648,#3E750C,#ED38CA",
                        "total": "1",
                        "accel": "1.0",
                        "tag_type": "\\1c"
                    },
                    "widgets": []
                },
                "Colorset": {
                    "node_kind": "data",
                    "inputs": [
                        "Color 1"
                    ],
                    "outputs": [
                        "ASS Color",
                        "Tags"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "tag_type": "\\1c",
                        "stops": [
                            {
                                "color": "#FFFFFF",
                                "time": "",
                                "smooth": ""
                            }
                        ]
                    },
                    "widgets": []
                },
                "Conditioner": {
                    "node_kind": "data",
                    "inputs": [
                        "Condition",
                        "If True",
                        "If False"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "condition": "True",
                        "if_true": "",
                        "if_false": ""
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Condition",
                            "property": "condition"
                        },
                        {
                            "type": "text",
                            "name": "If True",
                            "property": "if_true"
                        },
                        {
                            "type": "text",
                            "name": "If False",
                            "property": "if_false"
                        }
                    ]
                },
                "Glitter": {
                    "node_kind": "data",
                    "inputs": [
                        "Start Time",
                        "End Time",
                        "Density",
                        "In 1"
                    ],
                    "outputs": [
                        "List",
                        "TAG 1"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "expandable": true,
                        "start_time": "0",
                        "end_time": "fx.dur",
                        "density": "1.0",
                        "mode": "flashes",
                        "seed": "0",
                        "tags": [
                            "\\fscx"
                        ],
                        "mins": [
                            "150"
                        ],
                        "maxs": [
                            "250"
                        ]
                    },
                    "widgets": []
                },
                "IMG to pixels": {
                    "node_kind": "data",
                    "inputs": [
                        "Image Path",
                        "Particle",
                        "Frame",
                        "Step",
                        "Alpha",
                        "Scale",
                        "Anchor",
                        "Order"
                    ],
                    "outputs": [
                        "Shp Out",
                        "Color Arr",
                        "\\pos Tag",
                        "X Arr",
                        "Y Arr",
                        "Total",
                        "Pixels Array"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "image_path": "",
                        "particle_shape": "",
                        "frame_idx": "1",
                        "frame": "1",
                        "step": "2",
                        "alpha_threshold": "128",
                        "scale": "1.0",
                        "anchor": "center",
                        "order": "79"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "topleft",
                                "topright",
                                "bottomleft",
                                "bottomright"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Order:",
                            "property": "order",
                            "values": [
                                "79",
                                "97",
                                "13",
                                "31",
                                "71",
                                "17",
                                "93",
                                "39",
                                "5",
                                "-5",
                                "cw",
                                "ccw",
                                "rand"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Particle:",
                            "property": "particle_shape"
                        },
                        {
                            "type": "text",
                            "name": "Image Path:",
                            "property": "image_path"
                        },
                        {
                            "type": "text",
                            "name": "Frame:",
                            "property": "frame_idx"
                        },
                        {
                            "type": "text",
                            "name": "Step:",
                            "property": "step"
                        },
                        {
                            "type": "text",
                            "name": "Alpha:",
                            "property": "alpha_threshold"
                        },
                        {
                            "type": "text",
                            "name": "Scale:",
                            "property": "scale"
                        }
                    ]
                },
                "Interpolator": {
                    "node_kind": "data",
                    "inputs": [
                        "Iterator",
                        "Total",
                        "Accel",
                        "V1",
                        "V2"
                    ],
                    "outputs": [
                        "Data",
                        "Batch / List"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "iterator": "i",
                        "total": "N",
                        "accel": "1.0",
                        "v1": "0",
                        "v2": "1"
                    },
                    "widgets": []
                },
                "Move by Return": {
                    "node_kind": "data",
                    "inputs": [
                        "Text",
                        "Path / List",
                        "Start Time",
                        "Step / Points",
                        "\\t 1"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "mode": "advanced",
                        "input_interpret": "trajectory",
                        "path_sample_mode": "step",
                        "order": "normal",
                        "text": "",
                        "path_data": "",
                        "sample_value": "0",
                        "start_time": "0",
                        "t1_list": [
                            "0"
                        ],
                        "t2_list": [
                            "fx.dur"
                        ],
                        "accel_list": [
                            "1.0"
                        ],
                        "extra_tags_list": [
                            ""
                        ],
                        "dx": "10.0",
                        "dy": "10.0",
                        "dur": "50",
                        "seed": "0",
                        "t1": "0",
                        "t2": "fx.dur",
                        "accel": "1.0",
                        "extra_tags": "",
                        "close_path": false
                    },
                    "widgets": []
                },
                "Move by Shadtrick": {
                    "node_kind": "data",
                    "inputs": [
                        "Tags",
                        "Path / List",
                        "Min Shad",
                        "Start Time",
                        "Step / Points",
                        "\\t 1"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "mode": "trajectory",
                        "input_interpret": "trajectory",
                        "path_sample_mode": "step",
                        "order": "normal",
                        "tags": "",
                        "path_data": "",
                        "min_shad": "0.01",
                        "sample_value": "0",
                        "start_time": "0",
                        "t1_list": [
                            "0"
                        ],
                        "t2_list": [
                            "fx.dur"
                        ],
                        "accel_list": [
                            "1.0"
                        ],
                        "extra_tags_list": [
                            ""
                        ],
                        "dx": "10.0",
                        "dy": "10.0",
                        "dur": "50",
                        "seed": "0",
                        "t1": "0",
                        "t2": "fx.dur",
                        "accel": "1.0",
                        "extra_tags": "",
                        "close_path": false
                    },
                    "widgets": []
                },
                "Move by Tags": {
                    "node_kind": "data",
                    "inputs": [
                        "Tags",
                        "Path / List",
                        "Start Time",
                        "Step / Points",
                        "\\t 1"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "mode": "trajectory",
                        "input_interpret": "trajectory",
                        "path_sample_mode": "step",
                        "order": "normal",
                        "tags": "",
                        "path_data": "",
                        "sample_value": "0",
                        "start_time": "0",
                        "t1_list": [
                            "0"
                        ],
                        "t2_list": [
                            "fx.dur"
                        ],
                        "accel_list": [
                            "1.0"
                        ],
                        "extra_tags_list": [
                            ""
                        ],
                        "dx": "10.0",
                        "dy": "10.0",
                        "dur": "50",
                        "seed": "0",
                        "t1": "0",
                        "t2": "fx.dur",
                        "accel": "1.0",
                        "extra_tags": "",
                        "close_path": false
                    },
                    "widgets": []
                },
                "Particles": {
                    "node_kind": "data",
                    "inputs": [
                        "Path / Origin",
                        "Particle",
                        "Density",
                        "RedrawDist",
                        "Seed",
                        "Scale",
                        "Anchor",
                        "Order"
                    ],
                    "outputs": [
                        "Shp Out",
                        "\\pos Tag",
                        "X Arr",
                        "Y Arr",
                        "Total"
                    ],
                    "color": "#8B5CF6",
                    "properties": {
                        "shape": "",
                        "particle_shape": "",
                        "density": "5.0",
                        "redraw_dist": "0",
                        "seed": "0",
                        "scale": "1.0",
                        "mode": "outline",
                        "anchor": "pieces",
                        "order": "79",
                        "close_path": false,
                        "outer_only": false
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "outline",
                                "inner_fill"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Particle:",
                            "property": "particle_shape"
                        },
                        {
                            "type": "text",
                            "name": "Density:",
                            "property": "density"
                        },
                        {
                            "type": "text",
                            "name": "RedrawDist:",
                            "property": "redraw_dist"
                        },
                        {
                            "type": "text",
                            "name": "Seed:",
                            "property": "seed"
                        },
                        {
                            "type": "text",
                            "name": "Scale:",
                            "property": "scale"
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "pieces",
                                "relative",
                                "relative2",
                                "parent_org",
                                "pos",
                                "absolute"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Order:",
                            "property": "order",
                            "values": [
                                "79",
                                "97",
                                "13",
                                "31",
                                "71",
                                "17",
                                "93",
                                "39",
                                "5",
                                "-5",
                                "cw",
                                "ccw",
                                "rand",
                                "path",
                                "path_inv"
                            ]
                        },
                        {
                            "type": "toggle",
                            "name": "Close Path",
                            "property": "close_path",
                            "default": false
                        },
                        {
                            "type": "toggle",
                            "name": "Ignore Holes",
                            "property": "outer_only",
                            "default": false
                        }
                    ]
                },
                "Polar to Cartesian": {
                    "node_kind": "data",
                    "inputs": [
                        "Origin X",
                        "Origin Y",
                        "Angle (°)",
                        "Radius"
                    ],
                    "outputs": [
                        "\\pos Tag",
                        "X",
                        "Y",
                        "dX",
                        "dY"
                    ],
                    "color": "#1A5F4C",
                    "properties": {
                        "x": "0",
                        "y": "0",
                        "angle": "0",
                        "radius": "100"
                    },
                    "widgets": []
                },
                "Tag Manipulator": {
                    "node_kind": "data",
                    "inputs": [
                        "Tags In",
                        "Target Tag"
                    ],
                    "outputs": [
                        "Tags Out",
                        "Value",
                        "Raw String"
                    ],
                    "color": "#1D4ED8",
                    "properties": {
                        "mode": "invert",
                        "tags": "",
                        "target_tag": "frz"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "invert",
                                "reset",
                                "extractor"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Tags In:",
                            "property": "tags"
                        },
                        {
                            "type": "text",
                            "name": "Target Tag:",
                            "property": "target_tag"
                        }
                    ]
                },
                "Tag Oscillator": {
                    "node_kind": "data",
                    "inputs": [
                        "Start Time",
                        "End Time",
                        "Tags",
                        "Custom Trans In Mid",
                        "Step (ms)",
                        "Trans (ms)",
                        "Duty Cycle",
                        "Accel",
                        "Dilate Step",
                        "Dilate Trans",
                        "Seq Offset",
                        "Rhythm Pattern"
                    ],
                    "outputs": [
                        "Tag Out",
                        "Current Val",
                        "Keyframes",
                        "Values"
                    ],
                    "color": "#1D4ED8",
                    "properties": {
                        "start_time": "",
                        "end_time": "",
                        "step_ms": "200.0",
                        "trans_ms": "",
                        "duty_cycle": "",
                        "tags": "\\frz30\\fry20,\\frz-20\\fry-20",
                        "accel": "1.0",
                        "dilat_step_ms": "0.0",
                        "dilat_trans_ms": "0.0",
                        "offset_seq_ms": "0.0",
                        "custom_trans_in_mid": "",
                        "rhythm_pattern": "",
                        "mode": "wave",
                        "order_mode": "sequential"
                    },
                    "widgets": []
                },
                "Text on Path": {
                    "node_kind": "data",
                    "inputs": [
                        "Path / Shape",
                        "Offset",
                        "Extra Angle",
                        "Subdivs"
                    ],
                    "outputs": [
                        "Tag Out",
                        "\\pos Tag",
                        "Angle (\\frz)",
                        "X",
                        "Y",
                        "Length"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "shape": "",
                        "mode": "center",
                        "offset": "0",
                        "extra_angle": "0",
                        "subdivs": "30"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "center",
                                "left",
                                "right",
                                "justified",
                                "animated"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Offset:",
                            "property": "offset"
                        },
                        {
                            "type": "text",
                            "name": "Extra Angle:",
                            "property": "extra_angle"
                        },
                        {
                            "type": "text",
                            "name": "Subdivs:",
                            "property": "subdivs"
                        }
                    ]
                },
                "Text to Shape": {
                    "node_kind": "data",
                    "inputs": [
                        "Text",
                        "Font",
                        "Size",
                        "Scale"
                    ],
                    "outputs": [
                        "Shape Out",
                        "Width",
                        "Height"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "text": "",
                        "font_name": "",
                        "font_size": "",
                        "scale": ""
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Text:",
                            "property": "text"
                        },
                        {
                            "type": "text",
                            "name": "Font:",
                            "property": "font_name"
                        },
                        {
                            "type": "text",
                            "name": "Size:",
                            "property": "font_size"
                        },
                        {
                            "type": "text",
                            "name": "Scale:",
                            "property": "scale"
                        }
                    ]
                }
            },
            "Loops": {
                "Main Loop": {
                    "node_kind": "main_loop",
                    "inputs": [],
                    "outputs": [
                        "Loop",
                        "Iterator (i)",
                        "Total (N)"
                    ],
                    "color": "#1E5F3A",
                    "properties": {
                        "iterator": "syl",
                        "blank_mode": "no_blank",
                        "preserve_tags": true
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Iterator:",
                            "property": "iterator",
                            "values": [
                                "syl",
                                "char",
                                "word",
                                "line"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Blank Mode:",
                            "property": "blank_mode",
                            "values": [
                                "no_blank",
                                "with_blanks"
                            ]
                        },
                        {
                            "type": "toggle",
                            "name": "Preserve Tags",
                            "property": "preserve_tags",
                            "default": true
                        }
                    ]
                },
                "MaxLoop": {
                    "node_kind": "max_loop",
                    "inputs": [
                        "Loop In",
                        "Start",
                        "End"
                    ],
                    "outputs": [
                        "Loop Out",
                        "Counter",
                        "Total"
                    ],
                    "color": "#8A2BE2",
                    "properties": {
                        "mode": "normal",
                        "iterations": "3",
                        "step_ms": "41.7",
                        "start_time": "start_time",
                        "end_time": "end_time",
                        "var_name": "j"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "normal",
                                "fbf"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Iterations (N)",
                            "property": "iterations"
                        },
                        {
                            "type": "text",
                            "name": "Step (ms)",
                            "property": "step_ms"
                        },
                        {
                            "type": "text",
                            "name": "Start",
                            "property": "start_time"
                        },
                        {
                            "type": "text",
                            "name": "End",
                            "property": "end_time"
                        },
                        {
                            "type": "text",
                            "name": "Var Name (j)",
                            "property": "var_name"
                        }
                    ]
                },
                "Module": {
                    "node_kind": "data",
                    "inputs": [
                        "Iterator (i)",
                        "Total (N)",
                        "Sub-step (m)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#1E5F3A",
                    "properties": {
                        "iter": "i",
                        "total": "N",
                        "sub_m": "0"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Iterator (i)",
                            "property": "iter"
                        },
                        {
                            "type": "text",
                            "name": "Total (N)",
                            "property": "total"
                        },
                        {
                            "type": "text",
                            "name": "Sub-step (m)",
                            "property": "sub_m"
                        }
                    ]
                }
            },
            "Shape": {
                "Array": {
                    "node_kind": "data",
                    "inputs": [
                        "Particle",
                        "Cols",
                        "Rows",
                        "Spacing X",
                        "Spacing Y",
                        "Scale",
                        "Factor (t)",
                        "Anchor",
                        "Order",
                        "Tags"
                    ],
                    "outputs": [
                        "Shape",
                        "\\pos Tag",
                        "X",
                        "Y",
                        "Angle (\\frz)",
                        "Index (a_i)",
                        "Total (a_n)",
                        "Col / Ring",
                        "Row / IdxRing"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "grid",
                        "out_mode": "loops",
                        "anchor": "pieces",
                        "order": "79",
                        "scale": "1.0",
                        "t": "1.0",
                        "cols": "5",
                        "rows": "3",
                        "spacing_x": "0",
                        "spacing_y": "0",
                        "explosion": "0",
                        "tags": ""
                    },
                    "widgets": []
                },
                "Clipper": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape A",
                        "Shape B",
                        "Mode",
                        "Delta (px)",
                        "Subj Fill",
                        "Clip Fill",
                        "Join Mode",
                        "End Mode",
                        "Miter Limit",
                        "Post-Offset",
                        "Clean Dist",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape Out",
                        "Out List",
                        "BBox Data"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "difference",
                        "shape_a": "",
                        "shape_b": "",
                        "delta": "0.0",
                        "post_offset": "",
                        "subj_fill": "evenodd",
                        "clip_fill": "evenodd",
                        "join_type": "round",
                        "end_type": "closed_polygon",
                        "miter_limit": "2.0",
                        "arc_tolerance": "0.25",
                        "clean_dist": "0.0",
                        "strictly_simple": "0",
                        "reverse_subj": "0",
                        "reverse_clip": "0",
                        "anchor": "relative",
                        "out_mode": "shape",
                        "scale": "10000.0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "difference",
                                "intersection",
                                "union",
                                "xor",
                                "offset",
                                "minkowski_sum",
                                "minkowski_diff"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Shape A (Subject):",
                            "property": "shape_a",
                            "default": ""
                        },
                        {
                            "type": "text",
                            "name": "Shape B (Clip):",
                            "property": "shape_b",
                            "default": ""
                        },
                        {
                            "type": "text",
                            "name": "Delta (px):",
                            "property": "delta",
                            "default": "0.0"
                        },
                        {
                            "type": "combo",
                            "name": "Subj Fill:",
                            "property": "subj_fill",
                            "values": [
                                "evenodd",
                                "nonzero",
                                "positive",
                                "negative"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Clip Fill:",
                            "property": "clip_fill",
                            "values": [
                                "evenodd",
                                "nonzero",
                                "positive",
                                "negative"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Join Mode:",
                            "property": "join_type",
                            "values": [
                                "round",
                                "miter",
                                "square"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "End Mode:",
                            "property": "end_type",
                            "values": [
                                "closed_polygon",
                                "closed_line",
                                "open_round",
                                "open_square",
                                "open_butt"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Miter Limit:",
                            "property": "miter_limit",
                            "default": "2.0"
                        },
                        {
                            "type": "text",
                            "name": "Post-Offset:",
                            "property": "post_offset",
                            "default": ""
                        },
                        {
                            "type": "text",
                            "name": "Clean Dist:",
                            "property": "clean_dist",
                            "default": "0.0"
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Out Mode:",
                            "property": "out_mode",
                            "values": [
                                "shape",
                                "clip",
                                "iclip"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Strictly Simple:",
                            "property": "strictly_simple",
                            "values": [
                                "0",
                                "1"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Reverse Subj:",
                            "property": "reverse_subj",
                            "values": [
                                "0",
                                "1"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Reverse Clip:",
                            "property": "reverse_clip",
                            "values": [
                                "0",
                                "1"
                            ]
                        }
                    ]
                },
                "Concentric Borders": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Base Mode",
                        "Max Rings",
                        "Separation",
                        "Overlap",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape",
                        "\\pos",
                        "Index",
                        "Total"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "shape": "",
                        "mode": "hollow",
                        "loop_count": "5",
                        "separation": "5",
                        "overlap": "0.5",
                        "out_mode": "shape",
                        "anchor": "relative"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Base Mode:",
                            "property": "mode",
                            "values": [
                                "hollow",
                                "solid"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Output Mode:",
                            "property": "out_mode",
                            "values": [
                                "shape",
                                "clip",
                                "iclip"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "relative",
                                "relative2",
                                "pieces",
                                "parent_org",
                                "pos",
                                "absolute"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Max Rings:",
                            "property": "loop_count",
                            "default": "5"
                        },
                        {
                            "type": "text",
                            "name": "Separation:",
                            "property": "separation",
                            "default": "5"
                        },
                        {
                            "type": "text",
                            "name": "Overlap:",
                            "property": "overlap",
                            "default": "0.5"
                        }
                    ]
                },
                "Filter": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Expr X",
                        "Expr Y",
                        "Factor (t)",
                        "Subdivs"
                    ],
                    "outputs": [
                        "Shape"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "vertices",
                        "expr_x": "x",
                        "expr_y": "y",
                        "t": "1.0",
                        "subdivs": "0",
                        "anchor": "center"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "vertices",
                                "group",
                                "noise"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Expr X:",
                            "property": "expr_x",
                            "default": "x"
                        },
                        {
                            "type": "text",
                            "name": "Expr Y:",
                            "property": "expr_y",
                            "default": "y"
                        },
                        {
                            "type": "text",
                            "name": "Factor (t):",
                            "property": "t",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Subdivs:",
                            "property": "subdivs",
                            "default": "0"
                        }
                    ]
                },
                "IMG to Shape": {
                    "node_kind": "data",
                    "inputs": [
                        "Image Path",
                        "Frame (j)",
                        "Threshold",
                        "Tolerance",
                        "Smoothing",
                        "Optimization",
                        "Scale Out",
                        "Width Out",
                        "Height Out",
                        "Offset X",
                        "Offset Y",
                        "Image Scale",
                        "Binarize Mode"
                    ],
                    "outputs": [
                        "Shape Out",
                        "Width",
                        "Height",
                        "Points",
                        "Shapes Array",
                        "Total Frames"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "image_path": "",
                        "frame_idx": "1",
                        "threshold": "128",
                        "tolerance": "1.0",
                        "alphamax": "1.0",
                        "opttoler": "0.2",
                        "out_scale": "1.0",
                        "out_w": "0.0",
                        "out_h": "0.0",
                        "offset_x": "0.0",
                        "offset_y": "0.0",
                        "img_scale": "1.0",
                        "bin_mode": "luminance",
                        "mode": "potrace",
                        "anchor": "center",
                        "invert": "normal",
                        "invert_img": "normal"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Image Path:",
                            "property": "image_path",
                            "default": ""
                        },
                        {
                            "type": "text",
                            "name": "Frame (j):",
                            "property": "frame_idx",
                            "default": "1"
                        },
                        {
                            "type": "text",
                            "name": "Threshold:",
                            "property": "threshold",
                            "default": "128"
                        },
                        {
                            "type": "text",
                            "name": "Tolerance:",
                            "property": "tolerance",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Smoothing:",
                            "property": "alphamax",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Optimization:",
                            "property": "opttoler",
                            "default": "0.2"
                        },
                        {
                            "type": "text",
                            "name": "Scale Out:",
                            "property": "out_scale",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Width Out:",
                            "property": "out_w",
                            "default": "0.0"
                        },
                        {
                            "type": "text",
                            "name": "Height Out:",
                            "property": "out_h",
                            "default": "0.0"
                        },
                        {
                            "type": "text",
                            "name": "Offset X:",
                            "property": "offset_x",
                            "default": "0.0"
                        },
                        {
                            "type": "text",
                            "name": "Offset Y:",
                            "property": "offset_y",
                            "default": "0.0"
                        },
                        {
                            "type": "text",
                            "name": "Image Scale:",
                            "property": "img_scale",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Binarize Mode:",
                            "property": "bin_mode",
                            "default": "luminance"
                        }
                    ]
                },
                "Library": {
                    "node_kind": "data",
                    "inputs": [],
                    "outputs": [
                        "Shape"
                    ],
                    "color": "#105A8C",
                    "properties": {
                        "category": "shapes",
                        "shape": "circle"
                    },
                    "widgets": []
                },
                "Manipulator": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Factor (t)",
                        "Scale X",
                        "Scale Y",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "scale",
                        "anchor": "center",
                        "axis": "none",
                        "t": "1.0",
                        "scale_x": "100",
                        "scale_y": "100",
                        "angle": "0",
                        "skew_x": "0",
                        "skew_y": "0",
                        "density": "0.0",
                        "offset_border": "0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "scale",
                                "rotate",
                                "reflect",
                                "redraw",
                                "deform",
                                "position",
                                "borders",
                                "matrix"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Axis:",
                            "property": "axis",
                            "values": [
                                "none",
                                "x",
                                "y",
                                "xy"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Factor (t):",
                            "property": "t",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Scale X:",
                            "property": "scale_x",
                            "default": "100"
                        },
                        {
                            "type": "text",
                            "name": "Scale Y:",
                            "property": "scale_y",
                            "default": "100"
                        },
                        {
                            "type": "text",
                            "name": "Angle:",
                            "property": "angle",
                            "default": "0"
                        },
                        {
                            "type": "text",
                            "name": "Offset Border:",
                            "property": "offset_border",
                            "default": "0"
                        }
                    ]
                },
                "Multi": {
                    "node_kind": "data",
                    "inputs": [
                        "Mode",
                        "Size",
                        "Px Pattern",
                        "Separation",
                        "Factor (t)",
                        "Anchor",
                        "Order",
                        "Tags"
                    ],
                    "outputs": [
                        "Shape"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "concentric_squares",
                        "size": "100.0",
                        "width": "70.0",
                        "height": "50.0",
                        "anchor": "center",
                        "order": "normal",
                        "px": "4",
                        "space": "0.0",
                        "separation": "0.0",
                        "angle": "0.0",
                        "t": "1.0",
                        "tags": "",
                        "loop_mode": "shape",
                        "out_mode": "shape"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "concentric_squares",
                                "multi_shape_mosaic",
                                "concentric_rings",
                                "honeycomb",
                                "pixel_art"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Order:",
                            "property": "order",
                            "values": [
                                "normal",
                                "invert",
                                "5",
                                "-5",
                                "odd_even",
                                "rand",
                                "cw",
                                "ccw",
                                "79",
                                "31"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Size:",
                            "property": "size",
                            "default": "100.0"
                        },
                        {
                            "type": "text",
                            "name": "Width:",
                            "property": "width",
                            "default": "70.0"
                        },
                        {
                            "type": "text",
                            "name": "Height:",
                            "property": "height",
                            "default": "50.0"
                        },
                        {
                            "type": "text",
                            "name": "Px Pattern:",
                            "property": "px",
                            "default": "4"
                        },
                        {
                            "type": "text",
                            "name": "Separation:",
                            "property": "separation",
                            "default": "0.0"
                        },
                        {
                            "type": "text",
                            "name": "Factor (t):",
                            "property": "t",
                            "default": "1.0"
                        }
                    ]
                },
                "Reveal": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Progress (t)",
                        "Angle",
                        "Edge Style",
                        "Order",
                        "Anchor",
                        "Output Type",
                        "Action"
                    ],
                    "outputs": [
                        "Output",
                        "Mask Shape",
                        "Edge Path"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "wipe",
                        "shape": "",
                        "guide_path": "",
                        "iris_shape": "",
                        "progress": "1.0",
                        "angle": "0",
                        "edge_style": "clean",
                        "amplitude": "12",
                        "frequency": "0.08",
                        "subdivs": "0",
                        "slats": "6",
                        "stagger": "0.35",
                        "drops": "8",
                        "cols": "12",
                        "rows": "8",
                        "bias": "0.4",
                        "dot_shape": "circle",
                        "cells": "24",
                        "brush_width": "24",
                        "order": "normal",
                        "island_mode": "step",
                        "seed": "1",
                        "anchor": "center",
                        "out_mode": "clip",
                        "action": "draw",
                        "path_mode": "onepath",
                        "subpath_offset": "0"
                    },
                    "widgets": []
                },
                "Slicer": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape",
                        "Cols",
                        "Rows",
                        "Size X",
                        "Size Y",
                        "Scale X",
                        "Scale Y",
                        "Off X",
                        "Off Y",
                        "Angle",
                        "Bleed",
                        "Accel",
                        "Text Scale",
                        "Pre-Offset",
                        "Anchor",
                        "Output Type",
                        "Order"
                    ],
                    "outputs": [
                        "Piece",
                        "X",
                        "Y",
                        "Col",
                        "Row"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "grid",
                        "out_mode": "shape",
                        "anchor": "pieces",
                        "order": "79",
                        "overlap": "0",
                        "accel": "1.0",
                        "cols": "2",
                        "rows": "2",
                        "size_x": "20",
                        "size_y": "20",
                        "scale_x": "1.0",
                        "scale_y": "1.0",
                        "offset_x": "0",
                        "offset_y": "0",
                        "angle": "0",
                        "text_scale": "1.0",
                        "pre_offset": "0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "grid",
                                "hex",
                                "tri",
                                "diamond",
                                "rings",
                                "voronoi",
                                "delaunay",
                                "brick",
                                "jigsaw",
                                "circuit",
                                "kagome",
                                "cubes",
                                "herringbone",
                                "mondrian",
                                "truchet",
                                "scallop",
                                "ashlar",
                                "bezier",
                                "octagon",
                                "rays",
                                "web",
                                "quad",
                                "modular"
                            ]
                        }
                    ]
                },
                "Stroke": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Width (px)"
                    ],
                    "outputs": [
                        "Shape Out",
                        "Width"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "width": "4.0",
                        "join_mode": "round",
                        "cap_mode": "bezier",
                        "miter_limit": "2.0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Join Mode:",
                            "property": "join_mode",
                            "values": [
                                "round",
                                "miter",
                                "bevel"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Cap Mode:",
                            "property": "cap_mode",
                            "values": [
                                "round",
                                "square",
                                "flat",
                                "bezier"
                            ]
                        }
                    ]
                },
                "Transform": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Factor (t)",
                        "Ratio",
                        "Anchor"
                    ],
                    "outputs": [
                        "Shape"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "inflate",
                        "anchor": "center",
                        "axis": "x",
                        "t": "1.0",
                        "ratio": "1.0",
                        "inflate_mode": "circle",
                        "interp_mode": "linear"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "inflate",
                                "skew",
                                "round_corners",
                                "flexor",
                                "distort",
                                "distort2",
                                "distort3"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "center",
                                "origin",
                                "relative",
                                "absolute"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Axis:",
                            "property": "axis",
                            "values": [
                                "x",
                                "y"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Inflate Mode:",
                            "property": "inflate_mode",
                            "values": [
                                "circle",
                                "ellipse"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Factor (t):",
                            "property": "t",
                            "default": "1.0"
                        },
                        {
                            "type": "text",
                            "name": "Ratio:",
                            "property": "ratio",
                            "default": "1.0"
                        }
                    ]
                },
                "Union & Divide": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape In",
                        "Fill Rule",
                        "Auto-Intersect",
                        "Anchor",
                        "Order"
                    ],
                    "outputs": [
                        "Shape Out",
                        "Out List",
                        "BBox Data"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "mode": "divide",
                        "fill_type": "evenodd",
                        "clean_self_intersect": "1",
                        "anchor": "pieces",
                        "order": "79",
                        "shape": "",
                        "shape_b": ""
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "divide",
                                "union",
                                "subpaths"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Fill Rule:",
                            "property": "fill_type",
                            "values": [
                                "evenodd",
                                "nonzero",
                                "positive",
                                "negative"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Anchor:",
                            "property": "anchor",
                            "values": [
                                "pieces",
                                "relative",
                                "relative2",
                                "parent_org",
                                "pos",
                                "absolute",
                                "center",
                                "origin"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Order:",
                            "property": "order",
                            "values": [
                                "79",
                                "97",
                                "13",
                                "31",
                                "71",
                                "17",
                                "93",
                                "39",
                                "5",
                                "-5",
                                "cw",
                                "ccw",
                                "rand",
                                "path",
                                "path_inv"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Auto-Intersect:",
                            "property": "clean_self_intersect",
                            "default": "1"
                        }
                    ]
                },
                "Walker": {
                    "node_kind": "data",
                    "inputs": [
                        "Shape / Text",
                        "Progress (t)",
                        "Start (t)",
                        "Subdivs"
                    ],
                    "outputs": [
                        "Shape Out",
                        "\\pos Tag",
                        "Angle (\\frz)",
                        "Length",
                        "Tip X",
                        "Tip Y"
                    ],
                    "color": "#0F766E",
                    "properties": {
                        "progress": "1.0",
                        "start_t": "0.0",
                        "mode": "global",
                        "invert": "normal",
                        "subdivs": "30",
                        "close_path": false
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "global",
                                "piece"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Invert:",
                            "property": "invert",
                            "values": [
                                "normal",
                                "inverted"
                            ]
                        },
                        {
                            "type": "toggle",
                            "name": "Close Path",
                            "property": "close_path",
                            "default": false
                        }
                    ]
                }
            },
            "System": {
                "Benchmark Math": {
                    "node_kind": "data",
                    "inputs": [
                        "Iterations"
                    ],
                    "outputs": [
                        "Out",
                        "Time ms"
                    ],
                    "color": "#D97706",
                    "properties": {
                        "iterations": "10000",
                        "complexity": "Heavy Math (Trig + Sqrt)"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Complexity",
                            "property": "complexity",
                            "values": [
                                "Heavy Math (Trig + Sqrt)",
                                "Prime Sieve",
                                "Matrix Mult"
                            ]
                        }
                    ]
                },
                "Output": {
                    "node_kind": "output",
                    "inputs": [
                        "Loop / Domain",
                        "Layer",
                        "Start Time",
                        "End Time",
                        "Tags",
                        "Return",
                        "Queue ID",
                        "Queue Order"
                    ],
                    "outputs": [
                        "Preview"
                    ],
                    "color": "#8B0000",
                    "properties": {
                        "apply_to": "Sel. Lines",
                        "queue_id": "",
                        "queue_order": "",
                        "origin_align": 5,
                        "enabled": true,
                        "tree_folded": false
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Apply to:",
                            "property": "apply_to",
                            "values": [
                                "Sel. Lines",
                                "Selected Lines",
                                "Style Lines",
                                "All Lines"
                            ]
                        }
                    ]
                },
                "Previewer": {
                    "node_kind": "preview",
                    "inputs": [
                        "Output"
                    ],
                    "outputs": [],
                    "color": "#2563EB",
                    "properties": {
                        "output_ids": "",
                        "render_mode": "typesetting",
                        "disabled_outputs": []
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Output IDs",
                            "property": "output_ids"
                        }
                    ]
                },
                "Script Code": {
                    "node_kind": "step",
                    "inputs": [
                        "Loop In",
                        "In1",
                        "In2"
                    ],
                    "outputs": [
                        "Loop Out",
                        "Result"
                    ],
                    "color": "#3B82F6",
                    "properties": {
                        "language": "Python",
                        "script": "result = 'Hello Pyxis ' + str(in1 if in1 else syl.text)",
                        "inputs_count": 2
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Language",
                            "property": "language",
                            "values": [
                                "Python",
                                "Lua"
                            ]
                        }
                    ]
                }
            },
            "Time": {
                "Duration": {
                    "node_kind": "data",
                    "inputs": [
                        "Start Time (ms)",
                        "End Time (ms)"
                    ],
                    "outputs": [
                        "Duration (ms)"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "start_time": "line.start_time",
                        "end_time": "line.end_time"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Start Time (ms)",
                            "property": "start_time"
                        },
                        {
                            "type": "text",
                            "name": "End Time (ms)",
                            "property": "end_time"
                        }
                    ]
                },
                "Format ASS Time": {
                    "node_kind": "data",
                    "inputs": [
                        "Time (ms)"
                    ],
                    "outputs": [
                        "ASS Time"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "time": "0"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Time (ms)",
                            "property": "time"
                        }
                    ]
                },
                "Frame to Time": {
                    "node_kind": "data",
                    "inputs": [
                        "Frames (f)",
                        "Frame Dur (ms)"
                    ],
                    "outputs": [
                        "Time (ms)",
                        "ASS Time"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "format": "ms",
                        "source": "custom",
                        "frames": "1",
                        "frame_dur": "",
                        "iter_name": "j"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Format:",
                            "property": "format",
                            "values": [
                                "ms",
                                "hms",
                                "sec"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Source:",
                            "property": "source",
                            "values": [
                                "custom",
                                "iterator",
                                "i",
                                "j",
                                "J"
                            ]
                        }
                    ]
                },
                "Ipol": {
                    "node_kind": "data",
                    "inputs": [
                        "Duration (ms)",
                        "Points / Values",
                        "Acceleration"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "dur_ms": "syl.duration",
                        "points": "0, 100",
                        "accel": "1.0"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Duration (ms)",
                            "property": "dur_ms"
                        },
                        {
                            "type": "text",
                            "name": "Points / Values",
                            "property": "points"
                        },
                        {
                            "type": "text",
                            "name": "Acceleration",
                            "property": "accel"
                        }
                    ]
                },
                "Lead In": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "40"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Lead Out": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "40"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Loop 1": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "30",
                        "mode": "leadin"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Loop 2": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "30",
                        "mode": "leadin"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Middle 1": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "30"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Middle 2": {
                    "node_kind": "data",
                    "inputs": [
                        "Delay (ms)"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "delay_ms": "30"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Delay (ms)",
                            "property": "delay_ms"
                        }
                    ]
                },
                "Offset": {
                    "node_kind": "data",
                    "inputs": [
                        "Base (ms)"
                    ],
                    "outputs": [
                        "Time (ms)"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "base": "0",
                        "offset_ms": "0"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Offset (ms)",
                            "property": "offset_ms"
                        }
                    ]
                },
                "Parse ASS Time": {
                    "node_kind": "data",
                    "inputs": [
                        "ASS Time"
                    ],
                    "outputs": [
                        "Time (ms)"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "ass_time": "0:00:00.00"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "ASS Time",
                            "property": "ass_time"
                        }
                    ]
                },
                "Retime": {
                    "node_kind": "data",
                    "inputs": [
                        "Tags or \\t",
                        "Offset In (ms)",
                        "Offset Out (ms)",
                        "Accel"
                    ],
                    "outputs": [
                        "\\t Out",
                        "Start Time",
                        "End Time",
                        "Duration"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "phase": "syl",
                        "tags": "",
                        "offset_in": "0",
                        "offset_out": "0",
                        "accel": "1.0",
                        "custom_start": "0",
                        "custom_end": "0"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "phase",
                            "values": [
                                "syl",
                                "presyl",
                                "postsyl",
                                "line",
                                "preline",
                                "postline",
                                "start2syl",
                                "syl2end",
                                "abs",
                                "sylpct"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Tags or \\t:",
                            "property": "tags"
                        },
                        {
                            "type": "text",
                            "name": "Offset In (ms):",
                            "property": "offset_in"
                        },
                        {
                            "type": "text",
                            "name": "Offset Out (ms):",
                            "property": "offset_out"
                        },
                        {
                            "type": "text",
                            "name": "Accel:",
                            "property": "accel"
                        }
                    ]
                },
                "Synced": {
                    "node_kind": "data",
                    "inputs": [
                        "Constant",
                        "Fade (ms)",
                        "Max Extra",
                        "Delay Line",
                        "Threshold"
                    ],
                    "outputs": [
                        "Extra ms",
                        "Sync End"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "mode": "order",
                        "progression_const": "0",
                        "fade_dur": "300",
                        "max_added_time": "2000",
                        "delay_ms": "250",
                        "max_gap_threshold": "3000"
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "order",
                                "style",
                                "actor",
                                "layer",
                                "effect"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Constant",
                            "property": "progression_const"
                        },
                        {
                            "type": "text",
                            "name": "Fade (ms)",
                            "property": "fade_dur"
                        },
                        {
                            "type": "text",
                            "name": "Max Extra",
                            "property": "max_added_time"
                        },
                        {
                            "type": "text",
                            "name": "Delay Line",
                            "property": "delay_ms"
                        },
                        {
                            "type": "text",
                            "name": "Threshold",
                            "property": "max_gap_threshold"
                        }
                    ]
                },
                "Time to Frame": {
                    "node_kind": "data",
                    "inputs": [
                        "Time (ms)",
                        "Frame Dur (ms)"
                    ],
                    "outputs": [
                        "Frames (f)"
                    ],
                    "color": "#2563EB",
                    "properties": {
                        "mode": "round",
                        "source": "custom",
                        "time": "0",
                        "frame_dur": ""
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "round",
                                "floor",
                                "ceil"
                            ]
                        },
                        {
                            "type": "combo",
                            "name": "Source:",
                            "property": "source",
                            "values": [
                                "custom",
                                "start",
                                "end",
                                "dur"
                            ]
                        }
                    ]
                }
            },
            "Variables": {
                "Define Vars": {
                    "node_kind": "set_vars",
                    "inputs": [
                        "In"
                    ],
                    "outputs": [
                        "Out"
                    ],
                    "color": "#5F1E5E",
                    "properties": {
                        "variables": ""
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Vars",
                            "property": "variables"
                        }
                    ]
                },
                "Get Var": {
                    "node_kind": "data",
                    "inputs": [],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#5F1E5E",
                    "properties": {
                        "var_name": "j"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Name",
                            "property": "var_name"
                        }
                    ]
                },
                "Memory": {
                    "node_kind": "data",
                    "inputs": [
                        "Key",
                        "Value"
                    ],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#5F1E5E",
                    "properties": {
                        "mode": "remember",
                        "key": "ref",
                        "value": "",
                        "default": ""
                    },
                    "widgets": [
                        {
                            "type": "combo",
                            "name": "Mode:",
                            "property": "mode",
                            "values": [
                                "remember",
                                "retrieve"
                            ]
                        },
                        {
                            "type": "text",
                            "name": "Key:",
                            "property": "key"
                        },
                        {
                            "type": "text",
                            "name": "Value / Default:",
                            "property": "value"
                        }
                    ]
                },
                "Sys Var": {
                    "node_kind": "variable_master",
                    "inputs": [],
                    "outputs": [
                        "Data"
                    ],
                    "color": "#5F1E5E",
                    "properties": {
                        "var_name": "syl.text"
                    },
                    "widgets": [
                        {
                            "type": "text",
                            "name": "Variable",
                            "property": "var_name"
                        }
                    ]
                }
            }
        };

        function registerDataNodes(data_nodes, overwrite = false) {
            if (!data_nodes) return;
            for (const category in data_nodes) {
                for (const node_name in data_nodes[category]) {
                    const definition = { inputs: data_nodes[category][node_name], outputs: [], properties: {}, widgets: [] };
                    const full_name = (category && category !== "Root") ? (category + "/" + node_name) : node_name;
                    if (!overwrite && LiteGraph.registered_node_types[full_name]) continue;
                    const DynamicNode = createNodeConstructor(category, node_name, definition, false);
                    DynamicNode.title = node_name;
                    LiteGraph.registerNodeType(full_name, DynamicNode);
                }
            }
        }

        function registerSystemNodes(system_nodes, overwrite = false) {
            if (!system_nodes) return;

            for (const k in LiteGraph.registered_node_types) {
                if (k.startsWith("Shape/Formas/") || k.startsWith("Shape/Estrellas/") ||
                    k.startsWith("Shape/Especiales/") || k.startsWith("Shape/Notas/") ||
                    k.startsWith("Shape/Sakura/") || k.startsWith("Shape/Corte/") ||
                    k.startsWith("Shape/Shape ") ||
                    k.startsWith("Text/Operaciones/") || k.startsWith("Text/Especial/") ||
                    k.startsWith("Time/Operaciones/") || k === "Time/Operaciones" ||
                    k.startsWith("Time/Time ") ||
                    k.startsWith("Audio/Audio ") ||
                    k.startsWith("Particles/")) {
                    delete LiteGraph.registered_node_types[k];
                }
            }


            for (const category in system_nodes) {
                for (const node_name in system_nodes[category]) {
                    const full_name = (category && category !== "Root") ? (category + "/" + node_name) : node_name;
                    if (!overwrite && LiteGraph.registered_node_types[full_name]) continue;
                    const definition = system_nodes[category][node_name];
                    const SystemNode = createNodeConstructor(category, node_name, definition, true);
                    SystemNode.title = node_name;
                    LiteGraph.registerNodeType(full_name, SystemNode);
                }
            }
        }

        function loadDefaultGraph() {
            registerSystemNodes(FALLBACK_SYSTEM_NODES, false);

            if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.destroyAllPlayers === "function") {
                window.PyxisNodePlayerManager.destroyAllPlayers();
            }

            graph.clear();

            if (canvas && canvas.canvas && typeof canvas.resize === "function") {
                canvas.resize();
            }

            const startX = 180;
            const startY = 220;

            var node_loop = LiteGraph.createNode("Loops/Main Loop");
            if (node_loop) { node_loop.pos = [startX, startY]; graph.add(node_loop); }

            var node_vars = LiteGraph.createNode("Variables/Define Vars");
            if (node_vars) { node_vars.pos = [startX + 280, startY]; graph.add(node_vars); }

            var node_out = LiteGraph.createNode("System/Output");
            if (node_out) { node_out.pos = [startX + 540, startY]; graph.add(node_out); }

            if (node_loop && node_vars) node_loop.connect(0, node_vars, 0);
            if (node_vars && node_out) node_vars.connect(0, node_out, 0);

            window.__pyxis_active_template_id = null;
            window.__pyxis_active_template_name = null;
            localStorage.removeItem("pyxis_active_template_id");
            localStorage.removeItem("pyxis_active_template_name");
            localStorage.removeItem("pyxis_last_used_template_id");
            if (window.PyxisApiClient && window.PyxisApiClient.hasMethod("save_user_config")) {
                window.PyxisApiClient.config.saveUserConfig({
                    active_template_id: null,
                    active_template_name: null
                });
            }

            if (typeof window.update_template_checkpoint === "function") {
                window.update_template_checkpoint();
            }

            const btnTop = document.getElementById("btn-quick-save-template");
            if (btnTop) btnTop.style.display = "none";

            if (window.PyxisUndoManager) {
                window.PyxisUndoManager.initInitialState();
            }

            if (typeof window.updateTemplateUIState === "function") window.updateTemplateUIState();
            if (typeof window.__pyxis_schedule_save === "function") window.__pyxis_schedule_save(50);

            resetView(false);
            canvas.draw(true, true);
            canvas.setDirty(true, true);
        }

        window.loadDefaultGraph = loadDefaultGraph;

        function setLoadingStatus(text) {
            const el = document.getElementById("pyxis-loader-status-text");
            if (el) el.textContent = text;
        }

        function hideLoadingOverlay() {
            const overlay = document.getElementById("pyxis-loading-overlay");
            if (overlay) {
                overlay.classList.add("fade-out");
                setTimeout(() => { overlay.style.display = "none"; }, 450);
            }
        }

        async function initDynamicNodes() {
            setLoadingStatus("Connecting to Python engine...");
            let manifest = {}; let sessionData = ""; let userConfig = null;
            
            let attempts = 0;
            let manifestLoaded = false;
            let lastManifestError = null;
            while (attempts < 20) {
                if (window.PyxisApiClient && window.PyxisApiClient.hasMethod("get_manifest")) {
                    try {
                        setLoadingStatus("Loading node catalog...");
                        const rawManifest = await window.PyxisApiClient.graph.getManifest();
                        if (rawManifest && rawManifest.trim().length > 0) {
                            manifest = JSON.parse(rawManifest);
                            manifestLoaded = true;
                            break;
                        }
                    } catch (e) {
                        lastManifestError = e;
                    }
                }
                attempts++;
                await new Promise(r => setTimeout(r, 50));
            }
            if (manifestLoaded) {
                console.info(`Pyxis: IPC manifest loaded (attempts: ${attempts + 1}).`);
            } else {
                console.error("Pyxis: failed to read IPC manifest after 20 attempts.", lastManifestError || "");
            }

            if (window.PyxisApiClient && window.PyxisApiClient.isAvailable()) {
                try { sessionData = await window.PyxisApiClient.session.getGraph(); } catch (error) {}
                try {
                    userConfig = await window.PyxisApiClient.config.getUserConfig();
                    if (userConfig) window.userConfig = userConfig;
                } catch (error) {}
                if (window.PyxisThemeManager && typeof window.PyxisThemeManager.syncCustomThemesWithBackend === "function") {
                    try { await window.PyxisThemeManager.syncCustomThemesWithBackend(); } catch (error) {}
                }
            }

            window.__pyxis_reload_subtitles = async function() {
                if (window.PyxisTelemetry && typeof window.PyxisTelemetry.clearData === "function") {
                    try { window.PyxisTelemetry.clearData(false); } catch (e) {}
                }
                if (window.PyxisApiClient && window.PyxisApiClient.isAvailable()) {
                    if (window.PyxisApiClient.hasMethod("get_session_graph")) {
                        try {
                            const sData = await window.PyxisApiClient.session.getGraph();
                            if (sData) {
                                const saved_graph = JSON.parse(sData);
                                if (saved_graph && Array.isArray(saved_graph.nodes) && saved_graph.nodes.length > 0 && window.graph) {
                                    window.graph.configure(saved_graph);
                                    const activeTplId = (saved_graph.extra && saved_graph.extra.active_template_id) || localStorage.getItem("pyxis_active_template_id");
                                    const activeTplName = (saved_graph.extra && saved_graph.extra.active_template_name) || localStorage.getItem("pyxis_active_template_name");
                                    if (activeTplId && activeTplName) {
                                        window.__pyxis_active_template_id = activeTplId;
                                        window.__pyxis_active_template_name = activeTplName;
                                    }
                                    if (window.PyxisUndoManager && typeof window.PyxisUndoManager.initInitialState === "function") {
                                        window.PyxisUndoManager.initInitialState();
                                    }
                                    if (typeof window.sync_template_checkpoint === "function") {
                                        await window.sync_template_checkpoint(activeTplId, activeTplName);
                                    } else if (typeof window.update_checkpoint === "function") {
                                        window.update_checkpoint();
                                    } else if (typeof window.update_template_checkpoint === "function") {
                                        window.update_template_checkpoint();
                                    }
                                    if (typeof window.updateTemplateUIState === "function") window.updateTemplateUIState();
                                    if (saved_graph.extra && typeof window.restoreGraphView === "function") {
                                        window.restoreGraphView(saved_graph.extra);
                                    }
                                    if (window.canvas) { window.canvas.setDirty(true, true); window.canvas.draw(true, true); }
                                }
                            }
                        } catch (e) {
                            console.error("Pyxis Daemon: error al recargar sesión", e);
                        }
                    }

                    try {
                        let updatedInfoAegi = null;
                        let updatedInfoBase = null;
                        const serialized = (window.graph) ? window.graph.serialize() : null;
                        if (window.PyxisApiClient.hasMethod("get_preview_info")) {
                            updatedInfoAegi = await window.PyxisApiClient.preview.getInfo("aegisub", undefined, serialized);
                            updatedInfoBase = await window.PyxisApiClient.preview.getInfo("base", undefined, serialized);
                            if (updatedInfoAegi) {
                                window.PyxisPreviewConfigAegi = updatedInfoAegi;
                            }
                            if (updatedInfoBase) {
                                window.PyxisPreviewConfigBase = updatedInfoBase;
                            }
                            if (updatedInfoAegi && updatedInfoAegi.has_aegisub) {
                                window.PyxisPreviewConfig = updatedInfoAegi;
                            } else if (updatedInfoBase) {
                                window.PyxisPreviewConfig = updatedInfoBase;
                            } else if (updatedInfoAegi) {
                                window.PyxisPreviewConfig = updatedInfoAegi;
                            }
                        }
                        if (window.PyxisNodePlayerManager && window.PyxisNodePlayerManager.activePlayers) {
                            const players = window.PyxisNodePlayerManager.activePlayers;
                            for (const nId in players) {
                                const p = players[nId];
                                if (!p) continue;
                                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setPlayerLoading === "function") {
                                    window.PyxisNodePlayerManager.setPlayerLoading(nId, true, "preview.syncing");
                                }
                                if (window.graph) {
                                    const liveNode = window.graph.getNodeById(Number(nId)) || window.graph.getNodeById(nId);
                                    if (liveNode) p.node = liveNode;
                                }
                                const curSrc = (p.node && p.node.properties && p.node.properties.preview_source) || "base";
                                const resolveFn = (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.resolveConnectedOutputsForPreview === "function")
                                    ? window.PyxisNodePlayerManager.resolveConnectedOutputsForPreview
                                    : (typeof resolveConnectedOutputsForPreview === "function" ? resolveConnectedOutputsForPreview : null);
                                const connectedOutputs = (p.node && resolveFn) ? resolveFn(p.node) : [];
                                let perNodeInfo = null;
                                if (window.PyxisApiClient.hasMethod("get_preview_info")) {
                                    try {
                                        perNodeInfo = await window.PyxisApiClient.preview.getInfo(curSrc, connectedOutputs, serialized);
                                        if (perNodeInfo) {
                                            if (!p.previewInfoBySource) p.previewInfoBySource = {};
                                            p.previewInfoBySource[curSrc] = perNodeInfo;
                                            p.previewInfo = perNodeInfo;
                                            window.PyxisPreviewConfig = perNodeInfo;
                                            if (curSrc === "base") window.PyxisPreviewConfigBase = perNodeInfo;
                                            if (curSrc === "aegisub") window.PyxisPreviewConfigAegi = perNodeInfo;
                                        }
                                    } catch (infoErr) {
                                        console.warn("[Pyxis Daemon per-player get_preview_info warning]", infoErr);
                                    }
                                }
                                const hasAegi = Boolean(
                                    (perNodeInfo && perNodeInfo.has_aegisub) ||
                                    (window.PyxisPreviewConfigAegi ? window.PyxisPreviewConfigAegi.has_aegisub : (window.PyxisPreviewConfig && window.PyxisPreviewConfig.has_aegisub))
                                );
                                p.hasAegisub = hasAegi;
                                if (typeof window.PyxisNodePlayerManager.updateSourceButtonUI === "function") {
                                    window.PyxisNodePlayerManager.updateSourceButtonUI(nId, curSrc, hasAegi);
                                }
                                if (curSrc === "base") {
                                    if (window.PyxisApiClient.hasMethod("get_preview_video_data_url")) {
                                        const newVid = await window.PyxisApiClient.preview.getVideoDataUrl("base", connectedOutputs, serialized);
                                        const isArtInError = Boolean(p.art && p.art.template && p.art.template.$player && p.art.template.$player.classList.contains('art-error'));
                                        if (newVid && p.art && (p.videoUrl !== newVid || isArtInError)) {
                                            p.videoUrl = newVid;
                                            if (p.art.template && p.art.template.$player) {
                                                p.art.template.$player.classList.remove('art-error');
                                            }
                                            if (p.art.mask) p.art.mask.show = false;
                                            if (p.art.loading) p.art.loading.show = false;
                                            if (p.art.notice) p.art.notice.show = "";
                                            try {
                                                await p.art.switchUrl(newVid);
                                            } catch(err) {
                                                console.warn("[Pyxis Daemon switchUrl error, retrying directly]", err);
                                                try { p.art.url = newVid; } catch(e) {}
                                            }
                                            if (p.art.template && p.art.template.$player) {
                                                p.art.template.$player.classList.remove('art-error');
                                            }
                                            if (p.art.mask) p.art.mask.show = false;
                                        }
                                    }
                                    if (window.PyxisApiClient.hasMethod("get_initial_base_ass") && p.jassub) {
                                        const baseAss = await window.PyxisApiClient.preview.getInitialBaseAss("base", connectedOutputs, serialized);
                                        if (baseAss && typeof updateJassubTrack === "function") {
                                            await updateJassubTrack(p.jassub, baseAss);
                                        }
                                    }
                                    if (window.PyxisApiClient.hasMethod("get_preview_fonts_map") && p.jassub) {
                                        try {
                                            const reloadFonts = await window.PyxisApiClient.preview.getFontsMap("base");
                                            if (reloadFonts && typeof reloadFonts === "object") {
                                                injectFontsIntoJassub(p.jassub, reloadFonts);
                                            }
                                        } catch(e) {}
                                    }
                                    const activeInfo = perNodeInfo || updatedInfoBase || window.PyxisPreviewConfigBase;
                                    if (p.node && activeInfo && activeInfo.aspect_ratio) {
                                        p.node.preview_aspect_ratio = activeInfo.aspect_ratio;
                                        if (p.node.properties) p.node.properties.preview_aspect_ratio = activeInfo.aspect_ratio;
                                        const nodeAspect = getNodePreviewAspectRatio(p.node);
                                        const isCustomZoom = Boolean(
                                            (p && p.transformState && p.transformState.isCustom) ||
                                            (p.node && p.node.properties && p.node.properties.viewport_custom)
                                        );
                                        if (!p.isPinned) {
                                            const dynMinW = getDynamicMinPreviewWidth(nodeAspect);
                                            const curW = (p.node.size && p.node.size[0] && p.node.size[0] >= dynMinW) ? p.node.size[0] : Math.max(dynMinW, 520);
                                            const curH = (isCustomZoom && p.node.size && p.node.size[1]) 
                                                ? p.node.size[1] 
                                                : (typeof calculatePrevisualizadorNodeHeight === "function" ? calculatePrevisualizadorNodeHeight(curW, nodeAspect) : 330);
                                            if (!p.node.size || p.node.size[0] !== curW || (!isCustomZoom && Math.abs(p.node.size[1] - curH) > 1.5)) {
                                                p.node.size = [curW, curH];
                                                if (p.node.properties) {
                                                    p.node.properties.previewer_width = curW;
                                                    p.node.properties.previewer_height = curH;
                                                }
                                                if (typeof p.node.setDirtyCanvas === 'function') p.node.setDirtyCanvas(true, true);
                                                if (window.canvas) { window.canvas.setDirty(true, true); window.canvas.draw(true, true); }
                                            }
                                        } else {
                                            const minSz = (typeof p.node.computeSize === 'function') ? p.node.computeSize() : [284, 54];
                                            const minW = Math.max(270, minSz ? minSz[0] : 284);
                                            const curW = (p.node.size && p.node.size[0]) ? p.node.size[0] : minW;
                                            p.node.size = [Math.max(curW, minW), 54];
                                            if (typeof p.node.setDirtyCanvas === 'function') p.node.setDirtyCanvas(true, true);
                                            if (window.canvas) { window.canvas.setDirty(true, true); window.canvas.draw(true, true); }
                                        }
                                    }
                                } else if (curSrc === "aegisub" && hasAegi) {
                                    if (window.PyxisApiClient.hasMethod("get_preview_video_data_url")) {
                                        const newVid = await window.PyxisApiClient.preview.getVideoDataUrl("aegisub", connectedOutputs, serialized);
                                        const isArtInError = Boolean(p.art && p.art.template && p.art.template.$player && p.art.template.$player.classList.contains('art-error'));
                                        if (newVid && p.art && (p.videoUrl !== newVid || isArtInError)) {
                                            p.videoUrl = newVid;
                                            if (p.art.template && p.art.template.$player) {
                                                p.art.template.$player.classList.remove('art-error');
                                            }
                                            if (p.art.mask) p.art.mask.show = false;
                                            if (p.art.loading) p.art.loading.show = false;
                                            if (p.art.notice) p.art.notice.show = "";
                                            try {
                                                await p.art.switchUrl(newVid);
                                            } catch(err) {
                                                console.warn("[Pyxis Daemon switchUrl error, retrying directly]", err);
                                                try { p.art.url = newVid; } catch(e) {}
                                            }
                                            if (p.art.template && p.art.template.$player) {
                                                p.art.template.$player.classList.remove('art-error');
                                            }
                                            if (p.art.mask) p.art.mask.show = false;
                                        }
                                    }
                                    p.hasRefreshed = false;
                                    if (window.PyxisApiClient.hasMethod("get_initial_base_ass") && p.jassub) {
                                        const baseAss = await window.PyxisApiClient.preview.getInitialBaseAss("aegisub", connectedOutputs, serialized);
                                        if (baseAss && typeof updateJassubTrack === "function") {
                                            await updateJassubTrack(p.jassub, baseAss);
                                        }
                                    }
                                    if (window.PyxisApiClient.hasMethod("get_preview_fonts_map") && p.jassub) {
                                        try {
                                            const reloadFonts = await window.PyxisApiClient.preview.getFontsMap("aegisub");
                                            if (reloadFonts && typeof reloadFonts === "object") {
                                                injectFontsIntoJassub(p.jassub, reloadFonts);
                                            }
                                        } catch(e) {}
                                    }
                                    const activeInfo = perNodeInfo || updatedInfoAegi || window.PyxisPreviewConfigAegi;
                                    if (p.node && activeInfo && activeInfo.aspect_ratio) {
                                        p.node.preview_aspect_ratio = activeInfo.aspect_ratio;
                                        if (p.node.properties) p.node.properties.preview_aspect_ratio = activeInfo.aspect_ratio;
                                        const nodeAspect = getNodePreviewAspectRatio(p.node);
                                        const isCustomZoom = Boolean(
                                            (p && p.transformState && p.transformState.isCustom) ||
                                            (p.node && p.node.properties && p.node.properties.viewport_custom)
                                        );
                                        if (!p.isPinned) {
                                            const dynMinW = getDynamicMinPreviewWidth(nodeAspect);
                                            const curW = (p.node.size && p.node.size[0] && p.node.size[0] >= dynMinW) ? p.node.size[0] : Math.max(dynMinW, 520);
                                            const curH = (isCustomZoom && p.node.size && p.node.size[1]) 
                                                ? p.node.size[1] 
                                                : (typeof calculatePrevisualizadorNodeHeight === "function" ? calculatePrevisualizadorNodeHeight(curW, nodeAspect) : 330);
                                            if (!p.node.size || p.node.size[0] !== curW || (!isCustomZoom && Math.abs(p.node.size[1] - curH) > 1.5)) {
                                                p.node.size = [curW, curH];
                                                if (p.node.properties) {
                                                    p.node.properties.previewer_width = curW;
                                                    p.node.properties.previewer_height = curH;
                                                }
                                                if (typeof p.node.setDirtyCanvas === 'function') p.node.setDirtyCanvas(true, true);
                                                if (window.canvas) { window.canvas.setDirty(true, true); window.canvas.draw(true, true); }
                                            }
                                        } else {
                                            const minSz = (typeof p.node.computeSize === 'function') ? p.node.computeSize() : [284, 54];
                                            const minW = Math.max(270, minSz ? minSz[0] : 284);
                                            const curW = (p.node.size && p.node.size[0]) ? p.node.size[0] : minW;
                                            p.node.size = [Math.max(curW, minW), 54];
                                            if (typeof p.node.setDirtyCanvas === 'function') p.node.setDirtyCanvas(true, true);
                                            if (window.canvas) { window.canvas.setDirty(true, true); window.canvas.draw(true, true); }
                                        }
                                    }
                                }
                                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.getPreviewBounds === "function" && p.art) {
                                    const b = window.PyxisNodePlayerManager.getPreviewBounds(nId);
                                    const curT = Number(p.art.currentTime);
                                    if (!isFinite(curT) || curT < (b.winStart - 0.05) || curT > (b.winEnd + 0.05)) {
                                        try { p.art.seek = b.winStart; } catch(e) {}
                                        try { p.art.currentTime = b.winStart; } catch(e) {}
                                    }
                                }
                                if (typeof p.updateTimeUI === "function") {
                                    try { p.updateTimeUI(); } catch(e) {}
                                }
                                if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setPlayerLoading === "function") {
                                    window.PyxisNodePlayerManager.setPlayerLoading(nId, false);
                                }
                            }
                        }
                    } catch (e) {
                        console.error("Pyxis Daemon: error al refrescar estado de preview en reopen", e);
                    }
                }
            };

            registerSystemNodes(FALLBACK_SYSTEM_NODES, false);

            if (userConfig) {
                window.pyxisDaemonMode = userConfig.daemon_mode !== undefined ? !!userConfig.daemon_mode : true;
                window.pyxisReducedAnimations = !!userConfig.reduced_canvas_animations;
                if (userConfig.ui_zoom !== undefined && navigator.platform && !navigator.platform.toLowerCase().includes("win")) {
                    if (typeof window.__pyxis_apply_ui_zoom === "function") {
                        window.__pyxis_apply_ui_zoom(userConfig.ui_zoom);
                    }
                }
                if (userConfig.language && window.PyxisI18n) {
                    window.PyxisI18n.setLanguage(userConfig.language, false);
                }
                if (userConfig.theme && window.PyxisThemeManager && typeof window.PyxisThemeManager.applyTheme === "function") {
                    window.PyxisThemeManager.applyTheme(userConfig.theme);
                }
                if (userConfig.grid_mode !== undefined) {
                    window.gridMode = parseInt(userConfig.grid_mode);
                }
                if (userConfig.canvas_drag_mode !== undefined && typeof window.toggleCanvasDragMode === "function") {
                    window.toggleCanvasDragMode(String(userConfig.canvas_drag_mode).toLowerCase() === "pan", false);
                }
                if (userConfig.undo_steps !== undefined && window.PyxisUndoManager) {
                    window.PyxisUndoManager.setMaxSteps(userConfig.undo_steps);
                }
                if (window.PyxisTelemetry && typeof window.PyxisTelemetry.applyPersistedConfig === "function") {
                    window.PyxisTelemetry.applyPersistedConfig(userConfig);
                }
                window.convertVideoSetting = userConfig.convert_video !== undefined ? !!userConfig.convert_video : true;
                window.backgroundImageSettings = {
                    dataUrl: "",
                    videoUrl: "",
                    posterUrl: "",
                    hasBg: !!userConfig.has_bg_image,
                    mediaType: userConfig.bg_media_type || (userConfig.has_bg_image ? "image" : "none"),
                    mode: userConfig.bg_image_mode || "cover",
                    opacity: userConfig.bg_image_opacity !== undefined ? parseFloat(userConfig.bg_image_opacity) : 0.85,
                    isDefault: !!userConfig.is_default_bg
                };
                if (userConfig.has_bg_image && window.PyxisApiClient && window.PyxisApiClient.isAvailable()) {
                    const getMediaPromise = window.PyxisApiClient.hasMethod("get_bg_media_data")
                        ? window.PyxisApiClient.config.getBgMediaData()
                        : window.PyxisApiClient.config.getBgImageData();

                    getMediaPromise.then(res => {
                        if (res) {
                            if (typeof res === "object") {
                                window.backgroundImageSettings.hasBg = !!res.has_bg;
                                window.backgroundImageSettings.mediaType = res.media_type || "image";
                                window.backgroundImageSettings.videoUrl = res.video_url || "";
                                window.backgroundImageSettings.posterUrl = res.poster_url || "";
                                window.backgroundImageSettings.dataUrl = res.data_url || "";
                                window.backgroundImageSettings.isDefault = !!res.is_default;
                            } else if (typeof res === "string" && res.length > 0) {
                                window.backgroundImageSettings.hasBg = true;
                                window.backgroundImageSettings.mediaType = res.startsWith("http") ? "video" : "image";
                                if (res.startsWith("http")) window.backgroundImageSettings.videoUrl = res;
                                else window.backgroundImageSettings.dataUrl = res;
                            }

                            if (window.updateBgMediaElement) window.updateBgMediaElement();
                            if (canvas) { canvas.setDirty(true, true); canvas.draw(true, true); }
                            
                            const bgInput = document.getElementById("setting-bg-path");
                            if (bgInput) {
                                bgInput.value = window.backgroundImageSettings.mediaType === "video" 
                                    ? (window.t ? window.t("settings.bg_video") : "Video en bucle activo (Acelerado por GPU)") 
                                    : (window.backgroundImageSettings.isDefault ? (window.t ? window.t("settings.bg_default") : "Fondo por defecto (default_back.webp)") : (window.t ? window.t("settings.bg_image") : "Imagen cargada"));
                            }
                            const clearBtn = document.getElementById("btn-clear-bg");
                            if (clearBtn) clearBtn.style.display = "inline-block";
                            const bgOptions = document.getElementById("bg-options-panel");
                            if (bgOptions) bgOptions.style.display = "block";
                        }
                    }).catch(e => console.error("Error cargando fondo multimedia asíncrono", e));
                } else {
                    if (window.updateBgMediaElement) window.updateBgMediaElement();
                    if (canvas) { canvas.setDirty(true, true); canvas.draw(true, true); }
                }
            } else {
                window.gridMode = 1;
                window.backgroundImageSettings = { dataUrl: "", videoUrl: "", posterUrl: "", hasBg: false, mediaType: "none", mode: "cover", opacity: 0.85, isDefault: false };
                if (window.updateBgMediaElement) window.updateBgMediaElement();
                if (canvas) { canvas.setDirty(true, true); canvas.draw(true, true); }
            }

            setLoadingStatus("Building node interface...");
            try {
                const has_new_format = manifest.data_nodes || manifest.system_nodes;
                const data_nodes = has_new_format ? (manifest.data_nodes || {}) : manifest;
                const system_nodes = has_new_format ? (manifest.system_nodes || {}) : {};

                registerDataNodes(data_nodes, true);
                registerSystemNodes(system_nodes, true);
                graph.start();

                let loadedSuccessfully = false;
                let sessionGraphExtra = null;
                window.__pyxis_is_restoring_session = true;
                try {
                    if (sessionData) {
                        try {
                            const saved_graph = JSON.parse(sessionData);
                            if (saved_graph && Array.isArray(saved_graph.nodes) && saved_graph.nodes.length > 0) {
                                graph.clear();
                                graph.configure(saved_graph);
                                sessionGraphExtra = saved_graph.extra || null;
                                const valid_nodes = graph._nodes ? graph._nodes.filter(n => n && !n.has_errors && n.type) : [];
                                if (valid_nodes.length > 0) {
                                    loadedSuccessfully = true;
                                    const activeTplId = (saved_graph.extra && saved_graph.extra.active_template_id) ? saved_graph.extra.active_template_id : (localStorage.getItem("pyxis_active_template_id") || null);
                                    const activeTplName = (saved_graph.extra && saved_graph.extra.active_template_name) ? saved_graph.extra.active_template_name : (localStorage.getItem("pyxis_active_template_name") || null);
                                    window.__pyxis_active_template_id = activeTplId;
                                    window.__pyxis_active_template_name = activeTplName;
                                    if (!activeTplId) {
                                        localStorage.removeItem("pyxis_active_template_id");
                                        localStorage.removeItem("pyxis_active_template_name");
                                    }
                                }
                            }
                        } catch (error) {
                            console.error("Pyxis: sesión inválida, recurriendo a preset por defecto", error);
                        }
                    }
                    if (!loadedSuccessfully) {
                        console.warn("Pyxis: no se detectaron nodos válidos en la sesión, cargando preset predeterminado.");
                        loadDefaultGraph();
                    }
                } finally {
                    window.__pyxis_is_restoring_session = false;
                }

                if (typeof syncWidgetsToProperties === "function") {
                    syncWidgetsToProperties();
                }
                let viewRestored = false;
                const extraToRestore = sessionGraphExtra || (graph && graph.extra) || (window.graph && window.graph.extra);
                if (loadedSuccessfully && typeof window.restoreGraphView === "function" && extraToRestore) {
                    viewRestored = window.restoreGraphView(extraToRestore);
                }
                if (!viewRestored) {
                    resetView(false);
                    requestAnimationFrame(() => resetView(false));
                    setTimeout(() => resetView(false), 100);
                    setTimeout(() => resetView(false), 350);
                } else {
                    requestAnimationFrame(() => {
                        if (window.restoreGraphView && extraToRestore) {
                            if (!window.restoreGraphView(extraToRestore)) {
                                resetView(false);
                            }
                        }
                    });
                    setTimeout(() => {
                        if (window.restoreGraphView && extraToRestore) {
                            if (!window.restoreGraphView(extraToRestore)) {
                                resetView(false);
                            }
                        }
                    }, 100);
                    setTimeout(() => {
                        if (window.restoreGraphView && extraToRestore) {
                            if (!window.restoreGraphView(extraToRestore)) {
                                resetView(false);
                            }
                        }
                    }, 350);
                }
                window.__pyxis_graph_initialized = true;
                if (window.PyxisUndoManager) {
                    window.PyxisUndoManager.initInitialState();
                }
                if (window.__pyxis_active_template_id && typeof window.sync_template_checkpoint === "function") {
                    window.sync_template_checkpoint(window.__pyxis_active_template_id, window.__pyxis_active_template_name);
                } else if (typeof window.updateTemplateUIState === "function") {
                    window.updateTemplateUIState();
                }
            } catch (err) {
                console.error("Pyxis: Error durante inicialización del grafo:", err);
                try { loadDefaultGraph(); } catch (e) {}
            } finally {
                setLoadingStatus("Listo");
                hideLoadingOverlay();
            }
        }

        (function () {
            "use strict";

            var initialization_started = false;

            function start_pyxis_graph() {
                if (initialization_started) return;

                if (!window.PyxisApiClient || !window.PyxisApiClient.isAvailable()) {
                    return;
                }

                initialization_started = true;
                if (window.PyxisApiClient.hasMethod("get_version_info")) {
                    window.PyxisApiClient.system.getVersionInfo().then(function (info) {
                        if (info && info.version) {
                            window.PYXIS_VERSION = info.version;
                            if (info.stage) window.PYXIS_STAGE = info.stage;
                            if (info.full_version) window.PYXIS_FULL_VERSION = info.full_version;
                            if (info.version_string) window.PYXIS_VERSION_STRING = info.version_string;
                            if (window.i18n && typeof window.i18n.applyToDOM === "function") {
                                window.i18n.applyToDOM();
                            }
                        }
                    }).catch(function () {});
                }
                initDynamicNodes();
            }

            window.PyxisApiClient.ready(start_pyxis_graph);
        }());

