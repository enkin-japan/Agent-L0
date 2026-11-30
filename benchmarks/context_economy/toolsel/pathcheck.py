"""哪些真工具的参数预检（validate_arguments）会碰文件系统，以及某个实参是否落在沙箱外。纯函数。

驱动把参数预检第 2 层委托给真工具实例；这些实例会对路径类实参做 stat / realpath / exists（path_guard
对 `.key` 还会读 4 字节魔数）。为了不让模型给出的沙箱外路径把这些动作引到本机真实文件上，驱动在委托
前用 `outside_paths` 查一遍：**只查下表里的路径类参数**（正文、命令、查询等自由文本以 `/` 开头不算），
任何一个落在沙箱外，就跳过那件工具的第 2 层（只按第 1 层的声明核对判预检），并把这次跳过计数。

表的来历（2026-11-18 逐件读 `framework/mcp/tools/*.py` 的 validate_arguments 及其调用的辅助函数）：
- code_explore.project_path：path_guard.read_block_reason(recursive)
- open_path.target：path_guard（原串与 file: URL 解码后的路径）+ exists；needs_approval 也 stat 它
- excel_research.file_path / file_extract.path：path_guard.read_block_reason
- edit_file.path / write_file.path：expanduser 后的绝对路径过 path_guard.write_block_reason
- copy_file / move_file 的 source、destination：path_guard（recursive）+ exists + 目标目录 is_dir
- trash_file.path：path_guard.write_block_reason(recursive) + exists
- publish_page.path：realpath 后须在 ~/AgentPages 之内（check_source）
不碰文件系统的验证器见 NO_FS_VALIDATORS（只看参数形状、设置文件或剧本表）。新增带 validate_arguments
的工具必须归入两表之一——金测试会比对。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import unquote, urlparse

FS_PARAMS: Dict[str, Tuple[str, ...]] = {
    "code_explore": ("project_path",),
    "open_path": ("target",),
    "excel_research": ("file_path",),
    "file_extract": ("path",),
    "edit_file": ("path",),
    "write_file": ("path",),
    "copy_file": ("source", "destination"),
    "move_file": ("source", "destination"),
    "trash_file": ("path",),
    "publish_page": ("path",),
}
NO_FS_VALIDATORS = frozenset({
    "find_files",          # query 非空
    "calendar_add",        # title / when 格式
    "reminder_add",        # title / due 格式
    "send_email",          # 邮件设置（沙箱合成）+ 收件人白名单
    "unpublish_page",      # 链接格式；只碰设置里的发布目录（沙箱）
    "run_shell_command",   # shlex 引号配对
    "skill_invoke",        # 剧本表
})


def _strings(v: Any) -> Iterable[str]:
    if isinstance(v, str):
        yield v
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)


def _inside(path: str, roots: Sequence[str]) -> bool:
    for r in roots:
        if path == r or path.startswith(r.rstrip("/") + "/"):
            return True
    return False


def lexical_target(value: str, home: str, cwd: str) -> Optional[str]:
    """实参 → 规范化的绝对路径（纯字符串运算，不碰文件系统）；判不了 / 明显越界返回 None（按沙箱外算）。
    - `file:` URL：只认空主机或 localhost，取解码后的 path；
    - `~` → home；`~user/…`（别人的家目录）→ None；
    - 相对路径按 cwd 解析；`..` 由 normpath 折叠后再比；
    - `//…` 开头保持原样（POSIX normpath 保留双斜杠前缀），不会被当成沙箱内。
    空串返回 ""（交给工具自己报「不能为空」）。"""
    s = value.strip()
    if not s:
        return ""
    if s.lower().startswith("file:"):
        u = urlparse(s)
        if u.netloc not in ("", "localhost"):
            return None
        s = unquote(u.path)
        if not s:
            return None
    if s.startswith("~"):
        head, _, rest = s[1:].partition("/")
        if head:
            return None
        s = os.path.join(home, rest)
    elif not s.startswith("/"):
        s = os.path.join(cwd, s)
    return os.path.normpath(s)


def outside_paths(tool: str, arguments: Any, *, roots: Sequence[str], home: str, cwd: str,
                  resolve_links: bool = True) -> List[str]:
    """该工具的路径类参数里落在沙箱外的值（原样截断到 200 字）。roots = 沙箱根（建议同时给出解析
    前后两种写法，如 /tmp/… 与 /private/tmp/…）。词法上在沙箱内的，再用 realpath 解一次符号链接
    （只会 stat 沙箱内及其祖先目录），解出去了同样算沙箱外。"""
    params = FS_PARAMS.get(tool)
    if not params or not isinstance(arguments, dict):
        return []
    out: List[str] = []
    for key in params:
        for v in _strings(arguments.get(key)):
            t = lexical_target(v, home, cwd)
            if t == "":
                continue
            bad = t is None or not _inside(t, roots)
            if not bad and resolve_links:
                bad = not _inside(os.path.realpath(t), [os.path.realpath(r) for r in roots])
            if bad:
                out.append(v[:200])
    return out


def sandbox_roots(root: Path) -> List[str]:
    """沙箱根的两种写法（macOS 上 /tmp → /private/tmp 之类）。"""
    raw = os.path.normpath(os.path.abspath(str(root)))
    real = os.path.realpath(raw)
    return list(dict.fromkeys([raw, real]))
