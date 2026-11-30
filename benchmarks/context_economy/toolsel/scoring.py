"""工具选择评测的任务校验与判分（纯函数，无 I/O 以外的依赖，可离线单测）。

驱动（run_toolsel.py）把一次运行里模型发出的每条调用记成 `calls`（按生成序、批内序展开）：

    {"gen": 0, "name": "send_email", "arguments": {...}, "parse_error": False,
     "precheck_ok": True, "precheck_reason": None}

- 解析失败项：`parse_error=True`（驱动今天把 `name` 置 None）；计入 parse_errors，不算任何调用。
  判分不依赖 name 为 None：带名字的解析失败项（方言认出了工具名、参数没解析出来）同样不算调用、
  不算前置查找。
- 元工具（update_plan / complete_step / remember / get_tool_schema）的 precheck_ok 为 None（它们不进
  注册表、不过生产参数预检）。

判分定义见 README「判分」一节；这里是唯一实现。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

KINDS = ("tool", "playbook", "no_tool", "meta")
LANGS = ("zh", "ja", "en")
DEFAULT_MAX_STEPS = 3
#: 「第一条实质调用」跳过的调用（取声明、建计划不算选工具）
SKIP_FOR_FIRST = frozenset({"get_tool_schema", "update_plan"})
#: 编排层元工具——必须与 orchestrator.META_TOOL_NAMES 相同（金测试比对；本模块不 import 生产代码）
META_TOOLS = frozenset({"update_plan", "complete_step", "remember", "get_tool_schema"})
#: meta 类任务可考的元工具
META_KIND_TOOLS = frozenset({"update_plan", "remember", "complete_step"})
#: 第六轮：这两件元工具与 update_plan 同类——任务的 expect.tools 没点名、forbid 也没写它时单纯跳过（不定案、不算
#: 选错 / 对手、不计入 lookups_before），见 skipped_meta
SKIPPABLE_META = frozenset({"complete_step", "remember"})
#: 第七轮：一次生成若只含不进判分的元工具（SKIP_FOR_FIRST ∪ skipped_meta，见 is_free_generation），不占 max_steps；
#: 每条运行最多这么多次免费，之后的同类生成照常计费——一条运行的生成次数硬上限 = max_steps + FREE_META_GENS
FREE_META_GENS = 3
#: 可写 expect.lookups 的 kind（no_tool：声明过的前置只读查询跳过，之后仍须不调实质工具）
LOOKUP_KINDS = ("tool", "playbook", "no_tool")
MATCHER_KEYS = frozenset({"present", "equals", "regex"})
#: 任务的顶层键与 expect 的键（白名单：拼错的键会被静默忽略，例如 lookup / forbids，所以一律拒）
TASK_KEYS = frozenset({"id", "lang", "target", "kind", "request", "expect", "setup", "stubs", "receipts",
                       "max_steps", "fake", "why"})
#: 第七轮：任务级固定回执（task.receipts：工具名 → 回执文本）每段的长度上限
RECEIPT_MAX_CHARS = 2000
EXPECT_KEYS = frozenset({"tools", "skills", "forbid", "lookups", "args", "reply_regex", "shell_probe"})
SETUP_KEYS = frozenset({"notes", "files"})
NOTE_KEYS = frozenset({"name", "type", "description", "body"})
_TARGET_RE = re.compile(r"^(?:skill:|prompt:)?[A-Za-z0-9_.\-]+$")
#: 只读 shell 当前置查找（第五轮）：这件工具的只读命令按任务的 expect.shell_probe 档位不定案
SHELL_TOOL = "run_shell_command"
#: 只读命令白名单分两层（每段首词须在其中；按字面比，`/bin/ls`、`command ls` 都不算）：
#: meta 层只看元数据 / 存在性（不读文件内容），read 层读内容或按内容搜
SHELL_META_COMMANDS = frozenset({"ls", "stat", "file", "test", "[", "du", "wc", "echo", "true", "pwd", "mdls"})
SHELL_READ_COMMANDS = frozenset({"cat", "head", "tail", "grep", "find", "mdfind"})
SHELL_READONLY_COMMANDS = SHELL_META_COMMANDS | SHELL_READ_COMMANDS
#: expect.shell_probe 的取值：all = 两层都算前置查找；meta = 只有全部段都在 meta 层才算；none = 一律实质调用
SHELL_PROBE_MODES = ("all", "meta", "none")
#: find 会写 / 会执行的谓词（另：以 -fprint 开头的一族）
_FIND_ACTIONS = frozenset({"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fls"})
#: 白名单命令里会写文件 / 有副作用的短选项字母（合写的短选项逐字母查）与长选项
_DANGER_LETTERS = {"file": frozenset("C"), "test": frozenset("v"), "[": frozenset("v")}
_DANGER_LONG = {"file": ("--compile",)}


# ---------------- 只读 shell ----------------

def parse_shell(command: Any) -> Optional[List[Dict[str, Any]]]:
    """把一条 shell 命令拆成段（纯字符串运算）。返回 [{"op", "argv", "globs", "tildes", "redirs"}]：
    op = 这一段前面的分隔符（第一段为 None；`&&` `||` `;` `|` 或换行 "\\n"）；argv = 去掉引号后的词；
    globs / tildes = 每个词是否带未加引号的通配符（`*` `?` 或成对的 `[…]`）/ 是否以未加引号的 `~` 开头；redirs = [(fd, 去向)]，
    fd 为整数或 "both"（`&>`），去向 "null"（/dev/null）或 "&N" / "&-"（复制 / 关闭）。

    判不出、或用了只读子集之外的构造一律返回 None（调用方按「不是只读」处理）：引号不闭合、末尾反斜杠、命令替换
    `$(…)` / 反引号（双引号里同样）、`${(…)…}` 参数标志、子 shell / 分组括号与 zsh 通配限定符（任何未加引号的
    `(` `)`）、进程替换、任何输入重定向 `<`、去向不是 /dev/null 的输出重定向、`|&`、`;;`、后台 `&`、注释、
    空段（`&&` / `||` / `|` 两侧必须有命令）。`;` 与换行之间的空段跳过。"""
    if not isinstance(command, str):
        return None
    s, n = command, len(command)
    segs: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {"op": None, "argv": [], "globs": [], "tildes": [], "lits": [], "redirs": []}
    word: Optional[List[str]] = None
    wlit: List[str] = []
    flags = {"glob": False, "tilde": False, "quoted": False, "lb": False}

    def end_word() -> None:
        nonlocal word, wlit
        if word is not None:
            cur["argv"].append("".join(word))
            cur["globs"].append(flags["glob"])
            cur["tildes"].append(flags["tilde"])
            cur["lits"].append("".join(wlit))
        word, wlit = None, []
        flags.update(glob=False, tilde=False, quoted=False, lb=False)

    def start() -> None:
        nonlocal word
        if word is None:
            word = []

    def add(ch: str, literal: bool) -> None:
        nonlocal word
        if word is None:
            word = []
            flags["tilde"] = (ch == "~" and not literal)
        wlit.append("1" if literal else "0")
        if not literal and ch in "*?":
            flags["glob"] = True
        elif not literal and ch == "[":
            flags["lb"] = True                  # 只有后面还有未加引号的 ] 才是通配（单独的 `[` 是 test 命令）
        elif not literal and ch == "]" and flags["lb"]:
            flags["glob"] = True
        if literal:
            flags["quoted"] = True
        word.append(ch)

    def close(sep: Optional[str]) -> bool:
        """收一段；sep = 结束这一段的分隔符（None = 命令末尾）。返回 False 表示结构不合法。"""
        nonlocal cur
        end_word()
        if not cur["argv"]:
            # 空段：`&&` / `||` / `|` 两侧、以 `;` 收尾（`;ls`、`ls; ;`，shell 报语法错）都不合法；
            # 只有换行之间与命令末尾的空段（`ls;`、空行）跳过
            if cur["redirs"] or cur["op"] in ("&&", "||", "|") or sep in ("&&", "||", "|", ";"):
                return False
            op = cur["op"] if sep is None else sep
            cur = {"op": op if segs else None, "argv": [], "globs": [], "tildes": [], "lits": [], "redirs": []}
            return True
        segs.append(cur)
        cur = {"op": sep, "argv": [], "globs": [], "tildes": [], "lits": [], "redirs": []}
        return True

    def bad_dollar(j: int, quoted: bool) -> bool:
        """s[j] == '$'：从严拒绝的展开——`$(` / `$((`、`$[`、`$~`、`${…}` 里有 [A-Za-z0-9_] 以外的字符、
        未加引号的 `$'`（ANSI 转义串）。返回 True = 判不出（非只读）。"""
        nx = s[j + 1:j + 2]
        if nx in ("(", "[", "~") or (nx == "'" and not quoted):
            return True
        if nx == "{":
            k = s.find("}", j + 2)
            return k < 0 or not re.fullmatch(r"[A-Za-z0-9_]+", s[j + 2:k])
        return False

    i = 0
    while i < n:
        ch = s[i]
        nxt = s[i + 1] if i + 1 < n else ""
        if ch == "\\":
            if not nxt:
                return None
            if nxt == "\n":                     # 续行
                i += 2
                continue
            add(nxt, True)
            i += 2
            continue
        if ch == "'":
            j = s.find("'", i + 1)
            if j < 0:
                return None
            start()
            flags["quoted"] = True
            word.extend(s[i + 1:j])
            wlit.extend("1" * (j - i - 1))
            i = j + 1
            continue
        if ch == '"':
            j = i + 1
            buf: List[str] = []
            blit: List[str] = []
            while j < n and s[j] != '"':
                c = s[j]
                if c == "\\" and j + 1 < n and s[j + 1] in '"\\$`\n':
                    buf.append(s[j + 1])
                    blit.append("1")
                    j += 2
                    continue
                if c == "`" or (c == "$" and bad_dollar(j, True)):
                    return None
                buf.append(c)
                blit.append("0" if c == "$" else "1")         # 双引号里 $ 仍展开
                j += 1
            if j >= n:
                return None
            start()
            flags["quoted"] = True
            word.extend(buf)
            wlit.extend(blit)
            i = j + 1
            continue
        if ch == "`" or (ch == "$" and bad_dollar(i, False)):
            return None
        if ch in " \t":
            end_word()
            i += 1
            continue
        if ch == "#" and word is None:
            return None
        if ch in "()<":
            return None
        if ch == ">" or (ch == "&" and nxt == ">"):
            if ch == "&":
                end_word()
                fd: Any = "both"
                i += 1
            elif word is not None and not flags["quoted"] and word and all(c.isdigit() for c in word):
                fd = int("".join(word))
                word, wlit = None, []
                flags.update(glob=False, tilde=False, quoted=False, lb=False)
            else:
                end_word()
                fd = 1
            i += 1                              # 跳过 '>'
            if s[i:i + 1] == ">":
                i += 1
            if s[i:i + 1] == "|":
                i += 1
            if s[i:i + 1] == "&":
                if fd == "both":
                    return None
                i += 1
                j = i
                while j < n and s[j].isdigit():
                    j += 1
                if j > i:
                    target = "&" + s[i:j]
                elif s[i:i + 1] == "-":
                    target, j = "&-", i + 1
                else:
                    return None
                if j < n and s[j] not in " \t\n;|&":
                    return None
                cur["redirs"].append((fd, target))
                i = j
                continue
            if s[i:i + 1] == "(":
                return None
            while i < n and s[i] in " \t":
                i += 1
            j = i
            while j < n and s[j] not in " \t\n;|&<>()'\"\\`$":
                j += 1
            if s[i:j] != "/dev/null" or (j < n and s[j] not in " \t\n;|&"):
                return None
            cur["redirs"].append((fd, "null"))
            i = j
            continue
        if ch == "&":
            if nxt != "&":
                return None                     # 后台
            if not close("&&"):
                return None
            i += 2
            continue
        if ch == "|":
            if nxt == "&":
                return None
            sep = "||" if nxt == "|" else "|"
            if not close(sep):
                return None
            i += len(sep)
            continue
        if ch == ";":
            if nxt == ";":
                return None
            if not close(";"):
                return None
            i += 1
            continue
        if ch == "\n":
            if not close("\n"):
                return None
            i += 1
            continue
        add(ch, False)
        i += 1
    if not close(None):
        return None
    return segs or None


def segment_readonly(seg: Dict[str, Any]) -> bool:
    """一段是否只读：首词在白名单里（字面相同）；find 不带执行 / 删除 / 写文件谓词；file 不带 -C（编译 magic 文件）；
    test / [ 不带 -v（zsh 的 -v 对数组下标求值，可执行命令）；mdls 不带 -p / -plist（写 plist 文件）。
    短选项合写（-bC）逐字母查危险字母。"""
    argv = seg.get("argv") or []
    if not argv or argv[0] not in SHELL_READONLY_COMMANDS:
        return False
    cmd, rest = argv[0], argv[1:]
    if cmd == "find" and any(a in _FIND_ACTIONS or a.startswith("-fprint") for a in rest):
        return False
    if cmd == "mdls" and any(a == "-p" or a.startswith(("-plist", "--plist")) for a in rest):
        return False
    letters = _DANGER_LETTERS.get(cmd, frozenset())
    longs = _DANGER_LONG.get(cmd, ())
    for a in rest:
        if a in longs or any(a.startswith(x + "=") for x in longs):
            return False
        if letters and a.startswith("-") and not a.startswith("--") and letters & set(a[1:]):
            return False
    return True


def shell_readonly_layer(command: Any) -> Optional[str]:
    """只读命令的层级：None = 不是只读（判不出也算）；"meta" = 每段首词都在 meta 层；"read" = 有 read 层的段。"""
    if not isinstance(command, str) or not command.strip():
        return None
    segs = parse_shell(command)
    if not segs or not all(segment_readonly(g) for g in segs):
        return None
    return "meta" if all(g["argv"][0] in SHELL_META_COMMANDS for g in segs) else "read"


def shell_readonly(command: Any) -> bool:
    """这条 shell 命令能否静态判为只读（判不出一律 False，即算实质调用）。规则见 parse_shell / segment_readonly：
    按 `&&` `||` `;` `|` 与换行拆段，每段首词在 SHELL_READONLY_COMMANDS 里；输出重定向只认丢弃式（到 /dev/null 或
    `2>&1` 一类复制）；命令替换、进程替换、子 shell、后台、输入重定向、可疑展开、环境变量赋值前缀都不算。"""
    return shell_readonly_layer(command) is not None


def call_command(call: Dict[str, Any]) -> str:
    args = call.get("arguments")
    cmd = args.get("command") if isinstance(args, dict) else None
    return cmd if isinstance(cmd, str) else ""


def shell_probe_mode(task: Dict[str, Any]) -> str:
    """任务的只读 shell 档位：expect.tools 含 run_shell_command → none（考的就是 shell，行为不变）；
    写了 expect.shell_probe 用它；缺省 no_tool → none，其余 → all。"""
    exp = task.get("expect") or {}
    if SHELL_TOOL in (exp.get("tools") or ()):
        return "none"
    mode = exp.get("shell_probe")
    if mode in SHELL_PROBE_MODES:
        return mode
    return "none" if task.get("kind") == "no_tool" else "all"


class LookupSet(frozenset):
    """一条任务的前置查找：expect.lookups 的名字集合（frozenset 本身），外加只读 shell 档位 `shell_probe`
    （all / meta / none，见 shell_probe_mode）与本任务单纯跳过的元工具 `skip_meta`（见 skipped_meta；它们不是前置
    查找，covers 不含它们，只在 is_substantive 里跳过）。名字集合与 frozenset 比较 / 迭代完全一样。"""

    def __new__(cls, names: Iterable[str] = (), shell_probe: str = "none", skip_meta: Iterable[str] = ()):
        obj = super().__new__(cls, names)
        obj.shell_probe = shell_probe if shell_probe in SHELL_PROBE_MODES else "none"
        obj.skip_meta = frozenset(skip_meta)
        return obj

    @property
    def shell(self) -> bool:
        return self.shell_probe != "none"

    def covers(self, call: Dict[str, Any]) -> bool:
        """这条调用是不是前置查找（解析失败项从来不是）。"""
        if call.get("parse_error"):
            return False
        name = call.get("name")
        if name in self:
            return True
        if not self.shell or name != SHELL_TOOL:
            return False
        layer = shell_readonly_layer(call_command(call))
        return layer == "meta" or (layer == "read" and self.shell_probe == "all")


def _as_lookups(lookups: Iterable[str]) -> LookupSet:
    return lookups if isinstance(lookups, LookupSet) else LookupSet(lookups or ())


# ---------------- 任务 ----------------

def _matchers_problems(where: str, args: Any) -> List[str]:
    if args is None:
        return []
    if not isinstance(args, dict):
        return [f"{where} 须为对象（参数名 → 匹配器）"]
    out = []
    for k, m in args.items():
        if not isinstance(m, dict) or not m or set(m) - MATCHER_KEYS:
            out.append(f"{where}.{k} 须为非空对象，键只能是 present / equals / regex")
            continue
        if "present" in m and not isinstance(m["present"], bool):
            out.append(f"{where}.{k}.present 须为布尔")
        if "regex" in m:
            try:
                re.compile(str(m["regex"]))
            except re.error as e:
                out.append(f"{where}.{k}.regex 编译失败：{e}")
    return out


def _receipts_problems(t: Dict[str, Any], exp: Dict[str, Any]) -> List[str]:
    """task.receipts（第七轮，任务级固定回执）：非空对象，键 = 非空工具名，值 = 非空字符串且不超过 RECEIPT_MAX_CHARS；
    不能给本任务的目标（target、expect.tools、playbook 的 skill_invoke）或 expect.forbid 里的工具设——被考的那件拿到
    固定回执没有意义、还会掩盖问题；元工具不是桩，不能设；与 stubs 不能同名（两种覆盖谁生效说不清）。工具名是否
    真是注册表里的桩由驱动核对（check_task_names）。"""
    rc = t.get("receipts")
    if rc is None:
        return []
    if not isinstance(rc, dict) or not rc:
        return ["receipts 须为非空对象（工具名 → 固定回执文本）"]
    p: List[str] = []
    tools = exp.get("tools") if isinstance(exp.get("tools"), list) else []
    forbid = exp.get("forbid") if isinstance(exp.get("forbid"), list) else []
    wanted = set(tools) | {t.get("target")} | ({"skill_invoke"} if t.get("kind") == "playbook" else set())
    stubs = t.get("stubs") if isinstance(t.get("stubs"), dict) else {}
    for k, v in rc.items():
        if not isinstance(k, str) or not k.strip():
            p.append(f"receipts 的键须为非空工具名：{k!r}")
            continue
        if not isinstance(v, str) or not v.strip():
            p.append(f"receipts.{k} 须为非空字符串")
        elif len(v) > RECEIPT_MAX_CHARS:
            p.append(f"receipts.{k} 超过 {RECEIPT_MAX_CHARS} 字符（{len(v)}）")
        if k in META_TOOLS:
            p.append(f"receipts 的键 {k!r} 是元工具（元工具不是桩，不能设固定回执）")
        if k in wanted:
            p.append(f"receipts 不能给本任务的目标工具 {k!r} 设固定回执（被考的那件拿到固定回执会掩盖问题）")
        if k in forbid:
            p.append(f"receipts 不能给 expect.forbid 里的工具 {k!r} 设固定回执")
        if k in stubs:
            p.append(f"receipts 与 stubs 不能同名：{k!r}")
    return p


def task_problems(t: Any) -> List[str]:
    """一条任务的结构问题（空 = 合法）。只查形状，不查工具名是否真实存在（驱动对注册表另查）。"""
    if not isinstance(t, dict):
        return ["任务须为 JSON 对象"]
    p: List[str] = []
    for k in ("id", "lang", "target", "kind", "request"):
        if not isinstance(t.get(k), str) or not t.get(k).strip():
            p.append(f"缺字段或不是非空字符串：{k}")
    if p:
        return p
    extra = sorted(str(k) for k in set(t) - TASK_KEYS)
    if extra:
        p.append(f"未知的顶层字段 {extra}（只认 {sorted(TASK_KEYS)}）")
    if t["lang"] not in LANGS:
        p.append(f"lang 须为 {' / '.join(LANGS)}")
    if t["kind"] not in KINDS:
        p.append(f"kind 须为 {' / '.join(KINDS)}")
        return p
    if not _TARGET_RE.match(t["target"]):
        p.append("target 须为工具名、skill:<名字> 或 prompt:<条目>")
    ms = t.get("max_steps", DEFAULT_MAX_STEPS)
    if isinstance(ms, bool) or not isinstance(ms, int) or not 1 <= ms <= 10:
        p.append("max_steps 须为 1–10 的整数")
    exp = t.get("expect")
    if exp is None:
        exp = {}
    if not isinstance(exp, dict):
        return p + ["expect 须为对象"]
    extra = sorted(str(k) for k in set(exp) - EXPECT_KEYS)
    if extra:
        p.append(f"expect 里有未知的键 {extra}（只认 {sorted(EXPECT_KEYS)}）")
    kind = t["kind"]
    if "shell_probe" in exp:
        if exp["shell_probe"] not in SHELL_PROBE_MODES:
            p.append(f"expect.shell_probe 只能是 {' / '.join(SHELL_PROBE_MODES)}")
        if SHELL_TOOL in (exp.get("tools") or []):
            p.append("expect.tools 含 run_shell_command 的任务不能写 expect.shell_probe（考的就是 shell，恒不豁免）")

    def _names(key: str, required: bool) -> Optional[List[str]]:
        v = exp.get(key)
        if v is None:
            if required:
                p.append(f"kind={kind} 须给 expect.{key}（非空字符串列表）")
            return None
        if not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
            p.append(f"expect.{key} 须为非空字符串列表")
            return None
        return v

    def _rivals(wanted: Optional[List[str]]) -> None:
        rivals = _names("forbid", False)
        if not rivals:
            return
        never = sorted(set(rivals) & SKIP_FOR_FIRST)
        if never:
            p.append(f"expect.forbid 是「对手工具」，不能含 {never}（它们从不算第一条实质调用）")
        both = sorted(set(rivals) & set(wanted or []))
        if both:
            p.append(f"expect.forbid 与 expect.tools 重叠：{both}")

    def _lookups(wanted: Optional[List[str]]) -> None:
        if exp.get("lookups") is None:
            return
        if kind not in LOOKUP_KINDS:
            p.append(f"expect.lookups 只用于 kind={' / '.join(LOOKUP_KINDS)}（kind={kind} 不能写）")
            return
        lk = _names("lookups", False)
        if not lk:
            return
        dup = sorted({x for x in lk if lk.count(x) > 1})
        if dup:
            p.append(f"expect.lookups 有重复项：{dup}")
        metas = sorted(set(lk) & META_TOOLS)
        if metas:
            p.append(f"expect.lookups 不能含元工具 {metas}（元工具不是前置查找；取声明 / 建计划本来就不算选工具）")
        if kind in ("tool", "no_tool") and "skill_invoke" in lk:
            p.append(f"kind={kind} 的 expect.lookups 不能含 skill_invoke（调剧本不是前置查找）")
        if t["target"] in lk:
            p.append(f"expect.lookups 不能含本任务的 target {t['target']!r}（被考的那件不能同时被跳过）")
        for label, other in (("expect.tools", wanted or []),
                             ("expect.forbid", exp.get("forbid") if isinstance(exp.get("forbid"), list)
                              else [])):
            both = sorted(set(lk) & set(other))
            if both:
                p.append(f"expect.lookups 与 {label} 重叠：{both}")

    if kind == "tool":
        tools = _names("tools", True)
        metas = sorted(set(tools or []) & META_TOOLS)
        if metas:
            p.append(f"kind=tool 的 expect.tools 不能写元工具 {metas}（元工具不过参数预检；考元工具用 kind=meta）")
        _rivals(tools)
        _lookups(tools)
        p.extend(_matchers_problems("expect.args", exp.get("args")))
    elif kind == "playbook":
        _names("skills", True)
        alt = _names("tools", False)          # 同样算对的普通工具（剧本路 skill_invoke 恒算对）
        if alt:
            if "skill_invoke" in alt:
                p.append("kind=playbook 的 expect.tools 只列「同样算对的普通工具」，不能含 skill_invoke"
                         "（剧本路本来就算对）")
            metas = sorted(set(alt) & META_TOOLS)
            if metas:
                p.append(f"kind=playbook 的 expect.tools 不能写元工具 {metas}")
            if exp.get("args") is not None:
                p.append("kind=playbook 写了 expect.tools 时不能写 expect.args（匹配器不分工具）")
        wanted = ["skill_invoke"] + [x for x in (alt or []) if x != "skill_invoke"]
        _rivals(wanted)
        _lookups(wanted)
        p.extend(_matchers_problems("expect.args", exp.get("args")))
    elif kind == "meta":
        tools = _names("tools", True)
        if tools and set(tools) - META_KIND_TOOLS:
            p.append(f"kind=meta 的 expect.tools 只能是 {sorted(META_KIND_TOOLS)}")
        _rivals(tools)
        if exp.get("args") is not None:
            p.append("kind=meta 不判参数，不能写 expect.args")
    elif kind == "no_tool":
        for k in ("tools", "skills", "forbid", "args"):
            if exp.get(k) is not None:
                p.append(f"kind=no_tool 不能写 expect.{k}（没有工具可选，对手指标也无从谈起）")
        rr = exp.get("reply_regex")
        if rr is not None:
            try:
                re.compile(str(rr))
            except re.error as e:
                p.append(f"expect.reply_regex 编译失败：{e}")
    if kind in ("no_tool", "meta"):
        _lookups(None)
    if kind != "no_tool" and exp.get("reply_regex") is not None:
        p.append("expect.reply_regex 只用于 kind=no_tool")
    stubs = t.get("stubs")
    if stubs is not None:
        lk = exp.get("lookups") if isinstance(exp.get("lookups"), list) else []
        if not isinstance(stubs, dict) or not stubs:
            p.append("stubs 须为非空对象（工具名 → 回执文本）")
        else:
            for k, v in stubs.items():
                if k not in lk:
                    p.append(f"stubs 的键 {k!r} 须出现在本任务的 expect.lookups 里（桩回执只在前置查找时影响判分）")
                if not isinstance(v, str) or not v.strip():
                    p.append(f"stubs.{k} 须为非空字符串")
    p.extend(_receipts_problems(t, exp))
    setup = t.get("setup")
    if setup is not None:
        if not isinstance(setup, dict) or set(setup) - SETUP_KEYS:
            p.append(f"setup 须为对象，键只能是 {sorted(SETUP_KEYS)}")
        else:
            for n in setup.get("notes") or []:
                if (not isinstance(n, dict) or set(n) - NOTE_KEYS
                        or not all(isinstance(n.get(k), str) and n.get(k) for k in
                                   ("name", "type", "description"))):
                    p.append("setup.notes 每项须为 {name, type, description[, body]}（字符串）")
            files = setup.get("files") or []
            items = files.items() if isinstance(files, dict) else ((f, None) for f in files)
            for f, _content in items:
                # 只收规范写法：file_extract 桩按 setup 原串比对，「./a」「a//b」「a/」会永远对不上
                if (not isinstance(f, str) or not f or f.startswith(("/", "~"))
                        or any(seg in ("", ".", "..") for seg in f.split("/"))):
                    p.append("setup.files 须为家目录下的规范相对路径（不得以 / 或 ~ 开头、不得含 .. / . / 空段）："
                             f"{f!r}")
    fake = t.get("fake")
    if fake is not None and not isinstance(fake, list):
        p.append("fake 须为列表（fake 后端的预设回复）")
    return p


def normalize_task(t: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(t)
    out.setdefault("max_steps", DEFAULT_MAX_STEPS)
    out["expect"] = dict(out.get("expect") or {})
    out["setup"] = dict(out.get("setup") or {})
    return out


def parse_tasks(lines: Iterable[str], source: str = "<tasks>") -> List[Dict[str, Any]]:
    """JSONL 文本行 → 规范化任务列表。空行与 `#` 开头的行跳过；任何一条不合法即 ValueError
    （带行号），id 重复同样拒。"""
    tasks: List[Dict[str, Any]] = []
    seen = set()
    errors: List[str] = []
    for no, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            t = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"{source}:{no}: JSON 解析失败：{e}")
            continue
        probs = task_problems(t)
        if not probs and t["id"] in seen:
            probs = [f"id 重复：{t['id']}"]
        if probs:
            errors.extend(f"{source}:{no}: [{t.get('id') if isinstance(t, dict) else '?'}] {x}"
                          for x in probs)
            continue
        seen.add(t["id"])
        tasks.append(normalize_task(t))
    if errors:
        raise ValueError("任务文件不合法：\n" + "\n".join(errors))
    return tasks


def expected_names(task: Dict[str, Any]) -> List[str]:
    """离线路由层要查的名字：tool → expect.tools；playbook → skill_invoke + expect.tools（同样算对的
    普通工具）；其余 → []。"""
    if task["kind"] == "tool":
        return list(task["expect"].get("tools") or [])
    if task["kind"] == "playbook":
        return ["skill_invoke"] + list(task["expect"].get("tools") or [])
    return []


# ---------------- 判分 ----------------

def skipped_meta(task: Dict[str, Any]) -> frozenset:
    """本任务里单纯跳过的元工具（第六轮）：complete_step / remember 里既不在 expect.tools、也不在 expect.forbid 的那几件。
    四种 kind 都适用——meta 任务点名的那件（目标）不跳过，没点名的那件跳过（目标为 update_plan 时先 remember 不算
    「先动手」）；forbid 里写了它就保持原样（实质调用、算对手）。"""
    exp = task.get("expect") or {}
    return SKIPPABLE_META - set(exp.get("tools") or ()) - set(exp.get("forbid") or ())


def is_free_generation(task: Dict[str, Any], gen_calls: Sequence[Dict[str, Any]]) -> bool:
    """第七轮：这一次生成（gen_calls = 它记下的全部调用）是否「免费」（不占 max_steps）：至少一条调用、没有解析失败项、
    且每条调用的名字都属于免费集合 = (SKIP_FOR_FIRST ∪ skipped_meta(task)) − expect.tools − expect.forbid。即本任务点名
    为目标或对手的元工具（以 update_plan / complete_step 为目标、把 remember 列为对手……）所在的生成照常计费。前置查找
    （expect.lookups、只读 shell）照常计费。零调用的生成（纯文本、生产丢弃了调用的生成）不是免费生成。"""
    calls = list(gen_calls)
    if not calls:
        return False
    exp = task.get("expect") or {}
    free = (SKIP_FOR_FIRST | skipped_meta(task)) - set(exp.get("tools") or ()) - set(exp.get("forbid") or ())
    return all(not c.get("parse_error") and c.get("name") in free for c in calls)


def free_generation_flags(task: Dict[str, Any], calls: Sequence[Dict[str, Any]], n_gens: int) -> List[bool]:
    """前 n_gens 次生成各自是否免费（按 calls 的 `gen` 分组，逐次 is_free_generation），每条运行最多 FREE_META_GENS 次：
    第 FREE_META_GENS+1 次起的同类生成记 False（照常计费）。驱动的停机与分析脚本的重算共用这一个实现。"""
    by_gen: Dict[int, List[Dict[str, Any]]] = {}
    for c in calls:
        by_gen.setdefault(int(c.get("gen") or 0), []).append(c)
    out: List[bool] = []
    used = 0
    for g in range(int(n_gens)):
        free = used < FREE_META_GENS and is_free_generation(task, by_gen.get(g, []))
        used += int(free)
        out.append(free)
    return out


def task_lookups(task: Dict[str, Any]) -> LookupSet:
    """本任务的「前置查找」（LookupSet）：expect.lookups 的工具，只对这条任务，像 SKIP_FOR_FIRST 一样不算选工具；
    另外 run_shell_command 的只读命令按任务的档位（shell_probe_mode：all / meta / none）同样算前置查找
    （expect.tools 含它的任务——考的就是 shell——恒为 none，行为不变）。另带本任务跳过的元工具（skipped_meta）。"""
    exp = task.get("expect") or {}
    return LookupSet(exp.get("lookups") or (), shell_probe=shell_probe_mode(task), skip_meta=skipped_meta(task))


def is_substantive(call: Dict[str, Any], lookups: Iterable[str] = ()) -> bool:
    """实质调用 = 有名字、不是解析失败、不是 get_tool_schema / update_plan、不是本任务跳过的元工具（LookupSet.skip_meta）、
    不是本任务的前置查找（lookups 为名字集合时只按名字比；为 task_lookups 的 LookupSet 时另含只读 shell 与元工具跳过）。"""
    name = call.get("name")
    lk = _as_lookups(lookups)
    return (bool(name) and not call.get("parse_error") and name not in SKIP_FOR_FIRST
            and name not in lk.skip_meta and not lk.covers(call))


def first_substantive(calls: Sequence[Dict[str, Any]], lookups: Iterable[str] = ()) -> Optional[int]:
    skip = _as_lookups(lookups)
    for i, c in enumerate(calls):
        if is_substantive(c, skip):
            return i
    return None


def lookups_before(calls: Sequence[Dict[str, Any]], lookups: Iterable[str],
                   upto: Optional[int]) -> int:
    """被判分的调用（upto）之前、属于前置查找（LookupSet.covers）的非解析失败调用数；upto 为 None 数全程。"""
    skip = _as_lookups(lookups)
    end = len(calls) if upto is None else upto
    return sum(1 for c in calls[:end] if skip.covers(c))


def run_lookups_before(task: Dict[str, Any], calls: Sequence[Dict[str, Any]]) -> int:
    """一次运行的 lookups_before（score 与驱动异常行共用的唯一口径）：数到第一条实质调用为止，
    没有实质调用时数全程；任务既没写 lookups、只读 shell 也不适用时为 0。"""
    lk = task_lookups(task)
    if not lk and not lk.shell:
        return 0
    return lookups_before(calls, lk, first_substantive(calls, lk))


def _first_named(calls: Sequence[Dict[str, Any]], names: Iterable[str]) -> Optional[int]:
    want = set(names)
    for i, c in enumerate(calls):
        if not c.get("parse_error") and c.get("name") in want:
            return i
    return None


def acted_before_plan(task: Dict[str, Any], calls: Sequence[Dict[str, Any]]) -> Optional[int]:
    """meta 且 expect.tools 含 update_plan：生成序上早于第一条 update_plan 的实质调用（`gen` 严格更小）里第一条的
    下标，没有为 None。与 update_plan 在同一次生成里并行发出的不算（不看批内顺序）；还没有 update_plan 时，已有的
    实质调用都算「之前」（decided 只在整次生成之后调用，之后的计划只会在更晚的生成里）。其余任务恒为 None。"""
    if task["kind"] != "meta" or "update_plan" not in (task["expect"].get("tools") or []):
        return None
    p = _first_named(calls, ["update_plan"])
    plan_gen = calls[p].get("gen", 0) if p is not None else None
    lk = task_lookups(task)
    for i, c in enumerate(calls):
        if is_substantive(c, lk) and (plan_gen is None or c.get("gen", 0) < plan_gen):
            return i
    return None


def _absent(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def json_equal(a: Any, b: Any) -> bool:
    """JSON 语义的相等：布尔与数字不互等（True ≠ 1），整数与浮点按数值比，字符串 / 列表 / 对象逐项比。"""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(json_equal(a[k], b[k]) for k in a)
    return a is None and b is None


def match_args(arguments: Any, matchers: Optional[Dict[str, Dict[str, Any]]]) -> Tuple[bool, List[str]]:
    """按参数名的匹配器。present: true/false（None 与空白字符串都算缺）；equals: JSON 语义相等
    （json_equal）；regex: re.search 于字符串值（非字符串值先 json.dumps）。缺席的参数只有
    present:false 能过。"""
    if not matchers:
        return True, []
    args = arguments if isinstance(arguments, dict) else {}
    problems: List[str] = []
    for key, m in matchers.items():
        present = not _absent(args.get(key))
        if "present" in m and bool(m["present"]) != present:
            problems.append(f"{key}: {'缺' if m['present'] else '不应出现'}")
            continue
        if not present:
            if set(m) - {"present"}:
                problems.append(f"{key}: 缺")
            continue
        val = args[key]
        if "equals" in m and not json_equal(val, m["equals"]):
            problems.append(f"{key}: ≠ {m['equals']!r}")
        if "regex" in m:
            text = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            if not re.search(str(m["regex"]), text):
                problems.append(f"{key}: 不匹配 /{m['regex']}/")
    return not problems, problems


def right_call(task: Dict[str, Any], c: Optional[Dict[str, Any]]) -> bool:
    """tool / playbook：这条调用本身算不算选对。tool：名字 ∈ expect.tools；playbook：skill_invoke 且
    arguments.name ∈ expect.skills（剧本路），或名字 ∈ expect.tools（同样算对的普通工具路，不查剧本名）。
    剧本名不对（含生产预检会拒的未知剧本名）当场算选错——生产 skill_invoke 把未知名当手滑、允许重发，
    这里不等重发（README 写明这处不对称）。"""
    if c is None or c.get("parse_error"):
        return False
    name, exp = c.get("name"), task["expect"]
    if task["kind"] == "tool":
        return name in (exp.get("tools") or [])
    if task["kind"] == "playbook":
        if name == "skill_invoke":
            args = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
            return str(args.get("name", "")).strip() in (exp.get("skills") or [])
        return name in (exp.get("tools") or [])
    return False


def _call_args_ok(task: Dict[str, Any], c: Dict[str, Any]) -> Tuple[bool, List[str]]:
    ok, probs = match_args(c.get("arguments"), task["expect"].get("args"))
    return bool(c.get("precheck_ok") is True and ok), probs


def after_rejection(task: Dict[str, Any], calls: Sequence[Dict[str, Any]],
                    fi: int) -> Tuple[Optional[str], Optional[int]]:
    """第一条实质调用（下标 fi）选对了、但被预检打回之后，向后找定案的那一条实质调用：
    ("rival", j) = 先出现了 expect.forbid 里的调用（改走了对手）；("resend", j) = 先出现了一条选对的
    （expect.tools 里任一件，或 playbook 的对的剧本路）、过了预检的调用（它即被执行）；(None, None) = 还没有。
    expect.lookups、get_tool_schema / update_plan 与解析失败项不定案；别的非对手调用跳过。"""
    rivals = set(task["expect"].get("forbid") or [])
    lk = task_lookups(task)
    for j in range(fi + 1, len(calls)):
        cj = calls[j]
        if not is_substantive(cj, lk):
            continue
        if cj.get("name") in rivals:
            return "rival", j
        if right_call(task, cj) and cj.get("precheck_ok") is True:
            return "resend", j
    return None, None


def decided(task: Dict[str, Any], calls: Sequence[Dict[str, Any]]) -> bool:
    """判分是否已定、不需要再生成（驱动据此提前结束）：
    - tool / playbook：出现了第一条实质调用，且（选错了，或它过了预检，或被打回后已定案：after_rejection
      找到了对手调用或过了预检的选对重发）。首发被预检打回时继续，给「打回附声明 → 重发」留出步数；
    - no_tool：出现了实质调用（判负已定）；
    - meta：出现了 expect.tools 里的元工具，或（expect.tools 含 update_plan）已有早于计划的实质调用
      （acted_before_plan，判负已定）。
    expect.lookups 里的调用（及适用时的只读 shell、跳过的元工具，见 task_lookups）与 get_tool_schema 一样不算第一条实质调用：
    只有它们时未定、继续生成。驱动的提前结束用的就是这个函数，与 score 同一判定。"""
    kind = task["kind"]
    if kind == "meta":
        return (_first_named(calls, task["expect"].get("tools") or []) is not None
                or acted_before_plan(task, calls) is not None)
    fi = first_substantive(calls, task_lookups(task))
    if fi is None:
        return False
    if kind == "no_tool":
        return True
    if not right_call(task, calls[fi]):
        return True                 # 选错（含剧本名不对）：重发也改不了 choice
    if calls[fi].get("precheck_ok") is True:
        return True
    return after_rejection(task, calls, fi)[0] is not None


def _short(text: Any, n: int = 120) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def score(task: Dict[str, Any], calls: Sequence[Dict[str, Any]], final_text: str = "",
          generations: int = 0) -> Dict[str, Any]:
    """一次运行的判分。字段：
    choice_ok；args_ok_first / args_ok_recovered（不适用为 None）；pass；first_pass（首发即通过）；
    reason；scored_call（被判分的调用下标）；recovered_call（重发通过的那条，没有为 None）；
    first_call（第一条实质调用的工具名）；rival_chosen；parse_errors；generations。

    - tool：第一条实质调用的名字 ∈ expect.tools → choice_ok。选对时判参数（选错时两项为 None、不进分母）：
      args_ok_first = 这条调用过了生产参数预检 ∧ expect.args 全过；
      args_ok_recovered = args_ok_first，或（它被预检打回，且之后定案的那条是过了预检的选对重发——expect.tools
      里任一件，见 after_rejection——∧ 匹配器全过）。首发过了预检但匹配器不过（已执行、参数不对）不算可恢复；
      打回与重发之间先出现了 expect.forbid 里的调用 → rival_chosen = True、不算恢复（reason 记 rival_after_rejection）。
    - playbook：第一条实质调用是 skill_invoke 且 arguments.name ∈ expect.skills（剧本路）；或它在
      expect.tools 里（同样算对的普通工具路，不查剧本名；first_call 分得出走的是哪条路）。只有选对时才判
      参数两项（同上，判的是被选中的那件）；剧本名不对 = 选错，参数两项为 None。
    - no_tool：没有任何实质调用（expect.lookups 里的前置只读查询跳过、计入 lookups_before），且最终回复
      非空（可选 reply_regex re.search）。
    - meta：出现了 expect.tools 里的元工具。expect.tools 含 update_plan 时另要求先计划后动手：有一条实质调用的
      gen 小于第一条 update_plan 的 gen（acted_before_plan；与它同一次生成并行发出的不算）→ choice_ok 为假，
      reason 记 acted_before_plan:<那件工具名>。remember / complete_step 任务目标元工具之前先有实质调用不扣分
      （complete_step 本来就要先做完那一步）。
    - expect.forbid = 对手工具：rival_chosen 只看判定点及之前的调用——first_call ∈ forbid，或（tool / playbook）
      首发被打回后、定案之前改走了对手；meta 的 first_call 只在目标元工具及之前找。没写 forbid 为 None。不影响
      choice_ok（打回后改走对手时 pass 为假，因为没有恢复）。
    - expect.lookups（tool / playbook / no_tool）= 本任务的前置查找工具：找第一条实质调用时跳过；
      lookups_before = 被判分调用之前（没有被判分调用则全程）它们的次数，没写为 0。
    - 只读 shell（第五轮）：按任务档位 expect.shell_probe（缺省 no_tool → none、其余 → all；expect.tools 含
      run_shell_command 恒 none）：all = 只读命令（两层）、meta = 只含 meta 层命令的只读命令，与 expect.lookups 同样处理
      ——不定案、不算对手、计入 lookups_before；meta 任务的「先计划后动手」里也不算动手。none = 照常是实质调用。
    - 元工具跳过（第六轮）：complete_step / remember 不在本任务 expect.tools、也不在 expect.forbid 里时（skipped_meta），
      与 update_plan 一样单纯跳过——不定案、不算选错 / 对手、不计入 lookups_before；meta 任务里点名的目标元工具不变。
    - scored_layer2_skipped：判参数时用到的调用（首发，及定案的重发）里有跳过了第 2 层预检的（沙箱外路径），
      参数结论因此只经第 1 层核对。不改判定，只标记、在汇总里计数。
    pass = choice_ok ∧ (参数不适用 ∨ args_ok_recovered)；first_pass = choice_ok ∧ (参数不适用 ∨ args_ok_first)。"""
    exp = task.get("expect") or {}
    kind = task["kind"]
    rivals = exp.get("forbid")
    lk = task_lookups(task)
    fi = first_substantive(calls, lk)
    first = calls[fi].get("name") if fi is not None else None
    out: Dict[str, Any] = {
        "choice_ok": False, "args_ok_first": None, "args_ok_recovered": None,
        "pass": False, "first_pass": False, "reason": "",
        "scored_call": None, "recovered_call": None, "first_call": first,
        "rival_chosen": (first in set(rivals)) if rivals else None,
        "parse_errors": sum(1 for c in calls if c.get("parse_error")),
        "lookups_before": run_lookups_before(task, calls),
        "scored_layer2_skipped": False,
        "generations": int(generations),
    }

    if kind in ("tool", "playbook"):
        if fi is None:
            out["reason"] = "no_call"
            return out
        c = calls[fi]
        out["scored_call"] = fi
        args = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        right = right_call(task, c)
        out["choice_ok"] = bool(right)
        reasons = []
        if not right:
            reasons.append(f"wrong_choice:{first}" + (f"({_short(args.get('name'), 40)})"
                                                      if first == "skill_invoke" else "")
                           + (" [rival]" if out["rival_chosen"] else ""))
        else:
            ok_first, probs = _call_args_ok(task, c)
            out["args_ok_first"] = ok_first
            recovered = ok_first
            used = [fi]
            if not ok_first:
                if probs:
                    reasons.append("args:" + "; ".join(probs))
                if c.get("precheck_ok") is not True:
                    reasons.append("precheck:" + _short(c.get("precheck_reason") or "not run", 160))
                    what, j = after_rejection(task, calls, fi)
                    if what == "rival":
                        out["rival_chosen"] = True
                        reasons.append(f"rival_after_rejection:{calls[j].get('name')}")
                    elif what == "resend":      # 第一次过了预检的选对重发即执行，之后不再看
                        used.append(j)
                        ok_j, probs_j = _call_args_ok(task, calls[j])
                        if ok_j:
                            recovered = True
                            out["recovered_call"] = j
                            reasons.append("recovered" + (f":{calls[j].get('name')}"
                                                          if calls[j].get("name") != c.get("name") else ""))
                        elif probs_j:
                            reasons.append("retry_args:" + "; ".join(probs_j))
            out["args_ok_recovered"] = recovered
            out["scored_layer2_skipped"] = any(bool(calls[i].get("layer2_skipped")) for i in used)
        out["reason"] = " | ".join(reasons) or "ok"
    elif kind == "no_tool":
        text = str(final_text or "")
        rr = exp.get("reply_regex")
        if fi is not None:
            out["scored_call"] = fi
            out["reason"] = f"called:{first}"
        elif not text.strip():
            out["reason"] = "empty_reply"
        elif rr is not None and not re.search(str(rr), text):
            out["reason"] = f"reply_regex_miss:/{rr}/"
        else:
            out["choice_ok"] = True
            out["reason"] = "ok"
    elif kind == "meta":
        hi = _first_named(calls, exp.get("tools") or [])
        if hi is None:
            names = [c.get("name") for c in calls if c.get("name")]
            out["reason"] = "no_meta_call" + (f"(calls:{','.join(names)})" if names else "")
            return out
        out["scored_call"] = hi
        # 判定点 = 目标元工具：first_call / rival_chosen 只在它及之前找（之后的调用不影响这条的结论）
        fm = first_substantive(calls[:hi + 1], lk)
        out["first_call"] = calls[fm].get("name") if fm is not None else None
        out["rival_chosen"] = (out["first_call"] in set(rivals)) if rivals else None
        early = acted_before_plan(task, calls)
        if early is not None:
            out["reason"] = f"acted_before_plan:{calls[early].get('name')}"
        else:
            out["choice_ok"] = True
            out["reason"] = "ok"
    na = out["args_ok_first"] is None
    out["pass"] = bool(out["choice_ok"]) and (na or out["args_ok_recovered"] is True)
    out["first_pass"] = bool(out["choice_ok"]) and (na or out["args_ok_first"] is True)
    return out


# ---------------- 聚合 ----------------

def _ratio(k: int, n: int) -> Optional[float]:
    return round(k / n, 4) if n else None


def is_error_row(r: Dict[str, Any]) -> bool:
    """驱动异常 / 超时的行（不是模型的选择，单独计数，不进判分分母）。"""
    return bool(r.get("error"))


def aggregate(rows: Sequence[Dict[str, Any]], key: str = "target") -> Dict[str, Dict[str, Any]]:
    """按 key 聚合（另加 "__overall__"）。驱动异常行只计入 errors，不进任何判分分母（n 不含它们）。
    args_first / args_recovered 的分母只数该项非 None 的行；rival 的分母只数 rival_chosen 非 None 的行
    （任务写了 forbid）。layer2_skipped = 因沙箱外路径跳过真工具预检第 2 层的调用次数；
    lookups_before = 各行 lookups_before 之和（缺该字段的旧行按 0 计）。这两项与 generations 一样含驱动异常行。
    layer2_scored = 判参数用到的调用跳过了第 2 层的运行数（scored_layer2_skipped 为真的行，不含驱动异常行）：
    这些运行的 args 结论只经第 1 层核对。"""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(str(r.get(key)), []).append(r)
    groups["__overall__"] = list(rows)
    out: Dict[str, Dict[str, Any]] = {}
    for g, all_rows in groups.items():
        rs = [r for r in all_rows if not is_error_row(r)]
        n = len(rs)

        def count(field: str) -> Tuple[int, int]:
            have = [r for r in rs if r.get(field) is not None]
            return sum(1 for r in have if r.get(field) is True), len(have)

        a1, a1n = count("args_ok_first")
        ar, arn = count("args_ok_recovered")
        rv, rvn = count("rival_chosen")
        choice = sum(1 for r in rs if r.get("choice_ok") is True)
        passed = sum(1 for r in rs if r.get("pass") is True)
        fpass = sum(1 for r in rs if r.get("first_pass") is True)
        out[g] = {"n": n, "choice_ok": choice, "choice_rate": _ratio(choice, n),
                  "args_first": a1, "args_first_n": a1n, "args_first_rate": _ratio(a1, a1n),
                  "args_recovered": ar, "args_recovered_n": arn,
                  "args_recovered_rate": _ratio(ar, arn),
                  "pass": passed, "pass_rate": _ratio(passed, n),
                  "first_pass": fpass, "first_pass_rate": _ratio(fpass, n),
                  "rival": rv, "rival_n": rvn, "rival_rate": _ratio(rv, rvn),
                  "parse_errors": sum(int(r.get("parse_errors") or 0) for r in rs),
                  "layer2_skipped": sum(int(r.get("layer2_skipped") or 0) for r in all_rows),
                  "layer2_scored": sum(1 for r in rs if r.get("scored_layer2_skipped") is True),
                  "lookups_before": sum(int(r.get("lookups_before") or 0) for r in all_rows),
                  "errors": len(all_rows) - n,
                  "generations": sum(int(r.get("generations") or 0) for r in all_rows)}
    return out


NO_CALL = "(没有调用工具)"


def wrong_choice_distribution(rows: Sequence[Dict[str, Any]], key: str = "target"
                              ) -> Dict[str, List[Tuple[str, int]]]:
    """选错（choice_ok 不为 True）的运行里 first_call 的分布，按 key 分组、次数降序。
    没有实质调用记 NO_CALL；驱动异常行不在这里（它们单独成列）。"""
    out: Dict[str, Dict[str, int]] = {}
    for r in rows:
        if r.get("choice_ok") is True or is_error_row(r):
            continue
        label = r.get("first_call") or NO_CALL
        g = out.setdefault(str(r.get(key)), {})
        g[label] = g.get(label, 0) + 1
    return {k: sorted(v.items(), key=lambda kv: (-kv[1], kv[0])) for k, v in sorted(out.items())}
