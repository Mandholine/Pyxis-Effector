# Pyxis Effector v1.1.9 (Beta) — Summary of Changes

This release consolidates the modular architecture, introduces major new vector and kinematic nodes (`Shape/Reveal`, `Functions/Move by Shadtrick`, `Functions/Colorset`), adds subtree folding and per-output preview tabs, improves OpenType kerning and font identity parity, and delivers substantial performance and stability upgrades.

### New Nodes and Features
* **`Shape/Reveal` (new node):** Stateless progressive reveal of filled shapes driven by `Progress (t)` (`0.0`–`1.0`) fitted to the real ink area. Includes 13 reveal engines (`wipe`, `split_center`, `blinds`, `radial`, `clock`, `shaped_iris`, `ink_drops`, `noise_dissolve`, `halftone`, `blocks`, `voronoi`, `brush_path`, `islands`), 7 edge styles (`clean`, `wave`, `zigzag`, `jagged`, `brush`, `burn`, `pixel_steps`), smooth cubic Bézier output by default (`subdivs = 0`), `Onepath` / `Subpaths` mode with signed `Offset` across all 8 multi-piece engines, geometric anchors (`center`, `origin`, `relative`, `absolute`), `clip`/`iclip`/`shape` output modes, and `draw`/`erase` actions.
* **`Functions/Move by Shadtrick` (new node):** Shadow-channel (`\xshad`/`\yshad`) motion generator natively compatible with `Basics/Builder`, `\pos`, `\move`, any `\an1..\an9` alignment, and `\clip`/`\iclip` masks. Includes 3 modes (`advanced`, `trajectory`, `jitter`), configurable `(0, 0)` anti-flicker protection (`min_shad`), dedicated iterators (`sh_i`, `sh_n`), a `Close Path` option, and universal chaining.
* **`Functions/Colorset` (new node):** Allows scheduling global colour changes based on absolute video time (`H:MM:SS.mmm`) with dynamically expandable rows, transition smoothing (`\t`) or hard cuts, optional ASS colour inputs per row, and a cyclic tag selector (`Tag:`) compatible with Dark Tags.
* **`System/Output` subtree folding & generation toggle:** Added an independent generation toggle (`enabled`, without affecting `System/Previewer`) and magnetic folding of each Output's exclusive upstream subtree (`tree_folded`) to keep large graphs clean.
* **`System/Previewer` per-output tabs:** Collapsible tabs for each connected `System/Output` with 4 clear visual state levels (`ON`/`OFF` and hover) and theme-anchored accent colours, allowing outputs to be toggled in preview without triggering automatic refreshes.
* **`Shape/Transform` — `distort3` mode and new interpolators (`interp_mode`):**
  * Bidirectional vector morphing with automatic multi-piece partitioning (centroid-guided Voronoi by default, any of `Slicer`'s 23 cutting engines, or the new `path_segments` geodesic engine that follows the internal stroke path while preserving holes).
  * Cyclic `interp_mode` selector in `distort`, `distort2`, and `distort3` with 5 modes: `linear`, `rigid_blend`, `intrinsic`, `arap`, and `sdf`.
* **`Functions/Particles` — Hole filtering (`Ignore Holes`):** New `outer_only` checkbox in `outline` mode that excludes internal holes (such as the holes in `o`, `e`, or `B`) via true point-in-polygon containment, preserving nested islands inside a hole (for example, a letter inside a frame).
* **`Functions/Tag Oscillator` — `Custom Trans In Mid` and workflow improvements:** New free-form field to insert intermediate `\t(t1, t2, ...)` blocks by cutting the wave at `t1` and resuming it synchronized from `t2`, `Seq Offset` visible in all modes, automatic continuous transition when `trans_ms` is empty, and support for multiple intervals in list (`Start Time`/`End Time`).
* **Canvas drag mode (Mac/tablet):** New button in the floating toolbar to toggle between box selection and panning with left-click, persisting the preference across sessions.

### Improvements to Existing Nodes
* **Motion trilogy (`Move by Return`, `Move by Tags`, `Move by Shadtrick`):**
  * Complete redesign with canonical modes `advanced`, `trajectory`, and `jitter`, dynamic `\t` rows with `extra_tags`, `Step`/`Points` duality, `Close Path` option, automatic sub-frame transition trimming based on the video framerate, and universal composition/chaining on a single frame or pivot.
  * In `Move by Tags`: automatic real alignment compensation (`\an` -> `\an7`) for negative coordinates without shifting the text, and elimination of the vertical dead zone in `libass`/VSFilter.
* **`Basics/Builder`:** Full parity for embedded tags in `text` mode, deferred evaluation of `Output.Tags` per `bu_i` respecting precedence (`Output.Tags > Builder.Tags > In1..InN`), and single-pivot protection when combined with `Move by Tags`.
* **Anchor and `\clip`/`\iclip` system:**
  * `Shape/Union & Divide` unified under dual anchoring (`piece` in `divide`/`subpaths`, `shape` in `union`) with `origin_align` support and `d_x`/`d_y` variables.
  * `\clip`/`\iclip` outputs automatically positioned in absolute screen coordinates matching the active alignment (`Slicer`, `Clipper`, `Concentric Borders`, `Multi`).
  * `Shape/Clipper` now defaults to `relative` to preserve the typographic baseline.
* **Position variables and indices:**
  * Exposed `s_x`/`s_y`, `d_x`/`d_y`, `a_x`/`a_y`, `p_x`/`p_y`, `ip_x`/`ip_y`, and `tp_x`/`tp_y` in vector and particle generators.
  * Support for index `n` (last element) in unit lists, deduplicated/sorted `word.syls`, and aggregate properties (`char.n`, `word.n`, `syl.n`).
* **`Variables/Define Vars` and expressions:** Universal `In`/`Out` ports to inject variables at any point in the graph, multi-argument support in `Re(...)` / `by.<iter>.Re(...)`, and direct variable resolution in disconnected inline fields.
* **`Shape/Library`:** All 80 vector primitives are now centered exactly at `(0, 0)`.

### Performance and Stability
* **4-level adaptive parallel scheduler:** Automatic parallelization by line, by unit (`char`/`syl`/`word`), or by `MaxLoop`/`FBF` iterations with bit-for-bit deterministic ordering.
* **4-layer early abort:** Skips unnecessary processing when `Output.Return` is empty or any `MaxLoop` evaluates to `<= 0` iterations.
* **Geometry and stroke caches:** Optimizations in Voronoi, `Shape/Manipulator`, `Shape/Transform`, `Shape/Stroke` (from ~1 l/s to >70 l/s in `Walker -> Stroke` animations), and in the expression evaluator.
* **Cross-platform typography, OpenType `GPOS` kerning, and font identity:** Unified SFNT scaling, sub-pixel kerning parity (`Kerning: yes/no`), and deterministic font collision resolution across Windows (GDI), Linux, and macOS (FreeType).
* **Centralised project and media metadata:** Unified video, audio, and script metadata handling across live Aegisub sessions, final generation, Previewer, and standalone Base Mode.
* **Windows stability and responsiveness:** Fixed font and icon handle leaks affecting screenshots and WebView2, prevented Windows power throttling on background processes, and eliminated the busy cursor flash when pre-warming worker pools on launch.

### UI and User Experience
* **Unified UI architecture:** Internal refactoring of all node interfaces sharing a common kit of controls, editors, and rendering, keeping each node's visual identity intact and protecting `Float32Array` and `onblur` field editing.
* **Persistent interface zoom:** `ui_zoom` scale saved across sessions with `Ctrl + +`/`-`/`0` shortcuts and accidental zoom lock.
* **Inline editors and autocomplete:** Line wrapping by logical units with performance protection for very large shapes (>4,000 characters), global disabling of autofill/spellcheck, and scroll synchronization in `Define Vars`.
* **Integrated viewers and manual:** Unified toolbar with a 24 px scrubber, 1 s delayed tooltips, and global `Ctrl+E` shortcut to reset view/framing in the Previewer.
* **Respected resizing:** Editing text fields or adjusting `MaxLoop` no longer resets the manual size given to the node.

### Bug Fixes
* Fixed premature pruning of `Basics/Only` when the condition depends on coordinates or sub-loop iterators after `Functions/Particles`.
* Fixed time row counting in `Traj. + Advanced` when coordinates contain expressions with commas.
* Fixed scrollbar dragging in `String`, `Number`, and `Define Vars`.
* Fixed false `\p1` injection before normal text when using `Move by Tags` with `Basics/Builder`.
* Fixed duplicate native tooltips in the F1 console and Previewer, as well as closing the help viewer when minimized.
* Fixed accidental deselection when dragging with the hand tool and dragging errors when deselecting nodes in LiteGraph.
* Fixed saving/processing errors in `cleanup-temp` and `process_graph`, and silenced polling HTTP log spam in the console.

### Compatibility Notices
* **`Functions/Particles`:** The `outline_v2` mode has been renamed to **`outline`** and the redundant **`border`** mode has been removed (replaced by the **`Ignore Holes`** / `outer_only` checkbox inside `outline`).
* **Canonical renames:** `Functions/Move Text` has been renamed to **`Functions/Move by Return`** and `Functions/Move Tag` has been renamed to **`Functions/Move by Tags`**, removing their old names and parameters (`shadtrick`, `waypoints`, `anchor` on those nodes).
* **`Variables/Define Vars`:** Text strings and tags now require Python-style quotes (no changes in `Basics/String`).
* **CI/Build:** `workflow_dispatch` now includes the optional platform selector (`all`, `win64`, `linux64`, `linux-arm64`, `macos-arm64`, `macos-x64`) to build test artifacts on demand without creating Releases or consuming unnecessary minutes.