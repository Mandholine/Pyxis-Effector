# System

The **System** category comprises master nodes for terminal event assembly, real-time interactive previewing via WebAssembly (JASSUB/libass), Python and Lua scripting, and execution performance diagnostics.

---

## 1. Node `System/Output` (Terminal Assembler and ASS Emitter)

* **Canonical Category:** `System` (UI: *System / Output*)
* **Purpose:** Mandatory terminal node of the generation graph. Compiles processed event streams, resolves style and typographic scale precedences, manages hierarchical queue sequencing, and writes resulting dialogue lines into Aegisub's active subtitle script.

![System/Output](img/output.png)

### 1.1. Header Mode Combos
1. **`[2.1] Apply to` (`apply_to`):** Scope of dialogue lines in Aegisub to which the graph is applied:
   * `Sel. Lines` (*Selected Lines*): Processes exclusively valid lines currently selected in the Aegisub grid; when no eligible line is selected, falls back strictly to the first valid dialogue line (excluding `Comment:`, prior `pyxis_fx` effect lines, and lines whose ASS `Text` field is empty or has no visible content outside `{...}`, while preserving `\p1` vector drawings).
   * `Style Lines`: Processes all valid dialogue lines whose style matches solely the first style (in order of appearance) found within the active eligible selection, or the first valid line's style when nothing eligible is selected.
   * `All Lines`: Processes every valid dialogue line (non-comment, without `pyxis_fx`, and containing visible text or `\p1` vector drawing commands) across the subtitle file, ignoring the current Aegisub grid selection.

### 1.2. Input Ports (*Inputs*)
1. **`Loop / Domain`:** Primary execution flow signal originating from the terminal node of the active branch (`Main Loop`, `MaxLoop`, `Script Code`).
2. **`Layer`:** Target ASS layer number where the generated dialogue line will be placed (e.g. `0`, `1`, `5`). If unwired and not overridden in `Define Vars`, defaults to `0`.
3. **`Start Time`:** Start timestamp of the ASS event in milliseconds ($ms$). If unwired, adopts the canonical default start time resolved according to the active `Main Loop` iterator:
   * `line` mode: $\text{line.start\_time}$
   * `syl` mode: $\text{line.start\_time} + \text{syl.start\_time}$
   * `char` mode: $\text{line.start\_time} + \text{syl.start\_time} + \text{char.start\_time}$
   * `word` mode: $\text{line.start\_time} + \text{word.start\_time}$
   * *Temporal Sovereignty:* If an upstream signal is wired to this port (or `st` / `start_time` is defined in `Define Vars`), the received value sovereignly and absolutely dictates the start time of the subtitle event on the video timeline, without mutating or compounding into the intrinsic karaoke metrics of child units (`syl.start_time`, `char.start_time`).
4. **`End Time`:** End timestamp of the ASS event in milliseconds ($ms$). If unwired, adopts the canonical default end time resolved according to the active `Main Loop` iterator:
   * `line` mode: $\text{line.end\_time}$
   * `syl` mode: $\text{line.start\_time} + \text{syl.end\_time}$
   * `char` mode: $\text{line.start\_time} + \text{syl.start\_time} + \text{char.end\_time}$
   * `word` mode: $\text{line.start\_time} + \text{word.end\_time}$
   * *Temporal Sovereignty:* If an upstream signal is wired to this port (or `et` / `end_time` is defined in `Define Vars`), it directly and sovereignly governs the closing timestamp of the event on the video timeline.
5. **`Tags`:** Consolidated ASS tag block (`{\pos...\1c...\blur...}`). Serialised at the beginning of the dialogue event.
6. **`Return`:** Textual payload of the event: plain dialogue text or ASSdraw vector paths (`m ... l ... b ...`).
7. **`Queue ID`:** Optional alphanumeric identifier to group generated lines into a post-rendering logical queue. Written directly into the `Actor` field of each `Dialogue:` line.
8. **`Queue Order`:** Integer numeric emission priority for the queue to determine ordering in the subtitle document.

### 1.3. Controls and Body Properties
1. **`[2.2] Queue ID` (`queue_id`):** Default queue identifier if the input port remains unwired (default: `""` $\to$ `"default"` queue).
2. **`[2.3] Queue Order` (`queue_order`):** Default numeric emission priority if the input port remains unwired (default: `""` $\to$ order `0`).
3. **`origin_align`:** Numeric origin alignment for anchor calculation (default: `5` / Centre).

### 1.4. Output Ports (*Outputs*)
1. **`[1.1] Preview`:** Dedicated diagnostic output transmitting compiled events directly to `System/Previewer` for interactive canvas playback.

### 1.5. Algorithmic Behaviour and ASS Compilation
During compilation:
1. Validates `start_time` and `end_time` timestamps, ensuring $t_{\text{end}} \ge t_{\text{start}}$.
2. Merges tags received via `Tags`, stripping direct syntax duplicates.
3. **Scale Precedence Hierarchy (`\fscx`/`\fscy`):**
   To prevent libass or VSFilter from applying unintended distortions to vector paths defined in absolute coordinates when the base ASS style specifies a scale other than 100%, the engine enforces a strict 4-tier hierarchy:
   * **Tier 1 (Plain text or karaoke):** The node injects no scale tags; text naturally inherits the scale defined in the ASS style.
   * **Tier 2 (ASS Style):** Sets the baseline typographic scale.
   * **Tier 3 (Vector shapes):** If the emitted payload is a vector path (`\p1`, ASSdraw `m ...`), the engine automatically injects `\fscx100` and `\fscy100` to neutralise style scaling and preserve 1:1 on-screen proportions.
   * **Tier 4 (Explicit user tag):** If the user explicitly connects or types `\fscx` or `\fscy` into the `Tags` port, this override takes precedence over the neutral default.
4. **Stateful Style Tracker (`ActiveStyleState`):**
   * **Pre-check fast validation:** If the dialogue line contains no override tags (simple karaoke like `{\k50}`), the engine bypasses state machine allocations to speed up plain line processing.
   * **Sequential syllable-level state machine:** When the line contains override tags (`\pos`, `\an`, `\fs`, `\fscx`, `\fscy`, `\fsp`, `\b`, `\i`, `\bord`, `\shad`, `\1c`..`\4c`, `\alpha`, `\1a`..`\4a`, `\frz`, `\r`), the engine cumulatively tracks modifications block by block.
   * **Dynamic typographic measurement:** Unit dimensions (`width`, `height`) are evaluated through the font engine taking active font size and format overrides into account.
   * **Line kinematics and anchor positioning:** An explicit `\pos(x,y)` anchors the dialogue line to those coordinates based on effective alignment `\an`, projecting derived coordinates onto descendant syllables and characters.
   * **Unit inheritance:** Context units (`syl`, `char`, `word`, `line`) expose style properties with cascading fallback: `Unit -> Line -> Style -> Defaults`.
   * **Typographic Spacing Calculation:** When an ASS style defines `Spacing > 0` or an inline `\fsp` tag is present, the engine computes the effective horizontal spacing increment ($S_{\text{eff}} = \text{Spacing} \times \frac{\text{ScaleX}}{100} \times \text{FactorX}$). This increment is applied uniformly between adjacent syllables and individual child glyphs (`char.left`, `char.center`, `char.right`), preserving libass/VSFilter alignment.
5. Serialises the final line into standard ASS dialogue format, assigning `Queue ID` to the `Actor` field:
   $$\texttt{Dialogue: } \text{Layer}, \, t_{\text{start}}, \, t_{\text{end}}, \, \text{Style}, \, \mathbf{Queue\_ID}, \, \text{MarginL}, \, \text{MarginR}, \, \text{MarginV}, \, \text{Effect}, \, \texttt{\{Tags\}} \text{Return}$$
6. **Queue Architecture and Global ASS Output Sequencing:**
   * **Output branch isolation:** Each `Output` node evaluates its branch independently with its own context container, without sharing variables or kinematic states with other terminal nodes.
   * **Global queue sequencing:** Once all branches complete event generation, lines are grouped by `Queue ID` and written into the ASS document using the sorting key:
     $$\text{SortKey}(Q) = \left(\min_{l \in Q}(\text{queue\_order}_l), \, \text{qid}\right)$$
     * **1. Numeric Priority:** Queues with lower numeric `Queue Order` are emitted first.
     * **2. Alphabetical Tiebreaker:** If two or more queues share the identical order, they are sorted alphabetically by `Queue ID`.
     * **3. Default Queue:** Omitted identifiers default to the `"default"` queue.
     * **4. Intra-Queue Order:** Within each queue, lines maintain original event sequence:
       $$\text{SortKey}(l) = (\text{queue\_order}_l, \, \text{line\_idx}_l)$$

### 1.6. Tree Folding and Generator Toggle
* **Tree Folding (`tree_folded`):** On the title bar, beside the target-lines badge, a small capsule hides the exclusive upstream nodes feeding this `Output`. While folded, it displays the count of hidden nodes and subtle stacked arcs along the left edge; dragging the `Output` moves those hidden nodes along with it. Nodes shared with another unfolded `Output` stay visible.
* **Line Generator Toggle (`enabled`):** At the bottom-right of the node body (below the `Align` label) there is an `ON` / `OFF` switch. Turning it off dims the node and skips it during final export to Aegisub, without affecting what any `System/Previewer` displays.

### 1.7. Synergies and Best Practices
* **Parallel Multilayer Rendering:** Use separate `Output` nodes to isolate layers (e.g. Layer 0 for shadows with `Queue Order = 1`, Layer 1 for the main text with `Queue Order = 2`).
* **Actor Production Tagging:** Use descriptive identifiers in `Queue ID` (such as `"FX_Outline"` or `"FX_Body"`) to filter, inspect, and toggle generated lines directly within the Aegisub grid.

---

## 2. Node `System/Previewer` (WebAssembly Real-Time Player)

* **Canonical Category:** `System` (UI: *System / Previewer*)
* **Purpose:** Real-time video and subtitle preview player accelerated via WebAssembly (JASSUB/libass), clamped strictly to the active effect time window without requiring pre-rendering transcode delays.

![System/Previewer](img/previewer.png)

### 2.1. Input Ports (*Inputs*)
1. **`Output`:** Signal connection from the `Preview` port of one or more `Output` nodes to composite multilayer previews simultaneously.

### 2.2. Header Actions
1. **`[1.1] Source Toggle`:**
   * **Base Preset (CD Icon / `preview_base.ass`):** Isolated sandbox environment with preloaded video and template.
   * **Active Aegisub Project (Aegisub Icon):** Loads video, audio, styles, and timing from the active Aegisub session.
2. **`[1.2] Render Mode Toggle (`render_mode` — Typesetting / mpv)`:**
   * **Availability:** Switchable at any time from the node header, the floating window top bar, and the transport control bar in fullscreen mode.
   * **Typesetting Mode (Circular `TS` Icon / `"typesetting"`, default):** Rasterises subtitles onto the native video canvas replicating 1:1 Aegisub and VSFilter behaviour. On anamorphic videos, preserves the un-deformed 1:1 rectangular aspect ratio of fonts and vector geometries ($PAR = 1.0$), optimised for pixel-accurate sign alignment, borders, and vector clip masks.
   * **mpv Mode (Circular `Play` Icon / `"mpv"`):** Faithfully emulates mpv's default rendering engine:
     * **Screen-Space Rasterisation (High-DPI):** Renders glyphs directly at physical monitor resolution, maintaining crisp edges under focal zoom without texture pixelation.
     * **Isotropic Typography Proportions:** Injects in-memory `LayoutResX` and `LayoutResY` headers to prevent horizontal or vertical font squashing whenever `PlayRes` aspect ratio differs from the video container.
     * **Native Anamorphic Stretch:** On videos with non-square pixels ($SAR \neq DAR$, such as 1440x1080 or 720x480 displayed in 16:9), conveys storage dimensions to libass to compute the Pixel Aspect Ratio ($PAR = DAR / SAR$) and stretch glyphs and vector paths horizontally, matching mpv's default presentation identically.
     * **Isolated Runtime Scope:** Operates strictly within the live preview player; does not modify compiled lines generated by `Output` or disk encoding in `Hardsub`.
3. **`[1.3] Pin / Detach Button`:**
   * Detaches the player into a floating overlay window to preserve visual reference while navigating the canvas.
4. **`[1.4] Refresh Button`:**
   * Recompiles branches wired to `Output`, updates the subtitle track in JASSUB/libass, and executes telemetry profiling over generated lines.
   * **Scene Coexistence:** In the viewport, only eligible original lines replaced by the `Output` scope (`Sel. Lines`, `Style Lines`, `All Lines`) are commented out, leaving coexisting dialogue, signs, and vetoed/empty lines untouched.
   * **Playback Window:** The playable segment is always bounded to the eligible target scope's dialogue lines with a 2-second margin before and after (`Sel. Lines`, `Style Lines`, or `All Lines`), excluding `Comment:` lines, prior `pyxis_fx` lines, and lines whose ASS `Text` field is empty, whitespace-only, or contains only `{...}` blocks and line breaks with no visible content (preserving `\p1` vector drawings); if no eligible lines remain, it falls back safely to `0.0 s .. 15.0 s`. When multiple `Output` nodes feed a `Previewer`, the window expands to the union of the broadest scope (`All Lines` > `Style Lines` > `Sel. Lines`); when no `Output` node is connected, the viewer retains the playback window of the first `Output` in the graph while generating no effects and commenting no lines upon pressing *Refresh*. Changing `Apply to` or `Output <-> Previewer` connections updates only the playback window immediately without triggering an automatic *Refresh*.
   * **Audio Compatibility:** Audio is played directly whenever the viewer engine decodes it natively (AAC, MP3, Opus, Vorbis, FLAC and standard PCM in MP4, MKV/MKA, WebM, Ogg, FLAC or WAV). When the video file contains formats unsupported by the browser (AC-3, E-AC-3, DTS, TrueHD, MP2, WMA, ADPCM, among others), Pyxis generates a unified MP4 file through lossless video stream copy (`-c:v copy`) and lightweight AAC transcoding (`-c:a aac -movflags +faststart`), preserving frame-accurate native sync and preventing demuxer buffer stalls.
5. **`[1.5] Hardsub Render Button (FFmpeg Export)`:**
   * Opens the export dialogue to burn subtitles (*hardsub*) into an encoded MP4 video file via FFmpeg. Transcoding runs strictly and exclusively upon triggering this action.

### 2.3. Transport Bar and Playback Controls
1. **`[2.1] Relative Scrubber Bar:`** Draggable timeline mapped to effect duration ($0 \dots T_{\text{dur}}$), synchronised via frame callbacks (`requestAnimationFrame`).
2. **`[2.2] Relative Timecode Display:`** Displays current position and total duration in `MM:SS` format.
3. **`[2.3] Volume Controls:`** Mute toggle button and audio gain slider.
4. **`[2.4] Previous Frame (-1 Frame):`** Steps back exactly one frame.
5. **`[2.5] Jump Backward (-10s):`** Shifts playback 10 seconds backwards within the effect window.
6. **`[2.6] Play / Pause Toggle:`** Continuous playback toggle.
7. **`[2.7] Jump Forward (+10s):`** Shifts playback 10 seconds forwards within the effect window.
8. **`[2.8] Next Frame (+1 Frame):`** Steps forward exactly one frame.
9. **`[2.9] Settings Menu:`** Loop playback toggle and playback speed selector ($0.25\times, 0.5\times, 1.0\times, 1.5\times, 2.0\times$).
10. **`[2.10] Fullscreen Toggle:`** Maximises video viewport. The transport bar retains instant access to the render mode toggle (`TS` / `Play`) and automatically elevates toast notifications above interactive controls, allowing pointer events to pass through seamlessly.
11. **`[2.11] Solid Neutral Grey Background:`** Standalone audio tracks render over a neutral grey backdrop (`#2a2a2a`) for optimal subtitle contrast.
12. **`[2.12] Thermal Heatmap:`**
    * Plots per-frame rendering cost of generated lines via a spline curve, colour-coded against the frame budget ($\text{Budget}_{\text{ms}} = 1000 / \text{FPS}$): cyan (low load), green (moderate), orange (near limit), and red (budget exceeded $>100\%$).
    * Hovering over the seekbar vertically expands the curve, displaying the reference grid, latency readouts (`MM:SS.mmm · X.X ms`), and direct **`TELEMETRY ↗`** shortcut.

### 2.4. Viewport Navigation (Zoom and Pan)
1. **Mouse Wheel Focal Zoom:** Zooms in or out centring on the pointer position (from $1.0\times$ to $8.0\times$).
2. **Middle Mouse Button Pan:** Dragging with the middle button navigates the magnified viewport.
3. **Global Reset (`Ctrl + E`):** Pressing `Ctrl + E` anywhere in the interface resets zoom to $1.0\times$, centres the viewport, and restores the native video aspect ratio on active previewers without needing to hover over the player.
4. **Border and Shadow Fidelity (`ScaledBorderAndShadow`):** When zooming or resizing the player, libass inspects the active script header to scale borders (`\bord`), shadows (`\shad`), and blurs (`\blur`) faithfully, matching the configuration defined in Aegisub or `preview_base.ass`.

### 2.5. Docking with the `Telemetry` Panel
When opening the **`Telemetry`** diagnostic panel from the heatmap:
1. **Live Player Transfer:** The active player instance transfers to the diagnostic panel preserving current frame, zoom level, and playback state. Closing the panel docks the player back onto the canvas.
2. **Bidirectional Seeking:** Scrubbing charts or clicking critical events immediately seeks the video player to that frame.

### 2.6. Connected Output Tabs
Along the bottom edge of the `Previewer` title bar (and in the floating header when pinned), a thin segmented line uses the colour assigned to each connected `Output` (or token in `Output IDs`).
* Hovering over the bar expands it into browser-style tabs showing each `Output` label and an `ON` / `OFF` switch.
* Clicking a tab enables or disables that `Output` in this `Previewer` only (without changing the `Output` generator switch or triggering an automatic refresh).
* **`Alt + Click`** solos that `Output`; repeating `Alt + Click` restores the previous selection.
* Cables from muted outputs are dimmed and dashed for quick visual recognition.

### 2.7. Synergies and Best Practices
* **Immediate Effect Validation:** Wire the `Preview` output to verify timing and aesthetics prior to writing lines into Aegisub.
* **Bottleneck Detection:** Observe heatmap peaks to identify excessive blur (`\blur`) or complex clip masks (`\clip`).
* **Authoring vs Playback Fidelity:** Keep **`Typesetting (TS)`** active when matching frame-accurate signs and vector masks without anamorphic distortion, and switch to **`mpv`** to inspect how viewers will experience the subtitles in external players, verifying High-DPI edge crispness, anamorphic stretching, and layout adaptation on mismatched container aspects.

---

## 3. Node `System/Script Code` (Embedded Python & Lua Code Execution)

* **Canonical Category:** `System` (UI: *System / Script Code*)
* **Purpose:** Executes inline code snippets in Python 3.11 or Lua 5.1/LuaJIT within the graph flow, with bidirectional access to ASS context variables and tag utility functions.

![System/Script Code](img/script_code.png)

### 3.1. Header Mode Combos
1. **`[1.1] Language` (`language`):** Execution engine:
   * `Python`: Native Python 3.11 environment with access to standard modules (`math`, `random`, `re`).
   * `Lua`: Standard Lua scripting via Lupa/LuaJIT with compatibility for traditional Aegisub macro syntax.

### 3.2. Input and Output Ports
1. **`Loop In`:** Execution flow input.
2. **`In1`, `In2`, $\dots$, `InN`:** Dynamic data input sockets accessible inside the script via variables `in1`, `in2`, etc.
3. **`[2.1] Loop Out`:** Propagates flow to downstream nodes.
4. **`[2.2] Result`:** Emits the payload assigned to `result` (text, ASS tags, or vector paths).

### 3.3. Body Properties
1. **`script`:** Source code to execute (default: `result = 'Hello Pyxis ' + str(in1 if in1 else syl.text)`).
2. **`inputs_count`:** Number of dynamic input sockets (default: `2`).

### 3.4. In-Scope Variables and Functions

In both Python and Lua, scripts have access to the following entities:

| Variable / Object | Description | Primary Attributes |
| :--- | :--- | :--- |
| `syl` | Active context syllable | `x, y, center, middle, left, right, top, bottom, start_time, end_time, dur, text, text_stripped, i, n, prev, next, is_first, is_last, has_prev, has_next, ink` |
| `char` | Active context character | `x, y, center, middle, left, top, start_time, end_time, dur, text, i, n, prev, next, is_first, is_last, has_prev, has_next, ink` |
| `word` | Active context word | `x, y, center, start_time, end_time, dur, text, i, n, prev, next, is_first, is_last, has_prev, has_next, ink` |
| `line` / `l` | Complete dialogue line | `text, raw_text, style, layer, start_time, end_time, duration, margin_l, margin_r, margin_v, actor, effect, ink` |
| `prev` / `next` | Preceding and succeeding neighbor units | Access to metrics and text of adjacent units (`prev.text`, `prev.dur`, `prev.x`, `next.x`) |
| `is_first` / `is_last` | Boolean boundary flags | `True` if unit is first / last in sequence |
| `has_prev` / `has_next`| Boolean neighbor flags | `True` if adjacent neighbor exists |
| `ink` | True ink contour metrics | `ink.width`, `ink.height`, `ink.center`, `ink.middle`, `ink.left`, `ink.right`, `ink.top`, `ink.bottom` |
| `fx` | Kinematic override structure | `pos_x, pos_y, org_x, org_y, start_time, end_time, dur, align, i, n` |
| `in1`, `in2`, $\dots$ | Connected data inputs | Values received at ports `In1`, `In2`, etc. |
| `outputs` / `out` | Multiple outputs | Assignment by name (`outputs["Custom"] = val`) or index (`out2 = val`). |
| `result` | Primary output | Content emitted through the `Result` port. |

#### Injected Utility Functions:
* **ASS Tag Constructors:** `pos(x,y)`, `move(x1,y1,x2,y2[,t1,t2])`, `org(x,y)`, `fad(in,out)`, `fade(...)`, `clip(shp)`, `iclip(shp)`, `c1(col)`, `c2(col)`, `c3(col)`, `c4(col)`, `alpha(a)`, `trans(tags)`, `fscx(v)`, `fscy(v)`, `frz(v)`, `blur(v)`, `bord(v)`, `shad(v)`.
* **Interpolation and Mathematics:** `clamp(v,min,max)`, `lerp(a,b,t)`, `map_range(v,in_min,in_max,out_min,out_max)`, `ease_in(t)`, `ease_out(t)`, `ease_in_out(t)`, `cubic_in(t)`, `cubic_out(t)`, `elastic(t)`, `bounce(t)`, `back(t)`.
* **Periodic Waves:** `sine_wave(t,freq,amp,offset)`, `square_wave(...)`, `triangle_wave(...)`, `sawtooth_wave(...)`.
* **Time Formats:** `time_to_frame(ms,fps)`, `duration(obj)`, `parse_ass_time(str)`, `format_ass_time(ms)`, `strip_tags(txt)`.

---

## 4. Node `System/Benchmark Math` (Performance Diagnostics)

* **Canonical Category:** `System` (UI: *System / Benchmark Math*)
* **Purpose:** Measures computational performance by executing intensive mathematical algorithms (trigonometry, prime sieves, or matrix multiplication) and reporting elapsed time in milliseconds.

![System/Benchmark Math](img/benchmark_math.png)

### 4.1. Input Ports (*Inputs*)
1. **`Iterations`:** Number of iterations to execute (default: `10000`). If unwired, evaluates the internal property.

### 4.2. Controls and Body Properties
1. **`[2.1] Complexity` (`complexity`):** Test algorithm:
   * `Heavy Math (Trig + Sqrt)`: Loops of trigonometric functions ($\sin, \cos$) combined with square roots ($\sqrt{x}$).
   * `Prime Sieve`: Prime number checking and sieving algorithm.
   * `Matrix Mult`: In-memory $25 \times 25$ matrix multiplication.
2. **`[2.2] Iterations` (`iterations`):** Repetition count (default: `10000`).

### 4.3. Output Ports (*Outputs*)
1. **`[1.1] Out`:** String containing input data received or elapsed time summary formatted as `[Bench: X.XXms]`.
2. **`[1.2] Time ms`:** Total calculation time in milliseconds measured with high-resolution precision (`time.perf_counter()`).

### 4.4. Synergies and Best Practices
* **Efficiency Profiling:** Insert `Benchmark Math` into large graphs to benchmark host execution speed before and after optimisations using `Basics/Once`.
