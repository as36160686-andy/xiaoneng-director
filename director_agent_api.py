"""小能导演台 · 自由 Agent 对话 API（v0.44.14 重构）。

职责：
1. 「Agent」模块的对话后端：
   - 前端把对话历史与「设置 · Agent API」（OpenAI 兼容接口地址/密钥/模型）
     一起 POST 到 /xiaoneng-director/agent/chat；
   - 默认是自由 Agent：任何话题直接对话，不强制短剧工作流；
   - 技能按需加载：扫描 ~/.dsh/skills 目录生成技能目录注入系统提示词，
     用户点名调用某技能时才进入该技能工作流（xiaoneng-duanju 含前置锁提问＋机检）；
   - 写看板协议：仅当用户显式调用 xiaoneng-duanju「生成看板」且回复含完整 data.py
     并带 BOARD: YES 标记时，才把 data.py 写入 agent_projects/<剧名>/_构建/、
     跑 build_board.py 发布到故事看板，并自动跑 validate.py 机检把结果附回回复。
2. 多轮对话：前端每次带全量历史，LLM 可在后续轮次修改 data.py 重新出看板。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from aiohttp import ClientSession, ClientTimeout, web
from server import PromptServer

log = logging.getLogger("xiaoneng_director.agent_api")

HOME = Path.home()
SKILL_DIR = Path(os.environ.get("XIAONENG_DUANJU_SKILL") or str(HOME / ".dsh" / "skills" / "xiaoneng-duanju"))
AGENT_ROOT = HOME / ".xiaoneng-director" / "agent_projects"
STORYBOARDS_DIR = Path(os.environ.get("XIAONENG_DIRECTOR_STORYBOARDS")
                      or str(HOME / ".xiaoneng-director" / "storyboards"))

TEMPLATE_DATA = SKILL_DIR / "assets" / "project_template" / "data.py"
SCRIPT_FILES = ("build.py", "build_board.py", "director_pack.py", "film_direction.py", "validate.py")
TEMPLATE_FILES = ("asset_observer.py", "perf_data.py", "shot_merge.py")
SKILLS_DIR = Path(os.environ.get("XIAONENG_DSH_SKILLS") or str(HOME / ".dsh" / "skills"))

_template_cache: tuple[float, str] | None = None
_catalog_cache: tuple[float, str] | None = None

# ── LLM 端点配置（字幕翻译 / Remotion 编排复用，导演台不内置对话模块）─────────
# 优先级：环境变量 > ~/.xiaoneng-director/llm.json > 本地 Basalt 默认端点。
# 前端不再提供填写入口，该配置由外部部署统一提供；body.api（旧前端）仅补缺。
LLM_CONFIG_FILE = AGENT_ROOT.parent / "llm.json"
DEFAULT_LLM_BASE_URL = "http://127.0.0.1:18510/v1"
DEFAULT_LLM_MODEL = "strata"


def _read_llm_file() -> dict[str, str]:
    try:
        if LLM_CONFIG_FILE.is_file():
            data = json.loads(LLM_CONFIG_FILE.read_text(encoding="utf-8") or "{}")
            if isinstance(data, dict):
                return {k: str(v or "") for k, v in data.items()}
    except OSError:
        pass
    return {}


def _resolved_llm_api(override: dict[str, Any] | None = None) -> dict[str, str]:
    """汇总后端固定配置（环境变量 / 配置文件 / 本地默认），override 仅补缺。"""
    file_cfg = _read_llm_file()
    override = override or {}
    base = (os.environ.get("XIAONENG_LLM_BASE_URL") or file_cfg.get("baseUrl")
            or DEFAULT_LLM_BASE_URL)
    model = (os.environ.get("XIAONENG_LLM_MODEL") or file_cfg.get("model")
             or override.get("model") or DEFAULT_LLM_MODEL)
    key = (os.environ.get("XIAONENG_LLM_API_KEY") or file_cfg.get("apiKey")
           or override.get("apiKey") or "")
    return {"baseUrl": str(base).strip(), "model": str(model).strip(), "apiKey": str(key).strip()}


def _skill_catalog() -> str:
    """扫描本机 DSH 技能目录，取每个 SKILL.md frontmatter 的 name+description（按 mtime 缓存）。"""
    global _catalog_cache
    try:
        stamp = max((p.stat().st_mtime for p in SKILLS_DIR.iterdir() if p.is_dir()), default=0.0)
    except OSError:
        return ""
    if _catalog_cache and _catalog_cache[0] == stamp:
        return _catalog_cache[1]
    lines: list[str] = []
    try:
        for child in sorted(SKILLS_DIR.iterdir()):
            md = child / "SKILL.md"
            if not child.is_dir() or not md.is_file():
                continue
            try:
                head = md.read_text(encoding="utf-8", errors="replace")[:1500]
            except OSError:
                continue
            desc = ""
            m = re.search(r"^description:\s*(.+)$", head, re.M)
            if m:
                desc = m.group(1).strip().strip("\"'")[:160]
            lines.append(f"- {child.name}: {desc}")
    except OSError:
        pass
    text = "\n".join(lines)
    _catalog_cache = (stamp, text)
    return text


def _skill_template() -> str:
    """读取技能模板 data.py 作为系统提示词的填空参考（按 mtime 缓存）。"""
    global _template_cache
    try:
        mtime = TEMPLATE_DATA.stat().st_mtime
    except OSError:
        return ""
    if _template_cache and _template_cache[0] == mtime:
        return _template_cache[1]
    text = TEMPLATE_DATA.read_text(encoding="utf-8")
    _template_cache = (mtime, text)
    return text


_SYSTEM_PROMPT_FREE = """\
你是「小能导演台」内置的 Agent——一个自由 Agent。默认情况下与用户就任何话题直接对话
（创作咨询、剧本诊断、行业知识、工具用法、闲聊……），中文回答，简洁直接；
不强制任何工作流，不主动产出 data.py，不把一切话题都当成短剧立项。

技能机制（DSH 嵌入）：
- 下方是本机 DSH 技能目录（名称: 描述）。用户点名调用某技能（提到技能名，或说
  「用 X 技能 / 按 X 的流程」）时，才进入该技能的工作流并遵守其全部规则。
- 调用 xiaoneng-duanju 时：先按它的规则逐项弹出前置锁提问（赛道分流 / 素材来源 /
  模型版本 / 画幅 / 交付形态 / 段缝衔接 / 画风锁），等用户答完再产出内容；
  禁止跳过提问直接生成。
- 写看板协议：仅当用户显式调用 xiaoneng-duanju「生成看板 / 发布到故事看板」，
  且你在该轮输出完整 data.py 代码块时，在回复末尾单独一行写 BOARD: YES；
  后端据此构建并发布到「故事看板」。其余轮次不要输出该标记，也不要主动写 data.py。
- 机检：后端构建后自动跑 validate.py，并把结果附在回复里；机检 FAIL 时按其报告
  修正 data.py 再次输出（仍带 BOARD: YES）。

技能目录：
{catalog}
"""

_SYSTEM_PROMPT_BOARD_RULES = """\
data.py 硬性规则（违反会导致构建失败或校验 FAIL）：
1. 结构照抄下方模板：TITLE/SOURCE/ASPECT/DUR/EPISODE_TITLE、LOCK_LEDGER、SYNOPSIS、HOOK_MODE、
   FPS/GUIDE_FRAMES 等常量、INTERLEAVE_EXEMPT、RESOLUTION_MP/MAX_SEG_DUR、PACK_*、DUR_BY_NO、
   SCENERY_FOCUS/PROP_KEYWORDS、ASSETS、OBS_CHAR/OBS_SCENE/OBS_PROP、三套 ASSET_PROMPT_*、
   VOICE/VOICE_DESC/VOICE_LABEL、LOOK_PHASE/LOOK/IMGFX、STYLE/DIRECTOR、SCENE_ANCHOR/
   SCENE_DEFAULT_POS/FRAMING/SCENE_SOUND/PROP_SOUND、SHOTS（用 S(...) 逐镜追加）、HOOK_PERF、
   PERF_RAW 派生段。示例内容全部替换成用户的剧，但变量名与派生逻辑保留。
2. SHOTS 用模板里的 S(ep, chars, scene, props, frame, action, speaker=None, line="", tag="") 追加；
   单段时长由 DUR 控制（4~15s 档）；speaker=0 仅 narration 模式开场钩子镜可用；
   无台词动作镜 speaker=None、line=""。
3. HOOK_MODE 三选一（narration / in_scene / none），SHOTS 里开场钩子镜的 tag/speaker 必须与之匹配；
   HOOK_PERF 条数 >= 钩子镜数（模板末尾有 assert）。
4. OBS_CHAR 每个角色必填 age/gender/nationality/identity/face/hair/hair_acc/outfit/accessory/
   body_acc/side/body_side/back/aura；OBS_SCENE 必填 kind/tone/spots(6条)/light/mood；
   OBS_PROP 必填 name/look/detail/light。ASSETS 的编号与 OBS_* 键一致。
5. VOICE / VOICE_DESC / VOICE_LABEL 编号一致（0=旁白）；VOICE_DESC 含 node/base/timbre/emotion/
   style/custom/audio 七键。
6. 文件顶部 from asset_observer import ... 与 from perf_data import PERF 保留不动。
7. 只输出一个 python 代码块；不要输出 markdown 表格、不要省略号截断。

下面是技能模板 data.py（填空参考，结构即交付结构）：
"""

# 用户是否点名调用 xiaoneng-duanju / 要求出看板（决定系统提示词是否附模板与硬规则）。
_BOARD_INTENT_RE = re.compile(r"xiaoneng-duanju|生成看板|出看板|发布.{0,6}看板|看板", re.S)
# LLM 写看板协议标记：回复末尾单独一行 BOARD: YES 才触发构建发布。
_BOARD_MARKER_RE = re.compile(r"^\s*BOARD:\s*YES\s*$", re.M | re.I)


def _extract_code(content: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", content or "", re.S)
    if blocks:
        return blocks[-1].strip() + "\n"
    text = (content or "").strip()
    if "TITLE" in text and "SHOTS" in text:
        return text + "\n"
    return ""


def _prose_without_code(content: str) -> str:
    return re.sub(r"```(?:python|py)?\s*.*?```", "", content or "", flags=re.S).strip()


def _slugify(title: str) -> str:
    slug = re.sub(r'[\\/:*?"<>|\s]+', "_", str(title or "")).strip("._")
    return slug or "storyboard"


def _chat_url(base: str) -> str:
    b = str(base or "").strip().rstrip("/")
    if not b:
        return ""
    if not b.endswith("/chat/completions"):
        b += "/chat/completions"
    return b


async def _call_llm(api: dict[str, Any], messages: list[dict[str, str]]) -> str:
    url = _chat_url(str(api.get("baseUrl") or ""))
    model = str(api.get("model") or "").strip()
    if not url or not model:
        raise RuntimeError("未配置可用的 LLM 端点（请在 ~/.xiaoneng-director/llm.json 或环境变量 XIAONENG_LLM_BASE_URL / XIAONENG_LLM_MODEL 配置）")
    headers = {"Content-Type": "application/json"}
    key = str(api.get("apiKey") or "").strip()
    if key:
        headers["Authorization"] = "Bearer " + key
    body = {"model": model, "messages": messages, "stream": False}
    timeout = ClientTimeout(total=300)
    async with ClientSession(timeout=timeout) as session:
        async with session.post(url, json=body, headers=headers) as resp:
            payload = await resp.json(content_type=None)
    if resp_status_bad(payload):
        raise RuntimeError(f"LLM 接口返回异常：{json.dumps(payload, ensure_ascii=False)[:300]}")
    choices = payload.get("choices") or []
    content = ((choices[0] or {}).get("message") or {}).get("content") if choices else ""
    if not content:
        raise RuntimeError("LLM 接口返回空内容")
    return str(content)


def resp_status_bad(payload: Any) -> bool:
    return not isinstance(payload, dict) or "choices" not in payload


def _copy_skill_files(build_dir: Path) -> None:
    build_dir.mkdir(parents=True, exist_ok=True)
    for name in SCRIPT_FILES:
        src = SKILL_DIR / "scripts" / name
        if src.is_file():
            shutil.copy2(src, build_dir / name)
    for name in TEMPLATE_FILES:
        src = SKILL_DIR / "assets" / "project_template" / name
        if src.is_file():
            shutil.copy2(src, build_dir / name)


def _run_build(build_dir: Path) -> tuple[int, str]:
    python_exe = sys.executable
    exe = Path(python_exe)
    if exe.name.lower() == "pythonw.exe":
        alt = exe.with_name("python.exe")
        if alt.is_file():
            python_exe = str(alt)
    proc = subprocess.run([python_exe, "build_board.py"], cwd=str(build_dir),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300, check=False)
    tail = "\n".join((proc.stdout or "").splitlines()[-12:])
    err = "\n".join((proc.stderr or "").splitlines()[-12:])
    return proc.returncode, (tail + ("\n[stderr]\n" + err if err.strip() else ""))


def _run_validate(build_dir: Path) -> tuple[int, str]:
    """v0.44.14：构建成功后自动跑技能 validate.py 机检，返回 (rc, 输出尾部)。"""
    python_exe = sys.executable
    exe = Path(python_exe)
    if exe.name.lower() == "pythonw.exe":
        alt = exe.with_name("python.exe")
        if alt.is_file():
            python_exe = str(alt)
    try:
        proc = subprocess.run([python_exe, "validate.py"], cwd=str(build_dir),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=180, check=False)
    except Exception as exc:  # 机检自身异常不阻断看板发布
        return -1, f"validate.py 执行异常：{exc}"
    tail = "\n".join((proc.stdout or "").splitlines()[-14:])
    err = "\n".join((proc.stderr or "").splitlines()[-8:])
    return proc.returncode, (tail + ("\n[stderr]\n" + err if err.strip() else ""))


def _find_published_board(title: str) -> dict[str, str]:
    best: tuple[float, str] | None = None
    try:
        for child in STORYBOARDS_DIR.iterdir():
            meta_file = child / "storyboard.json"
            if not child.is_dir() or not meta_file.is_file():
                continue
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if str(meta.get("title") or "") == title:
                return {"id": str(meta.get("id") or child.name), "title": title}
            mtime = meta_file.stat().st_mtime
            if best is None or mtime > best[0]:
                best = (mtime, str(meta.get("id") or child.name))
    except OSError:
        pass
    if best:
        return {"id": best[1], "title": title}
    return {"id": "", "title": title}


# ── 内置 Agent 对话路由已停用（2026-12-28）──────────────────────────────────
# 导演台不再内置 Agent 对话模块：外部 Agent（DSH 等）调用 xiaoneng-duanju 技能
# 生成短剧后，看板投递到共享故事看板目录（~/.xiaoneng-director/storyboards），
# 由故事看板模块自动读取。原 POST /xiaoneng-director/agent/chat 已下线（404）。
# 注意：_call_llm 仍被 director_edit_api（自动字幕翻译）复用，请勿删除。