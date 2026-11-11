"""文件整理三件套（D2 第二批）：move（含改名）/copy/trash，恒审批。

move/copy 纯 Python（shutil），trash 走 NSFileManager（PyObjC 缺席才回落 Finder）
——进的是废纸篓不是 rm，用户可恢复
（这也是不提供硬删除工具的原因：可逆优先，真要 rm 有 run_shell_command 的审批路径）。
纪律：**绝不静默覆盖**——目标已存在时拒绝并让模型换名/先挪走；目标是已存在目录时
语义为「挪入/拷入该目录」（Finder 直觉）。审批弹窗里用户看到的就是 source/destination
原文，路径都先 expanduser 展开再执行。
"""
import shutil
import subprocess
from pathlib import Path

from ..base import BaseTool
from .desktop import _darwin_with
from ...utils import path_guard


def _resolve_dest(src: Path, destination: str) -> "tuple[Path, str | None]":
    """目标语义：已存在目录 = 挪入其中；已存在文件 = 拒绝覆盖；其余 = 目标全名。"""
    dst = Path(str(destination)).expanduser()
    if dst.is_dir():
        dst = dst / src.name
    # 路径守卫：最终落点不得是密钥 / app 控制文件（含挪入目录后拼出的全名）
    reason = path_guard.write_block_reason(str(dst))
    if reason:
        return dst, reason
    if dst.exists():
        return dst, (f"destination already exists: {dst} — refusing to overwrite. "
                     "Pick another name, or trash/move the existing file first.")
    if not dst.parent.is_dir():
        return dst, f"destination folder does not exist: {dst.parent}"
    return dst, None


def _source_block(tool: str, source) -> "str | None":
    """源路径守卫（在存在性检查之前）：copy 把源复制到能读的地方 = 读，按 read 判；move 让
    源从原处消失 = 写，按 write 判。两者都 recursive：整棵目录里含受保护位置也拒。"""
    check = path_guard.read_block_reason if tool == "copy_file" else path_guard.write_block_reason
    reason = check(source, recursive=True)
    return path_guard.refusal(tool, reason) if reason else None


class MoveFileTool(BaseTool):
    name = "move_file"
    summary = "移动或重命名文件"
    description = (
        "Move or rename a file/folder. If 'destination' is an existing folder the item moves "
        "into it keeping its name; otherwise 'destination' is the new full path (= rename). "
        "Never overwrites existing files."
    )
    requires_approval = True  # 改变用户文件布局
    is_concurrency_safe = False
    is_read_only = False

    parameters = {
        "properties": {
            "source": {"type": "string", "description": "Existing file or folder path."},
            "destination": {"type": "string", "description": "Target folder, or new full path to rename to."},
        },
        "required": ["source", "destination"],
    }

    def validate_arguments(self, arguments) -> "str | None":
        reason = _source_block(self.name, arguments.get("source"))
        if reason:
            return reason
        src = Path(str(arguments.get("source", ""))).expanduser()
        if not str(arguments.get("source", "")).strip() or not src.exists():
            return f"Invalid arguments: source not found: {arguments.get('source')!r}."
        _, err = _resolve_dest(src, str(arguments.get("destination", "")))
        return f"Invalid arguments: {err}" if err else None

    def execute(self, source: str, destination: str) -> str:
        reason = _source_block(self.name, source)
        if reason:
            return reason
        src = Path(str(source)).expanduser()
        if not src.exists():
            return f"System Error: source not found: {source}"
        dst, err = _resolve_dest(src, destination)
        if err:
            return f"System Error: {err}"
        shutil.move(str(src), str(dst))
        return f"Moved {src} → {dst}"


class CopyFileTool(BaseTool):
    name = "copy_file"
    summary = "复制文件或文件夹"
    description = (
        "Copy a file/folder. If 'destination' is an existing folder the copy lands inside it "
        "keeping its name; otherwise 'destination' is the copy's full path. "
        "Never overwrites existing files."
    )
    requires_approval = True  # 写盘
    is_concurrency_safe = False
    is_read_only = False

    parameters = {
        "properties": {
            "source": {"type": "string", "description": "Existing file or folder path."},
            "destination": {"type": "string", "description": "Target folder, or the copy's full path."},
        },
        "required": ["source", "destination"],
    }

    validate_arguments = MoveFileTool.validate_arguments     # 源的判定按 self.name 分派

    def execute(self, source: str, destination: str) -> str:
        reason = _source_block(self.name, source)
        if reason:
            return reason
        src = Path(str(source)).expanduser()
        if not src.exists():
            return f"System Error: source not found: {source}"
        dst, err = _resolve_dest(src, destination)
        if err:
            return f"System Error: {err}"
        if src.is_dir():
            # symlinks=True：目录里的软链原样复制为软链，不把链接目标（可能是密钥文件）
            # 的内容解引用拷到能读的地方
            shutil.copytree(str(src), str(dst), symlinks=True)
        else:
            shutil.copy2(str(src), str(dst))
        return f"Copied {src} → {dst}"


def _trash_native(p: Path) -> "str | None":
    """NSFileManager.trashItemAtURL 进废纸篓；PyObjC 缺席返回 None（调用方走 Finder 兜底）。

    首选进程内 API 而非 Finder(Apple Events)：bundle 形态的 backend 是脱管守护进程，
    TCC「自动化」授权窗弹不出来，AE 请求干等到超时（2026-08-10 真机实案：两连败
    30s 超时后模型被迫绕道 rm，废纸篓语义丢失）。原生 API 无需任何 TCC 授权，
    且保留 Finder「放回原处」。"""
    try:
        from Foundation import NSURL, NSFileManager
    except ImportError:
        return None
    url = NSURL.fileURLWithPath_(str(p))
    ok, _resulting, err = NSFileManager.defaultManager() \
        .trashItemAtURL_resultingItemURL_error_(url, None, None)
    if ok:
        return f"Moved to Trash (recoverable): {p}"
    reason = err.localizedDescription() if err is not None else "unknown error"
    return f"System Error: could not move to Trash: {reason}"


class TrashFileTool(BaseTool):
    name = "trash_file"
    summary = "删除文件（移到废纸篓）"
    description = (
        "Move a file/folder to the macOS Trash (recoverable — this is NOT permanent deletion). "
        "Use this whenever the user asks to delete something."
    )
    requires_approval = True  # 移出用户可见位置
    is_concurrency_safe = False
    is_read_only = False
    timeout_seconds = 45

    parameters = {
        "properties": {
            "path": {"type": "string", "description": "File or folder to move to the Trash."},
        },
        "required": ["path"],
    }

    def is_available(self) -> bool:
        return _darwin_with("osascript")

    def validate_arguments(self, arguments) -> "str | None":
        reason = path_guard.write_block_reason(arguments.get("path"), recursive=True)
        if reason:
            return path_guard.refusal(self.name, reason)
        p = Path(str(arguments.get("path", ""))).expanduser()
        if not str(arguments.get("path", "")).strip() or not p.exists():
            return f"Invalid arguments: path not found: {arguments.get('path')!r}."
        return None

    def execute(self, path: str) -> str:
        reason = path_guard.write_block_reason(path, recursive=True)
        if reason:
            return path_guard.refusal(self.name, reason)
        p = Path(str(path)).expanduser()
        if not p.exists():
            return f"System Error: path not found: {path}"
        native = _trash_native(p)
        if native is not None:
            return native
        # PyObjC 缺席的兜底（异构 dev 环境）——Finder 的 delete = 进废纸篓；
        # 路径经 argv 交付（无 AppleScript 注入面）
        script = ("on run argv\n"
                  "tell application \"Finder\" to delete (POSIX file (item 1 of argv) as alias)\n"
                  "end run")
        out = subprocess.run(["osascript", "-e", script, str(p)],
                             capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return (f"System Error: Finder refused: {out.stderr.strip() or out.returncode}. "
                    "If this is error -1743 the user denied automation access — System Settings "
                    "→ Privacy & Security → Automation → MacAgent → Finder.")
        return f"Moved to Trash (recoverable): {p}"
