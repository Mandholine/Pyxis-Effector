# -*- coding: utf-8 -*-
"""Image selection, tracing, pixel sampling, and animation preview services."""

import os
import traceback
import webview


class ImageServiceMixin:
    """Image selection, tracing, pixel sampling, and animation preview services."""

    _SAMPLE_PIXELS_CACHE = {}
    _ANIMATION_PREVIEW_CACHE = {}

    def select_image_dialog(self):
        """Displays a native file dialogue to pick a raster image file for nodes.

        Returns:
            str: Absolute path to the selected image file, or empty string if cancelled.
        """
        try:
            if not webview.windows:
                return ""
            window = webview.windows[0]
            open_flag = getattr(webview, 'FileDialog', None).OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
            result = window.create_file_dialog(
                open_flag,
                file_types=("Images (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)", "All Files (*.*)"),
                allow_multiple=False,
            )
            if not result:
                return ""
            file_path = result if isinstance(result, str) else result[0]
            if not file_path or not os.path.exists(file_path):
                return ""
            return os.path.abspath(file_path)
        except Exception as e:
            print("Pyxis: error opening image selection dialog", e)
            return ""

    def get_image_file_data_url(self, file_path):
        """Reads an image file from disk and encodes it into a base64 Data URL.

        Determines the MIME type using `mimetypes` (with fallback to PNG/JPEG/WebP)
        and constructs an inline `data:<mime>;base64,...` URI suitable for webview
        display.

        Args:
            file_path (str): Absolute or relative filesystem path to the image.

        Returns:
            str: Base64 data URL string, or empty string on missing file or error.
        """
        try:
            if not file_path or not os.path.exists(file_path):
                return ""
            import base64, mimetypes
            mime, _ = mimetypes.guess_type(file_path)
            if not mime:
                ext = os.path.splitext(file_path)[1].lower()
                mime = 'image/png' if ext == '.png' else ('image/jpeg' if ext in ['.jpg', '.jpeg'] else 'image/webp')
            with open(file_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")
            return f"data:{mime};base64,{encoded}"
        except Exception as e:
            print(f"[Pyxis Error getting image data URL] {e}", flush=True)
            return ""

    def trace_image_api(self, node_props):
        """Executes Potrace vectorisation on a raster image via `img_tracer_engine`.

        Extracts tracing parameters (threshold, tolerance, bin_mode, alphamax, turnpolicy,
        and frame index for animated formats) from `node_props` and delegates to
        `img_tracer_engine.trace_image`.

        Args:
            node_props (dict): Property dictionary configured on the `Image/Trace` node.

        Returns:
            dict[str, Any]: Tracing result containing ASS drawing shape command `shape`,
                `width`, `height`, `points`, or error details.
        """
        try:
            from img_tracer_engine import trace_image
            if not isinstance(node_props, dict):
                node_props = {}
            image_path = str(node_props.get("image_path", "")).strip()
            if not image_path or not os.path.exists(image_path):
                return {"shape": "", "width": 0, "height": 0, "points": 0}

            from utils import to_pyxis_num
            mode = str(node_props.get("mode", "Potrace")).strip()
            threshold_raw = node_props.get("threshold", "128")
            threshold = int(float(to_pyxis_num(threshold_raw, default=128)))
            tolerance_raw = node_props.get("tolerance", "1.0")
            tolerance = float(to_pyxis_num(tolerance_raw, default=1.0))
            out_scale_raw = node_props.get("out_scale", "1.0")
            out_scale = float(to_pyxis_num(out_scale_raw, default=1.0))
            out_w_raw = node_props.get("out_w", "0.0")
            out_w = float(to_pyxis_num(out_w_raw, default=0.0))
            out_h_raw = node_props.get("out_h", "0.0")
            out_h = float(to_pyxis_num(out_h_raw, default=0.0))
            anchor = str(node_props.get("anchor", "Center")).strip()
            offset_x_raw = node_props.get("offset_x", "0.0")
            offset_x = float(to_pyxis_num(offset_x_raw, default=0.0))
            offset_y_raw = node_props.get("offset_y", "0.0")
            offset_y = float(to_pyxis_num(offset_y_raw, default=0.0))
            img_scale_raw = node_props.get("img_scale", "1.0")
            img_scale = float(to_pyxis_num(img_scale_raw, default=1.0))
            invert_str = str(node_props.get("invert", "Normal")).strip()
            invert = invert_str.lower() == "inverted"
            bin_mode = str(node_props.get("bin_mode", "Luminance")).strip()
            alphamax_raw = node_props.get("alphamax", "1.0")
            alphamax = float(to_pyxis_num(alphamax_raw, default=1.0))
            opttoler_raw = node_props.get("opttoler", "0.2")
            opttoler = float(to_pyxis_num(opttoler_raw, default=0.2))
            turnpolicy = str(node_props.get("turnpolicy", "minority")).strip()

            frame_idx_raw = node_props.get("preview_frame", node_props.get("frame_idx", "1"))
            if str(frame_idx_raw).strip() == "j":
                preview_f = node_props.get("preview_frame", 1)
                try: frame_index = int(preview_f)
                except Exception: frame_index = 1
            else:
                try: frame_index = int(float(frame_idx_raw))
                except Exception: frame_index = 1

            invert_img_str = str(node_props.get("invert_img", "Normal")).strip()
            use_inverted_img = invert_img_str.lower() == "inverted"

            traced = trace_image(
                image_path=image_path,
                mode=mode,
                threshold=threshold,
                invert=invert,
                tolerance=tolerance,
                out_scale=1.0,
                out_w=0.0,
                out_h=0.0,
                anchor="Center",
                offset_x=0.0,
                offset_y=0.0,
                img_scale=1.0,
                bin_mode=bin_mode,
                alphamax=alphamax,
                opttoler=opttoler,
                turnpolicy=turnpolicy,
                frame_index=frame_index,
                invert_img=use_inverted_img
            )
            return traced
        except Exception as e:
            print(f"[Pyxis Error trace_image_api] {e}", flush=True)
            return {"shape": "", "error": str(e)}

    def sample_pixels_api(self, node_props):
        """Samples pixel coordinates and RGBA colour data from a raster image or GIF.

        Performs alpha-threshold filtering, adaptive grid subsampling (capping maximum
        points to 8,000 to maintain smooth webview performance), and caches sampled
        results in `self._SAMPLE_PIXELS_CACHE` (up to 500 entries).

        Args:
            node_props (dict): Property dictionary configured on the `Image/SamplePixels` node.

        Returns:
            dict[str, Any]: Sampled pixel points list `[x, y, r, g, b, a]`, total pixel
                count, dimensions, frame indices, and sampling step sizes.
        """
        try:
            if not isinstance(node_props, dict):
                node_props = {}
            image_path = str(node_props.get("image_path", "")).strip()
            if not image_path or not os.path.exists(image_path):
                return {"pixels_points": [], "total_pixels": 0, "total_frames": 1, "frame_index": 1}

            frame_raw = node_props.get("preview_frame", node_props.get("frame", node_props.get("frame_idx", "1")))
            if str(frame_raw).strip() == "j":
                preview_f = node_props.get("preview_frame", 1)
                try: frame_index = int(preview_f)
                except Exception: frame_index = 1
            else:
                try: frame_index = int(float(frame_raw))
                except Exception: frame_index = 1
            if frame_index < 1: frame_index = 1

            step_raw = node_props.get("step", "2")
            try: step = max(1, int(float(step_raw)))
            except Exception: step = 2

            alpha_th_raw = node_props.get("alpha_threshold", "128")
            try: alpha_th = int(float(alpha_th_raw))
            except Exception: alpha_th = 128

            scale_raw = node_props.get("scale", "1.0")
            try: scale = float(scale_raw)
            except Exception: scale = 1.0

            anchor = str(node_props.get("anchor", "Center")).strip()

            from img_tracer_engine import _is_animated_gif, _get_or_extract_gif_frames
            total_frames = 1
            target_frame_idx = 1
            target_image_path = image_path

            if _is_animated_gif(image_path):
                all_frames, total_frames = _get_or_extract_gif_frames(image_path)
                if total_frames > 0:
                    target_frame_idx = (frame_index - 1) % total_frames + 1
                    target_image_path = all_frames[target_frame_idx - 1]

            cache_key = (target_image_path, step, alpha_th, total_frames, target_frame_idx)
            if cache_key in self._SAMPLE_PIXELS_CACHE:
                return self._SAMPLE_PIXELS_CACHE[cache_key]

            from PIL import Image
            import numpy as np
            import math
            img = Image.open(target_image_path).convert("RGBA")
            arr = np.array(img)
            h, w, c = arr.shape

            y_indices, x_indices = np.where(arr[:, :, 3] >= alpha_th)
            total_matching_px = len(x_indices)

            preview_step = max(1, step)
            grid_h = h // preview_step
            grid_w = w // preview_step
            if grid_h * grid_w > 8000:
                sub_factor = int(math.ceil(math.sqrt((grid_h * grid_w) / 8000.0)))
                preview_step = preview_step * sub_factor

            pixels_points = []
            for gy in range(0, h, preview_step):
                for gx in range(0, w, preview_step):
                    a_val = int(arr[gy, gx, 3])
                    if a_val >= alpha_th:
                        r_val = int(arr[gy, gx, 0])
                        g_val = int(arr[gy, gx, 1])
                        b_val = int(arr[gy, gx, 2])
                        pixels_points.append([float(gx), float(gy), r_val, g_val, b_val, a_val])

            res = {
                "pixels_points": pixels_points,
                "total_pixels": total_matching_px,
                "total_frames": total_frames,
                "frame_index": target_frame_idx,
                "preview_image_path": target_image_path,
                "img_width": w,
                "img_height": h,
                "step": step,
                "preview_step": preview_step
            }
            if len(self._SAMPLE_PIXELS_CACHE) > 500:
                self._SAMPLE_PIXELS_CACHE.clear()
            self._SAMPLE_PIXELS_CACHE[cache_key] = res
            return res
        except Exception as e:
            print(f"[sample_pixels_api Error] {e}", flush=True)
            return {"pixels_points": [], "total_pixels": 0, "total_frames": 1, "frame_index": 1, "error": str(e)}

    def preview_animation_api(self, node_props):
        """Resolves vector shape frames for the interactive `Functions/Animation` canvas previewer.

        Supports inline preset shapes, ASSdraw `m ...` paths, delimited lists, typographic
        glyphs vectorised via `FontVectorEngine`, and upstream `Shape/IMG to Shape` nodes
        (including animated GIFs). Results are cached in `self._ANIMATION_PREVIEW_CACHE`.

        Args:
            node_props (dict): Property dictionary from the `Functions/Animation` node,
                optionally including `upstream_img_to_shape` when port 0 is connected to `IMG to Shape`.

        Returns:
            dict[str, Any]: Dictionary containing `frames` (list of ASSdraw strings) and `total_frames`.
        """
        try:
            if not isinstance(node_props, dict):
                node_props = {}

            upstream_img = node_props.get("upstream_img_to_shape")
            if isinstance(upstream_img, dict) and str(upstream_img.get("image_path", "")).strip():
                img_path = str(upstream_img.get("image_path", "")).strip()
                if os.path.exists(img_path):
                    from img_tracer_engine import trace_image, _is_animated_gif, _get_or_extract_gif_frames
                    from utils import to_pyxis_num
                    mode = str(upstream_img.get("mode", "potrace")).strip()
                    threshold_raw = upstream_img.get("threshold", "128")
                    threshold = int(float(to_pyxis_num(threshold_raw, default=128)))
                    tolerance_raw = upstream_img.get("tolerance", "1.0")
                    tolerance = float(to_pyxis_num(tolerance_raw, default=1.0))
                    invert_str = str(upstream_img.get("invert", "normal")).strip()
                    invert = invert_str.lower() == "inverted"
                    bin_mode = str(upstream_img.get("bin_mode", "luminance")).strip()
                    alphamax_raw = upstream_img.get("alphamax", "1.0")
                    alphamax = float(to_pyxis_num(alphamax_raw, default=1.0))
                    opttoler_raw = upstream_img.get("opttoler", "0.2")
                    opttoler = float(to_pyxis_num(opttoler_raw, default=0.2))
                    turnpolicy = str(upstream_img.get("turnpolicy", "minority")).strip()
                    invert_img_str = str(upstream_img.get("invert_img", "normal")).strip()
                    use_inverted_img = invert_img_str.lower() == "inverted"

                    try:
                        img_mtime = os.path.getmtime(img_path)
                    except Exception:
                        img_mtime = 0

                    cache_key = (
                        "img_to_shape", img_path, img_mtime, mode, threshold, invert,
                        tolerance, bin_mode, alphamax, opttoler, turnpolicy, use_inverted_img
                    )
                    if cache_key in self._ANIMATION_PREVIEW_CACHE:
                        return self._ANIMATION_PREVIEW_CACHE[cache_key]

                    total_f = 1
                    if _is_animated_gif(img_path):
                        _, g_count = _get_or_extract_gif_frames(img_path)
                        total_f = max(1, int(g_count or 1))

                    traced_frames = []
                    upstream_anchor = str(upstream_img.get("anchor", "topleft")).strip()
                    for f_idx in range(1, total_f + 1):
                        tr = trace_image(
                            image_path=img_path,
                            mode=mode,
                            threshold=threshold,
                            invert=invert,
                            tolerance=tolerance,
                            out_scale=1.0,
                            out_w=0.0,
                            out_h=0.0,
                            anchor=upstream_anchor,
                            offset_x=0.0,
                            offset_y=0.0,
                            img_scale=1.0,
                            bin_mode=bin_mode,
                            alphamax=alphamax,
                            opttoler=opttoler,
                            turnpolicy=turnpolicy,
                            frame_index=f_idx,
                            invert_img=use_inverted_img
                        )
                        shp = str(tr.get("shape", "")).strip() if isinstance(tr, dict) else ""
                        if shp:
                            traced_frames.append(shp)

                    if traced_frames:
                        res_img = {"frames": traced_frames, "total_frames": len(traced_frames)}
                        if len(self._ANIMATION_PREVIEW_CACHE) > 500:
                            self._ANIMATION_PREVIEW_CACHE.clear()
                        self._ANIMATION_PREVIEW_CACHE[cache_key] = res_img
                        return res_img

            frames_raw = node_props.get("frames", "")
            font_name = "Arial"
            font_size = 65
            bold = False
            italic = False

            base_info = getattr(self, "_cached_preview_base_info", None)
            if isinstance(base_info, dict):
                font_name = str(base_info.get("primary_font_name") or "Arial")
                try:
                    font_size = int(base_info.get("primary_font_size") or 65)
                except Exception:
                    font_size = 65

            anchor_prop = str(node_props.get("anchor", "relative")).strip().lower()
            cache_key = ("frames", str(frames_raw), font_name, font_size, bold, italic, anchor_prop)
            if cache_key in self._ANIMATION_PREVIEW_CACHE:
                return self._ANIMATION_PREVIEW_CACHE[cache_key]

            from nodes.tag_nodes import resolve_animation_frames_list, normalize_animation_frames
            ctx = {
                "style": {
                    "fontname": font_name,
                    "fontsize": font_size,
                    "bold": bold,
                    "italic": italic
                }
            }
            if isinstance(base_info, dict) and base_info.get("dialogues"):
                diags = base_info["dialogues"]
                if diags and isinstance(diags[0], dict):
                    first_d = diags[0]
                    ctx["line"] = first_d
                    ctx["active_line"] = first_d
                    first_syls = first_d.get("syls") or first_d.get("words")
                    if first_syls and isinstance(first_syls[0], dict):
                        ctx["syl"] = first_syls[0]
                        ctx["active_unit"] = first_syls[0]
            resolved = resolve_animation_frames_list(frames_raw, ctx)
            if anchor_prop in ("center", "origin"):
                resolved = normalize_animation_frames(resolved, anchor=anchor_prop)
            res = {
                "frames": resolved,
                "total_frames": len(resolved)
            }
            if len(self._ANIMATION_PREVIEW_CACHE) > 500:
                self._ANIMATION_PREVIEW_CACHE.clear()
            self._ANIMATION_PREVIEW_CACHE[cache_key] = res
            return res
        except Exception as e:
            print(f"[preview_animation_api Error] {e}", flush=True)
            return {"frames": [], "total_frames": 0, "error": str(e)}

