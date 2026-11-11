"""文件工具的路径守卫：密钥 / app 控制文件不经文件工具读写（2026-11-11）。

背景：file_extract（免审批）能把任意路径的内容交给模型，包括数据根 api_tools/.secrets.env；
write_file / edit_file / copy_file / move_file 跟随写档策略（write=auto 时免卡），能改写
`<数据根>/mail_settings.json`（send_email 的收件人白名单）这类 app 控制文件。本模块是这些
工具共用的唯一判定：

- read_block_reason(path)：
  (a) 名字规则：shell_exec._secret_path_matches（与 _secret_path_hit 同一组规则，按标签区分）
      作用在折叠后的路径键上；通用目录名 secrets / reminder / backend/auth 只在已知根下算数
      （见 (b)），Keynote 的 .key（包目录或 ZIP 魔数文件）放行；
  (b) 位置规则：数据根密钥目录（shell_exec._DATA_DIR_SECRET_SUBDIRS）与
      api_tool_factory.secrets_path()、家目录凭据位置（HOME_CREDENTIAL_DIRS +
      shell_exec._HOME_SECRET_LOCATIONS，整个 app 数据根那一项不整根拦——会话工作区在里面——
      而是按数据根同样逐项拦，dev 形态与 app 形态保护同一组东西）、仓库根已知密钥位置
      （_ROOT_SECRET_LOCATIONS）、仓库根 / 数据根下的 secrets、reminder；
  (c) 走 /.vol 别名 → 拒。名字与位置一律按折叠后的键比（NFD + casefold：ſ→s、K→k），
      名字规则按字面文件名判（`server[1].pem` 是名字，不是通配模式）。
- write_block_reason(path)：read 拦的一切，再加 app 控制文件（mail_settings.json、
  page_publish.json、approval_policy.json、search_providers.json，取各模块 store_path() /
  FILENAME，含 `.<名>.<hex>.tmp` 与 `<名>.corrupt`）、预算台账 cloud/egress.jsonl 与审计流
  guardrail_events.jsonl（只拦写），以及 schedules/ 与 skills/ 整棵子树（写进去 = 绕过钉死
  审批的 schedule_* / register_skill）。候选路径的任一祖先等于控制文件路径（把缺失的控制文件
  先占成目录）同样拦。同名文件在别的目录不拦。
- recursive=True（复制 / 移动 / 删除整棵目录用）：路径本身是受保护位置的祖先也拦。
- 位置比对两条腿：字符串（展开后的绝对形与 realpath，大小写 / 规范化不敏感，覆盖尚不存在
  的目标）+ 身份（每次调用现 stat：候选路径及其每级祖先的 (st_dev, st_ino) 对比受保护位置，
  覆盖 /System/Volumes/Data 固件链接前缀等别名；链接数 > 1 的文件再与受保护目录里的文件比
  身份 = 硬链接也拦）。剩余窗口：判定与工具随后 open 之间的替换（TOCTOU）不在本模块之内；
  目录复制不检查被复制树里的硬链接（已知、接受）；.key 嗅探读 4 字节（可能把 iCloud 占位文件拉下来）。
- sandbox_read_deny_rules()：run_math / math_research / excel_research 的 seatbelt 沙箱读禁令，
  同源位置 + 名字 / 目录段形态；拼不出安全规则就抛，调用方因此不起沙箱（fail closed）。

绝不抛：判定过程出意外一律按拦截返回（fail closed）。理由是给模型的英文短句，不含内容与路径。

本模块之外：write=auto 下 run_applescript 不钉死审批，能免卡读改这些文件；改 shell 启动文件
是另一条已知路线——两者都挂在 DEFERRED §12，等三档审批重设计。
"""
import os
import stat as _stat
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

CREDENTIAL_READ = "this file holds credentials and cannot be read with file tools"
CREDENTIAL_WRITE = "this file holds credentials and cannot be changed with file tools"
SETTINGS_WRITE = ("this file is an app settings file and can only be changed in the app's "
                  "settings")
LEDGER_WRITE = "this file is an app log the app keeps itself and cannot be changed with file tools"
TREE_READ = "this folder contains credential files and cannot be copied with file tools"
TREE_WRITE = ("this folder contains credential or app settings files and cannot be moved or "
              "deleted with file tools")
GATED_WRITE = ("this file is one of the app's schedules or skills and can only be changed with "
               "the schedule and skill tools")
ALIAS = "this path uses a volume alias and cannot be used with file tools"
UNVERIFIED = ("this file has several hard links and could not be verified against the protected "
              "folders, so it was refused")
UNCHECKED = "this path could not be checked and was refused"

#: 家目录下的常见凭据目录（文件工具与沙箱共用）
HOME_CREDENTIAL_DIRS = (".ssh", ".appstoreconnect", ".config/colab-cli", ".config/gh", ".aws",
                        ".gnupg", ".docker", "Library/Keychains")
#: shell_exec 名字规则里的通用目录名：只在仓库根 / 数据根下才算密钥位置（~/Documents/reminder
#: 是普通文件夹）。.ssh / .aws / .keys 等点目录不是日常词，仍「任意位置」生效。
ROOT_ONLY_SEGMENTS = ("secrets", "reminder")
_ROOT_ONLY_TAGS = frozenset({"segment:secrets", "segment:reminder", "segment:backend/auth"})
_KEY_TAG = "name:suffix:.key"
_ZIP_MAGIC = b"PK\x03\x04"
#: shell_exec._HOME_SECRET_LOCATIONS 里「整个 app 数据根」那一类（library/application support/…）：
#: 会话工作区 / spill 在里面，文件工具不能整根拦——按数据根同样的逐项清单拦（_data_roots）
_APP_ROOT_PREFIX = "library/application support/"
#: 硬链接比对时遍历受保护目录的条目上限；超了按「无法核实」拒（fail closed，理由不同）
_HARDLINK_SCAN_CAP = 20000


def _key(path: str) -> str:
    """比较键：macOS 默认卷大小写不敏感、Unicode 规范化不敏感——两侧同一折叠再比。"""
    return unicodedata.normalize("NFD", path).casefold()


def _forms(path) -> List[str]:
    """展开后的绝对形（normpath）与 realpath 两种形态（去重、保序）。"""
    expanded = os.path.expanduser(os.fspath(path))
    out = [os.path.normpath(os.path.abspath(expanded)), os.path.realpath(expanded)]
    return out if out[0] != out[1] else out[:1]


def _under(child: str, parent: str) -> bool:
    """child 是 parent 本身或其后代（按路径段，不按子串）。两者都已是 _key 形态。"""
    if child == parent:
        return True
    return child.startswith(parent.rstrip("/") + "/")


def _ident(path: str) -> Optional[Tuple[int, int]]:
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino)


def _chain(path: str) -> List[str]:
    """path 本身及其每一级父目录，直到 /。"""
    out = [path]
    while True:
        parent = os.path.dirname(path)
        if parent == path:
            return out
        out.append(parent)
        path = parent


def _anchor(path: str) -> Optional[Tuple[Tuple[int, int], Tuple[str, ...]]]:
    """(最深的现存祖先的身份, 其后余下路径段的键)。"""
    rest: List[str] = []
    for a in _chain(path):
        ident = _ident(a)
        if ident is not None:
            return ident, tuple(reversed(rest))
        rest.append(_key(os.path.basename(a)))
    return None


def _repo_root() -> Path:
    from .config_loader import REPO_ROOT
    return Path(REPO_ROOT)


def _app_roots() -> List[Path]:
    """shell_exec._HOME_SECRET_LOCATIONS 里的 app 数据根（装好的 app 的数据根；dev 形态下
    data_dir() 是 backend/，这一份照样要护住）。"""
    from ..mcp.tools.shell_exec import _HOME_SECRET_LOCATIONS
    home = Path(os.path.expanduser("~"))
    return [home / d for d in _HOME_SECRET_LOCATIONS if d.startswith(_APP_ROOT_PREFIX)]


def _data_roots() -> List[Path]:
    """当前数据根 + 装好的 app 的数据根（去重）。"""
    from .config_loader import data_dir
    return list(dict.fromkeys([data_dir(), *_app_roots()]))


def _rel(path: Path, root: Path) -> Optional[Path]:
    try:
        return Path(path).relative_to(root)
    except ValueError:
        return None


def _secret_tree_paths() -> List[Path]:
    """每个数据根里的密钥目录 + 密钥文件（read 判定与沙箱规则共用）。密钥文件相对数据根的位置
    取自 api_tool_factory.secrets_path()（当前数据根）。"""
    from .config_loader import data_dir
    from ..mcp.tools.api_tool_factory import secrets_path
    from ..mcp.tools.shell_exec import _DATA_DIR_SECRET_SUBDIRS
    current, secret = data_dir(), secrets_path()
    rel = _rel(secret, current) or Path("api_tools") / secret.name
    out = [secret]
    for root in _data_roots():
        out += [root / sub for sub in _DATA_DIR_SECRET_SUBDIRS] + [root / rel]
    return list(dict.fromkeys(out))


def _credential_paths() -> List[Path]:
    """read 拦的全部位置：数据根密钥目录 + 家目录凭据位置 + 仓库根已知密钥位置 + 根下通用名。"""
    from ..mcp.tools.shell_exec import _HOME_SECRET_LOCATIONS, _ROOT_SECRET_LOCATIONS
    home, repo = Path(os.path.expanduser("~")), _repo_root()
    out = list(_secret_tree_paths())
    out += [home / d for d in HOME_CREDENTIAL_DIRS]
    out += [home / d for d in _HOME_SECRET_LOCATIONS if not d.startswith(_APP_ROOT_PREFIX)]
    out += [repo / loc for loc in _ROOT_SECRET_LOCATIONS]
    out += [root / seg for root in (repo, *_data_roots()) for seg in ROOT_ONLY_SEGMENTS]
    return out


def _gated_paths() -> List[Path]:
    """各数据根的 schedules/ 与 skills/ + 活的 ScheduleStore / SkillRegistry 目录。"""
    from ..agents import runtime
    from ..schedule.store import get_store
    dirs = [root / sub for root in _data_roots() for sub in ("schedules", "skills")]
    store = get_store()
    if store is not None:
        dirs.append(Path(store.base_dir))
    registry = runtime.get_skill_registry()
    user_dir = getattr(registry, "user_dir", None) if registry is not None else None
    if user_dir is not None:
        dirs.append(Path(user_dir))
    return dirs


def _control_files() -> List[Path]:
    """app 控制文件：各模块的 store_path()（测试的 _root_override 生效）+ 各数据根下同名。"""
    from ..agents import search_providers
    from ..core import approval_policy
    from ..mail import settings as mail_settings
    from ..publish import settings as publish_settings
    paths = [mail_settings.store_path(), publish_settings.store_path(),
             search_providers.store_path(), approval_policy._path()]
    for root in _data_roots():
        for mod in (mail_settings, publish_settings, search_providers, approval_policy):
            paths.append(root / mod.FILENAME)
    return list(dict.fromkeys(paths))


def _ledger_files() -> List[Path]:
    """只拦写的 app 台账：cloud_consult 的每日预算台账 + 护栏审计流。"""
    from .config_loader import data_dir
    from ..cloud.advisor import egress_log_path
    from ..core import events
    ledger = egress_log_path()
    rel = _rel(ledger, data_dir()) or Path("cloud") / ledger.name
    out = [ledger, events.get_path()]
    for root in _data_roots():
        out += [root / rel, root / "guardrail_events.jsonl"]
    return list(dict.fromkeys(out))


def _is_family_name(base: str, name: str) -> bool:
    """控制文件本体、`.corrupt` 备份、原子写的 `.<名>.<hex>.tmp` 临时文件。"""
    return (base == name or base == name + ".corrupt"
            or (base.startswith("." + name + ".") and base.endswith(".tmp")))


class _Ctx:
    """一次判定（或一批，见 filter_readable）用的受保护位置快照。不跨调用缓存。"""

    def __init__(self, write: bool):
        self.write = write
        self.cred = CREDENTIAL_WRITE if write else CREDENTIAL_READ
        entries: List[Tuple[Path, str]] = [(p, self.cred) for p in _credential_paths()]
        controls: List[Path] = []
        if write:
            entries += [(p, GATED_WRITE) for p in _gated_paths()]
            controls = _control_files()
            entries += [(p, SETTINGS_WRITE) for p in controls]
            entries += [(p, LEDGER_WRITE) for p in _ledger_files()]
        # 字符串腿：(键, 理由)。身份腿：锚点 = (最深的现存祖先的身份, 余下路径段的键, 理由)——
        # 现存的位置余下为空；尚不存在的位置（还没建的 schedules/）照样能按身份比。
        self.keys: List[Tuple[str, str]] = []
        self.raw: List[str] = []             # 未折叠的形态（stat 用）
        self.anchors: Dict[Tuple[int, int], List[Tuple[Tuple[str, ...], str]]] = {}
        self.scan_dirs: List[Tuple[str, str]] = []
        self._linked: Optional[Dict[Tuple[int, int], str]] = None
        self.linked_overflow = False
        for p, reason in entries:
            for f in _forms(p):
                self.keys.append((_key(f), reason))
                self.raw.append(f)
                anchor = _anchor(f)
                if anchor is not None:
                    self.anchors.setdefault(anchor[0], []).append((anchor[1], reason))
            if reason in (self.cred, GATED_WRITE) and os.path.isdir(p):
                self.scan_dirs.append((str(p), reason))
        # 控制文件的兄弟（.tmp / .corrupt）：(目录键, 名字键) 与 {目录身份: {名字键}}
        self.family: List[Tuple[str, str]] = []
        self.family_ids: Dict[Tuple[int, int], Set[str]] = {}
        for p in controls:
            name = _key(p.name)
            for d in _forms(p.parent):
                self.family.append((_key(d), name))
            ident = _ident(str(p.parent))
            if ident is not None:
                self.family_ids.setdefault(ident, set()).add(name)


def _linked_files(ctx: _Ctx) -> Dict[Tuple[int, int], str]:
    """受保护目录里链接数 > 1 的常规文件的身份 → 理由（惰性：只有候选本身是多链接文件时才遍历）。

    硬链接到受保护文件 ⇒ 那个受保护文件的链接数也 > 1，所以只收这些；外面普通的多链接文件
    （pnpm store、conda 环境）比的是一个几乎为空的集合。遍历条目数超上限 → linked_overflow。"""
    if ctx._linked is None:
        found: Dict[Tuple[int, int], str] = {}
        walked = 0
        for d, reason in ctx.scan_dirs:
            for dirpath, dirnames, filenames in os.walk(d):
                walked += len(dirnames) + len(filenames)
                if walked > _HARDLINK_SCAN_CAP:
                    ctx.linked_overflow = True
                    break
                for n in filenames:
                    try:
                        st = os.stat(os.path.join(dirpath, n))
                    except (OSError, ValueError):
                        continue
                    if _stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
                        found.setdefault((st.st_dev, st.st_ino), reason)
            if ctx.linked_overflow:
                break
        ctx._linked = found
    return ctx._linked


def _keynote_ok(path: str, write: bool) -> bool:
    """`.key` 是 Keynote 文稿的扩展名：包目录或 ZIP 魔数的常规文件放行。缺失：写放行（新建
    一个 .key 文件不泄露什么），读按拦截；读不了 / 别的类型一律按拦截。"""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return write
    except (OSError, ValueError):
        return False
    if _stat.S_ISDIR(st.st_mode):
        return True
    if not _stat.S_ISREG(st.st_mode):
        return False
    try:
        with open(path, "rb") as fh:
            return fh.read(4) == _ZIP_MAGIC
    except OSError:
        return False


def _name_rule(forms: List[str], write: bool) -> bool:
    """名字规则按字面判：真实文件名里的 `[ ] * ?` 不是通配符（literal=True）。"""
    from ..mcp.tools.shell_exec import _secret_path_matches
    for f in forms:
        for tag in _secret_path_matches(_key(f), literal=True):
            if tag in _ROOT_ONLY_TAGS:
                continue                      # 只在已知根下算数，由位置规则判
            if tag == _KEY_TAG and _keynote_ok(f, write):
                continue
            return True
    return False


def _hardlink_reason(forms: List[str], ctx: _Ctx) -> Optional[str]:
    """链接数 > 1 的常规文件：与受保护目录里的多链接文件比身份（硬链接到密钥 / 受控文件）。"""
    try:
        st = os.stat(forms[-1])
    except (OSError, ValueError):
        return None
    if not _stat.S_ISREG(st.st_mode) or st.st_nlink <= 1:
        return None
    linked = _linked_files(ctx)
    reason = linked.get((st.st_dev, st.st_ino))
    if reason is not None:
        return reason
    return UNVERIFIED if ctx.linked_overflow else None


def _check(path, write: bool, recursive: bool, ctx: Optional[_Ctx] = None) -> Optional[str]:
    if path is None:
        return None
    if isinstance(path, Path):
        path = str(path)
    if not isinstance(path, str) or not path.strip():
        return None                      # 调用方自己会以「路径为空 / 非法」拒绝，也打不开
    forms = _forms(path)
    if any(_key(f).split("/")[1:2] == [".vol"] for f in forms):
        return ALIAS                     # /.vol/<dev>/<ino>：按 inode 直达任何文件的别名
    ctx = ctx or _Ctx(write)
    if _name_rule(forms, write):
        return ctx.cred
    keys = [_key(f) for f in forms]
    # 字符串腿：候选在受保护位置之内（含控制文件路径被占成目录后其下的路径）
    for k in keys:
        for loc, reason in ctx.keys:
            if _under(k, loc):
                return reason
    # 身份腿：候选的某一级现存祖先就是某个锚点，且其后的路径段以锚点余下的段开头
    for f in forms:
        tail: List[str] = []
        for a in _chain(f):
            ident = _ident(a)
            if ident is not None and ident in ctx.anchors:
                rest = tuple(reversed(tail))
                for need, reason in ctx.anchors[ident]:
                    if rest[:len(need)] == need:
                        return reason
            tail.append(_key(os.path.basename(a)))
    if write:
        for f in forms:
            parent, base = os.path.dirname(f), _key(os.path.basename(f))
            pk = _key(parent)
            if any(pk == d and _is_family_name(base, n) for d, n in ctx.family):
                return SETTINGS_WRITE
            names = ctx.family_ids.get(_ident(parent) or (-1, -1), set())
            if any(_is_family_name(base, n) for n in names):
                return SETTINGS_WRITE
    reason = _hardlink_reason(forms, ctx)
    if reason is not None:
        return reason
    if recursive:
        locs = [loc for loc, _ in ctx.keys] + [d.rstrip("/") + "/" + n for d, n in ctx.family]
        if any(_under(loc, k) for k in keys for loc in locs):
            return TREE_WRITE if write else TREE_READ
        own = {i for i in (_ident(f) for f in forms) if i is not None}
        if own & _protected_ancestor_ids(ctx):
            return TREE_WRITE if write else TREE_READ
    return None


def _protected_ancestor_ids(ctx: _Ctx) -> Set[Tuple[int, int]]:
    """所有受保护位置（现存的部分）每一级祖先的身份。"""
    out: Set[Tuple[int, int]] = set()
    for loc in dict.fromkeys(ctx.raw):
        for a in _chain(loc):
            ident = _ident(a)
            if ident is not None:
                out.add(ident)
    return out


def read_block_reason(path, recursive: bool = False) -> Optional[str]:
    """非 None = 文件工具不得读出该路径的内容（理由给模型）。绝不抛；判定异常按拦截。"""
    try:
        return _check(path, write=False, recursive=recursive)
    except Exception:
        return UNCHECKED


def write_block_reason(path, recursive: bool = False) -> Optional[str]:
    """非 None = 文件工具不得改写 / 移走 / 删除该路径。read_block_reason 拦的全拦。"""
    try:
        return _check(path, write=True, recursive=recursive)
    except Exception:
        return UNCHECKED


def refusal(tool: str, reason: str) -> str:
    """工具统一的拒绝回执（预检与执行两处同一文本）。"""
    return f"System Error: {tool} was not executed: {reason}."


def readable_filter():
    """一批路径共用一份受保护位置快照的判定函数：返回 callable(path) -> bool（可读）。
    find_files 按排序逐条判到够数为止，不必判完整个 mdfind 列表。"""
    try:
        ctx = _Ctx(write=False)
    except Exception:
        return lambda p: False

    def ok(p) -> bool:
        try:
            return _check(p, write=False, recursive=False, ctx=ctx) is None
        except Exception:
            return False
    return ok


def filter_readable(paths: Iterable[str]) -> List[str]:
    """丢掉 read_block_reason 拦的路径（按内容检索的结果列表用：命中本身就是内容的信号）。"""
    ok = readable_filter()
    return [p for p in paths if ok(p)]


# ── 沙箱读禁令（seatbelt SBPL）────────────────────────────────────────────────

#: shell_exec 的目录段规则里太通用、按「任意位置」禁读会误伤依赖包的两个词；仓库根下的这两个
#: 位置仍由 _ROOT_SECRET_LOCATIONS 的前缀规则覆盖
_SANDBOX_SKIP_SEGMENTS = frozenset({"secrets", "reminder"})
_SBPL_META = set(".^$|?*+()[]{}")


def _sbpl_ci(text: str) -> str:
    """路径 / 文件名 → SBPL 正则片段：ASCII 字母大小写不敏感，正则元字符转义。

    seatbelt 按磁盘上的规范路径（软链解析后、磁盘上的大小写）比对；这里两侧都按不敏感写，
    磁盘上本就是大写的 `.ENV` 也命中。引号 / 反斜杠 / 控制字符拼不出安全规则 → ValueError。"""
    out = []
    for ch in text:
        if ch in '"\\' or ord(ch) < 0x20 or ord(ch) == 0x7f:
            raise ValueError("path not SBPL-safe")
        if ch.isascii() and ch.isalpha():
            out.append(f"[{ch.upper()}{ch.lower()}]")
        elif ch in _SBPL_META:
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _homes() -> List[str]:
    homes = [os.path.expanduser("~")]
    try:
        import pwd
        homes.append(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:
        pass
    return [h for h in dict.fromkeys(homes) if h and os.path.isabs(h)]


def sandbox_read_deny_rules() -> str:
    """seatbelt 沙箱的读禁令（接在 `(allow default)` 之后）。每次调用现算：数据根、测试覆盖、
    家目录都按当下取。拼不出安全规则就抛（调用方不起沙箱）。"""
    from .config_loader import REPO_ROOT
    from ..mcp.tools.shell_exec import (_HOME_SECRET_LOCATIONS, _ROOT_SECRET_LOCATIONS,
                                        _SECRET_BASENAME_PREFIXES, _SECRET_BASENAMES,
                                        _SECRET_DIR_SEGMENTS, _SECRET_SUFFIXES)
    prefixes: List[str] = []
    locs = list(_secret_tree_paths())
    locs += [Path(h) / d for h in _homes() for d in HOME_CREDENTIAL_DIRS]
    locs += [Path(h) / d for h in _homes() for d in _HOME_SECRET_LOCATIONS
             if not d.startswith(_APP_ROOT_PREFIX)]
    locs += [Path(REPO_ROOT) / loc for loc in _ROOT_SECRET_LOCATIONS]
    for loc in locs:
        prefixes.extend(_forms(loc))
    patterns = [f"^{_sbpl_ci(p)}(/|$)" for p in dict.fromkeys(prefixes)]
    patterns += [f"/{_sbpl_ci(seg)}(/|$)"
                 for seg in sorted(_SECRET_DIR_SEGMENTS - _SANDBOX_SKIP_SEGMENTS)]
    patterns += [f"/{_sbpl_ci(name)}$" for name in sorted(_SECRET_BASENAMES)]
    patterns += [f"/{_sbpl_ci(pre)}[^/]*$" for pre in _SECRET_BASENAME_PREFIXES]
    patterns += [f"{_sbpl_ci(suf)}$" for suf in _SECRET_SUFFIXES]
    return "".join(f'(deny file-read* (regex #"{p}"))' for p in patterns)
