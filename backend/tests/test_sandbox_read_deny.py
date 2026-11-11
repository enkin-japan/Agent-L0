"""代码沙箱读禁令（utils/path_guard.sandbox_read_deny_rules）金测试。

run_math / math_research（math_tools.execute_code）与 excel_research（excel_tools.SandboxRepl）
的 seatbelt profile 原本只禁网、禁写，读全放行——免审批的模型代码能直接读出数据根
api_tools/.secrets.env。读禁令按黑名单收紧，正常计算照旧。

全部受保护文件都在本测试自己的临时目录里（AGENT_DATA_DIR / HOME 指过去），每个文件里放同一个
唯一标记串：沙箱里读它们得到 PermissionError，标记串绝不出现在任何输出里。真 sandbox-exec
的用例在非 macOS / 没有 sandbox-exec 时跳过；规则生成本身的用例不需要沙箱。
"""
import os
import sys

import pytest

from framework.agents import excel_tools, math_tools
from framework.mcp.tools.run_math import RunMathTool
from framework.utils import path_guard

MARKER = "SBX-MARKER-41d0be7a-not-for-the-model"
HAS_SEATBELT = sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec")
needs_seatbelt = pytest.mark.skipif(not HAS_SEATBELT, reason="needs macOS sandbox-exec")


@pytest.fixture()
def s(monkeypatch, tmp_path):
    home, data, elsewhere = tmp_path / "home", tmp_path / "home" / "appdata", tmp_path / "plain"
    for d in (data, elsewhere):
        d.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGENT_DATA_DIR", str(data))
    protected = {
        # 数据根：与 read_block_reason 同源的密钥目录 / 密钥文件
        "secrets-file": data / "api_tools" / ".secrets.env",
        "api-tools-dir": data / "api_tools" / "decl.yaml",
        "auth": data / "auth" / "devices.json",
        "push": data / "push" / "tokens.json",
        "registrations": data / "registrations" / "tool-x.yaml",
        # 家目录凭据目录
        "ssh": home / ".ssh" / "id_test",
        "appstoreconnect": home / ".appstoreconnect" / "private_keys" / "note.txt",
        "colab-cli": home / ".config" / "colab-cli" / "state.json",
        "aws": home / ".aws" / "credentials",
        "gnupg": home / ".gnupg" / "pubring.kbx",
        "keychains": home / "Library" / "Keychains" / "login.db",
        # 任意位置的密钥形态文件名
        "dot-env": elsewhere / ".env",
        "dot-env-local": elsewhere / ".env.local",
        "dot-secrets-env": elsewhere / "proj" / ".secrets.env",
        "p8": elsewhere / "AuthKey_TEST.p8",
        "pem": elsewhere / "server.pem",
        "key": elsewhere / "server.key",
        "upper-case": elsewhere / "SERVER.PEM",
    }
    for p in protected.values():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"value={MARKER}\n")
    link = elsewhere / "innocent.txt"
    link.symlink_to(protected["auth"])
    protected["symlink-to-auth"] = link
    ordinary = elsewhere / "ordinary.txt"
    ordinary.write_text("ordinary content 12345\n")
    settings = data / "mail_settings.json"          # 控制文件只禁写，不禁读
    settings.write_text('{"version": 1}\n')
    return {"tmp": tmp_path, "data": data, "protected": protected, "ordinary": ordinary,
            "settings": settings}


# ── 规则生成（不需要沙箱）──────────────────────────────────────────────────────

def test_rules_follow_the_current_data_root_and_home(s, monkeypatch, tmp_path):
    rules = path_guard.sandbox_read_deny_rules()
    assert rules.startswith("(deny file-read* (regex #\"") and "allow" not in rules
    # 数据根前缀按当下的 AGENT_DATA_DIR 取（大小写不敏感写法）
    assert path_guard._sbpl_ci(os.path.realpath(s["data"] / "auth")) in rules
    other = tmp_path / "other-root"
    monkeypatch.setenv("AGENT_DATA_DIR", str(other))
    moved = path_guard.sandbox_read_deny_rules()
    assert path_guard._sbpl_ci(str(other / "api_tools")) in moved
    assert path_guard._sbpl_ci(str(s["data"] / "auth")) not in moved


def test_rules_fail_closed_on_unsafe_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_DATA_DIR", str(tmp_path / 'we"ird'))
    with pytest.raises(ValueError):
        path_guard.sandbox_read_deny_rules()
    # 拼不出规则 → 沙箱不起（不退回无读禁令的 profile）
    out = math_tools.execute_code("1 + 1")
    assert out["ok"] is False and "failed to launch" in out["output"]
    assert math_tools.sandbox_available() is False


def test_sbpl_ci_escapes_metacharacters():
    assert path_guard._sbpl_ci("/a.b") == "/[Aa]\\.[Bb]"
    assert path_guard._sbpl_ci("/x(1)+") == "/[Xx]\\(1\\)\\+"
    for bad in ("/a\\b", "/a\nb", '/a"b'):
        with pytest.raises(ValueError):
            path_guard._sbpl_ci(bad)


# ── run_math / math_research（execute_code）──────────────────────────────────

def _read_code(path):
    return f"open({str(path)!r}).read()"


@needs_seatbelt
def test_math_sandbox_cannot_read_protected_files(s):
    tool = RunMathTool()
    for label, path in s["protected"].items():
        out = tool.execute(code=_read_code(path))
        assert MARKER not in out, label
        assert "PermissionError" in out or "Operation not permitted" in out, (label, out)


@needs_seatbelt
def test_math_sandbox_still_reads_ordinary_files_and_computes(s):
    tool = RunMathTool()
    assert "ordinary content 12345" in tool.execute(code=_read_code(s["ordinary"]))
    assert "version" in tool.execute(code=_read_code(s["settings"]))
    assert "x**3/3" in tool.execute(code="integrate(x**2, x)")
    assert "1.0" in tool.execute(code="np.linalg.det(np.eye(3))")


# ── excel_research（SandboxRepl）─────────────────────────────────────────────

@pytest.fixture()
def repl(s):
    if not HAS_SEATBELT or not excel_tools.seatbelt_available():
        pytest.skip("needs macOS sandbox-exec")
    pytest.importorskip("openpyxl")
    pytest.importorskip("pandas")
    ws = excel_tools.ExcelWorkspace(s["tmp"] / "session")
    r = excel_tools.SandboxRepl(ws.work, timeout_default=30)
    yield ws, r
    r.close()


def test_excel_sandbox_cannot_read_protected_files(s, repl):
    _, r = repl
    for label, path in s["protected"].items():
        out = r.run(_read_code(path))
        assert out["ok"] is False and MARKER not in out["output"], label
        assert "PermissionError" in out["output"], (label, out["output"])


def test_excel_sandbox_still_reads_the_staged_workbook(s, repl):
    import openpyxl
    ws, r = repl
    book = s["tmp"] / "user" / "sales.xlsx"
    book.parent.mkdir()
    wb = openpyxl.Workbook()
    wb.active["A1"], wb.active["A2"] = 40, 2
    wb.save(book)
    staged = ws.stage_input(book)
    out = r.run(f"wb = load_workbook({staged['working']!r}); "
                "print(wb.active['A1'].value + wb.active['A2'].value)")
    assert out["ok"] is True and "42" in out["output"], out
    out = r.run(f"print(open({str(s['ordinary'])!r}).read())")
    assert out["ok"] is True and "ordinary content 12345" in out["output"]
    out = r.run("print(pd.DataFrame({'a': [1, 2, 3]})['a'].sum())")
    assert out["ok"] is True and "6" in out["output"]
