"""Self-contained vendored node subset required by xiaoneng-director.

All nodes previously supplied by 5 external custom_nodes packages are bundled
here so that xiaoneng-director can run with all other custom_nodes disabled.
Original upstream license files are kept alongside (LICENSE.*).
"""

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}


def _merge(mappings, display):
    NODE_CLASS_MAPPINGS.update(mappings)
    NODE_DISPLAY_NAME_MAPPINGS.update(display)


try:
    from . import spectrum_moss as _spectrum_moss
    _merge(_spectrum_moss.NODE_CLASS_MAPPINGS, _spectrum_moss.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor spectrum_moss unavailable: {exc}")

try:
    from . import krea2edit as _krea2edit
    _merge(_krea2edit.NODE_CLASS_MAPPINGS, _krea2edit.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor krea2edit unavailable: {exc}")

try:
    from . import qwen3_tts as _qwen3_tts
    _merge(_qwen3_tts.NODE_CLASS_MAPPINGS, _qwen3_tts.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor qwen3_tts unavailable: {exc}")

try:
    from . import frame_interpolation as _frame_interpolation
    _merge(_frame_interpolation.NODE_CLASS_MAPPINGS, _frame_interpolation.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor frame_interpolation unavailable: {exc}")

try:
    from . import xb_toolbox as _xb_toolbox
    _merge(_xb_toolbox.NODE_CLASS_MAPPINGS, _xb_toolbox.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor xb_toolbox unavailable: {exc}")

try:
    from . import easy_indextts2 as _easy_indextts2
    _merge(_easy_indextts2.NODE_CLASS_MAPPINGS, _easy_indextts2.NODE_DISPLAY_NAME_MAPPINGS)
except Exception as exc:
    print(f"[xiaoneng-director] vendor easy_indextts2 unavailable: {exc}")

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
