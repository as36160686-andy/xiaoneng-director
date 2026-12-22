"""Verify the ctypes _ProgressEvent layout against the Tela C header.

The struct is passed by pointer into a C callback, so a layout mismatch would
read garbage.  We rebuild the expected layout from the C header field order and
compare offsets/sizes computed by ctypes.
"""
import ctypes as ct

# --- expected layout, transcribed from native/include/tela/engine.h ---------
# (name, ctype)
EXPECTED = [
    ("stage", ct.c_int),
    ("step", ct.c_int),
    ("steps", ct.c_int),
    ("block", ct.c_int),
    ("blocks", ct.c_int),
    ("frames", ct.c_int),
    ("width", ct.c_int),
    ("height", ct.c_int),
    ("video_t", ct.c_int),
    ("video_h", ct.c_int),
    ("video_w", ct.c_int),
    ("packed_rows", ct.c_int),
    ("resident_blocks", ct.c_int),
    ("total_blocks", ct.c_int),
    ("is_spark", ct.c_int),
    ("spark_topk", ct.c_float),
    ("cc", ct.c_int),
    ("gpu_name", ct.c_char_p),
    ("quant", ct.c_char_p),
    ("vram_budget", ct.c_size_t),
    ("stream_bytes", ct.c_size_t),
    ("stage_ms", ct.c_double),
    ("encode_ms", ct.c_double),
    ("dit_ms", ct.c_double),
    ("decode_ms", ct.c_double),
    ("denoised", ct.POINTER(ct.c_float)),
    ("is_device", ct.c_int),
    ("cuda_stream", ct.c_void_p),
    ("label", ct.c_char_p),
    ("decoded_rgb", ct.c_void_p),
    ("decoded_w", ct.c_int),
    ("decoded_h", ct.c_int),
    ("latent_channels", ct.c_int),
    ("step_tflops", ct.c_double),
]


class Expected(ct.Structure):
    _fields_ = EXPECTED


def describe(struct_cls):
    out = {}
    for name, _ in struct_cls._fields_:
        field = getattr(struct_cls, name)
        out[name] = (field.offset, field.size)
    return out


expected = describe(Expected)

# import the plugin's struct without triggering the whole package import
import importlib.util
import re
from pathlib import Path

PLUGIN = Path(r"D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\custom_nodes\xiaoneng-director")
src = (PLUGIN / "tela_handoff.py").read_text(encoding="utf-8")

match = re.search(
    r"class _ProgressEvent\(ct\.Structure\):.*?_fields_ = \[(.*?)\n    \]",
    src,
    re.S,
)
assert match, "could not locate _ProgressEvent._fields_ in tela_handoff.py"
body = match.group(1)

# Re-execute just the class definition in an isolated namespace.
ns = {"ct": ct, "_Floats": ct.POINTER(ct.c_float)}
exec(
    "class _ProgressEvent(ct.Structure):\n"
    "    _fields_ = [" + body + "\n    ]\n",
    ns,
)
Actual = ns["_ProgressEvent"]
actual = describe(Actual)

print(f"expected sizeof = {ct.sizeof(Expected)}")
print(f"actual   sizeof = {ct.sizeof(Actual)}")
print(f"actual   align  = {ct.alignment(Actual)}")

problems = []
if list(actual.keys()) != [n for n, _ in EXPECTED]:
    problems.append(f"field order differs:\n  expected {[n for n, _ in EXPECTED]}\n  actual   {list(actual.keys())}")
else:
    for name, _ in EXPECTED:
        if expected[name] != actual[name]:
            problems.append(f"{name}: expected offset/size {expected[name]}, got {actual[name]}")

if problems:
    print("\nMISMATCH:")
    for p in problems:
        print("  -", p)
    raise SystemExit(1)
print("\nOK: _ProgressEvent layout matches the Tela C header exactly.")
