"""Vendored minimal subset of ComfyUI-Frame-Interpolation (RIFE only)."""
from .vfi_models.rife import RIFE_VFI

NODE_CLASS_MAPPINGS = {"RIFE VFI": RIFE_VFI}
NODE_DISPLAY_NAME_MAPPINGS = {"RIFE VFI": "RIFE VFI"}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
