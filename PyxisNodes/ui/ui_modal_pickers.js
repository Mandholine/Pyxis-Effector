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
 * @file ui_modal_pickers.js
 * @description Interactive visual pickers and modal dialogues for Pyxis Effector.
 * Provides modal selectors for ASS colour palettes (HSV/RGB/ASS HEX), vector shape libraries,
 * ASS subtitle override tags, system context variables, and multi-line script editors.
 * @module PyxisModalPickers
 * @author Pyxis Effector Team
 * @license GPL-3.0-or-later
 */

        function showMultilineEditor(node, propertyName, titleName) {
            const overlay = document.createElement("div");
            overlay.className = "pyxis-modal-overlay";
            overlay.onclick = (e) => {
                if (e.target === overlay) overlay.remove();
            };

            const container = document.createElement("div");
            container.className = "pyxis-modal-dialog";
            container.style.width = "560px";

            const header = document.createElement("div");
            header.className = "pyxis-modal-header";
            header.innerHTML = `
                <div class="pyxis-modal-title">
                    <svg class="svg-icon" viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    <span>${window.PyxisI18n && window.PyxisI18n.currentLang === "es" ? "Editor Multilínea: " + (titleName || "Propiedad") : "Multiline Editor: " + (titleName || "Property")}</span>
                </div>
            `;

            const textarea = document.createElement("textarea");
            textarea.id = "pyxis-multiline-editor-textarea";
            textarea.name = "pyxis-multiline-editor-textarea";
            textarea.style.width = "100%";
            textarea.style.height = "240px";
            textarea.style.backgroundColor = "var(--bg-input)";
            textarea.style.color = "var(--text-main)";
            textarea.style.border = "1px solid var(--border-subtle)";
            textarea.style.borderRadius = "8px";
            textarea.style.padding = "12px";
            textarea.style.fontFamily = "var(--font-mono)";
            textarea.style.fontSize = "13px";
            textarea.style.lineHeight = "1.5";
            textarea.style.resize = "vertical";
            textarea.value = node.properties[propertyName] || "";

            const btnRow = document.createElement("div");
            btnRow.style.display = "flex";
            btnRow.style.justifyContent = "flex-end";
            btnRow.style.gap = "10px";

            const btnCancel = document.createElement("button");
            btnCancel.className = "pyxis-btn";
            btnCancel.innerText = window.PyxisI18n ? PyxisI18n.t("ui.buttons.cancel") : "Cancel";
            btnCancel.onclick = () => overlay.remove();

            const btnSave = document.createElement("button");
            btnSave.className = "pyxis-btn pyxis-btn-primary";
            btnSave.style.minWidth = "110px";
            btnSave.innerText = window.PyxisI18n ? PyxisI18n.t("ui.buttons.save") : "Save";
            btnSave.onclick = () => {
                node.properties[propertyName] = textarea.value;
                if (typeof node.updateMultilineSize === "function") {
                    node.updateMultilineSize();
                }
                node.setDirtyCanvas(true, true);
                if (window.PyxisUndoManager) {
                    window.PyxisUndoManager.recordState("multiline-editor");
                }
                overlay.remove();
            };

            textarea.addEventListener("keydown", (e) => {
                if (e.key === "Escape") {
                    overlay.remove();
                } else if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    btnSave.click();
                }
            });

            btnRow.appendChild(btnCancel);
            btnRow.appendChild(btnSave);
            container.appendChild(header);
            container.appendChild(textarea);
            container.appendChild(btnRow);
            overlay.appendChild(container);
            document.body.appendChild(overlay);
            textarea.focus();
        }

        function openInlineMultilineEditor(node, propertyName, titleName) {
            const canvasEl = LGraphCanvas.active_canvas ? LGraphCanvas.active_canvas.canvas : null;
            if (!canvasEl) { showMultilineEditor(node, propertyName, titleName); return; }
            
            const canvasObj = LGraphCanvas.active_canvas;
            const rect = canvasEl.getBoundingClientRect();
            const scale = canvasObj.ds.scale || 1.0;
            const offset = canvasObj.ds.offset || [0, 0];

            const curVal = String(node.properties[propertyName] || "");
            const lines = curVal.split('\n');
            const lineCount = Math.max(1, lines.length);

            const nodeScreenX = rect.left + (node.pos[0] + offset[0]) * scale;
            const nodeScreenY = rect.top + (node.pos[1] + offset[1]) * scale;

            const wX = 10 * scale;
            const wY = 62 * scale;
            const wW = Math.max(200 * scale, (node.size[0] - 20) * scale);
            const initialH = Math.max(26 * scale, (lineCount * 18 + 12) * scale);

            let overlay = document.getElementById("pyxis-inline-textarea-overlay");
            if (!overlay) {
                overlay = document.createElement("textarea");
                overlay.id = "pyxis-inline-textarea-overlay";
                overlay.name = "pyxis-inline-textarea-overlay";
                document.body.appendChild(overlay);
            }

            overlay.style.boxSizing = "border-box";
            overlay.style.margin = "0";
            overlay.style.position = "fixed";
            overlay.style.left = Math.max(0, nodeScreenX + wX) + "px";
            overlay.style.top = Math.max(0, nodeScreenY + wY) + "px";
            overlay.style.width = wW + "px";
            overlay.style.height = initialH + "px";
            overlay.style.zIndex = "2000100";
            overlay.style.background = "#12161f";
            overlay.style.color = "#a7f3d0";
            overlay.style.border = "1.5px solid #8b5cf6";
            overlay.style.borderRadius = "8px";
            overlay.style.padding = "4px 8px";
            overlay.style.fontFamily = "monospace";
            overlay.style.fontSize = Math.max(11, Math.min(15, 12 * scale)) + "px";
            overlay.style.fontWeight = "bold";
            overlay.style.boxShadow = "0 0 16px rgba(139, 92, 246, 0.8)";
            overlay.style.outline = "none";
            overlay.style.resize = "none";
            overlay.style.display = "block";

            overlay.value = curVal;

            const syncOverlayHeight = () => {
                const lCount = Math.max(1, overlay.value.split('\n').length);
                const newH = (lCount * 18 + 12) * scale;
                overlay.style.height = Math.max(26 * scale, newH) + "px";
                node.properties[propertyName] = overlay.value;
                if (node.computeSize) node.size = node.computeSize();
                if (canvasObj.setDirtyCanvas) canvasObj.setDirtyCanvas(true, true);
            };

            overlay.oninput = syncOverlayHeight;

            let isMounting = true;
            setTimeout(() => {
                isMounting = false;
                overlay.focus();
                const len = overlay.value ? overlay.value.length : 0;
                if (typeof overlay.setSelectionRange === "function") {
                    overlay.setSelectionRange(len, len);
                }
            }, 30);

            let submitted = false;
            const finish = (save) => {
                if (submitted) return;
                submitted = true;
                overlay.style.display = "none";
                overlay.onkeydown = null;
                overlay.onblur = null;
                overlay.oninput = null;
                overlay._finish = null;

                if (save) {
                    node.properties[propertyName] = overlay.value;
                    if (node.computeSize) node.size = node.computeSize();
                    if (canvasObj.setDirtyCanvas) canvasObj.setDirtyCanvas(true, true);
                }
            };
            overlay._finish = finish;

            overlay.onkeydown = function(e) {
                if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    finish(true);
                } else if (e.key === "Escape") {
                    e.preventDefault();
                    finish(false);
                }
            };

            overlay.onblur = function() {
                if (isMounting) {
                    overlay.focus();
                    return;
                }
                finish(true);
            };
        }

        function cpHsvToRgb(h, s, v) {
            let r, g, b;
            let i = Math.floor(h * 6);
            let f = h * 6 - i;
            let p = v * (1 - s);
            let q = v * (1 - f * s);
            let t = v * (1 - (1 - f) * s);
            switch (i % 6) {
                case 0: r = v; g = t; b = p; break;
                case 1: r = q; g = v; b = p; break;
                case 2: r = p; g = v; b = t; break;
                case 3: r = p; g = q; b = v; break;
                case 4: r = t; g = p; b = v; break;
                case 5: r = v; g = p; b = q; break;
            }
            return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
        }

        function cpRgbToHsv(r, g, b) {
            r /= 255; g /= 255; b /= 255;
            let max = Math.max(r, g, b), min = Math.min(r, g, b);
            let h, s, v = max;
            let d = max - min;
            s = max === 0 ? 0 : d / max;
            if (max === min) {
                h = 0;
            } else {
                switch (max) {
                    case r: h = (g - b) / d + (g < b ? 6 : 0); break;
                    case g: h = (b - r) / d + 2; break;
                    case b: h = (r - g) / d + 4; break;
                }
                h /= 6;
            }
            return [Math.round(h * 360), Math.round(s * 100), Math.round(v * 100)];
        }

        // Memoria de colores recientes para la sesión activa de Aegisub (12 muestras en gris neutro)
        if (!window.__pyxis_color_history || !Array.isArray(window.__pyxis_color_history) || window.__pyxis_color_history.length !== 12) {
            window.__pyxis_color_history = [
                "#808080", "#808080", "#808080", "#808080", "#808080", "#808080",
                "#808080", "#808080", "#808080", "#808080", "#808080", "#808080"
            ];
        }

        function intVal(str, s, e) {
            return parseInt(str.substring(s, e), 16) || 0;
        }

        function cpAssToRgb(assStr) {
            let clean = String(assStr).replace(/&[hH]?/g, "").replace(/&/g, "").trim();
            if (!clean) return [255, 255, 255];
            if (clean.length === 3) {
                const b = parseInt(clean[0] + clean[0], 16) || 0;
                const g = parseInt(clean[1] + clean[1], 16) || 0;
                const r = parseInt(clean[2] + clean[2], 16) || 0;
                return [r, g, b];
            }
            if (clean.length === 8) {
                const b = intVal(clean, 2, 4);
                const g = intVal(clean, 4, 6);
                const r = intVal(clean, 6, 8);
                return [r, g, b];
            }
            const padded = clean.padStart(6, "0");
            const b = intVal(padded, 0, 2);
            const g = intVal(padded, 2, 4);
            const r = intVal(padded, 4, 6);
            return [r, g, b];
        }

        function cpHexToRgb(hexStr) {
            let clean = String(hexStr).replace("#", "").trim();
            if (clean.startsWith("&H") || clean.startsWith("&h") || clean.endsWith("&")) {
                return cpAssToRgb(clean);
            }
            if (!clean) return [255, 255, 255];
            if (clean.length === 3) {
                const r = parseInt(clean[0] + clean[0], 16) || 0;
                const g = parseInt(clean[1] + clean[1], 16) || 0;
                const b = parseInt(clean[2] + clean[2], 16) || 0;
                return [r, g, b];
            }
            if (clean.length === 8) {
                return [intVal(clean, 2, 4), intVal(clean, 4, 6), intVal(clean, 6, 8)];
            }
            const padded = clean.padStart(6, "0");
            return [intVal(padded, 0, 2), intVal(padded, 2, 4), intVal(padded, 4, 6)];
        }

        function cpRgbToHex(r, g, b) {
            const hex = (v) => ("0" + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2).toUpperCase();
            return `#${hex(r)}${hex(g)}${hex(b)}`;
        }

        function cpRgbToAss(r, g, b) {
            const hex = (v) => ("0" + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2).toUpperCase();
            return `&H${hex(b)}${hex(g)}${hex(r)}&`;
        }

        function showProColorPickerModal(node, propertyName, titleName, onSaveCallback, clickEvent, onLiveCallback) {
            let initialColorHex = "#FFFFFF";
            if (typeof node === "string") {
                initialColorHex = node;
            } else if (node && typeof propertyName === "number" && node.properties && Array.isArray(node.properties.colors)) {
                initialColorHex = node.properties.colors[propertyName] || "#FFFFFF";
            } else if (node && node.properties && node.properties[propertyName]) {
                initialColorHex = node.properties[propertyName];
            } else if (typeof propertyName === "string" && (propertyName.startsWith("#") || propertyName.startsWith("&H") || propertyName.startsWith("&h"))) {
                initialColorHex = propertyName;
            }

            const initTrim = String(initialColorHex).trim();
            const [initR, initG, initB] = (initTrim.startsWith("&H") || initTrim.startsWith("&h") || initTrim.endsWith("&")) 
                ? cpAssToRgb(initTrim) 
                : cpHexToRgb(initTrim);
            const [initH, initS, initV] = cpRgbToHsv(initR, initG, initB);
            const initCleanHex = cpRgbToHex(initR, initG, initB);
            const initCleanAss = cpRgbToAss(initR, initG, initB);
            
            let curH = initH, curS = initS / 100, curV = initV / 100;

            const overlay = document.createElement("div");
            overlay.className = "pyxis-modal-overlay pyxis-color-picker-overlay";
            overlay.onclick = (ev) => {
                if (ev.target === overlay) cleanupModal(true);
            };

            const container = document.createElement("div");
            container.className = "pyxis-color-picker-dialog pyxis-color-picker-floating";

            let clientX = null;
            let clientY = null;
            if (clickEvent) {
                if (typeof clickEvent.clientX === "number" && clickEvent.clientX > 0) {
                    clientX = clickEvent.clientX;
                    clientY = clickEvent.clientY;
                } else if (clickEvent.evt && typeof clickEvent.evt.clientX === "number" && clickEvent.evt.clientX > 0) {
                    clientX = clickEvent.evt.clientX;
                    clientY = clickEvent.evt.clientY;
                } else if (typeof clickEvent.pageX === "number" && clickEvent.pageX > 0) {
                    clientX = clickEvent.pageX - window.scrollX;
                    clientY = clickEvent.pageY - window.scrollY;
                }
            }

            const pickerW = 490;
            const pickerH = 430;
            let left, top;

            if (clientX !== null && clientY !== null) {
                left = clientX + 8;
                top = clientY + 8;
                if (left + pickerW > window.innerWidth - 16) {
                    left = Math.max(16, clientX - pickerW - 8);
                }
                if (top + pickerH > window.innerHeight - 16) {
                    top = Math.max(16, window.innerHeight - pickerH - 16);
                }
            } else {
                left = Math.max(16, Math.floor((window.innerWidth - pickerW) / 2));
                top = Math.max(16, Math.floor((window.innerHeight - pickerH) / 2));
            }

            container.style.position = "fixed";
            container.style.left = `${left}px`;
            container.style.top = `${top}px`;
            container.style.zIndex = "2000500";

            const header = document.createElement("div");
            header.className = "pyxis-modal-header";
            header.innerHTML = `
                <div class="pyxis-modal-title">
                    <svg class="svg-icon" viewBox="0 0 24 24"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>
                    <span>${titleName || "Pyxis Color Picker"}</span>
                </div>
            `;
            const closeBtn = document.createElement("button");
            closeBtn.className = "pyxis-modal-close";
            closeBtn.innerHTML = `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px;height:14px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`;
            closeBtn.onclick = () => cleanupModal(true);
            header.appendChild(closeBtn);

            const mainLayout = document.createElement("div");
            mainLayout.className = "cp-main-layout";

            const leftCol = document.createElement("div");
            leftCol.className = "cp-left-column";

            const visualRow = document.createElement("div");
            visualRow.className = "cp-visual-column";

            const satValBox = document.createElement("div");
            satValBox.className = "cp-satval-box";
            satValBox.innerHTML = `
                <div class="cp-satval-white"></div>
                <div class="cp-satval-black"></div>
                <div class="cp-satval-cursor" id="cp_cursor"></div>
            `;

            const hueBar = document.createElement("div");
            hueBar.className = "cp-slider-bar cp-hue-bar";
            hueBar.innerHTML = `<div class="cp-slider-handle" id="cp_hue_handle"></div>`;

            visualRow.appendChild(satValBox);
            visualRow.appendChild(hueBar);
            leftCol.appendChild(visualRow);

            const presetsGrid = document.createElement("div");
            presetsGrid.className = "cp-presets-grid";
            const currentSwatches = (window.__pyxis_color_history && Array.isArray(window.__pyxis_color_history) && window.__pyxis_color_history.length === 12)
                ? window.__pyxis_color_history
                : ["#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080", "#808080"];
            currentSwatches.forEach((hex, idx) => {
                const chip = document.createElement("div");
                chip.className = "cp-preset-chip";
                chip.style.backgroundColor = hex;
                chip.title = hex;
                chip.onclick = () => {
                    const [r, g, b] = cpHexToRgb(hex);
                    const [h, s, v] = cpRgbToHsv(r, g, b);
                    curH = h; curS = s / 100; curV = v / 100;
                    updateUI();
                };
                presetsGrid.appendChild(chip);
            });
            leftCol.appendChild(presetsGrid);

            const controlsCol = document.createElement("div");
            controlsCol.className = "cp-controls-column";

            const compareBox = document.createElement("div");
            compareBox.className = "cp-preview-compare";
            compareBox.innerHTML = `
                <div class="cp-preview-half" id="cp_prev_new" style="background:${initCleanHex}">Nuevo</div>
                <div class="cp-preview-half" id="cp_prev_old" style="background:${initCleanHex}; cursor:pointer;" title="${window.PyxisI18n ? PyxisI18n.t("ui.color_picker.restore_prev") : "Click to restore previous color"}">Anterior</div>
            `;
            compareBox.querySelector("#cp_prev_old").onclick = () => {
                curH = initH; curS = initS / 100; curV = initV / 100;
                updateUI();
            };

            const fieldGroup = document.createElement("div");
            fieldGroup.className = "cp-field-group";
            fieldGroup.innerHTML = `
                <div class="cp-field-row"><span class="cp-field-label">HEX:</span><input type="text" class="cp-field-input" id="cp_inp_hex" name="cp_inp_hex" value="${initCleanHex}"></div>
                <div class="cp-field-row"><span class="cp-field-label">ASS:</span><input type="text" class="cp-field-input" id="cp_inp_ass" name="cp_inp_ass" value="${initCleanAss}"></div>
                <div class="cp-field-row"><span class="cp-field-label">R:</span><input type="number" min="0" max="255" class="cp-field-input" id="cp_inp_r" name="cp_inp_r"></div>
                <div class="cp-field-row"><span class="cp-field-label">G:</span><input type="number" min="0" max="255" class="cp-field-input" id="cp_inp_g" name="cp_inp_g"></div>
                <div class="cp-field-row"><span class="cp-field-label">B:</span><input type="number" min="0" max="255" class="cp-field-input" id="cp_inp_b" name="cp_inp_b"></div>
                <div class="cp-field-row"><span class="cp-field-label">H:</span><input type="number" min="0" max="360" class="cp-field-input" id="cp_inp_h" name="cp_inp_h"></div>
                <div class="cp-field-row"><span class="cp-field-label">S:</span><input type="number" min="0" max="100" class="cp-field-input" id="cp_inp_s" name="cp_inp_s"></div>
                <div class="cp-field-row"><span class="cp-field-label">V:</span><input type="number" min="0" max="100" class="cp-field-input" id="cp_inp_v" name="cp_inp_v"></div>
            `;

            const btnRow = document.createElement("div");
            btnRow.className = "cp-btn-row";

            const btnCancel = document.createElement("button");
            btnCancel.className = "pyxis-btn cp-btn";
            btnCancel.innerText = window.PyxisI18n ? PyxisI18n.t("ui.buttons.cancel") : "Cancel";
            btnCancel.onclick = () => cleanupModal(true);

            const btnSave = document.createElement("button");
            btnSave.className = "pyxis-btn pyxis-btn-primary cp-btn";
            btnSave.innerText = window.PyxisI18n ? PyxisI18n.t("ui.buttons.accept") : "Accept";
            btnSave.onclick = () => {
                const [r, g, b] = cpHsvToRgb(curH / 360, curS, curV);
                const finalHex = cpRgbToHex(r, g, b);

                // Guardar en la memoria de colores de la sesión:
                // Si el color ya existía en las muestras, reorganizar trayéndolo al primer lugar (arriba a la izquierda)
                // Si es un color nuevo, insertarlo al inicio y descartar el último.
                if (!window.__pyxis_color_history || !Array.isArray(window.__pyxis_color_history)) {
                    window.__pyxis_color_history = [
                        "#808080", "#808080", "#808080", "#808080", "#808080", "#808080",
                        "#808080", "#808080", "#808080", "#808080", "#808080", "#808080"
                    ];
                }
                const targetHexUpper = String(finalHex).trim().toUpperCase();
                const existingIndex = window.__pyxis_color_history.findIndex(
                    c => String(c).trim().toUpperCase() === targetHexUpper
                );

                if (existingIndex >= 0) {
                    window.__pyxis_color_history.splice(existingIndex, 1);
                }
                window.__pyxis_color_history.unshift(finalHex);
                if (window.__pyxis_color_history.length > 12) {
                    window.__pyxis_color_history.length = 12;
                }

                if (node && typeof propertyName === "number" && node.properties && Array.isArray(node.properties.colors)) {
                    node.properties.colors[propertyName] = finalHex;
                } else if (node && node.properties && typeof propertyName === "string") {
                    node.properties[propertyName] = finalHex;
                }
                if (onSaveCallback) onSaveCallback(finalHex);
                if (node && typeof node.setDirtyCanvas === "function") node.setDirtyCanvas(true, true);
                if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                cleanupModal(false);
            };

            btnRow.appendChild(btnCancel);
            btnRow.appendChild(btnSave);

            controlsCol.appendChild(compareBox);
            controlsCol.appendChild(fieldGroup);
            controlsCol.appendChild(btnRow);

            mainLayout.appendChild(leftCol);
            mainLayout.appendChild(controlsCol);

            container.appendChild(header);
            container.appendChild(mainLayout);
            overlay.appendChild(container);
            document.body.appendChild(overlay);

            function cleanupModal(revert) {
                window.removeEventListener("mousemove", onMouseMove);
                window.removeEventListener("mouseup", onMouseUp);
                if (revert && typeof onLiveCallback === "function") {
                    onLiveCallback(initCleanHex);
                }
                overlay.remove();
            }

            function updateUI(skipInputId) {
                const [r, g, b] = cpHsvToRgb(curH / 360, curS, curV);
                const hex = cpRgbToHex(r, g, b);
                const ass = cpRgbToAss(r, g, b);

                container.querySelector("#cp_prev_new").style.backgroundColor = hex;
                container.querySelector("#cp_cursor").style.left = `${curS * 100}%`;
                container.querySelector("#cp_cursor").style.top = `${(1 - curV) * 100}%`;

                satValBox.style.backgroundColor = `hsl(${curH}, 100%, 50%)`;
                container.querySelector("#cp_hue_handle").style.top = `${(curH / 360) * 100}%`;

                if (skipInputId !== "cp_inp_hex") container.querySelector("#cp_inp_hex").value = hex;
                if (skipInputId !== "cp_inp_ass") container.querySelector("#cp_inp_ass").value = ass;
                if (skipInputId !== "cp_inp_r") container.querySelector("#cp_inp_r").value = r;
                if (skipInputId !== "cp_inp_g") container.querySelector("#cp_inp_g").value = g;
                if (skipInputId !== "cp_inp_b") container.querySelector("#cp_inp_b").value = b;
                if (skipInputId !== "cp_inp_h") container.querySelector("#cp_inp_h").value = Math.round(curH);
                if (skipInputId !== "cp_inp_s") container.querySelector("#cp_inp_s").value = Math.round(curS * 100);
                if (skipInputId !== "cp_inp_v") container.querySelector("#cp_inp_v").value = Math.round(curV * 100);

                if (typeof onLiveCallback === "function") {
                    onLiveCallback(hex);
                }
            }

            let isDraggingBox = false, isDraggingHue = false;

            const handleBoxDrag = (e) => {
                const rect = satValBox.getBoundingClientRect();
                let x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
                let y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
                curS = x / rect.width;
                curV = 1 - (y / rect.height);
                updateUI();
            };

            const handleHueDrag = (e) => {
                const rect = hueBar.getBoundingClientRect();
                let y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
                curH = (y / rect.height) * 360;
                updateUI();
            };

            satValBox.onmousedown = (e) => { isDraggingBox = true; handleBoxDrag(e); };
            hueBar.onmousedown = (e) => { isDraggingHue = true; handleHueDrag(e); };

            const onMouseMove = (e) => {
                if (isDraggingBox) handleBoxDrag(e);
                else if (isDraggingHue) handleHueDrag(e);
            };

            const onMouseUp = () => {
                isDraggingBox = false; isDraggingHue = false;
            };

            window.addEventListener("mousemove", onMouseMove);
            window.addEventListener("mouseup", onMouseUp);

            container.querySelector("#cp_inp_hex").oninput = (e) => {
                let val = e.target.value.trim();
                let clean = val.replace("#", "").trim();
                if (clean.length === 6 || clean.length === 8 || clean.length === 3) {
                    const [r, g, b] = cpHexToRgb(val);
                    const [h, s, v] = cpRgbToHsv(r, g, b);
                    curH = h; curS = s / 100; curV = v / 100;
                    updateUI("cp_inp_hex");
                }
            };
            container.querySelector("#cp_inp_hex").onblur = () => {
                const [r, g, b] = cpHsvToRgb(curH / 360, curS, curV);
                container.querySelector("#cp_inp_hex").value = cpRgbToHex(r, g, b);
            };

            container.querySelector("#cp_inp_ass").oninput = (e) => {
                const val = e.target.value.trim();
                let clean = val.replace(/&[hH]?/g, "").replace(/&/g, "").trim();
                if (clean.length === 6 || clean.length === 8 || clean.length === 3) {
                    const [r, g, b] = cpAssToRgb(val);
                    const [h, s, v] = cpRgbToHsv(r, g, b);
                    curH = h; curS = s / 100; curV = v / 100;
                    updateUI("cp_inp_ass");
                }
            };
            container.querySelector("#cp_inp_ass").onblur = () => {
                const [r, g, b] = cpHsvToRgb(curH / 360, curS, curV);
                container.querySelector("#cp_inp_ass").value = cpRgbToAss(r, g, b);
            };

            const handleRgbInp = () => {
                let r = Math.max(0, Math.min(255, parseInt(container.querySelector("#cp_inp_r").value) || 0));
                let g = Math.max(0, Math.min(255, parseInt(container.querySelector("#cp_inp_g").value) || 0));
                let b = Math.max(0, Math.min(255, parseInt(container.querySelector("#cp_inp_b").value) || 0));
                const [h, s, v] = cpRgbToHsv(r, g, b);
                curH = h; curS = s / 100; curV = v / 100;
                updateUI();
            };
            container.querySelector("#cp_inp_r").oninput = handleRgbInp;
            container.querySelector("#cp_inp_g").oninput = handleRgbInp;
            container.querySelector("#cp_inp_b").oninput = handleRgbInp;

            const handleHsvInp = () => {
                curH = Math.max(0, Math.min(360, parseFloat(container.querySelector("#cp_inp_h").value) || 0));
                curS = Math.max(0, Math.min(100, parseFloat(container.querySelector("#cp_inp_s").value) || 0)) / 100;
                curV = Math.max(0, Math.min(100, parseFloat(container.querySelector("#cp_inp_v").value) || 0)) / 100;
                updateUI();
            };
            container.querySelector("#cp_inp_h").oninput = handleHsvInp;
            container.querySelector("#cp_inp_s").oninput = handleHsvInp;
            container.querySelector("#cp_inp_v").oninput = handleHsvInp;

            container.querySelectorAll("input").forEach(inp => {
                inp.addEventListener("focus", function() {
                    this.select();
                });
                inp.addEventListener("click", function() {
                    this.select();
                });
            });

            updateUI();
        }
        window.showProColorPickerModal = showProColorPickerModal;

        function setupColorPickerNode(node) {
            if (!node) return;
            node.resizable = false;
            if (!node.properties) node.properties = {};
            if (Array.isArray(node.properties.colors)) {
                node.properties.colors = [...node.properties.colors];
            } else {
                node.properties.colors = [node.properties.color || "#FFFFFF"];
            }
            if (Array.isArray(node.properties.formats)) {
                node.properties.formats = [...node.properties.formats];
            } else {
                node.properties.formats = ["ASS"];
            }
            
            node.widgets_up = false;

            node.updateColorPickerUI = function() {
                if (!this.properties.colors || !Array.isArray(this.properties.colors) || this.properties.colors.length === 0) {
                    this.properties.colors = ["#FFFFFF"];
                }
                if (!this.properties.formats || !Array.isArray(this.properties.formats)) {
                    this.properties.formats = ["ASS"];
                }
                while (this.properties.formats.length < this.properties.colors.length) {
                    this.properties.formats.push("ASS");
                }

                const count = this.properties.colors.length;
                const totalOutputs = count + 1;

                if (!this.outputs) this.outputs = [];
                while (this.outputs.length < totalOutputs) {
                    this.addOutput("", "data");
                }
                while (this.outputs.length > totalOutputs) {
                    this.removeOutput(this.outputs.length - 1);
                }

                this.outputs[0].name = "Color List";
                this.outputs[0].label = " ";
                this.outputs[0].type = "data";

                for (let i = 0; i < count; i++) {
                    this.outputs[i + 1].name = `Color ${i + 1}`;
                    this.outputs[i + 1].label = " ";
                    this.outputs[i + 1].type = "data";
                }

                this.widgets = [];

                if (this.computeSize) {
                    const sz = this.computeSize();
                    if (!this.flags || !this.flags.collapsed) {
                        this.size = [210, sz[1]];
                    }
                }
            };

            node.computeSize = function(out) {
                out = out || new Float32Array([0, 0]);
                const count = (this.properties && this.properties.colors && this.properties.colors.length) || 1;
                out[0] = 210;
                out[1] = 30 + count * 22 + 28;
                return out;
            };

            node.getConnectionPos = function(is_input, slot_number, out) {
                out = out || new Float32Array(2);
                if (this.flags && this.flags.collapsed) {
                    var w = this._collapsed_width || LiteGraph.NODE_COLLAPSED_WIDTH;
                    if (is_input) {
                        out[0] = this.pos[0] + 10;
                    } else {
                        out[0] = this.pos[0] + w - 10;
                    }
                    out[1] = this.pos[1] - LiteGraph.NODE_TITLE_HEIGHT * 0.5;
                    return out;
                }
                if (!is_input && this.outputs && slot_number < this.outputs.length) {
                    out[0] = this.pos[0] + this.size[0] - 10;
                    if (slot_number === 0) {
                        out[1] = this.pos[1] + 16;
                    } else {
                        const swatchIdx = slot_number - 1;
                        out[1] = this.pos[1] + 30 + swatchIdx * 22 + 11;
                    }
                } else {
                    out[0] = this.pos[0] + 10;
                    out[1] = this.pos[1] + 26;
                }
                return out;
            };

            node.onDrawForeground = function(ctx) {
                if (this.flags && this.flags.collapsed) return;
                
                const count = this.properties.colors ? this.properties.colors.length : 0;
                const nodeW = this.size[0];

                const btnY = 6;
                const btnW = 30;
                const btnH = 20;
                const centerX = nodeW / 2;
                const btnPlusX = centerX - btnW - 4;
                const btnMinusX = centerX + 4;
                const canMinus = count > 1;
                window.PyxisUICanvasKit.drawExpandPair(ctx, {
                    variant: "slate",
                    canRemove: canMinus,
                    font: "bold 14px sans-serif",
                    textAlign: "center",
                    plus: { x: btnPlusX, y: btnY, w: btnW, h: btnH },
                    minus: { x: btnMinusX, y: btnY, w: btnW, h: btnH }
                });

                const isEs = (window.i18n && window.i18n.currentLang === "es");
                const listLabel = isEs ? "Lista" : "List";
                ctx.fillStyle = "#94a3b8";
                ctx.font = "bold 11px sans-serif";
                ctx.textAlign = "right";
                ctx.fillText(listLabel, nodeW - 18, btnY + btnH / 2 + 4);

                const startY = 30; 
                const margin = 12;
                
                for (let i = 0; i < count; i++) {
                    const colorIdx = i;
                    const widgetName = `Color ${i + 1}`;
                    const currentHex = (this.properties.colors[colorIdx] || "#FFFFFF").toUpperCase();
                    const rawFmt = (this.properties.formats[colorIdx] || "ASS").toUpperCase();
                    const isHtml = (rawFmt === "HTML" || rawFmt === "HEX");
                    const fmtLabel = isHtml ? "HTML" : "ASS";
                    
                    const y = startY + i * 22;
                    const h = 22;
                    
                    const swatchW = 20;
                    const swatchH = 15;
                    const swatchY = y + Math.floor((h - swatchH) / 2);
                    
                    ctx.fillStyle = currentHex;
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, margin, swatchY, swatchW, swatchH, 3);
                    ctx.fill();
                    ctx.strokeStyle = "#ffffff";
                    ctx.lineWidth = 1;
                    ctx.stroke();
                    
                    let currentX = margin + swatchW + 6;
                    ctx.fillStyle = "#cbd5e1";
                    ctx.font = "bold 11px sans-serif";
                    ctx.textAlign = "left";
                    ctx.fillText(widgetName, currentX, y + h / 2 + 4);
                    
                    currentX += ctx.measureText(widgetName).width + 6;
                    ctx.fillStyle = "#38bdf8";
                    ctx.font = "bold 10px monospace";
                    ctx.fillText(currentHex, currentX, y + h / 2 + 3);
                    
                    const fmtBtnW = 44;
                    const fmtBtnH = 16;
                    const fmtBtnX = 142; 
                    const fmtBtnY = y + Math.floor((h - fmtBtnH) / 2);
                    
                    ctx.fillStyle = "#1e293b";
                    window.PyxisUICanvasKit.traceRoundedRect(ctx, fmtBtnX, fmtBtnY, fmtBtnW, fmtBtnH, 3);
                    ctx.fill();
                    ctx.strokeStyle = isHtml ? "#f43f5e" : "#38bdf8";
                    ctx.lineWidth = 1;
                    ctx.stroke();
                    ctx.fillStyle = isHtml ? "#f43f5e" : "#38bdf8";
                    ctx.font = "bold 10px sans-serif";
                    ctx.textAlign = "center";
                    ctx.fillText(fmtLabel, fmtBtnX + fmtBtnW / 2, y + h / 2 + 4);
                }
            };

            node.onMouseDown = function(e, pos, canvas) {
                if (this.flags && this.flags.collapsed) return false;
                const x = pos[0];
                const y = pos[1];
                const count = this.properties.colors ? this.properties.colors.length : 0;
                const nodeW = this.size[0];
                const centerX = nodeW / 2;

                if (y >= 0 && y < 30) {
                    const btnW = 30;
                    const btnPlusX = centerX - btnW - 4;
                    const btnMinusX = centerX + 4;

                    if (x >= btnPlusX && x <= btnPlusX + btnW) {
                        this.properties.colors.push("#FFFFFF");
                        this.properties.formats.push("ASS");
                        this.updateColorPickerUI();
                        this.setDirtyCanvas(true, true);
                        if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        return true;
                    }
                    if (x >= btnMinusX && x <= btnMinusX + btnW) {
                        if (count > 1) {
                            this.properties.colors.pop();
                            this.properties.formats.pop();
                            this.updateColorPickerUI();
                            this.setDirtyCanvas(true, true);
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                        }
                        return true;
                    }
                    return false;
                }

                const startY = 30;
                if (y >= startY && y < startY + count * 22) {
                    const i = Math.floor((y - startY) / 22);
                    if (i >= 0 && i < count) {
                        const widgetName = `Color ${i + 1}`;
                        const fmtBtnX = 142;
                        const fmtBtnW = 44;
                        
                        if (x >= fmtBtnX - 2 && x <= fmtBtnX + fmtBtnW + 4) {
                            const curr = (this.properties.formats[i] || "ASS").toUpperCase();
                            this.properties.formats[i] = (curr === "ASS") ? "HTML" : "ASS";
                            this.updateColorPickerUI();
                            this.setDirtyCanvas(true, true);
                            if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                            return true;
                        } else if (x < fmtBtnX - 2) {
                            showProColorPickerModal(this, i, widgetName, (hexVal) => {
                                this.properties.colors[i] = hexVal;
                                this.setDirtyCanvas(true, true);
                                if (window.__pyxis_schedule_save) window.__pyxis_schedule_save(50);
                            }, e, (liveHex) => {
                                this.properties.colors[i] = liveHex;
                                this.setDirtyCanvas(true, true);
                            });
                            return true;
                        }
                    }
                }
                return false;
            };

            const oldConfig = node.onConfigure;
            node.onConfigure = function(info) {
                if (oldConfig) oldConfig.call(this, info);
                if (this.updateColorPickerUI) this.updateColorPickerUI();
            };

            node.updateColorPickerUI();
        }

        const TAG_DEFINITIONS = {
            "pos": { name: "pos (Position)", desc: "position", params: ["x", "y"], defaults: { x: "fx.pos_x", y: "fx.pos_y" } },
            "move": { name: "move (Movement)", desc: "movement", params: ["x1", "y1", "x2", "y2", "t1", "t2"], defaults: { x1: "0", y1: "0", x2: "100", y2: "100", t1: "", t2: "" } },
            "org": { name: "org (Rotation Origin)", desc: "rotation origin", params: ["x", "y"], defaults: { x: "fx.pos_x", y: "fx.pos_y" } },
            "fad": { name: "fad (Fade In/Out)", desc: "fade in / fade out", params: ["in", "out"], defaults: { in: "0", out: "0" } },
            "fade": { name: "fade (Complex Fade)", desc: "complex fade", params: ["a1", "a2", "a3", "t1", "t2", "t3", "t4"], defaults: { a1: "255", a2: "0", a3: "255", t1: "0", t2: "100", t3: "200", t4: "300" } },
            "clip": { name: "clip (Mask/Drawing)", desc: "mask / drawing", params: ["value"], defaults: { value: "" } },
            "iclip": { name: "iclip (Inverse Mask)", desc: "inverse mask", params: ["value"], defaults: { value: "" } },
            "c": { name: "c (Primary Color)", desc: "primary color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
            "1c": { name: "1c (Primary Color)", desc: "primary color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
            "2c": { name: "2c (Secondary Color)", desc: "secondary color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
            "3c": { name: "3c (Border Color)", desc: "border color", params: ["value"], defaults: { value: "&H000000&" } },
            "4c": { name: "4c (Shadow Color)", desc: "shadow color", params: ["value"], defaults: { value: "&H000000&" } },
            "alpha": { name: "alpha (Transparency)", desc: "general transparency", params: ["value"], defaults: { value: "0" } },
            "1a": { name: "1a (Primary Alpha)", desc: "primary transparency", params: ["value"], defaults: { value: "0" } },
            "2a": { name: "2a (Secondary Alpha)", desc: "secondary transparency", params: ["value"], defaults: { value: "0" } },
            "3a": { name: "3a (Border Alpha)", desc: "border transparency", params: ["value"], defaults: { value: "0" } },
            "4a": { name: "4a (Shadow Alpha)", desc: "shadow transparency", params: ["value"], defaults: { value: "0" } },
            "fscx": { name: "fscx (Scale X)", desc: "horizontal scale X", params: ["value"], defaults: { value: "100" } },
            "fscy": { name: "fscy (Scale Y)", desc: "vertical scale Y", params: ["value"], defaults: { value: "100" } },
            "frz": { name: "frz (Rotation Z)", desc: "rotation along Z axis", params: ["value"], defaults: { value: "0" } },
            "frx": { name: "frx (Rotation X)", desc: "rotation along X axis", params: ["value"], defaults: { value: "0" } },
            "fry": { name: "fry (Rotation Y)", desc: "rotation along Y axis", params: ["value"], defaults: { value: "0" } },
            "fax": { name: "fax (Shear X)", desc: "shear along X axis", params: ["value"], defaults: { value: "0" } },
            "fay": { name: "fay (Shear Y)", desc: "shear along Y axis", params: ["value"], defaults: { value: "0" } },
            "an": { name: "an (Alignment 1-9)", desc: "numeric alignment", params: ["value"], defaults: { value: "5" } },
            "b": { name: "b (Bold)", desc: "bold", params: ["value"], defaults: { value: "1" } },
            "i": { name: "i (Italic)", desc: "italic", params: ["value"], defaults: { value: "1" } },
            "u": { name: "u (Underline)", desc: "underline", params: ["value"], defaults: { value: "1" } },
            "s": { name: "s (Strikeout)", desc: "strikeout", params: ["value"], defaults: { value: "1" } },
            "bord": { name: "bord (Border Width)", desc: "border width", params: ["value"], defaults: { value: "1" } },
            "xbord": { name: "xbord (Border Width X)", desc: "border width X", params: ["value"], defaults: { value: "1" } },
            "ybord": { name: "ybord (Border Width Y)", desc: "border width Y", params: ["value"], defaults: { value: "1" } },
            "shad": { name: "shad (Shadow)", desc: "shadow distance", params: ["value"], defaults: { value: "0" } },
            "xshad": { name: "xshad (Shadow X)", desc: "shadow in X", params: ["value"], defaults: { value: "0" } },
            "yshad": { name: "yshad (Shadow Y)", desc: "shadow in Y", params: ["value"], defaults: { value: "0" } },
            "blur": { name: "blur (Soft Edge)", desc: "soft edge", params: ["value"], defaults: { value: "1" } },
            "be": { name: "be (Edge Blur)", desc: "edge blur", params: ["value"], defaults: { value: "1" } },
            "fs": { name: "fs (Font Size)", desc: "font size", params: ["value"], defaults: { value: "20" } },
            "fsp": { name: "fsp (Letter Spacing)", desc: "letter spacing", params: ["value"], defaults: { value: "0" } },
            "fn": { name: "fn (Font Name)", desc: "font name", params: ["value"], defaults: { value: "Arial" } },
            "r": { name: "r (Reset Style)", desc: "reset style", params: ["value"], defaults: { value: "" } },
            "q": { name: "q (Wrap Style)", desc: "wrap style mode", params: ["value"], defaults: { value: "0" } },
            "k": { name: "k (Karaoke cs)", desc: "karaoke (centiseconds)", params: ["value"], defaults: { value: "0" } },
            "kf": { name: "kf (Smooth Karaoke)", desc: "smooth karaoke", params: ["value"], defaults: { value: "0" } },
            "ko": { name: "ko (Border Karaoke)", desc: "border karaoke", params: ["value"], defaults: { value: "0" } },
            "p": { name: "p (Vector Drawing)", desc: "vector drawing", params: ["value"], defaults: { value: "1" } },
            "pbo": { name: "pbo (Baseline)", desc: "drawing baseline", params: ["value"], defaults: { value: "0" } },
            "t": { name: "t (Animate Tags)", desc: "tag animation", params: ["tags", "t1", "t2", "accel"], defaults: { tags: "", t1: "", t2: "", accel: "" } },

            // --- Dark Tags ---
            // Composite & Multi-Channel Tags
    "fscxy": { name: "fscxy (Scale X+Y)", desc: "proportional scale X and Y", params: ["value"], defaults: { value: "100" } },
    "faxy": { name: "faxy (Shear X+Y)", desc: "proportional shear X and Y", params: ["value"], defaults: { value: "0" } },
    "xybord": { name: "xybord (Border X+Y)", desc: "outline width X and Y", params: ["value"], defaults: { value: "1" } },
    "xyshad": { name: "xyshad (Shadow X+Y)", desc: "shadow distance X and Y", params: ["value"], defaults: { value: "0" } },
    "bs": { name: "bs (Border + Shadow)", desc: "border and shadow width", params: ["value"], defaults: { value: "1" } },
    "frxy": { name: "frxy (Rotate X+Y)", desc: "rotation along X and Y axes", params: ["value"], defaults: { value: "0" } },
    "frxz": { name: "frxz (Rotate X+Z)", desc: "rotation along X and Z axes", params: ["value"], defaults: { value: "0" } },
    "fryz": { name: "fryz (Rotate Y+Z)", desc: "rotation along Y and Z axes", params: ["value"], defaults: { value: "0" } },
    "frxyz": { name: "frxyz (Rotate X+Y+Z)", desc: "rotation along X, Y and Z axes", params: ["value"], defaults: { value: "0" } },
    "134c": { name: "134c (Color 1+3+4)", desc: "primary, outline and shadow color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
    "13c": { name: "13c (Color 1+3)", desc: "primary and outline color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
    "14c": { name: "14c (Color 1+4)", desc: "primary and shadow color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
    "34c": { name: "34c (Color 3+4)", desc: "outline and shadow color", params: ["value"], defaults: { value: "&H000000&" } },
    "12c": { name: "12c (Color 1+2)", desc: "primary and secondary color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
    "23c": { name: "23c (Color 2+3)", desc: "secondary and outline color", params: ["value"], defaults: { value: "&HFFFFFF&" } },
    "134a": { name: "134a (Alpha 1+3+4)", desc: "primary, outline and shadow transparency", params: ["value"], defaults: { value: "0" } },
    "13a": { name: "13a (Alpha 1+3)", desc: "primary and outline transparency", params: ["value"], defaults: { value: "0" } },
    "14a": { name: "14a (Alpha 1+4)", desc: "primary and shadow transparency", params: ["value"], defaults: { value: "0" } },
    "34a": { name: "34a (Alpha 3+4)", desc: "outline and shadow transparency", params: ["value"], defaults: { value: "0" } },
    "12a": { name: "12a (Alpha 1+2)", desc: "primary and secondary transparency", params: ["value"], defaults: { value: "0" } },
    "23a": { name: "23a (Alpha 2+3)", desc: "secondary and outline transparency", params: ["value"], defaults: { value: "0" } },

    // Auto-Origin Rotations (o)
    "fro": { name: "fro (Rotate Z Auto-Org)", desc: "rotation Z around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "frzo": { name: "frzo (Rotate Z Auto-Org)", desc: "rotation Z around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "frxo": { name: "frxo (Rotate X Auto-Org)", desc: "rotation X around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "fryo": { name: "fryo (Rotate Y Auto-Org)", desc: "rotation Y around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "frxyo": { name: "frxyo (Rotate X+Y Auto-Org)", desc: "rotation X+Y around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "frxzo": { name: "frxzo (Rotate X+Z Auto-Org)", desc: "rotation X+Z around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "fryzo": { name: "fryzo (Rotate Y+Z Auto-Org)", desc: "rotation Y+Z around center auto-origin", params: ["value"], defaults: { value: "0" } },
    "frxyzo": { name: "frxyzo (Rotate X+Y+Z Auto-Org)", desc: "rotation X+Y+Z around center auto-origin", params: ["value"], defaults: { value: "0" } },

    // Style Restoration Tags (~)
    "c~": { name: "c~ (Restore Color 1)", desc: "restore base style primary color", params: [], defaults: {} },
    "1c~": { name: "1c~ (Restore Color 1)", desc: "restore base style primary color", params: [], defaults: {} },
    "2c~": { name: "2c~ (Restore Color 2)", desc: "restore base style secondary color", params: [], defaults: {} },
    "3c~": { name: "3c~ (Restore Color 3)", desc: "restore base style outline color", params: [], defaults: {} },
    "4c~": { name: "4c~ (Restore Color 4)", desc: "restore base style shadow color", params: [], defaults: {} },
    "134c~": { name: "134c~ (Restore Color 1+3+4)", desc: "restore style primary, outline and shadow colors", params: [], defaults: {} },
    "13c~": { name: "13c~ (Restore Color 1+3)", desc: "restore style primary and outline colors", params: [], defaults: {} },
    "14c~": { name: "14c~ (Restore Color 1+4)", desc: "restore style primary and shadow colors", params: [], defaults: {} },
    "34c~": { name: "34c~ (Restore Color 3+4)", desc: "restore style outline and shadow colors", params: [], defaults: {} },
    "alpha~": { name: "alpha~ (Restore Alpha)", desc: "restore base style full opacity", params: [], defaults: {} },
    "1a~": { name: "1a~ (Restore Alpha 1)", desc: "restore base style primary alpha", params: [], defaults: {} },
    "2a~": { name: "2a~ (Restore Alpha 2)", desc: "restore base style secondary alpha", params: [], defaults: {} },
    "3a~": { name: "3a~ (Restore Alpha 3)", desc: "restore base style outline alpha", params: [], defaults: {} },
    "4a~": { name: "4a~ (Restore Alpha 4)", desc: "restore base style shadow alpha", params: [], defaults: {} },
    "134a~": { name: "134a~ (Restore Alpha 1+3+4)", desc: "restore style primary, outline and shadow alphas", params: [], defaults: {} },
    "13a~": { name: "13a~ (Restore Alpha 1+3)", desc: "restore style primary and outline alphas", params: [], defaults: {} },
    "14a~": { name: "14a~ (Restore Alpha 1+4)", desc: "restore style primary and shadow alphas", params: [], defaults: {} },
    "34a~": { name: "34a~ (Restore Alpha 3+4)", desc: "restore style outline and shadow alphas", params: [], defaults: {} },
    "fscxy~": { name: "fscxy~ (Restore Scale X+Y)", desc: "restore base style scale X and Y", params: [], defaults: {} },
    "fscx~": { name: "fscx~ (Restore Scale X)", desc: "restore base style horizontal scale", params: [], defaults: {} },
    "fscy~": { name: "fscy~ (Restore Scale Y)", desc: "restore base style vertical scale", params: [], defaults: {} },
    "fs~": { name: "fs~ (Restore Font Size)", desc: "restore base style font size", params: [], defaults: {} },
    "fsp~": { name: "fsp~ (Restore Spacing)", desc: "restore base style letter spacing", params: [], defaults: {} },
    "fn~": { name: "fn~ (Restore Font Name)", desc: "restore base style font name", params: [], defaults: {} },
    "an~": { name: "an~ (Restore Alignment)", desc: "restore base style alignment", params: [], defaults: {} },
    "bord~": { name: "bord~ (Restore Outline)", desc: "restore base style outline width", params: [], defaults: {} },
    "xbord~": { name: "xbord~ (Restore Outline X)", desc: "restore base style outline X", params: [], defaults: {} },
    "ybord~": { name: "ybord~ (Restore Outline Y)", desc: "restore base style outline Y", params: [], defaults: {} },
    "xybord~": { name: "xybord~ (Restore Outline X+Y)", desc: "restore base style outline X and Y", params: [], defaults: {} },
    "shad~": { name: "shad~ (Restore Shadow)", desc: "restore base style shadow distance", params: [], defaults: {} },
    "xshad~": { name: "xshad~ (Restore Shadow X)", desc: "restore base style shadow X", params: [], defaults: {} },
    "yshad~": { name: "yshad~ (Restore Shadow Y)", desc: "restore base style shadow Y", params: [], defaults: {} },
    "xyshad~": { name: "xyshad~ (Restore Shadow X+Y)", desc: "restore base style shadow X and Y", params: [], defaults: {} },
    "bs~": { name: "bs~ (Restore Border+Shadow)", desc: "restore base style border and shadow", params: [], defaults: {} },
    "blur~": { name: "blur~ (Restore Blur)", desc: "restore base style blur (0)", params: [], defaults: {} },
    "be~": { name: "be~ (Restore Edge Blur)", desc: "restore base style edge blur (0)", params: [], defaults: {} },
    "frz~": { name: "frz~ (Restore Angle Z)", desc: "restore base style rotation angle", params: [], defaults: {} },
    "fr~": { name: "fr~ (Restore Angle Z)", desc: "restore base style rotation angle", params: [], defaults: {} },
    "frx~": { name: "frx~ (Restore Angle X)", desc: "restore base style angle X (0)", params: [], defaults: {} },
    "fry~": { name: "fry~ (Restore Angle Y)", desc: "restore base style angle Y (0)", params: [], defaults: {} },
    "frxy~": { name: "frxy~ (Restore Angle X+Y)", desc: "restore base style angles X and Y (0)", params: [], defaults: {} },
    "frxz~": { name: "frxz~ (Restore Angle X+Z)", desc: "restore base style angles X and Z", params: [], defaults: {} },
    "fryz~": { name: "fryz~ (Restore Angle Y+Z)", desc: "restore base style angles Y and Z", params: [], defaults: {} },
    "frxyz~": { name: "frxyz~ (Restore Angle X+Y+Z)", desc: "restore base style angles X, Y and Z", params: [], defaults: {} },
    "fax~": { name: "fax~ (Restore Shear X)", desc: "restore base style shear X (0)", params: [], defaults: {} },
    "fay~": { name: "fay~ (Restore Shear Y)", desc: "restore base style shear Y (0)", params: [], defaults: {} },
    "faxy~": { name: "faxy~ (Restore Shear X+Y)", desc: "restore base style shear X and Y (0)", params: [], defaults: {} },
    "b~": { name: "b~ (Restore Bold)", desc: "restore base style bold flag", params: [], defaults: {} },
    "i~": { name: "i~ (Restore Italic)", desc: "restore base style italic flag", params: [], defaults: {} },
    "u~": { name: "u~ (Restore Underline)", desc: "restore base style underline flag", params: [], defaults: {} },
    "s~": { name: "s~ (Restore Strikeout)", desc: "restore base style strikeout flag", params: [], defaults: {} },

    // Style Ratio Tags (r)
    "fscxyr": { name: "fscxyr (Scale X+Y Ratio)", desc: "multiply base style scale X and Y by ratio", params: ["ratio"], defaults: { ratio: "1.0" } },
    "fscxr": { name: "fscxr (Scale X Ratio)", desc: "multiply base style scale X by ratio", params: ["ratio"], defaults: { ratio: "1.0" } },
    "fscyr": { name: "fscyr (Scale Y Ratio)", desc: "multiply base style scale Y by ratio", params: ["ratio"], defaults: { ratio: "1.0" } },
    "fsr": { name: "fsr (Font Size Ratio)", desc: "multiply base style font size by ratio", params: ["ratio"], defaults: { ratio: "1.0" } },

    // Stochastic Tags (R)
    "cR": { name: "cR (Random Color 1)", desc: "random primary color between two samples", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "1cR": { name: "1cR (Random Color 1)", desc: "random primary color between two samples", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "2cR": { name: "2cR (Random Color 2)", desc: "random secondary color between two samples", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "3cR": { name: "3cR (Random Color 3)", desc: "random outline color between two samples", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "4cR": { name: "4cR (Random Color 4)", desc: "random shadow color between two samples", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "134cR": { name: "134cR (Random Color 1+3+4)", desc: "random color applied to channels 1, 3 and 4", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "13cR": { name: "13cR (Random Color 1+3)", desc: "random color applied to channels 1 and 3", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "14cR": { name: "14cR (Random Color 1+4)", desc: "random color applied to channels 1 and 4", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "34cR": { name: "34cR (Random Color 3+4)", desc: "random color applied to channels 3 and 4", params: ["min", "max"], defaults: { min: "&HFFFFFF&", max: "&H000000&" } },
    "alphaR": { name: "alphaR (Random Alpha)", desc: "stochastic transparency", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "1aR": { name: "1aR (Random Alpha 1)", desc: "stochastic primary alpha", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "2aR": { name: "2aR (Random Alpha 2)", desc: "stochastic secondary alpha", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "3aR": { name: "3aR (Random Alpha 3)", desc: "stochastic outline alpha", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "4aR": { name: "4aR (Random Alpha 4)", desc: "stochastic shadow alpha", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "134aR": { name: "134aR (Random Alpha 1+3+4)", desc: "stochastic alpha applied to channels 1, 3 and 4", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "13aR": { name: "13aR (Random Alpha 1+3)", desc: "stochastic alpha applied to channels 1 and 3", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "14aR": { name: "14aR (Random Alpha 1+4)", desc: "stochastic alpha applied to channels 1 and 4", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "34aR": { name: "34aR (Random Alpha 3+4)", desc: "stochastic alpha applied to channels 3 and 4", params: ["min", "max", "step"], defaults: { min: "0", max: "255", step: "1" } },
    "fscxyR": { name: "fscxyR (Random Scale X+Y)", desc: "stochastic proportional scale X and Y", params: ["min", "max", "step"], defaults: { min: "80", max: "120", step: "1" } },
    "fscxR": { name: "fscxR (Random Scale X)", desc: "stochastic horizontal scale", params: ["min", "max", "step"], defaults: { min: "80", max: "120", step: "1" } },
    "fscyR": { name: "fscyR (Random Scale Y)", desc: "stochastic vertical scale", params: ["min", "max", "step"], defaults: { min: "80", max: "120", step: "1" } },
    "frzR": { name: "frzR (Random Rotate Z)", desc: "stochastic rotation angle Z", params: ["min", "max", "step"], defaults: { min: "-15", max: "15", step: "1" } },
    "frxR": { name: "frxR (Random Rotate X)", desc: "stochastic rotation angle X", params: ["min", "max", "step"], defaults: { min: "-30", max: "30", step: "1" } },
    "fryR": { name: "fryR (Random Rotate Y)", desc: "stochastic rotation angle Y", params: ["min", "max", "step"], defaults: { min: "-30", max: "30", step: "1" } },
    "frxyR": { name: "frxyR (Random Rotate X+Y)", desc: "stochastic rotation angles X and Y", params: ["min", "max", "step"], defaults: { min: "-20", max: "20", step: "1" } },
    "frxzR": { name: "frxzR (Random Rotate X+Z)", desc: "stochastic rotation angles X and Z", params: ["min", "max", "step"], defaults: { min: "-20", max: "20", step: "1" } },
    "fryzR": { name: "fryzR (Random Rotate Y+Z)", desc: "stochastic rotation angles Y and Z", params: ["min", "max", "step"], defaults: { min: "-20", max: "20", step: "1" } },
    "frxyzR": { name: "frxyzR (Random Rotate X+Y+Z)", desc: "stochastic rotation angles X, Y and Z", params: ["min", "max", "step"], defaults: { min: "-20", max: "20", step: "1" } },
    "bordR": { name: "bordR (Random Outline)", desc: "stochastic outline width", params: ["min", "max", "step"], defaults: { min: "0", max: "5", step: "0.5" } },
    "shadR": { name: "shadR (Random Shadow)", desc: "stochastic shadow distance", params: ["min", "max", "step"], defaults: { min: "0", max: "8", step: "1" } },
    "bsR": { name: "bsR (Random Border+Shadow)", desc: "stochastic border and shadow width", params: ["min", "max", "step"], defaults: { min: "0", max: "5", step: "0.5" } },
    "blurR": { name: "blurR (Random Blur)", desc: "stochastic gaussian blur", params: ["min", "max", "step"], defaults: { min: "0", max: "4", step: "0.5" } },
    "fsR": { name: "fsR (Random Font Size)", desc: "stochastic font size", params: ["min", "max", "step"], defaults: { min: "16", max: "32", step: "1" } },
    "fspR": { name: "fspR (Random Spacing)", desc: "stochastic letter spacing", params: ["min", "max", "step"], defaults: { min: "-2", max: "10", step: "1" } }
        };

        function getParamValueForPreview(node, paramName, visited) {
            visited = visited || new Set();
            if (visited.has(node.id)) return String(node.properties ? (node.properties[paramName] || "") : "");
            visited.add(node.id);

            if (!node.inputs) return String(node.properties ? (node.properties[paramName] || "") : "");
            const inp = node.inputs.find(i => i.name === paramName);
            if (inp && inp.link !== null && inp.link !== undefined && node.graph && node.graph.links) {
                const link = node.graph.links[inp.link];
                if (link) {
                    const originNode = node.graph.getNodeById(link.origin_id);
                    if (originNode) {
                        const typeName = String(originNode.type || originNode.title || "").toLowerCase();
                        if (typeName.includes("condicionador")) {
                            return getParamValueForPreview(originNode, "If True", visited);
                        }
                        if (typeName.includes("color picker") || originNode.updateColorPickerUI) {
                            if (originNode.properties && Array.isArray(originNode.properties.colors) && originNode.properties.colors.length > 0) {
                                const slotIdx = (link.origin_slot !== undefined && link.origin_slot !== null) ? link.origin_slot : 0;
                                if (slotIdx === 0) {
                                    return originNode.properties.colors.join(", ");
                                }
                                const swatchIdx = Math.min(originNode.properties.colors.length - 1, Math.max(0, slotIdx - 1));
                                const col = originNode.properties.colors[swatchIdx] || originNode.properties.colors[0];
                                return String(col);
                            }
                        }
                        if (originNode.properties) {
                            if (originNode.properties.value !== undefined && originNode.properties.value !== "") {
                                return String(originNode.properties.value);
                            }
                            if (originNode.properties.format !== undefined && originNode.properties.format !== "") {
                                return String(originNode.properties.format);
                            }
                        }
                        if (originNode.widgets && originNode.widgets.length > 0) {
                            const firstW = originNode.widgets[0];
                            if (firstW && firstW.value !== undefined && firstW.value !== null && firstW.value !== "") {
                                return String(firstW.value);
                            }
                        }
                    }
                }
            }
            return String(node.properties && node.properties[paramName] !== undefined ? node.properties[paramName] : "");
        }

        function formatPreviewVal(tagKey, val) {
            val = String(val).trim();
            if (!val) return "";
            if (["c", "1c", "2c", "3c", "4c"].includes(tagKey)) {
                if (val.startsWith("#") && val.length === 7) {
                    const r = val.substring(1, 3);
                    const g = val.substring(3, 5);
                    const b = val.substring(5, 7);
                    return "&H" + (b + g + r).toUpperCase() + "&";
                }
            } else if (["alpha", "1a", "2a", "3a", "4a"].includes(tagKey)) {
                const num = parseInt(val, 10);
                if (!isNaN(num) && !val.includes("&H")) {
                    const hex = Math.max(0, Math.min(255, num)).toString(16).toUpperCase().padStart(2, "0");
                    return "&H" + hex + "&";
                }
            }
            return val;
        }

        const TAG_CATEGORIES = [
            {
                title: "Position & Alignment",
                i18nKey: "ui.picker.tag_cat_pos",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><circle cx="12" cy="12" r="7"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>`,
                tags: ["pos", "move", "org", "an"]
            },
            {
                title: "Color & Transparency",
                i18nKey: "ui.picker.tag_cat_color",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>`,
                tags: ["c", "1c", "2c", "3c", "4c", "alpha", "1a", "2a", "3a", "4a"]
            },
            {
                title: "Scale & Rotation",
                i18nKey: "ui.picker.tag_cat_scale",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/></svg>`,
                tags: ["fscx", "fscy", "frz", "frx", "fry", "fax", "fay"]
            },
            {
                title: "Border, Shadow & Blur",
                i18nKey: "ui.picker.tag_cat_border",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 4v16M4 9h16"/></svg>`,
                tags: ["bord", "xbord", "ybord", "shad", "xshad", "yshad", "blur", "be"]
            },
            {
                title: "Typography & Formatting",
                i18nKey: "ui.picker.tag_cat_typography",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>`,
                tags: ["fn", "fs", "fsp", "b", "i", "u", "s", "r", "q"]
            },
            {
                title: "Karaoke, Fades & Animations",
                i18nKey: "ui.picker.tag_cat_anim",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
                tags: ["k", "kf", "ko", "fad", "fade", "t"]
            },
            {
                title: "Clips & Vectors",
                i18nKey: "ui.picker.tag_cat_clips",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M6 3L18 21M18 3L6 21"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="19" r="2"/></svg>`,
                tags: ["clip", "iclip", "p", "pbo"]
            },
            {
                title: "Dark Tags: Composite & Multi-Channel",
                i18nKey: "ui.picker.tag_cat_dark_composite",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
                tags: ["fscxy", "faxy", "xybord", "xyshad", "bs", "frxy", "frxz", "fryz", "frxyz", "134c", "13c", "14c", "34c", "12c", "23c", "134a", "13a", "14a", "34a", "12a", "23a"]
            },
            {
                title: "Dark Tags: Auto-Origin 3D",
                i18nKey: "ui.picker.tag_cat_dark_auto_org",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/></svg>`,
                tags: ["fro", "frzo", "frxo", "fryo", "frxyo", "frxzo", "fryzo", "frxyzo"]
            },
            {
                title: "Dark Tags: Style Restoration (~)",
                i18nKey: "ui.picker.tag_cat_dark_restore",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>`,
                tags: ["c~", "1c~", "2c~", "3c~", "4c~", "134c~", "13c~", "14c~", "34c~", "alpha~", "1a~", "2a~", "3a~", "4a~", "134a~", "13a~", "14a~", "34a~", "fscxy~", "fscx~", "fscy~", "fs~", "fsp~", "fn~", "an~", "bord~", "xbord~", "ybord~", "xybord~", "shad~", "xshad~", "yshad~", "xyshad~", "bs~", "blur~", "be~", "frz~", "fr~", "frx~", "fry~", "frxy~", "frxz~", "fryz~", "frxyz~", "fax~", "fay~", "faxy~", "b~", "i~", "u~", "s~"]
            },
            {
                title: "Dark Tags: Style Ratio (r)",
                i18nKey: "ui.picker.tag_cat_dark_ratio",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><line x1="19" y1="5" x2="5" y2="19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/></svg>`,
                tags: ["fscxyr", "fscxr", "fscyr", "fsr"]
            },
            {
                title: "Dark Tags: Stochastic (R)",
                i18nKey: "ui.picker.tag_cat_dark_stochastic",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><circle cx="15.5" cy="15.5" r="1.5"/><circle cx="12" cy="12" r="1.5"/></svg>`,
                tags: ["cR", "1cR", "2cR", "3cR", "4cR", "134cR", "13cR", "14cR", "34cR", "alphaR", "1aR", "2aR", "3aR", "4aR", "134aR", "13aR", "14aR", "34aR", "fscxyR", "fscxR", "fscyR", "frzR", "frxR", "fryR", "frxyR", "frxzR", "fryzR", "frxyzR", "bordR", "shadR", "bsR", "blurR", "fsR", "fspR"]
            }
        ];

        function openTagGridPicker(node, widget, event) {
            const existing = document.getElementById("pyxis-tag-picker-overlay");
            if (existing) existing.remove();

            const overlay = document.createElement("div");
            overlay.id = "pyxis-tag-picker-overlay";
            overlay.className = "pyxis-tag-picker-overlay";

            const currentTag = (node.properties.tag_type || "pos").toLowerCase();

            const isEs = window.PyxisI18n && window.PyxisI18n.currentLang === "es";
            const pickerTitle = (window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.tag_title") : (isEs ? "Catálogo de Tags ASS (MultiTag)" : "ASS Tag Catalog (MultiTag)");
            const searchPlaceholder = (window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.tag_search") : "Search tag (e.g. \\pos, \\bord)...";

            overlay.innerHTML = `
                <div class="pyxis-tag-picker-dialog">
                    <div class="pyxis-tag-picker-header">
                        <div class="pyxis-tag-picker-title">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="stroke: var(--accent-primary, #8b5cf6); width:18px; height:18px;"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>
                            <span>${pickerTitle}</span>
                        </div>
                        <input type="text" class="pyxis-tag-picker-search" id="pyxis-tag-picker-search-input" name="pyxis-tag-picker-search-input" placeholder="${searchPlaceholder}" autofocus>
                        <button class="pyxis-modal-close" id="btn-close-tag-picker" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer;">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="width:18px; height:18px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                        </button>
                    </div>
                    <div class="pyxis-tag-picker-body" id="pyxis-tag-picker-body-content">
                    </div>
                </div>
            `;

            document.body.appendChild(overlay);

            const searchInput = overlay.querySelector("#pyxis-tag-picker-search-input");
            const bodyContent = overlay.querySelector("#pyxis-tag-picker-body-content");
            const btnClose = overlay.querySelector("#btn-close-tag-picker");

            function renderTags(filterText = "") {
                const cleanFilter = filterText.toLowerCase().replace(/^\\/, "").trim();
                bodyContent.innerHTML = "";

                let matchCount = 0;

                TAG_CATEGORIES.forEach(cat => {
                    const matchingTags = cat.tags.filter(t => {
                        const def = TAG_DEFINITIONS[t];
                        const nameStr = def ? def.name.toLowerCase() : t;
                        const descStr = def ? def.desc.toLowerCase() : "";
                        return t.toLowerCase().includes(cleanFilter) || nameStr.includes(cleanFilter) || descStr.includes(cleanFilter);
                    });

                    if (matchingTags.length > 0) {
                        matchCount += matchingTags.length;
                        const catDiv = document.createElement("div");
                        catDiv.className = "pyxis-tag-category";

                        const catTitle = document.createElement("div");
                        catTitle.className = "pyxis-tag-cat-title";
                        const catT = (window.PyxisI18n && typeof window.PyxisI18n.t === "function" && cat.i18nKey) ? window.PyxisI18n.t(cat.i18nKey, null, cat.title) : cat.title;
                        catTitle.innerHTML = `${cat.icon || ""} <span>${catT}</span>`;
                        catDiv.appendChild(catTitle);

                        const grid = document.createElement("div");
                        grid.className = "pyxis-tag-grid";

                        matchingTags.forEach(t => {
                            const def = TAG_DEFINITIONS[t];
                            const label = "\\" + t;
                            const translatedDesc = window.PyxisI18n ? window.PyxisI18n.getTagDesc(t) : "";
                            const titleAttr = translatedDesc || (def ? def.desc || def.name : t);

                            const btn = document.createElement("button");
                            btn.className = "pyxis-tag-btn" + (t.toLowerCase() === currentTag ? " active" : "");
                            btn.innerText = label;
                            btn.setAttribute("title", titleAttr);

                            btn.onclick = () => {
                                selectTag(t);
                            };

                            grid.appendChild(btn);
                        });

                        catDiv.appendChild(grid);
                        bodyContent.appendChild(catDiv);
                    }
                });

                if (matchCount === 0) {
                    const emptyMsg = isEs ? `No se encontraron tags que coincidan con "${filterText}"` : `No tags matching "${filterText}"`;
                    bodyContent.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 20px; font-size: 13px;">${emptyMsg}</div>`;
                }
            }

            function selectTag(tagKey) {
                overlay.remove();
                if (node.properties.tag_type !== tagKey) {
                    node.properties.tag_type = tagKey;
                    if (widget) widget.value = tagKey;
                    window.PyxisUINodeLifecycle.reconcileNode(node);
                    window.PyxisUINodeLifecycle.commitNodeState(node, { resize: false, undoTag: "tag-type-change", saveDelay: false });
                }
            }

            renderTags();

            if (searchInput) {
                searchInput.oninput = function() {
                    renderTags(this.value);
                };
                setTimeout(() => searchInput.focus(), 20);
            }

            if (btnClose) {
                btnClose.onclick = () => overlay.remove();
            }

            overlay.onclick = (e) => {
                if (e.target === overlay) overlay.remove();
            };

            const escKeyHandler = (e) => {
                if (e.key === "Escape") {
                    overlay.remove();
                    window.removeEventListener("keydown", escKeyHandler);
                }
            };
            window.addEventListener("keydown", escKeyHandler);
        }

        const SYS_VAR_CATEGORIES = [
            {
                title: "Línea (l. / line.)",
                i18nKey: "ui.categories.line",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M4 6h16M4 12h16M4 18h10"/></svg>`,
                vars: [
                    "l.actor", "l.alpha1", "l.alpha2", "l.alpha3", "l.alpha4",
                    "l.bold", "l.bottom", "l.center", "l.color1", "l.color2", "l.color3", "l.color4",
                    "l.descend", "l.descent", "l.dur", "l.duration", "l.effect", "l.end_time", "l.extlead",
                    "l.fontname", "l.fontsize", "l.height", "l.i", "l.italic", "l.layer", "l.left",
                    "l.margin_b", "l.margin_l", "l.margin_r", "l.margin_t", "l.margin_v", "l.mid_time", "l.middle",
                    "l.n", "l.outline", "l.raw_text", "l.right", "l.scale_x", "l.scale_y", "l.shadow",
                    "l.spacing", "l.start_time", "l.style", "l.text", "l.top", "l.width", "l.x", "l.y"
                ]
            },
            {
                title: "Syllable (syl)",
                i18nKey: "ui.categories.syl",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M4 7h16M4 17h16M7 4v16M17 4v16"/></svg>`,
                vars: [
                    "syl.bottom", "syl.center", "syl.descend", "syl.descent", "syl.dur", "syl.duration",
                    "syl.end_time", "syl.extlead", "syl.height", "syl.i", "syl.left", "syl.mid_time",
                    "syl.middle", "syl.n", "syl.postspace", "syl.postspacewidth", "syl.prespace",
                    "syl.prespacewidth", "syl.right", "syl.start_time", "syl.syl_end", "syl.syl_mid",
                    "syl.syl_start", "syl.text", "syl.top", "syl.width", "syl.x", "syl.y"
                ]
            },
            {
                title: "Character (char)",
                i18nKey: "ui.categories.char",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>`,
                vars: [
                    "char.bottom", "char.center", "char.char_end", "char.char_mid", "char.char_start",
                    "char.descend", "char.descent", "char.dur", "char.duration", "char.end_time",
                    "char.extlead", "char.height", "char.i", "char.left", "char.mid_time",
                    "char.middle", "char.n", "char.right", "char.start_time", "char.syl_end",
                    "char.syl_mid", "char.syl_start", "char.text", "char.top", "char.width", "char.x", "char.y"
                ]
            },
            {
                title: "Word (word)",
                i18nKey: "ui.categories.word",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h10M7 9h4"/></svg>`,
                vars: [
                    "word.bottom", "word.center", "word.descend", "word.descent", "word.dur", "word.duration",
                    "word.end_time", "word.extlead", "word.height", "word.i", "word.left", "word.mid_time",
                    "word.middle", "word.n", "word.right", "word.start_time", "word.text", "word.top",
                    "word.width", "word.word_end", "word.word_mid", "word.word_start", "word.x", "word.y"
                ]
            },
            {
                title: "Effect & Modulation (fx)",
                i18nKey: "ui.categories.fx",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>`,
                vars: [
                    "fx.dur", "fx.end_time", "fx.i", "fx.module", "fx.n", "fx.pos_x", "fx.pos_y", "fx.start_time"
                ]
            },
            {
                title: "Loops & Globals",
                i18nKey: "ui.categories.loops",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>`,
                vars: [
                    "frame_dur", "i", "j", "maxj", "module", "n", "ratio"
                ]
            },
            {
                title: "Temporal Offset (time)",
                i18nKey: "ui.categories.time",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`,
                vars: [
                    "time.lead_in", "time.lead_out", "time.loop_1", "time.loop_2", "time.middle_1", "time.middle_2"
                ]
            },
            {
                title: "Ink Metrics (ink)",
                i18nKey: "ui.categories.ink",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>`,
                vars: [
                    "ink.bottom", "ink.center", "ink.char.bottom", "ink.char.center", "ink.char.height",
                    "ink.char.left", "ink.char.middle", "ink.char.right", "ink.char.top", "ink.char.width",
                    "ink.char.x", "ink.char.y", "ink.height", "ink.l.bottom", "ink.l.center", "ink.l.height",
                    "ink.l.left", "ink.l.middle", "ink.l.right", "ink.l.top", "ink.l.width", "ink.l.x", "ink.l.y",
                    "ink.left", "ink.middle", "ink.right", "ink.syl.bottom", "ink.syl.center", "ink.syl.height",
                    "ink.syl.left", "ink.syl.middle", "ink.syl.right", "ink.syl.top", "ink.syl.width",
                    "ink.syl.x", "ink.syl.y", "ink.top", "ink.width", "ink.word.bottom", "ink.word.center",
                    "ink.word.height", "ink.word.left", "ink.word.middle", "ink.word.right", "ink.word.top",
                    "ink.word.width", "ink.word.x", "ink.word.y", "ink.x", "ink.y"
                ]
            },
            {
                title: "Meta / Project (meta)",
                i18nKey: "ui.categories.meta",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>`,
                vars: [
                    "meta.res_x", "meta.res_y"
                ]
            },
            {
                title: "Neighbors & Context (prev / next)",
                i18nKey: "ui.categories.neighbors",
                icon: `<svg class="svg-icon" viewBox="0 0 24 24" style="width:14px; height:14px; stroke:var(--accent-primary, #8b5cf6); fill:none; stroke-width:2;"><path d="m11 17-5-5 5-5M18 17l-5-5 5-5"/></svg>`,
                vars: [
                    "has_next", "has_prev", "is_first", "is_last",
                    "next.bottom", "next.center", "next.dur", "next.duration", "next.end_time", "next.height",
                    "next.left", "next.middle", "next.right", "next.start_time", "next.text", "next.top",
                    "next.width", "next.x", "next.y",
                    "prev.bottom", "prev.center", "prev.dur", "prev.duration", "prev.end_time", "prev.height",
                    "prev.left", "prev.middle", "prev.right", "prev.start_time", "prev.text", "prev.top",
                    "prev.width", "prev.x", "prev.y"
                ]
            }
        ];

        const ALL_SYS_VARS_LIST = SYS_VAR_CATEGORIES.flatMap(c => c.vars);

        function openSysVarGridPicker(node, widget, event) {
            const existing = document.getElementById("pyxis-sysvar-picker-overlay");
            if (existing) existing.remove();

            const overlay = document.createElement("div");
            overlay.id = "pyxis-sysvar-picker-overlay";
            overlay.className = "pyxis-tag-picker-overlay";

            const currentVar = (node.properties.var_name || "syl.text").trim();

            overlay.innerHTML = `
                <div class="pyxis-tag-picker-dialog">
                    <div class="pyxis-tag-picker-header">
                        <div class="pyxis-tag-picker-title">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="stroke: var(--accent-primary, #8b5cf6); width:18px; height:18px; fill:none; stroke-width:2;"><path d="M4 6h16M4 12h16M4 18h10"/></svg>
                            <span>${(window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.sysvar_title") : "Pyxis System Variables (Sys Var)"}</span>
                        </div>
                        <input type="text" class="pyxis-tag-picker-search" id="pyxis-sysvar-picker-search-input" name="pyxis-sysvar-picker-search-input" placeholder="${(window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.sysvar_search") : "Search variable (e.g. l.text, syl.dur, fx.pos_x)..."}" autofocus>
                        <button class="pyxis-modal-close" id="btn-close-sysvar-picker" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer;">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="width:18px; height:18px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                        </button>
                    </div>
                    <div class="pyxis-tag-picker-body" id="pyxis-sysvar-picker-body-content">
                    </div>
                </div>
            `;

            document.body.appendChild(overlay);

            const searchInput = overlay.querySelector("#pyxis-sysvar-picker-search-input");
            const bodyContent = overlay.querySelector("#pyxis-sysvar-picker-body-content");
            const btnClose = overlay.querySelector("#btn-close-sysvar-picker");

            function renderVars(filterText = "") {
                const cleanFilter = filterText.toLowerCase().trim();
                bodyContent.innerHTML = "";

                let matchCount = 0;

                SYS_VAR_CATEGORIES.forEach(cat => {
                    const matchingVars = cat.vars
                        .filter(v => v.toLowerCase().includes(cleanFilter))
                        .sort((a, b) => a.localeCompare(b));

                    if (matchingVars.length > 0) {
                        matchCount += matchingVars.length;
                        const catDiv = document.createElement("div");
                        catDiv.className = "pyxis-tag-category";

                        const catTitle = document.createElement("div");
                        catTitle.className = "pyxis-tag-cat-title";
                        const catT = (window.PyxisI18n && typeof window.PyxisI18n.t === "function" && cat.i18nKey) ? window.PyxisI18n.t(cat.i18nKey, null, cat.title) : cat.title;
                        catTitle.innerHTML = `${cat.icon || ""} <span>${catT}</span>`;
                        catDiv.appendChild(catTitle);

                        const grid = document.createElement("div");
                        grid.className = "pyxis-tag-grid";

                        matchingVars.forEach(v => {
                            const btn = document.createElement("button");
                            const isAct = (v === currentVar || (v.startsWith("l.") && currentVar === "line." + v.slice(2)) || (v.startsWith("line.") && currentVar === "l." + v.slice(5)));
                            btn.className = "pyxis-tag-btn" + (isAct ? " active" : "");
                            btn.innerText = v;
                            btn.setAttribute("title", v);

                            btn.onclick = () => {
                                selectVar(v);
                            };

                            grid.appendChild(btn);
                        });

                        catDiv.appendChild(grid);
                        bodyContent.appendChild(catDiv);
                    }
                });

                if (matchCount === 0) {
                    bodyContent.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 20px; font-size: 13px;">No se encontraron variables que coincidan con "${filterText}"</div>`;
                }

                setTimeout(() => {
                    const activeBtn = bodyContent.querySelector(".pyxis-tag-btn.active");
                    if (activeBtn) {
                        activeBtn.scrollIntoView({ block: "center", behavior: "instant" });
                    }
                }, 30);
            }

            function selectVar(vName) {
                overlay.remove();
                if (node.properties.var_name !== vName) {
                    node.properties.var_name = vName;
                    if (node.properties.modo !== undefined) delete node.properties.modo;
                    if (widget) widget.value = vName;
                    window.PyxisUINodeLifecycle.reconcileNode(node);
                    window.PyxisUINodeLifecycle.commitNodeState(node, { resize: false, undoTag: "sysvar-type-change", saveDelay: false });
                }
            }

            renderVars();

            if (searchInput) {
                searchInput.oninput = function() {
                    renderVars(this.value);
                };
                setTimeout(() => searchInput.focus(), 20);
            }

            if (btnClose) {
                btnClose.onclick = () => overlay.remove();
            }

            overlay.onclick = (e) => {
                if (e.target === overlay) overlay.remove();
            };

            const escKeyHandler = (e) => {
                if (e.key === "Escape") {
                    overlay.remove();
                    window.removeEventListener("keydown", escKeyHandler);
                }
            };
            window.addEventListener("keydown", escKeyHandler);
        }

        const MESH_DEFINITIONS = {
            "Grid 1D/2D": { cat: "Standard Grid", name: "Grid 1D/2D", desc: "Rectangular slicing by rows and columns", svg: `<path d="M 0 16 H 48 M 0 32 H 48 M 16 0 V 48 M 32 0 V 48" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" fill="none"/>` },
            "hex": { cat: "Polygonal & Organic", name: "hex (Hexagonal)", desc: "Honeycomb / hexagonal grid", svg: `<path d="M 16 4 L 32 4 L 40 18 L 32 32 L 16 32 L 8 18 Z M 40 18 L 48 18 M 32 32 L 40 46 M 16 32 L 8 46 M 8 18 L 0 18 M 40 18 L 48 32 L 40 46 L 24 46 L 16 32 M 8 18 L 0 32 L 8 46 L 16 46" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>` },
            "tri": { cat: "Polygonal & Organic", name: "tri (Triangular)", desc: "Equilateral triangle grid", svg: `<polygon points="24,4 44,40 4,40" stroke="#a7f3d0" stroke-width="2" fill="none"/><line x1="24" y1="4" x2="24" y2="40" stroke="#a7f3d0" stroke-width="2"/><line x1="14" y1="22" x2="34" y2="22" stroke="#a7f3d0" stroke-width="2"/>` },
            "dia": { cat: "Polygonal & Organic", name: "dia (Diamond)", desc: "Diagonal rhombus grid", svg: `<path d="M 24 4 L 44 24 L 24 44 L 4 24 Z M 24 4 V 44 M 4 24 H 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "ring": { cat: "Technology & Networks", name: "ring (Rings)", desc: "Concentric radial circles", svg: `<circle cx="24" cy="24" r="6" stroke="#a7f3d0" stroke-width="2" fill="none"/><circle cx="24" cy="24" r="13" stroke="#a7f3d0" stroke-width="2" fill="none"/><circle cx="24" cy="24" r="20" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "voronoi": { cat: "Polygonal & Organic", name: "voronoi (Voronoi)", desc: "Organic tessellation / biological cells", svg: `<path d="M 8 8 L 24 16 L 40 8 M 24 16 L 20 36 M 24 16 L 38 28 M 8 8 L 4 28 L 20 36 M 40 8 L 44 26 L 38 28 M 20 36 L 24 44 M 38 28 L 24 44" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" fill="none"/>` },
            "delaunay": { cat: "Polygonal & Organic", name: "delaunay", desc: "Connected geometric triangulation", svg: `<path d="M 6 10 L 26 4 L 42 16 L 38 40 L 14 44 L 6 10 Z M 6 10 L 42 16 M 26 4 L 38 40 M 14 44 L 26 4 L 42 16 M 14 44 L 42 16" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" fill="none"/>` },
            "brick": { cat: "Architecture & Walls", name: "brick (Brick)", desc: "Offset brick wall", svg: `<path d="M 0 12 H 48 M 0 24 H 48 M 0 36 H 48 M 24 0 V 12 M 0 12 V 24 M 48 12 V 24 M 24 24 V 36 M 12 36 V 48 M 36 36 V 48" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "jigsaw": { cat: "Technology & Networks", name: "jigsaw (Puzzle)", desc: "Interlocking puzzle pieces", svg: `<path d="M 4 24 C 14 20 14 28 24 24 C 34 20 34 28 44 24 M 24 4 C 20 14 28 14 24 24 C 20 34 28 34 24 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "circuit": { cat: "Technology & Networks", name: "circuit (Circuit)", desc: "90-degree PCB traces", svg: `<path d="M 4 12 H 20 V 28 H 36 V 44 M 28 4 V 16 H 44 M 4 36 H 16 V 44" stroke="#a7f3d0" stroke-width="2" fill="none"/><circle cx="20" cy="12" r="3" fill="#a7f3d0"/><circle cx="36" cy="28" r="3" fill="#a7f3d0"/>` },
            "kagome": { cat: "Polygonal & Organic", name: "kagome (Japanese)", desc: "6-point tri-hexagonal weave", svg: `<path d="M 12 4 L 36 4 L 44 24 L 36 44 L 12 44 L 4 24 Z M 12 4 L 36 44 M 36 4 L 12 44 M 4 24 H 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "rhombille": { cat: "Polygonal & Organic", name: "rhombille (3D)", desc: "3D rhombic cubes", svg: `<path d="M 24 4 L 44 14 L 24 24 L 4 14 Z M 4 14 V 34 L 24 44 V 24 Z M 44 14 V 34 L 24 44 V 24 Z" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "herringbone": { cat: "Waves & Art", name: "herringbone (Chevron)", desc: "Herringbone / zigzag pattern", svg: `<path d="M 6 6 L 24 20 L 42 6 M 6 18 L 24 32 L 42 18 M 6 30 L 24 44 L 42 30 M 24 6 V 44 M 6 6 V 42 M 42 6 V 42 M 6 20 L 24 6 M 24 32 L 42 18 M 6 32 L 24 18 M 24 44 L 42 30" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>` },
            "mondrian": { cat: "Architecture & Walls", name: "mondrian", desc: "Abstract rectangular composition", svg: `<path d="M 0 18 H 48 M 0 34 H 48 M 16 0 V 34 M 32 18 V 48 M 8 34 V 48" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "truchet": { cat: "Waves & Art", name: "truchet (Curves)", desc: "Interlaced modular arcs", svg: `<path d="M 0 24 A 24 24 0 0 1 24 0 M 24 48 A 24 24 0 0 1 48 24 M 24 0 A 24 24 0 0 1 48 24 M 0 24 A 24 24 0 0 0 24 48" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "scallop": { cat: "Waves & Art", name: "scallop (Scales)", desc: "Overlapping wave arcs", svg: `<path d="M 0 16 A 12 12 0 0 1 24 16 A 12 12 0 0 1 48 16 M -12 32 A 12 12 0 0 1 12 32 A 12 12 0 0 1 36 32 A 12 12 0 0 1 60 32" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "ashlar": { cat: "Architecture & Walls", name: "ashlar (Masonry)", desc: "Ashlar stone masonry wall", svg: `<path d="M 0 14 H 48 M 0 30 H 48 M 14 0 V 14 M 34 0 V 14 M 22 14 V 30 M 8 30 V 48 M 38 30 V 48" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "bez": { cat: "Waves & Art", name: "bez (Bézier)", desc: "Fluid waves in Bézier curves", svg: `<path d="M 0 12 C 16 0 32 24 48 12 M 0 24 C 16 12 32 36 48 24 M 0 36 C 16 24 32 48 48 36" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "octagon": { cat: "Polygonal & Organic", name: "octagon", desc: "Interlocking octagons and squares", svg: `<path d="M 12 4 H 36 L 44 12 V 36 L 36 44 H 12 L 4 36 V 12 Z M 12 4 V 44 M 36 4 V 44 M 4 12 H 44 M 4 36 H 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "ray": { cat: "Technology & Networks", name: "ray (Radial Rays)", desc: "Divergent fan rays", svg: `<path d="M 4 4 L 44 44 M 4 24 L 44 24 M 4 44 L 44 4 M 24 4 L 24 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "web": { cat: "Technology & Networks", name: "web (Spiderweb)", desc: "Concentric radial polygonal web", svg: `<path d="M 24 4 L 44 24 L 24 44 L 4 24 Z M 24 12 L 36 24 L 24 36 L 12 24 Z M 24 4 V 44 M 4 24 H 44 M 10 10 L 38 38 M 38 10 L 10 38" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "quad": { cat: "Architecture & Walls", name: "quad (Quadrilateral)", desc: "Progressive quadrilateral subdivision", svg: `<path d="M 4 4 H 44 V 44 H 4 Z M 4 24 H 44 M 24 4 V 44 M 14 4 V 24 M 4 14 H 24 M 24 34 H 44 M 34 24 V 44" stroke="#a7f3d0" stroke-width="2" fill="none"/>` },
            "pattern": { cat: "Architecture & Walls", name: "pattern (Modular)", desc: "Repeating pattern of composite shapes", svg: `<rect x="8" y="8" width="14" height="14" stroke="#a7f3d0" stroke-width="2" fill="none"/><rect x="26" y="26" width="14" height="14" stroke="#a7f3d0" stroke-width="2" fill="none"/><circle cx="33" cy="15" r="7" stroke="#a7f3d0" stroke-width="2" fill="none"/><circle cx="15" cy="33" r="7" stroke="#a7f3d0" stroke-width="2" fill="none"/>` }
        };

        const MESH_KEY_TO_CANONICAL_CUT = {
            "voronoi_seeded": "voronoi_seeded",
            "path_segments": "path_segments",
            "Grid 1D/2D": "grid",
            "hex": "hex",
            "tri": "tri",
            "dia": "diamond",
            "ring": "rings",
            "voronoi": "voronoi",
            "delaunay": "delaunay",
            "brick": "brick",
            "jigsaw": "jigsaw",
            "circuit": "circuit",
            "kagome": "kagome",
            "rhombille": "cubes",
            "herringbone": "herringbone",
            "mondrian": "mondrian",
            "truchet": "truchet",
            "scallop": "scallop",
            "ashlar": "ashlar",
            "bez": "bezier",
            "octagon": "octagon",
            "ray": "rays",
            "web": "web",
            "quad": "quad",
            "pattern": "modular"
        };

        function openMeshGridPicker(node, widget, event, options) {
            const existing = document.getElementById("pyxis-mesh-picker-overlay");
            if (existing) existing.remove();

            const opts = options || {};
            const targetProp = opts.propKey || "mode";
            const includeSeeded = Boolean(opts.includeSeeded);
            const canonicalCutOutput = (targetProp === "cut_mode");

            const defs = {};
            if (includeSeeded) {
                defs["voronoi_seeded"] = {
                    cat: "Adaptive Partition",
                    name: window.t ? window.t("nodes.distort3.seeded_name") : "Voronoi (Seeds)",
                    desc: window.t ? window.t("nodes.distort3.seeded_desc") : "Exact Voronoi cells driven by source island centroids",
                    svg: `<path d="M 4 20 L 20 14 L 44 18 M 20 14 L 18 44 M 20 14 L 32 32 L 44 42 M 32 32 L 18 44" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" fill="none"/><circle cx="12" cy="10" r="2.5" fill="#38bdf8"/><circle cx="34" cy="10" r="2.5" fill="#38bdf8"/><circle cx="11" cy="30" r="2.5" fill="#38bdf8"/><circle cx="32" cy="24" r="2.5" fill="#38bdf8"/><circle cx="29" cy="40" r="2.5" fill="#38bdf8"/>`
                };
                defs["path_segments"] = {
                    cat: "Adaptive Partition",
                    name: window.t ? window.t("nodes.distort3.path_seg_name") : "Path Segments",
                    desc: window.t ? window.t("nodes.distort3.path_seg_desc") : "Cuts perpendicular to strokes following geodesic path length",
                    svg: `<path d="M 8 36 C 8 14 26 8 40 14" stroke="#a7f3d0" stroke-width="8" stroke-linecap="round" fill="none" opacity="0.35"/><path d="M 8 36 C 8 14 26 8 40 14" stroke="#a7f3d0" stroke-width="2" stroke-linecap="round" fill="none"/><line x1="6" y1="26" x2="18" y2="28" stroke="#38bdf8" stroke-width="2"/><line x1="15" y1="10" x2="23" y2="20" stroke="#38bdf8" stroke-width="2"/><line x1="30" y1="6" x2="29" y2="18" stroke="#38bdf8" stroke-width="2"/>`
                };
            }
            Object.keys(MESH_DEFINITIONS).forEach(k => { defs[k] = MESH_DEFINITIONS[k]; });

            const overlay = document.createElement("div");
            overlay.id = "pyxis-mesh-picker-overlay";
            overlay.className = "pyxis-mesh-picker-overlay";

            const rawCurrent = String((node.properties && node.properties[targetProp]) || (includeSeeded ? "voronoi_seeded" : "Grid 1D/2D"));
            const currentMesh = canonicalCutOutput
                ? (Object.keys(MESH_KEY_TO_CANONICAL_CUT).find(k => MESH_KEY_TO_CANONICAL_CUT[k] === rawCurrent.toLowerCase()) || rawCurrent)
                : rawCurrent;

            const modalTitle = canonicalCutOutput
                ? (window.t ? window.t("ui.picker.cut_mode_title") : "Partition Cut Engine Gallery (Distort3)")
                : (window.t ? window.t("ui.picker.mesh_title") : "Mesh & Cut Patterns Gallery (Shape Slicer)");

            overlay.innerHTML = `
                <div class="pyxis-mesh-picker-dialog">
                    <div class="pyxis-tag-picker-header">
                        <div class="pyxis-tag-picker-title">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="stroke: var(--accent-primary, #8b5cf6); width:18px; height:18px;"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>
                            <span>${modalTitle}</span>
                        </div>
                        <input type="text" class="pyxis-tag-picker-search" id="pyxis-mesh-picker-search-input" name="pyxis-mesh-picker-search-input" placeholder="${window.t ? window.t("ui.picker.mesh_search") : "Search engine (e.g. voronoi, hex, bez)..."}" autofocus>
                        <button class="pyxis-modal-close" id="btn-close-mesh-picker" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer;">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="width:18px; height:18px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                        </button>
                    </div>
                    <div class="pyxis-tag-picker-body" id="pyxis-mesh-picker-body-content">
                    </div>
                </div>
            `;

            document.body.appendChild(overlay);

            const searchInput = overlay.querySelector("#pyxis-mesh-picker-search-input");
            const bodyContent = overlay.querySelector("#pyxis-mesh-picker-body-content");
            const btnClose = overlay.querySelector("#btn-close-mesh-picker");

            const categories = Array.from(new Set(Object.values(defs).map(m => m.cat)));

            function renderMeshes(filterText = "") {
                const cleanFilter = filterText.toLowerCase().trim();
                bodyContent.innerHTML = "";
                let matchCount = 0;

                categories.forEach(catName => {
                    const keys = Object.keys(defs).filter(k => {
                        const m = defs[k];
                        if (m.cat !== catName) return false;
                        if (!cleanFilter) return true;
                        const canonicalAlias = MESH_KEY_TO_CANONICAL_CUT[k] || k;
                        return k.toLowerCase().includes(cleanFilter) || canonicalAlias.toLowerCase().includes(cleanFilter) || m.name.toLowerCase().includes(cleanFilter) || m.desc.toLowerCase().includes(cleanFilter);
                    });

                    if (keys.length > 0) {
                        matchCount += keys.length;
                        const catDiv = document.createElement("div");
                        catDiv.className = "pyxis-tag-category";

                        const catTitle = document.createElement("div");
                        catTitle.className = "pyxis-tag-cat-title";
                        catTitle.innerHTML = `<span>${catName}</span>`;
                        catDiv.appendChild(catTitle);

                        const grid = document.createElement("div");
                        grid.className = "pyxis-mesh-grid";

                        keys.forEach(k => {
                            const def = defs[k];
                            const card = document.createElement("div");
                            card.className = "pyxis-mesh-card" + (k === currentMesh ? " active" : "");

                            card.innerHTML = `
                                <div class="pyxis-mesh-svg-box">
                                    <svg viewBox="0 0 48 48" style="width:40px; height:40px;">
                                        ${def.svg}
                                    </svg>
                                </div>
                                <div class="pyxis-mesh-title">${def.name}</div>
                                <div class="pyxis-mesh-desc">${def.desc}</div>
                            `;

                            card.onclick = () => {
                                selectMesh(k);
                            };

                            grid.appendChild(card);
                        });

                        catDiv.appendChild(grid);
                        bodyContent.appendChild(catDiv);
                    }
                });

                if (matchCount === 0) {
                    bodyContent.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 20px; font-size: 13px;">${window.t ? window.t("ui.picker.mesh_not_found", {query: filterText}) : `No mesh engines found matching "${filterText}"`}</div>`;
                }
            }

            function selectMesh(meshKey) {
                overlay.remove();
                const valueToStore = canonicalCutOutput ? (MESH_KEY_TO_CANONICAL_CUT[meshKey] || meshKey) : meshKey;
                if (!node.properties) node.properties = {};
                if (node.properties[targetProp] !== valueToStore) {
                    node.properties[targetProp] = valueToStore;
                    if (targetProp === "mode" && node.properties.modo !== undefined) delete node.properties.modo;
                    if (widget) widget.value = valueToStore;
                    if (targetProp === "mode") {
                        window.PyxisUINodeLifecycle.reconcileNode(node);
                        window.PyxisUINodeLifecycle.commitNodeState(node, { resize: false, undoTag: "mesh-mode-change", saveDelay: false });
                    } else {
                        window.PyxisUINodeLifecycle.reconcileNode(node);
                        window.PyxisUINodeLifecycle.commitNodeState(node, { resize: true, undoTag: "cut-mode-change", saveDelay: 50 });
                    }
                }
            }

            renderMeshes();
            setTimeout(() => {
                const activeCard = bodyContent.querySelector(".pyxis-mesh-card.active");
                if (activeCard) {
                    activeCard.scrollIntoView({ block: "center", behavior: "instant" });
                }
            }, 30);

            if (searchInput) {
                searchInput.oninput = function() {
                    renderMeshes(this.value);
                };
                setTimeout(() => searchInput.focus(), 20);
            }

            if (btnClose) {
                btnClose.onclick = () => overlay.remove();
            }

            overlay.onclick = (e) => {
                if (e.target === overlay) overlay.remove();
            };

            const escKeyHandler = (e) => {
                if (e.key === "Escape") {
                    overlay.remove();
                    window.removeEventListener("keydown", escKeyHandler);
                }
            };
            window.addEventListener("keydown", escKeyHandler);
        }

        const SHAPES_LIB_GALLERY_DEFINITIONS = {
            "circle": { cat: "shapes", name: "circle", desc: "circle (shapes)", path: "m 0 -50 b -28 -50 -50 -28 -50 0 b -50 28 -28 50 0 50 b 28 50 50 28 50 0 b 50 -28 28 -50 0 -50" },
            "triangle": { cat: "shapes", name: "triangle", desc: "triangle (shapes)", path: "m 0 -43 l -50 43 l 50 43 l 0 -43" },
            "rectangle": { cat: "shapes", name: "rectangle", desc: "rectangle (shapes)", path: "m -50 -50 l -50 50 l 50 50 l 50 -50 l -50 -50" },
            "circangle": { cat: "shapes", name: "circangle", desc: "circangle (shapes)", path: "m -30 -50 b -42 -50 -50 -42 -50 -30 l -50 30 b -50 42 -42 50 -30 50 l 30 50 b 42 50 50 42 50 30 l 50 -30 b 50 -42 42 -50 30 -50 l -30 -50" },
            "pixel": { cat: "shapes", name: "pixel", desc: "pixel (shapes)", path: "m -0.5 -0.5 l -0.5 0.5 l 0.5 0.5 l 0.5 -0.5" },
            "pentagon": { cat: "shapes", name: "pentagon", desc: "pentagon (shapes)", path: "m 0 -47.5 l -50 -11.5 l -31 47.5 l 31 47.5 l 50 -11.5 l 0 -47.5" },
            "hexagon": { cat: "shapes", name: "hexagon", desc: "hexagon (shapes)", path: "m 50 0 l 25 -43.301 l -25 -43.301 l -50 0 l -25 43.301 l 25 43.301 l 50 0" },
            "octagon": { cat: "shapes", name: "octagon", desc: "octagon (shapes)", path: "m -21 -50 l -50 -21 l -50 21 l -21 50 l 21 50 l 50 21 l 50 -21 l 21 -50 l -21 -50" },
            "diamond": { cat: "shapes", name: "diamond", desc: "diamond (shapes)", path: "m 0 -50 l -50 0 l 0 50 l 50 0 l 0 -50" },
            "heart": { cat: "hearts", name: "heart", desc: "heart (hearts)", path: "m 0 -28 b -18 -53 -50 -37 -50 -13 b -50 15 -26 18 0 53 b 25 18 50 15 50 -13 b 50 -37 18 -53 0 -28" },
            "heart2t": { cat: "hearts", name: "heart2t", desc: "heart2t (hearts)", path: "m 0 -25 b -18 -50 -50 -34 -50 -10 b -50 18 -26 21 0 50 b 25 21 50 18 50 -10 b 50 -34 18 -50 0 -25 m 29 -23 b 24 -25 26 -30 31 -28 b 40 -24 43 -14 43 -7 b 43 -2 37 -2 37 -7 b 37 -11 36 -20 29 -23" },
            "heartb": { cat: "hearts", name: "heartb", desc: "heartb (hearts)", path: "m 0 -25 b -18 -50 -50 -34 -50 -10 b -50 18 -26 21 0 50 b 25 21 50 18 50 -10 b 50 -34 18 -50 0 -25 l 0 -22 b 19 -48 48 -32 48 -10 b 48 16 24 19 0 47 b -25 19 -48 16 -48 -10 b -48 -32 -19 -48 0 -22" },
            "shine1t": { cat: "shines", name: "shine1t", desc: "shine1t (shines)", path: "m -50 -50 l -3 0 l -50 50 l 0 3 l 50 50 l 3 0 l 50 -50 l 0 -3 l -50 -50 m -8 0 b -8 11 8 11 8 0 b 8 -11 -8 -11 -8 0" },
            "shine2t": { cat: "shines", name: "shine2t", desc: "shine2t (shines)", path: "m -50 -50 l -5 0 l -50 50 l 0 5 l 50 50 l 5 0 l 50 -50 l 0 -5 l -50 -50 m -10 0 b -10 14 10 14 10 0 b 10 -14 -10 -14 -10 0" },
            "shine3t": { cat: "shines", name: "shine3t", desc: "shine3t (shines)", path: "m -50 -50 b -15 -11 11 15 50 50 b 15 11 -11 -15 -50 -50 m 50 -50 b 11 -15 -15 11 -50 50 b -11 15 15 -11 50 -50" },
            "shine4t": { cat: "shines", name: "shine4t", desc: "shine4t (shines)", path: "m 0 50 b 2 19 2 -19 0 -50 b -2 -19 -2 19 0 50 m -50 0 b -19 2 19 2 50 0 b 19 -2 -19 -2 -50 0" },
            "clover": { cat: "specials", name: "clover", desc: "clover (specials)", path: "m -49 46 l -46 53 b -29 46 -6 30 3 3 b 1 20 -10 35 6 45 b 22 53 30 37 27 29 b 35 33 50 29 50 16 b 50 5 37 -1 14 1 b 2 2 1 -3 18 -5 b 35 -7 44 -13 45 -24 b 46 -35 30 -43 20 -34 b 20 -53 -10 -53 -10 -32 b -10 -20 -3 -16 0 -10 b 4 -3 2 1 -3 -6 b -11 -15 -19 -27 -31 -26 b -50 -24 -50 -4 -37 0 b -50 5 -47 27 -31 26 b -11 25 -10 9 1 2 b -8 26 -27 39 -49 46" },
            "feather": { cat: "specials", name: "feather", desc: "feather (specials)", path: "m -50 -50 b -50 -30 -40 -22 -23 -16 b -40 -17 -3 -1 4 5 b 12 12 22 27 28 25 l 30 28 l 40 29 b 44 36 46 44 47 50 l 50 50 b 49 43 46 34 43 28 b 50 6 38 -9 23 -20 l 23 -11 l 19 -22 b 12 -26 5 -27 -1 -31 l -2 -26 l -5 -31 b -19 -40 -37 -38 -50 -50 m 41 24 l 38 25 b 29 -1 7 -10 -4 -15 b -28 -25 -42 -35 -48 -45 b -39 -33 -28 -27 -2 -16 b 14 -9 32 1 41 24" },
            "feather2": { cat: "specials", name: "feather2", desc: "feather2 (specials)", path: "m 49 -17 l 37 -7 b 33 -12 25 -7 25 -2 b 19 -6 18 4 12 2 b 3 2 0 -4 -6 -4 b -12 -10 -19 -14 -29 -17 b -36 -23 -43 -25 -46 -23 b -50 -9 -39 12 -21 18 b -10 24 15 25 28 6 b 33 9 43 4 39 -5 l 50 -16" },
            "gear": { cat: "specials", name: "gear", desc: "gear (specials)", path: "m -47 20.5 l -47 20.5 l -33 19.5 l -25 28.5 l -28 42.5 l -20 47.5 l -10 36.5 l 3 36.5 l 10 49.5 l 20 46.5 l 18 32.5 l 29 23.5 l 42 28.5 l 47 19.5 l 36 10.5 l 36 -3.5 l 50 -11.5 l 46 -20.5 l 32 -18.5 l 24 -28.5 l 27 -42.5 l 20 -46.5 l 10 -35.5 l -4 -36.5 l -12 -49.5 l -20 -47.5 l -20 -31.5 l -30 -23.5 l -44 -26.5 l -49 -18.5 l -37 -8.5 l -38 3.5 l -50 11.5 l -47 20.5 m -26 -0.5 b -26 -34.5 24 -34.5 24 -0.5 b 24 33.5 -26 33.5 -26 -0.5" },
            "bubble": { cat: "specials", name: "bubble", desc: "bubble (specials)", path: "m 0 50 b 28 50 50 28 50 0 b 50 -28 28 -50 0 -50 b -28 -50 -50 -28 -50 0 b -50 28 -28 50 0 50 m 0 -49 b 29 -49 49 -29 49 0 b 49 26 30 43 18 46 b 12 48 16 44 0 44 b -16 44 -12 48 -18 46 b -30 43 -49 28 -49 0 b -49 -28 -28 -49 0 -49 m 38 -28 b 29 -39 25 -36 35 -26 b 42 -12 44 -17 38 -28 m -38 -35 b -38 -31 -32 -31 -32 -35 b -32 -39 -38 -39 -38 -35 m -36 -34 l -35 -20 l -34 -34 l -20 -35 l -34 -36 l -35 -50 l -36 -36 l -50 -35 m 0 44 b 13 44 11 50 2 50 b -8 50 -12 44 0 44" },
            "note1t": { cat: "music", name: "note1t", desc: "note1t (music)", path: "m 5 20 b -12 7 -28 17 -28 32 b -28 43 -19 50 -9 50 b 0 50 12 43 12 23 l 12 -35 b 18 -32 25 -25 28 -14 b 28 -32 20 -42 5 -50 l 5 20" },
            "note2t": { cat: "music", name: "note2t", desc: "note2t (music)", path: "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -23 l 43 -32 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20" },
            "note3t": { cat: "music", name: "note3t", desc: "note3t (music)", path: "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -14 l 43 -23 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20 m -10 -21 l -10 -32 l 43 -42 l 43 -30 l -10 -21" },
            "note4t": { cat: "music", name: "note4t", desc: "note4t (music)", path: "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -22 l 43 -32 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20 m -15 23 l -15 -37 l 48 -48 l 48 9 b 48 27 37 33 29 33 b 20 33 12 27 12 17 b 12 3 26 -6 45 8 l 45 -34 l -12 -23 l -12 24 b -12 41 -23 48 -31 48 b -40 48 -48 41 -48 32 b -48 18 -34 9 -15 23" },
            "star": { cat: "stars", name: "star", desc: "star (stars)", path: "m -12 -11.5 l -50 -11.5 l -19 11.5 l -30 47.5 l 0 24.5 l 31 46.5 l 19 11.5 l 50 -11.5 l 12 -11.5 l 0 -47.5 l -12 -11.5" },
            "star1t": { cat: "stars", name: "star1t", desc: "star1t (stars)", path: "m -50 -12.5 l -21 8.5 l -17 7.5 b -13 -3.5 -8 18.5 -16 10.5 l -20 12.5 l -32 47.5 l -2 25.5 l -2 21.5 b -12 15.5 10 15.5 1 21.5 l 1 25.5 l 31 47.5 l 20 12.5 l 15 10.5 b 7 17.5 13 -3.5 16 7.5 l 21 8.5 l 50 -12.5 l 13 -12.5 l 11 -8.5 b 14 0.5 -3 -11.5 9 -11.5 l 11 -14.5 l 0 -47.5 l -12 -14.5 l -10 -11.5 b 2 -11.5 -14 1.5 -12 -8.5 l -14 -12.5 l -50 -12.5" },
            "star2t": { cat: "stars", name: "star2t", desc: "star2t (stars)", path: "m -19 -32 b -50 -29 -50 -29 -36 0 b -50 29 -50 29 -19 31 b 0 58 0 58 19 31 b 50 29 50 29 36 0 b 50 -29 50 -29 19 -32 b 0 -58 0 -58 -19 -32 l -17 -29 b 0 -42 0 -42 17 -29 b 36 -21 36 -21 33 0 b 36 21 36 21 17 29 b 0 42 0 42 -17 29 b -36 21 -36 21 -33 0 b -36 -21 -36 -21 -17 -29" },
            "star3t": { cat: "stars", name: "star3t", desc: "star3t (stars)", path: "m -19 -32 b -50 -29 -50 -29 -36 0 b -50 29 -50 29 -19 31 b 0 58 0 58 19 31 b 50 29 50 29 36 0 b 50 -29 50 -29 19 -32 b 0 -58 0 -58 -19 -32" },
            "star4t": { cat: "stars", name: "star4t", desc: "star4t (stars)", path: "m -25 14 l -32 3 l -50 29 l -17 29 b -8 14 3 -5 -25 14 m 0 29 l -13 29 l 0 58 l 17 29 b 8 14 -3 -5 0 29 m 25 14 l 19 25 l 50 29 l 33 0 b 16 0 -5 0 25 14 m 25 -15 l 32 -4 l 50 -29 l 17 -29 b 8 -13 -3 5 25 -15 m 0 -29 l 13 -29 l 0 -58 l -17 -29 b -8 -13 3 5 0 -29 m -25 -15 l -19 -26 l -50 -29 l -34 0 b -16 0 4 0 -25 -15" },
            "star5t": { cat: "stars", name: "star5t", desc: "star5t (stars)", path: "m -17 -29 l -50 -29 l 0 58 l 50 -29 l -17 -29 l 0 -58 l 50 29 l -50 29 l -17 -29" },
            "star6t": { cat: "stars", name: "star6t", desc: "star6t (stars)", path: "m -14 -14.5 b -50 -11.5 -50 -11.5 -23 12.5 b -30 47.5 -30 47.5 0 29.5 b 31 47.5 31 47.5 23 12.5 b 50 -11.5 50 -11.5 14 -14.5 b 0 -47.5 0 -47.5 -14 -14.5 m 11 -12.5 b 45 -9.5 45 -9.5 19 11.5 b 28 42.5 28 42.5 0 25.5 b -27 42.5 -27 42.5 -19 11.5 b -44 -9.5 -44 -9.5 -11 -12.5 b 0 -41.5 0 -41.5 11 -12.5" },
            "star7t": { cat: "stars", name: "star7t", desc: "star7t (stars)", path: "m -14 -14.5 b -50 -11.5 -50 -11.5 -23 12.5 b -30 47.5 -30 47.5 0 29.5 b 31 47.5 31 47.5 23 12.5 b 50 -11.5 50 -11.5 14 -14.5 b 0 -47.5 0 -47.5 -14 -14.5" },
            "star8t": { cat: "stars", name: "star8t", desc: "star8t (stars)", path: "m -11 -11.5 b -50 -11.5 -50 -11.5 -19 11.5 b -30 47.5 -30 47.5 0 24.5 b 31 47.5 31 47.5 19 11.5 b 50 -11.5 50 -11.5 12 -11.5 b 0 -47.5 0 -47.5 -11 -11.5" },
            "star9t": { cat: "stars", name: "star9t", desc: "star9t (stars)", path: "m -50 -29 l -34 0 l -50 29 l -17 29 l 0 58 l 17 29 l 50 29 l 34 0 l 50 -29 l 17 -29 l 0 -58 l -17 -29 l -50 -29 l -40 -23 l -13 -23 l 0 -46 l 13 -23 l 40 -23 l 27 0 l 40 23 l 13 23 l 0 46 l -13 23 l -40 23 l -27 0 l -40 -23" },
            "star10t": { cat: "stars", name: "star10t", desc: "star10t (stars)", path: "m -50 -29 l -34 0 l -50 29 l -17 29 l 0 58 l 17 29 l 50 29 l 34 0 l 50 -29 l 17 -29 l 0 -58 l -17 -29 l -50 -29" },
            "sakura": { cat: "sakura", name: "sakura", desc: "sakura (sakura)", path: "m 0 -25 l -15 -65 b -40 -55 -50 -33 -50 -4 b -50 23 -35 52 0 65 b 35 52 50 23 50 -4 b 50 -33 40 -55 15 -65 l 0 -25" },
            "sakura1t": { cat: "sakura", name: "sakura1t", desc: "sakura1t (sakura)", path: "m -9 2 b -27 2 -49 -2 -50 27 b -24 42 -16 21 -6 5 l -39 21 l -9 2 m -3 7 b -12 23 -27 40 0 55 b 26 40 12 23 2 7 l 0 44 l -3 7 m 6 5 b 16 21 23 42 50 27 b 49 -2 27 2 8 2 l 39 21 l 6 5 m -6 -5 b -16 -22 -24 -42 -50 -28 b -49 2 -27 -2 -9 -2 l -39 -22 l -6 -5 m 2 -8 b 12 -23 26 -40 0 -55 b -27 -40 -12 -23 -3 -8 l 0 -43 l 2 -8 m 8 -2 b 27 -2 49 2 50 -28 b 23 -42 16 -22 6 -5 l 39 -22 l 8 -2" },
            "sakura2t": { cat: "sakura", name: "sakura2t", desc: "sakura2t (sakura)", path: "m 0 -5 l 0 -17 l -34 -37 l -50 -29 l -50 -11 l -35 -2 l -23 -11 l -36 -21 l 0 -5 m -4 -3 l -15 -9 l -50 10 l -50 29 l -34 37 l -20 29 l -20 15 l -36 22 l -4 -3 m -4 2 l -16 10 l -16 47 l 0 57 l 16 47 l 16 31 l 2 24 l 0 43 l -4 2 m 0 5 l 0 18 l 34 37 l 50 29 l 50 10 l 35 3 l 23 10 l 37 22 l 0 5 m 4 3 l 16 8 l 50 -11 l 50 -29 l 34 -37 l 19 -29 l 20 -13 l 37 -21 l 4 3 m 4 -2 l 16 -10 l 16 -47 l 0 -57 l -16 -47 l -16 -31 l -2 -23 l 0 -43 l 4 -2" },
            "sakura3t": { cat: "sakura", name: "sakura3t", desc: "sakura3t (sakura)", path: "m -3 -6 b -25 -6 -40 -3 -50 8 l -50 23 l -38 30 b -29 30 -24 25 -19 20 b -17 14 -14 8 -11 3 l -32 12 l -3 -6 m -6 0 b -15 15 -20 29 -18 47 l -3 55 l 10 47 b 11 37 11 30 9 25 b 4 21 0 15 -2 10 l -3 34 l -6 0 m -2 3 b 5 18 16 33 32 37 l 45 29 l 45 14 b 40 9 35 7 28 5 b 23 6 16 7 10 6 l 29 20 l -2 3 m 3 2 b 21 5 41 -1 50 -9 l 50 -24 l 36 -33 b 29 -31 22 -27 18 -22 b 17 -16 15 -10 11 -5 l 30 -15 l 3 2 m 6 -2 b 15 -16 19 -31 18 -47 l 3 -55 l -11 -47 b -12 -40 -12 -34 -9 -28 b -5 -24 -1 -19 2 -14 l 3 -35 l 6 -2 m 2 -6 b -3 -21 -19 -34 -32 -40 l -46 -31 l -46 -16 b -41 -11 -35 -8 -27 -7 b -21 -9 -15 -9 -9 -9 l -28 -22 l 2 -6" },
            "sakura4t": { cat: "sakura", name: "sakura4t", desc: "sakura4t (sakura)", path: "m -8 2 l -32 2 b -50 2 -50 17 -50 29 l -25 29 b -14 29 -10 13 -3 5 l -25 16 l -8 2 m -2 8 l -15 29 b -24 44 -12 50 0 57 l 13 36 b 19 28 7 14 3 5 l 1 30 l -2 8 m 7 5 l 19 28 b 27 43 39 35 50 28 l 39 7 b 33 -2 17 0 6 0 l 28 14 l 7 5 m 8 -2 l 34 -2 b 50 -2 50 -17 50 -28 l 26 -28 b 15 -28 11 -14 3 -4 l 26 -15 l 8 -2 m 2 -8 l 14 -27 b 25 -43 12 -50 0 -57 l -12 -39 b -18 -28 -7 -17 -3 -4 l 0 -30 l 2 -8 m -6 -4 l -17 -27 b -26 -42 -40 -34 -50 -27 l -38 -7 b -31 2 -15 0 -6 0 l -25 -14 l -6 -4" },
            "sakura5t": { cat: "sakura", name: "sakura5t", desc: "sakura5t (sakura)", path: "m -7 2.5 b -17 -3.5 -46 2.5 -46 12.5 b -46 23.5 -36 37.5 -26 37.5 b -17 37.5 -23 21.5 -7 8.5 l -27 15.5 l -7 2.5 m -1 8.5 b -12 12.5 -23 40.5 -15 46.5 b -6 52.5 11 51.5 16 43.5 b 22 36.5 5 32.5 4 11.5 l -1 32.5 l -1 8.5 m 5 6.5 b 5 17.5 25 40.5 35 35.5 b 43 30.5 50 13.5 46 6.5 b 41 -2.5 30 10.5 11 3.5 l 27 16.5 l 5 6.5 m 8 -0.5 b 18 5.5 48 -0.5 48 -11.5 b 48 -21.5 37 -34.5 27 -34.5 b 18 -34.5 24 -19.5 8 -6.5 l 28 -13.5 l 8 -0.5 m 2 -6.5 b 13 -11.5 24 -40.5 16 -46.5 b 7 -52.5 -11 -50.5 -17 -42.5 b -21 -34.5 -5 -30.5 -2 -9.5 l 2 -31.5 l 2 -6.5 m -5 -6.5 b -4 -16.5 -25 -40.5 -35 -34.5 b -44 -28.5 -50 -11.5 -45 -3.5 b -40 5.5 -30 -9.5 -10 -2.5 l -27 -14.5 l -5 -6.5" },
            "sakura6t": { cat: "sakura", name: "sakura6t", desc: "sakura6t (sakura)", path: "m -4 20 b -21 24 -13 44 0 55 b 14 44 22 24 3 20 l 0 35 l -4 20 m -20 6 b -31 -7 -46 10 -50 26 b -35 32 -11 30 -17 13 l -32 16 l -20 6 m 17 13 b 11 30 35 32 50 26 b 46 10 31 -7 20 6 l 32 16 l 17 13 m 3 -21 b 22 -24 14 -45 0 -55 b -13 -45 -21 -23 -4 -21 l 0 -34 l 3 -21 m 19 -7 b 29 5 46 -12 50 -27 b 35 -33 11 -30 17 -14 l 32 -17 l 19 -7 m -16 -14 b -11 -30 -35 -33 -50 -27 b -47 -12 -28 5 -19 -7 l -32 -17 l -16 -14" },
            "sakura7t": { cat: "sakura", name: "sakura7t", desc: "sakura7t (sakura)", path: "m -4 20 b -22 24 -13 44 0 55 b 14 44 22 24 3 20 l 0 35 l -4 20 m -20 6 b -31 -7 -46 10 -50 26 b -35 32 -11 30 -17 13 l -32 16 l -20 6 m 16 13 b 11 30 35 32 50 26 b 46 10 31 -7 19 6 l 32 16 l 16 13 m 3 -21 b 22 -24 14 -45 0 -55 b -13 -45 -22 -24 -4 -21 l 0 -34 l 3 -21 m 19 -7 b 31 5 46 -12 50 -27 b 35 -33 11 -30 16 -14 l 32 -17 l 19 -7 m -17 -14 b -11 -30 -35 -33 -50 -27 b -46 -12 -31 5 -20 -7 l -32 -17 l -17 -14 m 5 -13 b 5 -21 -6 -21 -6 -13 b -6 -5 5 -5 5 -13 m 5 12 b 5 4 -6 4 -6 12 b -6 20 5 20 5 12 m -6 -7 b -6 -15 -17 -15 -17 -7 b -17 1 -6 1 -6 -7 m -6 6 b -6 -2 -17 -2 -17 6 b -17 14 -6 14 -6 6 m 16 -7 b 16 -15 5 -15 5 -7 b 5 1 16 1 16 -7 m 16 6 b 16 -2 5 -2 5 6 b 5 14 16 14 16 6" },
            "snowflake1t": { cat: "snow", name: "snowflake1t", desc: "snowflake1t (snow)", path: "m -20 -9 l -20 -2 l -30 -2 l -30 1 l -20 1 l -20 8 l -34 16 l -48 7 l -50 10 l -37 18 l -49 25 l -47 28 l -35 21 l -35 36 l -32 36 l -32 19 l -18 11 l -11 15 l -17 24 l -14 26 l -8 17 l -2 20 l -2 35 l -18 44 l -16 47 l -2 39 l -2 54 l 2 54 l 2 39 l 16 47 l 17 44 l 2 35 l 2 20 l 8 17 l 14 26 l 17 24 l 11 15 l 17 11 l 32 19 l 32 36 l 35 36 l 35 21 l 47 28 l 49 25 l 37 18 l 50 10 l 48 7 l 34 16 l 20 8 l 20 1 l 30 1 l 30 -2 l 20 -2 l 20 -9 l 34 -17 l 48 -8 l 50 -11 l 37 -19 l 49 -26 l 47 -29 l 35 -22 l 35 -38 l 32 -37 l 32 -20 l 18 -12 l 11 -16 l 17 -24 l 14 -26 l 8 -18 l 2 -21 l 2 -36 l 18 -45 l 16 -48 l 2 -40 l 2 -54 l -2 -54 l -2 -40 l -16 -48 l -18 -45 l -2 -36 l -2 -21 l -8 -18 l -14 -26 l -17 -24 l -11 -16 l -18 -12 l -32 -20 l -32 -37 l -35 -38 l -35 -22 l -47 -29 l -49 -26 l -37 -19 l -50 -11 l -48 -8 l -34 -17 l -20 -9 l -15 -9 l 0 -17 l 15 -9 l 15 8 l 0 16 l -15 8 l -15 -9" },
            "snowflake2t": { cat: "snow", name: "snowflake2t", desc: "snowflake2t (snow)", path: "m -32 -1.5 l -36 -17.5 l -44 -15.5 l -42 -7.5 l -50 -5.5 l -48 2.5 l -32 -1.5 l -29 -2.5 l -18 -4.5 l -8 0.5 l -18 6.5 l -29 4.5 l -31 12.5 l -23 13.5 l -27 15.5 l -42 12.5 l -45 19.5 l -37 21.5 l -39 29.5 l -31 30.5 l -27 15.5 l -23 13.5 l -25 21.5 l -17 23.5 l -15 13.5 l -4 7.5 l -4 18.5 l -12 25.5 l -15 28.5 l -28 40.5 l -22 46.5 l -15 40.5 l -8 46.5 l -2 40.5 l -15 28.5 l -12 25.5 l -5 31.5 l 0 26.5 l 6 31.5 l 12 25.5 l 15 28.5 l 2 40.5 l 9 46.5 l 15 40.5 l 21 46.5 l 28 39.5 l 15 28.5 l 12 25.5 l 4 18.5 l 4 7.5 l 15 13.5 l 17 23.5 l 25 21.5 l 23 13.5 l 27 15.5 l 30 30.5 l 39 29.5 l 37 21.5 l 45 20.5 l 43 12.5 l 27 15.5 l 23 13.5 l 30 12.5 l 28 4.5 l 18 6.5 l 8 0.5 l 18 -4.5 l 28 -2.5 l 31 -1.5 l 47 2.5 l 50 -5.5 l 42 -7.5 l 44 -15.5 l 36 -17.5 l 31 -1.5 l 28 -2.5 l 30 -9.5 l 23 -11.5 l 25 -20.5 l 17 -22.5 l 17 -25.5 l 34 -20.5 l 36 -28.5 l 27 -31.5 l 29 -39.5 l 21 -41.5 l 17 -25.5 l 17 -22.5 l 15 -11.5 l 4 -6.5 l 4 -17.5 l 13 -24.5 l 7 -30.5 l 0 -24.5 l 0 -29.5 l 12 -40.5 l 6 -46.5 l 0 -40.5 l -6 -46.5 l -12 -40.5 l 0 -29.5 l 0 -24.5 l -7 -30.5 l -13 -24.5 l -4 -17.5 l -4 -6.5 l -15 -11.5 l -17 -22.5 l -17 -25.5 l -21 -41.5 l -29 -39.5 l -27 -31.5 l -36 -28.5 l -34 -20.5 l -17 -25.5 l -17 -22.5 l -25 -20.5 l -23 -11.5 l -31 -9.5 l -29 -2.5" },
            "snowflake3t": { cat: "snow", name: "snowflake3t", desc: "snowflake3t (snow)", path: "m -25 -8 l -39 -12 l -50 0 l -39 12 l -25 8 l -31 17 l -33 14 l -44 19 l -36 21 l -39 28 l -28 22 l -30 19 l -18 18 l -28 27 l -26 43 l -11 39 l -6 27 l -1 36 l -6 36 l -6 47 l 0 40 l 6 47 l 6 36 l 1 36 l 6 27 l 11 39 l 26 43 l 28 27 l 18 18 l 30 19 l 28 22 l 38 28 l 36 21 l 44 20 l 33 14 l 31 17 l 25 8 l 38 12 l 50 0 l 38 -12 l 25 -8 l 31 -17 l 33 -14 l 44 -20 l 36 -21 l 38 -29 l 28 -23 l 30 -19 l 18 -18 l 28 -28 l 26 -43 l 11 -39 l 6 -27 l 1 -36 l 6 -36 l 6 -47 l 0 -40 l -6 -47 l -6 -36 l -1 -36 l -7 -27 l -11 -39 l -26 -43 l -28 -28 l -18 -18 l -30 -19 l -28 -23 l -39 -29 l -36 -21 l -44 -20 l -33 -14 l -31 -17 l -25 -8 l -4 0 b -12 0 -21 10 -31 0 l -22 -6 l -4 0 l -2 -4 b -7 -11 -21 -12 -16 -28 l -8 -23 l -2 -4 l 2 -4 l 8 -23 l 16 -28 b 21 -12 6 -11 2 -4 l 4 0 l 22 -6 l 31 -1 b 21 10 12 0 4 0 l 2 4 b 7 11 21 12 16 28 l 8 23 l 2 4 l -2 4 l -8 23 l -16 28 b -21 12 -8 11 -2 4 l -4 0" },
            "flower1t": { cat: "flowers", name: "flower1t", desc: "flower1t (flowers)", path: "m -6 -3.5 b -20 -6.5 -25 -29.5 -50 -11.5 b -40 18.5 -28 20.5 -10 8.5 b -17 21.5 -40 18.5 -30 47.5 b 0 47.5 6 36.5 0 14.5 b 11 27.5 0 47.5 31 47.5 b 40 18.5 31 8.5 10 8.5 b 26 2.5 40 18.5 50 -11.5 b 25 -29.5 15 -25.5 6 -3.5 b 7 -21.5 25 -29.5 0 -47.5 b -25 -29.5 -22 -14.5 -6 -3.5" },
            "flower2t": { cat: "flowers", name: "flower2t", desc: "flower2t (flowers)", path: "m -6 -3.5 b -20 -6.5 -25 -29.5 -50 -11.5 b -40 18.5 -28 20.5 -10 8.5 b -17 21.5 -40 18.5 -30 47.5 b 0 47.5 6 36.5 0 14.5 b 11 27.5 0 47.5 31 47.5 b 40 18.5 31 8.5 10 8.5 b 26 2.5 40 18.5 50 -11.5 b 25 -29.5 15 -25.5 6 -3.5 b 7 -21.5 25 -29.5 0 -47.5 b -25 -29.5 -22 -14.5 -6 -3.5 m -7 -32.5 b -7 -41.5 5 -41.5 5 -32.5 b 5 -23.5 -7 -23.5 -7 -32.5 m -41 -5.5 b -41 -14.5 -29 -14.5 -29 -5.5 b -29 3.5 -41 3.5 -41 -5.5 m -27 34.5 b -27 25.5 -15 25.5 -15 34.5 b -15 43.5 -27 43.5 -27 34.5 m 16 34.5 b 16 25.5 28 25.5 28 34.5 b 28 43.5 16 43.5 16 34.5 m 28 -7.5 b 28 -16.5 40 -16.5 40 -7.5 b 40 1.5 28 1.5 28 -7.5" },
            "flower3t": { cat: "flowers", name: "flower3t", desc: "flower3t (flowers)", path: "m -6 -6 b -20 -9 -25 -32 -50 -14 b -40 16 -28 18 -10 6 b -17 19 -40 16 -30 45 b 0 45 6 34 0 12 b 11 25 0 45 31 45 b 40 16 31 6 10 6 b 26 0 40 16 50 -14 b 25 -32 15 -28 6 -6 b 7 -24 25 -32 0 -50 b -25 -32 -22 -17 -6 -6 m -31 -27 b -31 -36 -19 -36 -19 -27 b -19 -18 -31 -18 -31 -27 m -42 19 b -42 10 -30 10 -30 19 b -30 28 -42 28 -42 19 m -2 41 b -2 32 10 32 10 41 b 10 50 -2 50 -2 41 m 33 12 b 33 3 45 3 45 12 b 45 21 33 21 33 12 m 14 -33 b 14 -42 26 -42 26 -33 b 26 -24 14 -24 14 -33 m -6 2 b -6 -7 6 -7 6 2 b 6 11 -6 11 -6 2" },
            "flower4t": { cat: "flowers", name: "flower4t", desc: "flower4t (flowers)", path: "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3 m -45 -11 b -45 -18 -35 -18 -35 -11 b -35 -4 -45 -4 -45 -11 m 34 -11 b 34 -18 44 -18 44 -11 b 44 -4 34 -4 34 -11 m -5 -39 b -5 -46 5 -46 5 -39 b 5 -32 -5 -32 -5 -39 m -29 37 b -29 30 -19 30 -19 37 b -19 44 -29 44 -29 37 m 20 37 b 20 30 30 30 30 37 b 30 44 20 44 20 37" },
            "flower5t": { cat: "flowers", name: "flower5t", desc: "flower5t (flowers)", path: "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3" },
            "flower6t": { cat: "flowers", name: "flower6t", desc: "flower6t (flowers)", path: "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5 m -6 -28.5 b -6 -19.5 6 -19.5 6 -28.5 b 6 -37.5 -6 -37.5 -6 -28.5 m -26 32.5 b -26 41.5 -14 41.5 -14 32.5 b -14 23.5 -26 23.5 -26 32.5 m 14 32.5 b 14 41.5 26 41.5 26 32.5 b 26 23.5 14 23.5 14 32.5 m -38 -5.5 b -38 3.5 -26 3.5 -26 -5.5 b -26 -14.5 -38 -14.5 -38 -5.5 m 26 -5.5 b 26 3.5 38 3.5 38 -5.5 b 38 -14.5 26 -14.5 26 -5.5 m -10 5.5 b -10 19.5 10 19.5 10 5.5 b 10 -7.5 -10 -7.5 -10 5.5" },
            "flower7t": { cat: "flowers", name: "flower7t", desc: "flower7t (flowers)", path: "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5 m -6 -28.5 b -6 -19.5 6 -19.5 6 -28.5 b 6 -37.5 -6 -37.5 -6 -28.5 m -26 32.5 b -26 41.5 -14 41.5 -14 32.5 b -14 23.5 -26 23.5 -26 32.5 m 14 32.5 b 14 41.5 26 41.5 26 32.5 b 26 23.5 14 23.5 14 32.5 m -38 -5.5 b -38 3.5 -26 3.5 -26 -5.5 b -26 -14.5 -38 -14.5 -38 -5.5 m 26 -5.5 b 26 3.5 38 3.5 38 -5.5 b 38 -14.5 26 -14.5 26 -5.5" },
            "flower8t": { cat: "flowers", name: "flower8t", desc: "flower8t (flowers)", path: "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5" },
            "flower9t": { cat: "flowers", name: "flower9t", desc: "flower9t (flowers)", path: "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5" },
            "flower10t": { cat: "flowers", name: "flower10t", desc: "flower10t (flowers)", path: "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3 m -39 14 b -39 21 -29 21 -29 14 b -29 7 -39 7 -39 14 m 30 14 b 30 21 40 21 40 14 b 40 7 30 7 30 14 m -5 39 b -5 46 5 46 5 39 b 5 32 -5 32 -5 39 m -26 -27 b -26 -20 -16 -20 -16 -27 b -16 -34 -26 -34 -26 -27 m 16 -27 b 16 -20 26 -20 26 -27 b 26 -34 16 -34 16 -27" },
            "flower11t": { cat: "flowers", name: "flower11t", desc: "flower11t (flowers)", path: "m 50 30 b 29 41 7 31 7 4 b 30 17 50 -21 50 30 m -1 8 b -1 34 42 34 -1 58 b -22 46 -25 22 -1 8 m -9 4 b -31 17 -12 52 -50 30 b -50 7 -32 -10 -9 4 m -9 -4 b -30 -18 -50 19 -50 -30 b -31 -41 -9 -32 -9 -4 m -1 -9 b -1 -35 -42 -35 -1 -58 b 18 -47 21 -22 -1 -9 m 7 -4 b 30 -18 8 -53 50 -30 b 50 -4 31 9 7 -4" },
            "flower12t": { cat: "flowers", name: "flower12t", desc: "flower12t (flowers)", path: "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0 m -26 24 b -26 32 -38 32 -38 24 b -38 16 -26 16 -26 24 m 10 39 b 10 47 -2 47 -2 39 b -2 31 10 31 10 39 m 43 18 b 43 26 31 26 31 18 b 31 10 43 10 43 18 m 41 -24 b 41 -16 29 -16 29 -24 b 29 -32 41 -32 41 -24 m 4 -41 b 4 -33 -8 -33 -8 -41 b -8 -49 4 -49 4 -41 m -30 -19 b -30 -11 -42 -11 -42 -19 b -42 -27 -30 -27 -30 -19" },
            "flower13t": { cat: "flowers", name: "flower13t", desc: "flower13t (flowers)", path: "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0" },
            "flower14t": { cat: "flowers", name: "flower14t", desc: "flower14t (flowers)", path: "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0" },
            "flower15t": { cat: "flowers", name: "flower15t", desc: "flower15t (flowers)", path: "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 43 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 43 0 58 b 26 43 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 43 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -43 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -43 0 -58 b -26 -43 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -43 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m -50 -24 b -50 -34 -36 -34 -36 -24 b -36 -14 -50 -14 -50 -24 m -50 24 b -50 14 -36 14 -36 24 b -36 34 -50 34 -50 24 m -7 49 b -7 39 7 39 7 49 b 7 59 -7 59 -7 49 m -7 -49 b -7 -59 7 -59 7 -49 b 7 -39 -7 -39 -7 -49 m 36 24 b 36 14 50 14 50 24 b 50 34 36 34 36 24 m 36 -24 b 36 -34 50 -34 50 -24 b 50 -14 36 -14 36 -24" },
            "flower16t": { cat: "flowers", name: "flower16t", desc: "flower16t (flowers)", path: "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 44 0 58 b 26 44 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m -24 -29 b -24 -39 -10 -39 -10 -29 b -10 -19 -24 -19 -24 -29 m 10 -29 b 10 -39 24 -39 24 -29 b 24 -19 10 -19 10 -29 m -41 0 b -41 -10 -27 -10 -27 0 b -27 10 -41 10 -41 0 m 27 0 b 27 -10 41 -10 41 0 b 41 10 27 10 27 0 m -24 29 b -24 19 -10 19 -10 29 b -10 39 -24 39 -24 29 m 10 29 b 10 19 24 19 24 29 b 24 39 10 39 10 29" },
            "flower17t": { cat: "flowers", name: "flower17t", desc: "flower17t (flowers)", path: "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 44 0 58 b 26 44 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12" },
            "flower18t": { cat: "flowers", name: "flower18t", desc: "flower18t (flowers)", path: "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 24 l -7 17 b -17 29 -26 44 0 58 b 26 44 18 29 7 17 l 0 24 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 7 -16 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -7 -16 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m 8 -24 l -8 -24 l 0 -37 l 8 -24 m 32 -18 l 24 -5 l 16 -18 l 32 -18 m -16 -18 l -24 -5 l -32 -18 l -16 -18 m 8 24 l 0 37 l -8 24 l 8 24 m -16 18 l -32 18 l -24 5 l -16 18 m 32 18 l 16 18 l 24 5 l 32 18 m -45 -23 b -45 -30 -35 -30 -35 -23 b -35 -16 -45 -16 -45 -23 m -45 23 b -45 16 -35 16 -35 23 b -35 30 -45 30 -45 23 m 35 23 b 35 16 45 16 45 23 b 45 30 35 30 35 23 m 35 -23 b 35 -30 45 -30 45 -23 b 45 -16 35 -16 35 -23 m -5 46 b -5 39 5 39 5 46 b 5 53 -5 53 -5 46 m -5 -46 b -5 -53 5 -53 5 -46 b 5 -39 -5 -39 -5 -46" },
            "flower19t": { cat: "flowers", name: "flower19t", desc: "flower19t (flowers)", path: "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 24 l -7 17 b -17 29 -26 44 0 58 b 26 44 18 29 7 17 l 0 24 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 7 -16 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -7 -16 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m 8 -24 l -8 -24 l 0 -37 l 8 -24 m 32 -18 l 24 -5 l 16 -18 l 32 -18 m -16 -18 l -24 -5 l -32 -18 l -16 -18 m 8 24 l 0 37 l -8 24 l 8 24 m -16 18 l -32 18 l -24 5 l -16 18 m 32 18 l 16 18 l 24 5 l 32 18" },
            "flower20t": { cat: "flowers", name: "flower20t", desc: "flower20t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -31 -15 b -31 -23 -19 -23 -19 -15 b -19 -7 -31 -7 -31 -15 m -31 15 b -31 7 -19 7 -19 15 b -19 23 -31 23 -31 15 m 19 -15 b 19 -23 31 -23 31 -15 b 31 -7 19 -7 19 -15 m 19 15 b 19 7 31 7 31 15 b 31 23 19 23 19 15 m -6 29 b -6 21 6 21 6 29 b 6 37 -6 37 -6 29 m -6 -30 b -6 -38 6 -38 6 -30 b 6 -22 -6 -22 -6 -30 m -6 0 b -6 -8 6 -8 6 0 b 6 8 -6 8 -6 0 m -50 0 b -50 -8 -38 -8 -38 0 b -38 8 -50 8 -50 0 m 38 0 b 38 -8 50 -8 50 0 b 50 8 38 8 38 0 m -28 38 b -28 30 -16 30 -16 38 b -16 46 -28 46 -28 38 m 16 -38 b 16 -46 28 -46 28 -38 b 28 -30 16 -30 16 -38 m -28 -38 b -28 -46 -16 -46 -16 -38 b -16 -30 -28 -30 -28 -38 m 17 38 b 17 30 29 30 29 38 b 29 46 17 46 17 38" },
            "flower21t": { cat: "flowers", name: "flower21t", desc: "flower21t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -50 0 b -50 -8 -38 -8 -38 0 b -38 8 -50 8 -50 0 m 38 0 b 38 -8 50 -8 50 0 b 50 8 38 8 38 0 m -28 38 b -28 30 -16 30 -16 38 b -16 46 -28 46 -28 38 m 16 -38 b 16 -46 28 -46 28 -38 b 28 -30 16 -30 16 -38 m -28 -38 b -28 -46 -16 -46 -16 -38 b -16 -30 -28 -30 -28 -38 m 17 38 b 17 30 29 30 29 38 b 29 46 17 46 17 38" },
            "flower22t": { cat: "flowers", name: "flower22t", desc: "flower22t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -31 -15 b -31 -23 -19 -23 -19 -15 b -19 -7 -31 -7 -31 -15 m -31 15 b -31 7 -19 7 -19 15 b -19 23 -31 23 -31 15 m 19 -15 b 19 -23 31 -23 31 -15 b 31 -7 19 -7 19 -15 m 19 15 b 19 7 31 7 31 15 b 31 23 19 23 19 15 m -6 29 b -6 21 6 21 6 29 b 6 37 -6 37 -6 29 m -6 -30 b -6 -38 6 -38 6 -30 b 6 -22 -6 -22 -6 -30 m -6 0 b -6 -8 6 -8 6 0 b 6 8 -6 8 -6 0" },
            "flower23t": { cat: "flowers", name: "flower23t", desc: "flower23t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m 6 -10 l 28 -16 l 11 0 l 28 17 l 6 9 l 0 30 l -6 9 l -27 17 l -11 0 l -27 -16 l -6 -10 l 0 -30 l 6 -10" },
            "flower24t": { cat: "flowers", name: "flower24t", desc: "flower24t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m 6 -10 l 44 -25 l 11 0 l 44 26 l 6 9 l 0 51 l -6 9 l -44 26 l -11 0 l -44 -25 l -6 -10 l 0 -50 l 6 -10" },
            "flower25t": { cat: "flowers", name: "flower25t", desc: "flower25t (flowers)", path: "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12" },
            "flower26t": { cat: "flowers", name: "flower26t", desc: "flower26t (flowers)", path: "m 0 0 b -17 43 -6 55 0 55 b 4 55 14 43 0 0 b 28 33 45 31 47 28 b 50 24 44 8 0 0 b -44 8 -50 24 -48 28 b -46 31 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -44 -9 0 0 b 44 -9 50 -24 47 -27 b 45 -30 28 -32 0 0 b 14 -41 3 -55 0 -55 b -5 -55 -17 -41 0 0 m 50 0 b 50 -13 33 -13 33 0 b 33 13 50 13 50 0 m -33 0 b -33 -13 -50 -13 -50 0 b -50 13 -33 13 -33 0 m 28 36 b 28 23 11 23 11 36 b 11 48 28 48 28 36 m -13 36 b -13 23 -30 23 -30 36 b -30 48 -13 48 -13 36 m 28 -36 b 28 -48 11 -48 11 -36 b 11 -23 28 -23 28 -36 m -13 -36 b -13 -48 -30 -48 -30 -36 b -30 -23 -13 -23 -13 -36 m 12 0 b 12 -17 -12 -17 -12 0 b -12 17 12 17 12 0" },
            "flower27t": { cat: "flowers", name: "flower27t", desc: "flower27t (flowers)", path: "m 0 0 b -15 43 -5 55 0 55 b 5 55 15 43 0 0 b 29 33 46 32 48 28 b 50 25 45 8 0 0 b -43 8 -50 25 -48 28 b -46 32 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -43 -8 0 0 b 45 -8 50 -24 48 -27 b 46 -30 29 -32 0 0 b 15 -41 5 -55 0 -55 b -5 -55 -15 -41 0 0 m 12 0 b 12 -17 -12 -17 -12 0 b -12 17 12 17 12 0" },
            "flower28t": { cat: "flowers", name: "flower28t", desc: "flower28t (flowers)", path: "m 0 0 b -15 43 -5 55 0 55 b 5 55 15 43 0 0 b 29 33 46 32 48 28 b 50 25 45 8 0 0 b -43 8 -50 25 -48 28 b -46 32 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -43 -8 0 0 b 45 -8 50 -24 48 -27 b 46 -30 29 -32 0 0 b 15 -41 5 -55 0 -55 b -5 -55 -15 -41 0 0" },
            "flower29t": { cat: "flowers", name: "flower29t", desc: "flower29t (flowers)", path: "m 0 0 b -17 43 -6 55 0 55 b 4 55 14 43 0 0 b 28 33 45 31 47 28 b 50 24 44 8 0 0 b -44 8 -50 24 -48 28 b -46 31 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -44 -9 0 0 b 44 -9 50 -24 47 -27 b 45 -30 28 -32 0 0 b 14 -41 3 -55 0 -55 b -5 -55 -17 -41 0 0 m 50 0 b 50 -13 33 -13 33 0 b 33 13 50 13 50 0 m -33 0 b -33 -13 -50 -13 -50 0 b -50 13 -33 13 -33 0 m 28 36 b 28 23 11 23 11 36 b 11 48 28 48 28 36 m -13 36 b -13 23 -30 23 -30 36 b -30 48 -13 48 -13 36 m 28 -36 b 28 -48 11 -48 11 -36 b 11 -23 28 -23 28 -36 m -13 -36 b -13 -48 -30 -48 -30 -36 b -30 -23 -13 -23 -13 -36" },
            "crystal17": { cat: "geometry", name: "crystal17", desc: "crystal17 (geometry)", path: "m 6 0 l 14 50 l -12 28 l 6 0 m 6 0 l -26 50 l -50 15 l 6 0 m 6 0 l -50 15 l -22 -11 l 6 0 m 6 0 l -19 -50 l -50 -22 l 6 0 m 6 0 l 28 -50 l -8 -28 l 6 0 m 6 0 l 50 -10 l 18 -27 l 6 0 m 6 0 l 50 -10 l 11 30 l 6 0 m 50 -10 l 11 30 l 6 0 m 50 -10 l 27 14 l 50 50 l 50 -10 m 11 30 l 50 50 l 27 14 l 11 30 m 11 30 l 14 50 l 50 50 l 11 30 m -12 28 l -26 50 l 14 50 l -12 28 m -50 15 l -50 50 l -26 50 l -50 15 m -50 -22 l -50 15 l -22 -11 l -50 -22 m -19 -50 l -50 -50 l -50 -22 l -19 -50 m 28 -50 l -19 -50 l -8 -28 l 28 -50 m 50 -50 l 18 -27 l 50 -10 l 50 -50 m 50 -50 l 28 -50 l 18 -27 l 50 -50" },
            "geometric10": { cat: "geometry", name: "geometric10", desc: "geometric10 (geometry)", path: "m -50 0 l -50 50 l 50 50 l 50 0 l 40 0 l 40 40 l -40 40 l -40 0 l -50 0 m -50 0 l -40 0 l -40 -40 l 40 -40 l 40 0 l 50 0 l 50 -50 l -50 -50 l -50 0 m 0 40 l 0 30 l -30 30 l -30 -30 l 0 -30 l 0 -40 l -40 -40 l -40 40 l 0 40 m 0 40 l 40 40 l 40 -40 l 0 -40 l 0 -30 l 30 -30 l 30 30 l 0 30 l 0 40 m -30 0 l -30 30 l 30 30 l 30 0 l 20 0 l 20 20 l -20 20 l -20 0 l -30 0 m -30 0 l -20 0 l -20 -20 l 20 -20 l 20 0 l 30 0 l 30 -30 l -30 -30 l -30 0 m 0 20 l 0 10 l -10 10 l -10 -10 l 0 -10 l 0 -20 l -20 -20 l -20 20 l 0 20 m 0 20 l 20 20 l 20 -20 l 0 -20 l 0 -10 l 10 -10 l 10 10 l 0 10 l 0 20 m -10 0 l -10 10 l 10 10 l 10 0 l -10 0 m -10 0 l 10 0 l 10 -10 l -10 -10 l -10 0" },
            "diagonal13r": { cat: "geometry", name: "diagonal13r", desc: "diagonal13r (geometry)", path: "m -35 -50 l -50 -50 l -50 -35 l -35 -50 m -35 -50 l -50 -35 l -50 -20 l -20 -50 l -35 -50 m -20 -50 l -50 -20 l -50 -5 l -5 -50 l -20 -50 m -5 -50 l -50 -5 l -50 10 l 10 -50 l -5 -50 m 10 -50 l -50 10 l -50 25 l 25 -50 l 10 -50 m 25 -50 l -50 25 l -50 40 l 40 -50 l 25 -50 m 40 -50 l -50 40 l -50 50 l -45 50 l 50 -45 l 50 -50 l 40 -50 m 50 -45 l -45 50 l -30 50 l 50 -30 l 50 -45 m 50 -30 l -30 50 l -15 50 l 50 -15 l 50 -30 m 50 -15 l -15 50 l 0 50 l 50 0 l 50 -15 m 50 0 l 0 50 l 15 50 l 50 15 l 50 0 m 50 15 l 15 50 l 30 50 l 50 30 l 50 15 m 50 30 l 30 50 l 50 50 l 50 30" },
            "diagonal13l": { cat: "geometry", name: "diagonal13l", desc: "diagonal13l (geometry)", path: "m -50 35 l -50 50 l -35 50 l -50 35 m -50 35 l -35 50 l -20 50 l -50 20 l -50 35 m -50 20 l -20 50 l -5 50 l -50 5 l -50 20 m -50 5 l -5 50 l 10 50 l -50 -10 l -50 5 m -50 -10 l 10 50 l 25 50 l -50 -25 l -50 -10 m -50 -25 l 25 50 l 40 50 l -50 -40 l -50 -25 m -50 -40 l 40 50 l 50 50 l 50 45 l -45 -50 l -50 -50 l -50 -40 m -45 -50 l 50 45 l 50 30 l -30 -50 l -45 -50 m -30 -50 l 50 30 l 50 15 l -15 -50 l -30 -50 m -15 -50 l 50 15 l 50 0 l 0 -50 l -15 -50 m 0 -50 l 50 0 l 50 -15 l 15 -50 l 0 -50 m 15 -50 l 50 -15 l 50 -30 l 30 -50 l 15 -50 m 30 -50 l 50 -30 l 50 -50 l 30 -50" },
        };

        function getShapeDefinition(shapeNameOrPath) {
            if (!shapeNameOrPath) return null;
            let s = String(shapeNameOrPath).trim();
            if (s.startsWith("shape.")) {
                s = s.substring(6).trim();
            }
            if (typeof SHAPES_LIB_GALLERY_DEFINITIONS !== 'undefined') {
                return SHAPES_LIB_GALLERY_DEFINITIONS[s] || null;
            }
            return null;
        }

        const _PYXIS_BBOX_CACHE = new Map();
        const _PYXIS_PATH2D_CACHE = new Map();
        const _PYXIS_CACHE_MAX_ENTRIES = 600;

        function getAssPathBBox(assPath) {
            if (!assPath) return { minX: 0, minY: 0, maxX: 100, maxY: 100, w: 100, h: 100, cx: 50, cy: 50 };
            const cached = _PYXIS_BBOX_CACHE.get(assPath);
            if (cached) return cached;

            const tokens = assPath.trim().split(/\s+/);
            const nums = [];
            for (let i = 0; i < tokens.length; i++) {
                const n = parseFloat(tokens[i]);
                if (!isNaN(n)) nums.push(n);
            }
            if (nums.length < 2) {
                const def = { minX: 0, minY: 0, maxX: 100, maxY: 100, w: 100, h: 100, cx: 50, cy: 50 };
                _PYXIS_BBOX_CACHE.set(assPath, def);
                return def;
            }
            let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
            for (let i = 0; i < nums.length - 1; i += 2) {
                const x = nums[i];
                const y = nums[i + 1];
                if (x < minX) minX = x;
                if (x > maxX) maxX = x;
                if (y < minY) minY = y;
                if (y > maxY) maxY = y;
            }
            if (!isFinite(minX) || !isFinite(minY)) {
                const def = { minX: 0, minY: 0, maxX: 100, maxY: 100, w: 100, h: 100, cx: 50, cy: 50 };
                _PYXIS_BBOX_CACHE.set(assPath, def);
                return def;
            }
            const w = Math.max(0.001, maxX - minX);
            const h = Math.max(0.001, maxY - minY);
            const res = {
                minX: minX,
                minY: minY,
                maxX: maxX,
                maxY: maxY,
                w: w,
                h: h,
                cx: (minX + maxX) / 2,
                cy: (minY + maxY) / 2
            };

            if (_PYXIS_BBOX_CACHE.size >= _PYXIS_CACHE_MAX_ENTRIES) {
                const firstKey = _PYXIS_BBOX_CACHE.keys().next().value;
                _PYXIS_BBOX_CACHE.delete(firstKey);
            }
            _PYXIS_BBOX_CACHE.set(assPath, res);
            return res;
        }

        function getOrCreateAssPath2D(assPath) {
            if (!assPath) return null;
            let p2d = _PYXIS_PATH2D_CACHE.get(assPath);
            if (p2d) return p2d;

            const svgD = assPathToSvg(assPath);
            if (!svgD) return null;
            p2d = new Path2D(svgD);

            if (_PYXIS_PATH2D_CACHE.size >= _PYXIS_CACHE_MAX_ENTRIES) {
                const firstKey = _PYXIS_PATH2D_CACHE.keys().next().value;
                _PYXIS_PATH2D_CACHE.delete(firstKey);
            }
            _PYXIS_PATH2D_CACHE.set(assPath, p2d);
            return p2d;
        }

        function assPathToSvg(assPath) {
            if (!assPath) return "";
            const tokens = assPath.trim().split(/\s+/);
            let cmd = "";
            const svgTokens = [];
            let i = 0;
            while (i < tokens.length) {
                const t = tokens[i];
                if (!t) { i++; continue; }
                const lower = t.toLowerCase();
                if (lower === "m" || lower === "l" || lower === "b" || lower === "c") {
                    cmd = lower;
                    i++;
                    if (cmd === "c") svgTokens.push("Z");
                    continue;
                }
                if (cmd === "m" && i + 1 < tokens.length) {
                    svgTokens.push(`M ${tokens[i]} ${tokens[i+1]}`);
                    i += 2;
                } else if (cmd === "l" && i + 1 < tokens.length) {
                    svgTokens.push(`L ${tokens[i]} ${tokens[i+1]}`);
                    i += 2;
                } else if (cmd === "b" && i + 5 < tokens.length) {
                    svgTokens.push(`C ${tokens[i]} ${tokens[i+1]}, ${tokens[i+2]} ${tokens[i+3]}, ${tokens[i+4]} ${tokens[i+5]}`);
                    i += 6;
                } else {
                    i++;
                }
            }
            return svgTokens.join(" ");
        }

        function openShapesLibGridPicker(node) {
            const existing = document.getElementById("pyxis-shapes-picker-overlay");
            if (existing) existing.remove();

            const overlay = document.createElement("div");
            overlay.id = "pyxis-shapes-picker-overlay";
            overlay.className = "pyxis-mesh-picker-overlay";

            let currentShape = String((node.properties && node.properties.shape) || "circle");
            if (typeof SHAPES_LIB_ALIASES !== 'undefined' && SHAPES_LIB_ALIASES[currentShape]) {
                currentShape = SHAPES_LIB_ALIASES[currentShape];
            }

            overlay.innerHTML = `
                <div class="pyxis-mesh-picker-dialog">
                    <div class="pyxis-tag-picker-header">
                        <div class="pyxis-tag-picker-title">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="stroke: #8b5cf6; width:18px; height:18px;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                            <span>${(window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.shapes_title") : "Vector Shapes Library (Shapes Library)"}</span>
                        </div>
                        <input type="text" class="pyxis-tag-picker-search" id="pyxis-shapes-picker-search-input" name="pyxis-shapes-picker-search-input" placeholder="${(window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("ui.picker.shapes_search") : "Search vector shape (e.g. star, heart, flower, gear)..."}" autofocus>
                        <button class="pyxis-modal-close" id="btn-close-shapes-picker" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer;">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="width:18px; height:18px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                        </button>
                    </div>
                    <div class="pyxis-tag-picker-body" id="pyxis-shapes-picker-body-content">
                    </div>
                </div>
            `;

            document.body.appendChild(overlay);

            const searchInput = overlay.querySelector("#pyxis-shapes-picker-search-input");
            const bodyContent = overlay.querySelector("#pyxis-shapes-picker-body-content");
            const btnClose = overlay.querySelector("#btn-close-shapes-picker");

            const categories = ["shapes", "hearts", "shines", "specials", "music", "stars", "sakura", "snow", "flowers", "geometry"];

            function renderShapes(filterText = "") {
                const cleanFilter = filterText.toLowerCase().trim();
                bodyContent.innerHTML = "";

                categories.forEach(catName => {
                    const matchedKeys = Object.keys(SHAPES_LIB_GALLERY_DEFINITIONS).filter(shapeKey => {
                        const item = SHAPES_LIB_GALLERY_DEFINITIONS[shapeKey];
                        if (item.cat !== catName) return false;
                        if (!cleanFilter) return true;
                        return shapeKey.toLowerCase().includes(cleanFilter) || item.name.toLowerCase().includes(cleanFilter);
                    });

                    if (matchedKeys.length === 0) return;

                    const section = document.createElement("div");
                    section.className = "pyxis-mesh-picker-section";
                    const catDisplay = (window.PyxisI18n && typeof window.PyxisI18n.t === "function") ? window.PyxisI18n.t("categories." + catName) : catName;
                    section.innerHTML = `<div class="pyxis-mesh-picker-section-title">${catDisplay} (${matchedKeys.length})</div>`;

                    const grid = document.createElement("div");
                    grid.className = "pyxis-mesh-grid";

                    matchedKeys.forEach(shapeKey => {
                        const def = SHAPES_LIB_GALLERY_DEFINITIONS[shapeKey];
                        const card = document.createElement("div");
                        const isActive = (shapeKey === currentShape || def.name === currentShape);
                        card.className = `pyxis-mesh-card ${isActive ? 'active' : ''}`;
                        
                        let svgContent = "";
                        if (def.name === "pixel" || shapeKey === "pixel") {
                            svgContent = `<svg viewBox="-20 -20 40 40" style="width:40px; height:40px;">
                                <rect x="-5" y="-5" width="10" height="10" fill="#a7f3d0" stroke="#a7f3d0" stroke-width="1.5" rx="1.5"/>
                            </svg>`;
                        } else {
                            const svgPath = assPathToSvg(def.path);
                            const bbox = getAssPathBBox(def.path);
                            const maxDim = Math.max(bbox.w, bbox.h);
                            const pad = maxDim * 0.12;
                            const vbX = bbox.cx - (maxDim / 2 + pad);
                            const vbY = bbox.cy - (maxDim / 2 + pad);
                            const vbSize = maxDim + pad * 2;

                            svgContent = `<svg viewBox="${vbX} ${vbY} ${vbSize} ${vbSize}" style="width:40px; height:40px;">
                                <path d="${svgPath}" fill="rgba(139, 92, 246, 0.3)" stroke="#a7f3d0" stroke-width="${vbSize * 0.035}" stroke-linejoin="round" stroke-linecap="round"/>
                            </svg>`;
                        }

                        card.innerHTML = `
                            <div class="pyxis-mesh-svg-box">
                                ${svgContent}
                            </div>
                            <div class="pyxis-mesh-title">${def.name}</div>
                            <div class="pyxis-mesh-desc" style="font-family: monospace; color: #a7f3d0; font-size: 10px;">shape.${shapeKey}</div>
                        `;

                        card.onclick = () => {
                            if (!node.properties) node.properties = {};
                            node.properties.category = catName;
                            node.properties.shape = shapeKey;
                            if (node.properties.categoria !== undefined) delete node.properties.categoria;
                            if (node.properties.forma !== undefined) delete node.properties.forma;
                            if (node.properties.modo !== undefined) delete node.properties.modo;
                            if (node.widgets) {
                                const w = node.widgets.find(w => w.name === "shape" || w.name === "mode");
                                if (w) {
                                    w.value = shapeKey;
                                    if (w.callback) w.callback(w.value);
                                }
                            }
                            node._cachedShapePath = null;
                            if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                            overlay.remove();
                        };

                        grid.appendChild(card);
                    });

                    section.appendChild(grid);
                    bodyContent.appendChild(section);
                });
            }

            renderShapes();
            setTimeout(() => {
                const activeCard = bodyContent.querySelector(".pyxis-mesh-card.active");
                if (activeCard) {
                    activeCard.scrollIntoView({ block: "center", behavior: "instant" });
                }
            }, 30);

            if (searchInput) {
                searchInput.oninput = (e) => renderShapes(e.target.value);
                setTimeout(() => searchInput.focus(), 20);
            }

            if (btnClose) {
                btnClose.onclick = () => overlay.remove();
            }

            overlay.onclick = (e) => {
                if (e.target === overlay) overlay.remove();
            };

            const escKeyHandler = (e) => {
                if (e.key === "Escape") {
                    overlay.remove();
                    document.removeEventListener("keydown", escKeyHandler);
                }
            };
            document.addEventListener("keydown", escKeyHandler);
        }

        function showFFmpegDownloadModal(onCompleteCallback) {
            const existing = document.querySelector(".pyxis-ffmpeg-modal-overlay");
            if (existing) existing.remove();

            const overlay = document.createElement("div");
            overlay.className = "pyxis-modal-overlay pyxis-ffmpeg-modal-overlay";

            const container = document.createElement("div");
            container.className = "pyxis-modal-dialog pyxis-ffmpeg-modal-dialog";
            container.style.width = "460px";
            container.style.padding = "16px 20px";
            container.style.gap = "10px";
            container.style.borderRadius = "12px";
            container.style.boxShadow = "0 16px 40px rgba(0, 0, 0, 0.6)";

            const titleText = window.t ? window.t("ffmpeg.title") : "FFmpeg Native Provisioning";
            const descText = window.t ? window.t("ffmpeg.desc") : "FFmpeg is required to process audio, render waveforms, and preview or export videos with hardsub subtitles. Would you like to download the official native build for your system? (~190 MB)";
            const dlBtnText = window.t ? window.t("ffmpeg.download_btn") : "Download FFmpeg";
            const cancelBtnText = window.t ? window.t("ffmpeg.cancel_btn") : "Cancel";

            container.innerHTML = `
                <div class="pyxis-modal-header" style="padding-bottom:10px; margin-bottom:0; border-bottom:1px solid var(--border-subtle, rgba(255,255,255,0.08));">
                    <div class="pyxis-modal-title" style="display:flex; align-items:center; gap:8px; font-weight:600; font-size:15px; color:var(--accent-primary, #22858c);">
                        <svg class="svg-icon" viewBox="0 0 24 24" style="width:20px; height:20px; fill:none; stroke:currentColor; stroke-width:2.2; stroke-linecap:round; stroke-linejoin:round; flex-shrink:0;">
                            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
                            <line x1="12" y1="9" x2="12" y2="13"/>
                            <line x1="12" y1="17" x2="12.01" y2="17"/>
                        </svg>
                        <span>${titleText}</span>
                    </div>
                    <button class="pyxis-modal-close" id="btn-ffmpeg-modal-close" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer; font-size:18px; line-height:1; padding:2px 6px;">&times;</button>
                </div>
                <div id="ffmpeg-modal-body" style="font-size:13px; line-height:1.45; color:var(--text-secondary); margin-bottom:0;">
                    ${descText}
                </div>
                <div id="ffmpeg-modal-progress-wrap" style="display:none; margin:0;">
                    <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:5px; color:var(--text-main);">
                        <span id="ffmpeg-progress-status">Starting download...</span>
                        <span id="ffmpeg-progress-pct" style="font-weight:600; color:var(--accent-primary, #22858c);">0%</span>
                    </div>
                    <div style="width:100%; height:7px; background:var(--bg-input, rgba(0,0,0,0.3)); border-radius:4px; overflow:hidden;">
                        <div id="ffmpeg-progress-bar" style="width:0%; height:100%; background:var(--accent-primary, #22858c); transition:width 0.2s ease;"></div>
                    </div>
                </div>
                <div id="ffmpeg-modal-actions" style="display:flex; justify-content:flex-end; gap:10px; margin-top:2px;">
                    <button id="btn-ffmpeg-cancel" class="pyxis-btn pyxis-btn-secondary" style="padding:6px 14px; border-radius:6px; cursor:pointer; font-size:13px;">${cancelBtnText}</button>
                    <button id="btn-ffmpeg-download" class="pyxis-btn pyxis-btn-primary" style="padding:6px 16px; border-radius:6px; cursor:pointer; font-weight:600; font-size:13px;">${dlBtnText}</button>
                </div>
            `;

            overlay.appendChild(container);
            document.body.appendChild(overlay);

            let pollInterval = null;
            function cleanup() {
                if (pollInterval) {
                    clearInterval(pollInterval);
                    pollInterval = null;
                }
                overlay.remove();
            }

            const btnClose = container.querySelector("#btn-ffmpeg-modal-close");
            const btnCancel = container.querySelector("#btn-ffmpeg-cancel");
            const btnDownload = container.querySelector("#btn-ffmpeg-download");
            const progressWrap = container.querySelector("#ffmpeg-modal-progress-wrap");
            const progressBar = container.querySelector("#ffmpeg-progress-bar");
            const progressStatus = container.querySelector("#ffmpeg-progress-status");
            const progressPct = container.querySelector("#ffmpeg-progress-pct");
            const actionsWrap = container.querySelector("#ffmpeg-modal-actions");

            if (btnClose) btnClose.onclick = () => { cleanup(); if (onCompleteCallback) onCompleteCallback(false); };
            if (btnCancel) btnCancel.onclick = () => { cleanup(); if (onCompleteCallback) onCompleteCallback(false); };

            if (btnDownload) {
                btnDownload.onclick = async () => {
                    actionsWrap.style.display = "none";
                    progressWrap.style.display = "block";
                    if (btnClose) btnClose.disabled = true;

                    if (!window.PyxisApiClient || !window.PyxisApiClient.hasMethod("start_ffmpeg_download")) {
                        progressStatus.textContent = "Error: Backend API unavailable.";
                        return;
                    }

                    await window.PyxisApiClient.assets.startFfmpegDownload();

                    pollInterval = setInterval(async () => {
                        try {
                            const state = await window.PyxisApiClient.assets.getFfmpegDownloadProgress();
                            if (!state) return;

                            const pct = Math.max(0, Math.min(100, state.progress || 0));
                            progressBar.style.width = pct + "%";
                            progressPct.textContent = pct + "%";

                            if (state.status === "resolving") {
                                progressStatus.textContent = window.t ? window.t("ffmpeg.status_resolving") : "Resolving release...";
                            } else if (state.status === "downloading") {
                                progressStatus.textContent = state.detail || (window.t ? window.t("ffmpeg.status_downloading", { percent: pct }) : `Downloading (${pct}%)...`);
                            } else if (state.status === "verifying") {
                                progressStatus.textContent = window.t ? window.t("ffmpeg.status_verifying") : "Verifying SHA-256...";
                            } else if (state.status === "extracting") {
                                progressStatus.textContent = window.t ? window.t("ffmpeg.status_extracting") : "Extracting native binary...";
                            } else if (state.status === "ready") {
                                clearInterval(pollInterval);
                                pollInterval = null;
                                progressBar.style.width = "100%";
                                progressPct.textContent = "100%";
                                progressStatus.textContent = window.t ? window.t("ffmpeg.status_ready") : "FFmpeg installed successfully!";
                                progressStatus.style.color = "var(--color-success, #4caf50)";
                                setTimeout(() => {
                                    cleanup();
                                    if (window.showPyxisToast) {
                                        window.showPyxisToast(window.t ? window.t("ffmpeg.status_ready") : "FFmpeg installed successfully!", "success");
                                    }
                                    if (onCompleteCallback) onCompleteCallback(true);
                                }, 1200);
                            } else if (state.status === "error") {
                                clearInterval(pollInterval);
                                pollInterval = null;
                                progressStatus.textContent = (window.t ? window.t("ffmpeg.status_error", { error: state.error }) : ("Error: " + state.error));
                                progressStatus.style.color = "var(--color-danger, #f44336)";
                                actionsWrap.style.display = "flex";
                                if (btnCancel) btnCancel.textContent = window.t ? window.t("preview.cancel") : "Close";
                                if (btnDownload) {
                                    btnDownload.textContent = "Retry";
                                    btnDownload.disabled = false;
                                }
                                if (btnClose) btnClose.disabled = false;
                            }
                        } catch (err) {
                            console.error("[Pyxis FFmpeg Poll Error]", err);
                        }
                    }, 300);
                };
            }
        }

        // =========================================================================
        // Animated Reveal Mode Picker Gallery (Shape/Reveal)
        // =========================================================================

        const REVEAL_MODE_DEFINITIONS = [
            { id: "wipe", catKey: "ui.picker.reveal_cat_linear", catFallback: "Linear & Directional", descKey: "nodes.reveal.desc.wipe", descFallback: "Directional sweep across an angle with custom edge profile" },
            { id: "split_center", catKey: "ui.picker.reveal_cat_linear", catFallback: "Linear & Directional", descKey: "nodes.reveal.desc.split_center", descFallback: "Symmetric curtains opening from the centre axis" },
            { id: "blinds", catKey: "ui.picker.reveal_cat_linear", catFallback: "Linear & Directional", descKey: "nodes.reveal.desc.blinds", descFallback: "Parallel slats revealing with staggered delay" },
            { id: "radial", catKey: "ui.picker.reveal_cat_radial", catFallback: "Radial & Angular", descKey: "nodes.reveal.desc.radial", descFallback: "Circular expansion from centre or outer rim" },
            { id: "clock", catKey: "ui.picker.reveal_cat_radial", catFallback: "Radial & Angular", descKey: "nodes.reveal.desc.clock", descFallback: "Sonar-style angular sweep around the pivot" },
            { id: "shaped_iris", catKey: "ui.picker.reveal_cat_radial", catFallback: "Radial & Angular", descKey: "nodes.reveal.desc.shaped_iris", descFallback: "Custom star or vector shape iris expanding cleanly" },
            { id: "ink_drops", catKey: "ui.picker.reveal_cat_organic", catFallback: "Organic & Pattern", descKey: "nodes.reveal.desc.ink_drops", descFallback: "Organic ink blots blooming and merging smoothly" },
            { id: "noise_dissolve", catKey: "ui.picker.reveal_cat_organic", catFallback: "Organic & Pattern", descKey: "nodes.reveal.desc.noise_dissolve", descFallback: "FBM noise threshold dissolve with directional bias" },
            { id: "halftone", catKey: "ui.picker.reveal_cat_organic", catFallback: "Organic & Pattern", descKey: "nodes.reveal.desc.halftone", descFallback: "Growing halftone dot matrix across a directional wave" },
            { id: "blocks", catKey: "ui.picker.reveal_cat_cellular", catFallback: "Cellular & Structural", descKey: "nodes.reveal.desc.blocks", descFallback: "Grid cells appearing in canonical 2D spatial order" },
            { id: "voronoi", catKey: "ui.picker.reveal_cat_cellular", catFallback: "Cellular & Structural", descKey: "nodes.reveal.desc.voronoi", descFallback: "Organic Voronoi cells activating across the glyph" },
            { id: "brush_path", catKey: "ui.picker.reveal_cat_cellular", catFallback: "Cellular & Structural", descKey: "nodes.reveal.desc.brush_path", descFallback: "Write-on brush stroke tracing the guide or contour" },
            { id: "islands", catKey: "ui.picker.reveal_cat_cellular", catFallback: "Cellular & Structural", descKey: "nodes.reveal.desc.islands", descFallback: "Topological islands revealed sequentially preserving holes" }
        ];

        // Precompute clipped Voronoi cells once inside 52x52 preview space
        const _REVEAL_PREVIEW_VORONOI = (function() {
            const seeds = [
                [12, 12], [30, 10], [42, 18], [16, 26],
                [28, 25], [40, 34], [14, 41], [32, 42]
            ];
            function clipPolyHalfPlane(poly, ax, ay, bx, by) {
                if (!poly.length) return [];
                const mx = 0.5 * (ax + bx), my = 0.5 * (ay + by);
                const nx = bx - ax, ny = by - ay;
                const out = [];
                for (let i = 0; i < poly.length; i++) {
                    const p1 = poly[i];
                    const p2 = poly[(i + 1) % poly.length];
                    const d1 = (p1[0] - mx) * nx + (p1[1] - my) * ny;
                    const d2 = (p2[0] - mx) * nx + (p2[1] - my) * ny;
                    if (d1 <= 0) {
                        out.push(p1);
                        if (d2 > 0) {
                            const f = d1 / (d1 - d2);
                            out.push([p1[0] + f * (p2[0] - p1[0]), p1[1] + f * (p2[1] - p1[1])]);
                        }
                    } else if (d2 <= 0) {
                        const f = d1 / (d1 - d2);
                        out.push([p1[0] + f * (p2[0] - p1[0]), p1[1] + f * (p2[1] - p1[1])]);
                    }
                }
                return out;
            }
            return seeds.map((s, idx) => {
                let poly = [[2, 2], [50, 2], [50, 50], [2, 50]];
                for (let j = 0; j < seeds.length; j++) {
                    if (j === idx) continue;
                    poly = clipPolyHalfPlane(poly, s[0], s[1], seeds[j][0], seeds[j][1]);
                }
                return poly;
            });
        })();

        function _tracePreviewLetterA(ctx, includeDotIsland) {
            // Crisp geometric uppercase "A" with triangular inner hole inside 52x52 box
            ctx.beginPath();
            ctx.moveTo(26, 7);
            ctx.lineTo(42, 44);
            ctx.lineTo(35.5, 44);
            ctx.lineTo(32.2, 35.5);
            ctx.lineTo(19.8, 35.5);
            ctx.lineTo(16.5, 44);
            ctx.lineTo(10, 44);
            ctx.closePath();
            // Inner triangular counter (hole via evenodd fill rule)
            ctx.moveTo(26, 17);
            ctx.lineTo(21.6, 29.8);
            ctx.lineTo(30.4, 29.8);
            ctx.closePath();
            if (includeDotIsland) {
                // Secondary topological island (accent dot) for islands preview
                ctx.moveTo(44.5, 11);
                ctx.arc(41.5, 11, 3.0, 0, Math.PI * 2);
                ctx.moveTo(13.5, 11);
                ctx.arc(10.5, 11, 3.0, 0, Math.PI * 2);
            }
        }

        function _drawRevealModePreviewFrame(ctx, modeId, t) {
            const W = 52;
            const H = 52;
            const cx = 26;
            const cy = 26;
            ctx.clearRect(0, 0, W, H);

            const isIslands = (modeId === "islands");

            // 1. Ghost silhouette of letter A (with inner hole)
            ctx.save();
            _tracePreviewLetterA(ctx, isIslands);
            ctx.fillStyle = "rgba(148, 163, 184, 0.22)";
            ctx.fill("evenodd");
            ctx.restore();

            if (t <= 0.001) return;

            // Helper to draw filled mint A inside active clip mask
            function fillMintA() {
                _tracePreviewLetterA(ctx, isIslands);
                ctx.fillStyle = "#a7f3d0";
                ctx.fill("evenodd");
            }

            ctx.save();
            if (modeId === "wipe") {
                const frontX = 8 + t * 36;
                const amp = Math.sin(t * Math.PI) * 3.0;
                ctx.beginPath();
                ctx.moveTo(0, 0);
                for (let y = 0; y <= H; y += 4) {
                    const wx = frontX + Math.sin(y * 0.28) * amp;
                    ctx.lineTo(wx, y);
                }
                ctx.lineTo(0, H);
                ctx.closePath();
                ctx.clip();
                fillMintA();
                ctx.restore();

                if (t < 0.99) {
                    ctx.save();
                    ctx.beginPath();
                    for (let y = 6; y <= H - 6; y += 3) {
                        const wx = frontX + Math.sin(y * 0.28) * amp;
                        if (y === 6) ctx.moveTo(wx, y);
                        else ctx.lineTo(wx, y);
                    }
                    ctx.strokeStyle = "rgba(139, 92, 246, 0.9)";
                    ctx.lineWidth = 1.5;
                    ctx.stroke();
                    ctx.restore();
                }
                return;
            }

            if (modeId === "split_center") {
                const half = t * 20;
                ctx.beginPath();
                ctx.rect(cx - half, 0, half * 2, H);
                ctx.clip();
                fillMintA();
                ctx.restore();

                if (t < 0.99) {
                    ctx.save();
                    ctx.strokeStyle = "rgba(139, 92, 246, 0.85)";
                    ctx.lineWidth = 1.25;
                    ctx.beginPath();
                    ctx.moveTo(cx - half, 6);
                    ctx.lineTo(cx - half, H - 6);
                    ctx.moveTo(cx + half, 6);
                    ctx.lineTo(cx + half, H - 6);
                    ctx.stroke();
                    ctx.restore();
                }
                return;
            }

            if (modeId === "blinds") {
                const slats = 5;
                const slatH = 40 / slats;
                const stagger = 0.42;
                ctx.beginPath();
                for (let i = 0; i < slats; i++) {
                    const delay = (i / (slats - 1)) * stagger;
                    const ti = Math.max(0, Math.min(1, (t - delay) / (1 - stagger)));
                    if (ti > 0) {
                        ctx.rect(6, 6 + i * slatH, 40, slatH * ti + 0.4);
                    }
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "radial") {
                const r = t * 26;
                ctx.beginPath();
                ctx.arc(cx, cy, r, 0, Math.PI * 2);
                ctx.clip();
                fillMintA();
                ctx.restore();

                if (t < 0.99) {
                    ctx.save();
                    ctx.beginPath();
                    ctx.arc(cx, cy, r, 0, Math.PI * 2);
                    ctx.strokeStyle = "rgba(139, 92, 246, 0.8)";
                    ctx.lineWidth = 1.25;
                    ctx.stroke();
                    ctx.restore();
                }
                return;
            }

            if (modeId === "clock") {
                const startA = -Math.PI / 2;
                const endA = startA + t * Math.PI * 2;
                ctx.beginPath();
                ctx.moveTo(cx, cy);
                ctx.arc(cx, cy, 30, startA, endA);
                ctx.closePath();
                ctx.clip();
                fillMintA();
                ctx.restore();

                if (t < 0.99) {
                    ctx.save();
                    ctx.beginPath();
                    ctx.moveTo(cx, cy);
                    ctx.lineTo(cx + Math.cos(endA) * 22, cy + Math.sin(endA) * 22);
                    ctx.strokeStyle = "rgba(139, 92, 246, 0.9)";
                    ctx.lineWidth = 1.4;
                    ctx.stroke();
                    ctx.restore();
                }
                return;
            }

            if (modeId === "shaped_iris") {
                const rOut = t * 34;
                const rIn = rOut * 0.44;
                ctx.beginPath();
                for (let i = 0; i < 10; i++) {
                    const ang = -Math.PI / 2 + (i * Math.PI) / 5;
                    const rr = (i % 2 === 0) ? rOut : rIn;
                    const px = cx + Math.cos(ang) * rr;
                    const py = cy + Math.sin(ang) * rr;
                    if (i === 0) ctx.moveTo(px, py);
                    else ctx.lineTo(px, py);
                }
                ctx.closePath();
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "ink_drops") {
                const drops = [
                    [26, 15, 0.0],
                    [17, 36, 0.14],
                    [35, 36, 0.24],
                    [26, 32, 0.34],
                    [21, 22, 0.44]
                ];
                ctx.beginPath();
                for (let i = 0; i < drops.length; i++) {
                    const d = drops[i];
                    const ti = Math.max(0, Math.min(1, (t - d[2]) / 0.56));
                    if (ti > 0) {
                        const r = ti * 16;
                        ctx.moveTo(d[0] + r, d[1]);
                        ctx.arc(d[0], d[1], r, 0, Math.PI * 2);
                    }
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "noise_dissolve") {
                const cols = 6, rows = 6;
                const cw = 36 / cols, ch = 40 / rows;
                ctx.beginPath();
                for (let r = 0; r < rows; r++) {
                    for (let c = 0; c < cols; c++) {
                        const h = Math.sin(c * 12.9898 + r * 78.233) * 43758.5453;
                        const noise = h - Math.floor(h);
                        const score = 0.55 * noise + 0.45 * (c / (cols - 1));
                        if (score < t * 1.02) {
                            ctx.rect(8 + c * cw - 0.3, 6 + r * ch - 0.3, cw + 0.6, ch + 0.6);
                        }
                    }
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "halftone") {
                const cols = 5, rows = 5;
                const cw = 36 / cols, ch = 40 / rows;
                const rMax = Math.hypot(cw, ch) * 0.56;
                ctx.beginPath();
                for (let r = 0; r < rows; r++) {
                    for (let c = 0; c < cols; c++) {
                        const delay = ((c + r) / (cols + rows - 2)) * 0.42;
                        const ti = Math.max(0, Math.min(1, (t - delay) / 0.58));
                        if (ti > 0) {
                            const rr = rMax * ti;
                            const px = 8 + (c + 0.5) * cw;
                            const py = 6 + (r + 0.5) * ch;
                            ctx.moveTo(px + rr, py);
                            ctx.arc(px, py, rr, 0, Math.PI * 2);
                        }
                    }
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "blocks") {
                const cols = 4, rows = 4;
                const total = cols * rows;
                const activeCount = Math.round(t * total);
                const cw = 36 / cols, ch = 40 / rows;
                ctx.beginPath();
                for (let idx = 0; idx < activeCount; idx++) {
                    const r = Math.floor(idx / cols);
                    const c = idx % cols;
                    ctx.rect(8 + c * cw - 0.3, 6 + r * ch - 0.3, cw + 0.6, ch + 0.6);
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "voronoi") {
                const activeCount = Math.round(t * _REVEAL_PREVIEW_VORONOI.length);
                ctx.beginPath();
                for (let i = 0; i < activeCount; i++) {
                    const poly = _REVEAL_PREVIEW_VORONOI[i];
                    if (poly.length < 3) continue;
                    ctx.moveTo(poly[0][0], poly[0][1]);
                    for (let k = 1; k < poly.length; k++) {
                        ctx.lineTo(poly[k][0], poly[k][1]);
                    }
                    ctx.closePath();
                }
                ctx.clip();
                fillMintA();
                ctx.restore();
                return;
            }

            if (modeId === "brush_path") {
                // Clip to letter A first, then stroke progressively along A's skeleton
                _tracePreviewLetterA(ctx, false);
                ctx.clip("evenodd");
                const segs = [
                    [13, 44, 26, 9],
                    [26, 9, 39, 44],
                    [17, 33, 35, 33]
                ];
                const lens = segs.map(s => Math.hypot(s[2] - s[0], s[3] - s[1]));
                const totalLen = lens[0] + lens[1] + lens[2];
                let rem = t * totalLen;
                ctx.strokeStyle = "#a7f3d0";
                ctx.lineWidth = 10;
                ctx.lineCap = "round";
                ctx.lineJoin = "round";
                ctx.beginPath();
                for (let i = 0; i < segs.length && rem > 0; i++) {
                    const s = segs[i];
                    const L = lens[i];
                    const f = Math.min(1, rem / L);
                    ctx.moveTo(s[0], s[1]);
                    ctx.lineTo(s[0] + (s[2] - s[0]) * f, s[1] + (s[3] - s[1]) * f);
                    rem -= L;
                }
                ctx.stroke();
                ctx.restore();
                return;
            }

            if (modeId === "islands") {
                // Sequential reveal of 3 topological islands: left dot, A (with hole), right dot
                const stage = Math.min(3, Math.floor(t * 3 + 0.5));
                ctx.fillStyle = "#a7f3d0";
                if (stage >= 1) {
                    ctx.beginPath();
                    ctx.arc(10.5, 11, 3.0, 0, Math.PI * 2);
                    ctx.fill();
                }
                if (stage >= 2) {
                    _tracePreviewLetterA(ctx, false);
                    ctx.fill("evenodd");
                }
                if (stage >= 3) {
                    ctx.beginPath();
                    ctx.arc(41.5, 11, 3.0, 0, Math.PI * 2);
                    ctx.fill();
                }
                ctx.restore();
                return;
            }

            fillMintA();
            ctx.restore();
        }

        function openRevealModePicker(node) {
            const existing = document.getElementById("pyxis-reveal-picker-overlay");
            if (existing) {
                if (typeof existing._pyxisStopAnim === "function") existing._pyxisStopAnim();
                existing.remove();
            }

            const tr = (key, fallback, params) => {
                if (window.PyxisI18n && typeof window.PyxisI18n.t === "function") {
                    const res = window.PyxisI18n.t(key, params);
                    if (res && res !== key) return res;
                }
                return fallback;
            };

            const overlay = document.createElement("div");
            overlay.id = "pyxis-reveal-picker-overlay";
            overlay.className = "pyxis-mesh-picker-overlay";

            const currentMode = String((node && node.properties && node.properties.mode) || "wipe").trim().toLowerCase();
            const modalTitle = tr("ui.picker.reveal_title", "Reveal Engines Gallery (Shape/Reveal)");
            const searchPlaceholder = tr("ui.picker.reveal_search", "Search reveal engine (e.g. wipe, clock, voronoi)...");

            overlay.innerHTML = `
                <div class="pyxis-mesh-picker-dialog">
                    <div class="pyxis-tag-picker-header">
                        <div class="pyxis-tag-picker-title">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="stroke: var(--accent-primary, #8b5cf6); width:18px; height:18px; fill:none; stroke-width:2;"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="12" y1="4" x2="12" y2="20"/><path d="M16 9l3 3-3 3"/></svg>
                            <span>${modalTitle}</span>
                        </div>
                        <input type="text" class="pyxis-tag-picker-search" id="pyxis-reveal-picker-search-input" name="pyxis-reveal-picker-search-input" placeholder="${searchPlaceholder}" autofocus>
                        <button class="pyxis-modal-close" id="btn-close-reveal-picker" style="background:transparent; border:none; color:var(--text-muted); cursor:pointer;">
                            <svg class="svg-icon" viewBox="0 0 24 24" style="width:18px; height:18px;"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                        </button>
                    </div>
                    <div class="pyxis-tag-picker-body" id="pyxis-reveal-picker-body-content"></div>
                </div>
            `;

            document.body.appendChild(overlay);

            const searchInput = overlay.querySelector("#pyxis-reveal-picker-search-input");
            const bodyContent = overlay.querySelector("#pyxis-reveal-picker-body-content");
            const btnClose = overlay.querySelector("#btn-close-reveal-picker");

            let rafId = null;
            let activeCanvases = [];

            const reducedMotion = Boolean(
                window.pyxisReducedAnimations ||
                (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches)
            );

            function stopAnimation() {
                if (rafId !== null) {
                    cancelAnimationFrame(rafId);
                    rafId = null;
                }
            }

            function closeModal() {
                stopAnimation();
                window.removeEventListener("keydown", escKeyHandler);
                overlay.remove();
            }
            overlay._pyxisStopAnim = stopAnimation;

            function easeInOutCubic(x) {
                return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
            }

            function renderAllCanvasesAt(t) {
                for (let i = 0; i < activeCanvases.length; i++) {
                    const item = activeCanvases[i];
                    _drawRevealModePreviewFrame(item.ctx, item.modeId, t);
                }
            }

            function startAnimationLoop() {
                stopAnimation();
                if (!activeCanvases.length) return;
                if (reducedMotion) {
                    renderAllCanvasesAt(0.58);
                    return;
                }
                const startTs = performance.now();
                const cycleMs = 2400;
                const activeMs = 1500;
                const holdMs = 2150;

                function tick(now) {
                    if (!overlay.isConnected) {
                        rafId = null;
                        return;
                    }
                    const elapsed = (now - startTs) % cycleMs;
                    let t = 0.0;
                    if (elapsed < activeMs) {
                        t = easeInOutCubic(elapsed / activeMs);
                    } else if (elapsed < holdMs) {
                        t = 1.0;
                    } else {
                        t = 0.0;
                    }
                    renderAllCanvasesAt(t);
                    rafId = requestAnimationFrame(tick);
                }
                rafId = requestAnimationFrame(tick);
            }

            const categoryOrder = [];
            REVEAL_MODE_DEFINITIONS.forEach(def => {
                if (categoryOrder.indexOf(def.catKey) === -1) categoryOrder.push(def.catKey);
            });

            function renderModes(filterText = "") {
                const cleanFilter = filterText.toLowerCase().trim();
                bodyContent.innerHTML = "";
                activeCanvases = [];
                let matchCount = 0;
                const dpr = Math.min(window.devicePixelRatio || 1, 2);

                categoryOrder.forEach(catKey => {
                    const catItems = REVEAL_MODE_DEFINITIONS.filter(def => {
                        if (def.catKey !== catKey) return false;
                        if (!cleanFilter) return true;
                        const label = tr("nodes.reveal.mode." + def.id, def.id).toLowerCase();
                        const desc = tr(def.descKey, def.descFallback).toLowerCase();
                        const catName = tr(def.catKey, def.catFallback).toLowerCase();
                        return def.id.includes(cleanFilter) || label.includes(cleanFilter) || desc.includes(cleanFilter) || catName.includes(cleanFilter);
                    });

                    if (catItems.length > 0) {
                        matchCount += catItems.length;
                        const catDiv = document.createElement("div");
                        catDiv.className = "pyxis-tag-category";

                        const catTitle = document.createElement("div");
                        catTitle.className = "pyxis-tag-cat-title";
                        catTitle.innerHTML = `<span>${tr(catKey, catItems[0].catFallback)}</span>`;
                        catDiv.appendChild(catTitle);

                        const grid = document.createElement("div");
                        grid.className = "pyxis-mesh-grid";

                        catItems.forEach(def => {
                            const card = document.createElement("div");
                            card.className = "pyxis-mesh-card" + (def.id === currentMode ? " active" : "");

                            const box = document.createElement("div");
                            box.className = "pyxis-mesh-svg-box";

                            const canvas = document.createElement("canvas");
                            canvas.width = Math.round(52 * dpr);
                            canvas.height = Math.round(52 * dpr);
                            canvas.style.width = "52px";
                            canvas.style.height = "52px";
                            canvas.style.display = "block";
                            const cctx = canvas.getContext("2d");
                            if (cctx) {
                                cctx.setTransform(dpr, 0, 0, dpr, 0, 0);
                                activeCanvases.push({ ctx: cctx, modeId: def.id });
                            }
                            box.appendChild(canvas);

                            const titleEl = document.createElement("div");
                            titleEl.className = "pyxis-mesh-title";
                            titleEl.textContent = tr("nodes.reveal.mode." + def.id, def.id);

                            const descEl = document.createElement("div");
                            descEl.className = "pyxis-mesh-desc";
                            descEl.textContent = tr(def.descKey, def.descFallback);

                            card.appendChild(box);
                            card.appendChild(titleEl);
                            card.appendChild(descEl);

                            card.onclick = () => selectMode(def.id);
                            grid.appendChild(card);
                        });

                        catDiv.appendChild(grid);
                        bodyContent.appendChild(catDiv);
                    }
                });

                if (matchCount === 0) {
                    const emptyMsg = tr("ui.picker.reveal_not_found", `No reveal engines found matching "${filterText}"`, { query: filterText });
                    bodyContent.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 20px; font-size: 13px;">${emptyMsg}</div>`;
                }

                startAnimationLoop();
            }

            function selectMode(modeKey) {
                closeModal();
                if (!node) return;
                if (!node.properties) node.properties = {};
                if (node.properties.mode !== modeKey) {
                    node.properties.mode = modeKey;
                    if (typeof node.reconcileRevealInputs === "function") {
                        node.reconcileRevealInputs();
                    } else if (window.PyxisUINodeLifecycle && typeof window.PyxisUINodeLifecycle.reconcileNode === "function") {
                        window.PyxisUINodeLifecycle.reconcileNode(node);
                    }
                    if (window.PyxisUINodeLifecycle && typeof window.PyxisUINodeLifecycle.commitNodeState === "function") {
                        window.PyxisUINodeLifecycle.commitNodeState(node, { resize: true, undoTag: "reveal-mode-change", saveDelay: 50 });
                    } else {
                        if (typeof node.computeSize === "function") {
                            const sz = node.computeSize();
                            if (sz && sz.length >= 2) {
                                node.size[0] = sz[0];
                                node.size[1] = sz[1];
                            }
                        }
                        if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
                        if (window.PyxisUndoManager) window.PyxisUndoManager.recordState("reveal-mode-change");
                        if (typeof window.__pyxis_schedule_save === "function") window.__pyxis_schedule_save(50);
                    }
                }
            }

            renderModes();
            setTimeout(() => {
                const activeCard = bodyContent.querySelector(".pyxis-mesh-card.active");
                if (activeCard) {
                    activeCard.scrollIntoView({ block: "center", behavior: "instant" });
                }
            }, 30);

            if (searchInput) {
                searchInput.oninput = function() {
                    renderModes(this.value);
                };
                setTimeout(() => searchInput.focus(), 20);
            }

            if (btnClose) {
                btnClose.onclick = () => closeModal();
            }

            overlay.onclick = (e) => {
                if (e.target === overlay) closeModal();
            };

            const escKeyHandler = (e) => {
                if (e.key === "Escape") {
                    closeModal();
                }
            };
            window.addEventListener("keydown", escKeyHandler);
        }

        window.getAssPathBBox = getAssPathBBox;
        window.getOrCreateAssPath2D = getOrCreateAssPath2D;
        window.assPathToSvg = assPathToSvg;
        window.openShapesLibGridPicker = openShapesLibGridPicker;
        window.openRevealModePicker = openRevealModePicker;
        window.showFFmpegDownloadModal = showFFmpegDownloadModal;


