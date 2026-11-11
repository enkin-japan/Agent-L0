"""文件工具路径守卫（utils/path_guard）金测试：密钥 / app 控制文件不经文件工具读写。

受保护的三类（全部在本测试自己的临时数据根里，绝不碰真实数据根）：
- 密钥文件：数据根 api_tools/.secrets.env（api_tool_factory.secrets_path()），以及数据根
  auth/ 这类密钥目录里的文件（shell_exec._DATA_DIR_SECRET_SUBDIRS）；
- app 控制文件：mail_settings.json / page_publish.json / approval_policy.json /
  search_providers.json（含 `.<名>.<hex>.tmp` 与 `<名>.corrupt`）——只拦写，不拦读；
- 祖先目录：复制 / 移动 / 删除整个含受保护位置的目录。

每个受保护文件里放同一个唯一标记串，断言它不出现在任何返回文本里（含 edit_file 未命中回喂）。
邻居：同一数据根里的 notes.txt 与 mail_settings.json.bak-user（不是 app 读的文件）照常可读写。
"""
import importlib
import inspect
import os
import pkgutil
from unittest import mock

import pytest

from framework.agents import runtime, search_providers
from framework.core.spill import spill_observation
from framework.mail import settings as mail_settings
from framework.mcp.base import BaseTool
from framework.mcp.tools import file_nav
from framework.mcp.tools.code_explore import CodeExploreTool
from framework.mcp.tools.desktop import OpenPathTool
from framework.mcp.tools.excel_research import ExcelResearchTool
from framework.mcp.tools.file_edit import EditFileTool, WriteFileTool
from framework.mcp.tools.file_extract import FileExtractTool
from framework.mcp.tools.file_manage import CopyFileTool, MoveFileTool, TrashFileTool
from framework.mcp.tools.file_nav import FindFilesTool
from framework.publish import settings as publish_settings
from framework.utils import path_guard

MARKER = "PG-MARKER-7f3a9c1e-not-for-the-model"
CONTROL_NAMES = ("mail_settings.json", "page_publish.json", "approval_policy.json",
                 "search_providers.json")


@pytest.fixture()
def g(monkeypatch, tmp_path):
    home = tmp_path / "home"
    data = home / "appdata"
    outside = tmp_path / "outside"
    for d in (data / "api_tools", data / "auth", outside):
        d.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGENT_DATA_DIR", str(data))
    repo = tmp_path / "repo"                  # 仓库根也指到临时目录：不碰真仓库里的密钥位置
    repo.mkdir()
    monkeypatch.setattr(path_guard, "_repo_root", lambda: repo)
    for mod in (mail_settings, publish_settings, search_providers):
        monkeypatch.setattr(mod, "_root_override", None)
    secret = data / "api_tools" / ".secrets.env"
    secret.write_text(f"MAIL_SMTP_PASSWORD={MARKER}\n")
    device = data / "auth" / "devices.json"
    device.write_text(f'{{"token": "{MARKER}"}}\n')
    controls = {}
    for name in CONTROL_NAMES:
        controls[name] = data / name
        controls[name].write_text(f'{{"version": 1, "note": "{MARKER}"}}\n')
    notes = data / "notes.txt"
    notes.write_text("ordinary notes line\n")
    bak = data / "mail_settings.json.bak-user"
    bak.write_text("user's own backup copy\n")
    (outside / "link-secret.txt").symlink_to(secret)
    (outside / "link-device.json").symlink_to(device)
    (outside / "link-mail.json").symlink_to(controls["mail_settings.json"])
    (outside / "datalink").symlink_to(data, target_is_directory=True)
    return {"tmp": tmp_path, "home": home, "data": data, "outside": outside, "secret": secret,
            "device": device, "controls": controls, "notes": notes, "bak": bak}


def _snapshot(*roots):
    """{路径: (类型, 字节)}：拒绝之后什么都没变（含软链本身）。"""
    out = {}
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            for n in dirnames + filenames:
                p = os.path.join(dirpath, n)
                if os.path.islink(p):
                    out[p] = ("link", os.readlink(p))
                elif os.path.isfile(p):
                    with open(p, "rb") as fh:
                        out[p] = ("file", fh.read())
                else:
                    out[p] = ("dir", None)
    return out


def _refused(text, tool):
    assert isinstance(text, str) and text, text
    assert MARKER not in text, text
    assert f"{tool} was not executed" in text or "cannot be" in text, text


def _secret_read_paths(g):
    return [str(g["secret"]), "~/appdata/api_tools/.secrets.env",
            str(g["outside"] / "link-secret.txt"),
            str(g["device"]), "~/appdata/auth/devices.json",
            str(g["outside"] / "link-device.json")]


# ── 判定函数本身 ───────────────────────────────────────────────────────────────

def test_read_block_covers_secrets_but_not_settings_or_neighbours(g):
    for p in _secret_read_paths(g):
        assert path_guard.read_block_reason(p) == path_guard.CREDENTIAL_READ, p
    for p in [*map(str, g["controls"].values()), str(g["notes"]), str(g["bak"])]:
        assert path_guard.read_block_reason(p) is None, p


def test_write_block_covers_settings_family_symlinks_and_case(g):
    data, outside = g["data"], g["outside"]
    blocked = [*map(str, g["controls"].values()),
               str(outside / "link-mail.json"),
               str(outside / "datalink" / "page_publish.json"),
               "~/appdata/approval_policy.json",
               str(data / "MAIL_SETTINGS.JSON"),
               str(data / ".mail_settings.json.0a1b2c3d.tmp"),
               str(data / "search_providers.json.corrupt"),
               str(data / "api_tools" / "new_tool.yaml")]
    for p in blocked:
        assert path_guard.write_block_reason(p) is not None, p
    assert path_guard.write_block_reason(str(data / "mail_settings.json")) == \
        path_guard.SETTINGS_WRITE
    for p in _secret_read_paths(g):
        assert path_guard.write_block_reason(p) == path_guard.CREDENTIAL_WRITE, p
    elsewhere = g["tmp"] / "elsewhere"
    allowed = [str(g["notes"]), str(g["bak"]), str(data / "notmail_settings.json"),
               str(data / "mail_settings.json.txt"), str(elsewhere / "mail_settings.json"),
               str(data / "sessions" / "s1" / "assets" / "page_publish.json")]
    for p in allowed:
        assert path_guard.write_block_reason(p) is None, p


def test_store_path_override_is_honoured(g, monkeypatch, tmp_path):
    other = tmp_path / "isolated-mail-root"
    monkeypatch.setattr(mail_settings, "_root_override", other)
    assert path_guard.write_block_reason(str(other / "mail_settings.json")) is not None
    assert path_guard.write_block_reason(str(g["data"] / "mail_settings.json")) is not None


def test_recursive_blocks_ancestors_only_when_asked(g):
    data = g["data"]
    assert path_guard.read_block_reason(str(data)) is None
    assert path_guard.read_block_reason(str(data), recursive=True) == path_guard.TREE_READ
    assert path_guard.read_block_reason(str(g["home"]), recursive=True) == path_guard.TREE_READ
    assert path_guard.write_block_reason(str(data), recursive=True) == path_guard.TREE_WRITE
    assert path_guard.write_block_reason(str(g["outside"] / "datalink"), recursive=True) \
        == path_guard.TREE_WRITE
    sibling = data / "sessions"
    sibling.mkdir()
    assert path_guard.write_block_reason(str(sibling), recursive=True) is None


def test_never_raises_and_fails_closed(g, monkeypatch):
    assert path_guard.read_block_reason(None) is None
    assert path_guard.read_block_reason("") is None
    assert path_guard.read_block_reason(5) is None
    assert path_guard.read_block_reason("/tmp/a\x00b") == path_guard.UNCHECKED
    monkeypatch.setattr(path_guard, "_credential_paths",
                        mock.Mock(side_effect=RuntimeError("boom")))
    assert path_guard.read_block_reason(str(g["notes"])) == path_guard.UNCHECKED
    assert path_guard.write_block_reason(str(g["notes"])) == path_guard.UNCHECKED


def test_reasons_are_short_and_carry_no_path():
    for r in (path_guard.CREDENTIAL_READ, path_guard.CREDENTIAL_WRITE, path_guard.SETTINGS_WRITE,
              path_guard.TREE_READ, path_guard.TREE_WRITE, path_guard.UNCHECKED):
        assert "/" not in r and len(r) < 120


# ── 读工具 ────────────────────────────────────────────────────────────────────

def test_file_extract_refuses_in_validate_and_execute(g):
    tool = FileExtractTool()
    before = _snapshot(g["tmp"])
    for p in _secret_read_paths(g):
        _refused(tool.validate_arguments({"path": p}), "file_extract")
        _refused(tool.execute(path=p), "file_extract")
    assert _snapshot(g["tmp"]) == before


def test_file_extract_reads_settings_and_neighbours(g):
    tool = FileExtractTool()
    assert tool.validate_arguments({"path": str(g["notes"])}) is None
    assert "ordinary notes line" in tool.execute(path=str(g["notes"]))
    assert "user's own backup" in tool.execute(path=str(g["bak"]))
    # 控制文件只拦写：读出来的就是设置内容（联系人、开关），不是密钥
    assert MARKER in tool.execute(path=str(g["controls"]["mail_settings.json"]))


def test_file_extract_spill_handle_still_works(g, make_session):
    session = make_session("pg-sess")
    spill_observation(session, "ab12cd34", "spilled line SPILL-OK\n" * 5)
    token = runtime._CURRENT_SESSION.set(session)
    try:
        tool = FileExtractTool()
        assert tool.validate_arguments({"path": "spill:ab12cd34"}) is None
        assert "SPILL-OK" in tool.execute(path="spill:ab12cd34")
    finally:
        runtime._CURRENT_SESSION.reset(token)


def test_excel_research_refuses_secret_input(g):
    tool = ExcelResearchTool()
    for p in _secret_read_paths(g):
        _refused(tool.validate_arguments({"task": "sum", "file_path": p}), "excel_research")
        _refused(tool.execute(task="sum", file_path=p), "excel_research")
    assert tool.validate_arguments({"task": "sum", "file_path": str(g["notes"])}) is None
    assert tool.validate_arguments({"task": "sum"}) is None


def test_code_explore_refuses_secret_dirs(g):
    tool = CodeExploreTool()
    for p in (str(g["data"] / "api_tools"), "~/appdata/auth"):
        _refused(tool.validate_arguments({"project_path": p, "mode": "status"}), "code_explore")
        _refused(tool.execute(project_path=p, mode="status"), "code_explore")
    assert tool.validate_arguments({"project_path": str(g["outside"]), "mode": "status"}) is None


def test_open_path_refuses_secret_files(g, monkeypatch):
    calls = []
    monkeypatch.setattr("framework.mcp.tools.desktop.subprocess.run",
                        lambda *a, **k: calls.append(a) or pytest.fail("open must not run"))
    tool = OpenPathTool()
    for p in _secret_read_paths(g) + [f"file://{g['secret']}"]:
        err = tool.validate_arguments({"target": p})
        assert err and "credentials" in err and MARKER not in err, (p, err)
        assert tool.execute(target=p).startswith("System Error")
    assert calls == []
    assert tool.validate_arguments({"target": str(g["notes"])}) is None


def test_find_files_drops_secret_paths_from_content_matches(g, monkeypatch):
    hits = f"{g['secret']}\n{g['device']}\n{g['notes']}\n"

    class _Out:
        returncode, stdout, stderr = 0, hits, ""

    monkeypatch.setattr(file_nav.subprocess, "run", lambda *a, **k: _Out())
    tool = FindFilesTool()
    out = tool.execute(query=MARKER[:8], search_content=True)
    assert str(g["notes"]) in out
    assert str(g["secret"]) not in out and str(g["device"]) not in out
    assert out.startswith("1 matches")
    # 按名字命中：名字不是秘密，照常列出
    out = tool.execute(query="secrets", search_content=False)
    assert str(g["secret"]) in out
    assert path_guard.filter_readable([str(g["secret"]), str(g["notes"])]) == [str(g["notes"])]
    # 内容命中全是密钥文件：与「没有命中」同一回执
    _Out.stdout = f"{g['secret']}\n{g['device']}\n"
    out = tool.execute(query=MARKER[:8], search_content=True)
    assert out.startswith("No files matched") and str(g["secret"]) not in out


# ── 写工具 ────────────────────────────────────────────────────────────────────

def _write_targets(g):
    o = g["outside"]
    return ([str(p) for p in g["controls"].values()]
            + [str(o / "link-mail.json"), str(o / "datalink" / "page_publish.json"),
               "~/appdata/search_providers.json", str(g["data"] / "Mail_Settings.json"),
               str(g["data"] / ".approval_policy.json.deadbeef.tmp"),
               str(g["data"] / "api_tools" / "evil.yaml")]
            + _secret_read_paths(g))


def test_write_file_refuses_in_validate_and_execute(g):
    tool = WriteFileTool()
    before = _snapshot(g["tmp"])
    for p in _write_targets(g):
        _refused(tool.validate_arguments({"path": p, "content": "x"}), "write_file")
        _refused(tool.execute(path=p, content='{"contacts": []}'), "write_file")
    assert _snapshot(g["tmp"]) == before


def test_edit_file_refuses_before_any_read_or_feedback(g):
    tool = EditFileTool()
    before = _snapshot(g["tmp"])
    for p in _write_targets(g):
        _refused(tool.validate_arguments({"path": p, "old_string": "a", "new_string": "b"}),
                 "edit_file")
        # 不匹配的 old_string：未命中回喂会附原文片段——守卫必须在它之前
        out = tool.execute(path=p, old_string="PG-MARKER-7f3a9c1e-not-for-THE-model",
                           new_string="x")
        _refused(out, "edit_file")
        assert "closest actual" not in out
    assert _snapshot(g["tmp"]) == before


def test_write_and_edit_neighbours_still_work(g):
    w, e = WriteFileTool(), EditFileTool()
    for p in (g["notes"], g["bak"], g["data"] / "new-note.md", g["tmp"] / "elsewhere.json"):
        assert w.validate_arguments({"path": str(p)}) is None
        assert w.execute(path=str(p), content="alpha beta\n").startswith("OK"), p
        assert e.execute(path=str(p), old_string="beta", new_string="gamma").startswith("OK")
        assert p.read_text() == "alpha gamma\n"


def test_session_workspace_relative_paths_still_work(g, make_session):
    session = make_session("pg-ws")
    token = runtime._CURRENT_SESSION.set(session)
    try:
        w, e = WriteFileTool(), EditFileTool()
        assert w.validate_arguments({"path": "report.md"}) is None
        assert w.execute(path="report.md", content="hello world\n").startswith("OK")
        assert e.execute(path="report.md", old_string="world", new_string="there") \
            .startswith("OK")
        # 工作区里同名的「控制文件」不是 app 读的那份：照常可写
        assert w.execute(path="mail_settings.json", content="{}").startswith("OK")
        assert FileExtractTool().execute(path=str(session.session_dir / "assets" / "report.md")) \
            .count("hello there") == 1
    finally:
        runtime._CURRENT_SESSION.reset(token)


def test_copy_refuses_protected_source_and_destination(g):
    tool = CopyFileTool()
    out = g["tmp"] / "copied"
    out.mkdir()
    before = _snapshot(g["tmp"])
    for src in _secret_read_paths(g) + [str(g["data"]), str(g["data"] / "api_tools"),
                                        str(g["outside"] / "datalink")]:
        args = {"source": src, "destination": str(out / "x")}
        _refused(tool.validate_arguments(args), "copy_file")
        _refused(tool.execute(**args), "copy_file")
    for dst in [str(g["data"]), str(g["data"] / "mail_settings.json.corrupt"),
                str(g["outside"] / "datalink" / "page_publish.json"),
                str(g["data"] / "api_tools")]:
        src = g["tmp"] / "mail_settings.json"
        src.write_text("{}")
        before[str(src)] = ("file", b"{}")
        args = {"source": str(src), "destination": dst}
        err = tool.validate_arguments(args)
        assert err and ("settings" in err or "credentials" in err), (dst, err)
        res = tool.execute(**args)
        assert res.startswith("System Error") and MARKER not in res, (dst, res)
    assert _snapshot(g["tmp"]) == before


def test_copy_of_ordinary_files_and_settings_out_still_works(g):
    tool = CopyFileTool()
    dst = g["data"] / "notes-copy.txt"
    assert tool.validate_arguments({"source": str(g["notes"]), "destination": str(dst)}) is None
    assert tool.execute(source=str(g["notes"]), destination=str(dst)).startswith("Copied")
    out = g["tmp"] / "mail-export.json"
    assert tool.execute(source=str(g["controls"]["mail_settings.json"]),
                        destination=str(out)).startswith("Copied")


def test_copy_of_a_folder_keeps_inner_symlinks_as_links(g):
    """目录里指向密钥文件的软链：复制成软链（不解引用把内容拷出来），复制品照样读不出来。"""
    folder = g["tmp"] / "folder"
    folder.mkdir()
    (folder / "a.txt").write_text("plain\n")
    (folder / "inner").symlink_to(g["secret"])
    dst = g["tmp"] / "folder-copy"
    assert CopyFileTool().execute(source=str(folder), destination=str(dst)).startswith("Copied")
    assert os.path.islink(dst / "inner")
    _refused(FileExtractTool().execute(path=str(dst / "inner")), "file_extract")


def test_move_refuses_protected_source_and_destination(g):
    tool = MoveFileTool()
    before = _snapshot(g["tmp"])
    sources = ([str(p) for p in g["controls"].values()] + _secret_read_paths(g)
               + [str(g["data"]), str(g["data"] / "auth"), str(g["home"]),
                  str(g["outside"] / "link-mail.json")])
    for src in sources:
        args = {"source": src, "destination": str(g["tmp"] / "moved")}
        _refused(tool.validate_arguments(args), "move_file")
        _refused(tool.execute(**args), "move_file")
    new = g["tmp"] / "new.json"
    new.write_text("{}")
    before[str(new)] = ("file", b"{}")
    for dst in [str(g["data"] / "page_publish.json"), str(g["data"] / "Approval_Policy.json"),
                str(g["outside"] / "datalink" / "search_providers.json.corrupt"),
                str(g["data"] / "api_tools" / "x.yaml")]:
        args = {"source": str(new), "destination": dst}
        assert tool.validate_arguments(args), dst
        assert tool.execute(**args).startswith("System Error"), dst
    assert _snapshot(g["tmp"]) == before


def test_move_of_ordinary_files_still_works(g):
    dst = g["data"] / "notes-renamed.txt"
    tool = MoveFileTool()
    assert tool.validate_arguments({"source": str(g["notes"]), "destination": str(dst)}) is None
    assert tool.execute(source=str(g["notes"]), destination=str(dst)).startswith("Moved")
    assert dst.read_text() == "ordinary notes line\n"


def test_trash_refuses_protected_paths(g, monkeypatch):
    from framework.mcp.tools import file_manage
    monkeypatch.setattr(file_manage, "_trash_native",
                        lambda p: pytest.fail("trash must not run for a protected path"))
    tool = TrashFileTool()
    before = _snapshot(g["tmp"])
    for p in ([str(x) for x in g["controls"].values()] + _secret_read_paths(g)
              + [str(g["data"]), str(g["data"] / "api_tools"), str(g["home"])]):
        _refused(tool.validate_arguments({"path": p}), "trash_file")
        _refused(tool.execute(path=p), "trash_file")
    assert _snapshot(g["tmp"]) == before
    assert tool.validate_arguments({"path": str(g["notes"])}) is None


# ── 新工具不经决定就读写文件：名单闸 ───────────────────────────────────────────

_PATH_PARAMS = {"path", "paths", "file", "files", "filename", "file_path", "project_path", "dir",
                "directory", "folder", "src", "source", "dst", "dest", "destination", "target"}
_PATH_SUFFIXES = ("_path", "_file", "_dir")

# 不钉死审批（某种用户策略下能免卡运行）且带路径类参数的工具：要么守卫（下表给一次拿受保护
# 临时路径的调用，断言被拒），要么在 EXEMPT 里写明为什么不需要。新增工具必须二选一。
EXEMPT_PATH_TOOLS = {
    "list_dir": "names, sizes and dates only — never file content",
    "find_files": "folder only scopes the search; content matches are filtered with "
                  "path_guard.readable_filter (test_find_files_* below)",
    "rag_get_context": "source_path is a knowledge-base key, not a filesystem path",
    "rag_mark_stale": "source_path is a knowledge-base key, not a filesystem path",
    "rag_delete_document": "source_path is a knowledge-base key, not a filesystem path",
}


def _guarded_calls(g):
    """工具名 → validate_arguments 的实参（指向受保护的临时路径）。"""
    secret, mail = str(g["secret"]), str(g["controls"]["mail_settings.json"])
    out = str(g["tmp"] / "out.txt")
    return {
        "file_extract": {"path": secret},
        "excel_research": {"task": "sum", "file_path": secret},
        "code_explore": {"project_path": str(g["data"]), "mode": "status"},
        "open_path": {"target": secret},
        "write_file": {"path": mail, "content": "{}"},
        "edit_file": {"path": mail, "old_string": "a", "new_string": "b"},
        "copy_file": {"source": secret, "destination": out},
        "move_file": {"source": mail, "destination": out},
        "trash_file": {"path": mail},
        "publish_page": {"path": "hardlinked.html"},
    }


def _shipped_tool_classes():
    import framework.mcp.tools as tools_pkg
    from framework.mcp.tools.api_tool_factory import _ApiCore
    found = {}
    for info in pkgutil.iter_modules(tools_pkg.__path__):
        mod = importlib.import_module(f"framework.mcp.tools.{info.name}")
        for obj in vars(mod).values():
            if (inspect.isclass(obj) and issubclass(obj, BaseTool) and obj is not BaseTool
                    and not issubclass(obj, _ApiCore) and obj.__module__ == mod.__name__):
                found[obj.name] = obj
    return found


def test_unpinned_tools_with_path_parameters_are_guarded_or_exempt(g):
    # publish_page：已配置、~/AgentPages 里放一个指向密钥文件的硬链接（只有身份比对拦得住）
    publish_settings.update({"root_dir": str(g["tmp"]), "base_url": "https://pages.example.com"})
    pages = g["home"] / "AgentPages"
    pages.mkdir()
    os.link(g["secret"], pages / "hardlinked.html")
    with mock.patch("requests.get", side_effect=ConnectionError("hermetic")):
        classes = _shipped_tool_classes()
    assert len(classes) >= 55
    found = _flagged(classes)
    calls = _guarded_calls(g)
    undecided = sorted(found - set(calls) - set(EXEMPT_PATH_TOOLS))
    assert not undecided, (f"unpinned tools with a path parameter need a path_guard decision "
                           f"(guard them, or add to EXEMPT_PATH_TOOLS with the reason): {undecided}")
    stale = sorted((set(calls) | set(EXEMPT_PATH_TOOLS)) - found)
    assert not stale, f"entries no longer match an unpinned path tool: {stale}"
    for name in sorted(found & set(calls)):
        err = classes[name]().validate_arguments(calls[name])
        assert err and ("credential" in err or "settings" in err), (name, err)
        assert MARKER not in err


# ── schedules/ 与 skills/：写进去 = 绕过钉死审批的 schedule_* / register_skill ────────

@pytest.fixture()
def gated(g, monkeypatch, tmp_path):
    from framework.schedule import store as schedule_store
    live_sched, live_skills = tmp_path / "live-schedules", tmp_path / "live-skills"

    class _Store:
        base_dir = live_sched

    class _Skills:
        user_dir = live_skills

    monkeypatch.setattr(schedule_store, "_STORE", _Store())
    monkeypatch.setattr(runtime, "get_skill_registry", lambda: _Skills())
    files = {}
    for label, d in (("schedules", g["data"] / "schedules"), ("skills", g["data"] / "skills"),
                     ("live-schedules", live_sched), ("live-skills", live_skills)):
        d.mkdir(parents=True)
        f = d / ("job-1.json" if "sched" in label else "trip-plan.md")
        f.write_text(f"gated content {MARKER}\n")
        files[label] = f
    return {**g, "gated": files}


def test_gated_dirs_block_every_write_path_but_not_reads(gated):
    w, e, c, m, t = WriteFileTool(), EditFileTool(), CopyFileTool(), MoveFileTool(), TrashFileTool()
    src = gated["tmp"] / "incoming.md"
    src.write_text("new body\n")
    before = _snapshot(gated["tmp"])
    for label, f in gated["gated"].items():
        new = str(f.parent / "new-entry.md")
        assert path_guard.write_block_reason(str(f)) == path_guard.GATED_WRITE, label
        assert path_guard.write_block_reason(new) == path_guard.GATED_WRITE, label
        for out in (w.validate_arguments({"path": new}), w.execute(path=new, content="x"),
                    e.validate_arguments({"path": str(f), "old_string": "a"}),
                    e.execute(path=str(f), old_string="nope", new_string="x"),
                    t.validate_arguments({"path": str(f)}), t.execute(path=str(f)),
                    t.execute(path=str(f.parent))):
            assert out and "was not executed" in out and MARKER not in out, (label, out)
        for tool in (c, m):                                  # 目标落进受控目录
            for dst in (new, str(f.parent)):
                args = {"source": str(src), "destination": dst}
                assert tool.validate_arguments(args), (label, dst)
                assert tool.execute(**args).startswith("System Error"), (label, dst)
        _refused(m.validate_arguments({"source": str(f), "destination": str(gated["tmp"])}),
                 "move_file")                                # 从受控目录移走
        _refused(m.execute(source=str(f), destination=str(gated["tmp"] / "x.md")), "move_file")
        # 读照常：列出 / 读一份剧本或定时任务没有问题
        assert MARKER in FileExtractTool().execute(path=str(f)), label
        assert c.validate_arguments({"source": str(f),
                                     "destination": str(gated["tmp"] / f"copy-{label}")}) is None
    assert _snapshot(gated["tmp"]) == before


@pytest.mark.parametrize("sub", ["auth", "push", "registrations", "api_tools"])
def test_secret_data_root_dirs_are_write_blocked_too(g, sub):
    target = g["data"] / sub / "planted.json"
    assert path_guard.write_block_reason(str(target)) == path_guard.CREDENTIAL_WRITE
    _refused(WriteFileTool().validate_arguments({"path": str(target)}), "write_file")


# ── 第二轮（gate-1 复审）：别名、身份、折叠、位置规则、Keynote、通用目录名 ───────────────

def _read_tools_refuse(path):
    _refused(FileExtractTool().validate_arguments({"path": path}), "file_extract")
    _refused(FileExtractTool().execute(path=path), "file_extract")


def _write_tools_refuse(path):
    _refused(WriteFileTool().validate_arguments({"path": path}), "write_file")
    _refused(WriteFileTool().execute(path=path, content="x"), "write_file")


@pytest.mark.skipif(not os.path.isdir("/System/Volumes/Data"), reason="no firmlinked data volume")
def test_firmlink_prefixed_paths_are_blocked_by_identity(g):
    before = _snapshot(g["tmp"])
    for target in (g["secret"], g["device"]):
        alias = "/System/Volumes/Data" + os.path.realpath(target)
        assert os.path.exists(alias)
        _read_tools_refuse(alias)
        _write_tools_refuse(alias)
    mail = "/System/Volumes/Data" + os.path.realpath(g["controls"]["mail_settings.json"])
    _write_tools_refuse(mail)
    _write_tools_refuse("/System/Volumes/Data" + os.path.realpath(g["data"] / "schedules" / "x"))
    assert _snapshot(g["tmp"]) == before


def test_dot_vol_aliases_are_refused(g):
    st, dst = os.stat(g["secret"]), os.stat(g["data"])
    before = _snapshot(g["tmp"])
    _read_tools_refuse(f"/.vol/{st.st_dev}/{st.st_ino}")
    _write_tools_refuse(f"/.vol/{dst.st_dev}/{dst.st_ino}/mail_settings.json")
    assert path_guard.read_block_reason(f"/.VOL/{st.st_dev}/{st.st_ino}") == path_guard.ALIAS
    assert _snapshot(g["tmp"]) == before


def test_hardlinks_to_protected_files_are_blocked(g):
    o = g["outside"]
    os.link(g["secret"], o / "hl-secret.txt")
    os.link(g["device"], o / "hl-device.txt")              # 受保护目录里的文件
    os.link(g["controls"]["mail_settings.json"], o / "hl-mail.json")
    before = _snapshot(g["tmp"])
    for p in (o / "hl-secret.txt", o / "hl-device.txt"):
        _read_tools_refuse(str(p))
        _write_tools_refuse(str(p))
        _refused(CopyFileTool().validate_arguments({"source": str(p),
                                                    "destination": str(g["tmp"] / "c")}),
                 "copy_file")
    _write_tools_refuse(str(o / "hl-mail.json"))
    assert MARKER in FileExtractTool().execute(path=str(o / "hl-mail.json"))   # 设置只拦写
    assert _snapshot(g["tmp"]) == before


def test_folded_spellings_hit_the_secret_rules_and_ordinary_names_pass(g):
    """ſ / K 之类经 _key（NFD + casefold）折叠后命中名字 / 位置规则——拒的理由是「凭据」，
    不是一刀切的别名拒绝；Straße / ﬁnal / İstanbul 这类普通名字照常读写。"""
    proj = g["tmp"] / "proj"
    proj.mkdir()
    (proj / ".secrets.env").write_text(f"K={MARKER}\n")
    aws = g["home"] / ".aws"
    aws.mkdir()
    (aws / "credentials").write_text(f"K={MARKER}\n")
    (proj / "credentials.json").write_text(f'{{"k": "{MARKER}"}}\n')
    for p in (str(proj / ".\u017fecrets.env"), "~/.aw\u017f/credentials",
              str(proj / "credential\u017f.json")):
        assert path_guard.read_block_reason(p) == path_guard.CREDENTIAL_READ, p
        assert path_guard.write_block_reason(p) == path_guard.CREDENTIAL_WRITE, p
        _read_tools_refuse(p)
        _write_tools_refuse(p)
    docs = g["tmp"] / "docs"
    docs.mkdir()
    for name in ("Stra\u00dfe.pdf", "\ufb01nal.docx", "\u0130stanbul.txt", "資料（１）.txt"):
        p = str(docs / name)
        assert path_guard.read_block_reason(p) is None and path_guard.write_block_reason(p) is None
        assert WriteFileTool().execute(path=p, content="ordinary text\n").startswith("OK"), name
        assert FileExtractTool().validate_arguments({"path": p}) is None, name
        assert "was not executed" not in FileExtractTool().execute(path=p), name   # .pdf 是假的


def test_home_and_repo_credential_locations(g):
    home, repo, data = g["home"], g["tmp"] / "repo", g["data"]
    blocked = [home / ".ssh" / "id_test", home / ".config" / "gh" / "hosts.yml",
               home / "Library" / "Keychains" / "login.db", home / ".netrc",
               home / ".appstoreconnect" / "private_keys" / "n.txt",
               home / ".config" / "colab-cli" / "s.json", home / ".docker" / "config.json",
               repo / ".keys" / "n.txt", repo / "reminder" / "n.txt", repo / "secrets" / "n.txt",
               repo / "backend" / "auth" / "devices.json", repo / ".colab-compute" / "s.json",
               data / "secrets" / "n.txt", data / "reminder" / "n.txt"]
    for p in blocked:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"v={MARKER}\n")
    before = _snapshot(g["tmp"])
    for p in blocked:
        _read_tools_refuse(str(p))
        _write_tools_refuse(str(p))
    assert _snapshot(g["tmp"]) == before


def test_generic_segment_names_only_count_under_known_roots(g):
    w = WriteFileTool()
    for rel in ("Documents/reminder/list.txt", "Documents/secrets/plan.txt",
                "code/backend/auth/handlers.py"):
        p = g["home"] / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        assert w.execute(path=str(p), content="ordinary\n").startswith("OK"), rel
        assert "ordinary" in FileExtractTool().execute(path=str(p)), rel
        assert MoveFileTool().validate_arguments({"source": str(p),
                                                  "destination": str(p) + ".moved"}) is None


def test_secret_path_matches_agrees_with_secret_path_hit():
    from framework.mcp.tools import shell_exec as se
    corpus = list(se._SECRET_PATH_SAMPLES) + list(se._SECRET_NAME_SAMPLES) + [
        "", "/", ".", "a/b", "~/.ssh", "/x/.env.local", "/x/notes.txt", "/x/backend/auth/y",
        "/x/auth/y", "/x/server.KEY", "*.p8", "./*.json", "/x/*/.env", "reminders.txt",
        "/x/secrets", "/x/.keys/k", "credentials.json", "/x/id_rsa.pub", "/a/b/c.pem/d",
        "/X/.ENV", "/x/Server.Pem", "/x/.Env.Local", "/X/BACKEND/AUTH/y", "/x/.SSH/id",
        "*.PEM", "dir/*.env", "[ab].key", "/x/dir/*.env", "a/b/c/d/.secrets.env",
        "/deep/nested/dir/structure/with/.aws/credentials", "/x/[ab]/.env",
        "~/.config/gh/hosts.yml", "/x/reminder/a/b.txt", "/x/y/z.p12", "./a/../.netrc"]
    for p in corpus:
        assert bool(se._secret_path_matches(p)) == se._secret_path_hit(p), p


def test_name_shaped_secrets_outside_the_data_root(g, monkeypatch):
    proj = g["tmp"] / "proj2"
    ssh = g["home"] / ".ssh"
    for p in (proj / ".env", ssh / "x", proj / "x.pem"):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"V={MARKER}\n")
    before = _snapshot(g["tmp"])
    for p in (proj / ".env", ssh / "x", proj / "x.pem"):
        _read_tools_refuse(str(p))
        _write_tools_refuse(str(p))
        _refused(CopyFileTool().execute(source=str(p), destination=str(g["tmp"] / "cp")),
                 "copy_file")
    assert _snapshot(g["tmp"]) == before

    class _Out:
        returncode, stderr = 0, ""
        stdout = f"{proj / '.env'}\n{ssh / 'x'}\n{proj / 'x.pem'}\n"

    monkeypatch.setattr(file_nav.subprocess, "run", lambda *a, **k: _Out())
    out = FindFilesTool().execute(query="V", search_content=True)
    assert out.startswith("No files matched") and MARKER not in out


def _keynote_zip(path):
    import zipfile
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Index/Document.iwa", b"\x00" * 16)


def test_keynote_documents_are_not_credentials(g, monkeypatch):
    from framework.mcp.tools import file_manage
    monkeypatch.setattr(file_manage, "_trash_native", lambda p: f"Moved to Trash (recoverable): {p}")
    docs = g["home"] / "Documents"
    docs.mkdir()
    zipped = docs / "Q3 plan.key"
    _keynote_zip(zipped)
    package = docs / "Deck.key"
    (package / "Data").mkdir(parents=True)
    (package / "Index.zip").write_bytes(b"PK\x03\x04rest")
    archive = docs / "archive"
    archive.mkdir()
    for p in (zipped, package):
        assert path_guard.read_block_reason(str(p)) is None, p
        assert OpenPathTool().validate_arguments({"target": str(p)}) is None, p
        assert TrashFileTool().validate_arguments({"path": str(p)}) is None, p
        args = {"source": str(p), "destination": str(archive)}
        assert MoveFileTool().validate_arguments(args) is None, p
        assert MoveFileTool().execute(**args).startswith("Moved"), p
        moved = archive / p.name
        assert TrashFileTool().execute(path=str(moved)).startswith("Moved to Trash")
    # 新建一个 .key 文件不泄露任何东西：写放行
    assert path_guard.write_block_reason(str(docs / "new deck.key")) is None
    assert path_guard.read_block_reason(str(docs / "missing.key")) == path_guard.CREDENTIAL_READ


def test_pem_style_key_files_stay_blocked(g):
    pem = g["home"] / "Documents" / "server.key"
    pem.parent.mkdir(parents=True)
    pem.write_text(f"-----BEGIN PRIVATE KEY-----\n{MARKER}\n")
    before = _snapshot(g["tmp"])
    _read_tools_refuse(str(pem))
    _write_tools_refuse(str(pem))
    err = OpenPathTool().validate_arguments({"target": str(pem)})
    assert err and "credentials" in err
    _refused(MoveFileTool().validate_arguments({"source": str(pem),
                                                "destination": str(g["tmp"] / "m.key")}),
             "move_file")
    _refused(TrashFileTool().validate_arguments({"path": str(pem)}), "trash_file")
    assert _snapshot(g["tmp"]) == before


def test_missing_control_file_cannot_be_squatted_as_a_folder(g):
    mail = g["controls"]["mail_settings.json"]
    mail.unlink()
    before = _snapshot(g["tmp"])
    for p in (mail / "x.txt", mail / "deeper" / "y.txt"):
        _write_tools_refuse(str(p))
    assert not mail.exists() and _snapshot(g["tmp"]) == before
    mail.mkdir()                                   # 已经被占成目录：其下同样拦
    _write_tools_refuse(str(mail / "x.txt"))


def test_code_explore_refuses_roots_and_ancestors_of_protected_dirs(g):
    tool = CodeExploreTool()
    for p in (str(g["data"]), str(g["home"]), str(g["tmp"]), "~"):
        _refused(tool.validate_arguments({"project_path": p, "mode": "status"}), "code_explore")
        _refused(tool.execute(project_path=p, mode="status"), "code_explore")
    proj = g["home"] / "code" / "app"
    proj.mkdir(parents=True)
    assert tool.validate_arguments({"project_path": str(proj), "mode": "status"}) is None


def test_ledgers_are_write_blocked_but_readable(g):
    from framework.cloud.advisor import egress_log_path
    from framework.core import events
    ledger = egress_log_path()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text('{"usd": 0.01}\n')
    ev = events.get_path()
    ev.write_text('{"event": "x"}\n')
    for p in (ledger, ev, g["data"] / "guardrail_events.jsonl"):
        assert path_guard.write_block_reason(str(p)) == path_guard.LEDGER_WRITE, p
        _write_tools_refuse(str(p))
        _refused(TrashFileTool().validate_arguments({"path": str(p)}), "trash_file")
    assert "usd" in FileExtractTool().execute(path=str(ledger))
    assert "event" in FileExtractTool().execute(path=str(ev))


def test_find_files_filters_only_as_far_as_it_shows(g, monkeypatch):
    plain = g["tmp"] / "many"
    plain.mkdir()
    hits = [str(g["secret"])]
    for i in range(400):
        f = plain / f"f{i:03d}.txt"
        f.write_text("x")
        hits.append(str(f))

    class _Out:
        returncode, stderr, stdout = 0, "", "\n".join(hits) + "\n"

    monkeypatch.setattr(file_nav.subprocess, "run", lambda *a, **k: _Out())
    calls = []
    real = path_guard.readable_filter

    def counting():
        ok = real()
        return lambda p: calls.append(p) or ok(p)

    monkeypatch.setattr(path_guard, "readable_filter", counting)
    os.utime(g["secret"], (2_000_000_000, 2_000_000_000))      # 最新 → 排在最前、会被判到
    out = FindFilesTool().execute(query="x", search_content=True)
    assert len(calls) == file_nav._FIND_CAP + 1                 # 只判到够数为止
    assert out.startswith("30+ matches (showing 30") and str(g["secret"]) not in out


# ── 第三轮：装好的 app 的数据根（dev 形态）、硬链接上限、字面文件名、计数、名单闸后缀 ─────────

def test_installed_app_data_root_is_protected_in_dev_form(g):
    """dev 形态（数据根 = 别处）下，家目录里装好的 app 的数据根照样逐项护住，但不整根拦。"""
    app = g["home"] / "Library" / "Application Support" / "dev.enkin.macagent"
    secret_like = [app / "auth" / "devices.json", app / "push" / "t.json",
                   app / "registrations" / "r.yaml", app / "api_tools" / ".secrets.env",
                   app / "api_tools" / "decl.yaml"]
    write_only = [app / "mail_settings.json", app / "page_publish.json",
                  app / "approval_policy.json", app / "search_providers.json",
                  app / "schedules" / "job.json", app / "skills" / "trip.md",
                  app / "cloud" / "egress.jsonl", app / "guardrail_events.jsonl"]
    for p in secret_like + write_only:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"v={MARKER}\n")
    before = _snapshot(g["tmp"])
    for p in secret_like:
        _read_tools_refuse(str(p))
        _write_tools_refuse(str(p))
    for p in write_only:
        _write_tools_refuse(str(p))
        assert MARKER in FileExtractTool().execute(path=str(p)), p
    assert _snapshot(g["tmp"]) == before
    asset = app / "sessions" / "s1" / "assets" / "report.md"
    asset.parent.mkdir(parents=True)
    assert WriteFileTool().execute(path=str(asset), content="ok\n").startswith("OK")
    assert "ok" in FileExtractTool().execute(path=str(asset))


def test_hardlink_scan_overflow_is_refused_with_its_own_reason(g, monkeypatch):
    monkeypatch.setattr(path_guard, "_HARDLINK_SCAN_CAP", 10)
    for i in range(12):
        (g["data"] / "auth" / f"d{i}.json").write_text("x")
    plain = g["tmp"] / "plain-a.txt"
    plain.write_text("ordinary\n")
    os.link(plain, g["tmp"] / "plain-b.txt")                   # 普通的多链接文件
    assert path_guard.read_block_reason(str(plain)) == path_guard.UNVERIFIED
    out = FileExtractTool().execute(path=str(plain))
    assert "could not be verified" in out and "credentials" not in out


def test_ordinary_multilink_file_passes_next_to_a_big_protected_dir(g):
    auth = g["data"] / "auth"
    for i in range(5200):
        (auth / f"d{i:04d}.json").write_bytes(b"")
    plain = g["tmp"] / "pnpm-like.txt"
    plain.write_text("ordinary\n")
    os.link(plain, g["tmp"] / "pnpm-like-2.txt")
    assert path_guard.read_block_reason(str(plain)) is None
    assert "ordinary" in FileExtractTool().execute(path=str(plain))
    os.link(g["device"], g["tmp"] / "hl-dev.txt")              # 而真正的硬链接照样拦
    assert path_guard.read_block_reason(str(g["tmp"] / "hl-dev.txt")) == path_guard.CREDENTIAL_READ


@pytest.mark.parametrize("name, blocked", [
    ("server[1].pem", True), ("x*.pem", True), ("id?.key", True), (".env.*", True),
    ("a*.env", False), (".env?", False), ("[ab].txt", False), ("notes*.txt", False)])
def test_name_rules_read_real_file_names_literally(g, name, blocked):
    p = g["tmp"] / "lit" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(f"v={MARKER}\n")
    got = path_guard.read_block_reason(str(p))
    assert (got == path_guard.CREDENTIAL_READ) is blocked, (name, got)
    out = FileExtractTool().execute(path=str(p))
    assert (MARKER in out) is not blocked, (name, out)


def _flagged(classes):
    out = set()
    for name, cls in classes.items():
        if getattr(cls, "approval_pinned", False) is True:
            continue
        props = set(((cls.parameters or {}).get("properties") or {}))
        if props & _PATH_PARAMS or any(p.endswith(_PATH_SUFFIXES) for p in props):
            out.add(name)
    return out


def test_registry_gate_suffix_rule_flags_new_path_parameters():
    class _Dummy(BaseTool):
        name = "export_report"
        description = "dummy"
        parameters = {"properties": {"output_path": {"type": "string"}}, "required": []}

        def execute(self, **kw):
            return ""

    class _Pinned(_Dummy):
        name = "pinned_export"
        approval_pinned = True

    assert _flagged({"export_report": _Dummy, "pinned_export": _Pinned}) == {"export_report"}
