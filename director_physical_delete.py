"""小能导演台 · 统一安全物理删除服务。

所有删除入口共用这里的路径校验与磁盘删除语义：

* 目标必须解析到显式传入的允许根目录内；拒绝 ``..`` 穿越、绝对路径逃逸、
  符号链接逃逸以及删除允许根目录本身。
* 文件用 ``unlink``、目录用 ``shutil.rmtree`` 真实删除硬盘资源；删除后复核
  目标已不存在，绝不把「仅解除引用 / 逻辑隐藏」当成删除成功。
* Windows 下浏览器 <img>/<video> 流、ffmpeg 或 ComfyUI 短暂占用文件会抛
  WinError 32/33（PermissionError）；做短时退避重试，仍失败则如实返回失败
  路径与异常原因，供路由回传 500，不吞错、不假装成功。
"""

from __future__ import annotations

import gc
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any, Iterable

log = logging.getLogger("xiaoneng_director.physical_delete")

# Windows: ERROR_ACCESS_DENIED / ERROR_SHARING_VIOLATION / ERROR_LOCK_VIOLATION
_TRANSIENT_WINERRORS = {13, 32, 33}
DEFAULT_RETRIES = 5
DEFAULT_DELAY = 0.15


class UnsafeDeletePath(ValueError):
    """目标路径越出允许根目录或属于符号链接等不安全目标。"""


def _roots_list(roots: Path | Iterable[Path]) -> list[Path]:
    if isinstance(roots, Path):
        items = [roots]
    else:
        items = list(roots)
    resolved: list[Path] = []
    for item in items:
        try:
            resolved.append(Path(item).resolve())
        except OSError:
            continue
    if not resolved:
        raise UnsafeDeletePath("没有可用的允许根目录")
    return resolved


def _is_transient_lock(exc: OSError) -> bool:
    if not isinstance(exc, PermissionError):
        return False
    winerror = getattr(exc, "winerror", None)
    if winerror is not None:
        return int(winerror) in _TRANSIENT_WINERRORS
    # POSIX 上没有 winerror；PermissionError 仍可能是短暂占用/权限问题，重试有限次无副作用
    return True


def _error_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def resolve_delete_target(target: Path | str, roots: Path | Iterable[Path]) -> Path:
    """把目标解析到允许根目录内；越界、删除根本身或符号链接均抛 UnsafeDeletePath。"""
    raw_str = str(target or "")
    if not raw_str.strip() or "\x00" in raw_str:
        raise UnsafeDeletePath("删除目标为空")
    allowed = _roots_list(roots)
    raw = Path(raw_str).expanduser()
    if raw.is_symlink():
        raise UnsafeDeletePath(f"拒绝删除符号链接：{raw_str}")
    candidate = raw.resolve()
    for root in allowed:
        try:
            rel = candidate.relative_to(root)
        except ValueError:
            continue
        if not rel.parts:
            raise UnsafeDeletePath(f"拒绝删除允许根目录本身：{root}")
        return candidate
    raise UnsafeDeletePath(f"删除目标越出允许根目录：{raw_str}")


def delete_file(
    target: Path | str,
    roots: Path | Iterable[Path],
    *,
    retries: int = DEFAULT_RETRIES,
    delay: float = DEFAULT_DELAY,
) -> dict[str, Any]:
    """物理删除单个文件，返回逐文件真实结果。"""
    resolved = resolve_delete_target(target, roots)
    result: dict[str, Any] = {
        "ok": False,
        "path": str(resolved),
        "deleted": False,
        "error": None,
        "attempts": 0,
    }
    if not (resolved.exists() or resolved.is_symlink()):
        result["ok"] = True
        result["error"] = "not found"
        return result
    if resolved.is_dir():
        result["error"] = "目标是目录，请使用 delete_tree"
        return result

    last_exc: OSError | None = None
    for attempt in range(1, max(1, retries) + 1):
        result["attempts"] = attempt
        try:
            resolved.unlink()
            last_exc = None
            break
        except OSError as exc:
            last_exc = exc
            if _is_transient_lock(exc) and attempt < retries:
                gc.collect()
                time.sleep(delay * attempt)
                continue
            break

    # 复核磁盘状态：即使 unlink 未抛错，也只有在文件确实消失时才算成功
    if last_exc is None and not (resolved.exists() or resolved.is_symlink()):
        result["ok"] = True
        result["deleted"] = True
        return result
    err = _error_text(last_exc) if last_exc is not None else "文件删除后仍然存在于磁盘"
    result["error"] = err
    log.warning("physical delete file failed: %s (%s)", resolved, err)
    return result


def _rmtree_reported(path: Path, failures: list[dict[str, str]]) -> None:
    """递归删除目录，并把每个失败文件的异常逐条记录到 failures。"""

    def _record(func: Any, failed_path: str, exc: BaseException) -> None:
        failures.append({"path": str(failed_path), "error": _error_text(exc)})

    try:
        shutil.rmtree(path, onexc=_record)
    except TypeError:  # Python < 3.12
        def _record_old(func: Any, failed_path: str, exc_info: Any) -> None:
            failures.append({"path": str(failed_path), "error": _error_text(exc_info[1])})
        shutil.rmtree(path, onerror=_record_old)


def delete_tree(
    target: Path | str,
    roots: Path | Iterable[Path],
    *,
    retries: int = DEFAULT_RETRIES,
    delay: float = DEFAULT_DELAY,
) -> dict[str, Any]:
    """物理删除目录（递归）或文件，返回逐条目真实结果。"""
    resolved = resolve_delete_target(target, roots)
    result: dict[str, Any] = {
        "ok": False,
        "path": str(resolved),
        "deleted": [],
        "failed": [],
        "errors": [],
        "attempts": 0,
    }
    if not (resolved.exists() or resolved.is_symlink()):
        result["ok"] = True
        result["error"] = "not found"
        return result

    if not resolved.is_dir() or resolved.is_symlink():
        one = delete_file(resolved, roots, retries=retries, delay=delay)
        if one["ok"] and one["deleted"]:
            result["ok"] = True
            result["deleted"] = [str(resolved)]
        elif one["ok"]:
            result["ok"] = True
        else:
            result["failed"] = [{"path": str(resolved), "error": one["error"]}]
            result["errors"] = [one["error"]]
        result["attempts"] = one["attempts"]
        return result

    failures: list[dict[str, str]] = []
    top_error: OSError | None = None
    for attempt in range(1, max(1, retries) + 1):
        result["attempts"] = attempt
        failures.clear()
        try:
            _rmtree_reported(resolved, failures)
            top_error = None
            break
        except OSError as exc:
            top_error = exc
            if _is_transient_lock(exc) and attempt < retries:
                gc.collect()
                time.sleep(delay * attempt)
                continue
            break

    if top_error is not None:
        failures.append({"path": str(resolved), "error": _error_text(top_error)})
    if not (resolved.exists() or resolved.is_symlink()) and not failures:
        result["ok"] = True
        result["deleted"] = [str(resolved)]
        return result

    # 目录仍存在时枚举残留文件，让调用方看到究竟哪些资源没有被物理删掉
    remaining: list[str] = []
    if resolved.exists():
        for item in resolved.rglob("*"):
            if item.is_file() or item.is_symlink():
                remaining.append(str(item))
    seen = {entry["path"] for entry in failures}
    for path in remaining:
        if path not in seen:
            failures.append({"path": path, "error": "文件仍存在于磁盘（句柄占用或权限不足）"})
    result["failed"] = failures
    result["errors"] = [f"{entry['path']}: {entry['error']}" for entry in failures]
    log.warning("physical delete tree failed: %s (%s)", resolved, "; ".join(result["errors"][:5]))
    return result


def delete_many(
    targets: Iterable[Path | str],
    roots: Path | Iterable[Path],
    *,
    retries: int = DEFAULT_RETRIES,
    delay: float = DEFAULT_DELAY,
) -> dict[str, Any]:
    """批量物理删除；逐条汇总成功/失败，任一失败即 ok=False。"""
    deleted: list[str] = []
    failed: list[dict[str, str]] = []
    errors: list[str] = []
    for target in targets:
        try:
            outcome = delete_tree(target, roots, retries=retries, delay=delay)
        except UnsafeDeletePath as exc:
            failed.append({"path": str(target), "error": str(exc)})
            errors.append(str(exc))
            continue
        for path in outcome["deleted"]:
            if path not in deleted:
                deleted.append(path)
        failed.extend(outcome["failed"])
        errors.extend(outcome["errors"])
    return {
        "ok": not failed,
        "deleted": deleted,
        "failed": failed,
        "errors": errors,
        "error": "; ".join(errors) if errors else None,
    }


__all__ = [
    "UnsafeDeletePath",
    "DEFAULT_RETRIES",
    "DEFAULT_DELAY",
    "resolve_delete_target",
    "delete_file",
    "delete_tree",
    "delete_many",
]
