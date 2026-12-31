/*
 * Pyxis Effector - Unified Core Node Lifecycle & Single-Owner Registry
 * Canonical O(1) registry (NODE_UI_REGISTRY) for all 70 system nodes with
 * strict slotOwner enforcement, property-keyed link reconciliation, unified
 * state commits (undo/reconcile/resize/dirty/save), and iterator footers.
 */

(function(global) {
    "use strict";

    function resolveLoopPort(graph, inputPort, defaultVal, isTotal) {
        if (graph && inputPort && inputPort.link !== null && inputPort.link !== undefined && graph.links) {
            const linkObj = graph.links[inputPort.link];
            if (linkObj) {
                const originId = Array.isArray(linkObj) ? linkObj[1] : linkObj.origin_id;
                const slot = Array.isArray(linkObj) ? linkObj[2] : linkObj.origin_slot;
                const originNode = typeof graph.getNodeById === "function" ? graph.getNodeById(originId) : null;
                if (originNode) {
                    const origTitle = String(originNode.title || originNode.type || "");

                    if (origTitle.includes("Main Loop") || origTitle.includes("MainLoop")) {
                        const iter = String((originNode.properties && originNode.properties.iterator) || "syl").toLowerCase();
                        if (slot === 1) return iter + ".i";
                        if (slot === 2) return iter + ".n";
                        return isTotal ? (iter + ".n") : (iter + ".i");
                    }
                    if (origTitle.includes("MaxLoop") || origTitle.includes("Max Loop")) {
                        const vName = String((originNode.properties && originNode.properties.var_name) || "j").trim() || "j";
                        if (slot === 1) return vName;
                        if (slot === 2) return "max" + vName;
                        return isTotal ? ("max" + vName) : vName;
                    }
                    if (origTitle === "Array" || origTitle.endsWith("/Array") || origTitle === "Arreglo") {
                        if (slot === 5) return "a_i";
                        if (slot === 6) return "a_n";
                        return isTotal ? "a_n" : "a_i";
                    }
                    if (origTitle === "Slicer" || origTitle.endsWith("/Slicer")) {
                        return isTotal ? "s_n" : "s_i";
                    }
                    if (origTitle.includes("Text to Particle") || origTitle.includes("From Text")) {
                        return isTotal ? "tp_n" : "tp_i";
                    }
                    if (origTitle.includes("IMG to pixels") || origTitle.includes("IMG to Pixels") || origTitle.includes("IMG to Particle")) {
                        return isTotal ? "ip_n" : "ip_i";
                    }
                    if (origTitle.includes("Particles")) {
                        return isTotal ? "p_n" : "p_i";
                    }
                    if (origTitle.includes("IMG to Shape") || origTitle.includes("IMG to shape")) {
                        return isTotal ? "ish_n" : "ish_i";
                    }
                    if (origTitle.includes("Concentric Borders") || origTitle.includes("Bordes")) {
                        return isTotal ? "b_n" : "b_i";
                    }
                    if (origTitle.includes("Clip Gradient") || origTitle.includes("Clip")) {
                        return isTotal ? "c_n" : "c_i";
                    }
                    if (originNode.outputs && originNode.outputs[slot]) {
                        const outName = originNode.outputs[slot].name || "";
                        const mMatch = outName.match(/\(([^)]+)\)/);
                        return mMatch ? mMatch[1] : outName;
                    }
                }
            }
        }
        return defaultVal;
    }

    function dynamicReconcile(node) {
        if (typeof global.updateNodeModeInputs === "function") {
            global.updateNodeModeInputs(node);
        }
    }

    function moveReconcile(node) {
        if (node && node.outputs && node.outputs.length > 0) {
            node.outputs[0].name = "Data";
            node.outputs[0].label = "Data";
        }
        if (node && typeof node.syncMoveTextSlots === "function") {
            node.syncMoveTextSlots();
        }
    }

    function customEntry(setupFn, extra) {
        return Object.freeze(Object.assign({
            slotOwner: "custom",
            setupFn,
            preloadWidgets: false,
            widgetTypes: "combo_and_text",
            minWidth: 0,
            skipLanguageResize: false,
            footer: null,
            reconcile: null
        }, extra || {}));
    }

    function hybridEntry(setupFn, extra) {
        return Object.freeze(Object.assign({
            slotOwner: "hybrid",
            setupFn,
            preloadWidgets: false,
            widgetTypes: "combo_and_text",
            minWidth: 0,
            skipLanguageResize: false,
            footer: null,
            reconcile: dynamicReconcile
        }, extra || {}));
    }

    function dynamicEntry(extra) {
        return Object.freeze(Object.assign({
            slotOwner: "dynamic_inline",
            setupFn: "setupDynamicInlineNode",
            preloadWidgets: false,
            widgetTypes: "combo_and_text",
            minWidth: 0,
            skipLanguageResize: false,
            footer: null,
            reconcile: dynamicReconcile
        }, extra || {}));
    }

    function singleShapeOrPrefix(node, propVal, prefix, lang) {
        const isEn = lang === "en" || (!lang && global.PyxisI18n && global.PyxisI18n.currentLang === "en");
        const mode = String(propVal).toLowerCase();
        if (mode.includes("loop") || mode.includes("pieza")) {
            if (node.outputs && node.outputs[0]) node.outputs[0].name = "Piece";
            return prefix + "_i, " + prefix + "_n";
        }
        if (node.outputs && node.outputs[0]) node.outputs[0].name = "Shape Out";
        return isEn ? "Single shape." : "Un solo shape.";
    }

    // Canonical O(1) registry covering all 70 system nodes in SYSTEM_NODE_DB
    const NODE_UI_REGISTRY = Object.freeze({
        // Time (15: 10 custom + 5 dynamic_inline)
        "Time/Lead In": customEntry("setupTimeNode"),
        "Time/Lead Out": customEntry("setupTimeNode"),
        "Time/Middle 1": customEntry("setupTimeNode"),
        "Time/Middle 2": customEntry("setupTimeNode"),
        "Time/Loop 1": customEntry("setupTimeNode"),
        "Time/Loop 2": customEntry("setupTimeNode"),
        "Time/Offset": customEntry("setupOffsetNode"),
        "Time/Parse ASS Time": customEntry("setupParseASSTimeNode"),
        "Time/Format ASS Time": customEntry("setupFormatASSTimeNode"),
        "Time/Duration": customEntry("setupDurationNode"),
        "Time/Ipol": customEntry("setupTimeNode"),
        "Time/Synced": dynamicEntry(),
        "Time/Time to Frame": dynamicEntry(),
        "Time/Frame to Time": dynamicEntry(),
        "Time/Retime": dynamicEntry(),

        // Loops (3: 2 custom + 1 dynamic_inline)
        "Loops/Main Loop": customEntry("setupMainLoopNode"),
        "Loops/MaxLoop": customEntry("setupMaxLoopNode", {
            footer: (n) => {
                const v = (n.properties && n.properties.var_name) ? String(n.properties.var_name).trim() : "j";
                return v + ", max" + v;
            }
        }),
        "Loops/Module": dynamicEntry({
            footer: (n) => {
                let rawIter = (n.properties && (n.properties.iter !== undefined ? n.properties.iter : n.properties.i)) || "i";
                let rawTotal = (n.properties && (n.properties.total !== undefined ? n.properties.total : n.properties.N)) || "N";
                if (n.widgets) {
                    if (n.widgets[0] && n.widgets[0].value !== undefined && String(n.widgets[0].value).trim() !== "") rawIter = String(n.widgets[0].value).trim();
                    if (n.widgets[1] && n.widgets[1].value !== undefined && String(n.widgets[1].value).trim() !== "") rawTotal = String(n.widgets[1].value).trim();
                }
                const iterLabel = resolveLoopPort(n.graph, n.inputs && n.inputs[0], rawIter, false);
                const totalLabel = resolveLoopPort(n.graph, n.inputs && n.inputs[1], rawTotal, true);
                return iterLabel + ", " + totalLabel;
            }
        }),

        // Variables (4: 3 custom + 1 dynamic_inline)
        "Variables/Define Vars": customEntry("setupDefineVarsNode", {
            preloadWidgets: true,
            widgetTypes: "text",
            reconcile: (n) => {
                if (typeof n.updateVarsSize === "function") n.updateVarsSize();
            }
        }),
        "Variables/Get Var": customEntry("setupGetVarNode"),
        "Variables/Memory": customEntry("setupMemoryNode", {
            preloadWidgets: true,
            widgetTypes: "combo_and_text"
        }),
        "Variables/Sys Var": dynamicEntry({
            reconcile: (n) => {
                if (typeof n.updateSysVarInputs === "function") n.updateSysVarInputs();
                else dynamicReconcile(n);
            }
        }),

        // Audio (2: 1 custom + 1 dynamic_inline)
        "Audio/Modulator": dynamicEntry(),
        "Audio/Waveform": customEntry("setupAudioWaveformNode"),

        // Basics (12: 9 custom + 1 hybrid + 2 dynamic_inline)
        "Basics/Number": customEntry("setupValueUnitNode", { minWidth: 130 }),
        "Basics/String": customEntry("setupValueUnitNode"),
        "Basics/Text": dynamicEntry({ minWidth: 130 }),
        "Basics/Once": customEntry("setupOnceNode"),
        "Basics/Only": customEntry("setupOnlyNode"),
        "Basics/Concatenate": customEntry("setupConcatenateNode"),
        "Basics/Dynamic Format": customEntry("setupDynamicFormatNode"),
        "Basics/MultiRandom": customEntry("setupRandomMasterNode"),
        "Basics/Math": dynamicEntry(),
        "Basics/MultiTag": customEntry("setupTagMasterNode", {
            preloadWidgets: true,
            widgetTypes: "combo_and_text",
            reconcile: (n) => {
                if (typeof n.updateTagInputs === "function") n.updateTagInputs();
            }
        }),
        "Basics/Color Picker": customEntry("setupColorPickerNode", {
            minWidth: 210,
            reconcile: (n) => {
                if (typeof n.updateColorPickerUI === "function") n.updateColorPickerUI();
            }
        }),
        "Basics/Builder": hybridEntry("setupBuilderNode", {
            footer: () => "bu_i, bu_n"
        }),

        // Shape (14: 2 custom + 2 hybrid + 10 dynamic_inline)
        "Shape/Array": dynamicEntry({
            footer: (n, lang) => singleShapeOrPrefix(n, (n.properties && (n.properties.out_mode || n.properties.loop_mode)) || "Loops", "a", lang)
        }),
        "Shape/Clipper": dynamicEntry(),
        "Shape/Concentric Borders": dynamicEntry({ footer: () => "b_i, b_n" }),
        "Shape/Filter": dynamicEntry(),
        "Shape/Manipulator": dynamicEntry(),
        "Shape/Multi": dynamicEntry({
            footer: (n, lang) => singleShapeOrPrefix(n, (n.properties && (n.properties.loop_mode || n.properties.out_mode)) || "Shape", "m", lang)
        }),
        "Shape/Reveal": customEntry("setupRevealNode", {
            reconcile: (n) => {
                if (typeof n.reconcileRevealInputs === "function") n.reconcileRevealInputs();
            }
        }),
        "Shape/Slicer": dynamicEntry({
            footer: (n, lang) => singleShapeOrPrefix(n, (n.properties && n.properties.loop_mode !== undefined) ? n.properties.loop_mode : "Loops", "s", lang)
        }),
        "Shape/Stroke": dynamicEntry(),
        "Shape/Transform": dynamicEntry(),
        "Shape/Union & Divide": dynamicEntry({ footer: () => "d_i, d_n" }),
        "Shape/Walker": dynamicEntry(),
        "Shape/Library": hybridEntry("setupShapesLibNode"),
        "Shape/IMG to Shape": hybridEntry("setupImgToShapeNode", { footer: () => "ish_i, ish_n" }),

        // Functions (17: 7 custom + 2 hybrid + 8 dynamic_inline)
        "Functions/Bezier Curve": dynamicEntry(),
        "Functions/Clip Gradient": dynamicEntry({ footer: () => "c_i, c_n" }),
        "Functions/Color Gradient": dynamicEntry(),
        "Functions/Conditioner": customEntry("setupConditionerNode", {
            preloadWidgets: true,
            widgetTypes: "text"
        }),
        "Functions/Interpolator": dynamicEntry(),
        "Functions/Particles": dynamicEntry({ footer: () => "p_i, p_n" }),
        "Functions/Polar to Cartesian": customEntry("setupPolarToCartesianNode"),
        "Functions/Tag Manipulator": dynamicEntry(),
        "Functions/Tag Oscillator": dynamicEntry(),
        "Functions/Text on Path": dynamicEntry(),
        "Functions/Text to Shape": customEntry("setupTextToShapeNode"),
        "Functions/Move by Return": customEntry("setupMoveTextNode", {
            reconcile: moveReconcile,
            footer: () => "mt_i, mt_n"
        }),
        "Functions/Move by Tags": customEntry("setupMoveTagNode", {
            reconcile: moveReconcile,
            footer: () => "mtg_i, mtg_n"
        }),
        "Functions/Move by Shadtrick": customEntry("setupMoveShadtrickNode", {
            reconcile: moveReconcile,
            footer: () => "sh_i, sh_n"
        }),
        "Functions/Colorset": customEntry("setupColorsetNode"),
        "Functions/Glitter": customEntry("setupGlitterNode"),
        "Functions/IMG to pixels": hybridEntry("setupImgToPixelsNode", { footer: () => "ip_i, ip_n" }),
        "Functions/Animation": hybridEntry("setupAnimationNode", {
            footer: (n) => {
                const v = (n.properties && n.properties.var_name) ? String(n.properties.var_name).trim() : "an";
                return v + "_i, " + v + "_n";
            }
        }),

        // System (4: 3 custom + 1 dynamic_inline)
        "System/Benchmark Math": dynamicEntry(),
        "System/Output": customEntry("setupOutputNode"),
        "System/Previewer": customEntry("setupPreviewerNode", {
            skipLanguageResize: true
        }),
        "System/Script Code": customEntry("setupScriptCodeNode")
    });

    function getCanonicalKey(nodeOrType) {
        if (!nodeOrType) return "";
        if (typeof nodeOrType === "string") return nodeOrType;
        if (nodeOrType.type && Object.prototype.hasOwnProperty.call(NODE_UI_REGISTRY, nodeOrType.type)) {
            return nodeOrType.type;
        }
        return String(nodeOrType.type || "");
    }

    function getEntry(nodeOrType) {
        const key = getCanonicalKey(nodeOrType);
        if (!key || !Object.prototype.hasOwnProperty.call(NODE_UI_REGISTRY, key)) return null;
        return NODE_UI_REGISTRY[key];
    }

    function listRegisteredTypes() {
        return Object.keys(NODE_UI_REGISTRY);
    }

    function isCustomSlotOwner(nodeOrType) {
        const entry = getEntry(nodeOrType);
        return Boolean(entry && entry.slotOwner === "custom");
    }

    function shouldSkipLanguageResize(nodeOrType) {
        const entry = getEntry(nodeOrType);
        return Boolean(entry && entry.skipLanguageResize);
    }

    function resolveNodeFooter(node, lang) {
        const entry = getEntry(node);
        if (!entry || typeof entry.footer !== "function") return "";
        return String(entry.footer(node, lang) || "");
    }

    function reconcileNode(node, opts) {
        if (!node) return false;
        const options = opts || {};
        const entry = getEntry(node);
        if (options.reason === "language" && entry && entry.skipLanguageResize) {
            return false;
        }
        if (entry && typeof entry.reconcile === "function") {
            entry.reconcile(node);
            return true;
        }
        if (entry && entry.slotOwner === "custom") {
            return true;
        }
        dynamicReconcile(node);
        return true;
    }

    function isVec2(v) {
        const kit = global.PyxisUICanvasKit;
        if (kit && typeof kit.isVec2 === "function") return kit.isVec2(v);
        return Boolean((Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 2);
    }

    function reconcileSlotsByProperty(node, desiredInputs, desiredOutputs) {
        if (!node) return;
        const graph = node.graph || global.graph || null;
        const links = (graph && graph.links) ? graph.links : null;

        if (Array.isArray(desiredInputs)) {
            const oldInputs = Array.isArray(node.inputs) ? node.inputs : [];
            const linkByProp = new Map();
            const linkByName = new Map();
            for (let i = 0; i < oldInputs.length; i++) {
                const inp = oldInputs[i];
                if (!inp || inp.link === null || inp.link === undefined) continue;
                if (inp.property) linkByProp.set(String(inp.property), inp.link);
                if (inp.name) linkByName.set(String(inp.name), inp.link);
            }

            const usedLinks = new Set();
            const nextInputs = desiredInputs.map((spec, idx) => {
                const propKey = spec.property ? String(spec.property) : null;
                let linkId = null;
                if (propKey && linkByProp.has(propKey)) {
                    linkId = linkByProp.get(propKey);
                } else if (spec.name && linkByName.has(String(spec.name))) {
                    linkId = linkByName.get(String(spec.name));
                }
                if (linkId !== null && linkId !== undefined) {
                    usedLinks.add(linkId);
                    if (links && links[linkId]) {
                        const lnk = links[linkId];
                        if (Array.isArray(lnk)) lnk[4] = idx;
                        else lnk.target_slot = idx;
                    }
                }
                return Object.assign({}, spec, {
                    link: linkId !== undefined ? linkId : null
                });
            });

            if (graph && typeof graph.removeLink === "function") {
                for (let i = 0; i < oldInputs.length; i++) {
                    const lid = oldInputs[i] && oldInputs[i].link;
                    if (lid !== null && lid !== undefined && !usedLinks.has(lid)) {
                        graph.removeLink(lid);
                    }
                }
            }
            node.inputs = nextInputs;
        }

        if (Array.isArray(desiredOutputs)) {
            const oldOutputs = Array.isArray(node.outputs) ? node.outputs : [];
            const sameLen = oldOutputs.length === desiredOutputs.length;
            const nextOutputs = desiredOutputs.map((spec, idx) => {
                const prev = oldOutputs[idx];
                const out = Object.assign({}, spec, {
                    links: (prev && Array.isArray(prev.links)) ? prev.links.slice() : null
                });
                if (sameLen && !out.pos && prev && isVec2(prev.pos)) {
                    out.pos = [prev.pos[0], prev.pos[1]];
                }
                return out;
            });
            node.outputs = nextOutputs;
        }
    }

    function commitNodeState(node, opts) {
        const options = opts || {};
        if (options.reconcile && node) {
            reconcileNode(node, { reason: options.reason });
        }
        if (options.resize !== false && node && typeof node.computeSize === "function") {
            const entry = getEntry(node);
            if (!(options.reason === "language" && entry && entry.skipLanguageResize)) {
                const sz = node.computeSize();
                if (isVec2(sz)) {
                    const manualW = (node._manual_width !== undefined) ? Number(node._manual_width) : 0;
                    node.size = [manualW > 0 ? Math.max(manualW, sz[0]) : sz[0], sz[1]];
                }
            }
        }
        if (options.undoTag && global.PyxisUndoManager && typeof global.PyxisUndoManager.recordState === "function") {
            global.PyxisUndoManager.recordState(options.undoTag);
        }
        if (options.dirty !== false && node && typeof node.setDirtyCanvas === "function") {
            node.setDirtyCanvas(true, true);
        }
        if (options.saveDelay !== false && typeof global.__pyxis_schedule_save === "function") {
            global.__pyxis_schedule_save(typeof options.saveDelay === "number" ? options.saveDelay : 50);
        }
    }

    global.PyxisUINodeLifecycle = Object.freeze({
        NODE_UI_REGISTRY,
        getEntry,
        listRegisteredTypes,
        isCustomSlotOwner,
        shouldSkipLanguageResize,
        resolveNodeFooter,
        reconcileNode,
        reconcileSlotsByProperty,
        commitNodeState
    });
})(typeof window !== "undefined" ? window : globalThis);
