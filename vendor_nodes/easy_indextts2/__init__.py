"""Vendored ComfyUI-Easy-IndexTTS2 node subset for xiaoneng-director.

Keeps the original upstream node ids (``easy downloadIndexTTSAndLoadModel``,
``easy indexTTSGenerateSimple``, ...) so ``xiaoneng_VoiceClone`` can call them
without any external custom_nodes package enabled.
"""
from .nodes import (
    DownloadAndLoadIndexTTSModel,
    indexTTS2Generate,
    indexTTSGenerateSimple,
    indexTTSEmotionAudio,
    indexTTSEmotionVector,
    indexTTSEmotionText,
    indexTTSEmotionMerge,
    indexTTSAudioMerge,
)

NODE_CLASS_MAPPINGS = {
    "easy downloadIndexTTSAndLoadModel": DownloadAndLoadIndexTTSModel,
    "easy indexTTSGenerate": indexTTS2Generate,
    "easy indexTTSGenerateSimple": indexTTSGenerateSimple,
    "easy indexTTSEmotionAudio": indexTTSEmotionAudio,
    "easy indexTTSEmotionVector": indexTTSEmotionVector,
    "easy indexTTSEmotionText": indexTTSEmotionText,
    "easy indexTTSEmotionMerge": indexTTSEmotionMerge,
    "easy indexTTSAudioMerge": indexTTSAudioMerge,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "easy downloadIndexTTSAndLoadModel": "IndexTTS Model Loader",
    "easy indexTTSGenerate": "IndexTTS Generate",
    "easy indexTTSGenerateSimple": "IndexTTS Generate Simple",
    "easy indexTTSEmotionAudio": "IndexTTS Emotion Audio",
    "easy indexTTSEmotionVector": "IndexTTS Emotion Vector",
    "easy indexTTSEmotionText": "IndexTTS Emotion Text",
    "easy indexTTSEmotionMerge": "IndexTTS Emotion Merge",
    "easy indexTTSAudioMerge": "IndexTTS Audio Merge",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
