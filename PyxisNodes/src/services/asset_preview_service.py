"""Image encoding, Potrace tracing, pixel sampling, and animation preview service."""

import base64
import math
import mimetypes
import os
from typing import Any, Callable, Dict, Optional


class AssetPreviewService:
    """Service providing asset data URLs, image vectorization, pixel sampling, and shape animation previews."""

    _SAMPLE_PIXELS_CACHE: Dict[Any, Dict[str, Any]] = {}
    _ANIMATION_PREVIEW_CACHE: Dict[Any, Dict[str, Any]] = {}

    def __init__(
        self,
        preview_base_info_provider: Optional[Callable[[], Optional[Dict[str, Any]]]] = None,
    ) -> None:
        """Initialize the asset preview service with an optional preview-base metadata hook."""
        self._preview_base_info_provider = preview_base_info_provider

    def get_image_file_data_url(self, file_path: str) -> str:
        """Read an image file from disk and encode it as a base64 Data URL."""
        try:
            if not file_path or not os.path.exists(file_path):
                return ""
            mime, _ = mimetypes.guess_type(file_path)
            if not mime:
                ext = os.path.splitext(file_path)[1].lower()
                mime = (
                    "image/png"
                    if ext == ".png"
                    else ("image/jpeg" if ext in (".jpg", ".jpeg") else "image/webp")
                )
            with open(file_path, "rb") as handle:
                encoded = base64.b64encode(handle.read()).decode("utf-8")
            return f"data:{mime};base64,{encoded}"
        except Exception as exc:
            print(f"[Pyxis Error getting image data URL] {exc}", flush=True)
            return ""

    def trace_image_api(self, node_props: Any) -> Dict[str, Any]:
        """Execute Potrace vectorization on a raster image via img_tracer_engine."""
        try:
            from infrastructure.img_tracer_engine import trace_image
            from domain.utils import to_pyxis_num

            if not isinstance(node_props, dict):
                node_props = {}
            image_path = str(node_props.get("image_path", "")).strip()
            if not image_path or not os.path.exists(image_path):
                return {"shape": "", "width": 0, "height": 0, "points": 0}

            mode = str(node_props.get("mode", "Potrace")).strip()
            threshold = int(float(to_pyxis_num(node_props.get("threshold", "128"), default=128)))
            tolerance = float(to_pyxis_num(node_props.get("tolerance", "1.0"), default=1.0))
            invert_str = str(node_props.get("invert", "Normal")).strip()
            invert = invert_str.lower() == "inverted"
            bin_mode = str(node_props.get("bin_mode", "Luminance")).strip()
            alphamax = float(to_pyxis_num(node_props.get("alphamax", "1.0"), default=1.0))
            opttoler = float(to_pyxis_num(node_props.get("opttoler", "0.2"), default=0.2))
            turnpolicy = str(node_props.get("turnpolicy", "minority")).strip()

            frame_idx_raw = node_props.get("preview_frame", node_props.get("frame_idx", "1"))
            if str(frame_idx_raw).strip() == "j":
                preview_f = node_props.get("preview_frame", 1)
                try:
                    frame_index = int(preview_f)
                except Exception:
                    frame_index = 1
            else:
                try:
                    frame_index = int(float(frame_idx_raw))
                except Exception:
                    frame_index = 1

            invert_img_str = str(node_props.get("invert_img", "Normal")).strip()
            use_inverted_img = invert_img_str.lower() == "inverted"

            return trace_image(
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
                invert_img=use_inverted_img,
            )
        except Exception as exc:
            print(f"[Pyxis Error trace_image_api] {exc}", flush=True)
            return {"shape": "", "error": str(exc)}

    def sample_pixels_api(self, node_props: Any) -> Dict[str, Any]:
        """Sample pixel coordinates and RGBA values from a raster image or animated GIF."""
        try:
            if not isinstance(node_props, dict):
                node_props = {}
            image_path = str(node_props.get("image_path", "")).strip()
            if not image_path or not os.path.exists(image_path):
                return {"pixels_points": [], "total_pixels": 0, "total_frames": 1, "frame_index": 1}

            frame_raw = node_props.get(
                "preview_frame",
                node_props.get("frame", node_props.get("frame_idx", "1")),
            )
            if str(frame_raw).strip() == "j":
                preview_f = node_props.get("preview_frame", 1)
                try:
                    frame_index = int(preview_f)
                except Exception:
                    frame_index = 1
            else:
                try:
                    frame_index = int(float(frame_raw))
                except Exception:
                    frame_index = 1
            if frame_index < 1:
                frame_index = 1

            try:
                step = max(1, int(float(node_props.get("step", "2"))))
            except Exception:
                step = 2

            try:
                alpha_th = int(float(node_props.get("alpha_threshold", "128")))
            except Exception:
                alpha_th = 128

            from infrastructure.img_tracer_engine import _get_or_extract_gif_frames, _is_animated_gif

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

            import numpy as np
            from PIL import Image

            img = Image.open(target_image_path).convert("RGBA")
            arr = np.array(img)
            h, w, _ = arr.shape

            _, x_indices = np.where(arr[:, :, 3] >= alpha_th)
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
                        pixels_points.append(
                            [
                                float(gx),
                                float(gy),
                                int(arr[gy, gx, 0]),
                                int(arr[gy, gx, 1]),
                                int(arr[gy, gx, 2]),
                                a_val,
                            ]
                        )

            res = {
                "pixels_points": pixels_points,
                "total_pixels": total_matching_px,
                "total_frames": total_frames,
                "frame_index": target_frame_idx,
                "preview_image_path": target_image_path,
                "img_width": w,
                "img_height": h,
                "step": step,
                "preview_step": preview_step,
            }
            if len(self._SAMPLE_PIXELS_CACHE) > 500:
                self._SAMPLE_PIXELS_CACHE.clear()
            self._SAMPLE_PIXELS_CACHE[cache_key] = res
            return res
        except Exception as exc:
            print(f"[sample_pixels_api Error] {exc}", flush=True)
            return {
                "pixels_points": [],
                "total_pixels": 0,
                "total_frames": 1,
                "frame_index": 1,
                "error": str(exc),
            }

    def preview_animation_api(
        self,
        node_props: Any,
        base_info: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Resolve vector shape frames for the Functions/Animation canvas previewer."""
        try:
            if not isinstance(node_props, dict):
                node_props = {}

            upstream_img = node_props.get("upstream_img_to_shape")
            if isinstance(upstream_img, dict) and str(upstream_img.get("image_path", "")).strip():
                img_path = str(upstream_img.get("image_path", "")).strip()
                if os.path.exists(img_path):
                    from infrastructure.img_tracer_engine import _get_or_extract_gif_frames, _is_animated_gif, trace_image
                    from domain.utils import to_pyxis_num

                    mode = str(upstream_img.get("mode", "potrace")).strip()
                    threshold = int(float(to_pyxis_num(upstream_img.get("threshold", "128"), default=128)))
                    tolerance = float(to_pyxis_num(upstream_img.get("tolerance", "1.0"), default=1.0))
                    invert = str(upstream_img.get("invert", "normal")).strip().lower() == "inverted"
                    bin_mode = str(upstream_img.get("bin_mode", "luminance")).strip()
                    alphamax = float(to_pyxis_num(upstream_img.get("alphamax", "1.0"), default=1.0))
                    opttoler = float(to_pyxis_num(upstream_img.get("opttoler", "0.2"), default=0.2))
                    turnpolicy = str(upstream_img.get("turnpolicy", "minority")).strip()
                    use_inverted_img = (
                        str(upstream_img.get("invert_img", "normal")).strip().lower() == "inverted"
                    )

                    try:
                        img_mtime = os.path.getmtime(img_path)
                    except Exception:
                        img_mtime = 0

                    cache_key = (
                        "img_to_shape",
                        img_path,
                        img_mtime,
                        mode,
                        threshold,
                        invert,
                        tolerance,
                        bin_mode,
                        alphamax,
                        opttoler,
                        turnpolicy,
                        use_inverted_img,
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
                            invert_img=use_inverted_img,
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

            if base_info is None and self._preview_base_info_provider is not None:
                base_info = self._preview_base_info_provider()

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

            from domain.nodes.tag_nodes import normalize_animation_frames, resolve_animation_frames_list

            ctx: Dict[str, Any] = {
                "style": {
                    "fontname": font_name,
                    "fontsize": font_size,
                    "bold": bold,
                    "italic": italic,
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
                "total_frames": len(resolved),
            }
            if len(self._ANIMATION_PREVIEW_CACHE) > 500:
                self._ANIMATION_PREVIEW_CACHE.clear()
            self._ANIMATION_PREVIEW_CACHE[cache_key] = res
            return res
        except Exception as exc:
            print(f"[preview_animation_api Error] {exc}", flush=True)
            return {"frames": [], "total_frames": 0, "error": str(exc)}
