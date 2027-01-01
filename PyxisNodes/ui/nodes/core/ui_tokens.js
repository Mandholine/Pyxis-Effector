/*
 * Pyxis Effector - Unified Core UI Tokens
 * Single Source of Truth (SSOT) for canonical fonts, persistent control colors,
 * semantic per-node accent palettes, geometry metrics, anchor/order profiles,
 * and z-index tiers.
 */

(function(global) {
    "use strict";

    const FONTS = Object.freeze({
        field: "bold 11px Consolas, monospace",
        codeCard: "bold 12px Consolas, monospace",
        codePlaceholder: "italic 11px sans-serif",
        bodyBtn: "bold 11px monospace",
        checkMark: "bold 11px sans-serif",
        headerPill: "bold 10px monospace",
        outputLabel: "11px Arial, sans-serif",
        footer: "italic 11px monospace",
        title: "bold 14px Arial, sans-serif",
        helpIcon: "bold 11px sans-serif"
    });

    const COLORS = Object.freeze({
        // Base persistent control palette
        controlBg: "#12161f",
        headerPillBg: "rgba(18, 22, 31, 0.85)",
        controlBorder: "#8b5cf6",
        controlText: "#a7f3d0",
        placeholder: "#64748b",
        labelMuted: "#94a3b8",
        white: "#ffffff",

        // Semantic accent palettes preserved from original per-node designs
        accents: Object.freeze({
            cyan: Object.freeze({
                border: "#0ea5e9",
                secondaryBorder: "#0284c7",
                text: "#38bdf8"
            }),
            emerald: Object.freeze({
                bg: "rgba(16, 185, 129, 0.16)",
                darkBg: "rgba(6, 78, 59, 0.85)",
                solid: "#10b981",
                border: "#10b981",
                brightBorder: "#34d399",
                text: "#a7f3d0",
                brightText: "#ecfdf5"
            }),
            danger: Object.freeze({
                border: "#ef4444",
                text: "#fca5a5",
                rose: "#f43f5e",
                disabledBorder: "#4b5563",
                disabledText: "#64748b"
            }),
            slateButton: Object.freeze({
                bg: "#1e293b",
                border: "rgba(255, 255, 255, 0.1)",
                plusText: "#38bdf8",
                minusText: "#f43f5e",
                disabledText: "#475569"
            }),
            inactive: Object.freeze({
                bg: "rgba(30, 41, 59, 0.65)",
                checkboxBg: "rgba(15, 23, 42, 0.7)",
                border: "#475569",
                mutedBorder: "#64748b",
                text: "#94a3b8"
            })
        }),

        // Scrollbar states
        scrollbarTrackIdle: "rgba(255, 255, 255, 0.08)",
        scrollbarTrackDrag: "rgba(255, 255, 255, 0.12)",
        scrollbarThumbIdle: "rgba(139, 92, 246, 0.78)",
        scrollbarThumbDrag: "rgba(167, 139, 250, 0.95)",

        // Semantic status colors
        statusOk: "#10b981",
        statusWarning: "#fbbf24",
        statusCritical: "#f43f5e",

        // Dracula syntax highlighting palette used by Variables/Define Vars
        syntax: Object.freeze({
            ident: "#f8f8f2",
            comment: "#6272a4",
            string: "#f1fa8c",
            number: "#bd93f9",
            operator: "#ff79c6",
            keyword: "#ff79c6"
        })
    });

    const GEOMETRY = Object.freeze({
        padL: 22,
        padR: 12,
        startY: 11,
        rowGap: 23,
        fieldH: 18,
        fieldR: 5,
        pillY: -25,
        pillH: 20,
        pillR: 10,
        pillGap: 6,
        pillRightPad: 8,
        footerReserve: 22,
        footerBaselineOffset: 6,
        helpIconRadius: 7.5,
        helpIconX: 13,
        helpIconBottomOffset: 13,
        defaultRightReserveEmpty: 20,
        defaultRightReservePad: 38,
        outputRightReserve: 95,
        previewerRightReserve: 182
    });

    const ANCHOR_PROFILES = Object.freeze({
        shape: Object.freeze([
            Object.freeze({ full: "center", short: "Center" }),
            Object.freeze({ full: "origin", short: "Origin" }),
            Object.freeze({ full: "relative", short: "Relative" }),
            Object.freeze({ full: "absolute", short: "Absolute" })
        ]),
        piece: Object.freeze([
            Object.freeze({ full: "pieces", short: "Pieces" }),
            Object.freeze({ full: "relative", short: "Relative" }),
            Object.freeze({ full: "relative2", short: "Relative2" }),
            Object.freeze({ full: "origin", short: "Origin" }),
            Object.freeze({ full: "center", short: "Center" }),
            Object.freeze({ full: "parent_org", short: "Parent Org" }),
            Object.freeze({ full: "pos", short: "Pos" }),
            Object.freeze({ full: "absolute", short: "Absolute" })
        ]),
        anim: Object.freeze([
            Object.freeze({ full: "relative", short: "Relative" }),
            Object.freeze({ full: "center", short: "Center" }),
            Object.freeze({ full: "origin", short: "Origin" })
        ]),
        trajectory: Object.freeze([
            Object.freeze({ full: "center", short: "Center" }),
            Object.freeze({ full: "origin", short: "Origin" }),
            Object.freeze({ full: "first_point", short: "First Pt" })
        ]),
        cardinal: Object.freeze([
            Object.freeze({ full: "center", short: "Center" }),
            Object.freeze({ full: "topleft", short: "TopLeft" }),
            Object.freeze({ full: "topright", short: "TopRight" }),
            Object.freeze({ full: "bottomleft", short: "BottomLeft" }),
            Object.freeze({ full: "bottomright", short: "BottomRight" })
        ])
    });

    const ORDER_PROFILES = Object.freeze({
        linear1D: Object.freeze([
            Object.freeze({ full: "normal", short: "Normal" }),
            Object.freeze({ full: "invert", short: "Invert" }),
            Object.freeze({ full: "5", short: "Center" }),
            Object.freeze({ full: "-5", short: "Edges" }),
            Object.freeze({ full: "odd_even", short: "Odd/Even" }),
            Object.freeze({ full: "rand", short: "Rand" })
        ]),
        move1D: Object.freeze([
            "normal",
            "invert",
            "5",
            "-5",
            "odd_even",
            "rand",
            "pingpong"
        ]),
        spatial2D: Object.freeze([
            Object.freeze({ full: "79", short: "79 (TL->BR)" }),
            Object.freeze({ full: "97", short: "97 (TR->BL)" }),
            Object.freeze({ full: "13", short: "13 (BL->TR)" }),
            Object.freeze({ full: "31", short: "31 (BR->TL)" }),
            Object.freeze({ full: "71", short: "71 (TL->BL)" }),
            Object.freeze({ full: "17", short: "17 (BL->TL)" }),
            Object.freeze({ full: "93", short: "93 (TR->BR)" }),
            Object.freeze({ full: "39", short: "39 (BR->TR)" }),
            Object.freeze({ full: "5", short: "5 (Radial)" }),
            Object.freeze({ full: "-5", short: "-5 (Implos)" }),
            Object.freeze({ full: "cw", short: "cw (CW)" }),
            Object.freeze({ full: "ccw", short: "ccw (CCW)" }),
            Object.freeze({ full: "rand", short: "Rand" })
        ]),
        spatial2DPath: Object.freeze([
            Object.freeze({ full: "79", short: "79 (TL->BR)" }),
            Object.freeze({ full: "97", short: "97 (TR->BL)" }),
            Object.freeze({ full: "13", short: "13 (BL->TR)" }),
            Object.freeze({ full: "31", short: "31 (BR->TL)" }),
            Object.freeze({ full: "71", short: "71 (TL->BL)" }),
            Object.freeze({ full: "17", short: "17 (BL->TL)" }),
            Object.freeze({ full: "93", short: "93 (TR->BR)" }),
            Object.freeze({ full: "39", short: "39 (BR->TR)" }),
            Object.freeze({ full: "5", short: "5 (Radial)" }),
            Object.freeze({ full: "-5", short: "-5 (Implos)" }),
            Object.freeze({ full: "cw", short: "cw (CW)" }),
            Object.freeze({ full: "ccw", short: "ccw (CCW)" }),
            Object.freeze({ full: "rand", short: "Rand" }),
            Object.freeze({ full: "path", short: "Path" }),
            Object.freeze({ full: "path_inv", short: "PathInv" })
        ])
    });

    const Z_INDEX = Object.freeze({
        canvas: 0,
        embeddedPlayer: 1000,
        inlineEditor: 90000,
        topbar: 100000,
        tooltip: 100001,
        pipWindow: 150000,
        modalPicker: 2000000,
        confirmDialog: 5000000,
        fullscreenPlayer: 10000000,
        toast: 50000000
    });

    global.PyxisUITokens = Object.freeze({
        FONTS,
        COLORS,
        GEOMETRY,
        ANCHOR_PROFILES,
        ORDER_PROFILES,
        Z_INDEX
    });
})(typeof window !== "undefined" ? window : globalThis);
