"""工具选择评测驱动（宽而便宜的一层：选对工具 + 参数合法），生产前缀形态。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/run_toolsel.py --backend fake \\
      --out /tmp/toolsel-dry
  backend/.venv/bin/python benchmarks/context_economy/toolsel/run_toolsel.py --offline-routing
  backend/.venv/bin/python benchmarks/context_economy/toolsel/run_toolsel.py --estimate --reps 5 \\
      --model Qwen3.8-27B-INT4
  INFER_REMOTE_HOST=<算力端> INFER_API_KEY=… backend/.venv/bin/python \\
      benchmarks/context_economy/toolsel/run_toolsel.py --backend remote --model Qwen3.8-27B-INT4 \\
      --reps 5 --out <产物目录>

一条任务 = 一条用户消息，走真 Orchestrator.run_turn：DEFAULT_SYSTEM_PROMPT、注册表条目的 catalog
披露、config.yaml 的 core 清单与 BM25 路由、元工具、环境块、方言渲染都是生产代码。工具声明来自真
工具类（context_knee/prefix.production_toolset，与预算闸 / ledger 同一份密封构造；另加 RAG 在线时生产会注册的
rag_admin 7 件，模块载入时的探活在评测侧打断、全程不联网，见 rag_admin_tools），执行换成桩
（ToolselStub：继承 context_knee/orch_stubs.UsableStub，结果是一段固定的「看起来合理」的文本——file_extract 读
本 run 的 setup.files、get_current_time 用环境块的时钟、任务 stubs 可覆盖前置查找的回执、任务 receipts 给非目标工具
固定回执（字符串，从不执行模型写的代码）；
生产参数预检第 2 层委托给真工具实例的 validate_arguments，路径类参数落在沙箱外时跳过，见 pathcheck.py）。
skill_invoke 是真工具（剧本表 = 临时目录里的仓库五份 + page 第六份）；get_tool_schema 是编排层真实现。

隔离：进程启动后先把 HOME、AGENT_DATA_DIR、cwd 指到一个临时沙箱（--sandbox 或 mkdtemp）、强制 HF 离线，
之后才 import 任何 framework 模块；邮件 / 页面发布设置是沙箱里的合成文件（联系人 example.com），邮件密码
走内存替身（mail.settings._factory，与 tests/conftest.py 同法），不读任何真实设置或密钥文件。
fake / 离线路由 / 估算模式下 socket 连接一律拒绝并计数；remote 只连 INFER_REMOTE_HOST（run_knee.make_engine）。
产物写出前把沙箱根、家目录、仓库根、临时目录、推理端主机名换成占位符。

产物：runs.jsonl / summary.md / summary.csv / meta.json（status：running → complete | aborted |
interrupted），字段见 README.md。判分在 scoring.py。
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import copy
import csv
import dataclasses
import hashlib
import importlib
import importlib.util
import inspect
import io
import json
import os
import pkgutil
import pwd
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence, Tuple
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BACKEND = REPO / "backend"
for _p in (BACKEND / "benchmarks", BACKEND):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
if str(REPO / "benchmarks") not in sys.path:
    sys.path.append(str(REPO / "benchmarks"))       # 末位：只为 import context_knee


def _load_sibling(name: str):
    """本目录的纯模块按文件路径载入（不把本目录放上 sys.path，免得同名模块互相遮挡）。"""
    key = f"toolsel_{name}"
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


S = _load_sibling("scoring")       # 纯函数，不碰 framework
PC = _load_sibling("pathcheck")

DEFAULT_TASKS = HERE / "tasks" / "sample.jsonl"
DEFAULT_FAKE_MODEL = "gemma-4-31b-it-4bit"
REPO_SKILLS = REPO / "skills"
PAGE_SKILL = REPO / "docs" / "plans" / "demo-20261111" / "page.md"
LEDGER_PY = HERE.parent / "ledger.py"
#: 生产请求的生成参数缺省（framework/api/routes.py 的 Form 缺省：思考开关关 = dynamic 策略下首轮自动思考）
PROD_GEN = {"enable_thinking": False, "thinking_budget": 2048, "max_tokens": 4096,
            "temperature": 0.2, "min_p": 0.05}
#: 合成邮件设置（只在沙箱里；地址一律 example.com）
SYNTH_MAIL = {"version": 1, "host": "smtp.example.com", "port": 465,
              "username": "agent@example.com", "from_addr": "",
              "contacts": [{"name": "田中", "address": "tanaka@example.com"},
                           {"name": "小王", "address": "wang@example.com"},
                           {"name": "Alex", "address": "alex@example.com"}]}
SYNTH_PUBLISH_BASE = "https://pages.example.com"
#: fake 后端每步的仪表（引擎没有真 usage：prompt / completion token 记 null）
FAKE_METRICS = {"prompt_tokens": None, "generation_tokens": None}
#: v3：rag_search / rag_get_context 改回生产空结果原句（v2 编造一条 notes/sample.md 命中）
#: v4：file_extract 回 setup.files 里文本文件的真实内容（不存在回生产原句）；get_current_time 与环境块同一时钟；
#:     任务级 stubs 覆盖前置查找的回执
#: v5：list_dir / find_files 走生产 file_nav 的 execute（list_dir 只列沙箱家目录内的真实条目，find_files 的
#:     mdfind 换成只搜沙箱家目录的替身），回执格式与生产逐字相同；calendar_list 不带日期时从环境块时钟的当天起
#: v6：run_shell_command 的只读命令（scoring.shell_readonly）按段求值、回与沙箱一致的内容（shell_text）；
#:     非只读命令仍回「exit_code: 0 / (no output)」
#: v7：每条任务的沙箱家目录预先建好 Desktop / Documents / Downloads（任务没给文件时为空目录；list_dir / find_files /
#:     shell 桩都看得到）
#: v8：任务级固定回执 task.receipts（工具名 → 文本）：该工具被执行时原样回这段文本、不走原桩（预检打回与缺参回执在
#:     它之前，不受影响）；只是字符串，不执行模型写的代码（不 exec / eval、不起子进程、不碰生产 run_math 沙箱）
#: v9：注册表补齐 rag_admin 7 件（56 → 63，RAG 在线时的生产形态）；它们的回执是固定文本（rag_admin_text，形状照生产
#:     rag_admin.py 与 rag 服务的 msg 原文；rag_list_categories 列出 rag_search 声明里的唯一类别 default）
STUB_IMPL = "toolsel-fixed-v9"
#: rag_admin 工具所在的生产模块（模块体 import 即探活 /health，只在 rag_admin_tools 的断网闸里载入）
RAG_ADMIN_MODULE = "rag_admin"
#: v9：评测世界的知识库类别 = rag_search 密封构造的声明里列的那一个（「Known at startup: default.」），且是空库
#: （rag_search 桩回生产空库原句）。rag_list_categories 照生产「有类别」分支的格式列出它（rag_admin.py 的
#: RAGListCategoriesTool.execute）；描述是中性的合成样例
RAG_EVAL_CATEGORY = "default"
RAG_LIST_CATEGORIES_TEXT = f"Found 1 categories:\n- {RAG_EVAL_CATEGORY}: General notes and documents."
#: v9：rag_admin 写入类的回执 = 生产成功路径的形状：rag 服务的 msg 原文（rag/rag_server.py）+ rag_admin.py 追加的英文尾句
RAG_INSERT_TAIL = " (The document is processed asynchronously; it may take a moment before it becomes searchable.)"
RAG_RECLASSIFY_TAIL = " (Re-classification runs in the background and may take a while.)"
#: rag_delete_document / rag_mark_stale 成功回执里的切片数（合成值）
RAG_STUB_CHUNKS = 3
#: 每 run 预建的家目录子目录（v7）
HOME_DIRS = ("Desktop", "Documents", "Downloads")
#: runs.jsonl 每条调用记的回执长度（receipt_head：模型看到的工具结果文本，脱敏后取前这么多字符）
RECEIPT_HEAD_CHARS = 200
#: 生产 file_extract 走非文本解析器的扩展名（file_extract.py:87-119）；音频集合照抄 file_extract.py:97
_AUDIO_EXTS = frozenset({".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm", ".aiff", ".wma"})
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
#: 版本判定要哈希的代码（驱动、桩、判分与复用的 context_knee / ledger / 审计部件）
CODE_FILES = ("benchmarks/context_economy/toolsel/run_toolsel.py",
              "benchmarks/context_economy/toolsel/scoring.py",
              "benchmarks/context_economy/toolsel/pathcheck.py",
              "benchmarks/context_knee/prefix.py", "benchmarks/context_knee/orch_stubs.py",
              "benchmarks/context_knee/orch_tools.py", "benchmarks/context_knee/run_knee.py",
              "benchmarks/context_economy/ledger.py", "backend/scripts/tool_token_audit.py",
              "backend/tests/fake_engine.py")
#: 主机名类环境变量（值进产物前换成占位符）
HOST_ENVS = ("INFER_REMOTE_HOST", "RAG_COMPUTE_HOST")
#: 密钥类环境变量：值只在进程内当脱敏针用（纵深防御：后端报错回显请求头时也不进产物），从不打印、不落盘
SECRET_ENVS = ("AGENT_API_KEY", "INFER_API_KEY", "RAG_API_KEY", "RAG_COMPUTE_API_KEY")
#: 短于这个长度的密钥值不当针（太短的值会把正常文本误换掉）
MIN_SECRET_LEN = 8
EXIT_ABORTED = 3


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------- 隐私：产物里的占位符 ----------------

class Redactor:
    """把敏感字符串（沙箱根、家目录、仓库根、临时目录、推理端主机名）换成占位符。长的先换。"""

    def __init__(self, pairs: Sequence[Tuple[str, str]]):
        uniq: Dict[str, str] = {}
        for needle, ph in pairs:
            if needle and len(needle) >= 4 and needle not in uniq:
                uniq[needle] = ph
        self.pairs = sorted(uniq.items(), key=lambda kv: -len(kv[0]))

    def text(self, s: str) -> str:
        for needle, ph in self.pairs:
            if needle in s:
                s = s.replace(needle, ph)
        return s

    def obj(self, o: Any) -> Any:
        if isinstance(o, str):
            return self.text(o)
        if isinstance(o, dict):
            return {self.text(k) if isinstance(k, str) else k: self.obj(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [self.obj(x) for x in o]
        return o

    def dumps(self, o: Any, **kw) -> str:
        return self.text(json.dumps(o, ensure_ascii=False, default=str, **kw))


def _path_forms(p: Optional[str]) -> List[str]:
    if not p:
        return []
    out = [str(p)]
    with contextlib.suppress(Exception):
        out.append(os.path.realpath(p))
    return out


def local_hostnames() -> List[str]:
    """本机主机名（socket.gethostname()）及其短名（第一个点之前）；localhost 一类不算。"""
    out: List[str] = []
    with contextlib.suppress(Exception):
        full = socket.gethostname().strip()
        for h in (full, full.split(".")[0]):
            if h and h.lower() not in ("localhost", "localhost.localdomain") and h not in out:
                out.append(h)
    return out


def make_redactor(sandbox_root: Path, orig_home: Optional[str], extra_hosts: Sequence[str] = ()) -> Redactor:
    pairs: List[Tuple[str, str]] = []
    pairs += [(x, "<sandbox>") for x in _path_forms(str(sandbox_root))]
    pairs += [(x, "<repo>") for x in _path_forms(str(REPO))]
    homes = [orig_home]
    with contextlib.suppress(Exception):
        homes.append(pwd.getpwuid(os.getuid()).pw_dir)
    for h in homes:
        pairs += [(x, "<home>") for x in _path_forms(h)]
    for t in {tempfile.gettempdir(), os.environ.get("TMPDIR", "")}:
        pairs += [(x, "<tmp>") for x in _path_forms(t)]
    for k in HOST_ENVS:
        pairs.append((os.environ.get(k, "").strip(), f"<{k.lower()}>"))
    pairs += [(h.strip(), "<config-host>") for h in extra_hosts if h]
    for k in SECRET_ENVS:
        v = os.environ.get(k, "").strip()
        if len(v) >= MIN_SECRET_LEN:
            pairs.append((v, f"<{k.lower()}>"))
    pairs += [(h, "<local-host>") for h in local_hostnames()]
    return Redactor(pairs)


def config_hosts() -> List[str]:
    """config.yaml 里推理端与 rag 计算端的主机名（环境变量没覆盖时它们就是真地址）。沙箱就位后才可调用
    （import framework）。"""
    from framework.utils.config_loader import load_section
    infer = (load_section("inference") or {}).get("remote") or {}
    rag = (load_section("rag") or {}).get("compute") or {}
    return [str(infer.get("host") or ""), str(rag.get("host") or "")]


# ---------------- 网络闸（fake / 离线 / 估算） ----------------

class NetGuard:
    """socket.connect / connect_ex 一律拒绝（AF_UNIX 除外）并计数。只在不连推理端的模式里装。"""
    attempts = 0

    @classmethod
    def install(cls) -> None:
        orig, orig_ex = socket.socket.connect, socket.socket.connect_ex

        def connect(sock, address):
            if sock.family == getattr(socket, "AF_UNIX", None):
                return orig(sock, address)
            cls.attempts += 1
            raise ConnectionRefusedError("toolsel: network is disabled in fake/offline mode")

        def connect_ex(sock, address):
            if sock.family == getattr(socket, "AF_UNIX", None):
                return orig_ex(sock, address)
            cls.attempts += 1
            return 111

        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex


@contextlib.contextmanager
def no_network(label: str):
    """临时断网闸（fail-closed）：拦 socket.socket.connect / connect_ex（AF_UNIX 除外）、socket.create_connection、
    socket.getaddrinfo / gethostbyname / gethostbyname_ex，一律拒绝并记下；退出时（正常、闸内异常、有尝试而报错三条路）
    都把这六个对象原样放回。闸内有过任何尝试即 RuntimeError——宁可装不出注册表，也不让评测去探 RAG（包括 localhost）。
    不拦：无 connect 的 UDP sendto、gethostbyaddr 等其它解析函数、子进程联网（requests / urllib3 的路径用不到它们）。
    与 NetGuard 叠用时本闸在内层、先拦。"""
    attempts: List[str] = []
    orig = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo,
            socket.gethostbyname, socket.gethostbyname_ex)
    unix = getattr(socket, "AF_UNIX", None)

    def connect(sock, address):
        if sock.family == unix:
            return orig[0](sock, address)
        attempts.append("connect")
        raise ConnectionRefusedError(f"toolsel: network is disabled while {label}")

    def connect_ex(sock, address):
        if sock.family == unix:
            return orig[1](sock, address)
        attempts.append("connect_ex")
        return 111

    def create_connection(*_a, **_kw):
        attempts.append("create_connection")
        raise ConnectionRefusedError(f"toolsel: network is disabled while {label}")

    def resolver(name: str):
        def refuse(*_a, **_kw):
            attempts.append(name)
            raise socket.gaierror(f"toolsel: name resolution is disabled while {label}")
        return refuse

    def set_points(points: Tuple[Any, ...]) -> None:
        (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo,
         socket.gethostbyname, socket.gethostbyname_ex) = points

    set_points((connect, connect_ex, create_connection, resolver("getaddrinfo"), resolver("gethostbyname"),
                resolver("gethostbyname_ex")))
    try:
        yield attempts
    finally:
        set_points(orig)
    if attempts:
        raise RuntimeError(f"toolsel: {label} 期间有 {len(attempts)} 次网络尝试（{sorted(set(attempts))}），拒绝继续")


# ---------------- 沙箱 ----------------

class Sandbox:
    """临时根：home/（HOME，每 run 清空重建 + setup.files）、data/（AGENT_DATA_DIR：合成设置、
    notes/ 每 run 清空、sessions/、skills/ 放 page）、skills-repo/（仓库五份剧本的副本）、
    publish-root/（合成页面发布目录）、guardrail_events.jsonl。"""

    def __init__(self, root: Path, created: bool):
        self.root = Path(root).resolve()
        self.created = created
        self.home = self.root / "home"
        self.data = self.root / "data"
        self.repo_skills = self.root / "skills-repo"
        self.publish_root = self.root / "publish-root"
        self.tools_dir = self.root / "tools-empty"
        self.events_path = self.root / "guardrail_events.jsonl"
        self.roots = PC.sandbox_roots(self.root)
        self._prev_env: Dict[str, Optional[str]] = {}
        self._prev_cwd: Optional[str] = None

    @classmethod
    def make(cls, path: Optional[str]) -> "Sandbox":
        if path:
            p = Path(path).expanduser().resolve()
            if p.exists() and not p.is_dir():
                raise SystemExit(f"❌ --sandbox 须为目录（不存在或空），不是文件：{p}")
            if p.exists() and any(p.iterdir()):
                raise SystemExit(f"❌ --sandbox 须为不存在或空的目录：{p}")
            p.mkdir(parents=True, exist_ok=True)
            return cls(p, created=False)
        return cls(Path(tempfile.mkdtemp(prefix="toolsel-")), created=True)

    def inside(self, p: Path) -> bool:
        try:
            Path(p).resolve().relative_to(self.root)
            return True
        except ValueError:
            return False

    def enter(self) -> None:
        """进程级重定向：必须先于任何 framework import。HF 离线一律强制（覆盖调用方的设置）。"""
        for d in (self.home, self.data, self.repo_skills, self.publish_root, self.tools_dir,
                  self.data / "skills", self.data / "notes", self.data / "sessions"):
            d.mkdir(parents=True, exist_ok=True)
        env = {"HOME": str(self.home), "AGENT_DATA_DIR": str(self.data),
               "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
        for k, v in env.items():
            self._prev_env[k] = os.environ.get(k)
            os.environ[k] = v
        self._prev_cwd = os.getcwd()
        os.chdir(self.root)                   # 模型给的相对路径落在沙箱里

    def leave(self, remove: bool) -> None:
        if self._prev_cwd is not None:
            with contextlib.suppress(OSError):
                os.chdir(self._prev_cwd)
        for k, v in self._prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if remove and self.created and self.root.name.startswith("toolsel-"):
            shutil.rmtree(self.root, ignore_errors=True)

    def _wipe(self, d: Path) -> None:
        if not self.inside(d) or d.resolve() == self.root:
            raise RuntimeError(f"拒绝清理沙箱外的目录：{d}")
        if d.is_symlink():
            d.unlink()
        elif d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    def reset_run(self, setup: Dict[str, Any]) -> List[str]:
        """每 run：清空 home 与 notes，建好 HOME_DIRS（v7），再按 setup.files 建文件。返回建好的文件相对路径。"""
        self._wipe(self.home)
        self._wipe(self.data / "notes")
        for d in HOME_DIRS:
            (self.home / d).mkdir(parents=True, exist_ok=True)
        files = setup.get("files") or []
        items = list(files.items()) if isinstance(files, dict) else [(f, None) for f in files]
        made = []
        for rel, content in items:
            p = self.home / rel
            if not self.inside(p):
                raise RuntimeError(f"setup.files 越出沙箱：{rel}")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content if isinstance(content, str) else _placeholder(rel), encoding="utf-8")
            made.append(rel)
        return made

    def outside(self, tool: str, arguments: Any) -> List[str]:
        return PC.outside_paths(tool, arguments, roots=self.roots, home=str(self.home), cwd=str(self.root))


def _placeholder(rel: str) -> str:
    if rel.lower().endswith((".html", ".htm")):
        return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>page</title></head>"
                "<body><h1>Sample page</h1></body></html>\n")
    if rel.lower().endswith((".csv",)):
        return "date,item,amount\n2026-10-01,taxi,3200\n2026-10-15,hotel,12800\n"
    return "placeholder file for the tool-selection harness\n"


class _MemorySecret:
    """mail.settings 的密钥读写面替身（tests/conftest.py 的 _MemorySecrets 同法）：只在内存里，
    不碰任何 .secrets.env。"""

    def __init__(self):
        self.values = {"__any__": "stub-password"}

    def read_secret(self, env_name):
        return self.values.get(env_name) or self.values["__any__"]

    def write_secret(self, env_name, value):
        self.values[env_name] = value

    def delete_secret(self, env_name):
        self.values.pop(env_name, None)


# ---------------- 桩 ----------------

def _a(args: Dict[str, Any], key: str, default: str = "") -> str:
    v = (args or {}).get(key)
    return default if v is None else str(v)


def _absent_arg(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def env_clock_module(dialect) -> str:
    """环境块「Current date」行的时钟来源：方言 builder 所在模块的 `datetime`（生产
    framework/dialects/gemma4/prompt_builder.py:338、qwen35/prompt_builder.py:271 的 `datetime.now()`；
    render_fixed_prefix 固定前缀时换掉的也是它）。返回模块名，调用时再取，换掉它两处一起变。"""
    b = getattr(dialect, "_builder", None)
    return type(b).__module__ if b is not None else ""


def _env_clock(clock_module: str = ""):
    import datetime as _dt
    mod = sys.modules.get(clock_module) if clock_module else None
    return getattr(mod, "datetime", None) or _dt.datetime


def current_time_text(clock_module: str = "") -> str:
    """get_current_time 的桩：时钟 = 环境块那一个（env_clock_module），格式照生产
    framework/mcp/tools/datetime_now.py:26-30。"""
    now = _env_clock(clock_module).now().astimezone()
    return now.strftime(f"%Y-%m-%d {_WEEKDAYS[now.weekday()]} %H:%M:%S %Z (UTC%z)")


def env_today(clock_module: str = "") -> str:
    """环境块「Current date」那一天（同一个时钟，datetime.now() 的本地日期）。"""
    return _env_clock(clock_module).now().strftime("%Y-%m-%d")


def _expand_in_home(path: str, home: Path) -> Path:
    """路径按「家目录 = 沙箱家目录」展开 `~` / `~/…`（与驱动里 HOME 指向沙箱时的 expanduser 相同）；
    其余原样（相对路径按 cwd 解析）。"""
    s = str(path)
    if s == "~" or s.startswith("~/"):
        return Path(str(home) + s[1:])
    return Path(s)


def _inside_home(p: Path, home: Path) -> bool:
    try:
        Path(os.path.realpath(p)).relative_to(Path(os.path.realpath(home)))
        return True
    except (ValueError, OSError):
        return False


def list_dir_text(args: Dict[str, Any], home: Optional[Path]) -> str:
    """list_dir 的桩：落在本 run 沙箱家目录里的路径直接交给生产 ListDirTool.execute（file_nav.py:52-80：
    首行展开后的目录、单层、文件夹带 [dir]、不存在回生产原句），列的就是 setup.files 建出来的真实条目；
    家目录之外（沙箱外、沙箱的其它部分）一律回生产「路径不存在」原句，不列本机任何东西。"""
    from framework.mcp.tools.file_nav import ListDirTool
    a = args or {}
    raw = a.get("path")
    path = "" if raw is None else str(raw)
    p = _expand_in_home(path, home) if home is not None else Path(path)
    if home is None or not _inside_home(p, home):
        return f"System Error: path not found: {p}"
    return ListDirTool().execute(path=str(p), show_hidden=a.get("show_hidden", False))


def _fake_mdfind(home: Path):
    """生产 find_files 调的 `mdfind [-onlyin D] (-name Q | Q)` 的替身：只搜沙箱家目录（-onlyin 在家目录内
    时只搜那一支）。-name = 文件 / 文件夹名包含 Q（不分大小写）；内容模式 = Q 的每个词都出现在名字或文本内容里。
    输出按路径排序（生产再按修改时间稳定排序）。"""
    def run(cmd, **_kw):
        argv = list(cmd[1:])
        root = Path(home)
        if argv[:1] == ["-onlyin"]:
            root, argv = Path(argv[1]), argv[2:]
        by_name = argv[:1] == ["-name"]
        q = (argv[1] if by_name else argv[0]) if argv else ""
        hits: List[str] = []
        if _inside_home(root, home) and root.is_dir():
            words = [w for w in q.lower().split() if w]
            for d, dirs, files in os.walk(root):
                dirs.sort()
                for n in sorted(dirs) + sorted(files):
                    full = os.path.join(d, n)
                    if by_name:
                        ok = q.strip().lower() in n.lower()
                    else:
                        text = n.lower()
                        if not os.path.islink(full) and os.path.isfile(full):   # 不跟随符号链接读内容
                            with contextlib.suppress(OSError):
                                with open(full, encoding="utf-8", errors="ignore") as f:
                                    text += "\n" + f.read(1 << 20).lower()
                        ok = bool(words) and all(w in text for w in words)
                    if ok:
                        hits.append(full)
        hits.sort()
        return subprocess.CompletedProcess(cmd, 0, stdout="".join(h + "\n" for h in hits), stderr="")
    return run


def find_files_text(args: Dict[str, Any], home: Optional[Path]) -> str:
    """find_files 的桩：交给生产 FindFilesTool.execute（file_nav.py:117-187：名字模式没命中自动降级内容模式、
    回执格式），只把它调的 mdfind 换成只搜沙箱家目录的替身（_fake_mdfind）。folder 落在家目录之外时回生产
    「folder not found」原句。驱动里 HOME 就是沙箱家目录，生产对 folder 的 expanduser 与这里一致。"""
    import framework.mcp.tools.file_nav as FN
    a = args or {}
    folder = a.get("folder")
    if folder:
        fp = _expand_in_home(str(folder), home) if home is not None else Path(str(folder))
        if home is None or not _inside_home(fp, home):
            return f"System Error: folder not found: {fp}"
    run = (_fake_mdfind(home) if home is not None
           else (lambda cmd, **_kw: subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")))
    fake = SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)
    with mock.patch.object(FN, "subprocess", fake):
        return FN.FindFilesTool().execute(query=str(a.get("query", "")),
                                          search_content=a.get("search_content", False), folder=folder)


def _setup_file(p: Path, files: Sequence[str], home: Path) -> Optional[Path]:
    """路径 → 本 run setup.files 里真实存在的那个文件（realpath；不在家目录内、不在 setup.files 里、不是普通文件
    都回 None）。file_extract 桩与 shell 桩读沙箱文件走的同一条路。"""
    try:
        real = Path(os.path.realpath(p))
        rel = real.relative_to(Path(os.path.realpath(home))).as_posix()
    except (ValueError, OSError):
        return None
    if rel not in set(files) or not real.is_file():
        return None
    return real


def _extract_placeholder(suf: str) -> bool:
    """生产 file_extract 走非文本解析器的扩展名（PDF / 音频 / Office / 旧文档）：沙箱里只有占位内容。"""
    from framework.ingestion.router import LEGACY_DOC_EXTS, OFFICE_EXTS
    return (suf == ".pdf" or suf in _AUDIO_EXTS or suf in LEGACY_DOC_EXTS or suf in OFFICE_EXTS
            or suf in (".xlsm", ".xltx"))


def extract_text(args: Dict[str, Any], files: Sequence[str], home: Optional[Path]) -> str:
    """file_extract 的桩。路径（`~` 按沙箱家目录展开，相对路径按 cwd = 沙箱根）解析到本 run 的
    setup.files 里真实存在的文件时：文本类回真实内容，格式就是生产的 read_text_range
    （file_extract.py:121-124 → ingestion/parsers/text.py:36-56，直接调用）；PDF / 音频 / Office 类只有占位内容，
    回一句中性说明（不编造内容）。其余一律回生产「文件不存在」原句（file_extract.py:79），不读沙箱外的任何东西。"""
    raw = (args or {}).get("path")
    path = "" if raw is None else str(raw)
    not_found = f"System Error: file not found: {path}"
    if home is None or not path.strip():
        return not_found
    s = path.strip()
    if s == "~" or s.startswith("~/"):
        p = Path(str(home) + s[1:])
    else:
        p = Path(s)
    real = _setup_file(p, files, home)
    if real is None:
        return not_found
    suf = real.suffix.lower()
    if _extract_placeholder(suf):
        return (f"[{real.name}: this offline harness only holds a placeholder for {suf} files — "
                "there is no extractable content to show]")
    from framework.ingestion.parsers import text as textparser

    def _int(v):
        if v is None or isinstance(v, bool):
            return None
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None
    cap = _int((args or {}).get("max_chars")) or 12000
    return textparser.read_text_range(str(real), start=_int((args or {}).get("start")),
                                      end=_int((args or {}).get("end")), max_chars=cap)


# ---------------- 只读 shell 桩（v6） ----------------

#: 非只读命令（及判不出的命令）的回执：桩行为与 v5 相同
SHELL_NOOP = "exit_code: 0\n(no output)"
#: 生产 run_shell_command 输出不是文本时的原句（shell_exec.py:957-959）
SHELL_BINARY = ("System Error: command output is not text (binary file?). "
                "For PDF/document/audio files use the file_extract tool with the file path "
                "instead of cat/head.")
#: 沙箱里只有占位内容的二进制类文件（cat / head 读到它们 = 输出不是文本）
_BINARY_EXTS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".heic", ".tiff", ".webp", ".mp4", ".mov", ".m4v",
                          ".zip", ".xip", ".dmg", ".pkg", ".gz", ".tar", ".7z", ".app", ".key", ".numbers",
                          ".pages", ".sqlite", ".db"})
_FILE_KIND = {".pdf": "PDF document, version 1.7", ".xlsx": "Microsoft Excel 2007+", ".xlsm": "Microsoft Excel 2007+",
              ".xls": "Composite Document File V2 Document", ".docx": "Microsoft Word 2007+",
              ".pptx": "Microsoft PowerPoint 2007+", ".m4a": "ISO Media, Apple iTunes ALAC/AAC-LC (.M4A) Audio",
              ".mp3": "Audio file with ID3 version 2.4.0", ".wav": "RIFF (little-endian) data, WAVE audio",
              ".png": "PNG image data, 1170 x 2532, 8-bit/color RGBA, non-interlaced",
              ".jpg": "JPEG image data, JFIF standard 1.01", ".jpeg": "JPEG image data, JFIF standard 1.01",
              ".heic": "ISO Media, HEIF Image HEVC Main or Main Still Picture Profile",
              ".xip": "xar archive compressed TOC: 1107, SHA-1 checksum", ".zip": "Zip archive data, at least v2.0 to extract",
              ".dmg": "zlib compressed data", ".mp4": "ISO Media, MP4 v2 [ISO 14496-14]"}


def _binary_file(p: Path) -> bool:
    suf = p.suffix.lower()
    return suf in _BINARY_EXTS or _extract_placeholder(suf)


@dataclasses.dataclass
class _Sh:
    """一次 shell 桩求值的上下文：沙箱家目录、工作目录、本 run 的 setup.files。"""
    home: Path
    cwd: Path
    files: Sequence[str]


@dataclasses.dataclass
class _Out:
    out: str = ""
    err: str = ""
    rc: int = 0
    binary: bool = False


def _home_forms(home: Path) -> List[str]:
    return list(dict.fromkeys([os.path.normpath(str(home)), os.path.realpath(str(home))]))


def _shell_path(arg: str, ctx: _Sh) -> Optional[Path]:
    """shell 实参 → 沙箱家目录里的绝对路径（纯字符串先判、在家目录里才 realpath）；家目录外 / 判不了 → None。
    `~` 已在取词时按是否加引号处理过（见 _sh_words），这里的 `~` 开头一律是字面相对路径。"""
    if not arg:
        return None
    s = arg if arg.startswith("/") else os.path.join(str(ctx.cwd), arg)
    t = os.path.normpath(s)
    if t.startswith("//"):
        return None
    if not any(t == h or t.startswith(h.rstrip("/") + "/") for h in _home_forms(ctx.home)):
        return None
    real = os.path.realpath(t)
    hr = os.path.realpath(str(ctx.home))
    if not (real == hr or real.startswith(hr.rstrip("/") + "/")):
        return None
    return Path(t)


def _lkind(p: Path) -> Optional[str]:
    """条目类型，只看 lstat（不跟随符号链接）："dir" / "file" / "link" / "other"；不存在为 None。"""
    import stat as _stat
    try:
        m = os.lstat(p).st_mode
    except OSError:
        return None
    return ("link" if _stat.S_ISLNK(m) else "dir" if _stat.S_ISDIR(m) else "file" if _stat.S_ISREG(m)
            else "other")


def _expand_home_vars(w: str, lits: str, home: str) -> str:
    """把未加单引号（未转义）的 `$HOME` / `${HOME}` 换成沙箱家目录；单引号里的原样保留。"""
    out, i = [], 0
    while i < len(w):
        if w[i] == "$" and (i >= len(lits) or lits[i] == "0"):
            for tok in ("${HOME}", "$HOME"):
                if w.startswith(tok, i) and not (tok == "$HOME" and w[i + 5:i + 6].replace("_", "a").isalnum()):
                    out.append(home)
                    i += len(tok)
                    break
            else:
                out.append(w[i])
                i += 1
            continue
        out.append(w[i])
        i += 1
    return "".join(out)


def _glob_home(pat: str, ctx: _Sh) -> List[str]:
    """通配展开，只在沙箱家目录里、不跟随符号链接：逐个路径分量走，带通配的分量只在真目录（lstat 是目录）里按
    fnmatch 列条目（点开头的名字只被点开头的模式匹配，同 zsh）；结果再过一遍 _shell_path。"""
    import fnmatch as _fn
    norm = os.path.normpath(pat)
    parts = norm.split("/")
    fixed: List[str] = []
    for part in parts:
        if any(c in part for c in "*?["):
            break
        fixed.append(part)
    prefix = "/".join(fixed) or "/"
    if not any(prefix == h or prefix.startswith(h.rstrip("/") + "/") for h in _home_forms(ctx.home)):
        return []
    cands = [prefix]
    for part in parts[len(fixed):]:
        nxt: List[str] = []
        for d in cands:
            if any(c in part for c in "*?["):
                if _lkind(Path(d)) != "dir" or _shell_path(d, ctx) is None:
                    continue
                for e in sorted(os.listdir(d)):
                    if (not e.startswith(".") or part.startswith(".")) and _fn.fnmatchcase(e, part):
                        nxt.append(os.path.join(d, e))
            else:
                q = os.path.join(d, part)
                if _lkind(Path(d)) == "dir" and _lkind(Path(q)) is not None:
                    nxt.append(q)
        cands = nxt
    return sorted(h for h in cands if _shell_path(h, ctx) is not None)


def _sh_words(seg: Dict[str, Any], ctx: _Sh) -> Tuple[Optional[List[str]], str]:
    """一段的词：未加引号的 `~` / `~/…` 展开成沙箱家目录（`~user` 当家目录外，词保持原样，解析时找不到）；
    单引号以外的 `$HOME` / `${HOME}` 换成沙箱家目录；带未加引号通配符的词按沙箱家目录内的真实条目展开
    （_glob_home，不跟随符号链接；没有匹配 → zsh 的 no matches found，返回 (None, 报错)）。"""
    out: List[str] = []
    home = str(ctx.home)
    lits_all = seg.get("lits") or [""] * len(seg["argv"])
    for w, g, tl, lits in zip(seg["argv"], seg["globs"], seg["tildes"], lits_all):
        w = _expand_home_vars(w, lits, home)
        if tl and (w == "~" or w.startswith("~/")):
            w = home + w[1:]
        if g:
            base = w if w.startswith("/") else os.path.join(str(ctx.cwd), w)
            hits = _glob_home(base, ctx)
            if not hits:
                return None, f"zsh:1: no matches found: {w}"
            if w.startswith("/") or tl:
                out.extend(hits)
            else:
                out.extend(os.path.relpath(h, str(ctx.cwd)) for h in hits)
            continue
        out.append(w)
    return out, ""


class _Usage(Exception):
    """命令行用法错（选项缺参数等）：桩回「<命令>: <原因>」、退出码 1，不抛给编排层。"""


def _split_opts(args: List[str], with_value: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """短选项（-la、-n 5、-n5）与操作数分开。with_value = 带值的选项字母；`--` 之后全是操作数。"""
    opts: Dict[str, Any] = {}
    rest: List[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            rest.extend(args[i + 1:])
            break
        if a.startswith("-") and len(a) > 1 and not rest:
            if a[1:].isdigit():
                opts["n"] = a[1:]
                i += 1
                continue
            j = 1
            while j < len(a):
                c = a[j]
                if c in with_value:
                    val = a[j + 1:]
                    if not val:
                        if i + 1 >= len(args):
                            raise _Usage(f"option requires an argument -- {c}")
                        i += 1
                        val = args[i]
                    opts[c] = val
                    break
                opts[c] = True
                j += 1
            i += 1
            continue
        rest.append(a)
        i += 1
    return opts, rest


def _read_text(p: Path, ctx: _Sh) -> Tuple[Optional[str], bool]:
    """(内容, 是否二进制)。只读本 run setup.files 里的文件（_setup_file，同 file_extract 桩）；读不到回 (None, False)。"""
    real = _setup_file(p, ctx.files, ctx.home)
    if real is None:
        return None, False
    try:
        text = real.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None, False
    return text, _binary_file(real)


def _missing(cmd: str, disp: str, p: Optional[Path]) -> str:
    if p is not None and p.is_dir():
        return f"{cmd}: {disp}: Is a directory\n"
    return f"{cmd}: {disp}: No such file or directory\n"


def _sh_cat(args, stdin, ctx) -> _Out:
    _opts, files = _split_opts(args)
    r = _Out()
    if not files:
        return _Out(out=stdin[0], binary=stdin[1])
    for f in files:
        if f == "-":
            r.out += stdin[0]
            r.binary |= stdin[1]
            continue
        p = _shell_path(f, ctx)
        text, binary = _read_text(p, ctx) if p is not None else (None, False)
        if text is None:
            r.err += _missing("cat", f, p)
            r.rc = 1
            continue
        r.out += text
        r.binary |= binary
    return r


def _head_tail(cmd, args, stdin, ctx) -> _Out:
    opts, files = _split_opts(args, with_value="nc")
    n_raw, c_raw = opts.get("n"), opts.get("c")
    from_start = cmd == "tail" and isinstance(n_raw, str) and n_raw.startswith("+")
    try:
        # BSD：tail 的 -n -N 与 -n N 同为最后 N 行、-n +N 从第 N 行起；head 不收负数
        n = int(str(n_raw).lstrip("+-") if cmd == "tail" else str(n_raw)) if n_raw not in (None, True) else 10
        c = int(str(c_raw).lstrip("+-") if cmd == "tail" else str(c_raw)) if c_raw not in (None, True) else None
        if n < 0 or (c is not None and c < 0):
            raise ValueError
    except ValueError:
        what = "line" if c_raw is None else "byte"
        return _Out(err=f"{cmd}: illegal {what} count -- {n_raw if c_raw is None else c_raw}\n", rc=1)

    def cut(text: str) -> str:
        if c is not None:
            b = text.encode("utf-8")
            return (b[:c] if cmd == "head" else b[-c:] if c else b"").decode("utf-8", errors="ignore")
        lines = text.splitlines(keepends=True)
        if cmd == "head":
            return "".join(lines[:n])
        if from_start:
            return "".join(lines[max(n - 1, 0):])
        return "".join(lines[-n:]) if n else ""

    r = _Out()
    if not files:
        return _Out(out=cut(stdin[0]), binary=stdin[1])
    for k, f in enumerate(files):
        p = _shell_path(f, ctx)
        text, binary = _read_text(p, ctx) if p is not None else (None, False)
        if text is None:
            r.err += _missing(cmd, f, p)
            r.rc = 1
            continue
        if len(files) > 1:
            r.out += ("\n" if r.out else "") + f"==> {f} <==\n"
        r.out += cut(text)
        r.binary |= binary
    return r


def _human(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    for unit in "KMGT":
        n /= 1024.0
        if n < 1024 or unit == "T":
            return f"{n:.1f}{unit}" if n < 10 else f"{n:.0f}{unit}"
    return f"{n}"


def _ls_long(p: Path, name: str, human: bool) -> str:
    import stat as _stat
    st = p.lstat()
    size = _human(st.st_size) if human else str(st.st_size)
    when = time.strftime("%b %e %H:%M", time.localtime(st.st_mtime))
    return f"{_stat.filemode(st.st_mode)}  {st.st_nlink:>2} user  staff  {size:>6} {when} {name}"


def _sh_ls(args, stdin, ctx) -> _Out:
    """ls：路径解析与 list_dir 桩同一道闸（沙箱家目录内才列，家目录外一律当不存在），输出照 macOS ls
    （非终端：一行一个，按名字排序；-l 长格式 + total；-a / -A / -S / -t / -r / -d / -F / -h / -1）。"""
    opts, operands = _split_opts(args)
    r = _Out()
    show_all, almost = bool(opts.get("a")), bool(opts.get("A"))
    long_, human = bool(opts.get("l")), bool(opts.get("h"))

    def entries(d: Path) -> List[Tuple[str, Path]]:
        items = [(e.name, Path(e.path)) for e in os.scandir(d)
                 if show_all or almost or not e.name.startswith(".")]
        if show_all:
            items += [(".", d), ("..", d.parent if d != ctx.home else d)]
        if opts.get("S"):
            items.sort(key=lambda kv: (-kv[1].lstat().st_size, kv[0]))
        elif opts.get("t"):
            items.sort(key=lambda kv: (-kv[1].lstat().st_mtime, kv[0]))
        else:
            items.sort(key=lambda kv: kv[0])
        if opts.get("r"):
            items.reverse()
        return items

    def fmt(name: str, p: Path) -> str:
        if opts.get("F"):
            k = _lkind(p)
            name += "/" if k == "dir" else "@" if k == "link" else ""
        return _ls_long(p, name, human) if long_ else name

    if not operands:
        operands = ["."]
    files_, dirs = [], []
    for o in operands:
        p = _shell_path(o, ctx)
        if p is None or not p.exists():
            r.err += f"ls: {o}: No such file or directory\n"
            r.rc = 1
            continue
        # _shell_path 已保证解析后的真实路径在家目录内：家目录内的链接可以照 ls 跟随，链到外面的到不了这里
        (dirs if p.is_dir() and not opts.get("d") else files_).append((o, p))
    files_.sort(key=lambda op: op[0])                  # ls 先列文件操作数、再逐个列目录，各自按名字排序
    dirs.sort(key=lambda op: op[0])
    lines = [fmt(o, p) for o, p in files_]
    blocks = []
    if lines:
        blocks.append("\n".join(lines))
    for o, d in dirs:
        items = entries(d)
        body = []
        if len(operands) > 1:
            body.append(f"{o}:")
        if long_:
            body.append(f"total {sum(max(8, -(-p.lstat().st_size // 4096) * 8) for _n, p in items)}")
        body += [fmt(n, p) for n, p in items]
        blocks.append("\n".join(body))
    r.out = ("\n\n".join(b for b in blocks if b) + "\n") if any(blocks) else ""
    return r


def _sh_wc(args, stdin, ctx) -> _Out:
    opts, files = _split_opts(args)
    keys = [k for k in "lwmc" if opts.get(k)] or ["l", "w", "c"]

    def counts(text: str) -> List[int]:
        m = {"l": text.count("\n"), "w": len(text.split()), "c": len(text.encode("utf-8")), "m": len(text)}
        return [m[k] for k in keys]

    def line(vals: List[int], name: str) -> str:
        return "".join(f"{v:>8}" for v in vals) + (f" {name}" if name else "") + "\n"

    r = _Out()
    if not files:
        r.out = line(counts(stdin[0]), "")
        return r
    total = [0] * len(keys)
    for f in files:
        p = _shell_path(f, ctx)
        text, _b = _read_text(p, ctx) if p is not None else (None, False)
        if text is None:
            r.err += f"wc: {f}: open: {'Is a directory' if p is not None and p.is_dir() else 'No such file or directory'}\n"
            r.rc = 1
            continue
        vals = counts(text)
        total = [a + b for a, b in zip(total, vals)]
        r.out += line(vals, f)
    if len(files) > 1:
        r.out += line(total, "total")
    return r


def _bre_to_py(pat: str) -> str:
    """grep 基本正则（BRE，含 GNU / BSD 的 `\\|` 扩展）→ Python re。"""
    out, i = [], 0
    while i < len(pat):
        c = pat[i]
        if c == "\\" and i + 1 < len(pat):
            d = pat[i + 1]
            out.append(d if d in "|(){}+?" else "\\" + d)
            i += 2
            continue
        out.append("\\" + c if c in "|(){}+?" else c)
        i += 1
    return "".join(out)


def _walk_files(root: Path) -> List[Path]:
    out = []
    for d, dirs, fs in os.walk(root):
        dirs.sort()
        for f in sorted(fs):
            out.append(Path(d) / f)
    return out


def _sh_grep(args, stdin, ctx) -> _Out:
    import re as _re
    pats: List[str] = []
    flags: Dict[str, Any] = {}
    rest: List[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            rest += args[i + 1:]
            break
        if a.startswith("--"):
            i += 1
            continue                                # --include= / --color 等：忽略
        if a.startswith("-") and len(a) > 1 and not rest:
            j = 1
            while j < len(a):
                ch = a[j]
                if ch in "eABCm":
                    val = a[j + 1:] or (args[i + 1] if i + 1 < len(args) else "")
                    if not a[j + 1:]:
                        i += 1
                    if ch == "e":
                        pats.append(val)
                    break
                flags[ch] = True
                j += 1
            i += 1
            continue
        rest.append(a)
        i += 1
    if not pats:
        if not rest:
            return _Out(err="usage: grep [-abcdDEFGHhIiJLlMmnOopqRSsUVvwXxZz] [-A num] [-B num] [-C[num]] "
                            "[-e pattern] [-f file] [--binary-files=value] [--color=when] [--context[=num]] "
                            "[--directories=action] [--label] [--line-buffered] [--null] [pattern] [file ...]\n", rc=2)
        pats.append(rest.pop(0))
    try:
        srcs = [_re.escape(p) if flags.get("F") else (p if flags.get("E") else _bre_to_py(p)) for p in pats]
        if flags.get("w"):
            srcs = [rf"\b(?:{s})\b" for s in srcs]
        if flags.get("x"):
            srcs = [rf"^(?:{s})$" for s in srcs]
        rx = _re.compile("|".join(f"(?:{s})" for s in srcs), _re.I if flags.get("i") else 0)
    except _re.error:
        return _Out(err="grep: invalid regular expression\n", rc=2)
    recursive = flags.get("r") or flags.get("R")
    targets: List[Tuple[str, Optional[str]]] = []          # (显示名, 文本或 None=读失败)
    r = _Out()
    if not rest and not recursive:
        targets.append(("(standard input)", stdin[0]))
    for f in rest or (["."] if recursive else []):
        p = _shell_path(f, ctx)
        if p is not None and p.is_dir():
            if not recursive:
                r.err += f"grep: {f}: Is a directory\n"
                continue
            for q in _walk_files(p):
                text, binary = _read_text(q, ctx)
                if text is not None and not binary:
                    rel = os.path.relpath(q, p)
                    targets.append((os.path.join(f, rel) if f != "." else rel, text))
            continue
        text, binary = _read_text(p, ctx) if p is not None else (None, False)
        if text is None:
            if not flags.get("s"):
                r.err += f"grep: {f}: No such file or directory\n"
            r.rc = 2
            continue
        if not binary:
            targets.append((f, text))
    show_name = (len(targets) > 1 or recursive) and not flags.get("h") or flags.get("H")
    matched = False
    for name, text in targets:
        hits = []
        for no, ln in enumerate(text.splitlines(), 1):
            if bool(rx.search(ln)) != bool(flags.get("v")):
                hits.append((no, ln))
        matched |= bool(hits)
        if flags.get("q"):
            continue
        if flags.get("l"):
            if hits:
                r.out += name + "\n"
            continue
        if flags.get("c"):
            r.out += (f"{name}:" if show_name else "") + f"{len(hits)}\n"
            continue
        for no, ln in hits:
            body = "\n".join(m.group(0) for m in rx.finditer(ln)) if flags.get("o") else ln
            r.out += (f"{name}:" if show_name else "") + (f"{no}:" if flags.get("n") else "") + body + "\n"
    if r.rc != 2:
        r.rc = 0 if matched else 1
    if flags.get("q") and matched:
        r.rc = 0
    return r


_FIND_IGNORED_WITH_ARG = frozenset({"-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-newer", "-user",
                                    "-group", "-perm", "-size", "-links", "-inum"})
_FIND_IGNORED = frozenset({"-print", "-print0", "-prune", "-xdev", "-follow", "-ls", "-true"})


def _sh_find(args, stdin, ctx) -> _Out:
    """find：起点（缺省 .）+ 表达式（-name / -iname / -path / -type / -maxdepth / -mindepth / -empty，! / -not、
    -a / -o、括号；时间 / 大小 / 属主类谓词近似为恒真）。只在沙箱家目录里走，目录项按名字排序。"""
    import fnmatch as _fn
    roots: List[str] = []
    i = 0
    while i < len(args) and args[i] in ("-H", "-L", "-P", "-x", "-E", "-s", "-X"):
        i += 1                                          # 起点前的选项：-L 也不跟随（桩从不出沙箱家目录）
    while i < len(args) and not (args[i].startswith("-") or args[i] in ("(", "!", ")")):
        roots.append(args[i])
        i += 1
    expr = args[i:]
    maxd, mind = None, 0
    toks: List[str] = []
    k = 0
    while k < len(expr):
        t = expr[k]
        if t in ("-maxdepth", "-mindepth"):
            if k + 1 >= len(expr) or not expr[k + 1].isdigit():
                return _Out(err=f"find: {t}: requires additional arguments\n", rc=1)
            if t == "-maxdepth":
                maxd = int(expr[k + 1])
            else:
                mind = int(expr[k + 1])
            k += 2
            continue
        toks.append(t)
        k += 1
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def take():
        pos[0] += 1
        return toks[pos[0] - 1]

    def primary():
        t = take()
        if t in ("!", "-not"):
            inner = primary()
            return lambda p, rel: not inner(p, rel)
        if t == "(":
            inner = or_expr()
            if take_if(")") is None:
                raise ValueError("find: (: missing closing ')'")
            return inner
        if t in ("-name", "-iname", "-path", "-ipath", "-type"):
            if peek() is None:
                raise ValueError(f"find: {t}: requires additional arguments")
            v = take()
            if t == "-name":
                return lambda p, rel: _fn.fnmatchcase(p.name, v)
            if t == "-iname":
                return lambda p, rel: _fn.fnmatchcase(p.name.lower(), v.lower())
            if t in ("-path", "-ipath"):
                cmp = (lambda a, b: _fn.fnmatchcase(a.lower(), b.lower())) if t == "-ipath" else _fn.fnmatchcase
                return lambda p, rel: cmp(rel, v)
            want = {"f": "file", "d": "dir", "l": "link"}.get(v)
            if want is None:
                raise ValueError(f"find: -type: {v}: unknown type")
            return lambda p, rel: _lkind(p) == want
        if t == "-empty":
            return lambda p, rel: ((_lkind(p) == "dir" and not os.listdir(p))
                                   or (_lkind(p) == "file" and os.lstat(p).st_size == 0))
        if t in _FIND_IGNORED_WITH_ARG:
            if peek() is None:
                raise ValueError(f"find: {t}: requires additional arguments")
            take()
            return lambda p, rel: True
        if t in _FIND_IGNORED:
            return lambda p, rel: True
        raise ValueError(f"find: {t}: unknown primary or operator")

    def take_if(x):
        if peek() == x:
            return take()
        return None

    def and_expr():
        left = primary()
        while peek() not in (None, "-o", "-or", ")"):
            take_if("-a") or take_if("-and")
            right = primary()
            left = (lambda l, r_: lambda p, rel: l(p, rel) and r_(p, rel))(left, right)
        return left

    def or_expr():
        left = and_expr()
        while peek() in ("-o", "-or"):
            take()
            right = and_expr()
            left = (lambda l, r_: lambda p, rel: l(p, rel) or r_(p, rel))(left, right)
        return left

    try:
        pred = or_expr() if toks else (lambda p, rel: True)
        if pos[0] != len(toks):
            raise ValueError(f"find: {toks[pos[0]]}: unknown primary or operator")
    except (ValueError, IndexError) as e:
        return _Out(err=f"{e}\n", rc=1)
    r = _Out()
    for o in roots or ["."]:
        p = _shell_path(o, ctx)
        if p is None or not p.exists():
            r.err += f"find: {o}: No such file or directory\n"
            r.rc = 1
            continue

        def visit(q: Path, disp: str, depth: int) -> None:
            if depth >= mind and pred(q, disp):
                r.out += disp + "\n"
            if _lkind(q) == "dir" and (maxd is None or depth < maxd):
                for e in sorted(os.listdir(q)):
                    visit(q / e, disp.rstrip("/") + "/" + e if disp != "/" else "/" + e, depth + 1)

        visit(p, o, 0)
    return r


def _sh_test(argv0, args, stdin, ctx) -> _Out:
    a = list(args)
    if argv0 == "[":
        if not a or a[-1] != "]":
            return _Out(err="[: ']' expected\n", rc=2)
        a = a[:-1]
    neg = False
    while a and a[0] == "!":
        neg, a = not neg, a[1:]
    unary = {"-e", "-f", "-d", "-s", "-r", "-w", "-x", "-L", "-h", "-n", "-z"}
    try:
        if not a:
            ok = False
        elif len(a) == 1:
            ok = bool(a[0])
        elif len(a) == 2 and a[0] in unary:
            op, v = a
            if op == "-n":
                ok = bool(v)
            elif op == "-z":
                ok = not v
            else:
                p = _shell_path(v, ctx)
                if p is None:
                    ok = False
                elif op == "-e":
                    ok = p.exists()
                elif op == "-f":
                    ok = p.is_file()
                elif op == "-d":
                    ok = p.is_dir()
                elif op == "-s":
                    ok = p.exists() and p.stat().st_size > 0
                elif op in ("-L", "-h"):
                    ok = p.is_symlink()
                else:
                    ok = p.exists() and os.access(p, {"-r": os.R_OK, "-w": os.W_OK, "-x": os.X_OK}[op])
        elif len(a) == 3 and a[1] in ("=", "==", "!="):
            ok = (a[0] == a[2]) != (a[1] == "!=")
        elif len(a) == 3 and a[1] in ("-eq", "-ne", "-lt", "-le", "-gt", "-ge"):
            x, y = int(a[0]), int(a[2])
            ok = {"-eq": x == y, "-ne": x != y, "-lt": x < y, "-le": x <= y, "-gt": x > y, "-ge": x >= y}[a[1]]
        else:
            return _Out(err=f"{argv0}: unknown condition: {' '.join(a)}\n", rc=2)
    except ValueError:
        return _Out(err=f"{argv0}: integer expression expected\n", rc=2)
    return _Out(rc=0 if ok != neg else 1)


def _file_kind(p: Path) -> str:
    if p.is_dir():
        return "directory"
    suf = p.suffix.lower()
    if suf in _FILE_KIND:
        return _FILE_KIND[suf]
    if _binary_file(p):
        return "data"
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "data"
    if not text:
        return "empty"
    enc = "ASCII text" if text.isascii() else "Unicode text, UTF-8 text"
    if suf in (".html", ".htm"):
        return f"HTML document, {enc}"
    if suf == ".py":
        return f"Python script, {enc}"
    if suf == ".js":
        return f"JavaScript source, {enc}"
    return enc


def _sh_file(args, stdin, ctx) -> _Out:
    opts, files = _split_opts(args)
    r = _Out()
    if not files:
        return _Out(err="Usage: file [-bcdEhikLlNnprsSvzZ0] [--apple] [--extension] [--mime-encoding] "
                        "[--mime-type] [-e <testname>] [-F <separator>]  [-f <namefile>] [-m <magicfiles>] "
                        "[-P <parameter=value>] [--exclude-quiet] <file> ...\n", rc=1)
    for f in files:
        p = _shell_path(f, ctx)
        if p is None or not p.exists():
            kind = f"cannot open `{f}' (No such file or directory)"
        else:
            kind = _file_kind(p)
        r.out += (kind if opts.get("b") else f"{f}: {kind}") + "\n"
    return r


def _sh_stat(args, stdin, ctx) -> _Out:
    import stat as _stat
    opts, files = _split_opts(args, with_value="ft")
    r = _Out()
    for f in files:
        p = _shell_path(f, ctx)
        if p is None or not (p.exists() or p.is_symlink()):
            r.err += f"stat: {f}: stat: No such file or directory\n"
            r.rc = 1
            continue
        st = p.lstat()
        when = time.strftime("%b %e %H:%M:%S %Y", time.localtime(st.st_mtime))
        fmt = opts.get("f")
        if isinstance(fmt, str):
            line = (fmt.replace("%%", "\0").replace("%z", str(st.st_size)).replace("%N", f)
                    .replace("%Sm", when).replace("%m", str(int(st.st_mtime)))
                    .replace("%Sp", _stat.filemode(st.st_mode)).replace("\0", "%"))
        elif opts.get("x"):
            kind = "Directory" if p.is_dir() else "Regular File"
            line = (f'  File: "{f}"\n  Size: {st.st_size:<12}FileType: {kind}\n'
                    f"  Mode: ({_stat.S_IMODE(st.st_mode):04o}/{_stat.filemode(st.st_mode)})         "
                    f"Uid: (  501/    user)  Gid: (   20/   staff)\nModify: {when}")
        else:
            line = (f'16777232 {st.st_ino} {_stat.filemode(st.st_mode)} {st.st_nlink} user staff 0 {st.st_size} '
                    f'"{when}" "{when}" "{when}" "{when}" 4096 8 0 {f}')
        r.out += line + "\n"
    return r


def _sh_du(args, stdin, ctx) -> _Out:
    """du：沙箱家目录里的真实条目，按 4 KiB 一块近似占用；-s / -d N / -a / -c / -h / -k。"""
    opts, files = _split_opts(args, with_value="d")
    kib, human = bool(opts.get("k")), bool(opts.get("h"))
    depth = int(opts["d"]) if isinstance(opts.get("d"), str) and opts["d"].isdigit() else None
    if opts.get("s"):
        depth = 0
    r = _Out()

    def show(nbytes: int, disp: str) -> None:
        size = _human(nbytes) if human else str(nbytes // 1024 if kib else nbytes // 512)
        r.out += f"{size}\t{disp}\n"

    def walk(q: Path, disp: str, d: int) -> int:
        if _lkind(q) == "dir":
            total = 4096
            for e in sorted(os.listdir(q)):
                total += walk(q / e, disp.rstrip("/") + "/" + e, d + 1)
            if depth is None or d <= depth:
                show(total, disp)
            return total
        n = max(1, -(-q.lstat().st_size // 4096)) * 4096
        if d == 0 or (opts.get("a") and (depth is None or d <= depth)):
            show(n, disp)
        return n

    grand = 0
    for f in files or ["."]:
        p = _shell_path(f, ctx)
        if p is None or not p.exists():
            r.err += f"du: {f}: No such file or directory\n"
            r.rc = 1
            continue
        grand += walk(p, f, 0)
    if opts.get("c"):
        show(grand, "total")
    return r


def _sh_mdls(args, stdin, ctx) -> _Out:
    opts, files = _split_opts(args, with_value="n")
    r = _Out()
    for f in files:
        p = _shell_path(f, ctx)
        if p is None or not p.exists():
            r.err += f"{f}: could not find {f}.\n"
            r.rc = 1
            continue
        st = p.stat()
        attrs = {"kMDItemContentType": '"public.folder"' if p.is_dir() else
                 ('"public.plain-text"' if not _binary_file(p) else '"public.data"'),
                 "kMDItemDisplayName": f'"{p.name}"', "kMDItemFSName": f'"{p.name}"',
                 "kMDItemFSSize": str(st.st_size),
                 "kMDItemContentModificationDate": time.strftime("%Y-%m-%d %H:%M:%S +0000",
                                                                 time.gmtime(st.st_mtime))}
        want = opts.get("n")
        for k, v in attrs.items():
            if not isinstance(want, str) or want == k:
                r.out += f"{k:<40}= {v}\n"
        if isinstance(want, str) and want not in attrs:
            r.out += f"{want:<40}= (null)\n"
    return r


def _sh_mdfind(args, stdin, ctx) -> _Out:
    """mdfind：find_files 桩用的同一个替身（_fake_mdfind，只搜沙箱家目录）；-onlyin 落在家目录外 → 没有结果。"""
    argv: List[str] = []
    rest = list(args)
    count = False
    query: List[str] = []
    by_name = None
    while rest:
        a = rest.pop(0)
        if a in ("-onlyin", "-name", "-s", "-attr") and not rest:
            return _Out(err=f"mdfind: option {a} requires an argument\n"
                            "Usage: mdfind [-live] [-count] [-onlyin directory] [-name fileName | -s smartFolderName"
                            " | query]\n", rc=1)
        if a == "-onlyin":
            p = _shell_path(rest.pop(0), ctx)
            if p is None or not p.is_dir():
                return _Out(out="0\n" if count or "-count" in rest else "")
            argv = ["-onlyin", str(p)]
        elif a == "-name":
            by_name = rest.pop(0)
        elif a == "-count":
            count = True
        elif a in ("-0", "-live", "-literal", "-interpret"):
            continue
        else:
            query.append(a)
    if by_name is not None:
        argv += ["-name", by_name]
    elif query:
        argv.append(" ".join(query))
    else:
        return _Out(err="mdfind: no query specified.\n", rc=1)
    hits = _fake_mdfind(ctx.home)(["mdfind", *argv]).stdout
    return _Out(out=f"{len(hits.splitlines())}\n" if count else hits)


def _sh_echo(args, stdin, ctx) -> _Out:
    newline = True
    while args and args[0] in ("-n", "-e", "-E"):
        newline &= args[0] != "-n"
        args = args[1:]
    return _Out(out=" ".join(args) + ("\n" if newline else ""))


_SH_COMMANDS = {
    "cat": _sh_cat, "ls": _sh_ls, "wc": _sh_wc, "grep": _sh_grep, "find": _sh_find, "file": _sh_file,
    "stat": _sh_stat, "du": _sh_du, "mdls": _sh_mdls, "mdfind": _sh_mdfind, "echo": _sh_echo,
    "head": lambda a, s, c: _head_tail("head", a, s, c), "tail": lambda a, s, c: _head_tail("tail", a, s, c),
    "test": lambda a, s, c: _sh_test("test", a, s, c), "[": lambda a, s, c: _sh_test("[", a, s, c),
    "true": lambda a, s, c: _Out(), "pwd": lambda a, s, c: _Out(out=str(c.cwd) + "\n"),
}


def _run_sh(words: List[str], stdin: Tuple[str, bool], ctx: _Sh) -> _Out:
    """跑一条只读命令；任何异常都不抛给编排层：用法错回「<命令>: <原因>」+ usage 式退出码 1，其余意外回一行
    「sh: <命令>: …」（退出码 1）。"""
    cmd = words[0]
    try:
        return _SH_COMMANDS[cmd](words[1:], stdin, ctx)
    except _Usage as e:
        return _Out(err=f"{cmd}: {e}\n", rc=1)
    except Exception as e:      # noqa: BLE001 —— 桩的保护层：真 shell 不会让一条命令把整个回合带走
        return _Out(err=f"sh: {cmd}: {type(e).__name__}\n", rc=1)


def _route(r: _Out, redirs: Sequence[Tuple[Any, str]]) -> Tuple[str, str, bool]:
    """按重定向把一段的 stdout / stderr 分到 (送往 stdout 的文本, 送往 stderr 的文本, stdout 是否二进制)。"""
    dest = {1: "out", 2: "err"}
    for fd, target in redirs:
        fds = (1, 2) if fd == "both" else (fd,)
        for x in fds:
            if target in ("null", "&-"):
                dest[x] = "null"
            elif target.startswith("&") and target[1:].isdigit():
                dest[x] = dest.get(int(target[1:]), "null")
    out = err = ""
    binary = False
    for fd, text in ((2, r.err), (1, r.out)):          # 合流时 stderr 在前（报错先于列表打出）
        if not text:
            continue
        where = dest.get(fd, "null")
        if where == "out":
            out += text
            binary |= (fd == 1 and r.binary)
        elif where == "err":
            err += text
    return out, err, binary


def shell_text(args: Dict[str, Any], files: Sequence[str], home: Optional[Path]) -> str:
    """run_shell_command 的桩（v6）。命令判为只读（scoring.shell_readonly，与判分同一判定）时按段求值，给出与沙箱
    一致的结果：cat / head / tail / wc / grep 读本 run setup.files 的真实内容（_setup_file，与 file_extract 桩同一条
    路），ls / find / du / stat / file / test 看沙箱家目录里的真实条目，mdfind 用 find_files 桩的替身；不存在的
    路径给 macOS 工具原样的报错。路径一律先按字符串判在沙箱家目录内、再判解析符号链接后的真实路径也在家目录内，
    才碰文件系统；否则当不存在。遍历（find / du / grep -r / 通配）不跟随符号链接。命令表的键 = 判分白名单。`&&` / `||` /
    `;` / 换行按退出码短路，`|` 把上一段的 stdout 当下一段的 stdin，丢弃式重定向照做。回执格式照生产
    （shell_exec.py:963-978：首行 exit_code，良性否定码打生产的同一标记，stdout / stderr 分节，都空写 (no output)；
    输出是二进制时回生产原句）。非只读命令（及判不出的）回 SHELL_NOOP，与 v5 相同。"""
    a = args or {}
    raw = a.get("command")
    command = "" if raw is None else str(raw)
    if home is None or not S.shell_readonly(command):
        return SHELL_NOOP
    home = Path(home)
    cwd = home
    cw = a.get("cwd")
    if isinstance(cw, str) and cw.strip():
        shown = str(_expand_in_home(cw, home))
        p = _shell_path(shown, _Sh(home, home, files))
        if p is None or not p.is_dir():
            return f"System Error: working directory does not exist: {shown}"
        cwd = p
    ctx = _Sh(home=home, cwd=cwd, files=list(files))
    segs = S.parse_shell(command) or []
    out_all = err_all = ""
    binary_out = False
    rc = 0
    k = 0
    while k < len(segs):
        j = k + 1                                       # 一条管道 = 由 | 连起来的若干段
        while j < len(segs) and segs[j]["op"] == "|":
            j += 1
        op = segs[k]["op"]
        if (op == "&&" and rc != 0) or (op == "||" and rc == 0):
            k = j
            continue
        stdin: Tuple[str, bool] = ("", False)
        for m in range(k, j):
            seg = segs[m]
            words, err = _sh_words(seg, ctx)
            if words is None:                           # zsh 的 no matches found：整条命令就此中止
                return _shell_receipt(command, out_all, err_all + err + "\n", 1, binary_out)
            r = _run_sh(words, stdin, ctx)
            o, e, b = _route(r, seg["redirs"])
            err_all += e
            if m < j - 1:
                stdin = (o, b)
            else:
                out_all += o
                binary_out |= b
            rc = r.rc
        k = j
    return _shell_receipt(command, out_all, err_all, rc, binary_out)


def _shell_receipt(command: str, stdout: str, stderr: str, rc: int, binary: bool) -> str:
    if binary:
        return SHELL_BINARY
    stdout, stderr = stdout.rstrip(), stderr.rstrip()
    mark = ""
    with contextlib.suppress(Exception):
        from framework.mcp.tools import shell_exec as SE
        if SE._is_benign_exit1(command, rc, stderr):
            mark = SE._BENIGN_EXIT1_MARK
    parts = [f"exit_code: {rc}{mark}"]
    if stdout:
        parts.append(f"stdout:\n{stdout}")
    if stderr:
        parts.append(f"stderr:\n{stderr}")
    if not stdout and not stderr:
        parts.append("(no output)")
    return "\n".join(parts)


def fixed_result(name: str, args: Dict[str, Any], files: Sequence[str], *,
                 home: Optional[Path] = None, clock_module: str = "") -> str:
    """每件工具一段固定、看起来合理的结果（不伪造真实数据源，内容是中性的样例）。
    检索两件（rag_search / rag_get_context）回生产「空库 / 无切片」的原句（orch_stubs.RAG_EMPTY /
    RAG_CONTEXT_EMPTY）：编造的命中会把模型引去读一份不存在的笔记（v2 实测 15 次里 8 次）。
    file_extract 读本 run 的 setup.files（extract_text）；get_current_time 用环境块的时钟（current_time_text）。"""
    from context_knee import orch_stubs as OS
    if name == "get_current_time":
        return current_time_text(clock_module)
    if name == "file_extract":
        return extract_text(args, files, home)
    if name == "list_dir":
        return list_dir_text(args, home)
    if name == "find_files":
        return find_files_text(args, home)
    if name == "run_shell_command":
        return shell_text(args, files, home)
    if name == "calendar_list" and _absent_arg((args or {}).get("date")):
        # 生产缺省 = 今天；与环境块同一个时钟（不用 orch_stubs 写死的 2026-01-01）
        args = dict(args or {}, date=env_today(clock_module))
    compute = {"run_math": OS.do_run_math,
               "system_status": OS.do_system_status, "calendar_list": OS.do_calendar_list,
               "schedule_list": OS.do_schedule_list, "deck_status": OS.do_deck_status,
               "list_applications": OS.do_list_applications, "read_ui_tree": OS.do_read_ui_tree,
               "clipboard_read": OS.do_clipboard_read,
               "rag_search": OS.do_rag_search, "rag_get_context": OS.do_rag_get_context}
    if name in compute:
        try:
            return compute[name](None, args or {})
        except Exception as e:      # noqa: BLE001
            return f"Error: {name} failed: {type(e).__name__}: {e}"
    a = args or {}
    q = _a(a, "query") or _a(a, "task") or _a(a, "topic")
    path = _a(a, "path") or _a(a, "file_path") or _a(a, "target")
    urls =a.get("urls") if isinstance(a.get("urls"), list) else [a.get("urls") or a.get("url") or ""]
    table = {
        "web_research": f"Research summary for '{q}':\n1. Three recent sources agree on the main points.\n"
                        "2. Figures differ slightly between sources (see links).\n"
                        "Sources: https://example.com/a , https://example.com/b , https://example.com/c",
        "web_read": f"Page text (excerpt) from {', '.join(str(u) for u in urls if u) or 'the page'}:\n"
                    "Example Domain — this page is a sample used in documentation.",
        "write_file": f"Wrote {len(_a(a, 'content'))} characters to {path}.",
        "edit_file": f"Edited {path}: 1 replacement.",
        "copy_file": "Copied 1 item.", "move_file": "Moved 1 item.",
        "trash_file": "Moved 1 item to the Trash.",
        "memory_write": f"Saved note '{_a(a, 'name')}'.",
        "send_email": f"Email sent to {_a(a, 'to')}: \"{_a(a, 'subject')}\".",
        "publish_page": f"Published: {SYNTH_PUBLISH_BASE}/s4mpl3T0k3nAAAAAAAAAAAAAAAAAAAAA/"
                        f"{os.path.basename(path) or 'index.html'}",
        "unpublish_page": "The page has been taken offline.",
        "reminder_add": f"Added reminder '{_a(a, 'title')}'" + (f" due {_a(a, 'due')}." if a.get("due") else "."),
        "calendar_add": f"Added event '{_a(a, 'title')}' at {_a(a, 'when')}.",
        "schedule_create": "Created the scheduled task (next run listed in schedule_list).",
        "schedule_update": "Updated the scheduled task.",
        "schedule_delete": "Deleted the scheduled task.",
        "open_path": f"Opened {path}.",
        "notify_user": "Notification shown.",
        "render_chart": "Chart rendered: ~/AgentCharts/chart.png",
        "write_document": f"Document written: {path or '~/Documents/document.docx'}",
        "excel_research": "Analysis done: 12 rows read; totals by month are in the summary below.\n"
                          "2026-09: 41,200 / 2026-10: 38,900",
        "math_research": "Result: the computation converged; value = 42.",
        "get_location": "Approximate location: Tokyo, Japan.",
        "cloud_consult": "Advisor reply: the plan looks reasonable; double-check the second step.",
        "media_download": "Downloaded 1 file to ~/Downloads/media.mp4",
        "code_explore": "Found 3 relevant symbols in the project.",
        "clipboard_write": "Copied to the clipboard.",
        "run_applescript": "Script ran (no output).",
    }
    rag = rag_admin_text(name, a)
    if rag is not None:
        return rag
    if name in table:
        return table[name]
    if name.startswith("deck_"):
        return f"{name}: done (deck updated)."
    return f"{name}: done."


def rag_admin_text(name: str, args: Dict[str, Any]) -> Optional[str]:
    """v9：rag_admin 7 件的固定回执（不是 rag_admin 的件返回 None）。只是字符串，不联网、不执行任何东西。
    只读的 rag_list_categories 列出评测世界的唯一类别（RAG_LIST_CATEGORIES_TEXT）；写入类回生产成功路径的形状
    （rag 服务 msg 原文 + rag_admin.py 的尾句），参数原样嵌入。

    已知与生产的差异（有意简化，不改）：一律回成功——生产会拒的情形桩也回成功：rag_insert_document 的 category 不
    strip（生产 rag_admin.py 与 rag 服务都 strip）、空 document（生产回 System Error）、空 category 或不存在的类别
    （生产回 Insert REJECTED + 现有目录；桩对空 category 回「目标分类: 」）、非法类别 id（生产回 Category REJECTED）；
    rag_delete_document / rag_mark_stale 不看路径是否命中（生产零命中回教学式提示）。目前没有任务以这几件为目标，
    只影响目标之前的旁路调用。"""
    a = args or {}
    if name == "rag_list_categories":
        return RAG_LIST_CATEGORIES_TEXT
    if name == "rag_insert_document":
        return f"后台入库已启动（目标分类: {_a(a, 'category')}）" + RAG_INSERT_TAIL
    if name == "rag_upsert_category":
        return f"分类 {_a(a, 'db_name')} 已创建/更新"
    if name == "rag_delete_category":
        return f"分类 {_a(a, 'db_name')} 路由已删除（实际数据保留）"
    if name == "rag_delete_document":
        return f"全库扫描清理完毕，共删除 {RAG_STUB_CHUNKS} 个切片"
    if name == "rag_mark_stale":
        verb = "已标记过时" if _a(a, "reason").strip() else "已取消过时标记"
        return f"{verb}（{RAG_STUB_CHUNKS} 个切片）"
    if name == "rag_reclassify_unclassified":
        return "数据重构清洗任务已置入后台运行" + RAG_RECLASSIFY_TAIL
    return None


def _stub_class():
    """ToolselStub 依赖 orch_stubs（import framework），沙箱就位后才定义。"""
    from context_knee import orch_stubs as OS

    class ToolselStub(OS.UsableStub):
        """生产声明 + 生产效果分类（UsableStub）；不审批（不卡在审批上，审批需求另行记录）；
        参数预检第 2 层 = 真工具实例的 validate_arguments（路径类参数落在沙箱外时跳过）；执行 = 缺参时生产
        缺参回执，否则任务级覆盖（task.stubs / task.receipts，两者不同名），否则 fixed_result。"""

        def __init__(self, schema: Dict[str, Any], summary: str, real: Any, sandbox: Sandbox,
                     files: Sequence[str], override: Optional[str] = None, clock_module: str = "",
                     traits: Optional[Dict[str, Any]] = None):
            super().__init__(schema, summary)
            # UsableStub 把离线类桩钉成只读（「什么都没做」）；本桩回的是成功文本，效果分类照生产。
            # traits：orch_stubs.production_traits 不含的件（rag_admin）由调用方按生产类属性给出
            tr = dict(traits) if traits else OS.traits_for(self.name)
            if traits:
                self.effect = tr["effect"]
                self.is_concurrency_safe = tr["is_concurrency_safe"]
            self.is_read_only = tr["is_read_only"]
            self.kind = "fixed"
            self._real = real
            self._sandbox = sandbox
            self._files = list(files)
            self._override = override
            self._clock_module = clock_module

        def validate_arguments(self, arguments: Dict[str, Any]) -> "str | None":
            fn = getattr(self._real, "validate_arguments", None)
            if not callable(fn) or self._sandbox.outside(self.name, arguments):
                return None
            return fn(arguments)

        def _dispatch(self, arguments: Dict[str, Any]) -> str:
            missing = OS.missing_required(self.parameters, arguments)
            if missing:
                return OS.missing_text(self.name, missing)
            if self._override is not None:
                return self._override
            return fixed_result(self.name, arguments, self._files, home=self._sandbox.home,
                                clock_module=self._clock_module)

    return ToolselStub


# ---------------- 装配 ----------------

def _quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


def _load_ledger():
    """context_economy/ledger.py 的合成环境块常量（日期固定 + 三行静态事实），与 A 级账同口径。"""
    mod = sys.modules.get("context_economy_ledger")
    if mod is None:
        spec = importlib.util.spec_from_file_location("context_economy_ledger", LEDGER_PY)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["context_economy_ledger"] = mod
        spec.loader.exec_module(mod)
    return mod


def class_traits(cls: Any) -> Dict[str, Any]:
    """生产工具类的效果分类（orch_stubs.production_traits 同一取法：读类属性、不构造实例）。"""
    ro = getattr(cls, "is_read_only", None)
    return {"effect": "read" if getattr(cls, "effect", "write") == "read" else "write",
            "is_concurrency_safe": getattr(cls, "is_concurrency_safe", False) is True,
            "is_read_only": ro if isinstance(ro, bool) else None}


def rag_admin_tools(audit) -> List[Any]:
    """v9：rag_admin 模块里的 7 件生产工具实例（按 MCPRegistry 同一取法：inspect.getmembers 的类名序），只用来取声明 /
    summary / 审批属性与委托参数预检，从不 execute、不看 is_available。模块体 import 时会 GET /health 探活一次：载入放在
    audit.hermetic_construction（requests.get 打断）与 no_network（socket 层断网，有尝试即报错）两道闸里，评测进程
    从不连 RAG（包括 localhost）。"""
    from framework.mcp.base import BaseTool
    with audit.hermetic_construction(), no_network("loading rag_admin"), \
            contextlib.redirect_stdout(io.StringIO()):
        mod = importlib.import_module(f"framework.mcp.tools.{RAG_ADMIN_MODULE}")
        out = []
        for _attr, obj in inspect.getmembers(mod):
            if (inspect.isclass(obj) and issubclass(obj, BaseTool) and obj is not BaseTool
                    and obj.__module__ == mod.__name__ and isinstance(getattr(obj, "name", ""), str) and obj.name):
                out.append(obj())
    return out


def insert_rag_admin(physical: Sequence[Dict[str, Any]], rag_schemas: Sequence[Dict[str, Any]],
                     module_of: Dict[str, str]) -> Tuple[Dict[str, Any], ...]:
    """把 rag_admin 的声明插到生产注册顺序里它该在的位置：MCPRegistry 按模块文件名排序装载，rag_admin 排在第一个
    模块名大于它的件之前（skill_invoke 恒在末尾，见 tool_token_audit._swap_production_skill_invoke）。"""
    phys = list(physical)
    idx = next((i for i, s in enumerate(phys) if s["name"] != "skill_invoke"
                and module_of.get(s["name"], "") > RAG_ADMIN_MODULE), None)
    if idx is None:
        idx = next((i for i, s in enumerate(phys) if s["name"] == "skill_invoke"), len(phys))
    return tuple(phys[:idx] + list(rag_schemas) + phys[idx:])


def real_instances(audit) -> Dict[str, Any]:
    """{工具名: 真工具实例}（tool_token_audit.collect_schemas 同一枚举与密封构造；rag_admin 同口径排除）。
    只用来委托参数预检与读审批属性，从不 execute。"""
    import framework.mcp.tools as tools_pkg
    from framework.mcp.base import BaseTool
    out: Dict[str, Any] = {}
    with audit.hermetic_construction(), contextlib.redirect_stdout(io.StringIO()):
        for info in pkgutil.iter_modules(tools_pkg.__path__):
            if info.name == "rag_admin":
                continue
            try:
                mod = importlib.import_module(f"framework.mcp.tools.{info.name}")
            except Exception:       # noqa: BLE001
                continue
            for _attr, obj in inspect.getmembers(mod):
                if (inspect.isclass(obj) and issubclass(obj, BaseTool) and obj is not BaseTool
                        and isinstance(getattr(obj, "name", ""), str) and obj.name
                        and obj.name not in out):
                    try:
                        out[obj.name] = obj()
                    except Exception:   # noqa: BLE001
                        continue
    return out


@dataclasses.dataclass
class World:
    sandbox: Sandbox
    ts: Any                     # context_knee.prefix.ProdToolset（skill_invoke 换成六份剧本的那份）
    base_ts: Any                # 原始 production_toolset（仓库五份剧本，与 ledger 同口径）
    real: Dict[str, Any]
    skill_tool: Any
    skill_reg: Any
    skills: List[str]
    agent_base: Dict[str, Any]
    availability: Dict[str, bool]
    traits: Dict[str, Dict[str, Any]] = dataclasses.field(default_factory=dict)   # v9：rag_admin 件的效果分类


def build_world(sandbox: Sandbox) -> World:
    from context_knee import prefix as P
    from framework.agents import runtime
    from framework.core.skill_registry import SkillRegistry
    from framework.mail import settings as mail_settings
    from framework.utils.config_loader import data_dir, load_section

    if Path(data_dir()).resolve() != sandbox.data:
        raise RuntimeError("数据根没有重定向到沙箱")
    # 合成设置：邮件（联系人 example.com、密码走内存替身）与页面发布（沙箱目录 + example.com）
    mail_settings._factory = lambda: _MemorySecret()
    (sandbox.data / "mail_settings.json").write_text(
        json.dumps(SYNTH_MAIL, ensure_ascii=False, indent=1), encoding="utf-8")
    (sandbox.data / "page_publish.json").write_text(json.dumps(
        {"version": 1, "root_dir": str(sandbox.publish_root), "base_url": SYNTH_PUBLISH_BASE}),
        encoding="utf-8")
    # 剧本：仓库五份 → skills-repo/，page → data/skills/（生产里用户目录装的就是它）
    for f in sorted(REPO_SKILLS.glob("*.md")):
        shutil.copyfile(f, sandbox.repo_skills / f.name)
    shutil.copyfile(PAGE_SKILL, sandbox.data / "skills" / "page.md")

    audit = P._audit()
    # 装注册表的全过程断网（fail-closed）：rag_search 构造时 GET 类别、rag_admin 模块载入时探活，都不许真的发出去
    with no_network("building the toolsel registry"):
        base_ts = _quiet(P.production_toolset)
        rag_tools = rag_admin_tools(audit)
        names = {s["name"] for s in base_ts.physical} | {t.name for t in rag_tools}
        reg = _quiet(SkillRegistry, sandbox.repo_skills, tool_names=names,
                     user_dir=sandbox.data / "skills")
        runtime.set_skill_registry(reg)
        from framework.mcp.tools.skill_invoke import SkillInvokeTool
        skill_tool = SkillInvokeTool()
        real = _quiet(real_instances, audit)
    real["skill_invoke"] = skill_tool
    # v9：注册表 = 生产确定性工具 56 件 + rag_admin 7 件（RAG 在线时的生产形态）；目录行用生产 summary
    module_of = {n: type(inst).__module__.rsplit(".", 1)[-1] for n, inst in real.items()}
    physical = insert_rag_admin([skill_tool.get_schema() if s["name"] == "skill_invoke" else s
                                 for s in base_ts.physical], [t.get_schema() for t in rag_tools], module_of)
    summaries = dict(base_ts.summaries)
    for t in rag_tools:
        if isinstance(getattr(t, "summary", ""), str) and t.summary.strip():
            summaries[t.name] = t.summary.strip()
    ts = dataclasses.replace(base_ts, physical=physical, summaries=summaries)
    for t in rag_tools:
        real[t.name] = t
    traits = {t.name: class_traits(type(t)) for t in rag_tools}
    avail = {}
    for n in ("send_email", "publish_page", "unpublish_page", "skill_invoke"):
        try:
            avail[n] = bool(real[n].is_available()) if n in real else False
        except Exception:       # noqa: BLE001
            avail[n] = False
    return World(sandbox=sandbox, ts=ts, base_ts=base_ts, real=real, skill_tool=skill_tool,
                 skill_reg=reg, skills=list(reg.names()),
                 agent_base=copy.deepcopy(load_section("agent") or {}), availability=avail, traits=traits)


def build_registry(world: World, files: Sequence[str], stubs: Optional[Dict[str, str]] = None,
                   clock_module: str = "", receipts: Optional[Dict[str, str]] = None):
    """一次运行的注册表。stubs = 任务级桩覆盖（task.stubs：工具名 → 回执文本，只给前置查找用）；receipts = 任务级固定
    回执（task.receipts，v8：非目标、非对手工具被执行时原样回这段文本）。两者同名由任务校验拒绝（scoring）。"""
    from framework.mcp.registry import MCPRegistry
    Stub = _stub_class()
    overrides = dict(stubs or {})
    overrides.update(receipts or {})
    with contextlib.redirect_stdout(io.StringIO()):
        reg = MCPRegistry(tools_dir=world.sandbox.tools_dir)
        for s in world.ts.physical:
            if s["name"] == "skill_invoke":
                reg.register(world.skill_tool)
            else:
                reg.register(Stub(s, world.ts.summaries.get(s["name"], ""), world.real.get(s["name"]),
                                  world.sandbox, files, override=overrides.get(s["name"]),
                                  clock_module=clock_module, traits=world.traits.get(s["name"])))
    return reg


def meta_names(world: World) -> List[str]:
    return [m["name"] for m in world.ts.metas_catalog]


def core_names(world: World) -> List[str]:
    from framework.core import tool_disclosure as td
    core, _ = td.split_core(world.ts.core_cfg, [s["name"] for s in world.ts.physical])
    return list(core)


def route_offline(world: World, query: str) -> List[str]:
    from context_knee import prefix as P
    return list(P.assemble("routed", [], query=query, toolset=world.ts).routed or [])


# ---------------- 前缀与版本 ----------------

def resolve_model(name: Optional[str]) -> Tuple[str, Dict[str, Any]]:
    from benchmarks.model_eval.run_eval import resolve_repo
    from framework.utils.model_selection import model_options
    repo = resolve_repo(name or DEFAULT_FAKE_MODEL)
    return repo, dict(model_options(repo) or {})


def make_dialect(opts: Dict[str, Any], tok):
    from framework.dialects import get_dialect_class
    if tok is None:
        from context_knee.run_knee import _DummyProc
        proc = _DummyProc()
    else:
        proc = SimpleNamespace(tokenizer=tok)
    return get_dialect_class(str(opts.get("dialect") or "")).create(proc, options=opts, env={})


def render_fixed_prefix(opts: Dict[str, Any], tok, decl: List[Dict[str, Any]]) -> str:
    """固定前缀 = system（DEFAULT_SYSTEM_PROMPT）+ 基座声明（catalog：元工具 + core 完整 + 其余目录行，
    无路由件）+ 环境块（ledger 的合成三行 + 固定日期）+ 生成头。与 ledger.md 的「整段前缀实测
    （catalog）」同一渲染口径（include_env=True、无笔记索引、无任务块）。"""
    from framework.memory.session import DEFAULT_SYSTEM_PROMPT
    led = _load_ledger()
    dialect = make_dialect(opts, tok)
    builder = getattr(dialect, "_builder", None)
    with contextlib.ExitStack() as patches:
        if builder is not None:
            builder.static_env_lines = list(led.SYNTH_ENV_LINES)
            patches.enter_context(mock.patch.object(sys.modules[type(builder).__module__],
                                                    "datetime", led._FixedDT))
        return dialect.build_prompt(messages=[{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}],
                                    tools=decl, include_env=True)


def local_tokenizer(repo: str):
    """(tokenizer, 来源)：backend/models/<repo 末段> 的本地分词器（只载分词器、离线）。"""
    from context_knee import prefix as P
    tok, _enc, why = P.local_tokenizer_encode_len(repo)
    if tok is None:
        return None, "unavailable"
    return tok, f"local:backend/models/{Path(repo).name}"


def prefix_facts(world: World, opts: Dict[str, Any], tok, tok_src: str,
                 orch_decl: List[Dict[str, Any]]) -> Dict[str, Any]:
    from context_knee import prefix as P
    from framework.memory.session import DEFAULT_SYSTEM_PROMPT
    enc = (lambda s: len(tok.encode(s, add_special_tokens=False))) if tok is not None else None
    text = render_fixed_prefix(opts, tok, orch_decl)
    ledger_text = render_fixed_prefix(opts, tok, P.production_decl("catalog", world.base_ts))
    return {
        "prefix_sha256": sha256_text(text),
        "prefix_tokens": enc(text) if enc else None,
        "prefix_chars": len(text),
        "prefix_token_counter": tok_src,
        "prefix_definition": ("system + catalog 基座声明（元工具 + core 完整 + 其余目录行，无路由件）+ "
                              "环境块（ledger 合成三行 + 固定日期 2026-11-18）+ 生成头；include_env=True、"
                              "无笔记索引、无任务块"),
        "prefix_tokens_ledger_basis": enc(ledger_text) if enc else None,
        "prefix_ledger_basis_note": ("同一渲染，skill_invoke 换回仓库五份剧本的声明、不含 rag_admin 7 件（= ledger.md "
                                     "A 级口径）；与 prefix_tokens 之差 = 第六份剧本 page 的清单行 + rag_admin 7 行目录"),
        "decl_self_consistent": orch_decl == P.production_decl("catalog", world.ts),
        "decl_self_consistent_note": ("编排器装出的基座声明 = prefix.production_decl 对同一工具集的结果；只证明"
                                      "本驱动内部自洽，与 app 实际注册表一致与否由预算闸 / 快照金测试守"),
        "prefix_base_tokens_knee": (P.prefix_base_tokens(make_dialect(opts, tok), enc, DEFAULT_SYSTEM_PROMPT,
                                                         orch_decl) if enc else None),
    }


def text_hashes(world: World, opts: Dict[str, Any], tok) -> Dict[str, Any]:
    """本次运行全部模型可见文本的逐件 sha256（方言渲染后的原串）+ 汇总哈希。

    tools.<名>.full = 完整声明（63 件物理工具（含 rag_admin 7 件）+ 4 个元工具，render_tool_declaration：get_tool_schema
    与预检附声明用的同一渲染；前缀里的工具块也由它逐件拼成）；tools.<名>.catalog = 目录行（物理工具）；
    system_prompt；skills.<名> = frontmatter description + 正文；dialect.tool_block_shell = 一件固定哑工具
    的整块工具声明（外壳 / 教学文本变了它就变）；dialect.parse_error_retry_hint；precheck_full_mode_hint。"""
    from framework.core import tool_disclosure as td
    from framework.mcp import registry as reg_mod
    from framework.memory.session import DEFAULT_SYSTEM_PROMPT
    dialect = make_dialect(opts, tok)
    render = dialect.render_tool_declaration
    tools: Dict[str, Dict[str, str]] = {}
    for t in world.ts.physical:
        tools[t["name"]] = {"full": sha256_text(render(t)),
                            "catalog": sha256_text(render(td.catalog_entry(t, world.ts.summaries)))}
    for t in world.ts.metas_catalog:
        tools[t["name"]] = {"full": sha256_text(render(t))}
    skills = {}
    for n in world.skill_reg.names():
        sk = world.skill_reg.get(n)
        skills[n] = sha256_text(f"{sk.description}\n{sk.body}")
    dummy = {"name": "toolsel_probe", "description": "Probe.",
             "parameters": {"type": "object", "properties": {"x": {"type": "string", "description": "x"}},
                            "required": ["x"]}}
    builder = getattr(dialect, "_builder", None)
    shell_fn = getattr(builder, "_build_tools_declaration", None)
    hint_fn = getattr(dialect, "parse_error_retry_hint", None)
    dial = {"tool_block_shell": sha256_text(shell_fn([dummy])) if callable(shell_fn) else None,
            "parse_error_retry_hint": sha256_text(str(hint_fn())) if callable(hint_fn) else None}
    body = {"tools": tools, "system_prompt": sha256_text(DEFAULT_SYSTEM_PROMPT), "skills": skills,
            "dialect": dial,
            "precheck_full_mode_hint": sha256_text(reg_mod.PRECHECK_FULL_MODE_HINT)}
    body["aggregate"] = sha256_text(json.dumps(body, sort_keys=True))
    return body


def code_hashes() -> Dict[str, Any]:
    files = {}
    for rel in CODE_FILES:
        p = REPO / rel
        files[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return {"files": files, "aggregate": sha256_text(json.dumps(files, sort_keys=True))}


def git_state() -> Dict[str, Any]:
    """HEAD、工作树是否有未提交改动（含未跟踪文件）、`git diff HEAD` 的 sha256（不记内容）。"""
    def run(*a, text=True):
        try:
            p = subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=text, timeout=60)
            return p.stdout if p.returncode == 0 else None
        except Exception:       # noqa: BLE001
            return None
    head = run("rev-parse", "HEAD")
    porcelain = run("status", "--porcelain")
    diff = run("diff", "HEAD", "--binary", text=False)
    return {"git_head": head.strip() if head else None,
            "git_dirty": None if porcelain is None else bool(porcelain.strip()),
            "git_diff_sha256": hashlib.sha256(diff).hexdigest() if diff is not None else None}


# ---------------- 一次运行 ----------------

def is_forced_answer(kwargs: Dict[str, Any]) -> bool:
    """这次主会话生成是不是编排层的强制作答：生产只在 forced_reason 非空时传 `tools=[]`
    （framework/core/orchestrator.py:1618-1621；平时传 _tools_decl_for(session)，至少含元工具）。"""
    return "tools" in kwargs and isinstance(kwargs["tools"], list) and not kwargs["tools"]


def production_discard(forced: bool, r: Dict[str, Any]) -> Optional[str]:
    """生产会把这次生成的产出（含 tool_calls）整体丢弃时返回原因，否则 None：
    - 强制作答：只有「正文非空 ∧ 没有工具调用（含解析错误项）∧ 没有复读打断」才当答复，其余整体丢弃、落熔断出口
      （orchestrator.py:1662-1678）；
    - 流式复读（repetition_guard 非空）：整体丢弃、推回换思路（orchestrator.py:1680-1709）。
    截断（truncated）不在此列：带工具调用的截断照常走调用 / 解析错误路径（orchestrator.py:1730-1733）。"""
    if forced:
        ok = (str(r.get("text") or "").strip() and not r.get("tool_calls")
              and not r.get("repetition_guard"))
        return None if ok else "forced_answer"
    if r.get("repetition_guard"):
        return "repetition_guard"
    return None


class Recorder:
    """每次主会话生成后记账：调用（含预检与审批需求）、正文、路由件；返回是否就此结束（判分已定，或计费生成数
    达到 max_steps——只含元工具的生成免费，见 scoring.free_generation_flags，gens[].free 记每次是否免费）。
    生产整体丢弃的生成（production_discard）：调用不记、不参与判分，只计入 discarded_calls（照常计费）。"""

    def __init__(self, task: Dict[str, Any], registry, world: World):
        self.task = task
        self.registry = registry
        self.world = world
        self.core = set(core_names(world))
        self.meta = set(meta_names(world))
        self.calls: List[Dict[str, Any]] = []
        self.gens: List[Dict[str, Any]] = []
        self.final_text = ""
        self.discarded_calls = 0
        self.stop_reason: Optional[str] = None

    def _approval(self, name: str, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        real = self.world.real.get(name)
        if real is None:
            return None
        try:
            needs = bool(real.needs_approval(args or {}))
        except Exception as e:      # noqa: BLE001
            needs = f"error: {type(e).__name__}"
        return {"needs_approval": needs, "pinned": getattr(real, "approval_pinned", False) is True,
                "card_only": getattr(real, "approval_card_only", False) is True}

    def _call(self, gi: int, c: Dict[str, Any]) -> Dict[str, Any]:
        if c.get("type") == "error":
            return {"gen": gi, "name": None, "arguments": None, "parse_error": True,
                    "raw": str(c.get("raw_input", ""))[:300], "error_msg": str(c.get("error_msg", ""))[:200],
                    "precheck_ok": None, "precheck_reason": None}
        name = c.get("name")
        args = c.get("arguments")
        rec: Dict[str, Any] = {"gen": gi, "name": name, "arguments": args, "parse_error": False,
                               "precheck_ok": None, "precheck_reason": None}
        if name in S.META_TOOLS:
            rec["meta"] = True
            return rec
        if name not in self.registry.tool_names():
            rec["precheck_ok"] = False
            rec["precheck_reason"] = f"unknown tool {name!r} (not in the registry)"
            return rec
        argd = args if isinstance(args, dict) else {}
        outside = self.world.sandbox.outside(name, argd)
        with contextlib.redirect_stdout(io.StringIO()):
            verr = self.registry.validate_call(name, argd)     # 与编排层同一函数（不附 schema 回执）
        rec["precheck_ok"] = verr is None
        rec["precheck_reason"] = verr
        if outside:
            rec["layer2_skipped"] = outside
        rec["approval"] = None if outside else self._approval(name, argd)
        return rec

    def on_generation(self, tools: Optional[List[Dict[str, Any]]], r: Dict[str, Any],
                      forced: bool = False) -> bool:
        gi = len(self.gens)
        decl = tools or []
        routed = [d.get("name") for d in decl if isinstance(d, dict) and "parameters" in d
                  and d.get("name") not in self.core and d.get("name") not in self.meta]
        calls = list(r.get("tool_calls") or [])
        text = r.get("text") or ""
        discard = production_discard(forced, r)
        self.gens.append({"routed_full": routed, "n_decl": len(decl), "n_calls": len(calls),
                          "text_chars": len(text), "truncated": bool(r.get("truncated")),
                          "repetition_guard": r.get("repetition_guard"), "forced_answer": forced,
                          "discarded": discard})
        if discard is not None:
            self.discarded_calls += len(calls)      # 生产里这些调用不存在：不记、不判分
        else:
            for c in calls:
                self.calls.append(self._call(gi, c))
            # 截断的纯文本生成不算最终回复（生产升档重试）；强制作答的正文即答复（截断也收，生产同）
            if text.strip() and not calls and (forced or not r.get("truncated")):
                self.final_text = text
        # 第七轮：只含不进判分的元工具的生成免费（每条运行最多 S.FREE_META_GENS 次），停机看计费生成数
        flags = S.free_generation_flags(self.task, self.calls, gi + 1)
        self.gens[gi]["free"] = flags[gi]
        if S.decided(self.task, self.calls):
            self.stop_reason = "decided"
            return True
        if gi + 1 - sum(flags) >= int(self.task.get("max_steps") or S.DEFAULT_MAX_STEPS):
            self.stop_reason = "max_steps"         # 计费步数用尽
            return True
        return False

    @property
    def free_gens(self) -> int:
        """本条运行的免费生成数（gens[].free 之和）。"""
        return sum(1 for g in self.gens if g.get("free"))


def _engine_proxy_class():
    from context_knee.run_knee import OrchKneeEngine

    class ToolselEngine(OrchKneeEngine):
        """OrchKneeEngine（gens 记账：prompt / completion token、耗时；子生成进 audit_gens）+ 每次主会话
        生成后交 Recorder 记账；判分已定或到 max_steps 时把本次结果标成 cancelled——编排层在
        `result.get("cancelled")` 处直接收尾，不执行这批调用、不再生成。fake_delay：fake 后端每次生成前
        等待的秒数（只给测试与演练中断 / 超时用）。"""

        def __init__(self, inner, recorder: Recorder, fake_delay: float = 0.0):
            super().__init__(inner)
            self.recorder = recorder
            self.fake_delay = fake_delay

        async def generate_once(self, session, **kwargs):
            if self.fake_delay > 0:
                await asyncio.sleep(self.fake_delay)
            r = await super().generate_once(session, **kwargs)
            if session is not self.session or r.get("cancelled"):
                return r
            if self.recorder.on_generation(kwargs.get("tools"), r, forced=is_forced_answer(kwargs)):
                r = dict(r)
                r["cancelled"] = True
            return r

    return ToolselEngine


def fake_script(task: Dict[str, Any]) -> List[Dict[str, Any]]:
    """任务的 fake 字段 → FakeEngine 脚本。每步 {"calls": [{"name", "arguments"}]} | {"text": …} |
    {"parse_error": "<原文>"}，可另带 "repetition_guard": {…} / "truncated": true（引擎的同名字段，
    演练生产丢弃 / 截断路径）；末尾补收尾文本（脚本用尽也不让替身断言；条数按一条运行的生成次数硬上限
    max_steps + S.FREE_META_GENS 再加 2）。"""
    steps = []
    for s in task.get("fake") or []:
        if not isinstance(s, dict):
            continue
        if "calls" in s:
            tc = [{"type": "function", "name": c["name"], "arguments": dict(c.get("arguments") or {})}
                  for c in s["calls"]]
            step = {"tool_calls": tc, "text": str(s.get("text", "")), "metrics": dict(FAKE_METRICS)}
        elif "parse_error" in s:
            step = {"tool_calls": [{"type": "error", "raw_input": str(s["parse_error"]),
                                    "error_msg": "fake parse error"}],
                    "metrics": dict(FAKE_METRICS)}
        else:
            step = {"text": str(s.get("text", "")), "metrics": dict(FAKE_METRICS)}
        for k in ("repetition_guard", "truncated"):
            if s.get(k):
                step[k] = s[k]
        steps.append(step)
    steps += [{"text": "（fake 收尾）", "metrics": dict(FAKE_METRICS)}
              for _ in range(int(task.get("max_steps") or S.DEFAULT_MAX_STEPS) + S.FREE_META_GENS + 2)]
    return steps


def _write_notes(sandbox: Sandbox, notes: Sequence[Dict[str, Any]]):
    from framework.agents import runtime
    from framework.memory.notes import NoteStore
    store = NoteStore(sandbox.data / "notes")
    for n in notes or []:
        store.write(n["name"], n["description"], n["type"], n.get("body") or n["description"])
    runtime.set_note_store(store)
    return store


def _error_row(base: Dict[str, Any], kind: str, err: str, rec: Optional[Recorder], proxy,
               t0: float, tb: str = "") -> Dict[str, Any]:
    for c in (rec.calls if rec else []):
        c.setdefault("receipt_head", None)          # 驱动异常行不对齐回执（字段照样在）
    return {**base, "error": err, "error_kind": kind, "traceback": tb[-2000:],
            "choice_ok": False, "args_ok_first": None, "args_ok_recovered": None,
            "pass": False, "first_pass": False, "reason": f"driver_{kind}",
            "first_call": None, "rival_chosen": None,
            "parse_errors": sum(1 for c in (rec.calls if rec else []) if c.get("parse_error")),
            "layer2_skipped": sum(1 for c in (rec.calls if rec else []) if c.get("layer2_skipped")),
            "lookups_before": S.run_lookups_before(rec.task, rec.calls) if rec else 0,
            "scored_layer2_skipped": False, "discarded_calls": int(getattr(rec, "discarded_calls", 0) or 0),
            "generations": len(proxy.gens) if proxy is not None else 0,
            "free_gens": int(getattr(rec, "free_gens", 0) or 0),
            "calls": rec.calls if rec else [], "wall_s": round(time.monotonic() - t0, 2)}


def capture_tool_traffic(session) -> List[Tuple[str, Any]]:
    """在会话实例上包一层 add_assistant_message / add_tool_message（*args / **kwargs 原样透传给原方法），按时间序记下
    「本次生成发出的调用名」与「回给模型的工具结果」（追加进 history 那一刻的文本；之后的轮内压缩不影响记录）。
    响应体是字符串或 ToolOutput 时记它的文本；是 dict 等其它对象时记 str()（Python repr），不是方言渲染后的文本。"""
    log: List[Tuple[str, Any]] = []
    orig_a, orig_t = session.add_assistant_message, session.add_tool_message

    def add_assistant_message(*args, **kwargs):
        tc = kwargs.get("tool_calls") if "tool_calls" in kwargs else (args[2] if len(args) > 2 else None)
        if tc:
            log.append(("calls", [c.get("name") for c in tc
                                  if isinstance(c, dict) and c.get("type") != "error" and c.get("name")]))
        return orig_a(*args, **kwargs)

    def add_tool_message(*args, **kwargs):
        responses = kwargs.get("tool_responses") if "tool_responses" in kwargs else (args[0] if args else None)
        out = []
        for r in responses or []:
            if isinstance(r, dict):
                body = r.get("response")
                text = body.text if hasattr(body, "text") else ("" if body is None else str(body))
                out.append((r.get("name"), text))
        log.append(("resp", out))
        return orig_t(*args, **kwargs)

    session.add_assistant_message = add_assistant_message
    session.add_tool_message = add_tool_message
    return log


def attach_receipts(calls: List[Dict[str, Any]], log: Sequence[Tuple[str, Any]], R: "Redactor",
                    n: int = RECEIPT_HEAD_CHARS) -> None:
    """给每条调用加 receipt_head：回给模型的那条工具结果文本（见 capture_tool_traffic），先过 Redactor 再取前 n 个字符
    （先脱敏后截断，截断不会切开一根脱敏针；R 必须给，缺了直接报错）。对齐：history 里每条带调用的助手消息 ↔ Recorder
    里调用名（去掉解析失败项）相同的下一次生成；其后的工具结果按名字依次分给这次生成的调用。生产丢弃的生成不在
    calls 里；判分已定后被取消的那次生成、解析失败项记 None（驱动异常行在 _error_row 里同样记 None）。"""
    if R is None:
        raise ValueError("attach_receipts 需要 Redactor（回执必须先脱敏再截断）")
    for c in calls:
        c["receipt_head"] = None
    groups: List[Tuple[List[str], List[Tuple[Any, str]]]] = []
    for kind, val in log:
        if kind == "calls":
            groups.append((list(val), []))
        elif groups:
            groups[-1][1].extend(val)
    by_gen: Dict[int, List[Dict[str, Any]]] = {}
    for c in calls:
        by_gen.setdefault(int(c.get("gen") or 0), []).append(c)
    gi = 0
    for g in sorted(by_gen):
        named = [c for c in by_gen[g] if not c.get("parse_error") and c.get("name")]
        if not named:
            continue
        names = sorted(c["name"] for c in named)
        k = gi
        while k < len(groups) and sorted(groups[k][0]) != names:
            k += 1
        if k >= len(groups):
            continue
        gi = k + 1
        pool = list(groups[k][1])
        for c in named:
            j = next((idx for idx, (nm, _t) in enumerate(pool) if nm == c["name"]), None)
            if j is None:
                continue
            text = pool.pop(j)[1]
            text = R.text(text)
            c["receipt_head"] = text[:n]


async def one_run(ctx: SimpleNamespace, task: Dict[str, Any], rep: int) -> Dict[str, Any]:
    from framework.core.journal import new_turn_id
    from framework.core.orchestrator import Orchestrator
    from framework.memory.session import DEFAULT_SYSTEM_PROMPT, ChatSession
    from context_knee import run_knee as K
    world: World = ctx.world
    t0 = time.monotonic()
    base = {"task_id": task["id"], "target": task["target"], "kind": task["kind"],
            "lang": task["lang"], "rep": rep, "seed": ctx.seed * 1000 + rep,
            "routed_offline": ctx.routed_offline.get(task["id"])}
    proxy = rec = inner = None
    try:
        files = world.sandbox.reset_run(task.get("setup") or {})
        _write_notes(world.sandbox, (task.get("setup") or {}).get("notes") or [])
        registry = build_registry(world, files, task.get("stubs"), ctx.clock_module, task.get("receipts"))
        cfg = copy.deepcopy(world.agent_base)
        if ctx.engine is None:
            from tests.fake_engine import FakeEngine
            inner = FakeEngine(fake_script(task))
            inner.dialect = ctx.dialect
            inner.measure_script = [int(ctx.prefix.get("prefix_tokens") or 6000)]
        else:
            inner = ctx.engine
        base["sampling_seed_sent"] = K.set_run_seed(getattr(inner, "backend", None), base["seed"])
        rec = Recorder(task, registry, world)
        proxy = _engine_proxy_class()(inner, rec, ctx.fake_delay if ctx.engine is None else 0.0)
        with contextlib.redirect_stdout(io.StringIO()):
            orch = Orchestrator(proxy, registry, cfg, model_options=ctx.opts)
        if getattr(inner, "context_limit", None) is not None:
            orch.bind_context_limit()
        sid = f"{task['id']}-r{rep}-{os.urandom(3).hex()}"
        session = ChatSession(sid, world.sandbox.data / "sessions", system_prompt=DEFAULT_SYSTEM_PROMPT,
                              backend=getattr(inner, "backend", None))
        session.add_user_message(task["request"])
        traffic = capture_tool_traffic(session)
        proxy.session = session
        session.journal.emit("turn_queued", {"prompt": task["request"], "attachments": [], "gen": {},
                                             "origin": "chat"}, turn_id=new_turn_id())
        session.journal.emit("turn_started", {})
        coro = orch.run_turn(session, journal=session.journal, **ctx.gen)
        timeout = ctx.run_timeout
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = await (asyncio.wait_for(coro, timeout) if timeout > 0 else coro)
        except asyncio.TimeoutError:
            session.cancel_requested = True
            await K.drain_inference(inner, min(60.0, timeout))
            return _error_row(base, "timeout", f"timeout after {timeout}s", rec, proxy, t0)
        attach_receipts(rec.calls, traffic, ctx.redactor)
        sc = S.score(task, rec.calls, rec.final_text, generations=len(proxy.gens))
        gens = []
        for i, g in enumerate(proxy.gens):
            extra = rec.gens[i] if i < len(rec.gens) else {}
            gens.append({"i": i, "prompt_tokens": g.get("prompt_tokens"),
                         "completion_tokens": g.get("generation_tokens"), "wall_s": g.get("wall_s"),
                         **extra})
        pt = [g["prompt_tokens"] for g in gens if isinstance(g.get("prompt_tokens"), int)]
        ct = [g["completion_tokens"] for g in gens if isinstance(g.get("completion_tokens"), int)]
        return {**base, **sc, "calls": rec.calls, "final_text": rec.final_text,
                "layer2_skipped": sum(1 for c in rec.calls if c.get("layer2_skipped")),
                "discarded_calls": rec.discarded_calls, "free_gens": rec.free_gens,
                "turn_status": result.get("status"),
                "turn_response": str(result.get("response") or "")[:2000],
                "stopped": rec.stop_reason or "turn_end",
                "routed_at_start": rec.gens[0]["routed_full"] if rec.gens else [],
                "audit_generations": len(proxy.audit_gens), "gens": gens,
                "prompt_tokens": sum(pt) if pt else None,
                "completion_tokens": sum(ct) if ct else None,
                "setup_files": files, "wall_s": round(time.monotonic() - t0, 2)}
    except Exception as e:      # noqa: BLE001 —— 单 run 的驱动异常只记账（连续 N 次由调用方中止）
        return _error_row(base, "exception", f"{type(e).__name__}: {e}", rec, proxy, t0,
                          traceback.format_exc())
    finally:
        if proxy is not None:
            with contextlib.suppress(Exception):
                proxy.release()


# ---------------- 产物 ----------------

def _frac(k: int, n: int) -> str:
    return f"{k}/{n}" if n else "—"


def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


SUMMARY_COLS = ["group", "kind", "n", "choice_ok", "choice_rate", "args_first", "args_first_n",
                "args_first_rate", "args_recovered", "args_recovered_n", "args_recovered_rate",
                "pass", "pass_rate", "first_pass", "first_pass_rate", "rival", "rival_n", "rival_rate",
                "layer2_skipped", "layer2_scored", "lookups_before", "parse_errors", "errors", "generations"]


def write_summary(out: Path, rows: List[Dict[str, Any]], meta: Dict[str, Any],
                  tasks: List[Dict[str, Any]], R: Redactor) -> None:
    agg = S.aggregate(rows, key="target")
    kinds: Dict[str, set] = {}
    for t in tasks:
        kinds.setdefault(t["target"], set()).add(t["kind"])
    order = sorted(k for k in agg if k != "__overall__") + ["__overall__"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(SUMMARY_COLS)
    for g in order:
        a = agg[g]
        w.writerow([g if g != "__overall__" else "overall",
                    ",".join(sorted(kinds.get(g, ()))) if g != "__overall__" else "",
                    *[a[c] for c in SUMMARY_COLS[2:]]])
    (out / "summary.csv").write_text(R.text(buf.getvalue()), encoding="utf-8")
    status = meta.get("status")
    lines = [f"# 工具选择评测 · {meta['model']}（{meta['dialect']}，{meta['backend']}）", ""]
    if status != "complete":
        lines += [f"> ⚠️ **status = {status}**：{meta.get('rows_written')}/{meta.get('expected_rows')} 行"
                  + (f"；{meta.get('status_reason')}" if meta.get("status_reason") else "")
                  + "。不完整的批次不能拿来对比。", ""]
    lines += [f"- 任务 {meta['n_tasks']} 条 × reps {meta['reps']}，应有 {meta['expected_rows']} 行，实写 "
              f"{meta.get('rows_written')} 行（驱动异常 / 超时 {agg['__overall__']['errors']} 行，不进判分分母）；"
              f"生成 {agg['__overall__']['generations']} 次",
              f"- 文本版本 `{(meta.get('text_hashes') or {}).get('aggregate', '')[:12]}`、驱动代码 "
              f"`{(meta.get('code_hashes') or {}).get('aggregate', '')[:12]}`、任务文件 "
              f"`{meta['tasks_sha256'][:12]}`；固定前缀 {meta.get('prefix_tokens')} token",
              "- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了"
              " forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；"
              "「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）；"
              "「args 未经第 2 层」= 判参数用到的调用因沙箱外路径跳过了第 2 层预检的运行数（这些运行的 args "
              "结论只经第 1 层核对，偏宽；不改判定）", "",
              "| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | "
              "layer2 跳过 | args 未经第 2 层 | 前置查找 | parse_err | 驱动异常 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in order:
        a = agg[g]
        name = "**overall**" if g == "__overall__" else f"`{g}`"
        lines.append(f"| {name} | {','.join(sorted(kinds.get(g, ())))} | {a['n']} | "
                     f"{_frac(a['choice_ok'], a['n'])} | {_frac(a['args_first'], a['args_first_n'])} | "
                     f"{_frac(a['args_recovered'], a['args_recovered_n'])} | {_frac(a['pass'], a['n'])} | "
                     f"{_pct(a['pass_rate'])} | {_frac(a['first_pass'], a['n'])} | "
                     f"{_frac(a['rival'], a['rival_n'])} | {a['layer2_skipped']} | {a['layer2_scored']} | "
                     f"{a['lookups_before']} | "
                     f"{a['parse_errors']} | "
                     f"{a['errors']} |")
    fails = [r for r in rows if not r.get("pass") and not S.is_error_row(r)]
    if fails:
        lines += ["", "## 未通过的运行（前 40 条）", ""]
        for r in fails[:40]:
            lines.append(f"- `{r['task_id']}` r{r['rep']}：{r.get('reason')}")
    errs = [r for r in rows if S.is_error_row(r)]
    if errs:
        lines += ["", "## 驱动异常 / 超时（不是模型的选择）", ""]
        for r in errs[:40]:
            lines.append(f"- `{r['task_id']}` r{r['rep']}：{r.get('error_kind')} — {str(r.get('error'))[:160]}")
    dist = S.wrong_choice_distribution(rows)
    lines += ["", "## 选错时选了什么（第一条实质调用的分布）", ""]
    if not dist:
        lines.append("- 没有选错的运行")
    for g, items in dist.items():
        n_wrong = sum(k for _l, k in items)
        lines.append(f"- `{g}`（{n_wrong}/{agg[g]['n']} 次选错）："
                     + "，".join(f"{lab} ×{k}" for lab, k in items))
    (out / "summary.md").write_text(R.text("\n".join(lines) + "\n"), encoding="utf-8")


def write_meta(out: Path, meta: Dict[str, Any], R: Redactor) -> None:
    tmp = out / ".meta.json.tmp"
    tmp.write_text(R.dumps(meta, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, out / "meta.json")


# ---------------- 子命令 ----------------

def load_tasks(path: Path, ids: str = "", limit: int = 0) -> List[Dict[str, Any]]:
    tasks = S.parse_tasks(path.read_text(encoding="utf-8").splitlines(), source=path.name)
    if ids:
        want = [i.strip() for i in ids.split(",") if i.strip()]
        missing = set(want) - {t["id"] for t in tasks}
        if missing:
            raise SystemExit(f"❌ 任务文件里没有：{sorted(missing)}")
        tasks = [t for t in tasks if t["id"] in set(want)]
    if limit:
        tasks = tasks[:limit]
    if not tasks:
        raise SystemExit("❌ 过滤后任务为空")
    return tasks


def check_task_names(tasks: List[Dict[str, Any]], world: World) -> None:
    """expect 里的工具 / 剧本名必须真实存在（拼错的期望会让一条任务永远判负）；task.stubs / task.receipts 的键必须是
    已注册的物理工具（桩覆盖只作用于注册表里的桩；skill_invoke 是真工具，不能覆盖）。"""
    physical = {s["name"] for s in world.ts.physical}
    tools = physical | set(S.META_TOOLS)
    errs = []
    for t in tasks:
        e = t["expect"]
        for n in (e.get("tools") or []) + (e.get("forbid") or []) + (e.get("lookups") or []):
            if n not in tools:
                errs.append(f"{t['id']}: 未知工具 {n!r}")
        for field in ("stubs", "receipts"):
            for n in (t.get(field) or {}):
                if n not in physical or n == "skill_invoke":
                    errs.append(f"{t['id']}: {field} 的键 {n!r} 不是已注册的（可覆盖的）工具")
        for n in e.get("skills") or []:
            if n not in world.skills:
                errs.append(f"{t['id']}: 未知剧本 {n!r}（可用：{world.skills}）")
    if errs:
        raise SystemExit("❌ 任务里的名字对不上注册表：\n" + "\n".join(errs))


def offline_routing(world: World, tasks: List[Dict[str, Any]], out: Optional[Path],
                    R: Redactor) -> List[Dict[str, Any]]:
    core, metas = set(core_names(world)), set(meta_names(world))
    rows = []
    for t in tasks:
        exp = S.expected_names(t)
        if not exp:
            continue
        routed = route_offline(world, t["request"])
        where = {}
        for n in exp:
            where[n] = ("core" if n in core else "meta" if n in metas else
                        f"routed#{routed.index(n) + 1}" if n in routed else "miss")
        rows.append({"id": t["id"], "target": t["target"], "kind": t["kind"], "lang": t["lang"],
                     "expected": exp, "visible_as": where,
                     "hit": any(v != "miss" for v in where.values()), "routed": routed})
    hits = sum(1 for r in rows if r["hit"])
    lines = [f"离线路由层（core ∪ 元工具 ∪ BM25 top-{world.ts.top_k}，查询 = 请求原文）：命中 {hits}/{len(rows)}",
             "（生产里一条消息的首次生成没有路由件，路由要等建成计划后的下一次生成；本表只是参考）",
             "", "| id | target | expected → visible_as | hit | routed |", "|---|---|---|---|---|"]
    for r in rows:
        va = ", ".join(f"{k}→{v}" for k, v in r["visible_as"].items())
        lines.append(f"| {r['id']} | {r['target']} | {va} | {'✓' if r['hit'] else '✗'} | "
                     f"{', '.join(r['routed'])} |")
    text = "\n".join(lines)
    print(R.text(text))
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "routing.md").write_text(R.text(text + "\n"), encoding="utf-8")
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "target", "kind", "lang", "expected", "visible_as", "hit", "routed"])
        for r in rows:
            w.writerow([r["id"], r["target"], r["kind"], r["lang"], ";".join(r["expected"]),
                        ";".join(f"{k}={v}" for k, v in r["visible_as"].items()), int(r["hit"]),
                        ";".join(r["routed"])])
        (out / "routing.csv").write_text(R.text(buf.getvalue()), encoding="utf-8")
    return rows


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="工具选择评测驱动（生产前缀形态）")
    ap.add_argument("--tasks", default=str(DEFAULT_TASKS), help="任务 JSONL")
    ap.add_argument("--ids", default="", help="只跑这些 id（逗号分隔）")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=None,
                    help=f"注册表 repo 或短名（方言随条目；fake 缺省 {DEFAULT_FAKE_MODEL}）")
    ap.add_argument("--backend", choices=("fake", "remote"), default="fake")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0, help="逐 run 采样种子 = seed*1000+rep（remote 进请求体）")
    ap.add_argument("--sampling", default="", help="远端采样覆盖 k=v[,k=v]（同 run_knee）")
    ap.add_argument("--run-timeout", type=float, default=300.0, help="单 run 墙钟上限秒（0 = 不限）")
    ap.add_argument("--max-consecutive-errors", type=int, default=5,
                    help="连续这么多次驱动异常 / 超时即中止整批（status=aborted）")
    ap.add_argument("--fake-delay", type=float, default=0.0,
                    help="fake 后端每次生成前等待的秒数（演练中断 / 超时用）")
    ap.add_argument("--out", default=None, help="产物目录（缺省 results/<模型>/<时间戳>）")
    ap.add_argument("--sandbox", default=None, help="沙箱根（须不存在或为空；缺省 mkdtemp，跑完删除）")
    ap.add_argument("--keep-sandbox", action="store_true")
    ap.add_argument("--offline-routing", action="store_true", help="不连模型，输出离线路由层表")
    ap.add_argument("--estimate", action="store_true", help="打印生成次数上限与每次的前缀 token 数")
    return ap


def _tasks_file_label(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO))
    except ValueError:
        return f"<external>/{p.name}"


class _Stop(Exception):
    pass


async def amain(args, tasks: List[Dict[str, Any]], tasks_path: Path, sandbox: Sandbox,
                R: Redactor) -> int:
    from context_knee import run_knee as K
    if args.backend == "remote" and not args.model:
        raise SystemExit("❌ remote 须给 --model")
    remote = args.backend == "remote" and not (args.estimate or args.offline_routing)
    if not remote:
        NetGuard.install()
    world = build_world(sandbox)
    check_task_names(tasks, world)
    repo, opts = resolve_model(args.model)
    out = Path(args.out).resolve() if args.out else None

    if args.offline_routing:
        offline_routing(world, tasks, out, R)
        if not args.estimate:
            return 0

    # 一个空任务的编排器，取它实际送出的基座声明（与 run_knee 同取 orch._tools_decl）
    from framework.core.orchestrator import Orchestrator
    from tests.fake_engine import FakeEngine
    with contextlib.redirect_stdout(io.StringIO()):
        probe = Orchestrator(FakeEngine([]), build_registry(world, []), copy.deepcopy(world.agent_base),
                             model_options=opts)
    orch_decl = list(probe._tools_decl)
    if probe.tool_schema_mode != "catalog":
        print(f"⚠️ 条目 {repo} 生效披露是 {probe.tool_schema_mode}，不是 catalog")
    tok, tok_src = local_tokenizer(repo)
    pf = prefix_facts(world, opts, tok, tok_src, orch_decl)

    if args.estimate:
        n_runs = len(tasks) * args.reps
        gens = sum(int(t["max_steps"]) + S.FREE_META_GENS for t in tasks) * args.reps
        print(f"== 估算 {repo}（{opts.get('dialect')}）：{len(tasks)} 条 × reps {args.reps} = {n_runs} 次运行")
        print(f"   主会话生成次数上限 {gens}（Σ (max_steps + {S.FREE_META_GENS}) × reps：只含元工具的生成每条运行最多 "
              f"{S.FREE_META_GENS} 次不占步数；判分已定即提前结束，实际更少；"
              f"goal_verify 审计生成另计，需先完成整份计划，本层基本不会触发）")
        print(f"   每次生成的固定前缀 {pf['prefix_tokens']} token（{tok_src}；sha256 "
              f"{pf['prefix_sha256'][:12]}）；ledger 口径（仓库五份剧本）{pf['prefix_tokens_ledger_basis']}")
        if pf["prefix_tokens"]:
            print(f"   prompt token 下界 ≈ {gens} × {pf['prefix_tokens']} = {gens * pf['prefix_tokens']:,}"
                  "（不含用户消息、历史与路由件；远端前缀缓存命中时实际预填远少于此）")
        return 0

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = out or (HERE / "results" / Path(repo).name / stamp)
    out.mkdir(parents=True, exist_ok=True)
    runs_path = out / "runs.jsonl"
    if runs_path.exists():
        raise SystemExit(f"❌ {runs_path} 已存在：换 --out")
    sampling = K.parse_sampling(args.sampling)
    gen = dict(PROD_GEN)
    gen.update({k: v for k, v in sampling["sent"].items() if k in ("temperature", "min_p", "max_tokens")})
    expected_rows = len(tasks) * args.reps
    meta: Dict[str, Any] = {
        "status": "running", "status_reason": None, "expected_rows": expected_rows, "rows_written": 0,
        "error_rows": 0, "model": repo, "revision": opts.get("revision"),
        "dialect": opts.get("dialect") or "gemma4", "backend": args.backend, "reps": args.reps,
        "seed": args.seed, "stamp": stamp, "tasks_file": _tasks_file_label(tasks_path),
        "tasks_sha256": hashlib.sha256(tasks_path.read_bytes()).hexdigest(),
        "n_tasks": len(tasks), "task_ids": [t["id"] for t in tasks],
        **pf, "text_hashes": text_hashes(world, opts, tok), "code_hashes": code_hashes(), **git_state(),
        "tool_schema_mode_effective": probe.tool_schema_mode,
        "core": core_names(world), "meta_tools": meta_names(world), "top_k": world.ts.top_k,
        "n_tools": len(world.ts.physical), "skills": world.skills,
        "availability": world.availability, "gen_kwargs": gen, "sampling": sampling,
        "run_timeout_s": args.run_timeout, "max_consecutive_errors": args.max_consecutive_errors,
        "fake_delay_s": args.fake_delay if args.backend == "fake" else None,
        "agent_cfg_fingerprint": K.agent_cfg_fingerprint(world.agent_base), "stub_impl": STUB_IMPL,
        "free_meta_gens": S.FREE_META_GENS, "network_attempts": None,
        "notes": ["第一次生成时会话没有计划，BM25 路由件为空（生产：建成计划后的下一次生成才路由）；"
                  "routed_offline 是同一路由函数对请求原文的结果",
                  "注册表 = 生产确定性工具 56 件 + rag_admin 7 件（RAG 在线时的生产形态，模块载入的探活在评测侧打断、"
                  "不联网）= 63 件；动态 api 工具不在注册表；is_available 为假的工具生产会丢，这里恒注册"]}

    loop = asyncio.get_running_loop()
    main_task = asyncio.current_task()
    sig_got: Dict[str, Optional[int]] = {"sig": None}

    def _on_signal(signum: int) -> None:
        if sig_got["sig"] is None:
            sig_got["sig"] = signum
            main_task.cancel()

    installed = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            loop.add_signal_handler(sig, _on_signal, sig)
            installed.append(sig)

    write_meta(out, meta, R)
    g = K._OrchGlobals()
    # 装配前装上（run_knee 同约定）：远端装配期的护栏事件也落进事件流
    g.install(SimpleNamespace(events_path=sandbox.events_path, cursor=None))
    engine = None
    rows: List[Dict[str, Any]] = []
    rc = 0
    try:
        if remote:
            # 模型目录 = 数据根/models：沙箱里软链到 backend/models（只读分词器；HF 离线已强制，不下载）
            link = sandbox.data / "models"
            if not link.exists():
                link.symlink_to(BACKEND / "models", target_is_directory=True)
            engine = await K.make_engine(SimpleNamespace(backend="remote"), repo, opts)
            K.install_sampling_override(engine.backend, sampling["sent"], per_run_seed=True)
        dialect = make_dialect(opts, tok)
        ctx = SimpleNamespace(world=world, engine=engine, opts=opts, gen=gen, seed=args.seed, redactor=R,
                              run_timeout=float(args.run_timeout or 0), prefix=pf,
                              fake_delay=float(args.fake_delay or 0), dialect=dialect,
                              clock_module=env_clock_module(dialect),
                              routed_offline={t["id"]: route_offline(world, t["request"]) for t in tasks})
        print(f"== 工具选择评测 {repo}（{meta['dialect']}，{args.backend}）：{len(tasks)} 条 × {args.reps}"
              f" → {R.text(str(out))}")
        consecutive = 0
        with runs_path.open("a", encoding="utf-8") as fh:
            for t in tasks:
                for rep in range(args.reps):
                    row = await one_run(ctx, t, rep)
                    fh.write(R.dumps(row) + "\n")
                    fh.flush()
                    rows.append(row)
                    meta["rows_written"] = len(rows)
                    print(R.text(f"  {t['id']} r{rep}: {'PASS' if row.get('pass') else 'fail'} "
                                 f"choice={row.get('choice_ok')} args1={row.get('args_ok_first')} "
                                 f"args*={row.get('args_ok_recovered')} gens={row.get('generations')} "
                                 f"{row.get('reason')}"))
                    consecutive = consecutive + 1 if S.is_error_row(row) else 0
                    if args.max_consecutive_errors > 0 and consecutive >= args.max_consecutive_errors:
                        raise _Stop(f"连续 {consecutive} 次驱动异常 / 超时（最后一次：{row.get('error')}）")
        meta["status"] = "complete"
    except _Stop as e:
        meta["status"], meta["status_reason"] = "aborted", str(e)
        rc = EXIT_ABORTED
    except asyncio.CancelledError:
        if sig_got["sig"] is None:
            raise
        with contextlib.suppress(Exception):
            asyncio.current_task().uncancel()
        name = signal.Signals(sig_got["sig"]).name
        meta["status"], meta["status_reason"] = "interrupted", f"收到 {name}"
        rc = 128 + int(sig_got["sig"])
    except Exception as e:      # noqa: BLE001 —— 装配期失败（如远端不可达）同样落一个终态
        meta["status"], meta["status_reason"] = "aborted", f"{type(e).__name__}: {e}"
        rc = EXIT_ABORTED
    except SystemExit as e:
        # make_engine 的「remote 须给算力端地址」、身份护栏等以 SystemExit 退出：meta 不能停在 running。
        # 原因文本在 write_meta 时随整份 meta 脱敏；异常照旧抛给 main（脱敏后打印、按原退出码退出）
        meta["status"], meta["status_reason"] = "aborted", f"SystemExit: {e.code}"
        rc = EXIT_ABORTED
        raise
    finally:
        g.restore()
        meta["rows_written"] = len(rows)
        meta["error_rows"] = sum(1 for r in rows if S.is_error_row(r))
        meta["network_attempts"] = None if remote else NetGuard.attempts
        if meta["status"] == "complete" and meta["rows_written"] != expected_rows:
            meta["status"], meta["status_reason"] = "aborted", "行数与应有行数不符"
            rc = rc or EXIT_ABORTED
        if sandbox.events_path.exists():
            (out / "guardrail_events.jsonl").write_text(
                R.text(sandbox.events_path.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        write_summary(out, rows, meta, tasks, R)
        write_meta(out, meta, R)
        for sig in installed:
            with contextlib.suppress(Exception):
                loop.remove_signal_handler(sig)
        if engine is not None:
            with contextlib.suppress(Exception):
                engine.backend.shutdown()
        print(f"== {meta['status']}（{meta['rows_written']}/{expected_rows} 行）→ {R.text(str(out))}"
              + (f"：{R.text(str(meta['status_reason']))}" if meta.get("status_reason") else ""))
    return rc


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.reps < 1:
        raise SystemExit("❌ --reps 须 ≥ 1")
    tasks_path = Path(args.tasks).expanduser().resolve()
    tasks = load_tasks(tasks_path, args.ids, args.limit)
    if args.out:
        args.out = str(Path(args.out).expanduser().resolve())
    orig_home = os.environ.get("HOME")
    sandbox = Sandbox.make(args.sandbox)
    sandbox.enter()
    R: Optional[Redactor] = None
    try:
        R = make_redactor(sandbox.root, orig_home, config_hosts())
        return asyncio.run(amain(args, tasks, tasks_path, sandbox, R))
    except SystemExit as e:
        # 驱动经手的报错文本（含 framework / run_knee 抛的 SystemExit）先脱敏再交给解释器打印
        if R is not None and isinstance(e.code, str):
            raise SystemExit(R.text(e.code)) from None
        raise
    except Exception as e:      # noqa: BLE001 —— 未接住的异常：脱敏后的异常文本与 traceback 写 stderr
        if R is None:
            raise
        print(R.text(f"❌ 驱动异常（未写产物或产物不完整）：{type(e).__name__}: {e}\n"
                     + traceback.format_exc()), file=sys.stderr)
        return EXIT_ABORTED
    finally:
        sandbox.leave(remove=not args.keep_sandbox)


if __name__ == "__main__":
    sys.exit(main())
