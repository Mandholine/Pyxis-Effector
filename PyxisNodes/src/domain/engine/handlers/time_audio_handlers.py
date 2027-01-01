# -*- coding: utf-8 -*-
"""Data node evaluation handlers for canonical Time/* and Audio/* nodes."""

from __future__ import annotations

from domain.engine.context import _eval_num_expr, _get_prop_value
from domain.engine.registry import NodeHandlerRegistry, collect_node_kwargs


def eval_retime(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Time/Retime`` phase remapping and ``\\t`` output."""
    try:
        from domain.property_schema import resolve_port_or_prop

        kwargs = collect_node_kwargs(self, node, props, context, include_index_keys=True)
        for k, v in props.items():
            if k not in kwargs:
                kwargs[k] = v

        # Resolve inline Type B tags strictly via SSOT when port 0 is not wired.
        if not self.is_port_connected(node, 0) and "tags" in props:
            kwargs["tags"] = resolve_port_or_prop(self, node, 0, "tags", context, default="", force_mode="B")

        kwargs["output_slot_index"] = output_slot_index
        from domain.nodes.time_nodes import eval_retime_node

        return eval_retime_node(context, **kwargs)
    except Exception as e:
        import traceback

        print(f"[Pyxis Engine Error] Retime node evaluation failed: {e}")
        traceback.print_exc()
        return ""


def eval_synced(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Time/Synced`` inter-line progressive lead-in/lead-out extension."""
    try:
        def _get_synced_input(prop_key, default_val, port_idx):
            if self.is_port_connected(node, port_idx):
                return self.get_input_value(node, port_idx, context)
            val = _get_prop_value(props, prop_key, "")
            if val != "":
                return str(val)
            return str(default_val)

        p_const = _eval_num_expr(_get_synced_input("progression_const", "0", 0), context, 0.0)
        fade_dur = _eval_num_expr(_get_synced_input("fade_dur", "300", 1), context, 300.0)
        max_add = _eval_num_expr(_get_synced_input("max_added_time", "2000", 2), context, 2000.0)
        delay = _eval_num_expr(_get_synced_input("delay_ms", "250", 3), context, 250.0)
        max_gap = _eval_num_expr(_get_synced_input("max_gap_threshold", "3000", 4), context, 3000.0)
        mode = str(_get_prop_value(props, "mode", "order")).strip().lower()

        from domain.nodes.time_nodes import time_synchronized_extra_node

        res_val = time_synchronized_extra_node(
            context,
            progression_const=p_const,
            fade_dur=fade_dur,
            max_added_time=max_add,
            delay_ms=delay,
            max_gap_threshold=max_gap,
            mode=mode,
            output_slot_index=output_slot_index,
        )
        return str(round(float(res_val), 2))
    except Exception as e:
        return f"[Err Synced: {e}]"


def eval_audio_modulator(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Audio/Modulator`` acoustic envelope tag modulation."""
    try:
        def get_val(port_name_or_keys, default_val=""):
            return self._get_node_input_or_prop(node, props, port_name_or_keys, context, default_val)

        audio_path_raw = get_val(["Audio Path", "audio_path"], "")
        tag_raw = get_val(["Tag", "tag_name"], "fscy")
        min_raw = get_val(["Min Val", "min_val"], "100")
        max_raw = get_val(["Max Val", "max_val"], "160")
        gain_raw = get_val(["Gain", "gain"], "1.0")
        step_raw = get_val(["Step ms", "step_ms"], "41.7")
        smooth_raw = get_val(["Smoothing", "smoothing"], "0.2")
        min_hz_raw = get_val(["Min Hz", "min_hz"], "20")
        max_hz_raw = get_val(["Max Hz", "max_hz"], "250")
        start_time_raw = get_val(["Start Time", "start_time"], "")
        end_time_raw = get_val(["End Time", "end_time"], "")
        mode_raw = str(_get_prop_value(props, "mode", "rms")).strip().lower()

        from domain.nodes.audio_nodes import audio_modulator_master

        res = audio_modulator_master(
            context=context,
            audio_path=audio_path_raw,
            tag_name=tag_raw,
            min_val=min_raw,
            max_val=max_raw,
            gain=gain_raw,
            step_ms=step_raw,
            smoothing=smooth_raw,
            mode=mode_raw,
            min_hz=min_hz_raw,
            max_hz=max_hz_raw,
            start_time=start_time_raw,
            end_time=end_time_raw,
            output_slot_index=output_slot_index,
        )
        if output_slot_index == 2 and isinstance(res, list):
            return res
        return str(res)
    except Exception as e:
        return f"[Err Modulator: {e}]"


def eval_audio_waveform(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Audio/Waveform`` vector waveform and FFT bar generation."""
    try:
        def get_val(port_name_or_keys, default_val=""):
            return self._get_node_input_or_prop(node, props, port_name_or_keys, context, default_val)

        audio_path_raw = get_val(["Audio Path", "audio_path"], "")
        width_raw = get_val(["Width", "width"], "400")
        height_raw = get_val(["Height", "height"], "60")
        samples_raw = get_val(["Samples", "samples"], "32")
        gain_raw = get_val(["Gain", "gain"], "1.0")
        thickness_raw = get_val(["Thickness", "thickness"], "2")
        scale_raw = get_val(["Scale", "scale"], "1.0")
        min_hz_raw = get_val(["Min Hz", "min_hz"], "20")
        max_hz_raw = get_val(["Max Hz", "max_hz"], "16000")
        smoothing_raw = get_val(["Smoothing", "smoothing"], "0.2")
        start_time_raw = get_val(["Start Time", "start_time"], "")
        end_time_raw = get_val(["End Time", "end_time"], "")
        anchor_raw = get_val(["Anchor", "anchor"], "center")
        mode_raw = str(_get_prop_value(props, "mode", "oscilloscope")).strip().lower()

        from domain.nodes.audio_nodes import audio_waveform_master

        res = audio_waveform_master(
            context=context,
            audio_path=audio_path_raw,
            mode=mode_raw,
            width=width_raw,
            height=height_raw,
            samples=samples_raw,
            gain=gain_raw,
            thickness=thickness_raw,
            min_hz=min_hz_raw,
            max_hz=max_hz_raw,
            scale=scale_raw,
            smoothing=smoothing_raw,
            start_time=start_time_raw,
            end_time=end_time_raw,
            anchor=anchor_raw,
            output_slot_index=output_slot_index,
        )
        if output_slot_index in (2, 3, 4) and isinstance(res, list):
            return res
        return str(res)
    except Exception as e:
        return f"[Err Waveform: {e}]"


def register_handlers(registry: NodeHandlerRegistry) -> None:
    """Register canonical ``Time/*`` and ``Audio/*`` evaluation handlers."""
    registry.register("Time/Retime", eval_retime)
    registry.register("Time/Synced", eval_synced)
    registry.register("Audio/Modulator", eval_audio_modulator)
    registry.register("Audio/Waveform", eval_audio_waveform)
