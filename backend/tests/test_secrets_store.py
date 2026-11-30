"""数据根 api_tools/.secrets.env 的写入面金测试（build 87 S1）：原子写 + 0600、auth.env 保留名、
delete_secret。

隔离：AGENT_DATA_DIR 与 HOME 都钉到本测试的 tmp_path——secrets_path() = data_dir()/api_tools/
.secrets.env，data_dir() 每次现读 AGENT_DATA_DIR；仓库手写声明目录 DECL_DIR 也换成临时目录。
所有密钥值都是一眼假的占位串；任何 HTTP 出口都直接判失败。
"""
import asyncio
import os
import stat
from types import SimpleNamespace

import pytest
import yaml
from fastapi import HTTPException

from framework.agents import search_providers
from framework.api import routes
from framework.api.schemas import ApiToolPatchRequest, ApiToolSaveRequest, ApiToolTestRequest
from framework.core import pending_registrations as pending
from framework.mail import settings as mail_settings
from framework.mcp.registry import MCPRegistry
from framework.mcp.tools import api_tool_factory as factory
from framework.mcp.tools.register_tools import RegisterApiToolTool

DUMMY = "dummy-not-a-real-key"
RESERVED = ["MAIL_SMTP_PASSWORD", "SEARCH_API_KEY_X",
            # 后端进程自己的服务密钥（shell_exec._SECRET_ENV_NAMES）
            "AGENT_API_KEY", "INFER_API_KEY", "RAG_API_KEY", "RAG_COMPUTE_API_KEY",
            "GIT_TOKEN", "HF_TOKEN", "BENCH_KEY",
            # 云端顾问缺省 key_env（config.yaml cloud.providers）
            "CLOUD_OPENAI_API_KEY", "CLOUD_ANTHROPIC_API_KEY"]
ORDINARY = "S1_ORDINARY_TEST_KEY"


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("AGENT_DATA_DIR", str(d))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(factory, "DECL_DIR", tmp_path / "repo-declarations")
    for name in list(os.environ):
        if (name.startswith(search_providers.SECRET_PREFIX) or name in RESERVED
                or name.startswith("S1_")):
            monkeypatch.delenv(name)
    import requests
    monkeypatch.setattr(requests, "request",
                        lambda *a, **k: pytest.fail("no HTTP may leave these tests"))
    assert factory.secrets_path() == d / "api_tools" / ".secrets.env"
    return d


def _secrets_dir_listing():
    return sorted(p.name for p in factory.secrets_path().parent.iterdir())


# ---------------------------------------------------------------- 原子写 + 0600

@pytest.mark.parametrize("fail_at", ["write", "fsync", "replace"])
def test_write_failure_midway_keeps_original_and_leaves_no_temp(data, monkeypatch, fail_at):
    factory.write_secret("S1_A", "aaaa")
    factory.write_secret("S1_B", "bbbb")
    path = factory.secrets_path()
    before = path.read_bytes()

    real_write = os.write

    def partial_write(fd, buf):                 # 磁盘写满：写进去一半后 ENOSPC
        real_write(fd, bytes(buf)[: max(1, len(buf) // 2)])
        raise OSError(28, "No space left on device")

    def boom(*a, **k):
        raise OSError(5, "I/O error")

    target = {"write": partial_write, "fsync": boom, "replace": boom}[fail_at]
    with pytest.MonkeyPatch.context() as mp:      # 只撤这一处桩，数据根隔离不动
        mp.setattr(os, fail_at, target)
        with pytest.raises(OSError):
            factory.write_secret("S1_C", "c" * 4096)
    assert path.read_bytes() == before
    assert _secrets_dir_listing() == [".secrets.env"]


def test_delete_failure_midway_keeps_original(data):
    factory.write_secret("S1_A", "aaaa")
    factory.write_secret("S1_B", "bbbb")
    path = factory.secrets_path()
    before = path.read_bytes()

    def boom(*a, **k):
        raise OSError(5, "I/O error")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "fsync", boom)
        with pytest.raises(OSError):
            factory.delete_secret("S1_A")
    assert path.read_bytes() == before
    assert _secrets_dir_listing() == [".secrets.env"]


def test_new_secrets_file_is_0600_from_creation_under_permissive_umask(data):
    """umask 0 下观察每一个在密钥目录里被创建的文件「刚创建那一刻」的权限：必须已是 0600，
    且是 O_EXCL 新建（不是打开既有路径）。最终文件同样 0600。"""
    secrets_dir = factory.secrets_path().parent
    created = []
    real_open = os.open

    def spy_open(path, flags, *args, **kw):
        fd = real_open(path, flags, *args, **kw)
        if flags & os.O_CREAT and os.path.dirname(os.fspath(path)) == str(secrets_dir):
            created.append((os.fspath(path), flags, stat.S_IMODE(os.fstat(fd).st_mode)))
        return fd

    old_umask = os.umask(0)
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(os, "open", spy_open)
            factory.write_secret("S1_NEW", "nnnn")
    finally:
        os.umask(old_umask)
    assert created, "secrets file was not created through os.open"
    for path, flags, mode in created:
        assert mode == 0o600, (path, oct(mode))
        assert flags & os.O_EXCL, path
    assert stat.S_IMODE(factory.secrets_path().stat().st_mode) == 0o600
    assert factory.read_secret("S1_NEW") == "nnnn"


def test_existing_wider_file_ends_up_0600(data):
    path = factory.secrets_path()
    path.parent.mkdir(parents=True)
    path.write_text("S1_OLD=oooo\n")
    os.chmod(path, 0o644)
    factory.write_secret("S1_NEW", "nnnn")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text() == "S1_OLD=oooo\nS1_NEW=nnnn\n"     # 格式不变：KEY=VALUE 每行


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permissions")
def test_unreadable_existing_file_is_not_clobbered(data):
    """读不了现有文件（权限）≠ 文件不存在：照抛，绝不用「只剩新的一行」覆盖别的密钥。"""
    factory.write_secret("S1_A", "aaaa")
    path = factory.secrets_path()
    before = path.read_bytes()
    os.chmod(path, 0)
    try:
        with pytest.raises(PermissionError):
            factory.write_secret("S1_B", "bbbb")
    finally:
        os.chmod(path, 0o600)
    assert path.read_bytes() == before


# ---------------------------------------------------------------- auth.env 保留名

def _decl(env, name="s1_tool"):
    return {"name": name, "description": "synthetic", "endpoint": "https://fixture.invalid/x",
            "auth": {"env": env}}


@pytest.mark.parametrize("env", RESERVED + ["mail_smtp_password", " MAIL_SMTP_PASSWORD ",
                                            "SEARCH_API_KEY_BRAVE_A1B2C3", "search_api_key_y"])
def test_validate_rejects_reserved_auth_env(env):
    problem = factory._validate(_decl(env))
    assert problem and "保留" in problem


@pytest.mark.parametrize("env", [ORDINARY, "SEARCH_API_KEYS", "MY_MAIL_SMTP_PASSWORD_2"])
def test_validate_accepts_ordinary_auth_env(env):
    assert factory._validate(_decl(env)) is None


@pytest.fixture
def req(data, tmp_path):
    reg = MCPRegistry(tmp_path / "empty-tools")
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        mcp_registry=reg, orchestrator=SimpleNamespace(refresh_tools_declaration=lambda: None))))


def _nothing_saved():
    assert not factory.secrets_path().exists()
    assert not list(factory.user_decl_dir().glob("*.yaml"))


@pytest.mark.parametrize("env", RESERVED)
def test_entry_tool_call_register_api_tool_rejects_reserved(data, env):
    out = RegisterApiToolTool().execute(name="s1_tool", description="d",
                                        endpoint="https://fixture.invalid/x", auth_env=env)
    assert "未提交" in out and "保留" in out
    assert pending.list_pending() == []


def test_entry_tool_call_register_api_tool_accepts_ordinary(data):
    out = RegisterApiToolTool().execute(name="s1_tool", description="d",
                                        endpoint="https://fixture.invalid/x", auth_env=ORDINARY)
    assert "未提交" not in out
    assert [p["payload"]["auth"]["env"] for p in pending.list_pending()] == [ORDINARY]


@pytest.mark.parametrize("env", RESERVED)
def test_entry_http_save_rejects_reserved(req, env):
    body = ApiToolSaveRequest(name="s1_tool", description="d", endpoint="https://fixture.invalid/x",
                              auth={"env": env}, secret=DUMMY)
    with pytest.raises(HTTPException) as e:
        asyncio.run(routes.save_api_tool(req, body))
    assert e.value.status_code == 400 and "保留" in str(e.value.detail)
    _nothing_saved()


def test_entry_http_save_accepts_ordinary(req):
    body = ApiToolSaveRequest(name="s1_tool", description="d", endpoint="https://fixture.invalid/x",
                              auth={"env": ORDINARY}, secret=DUMMY)
    asyncio.run(routes.save_api_tool(req, body))
    assert factory.read_secret(ORDINARY) == DUMMY


@pytest.mark.parametrize("env", RESERVED)
def test_entry_http_patch_rejects_reserved(req, env):
    asyncio.run(routes.save_api_tool(req, ApiToolSaveRequest(
        name="s1_tool", description="d", endpoint="https://fixture.invalid/x",
        auth={"env": ORDINARY})))
    saved = factory.user_decl_dir() / "s1_tool.yaml"
    before = saved.read_bytes()
    with pytest.raises(HTTPException) as e:
        asyncio.run(routes.patch_api_tool("s1_tool", req, ApiToolPatchRequest(auth={"env": env})))
    assert e.value.status_code == 400 and "保留" in str(e.value.detail)
    assert saved.read_bytes() == before


@pytest.mark.parametrize("env", RESERVED)
def test_entry_http_test_call_rejects_reserved(req, env):
    body = ApiToolTestRequest(name="s1_tool", description="d", endpoint="https://fixture.invalid/x",
                              auth={"env": env})
    with pytest.raises(HTTPException) as e:
        asyncio.run(routes.test_api_tool(req, body))
    assert e.value.status_code == 400 and "保留" in str(e.value.detail)


@pytest.mark.parametrize("env", RESERVED)
def test_entry_pending_confirm_rejects_reserved(req, env):
    """注册单在本改动前就已落盘（绕过了提交口校验）：确认时同样被拒，注册单留着可驳回。"""
    rid = pending.submit("api_tool", "s1_tool", _decl(env))
    with pytest.raises(HTTPException) as e:
        asyncio.run(routes.confirm_registration(rid, req))
    assert e.value.status_code == 400 and "保留" in str(e.value.detail)
    _nothing_saved()
    assert pending.get(rid) is not None


@pytest.mark.parametrize("env", RESERVED)
def test_entry_startup_persisted_reserved_decl_fails_closed(req, monkeypatch, env):
    """已落盘的旧声明点名保留变量、且密钥确实在（文件 + 环境变量）：启动装配跳过它（不崩、
    不上架），管理清单显示原因、不读密钥。"""
    factory.write_secret(env, DUMMY)
    monkeypatch.setenv(env, DUMMY)
    decl_dir = factory.user_decl_dir()
    decl_dir.mkdir(parents=True, exist_ok=True)
    (decl_dir / "s1_tool.yaml").write_text(yaml.safe_dump(_decl(env)))
    (decl_dir / "s1_ok.yaml").write_text(yaml.safe_dump(_decl(ORDINARY, name="s1_ok")))
    classes = factory.build_tool_classes(decl_dir, set(), "data/api_tools")
    assert [c.__name__ for c in classes] == ["ApiTool_s1_ok"]
    items = {i["file"]: i for i in factory.load_declarations(decl_dir, "user")}
    assert "保留" in items["s1_tool.yaml"]["problem"]
    listed = {t["file"]: t for t in asyncio.run(routes.list_api_tools(req))["tools"]}
    bad = listed["s1_tool.yaml"]
    assert "保留" in bad["problem"] and bad["has_secret"] is False and bad["auth_env"] is None
    assert DUMMY not in str(listed)


@pytest.mark.parametrize("env", RESERVED)
def test_synth_class_bypassing_validate_never_reads_reserved_secret(data, monkeypatch, env):
    """纵深：跳过 _validate 直接合成的类也拿不到保留密钥 → 不可用、请求头里没有它。"""
    monkeypatch.setenv(env, DUMMY)
    tool = factory.synth_class(_decl(env), "test")()
    assert tool._key_value() == "" and tool.is_available() is False


# ---------------------------------------------------------------- delete_secret

def test_delete_secret_removes_only_that_line(data):
    path = factory.secrets_path()
    path.parent.mkdir(parents=True)
    path.write_bytes(b"S1_A=aaaa\n# hand note\nS1_B=bbbb\nS1_C= cccc \n")
    os.chmod(path, 0o600)
    factory.delete_secret("S1_B")
    assert path.read_bytes() == b"S1_A=aaaa\n# hand note\nS1_C= cccc \n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert factory.read_secret("S1_B") == ""
    assert factory.read_secret("S1_A") == "aaaa" and factory.read_secret("S1_C") == "cccc"
    factory.delete_secret("S1_A")
    factory.delete_secret("S1_C")
    assert path.read_bytes() == b"# hand note\n"
    assert _secrets_dir_listing() == [".secrets.env"]


def test_delete_absent_name_is_a_noop(data):
    factory.delete_secret("S1_NOPE")                 # 文件都不存在：不报错、不建文件
    assert not factory.secrets_path().exists()
    factory.write_secret("S1_A", "aaaa")
    path = factory.secrets_path()
    st, before = path.stat(), path.read_bytes()
    factory.delete_secret("S1_NOPE")
    after = path.stat()
    assert path.read_bytes() == before
    assert (after.st_ino, after.st_mtime_ns) == (st.st_ino, st.st_mtime_ns)   # 根本没重写


def test_old_empty_value_line_reads_as_unset_and_can_be_deleted(data):
    path = factory.secrets_path()
    path.parent.mkdir(parents=True)
    path.write_text("SEARCH_API_KEY_OLD_000000=\nS1_A=aaaa\n")
    assert factory.read_secret("SEARCH_API_KEY_OLD_000000") == ""
    factory.delete_secret("SEARCH_API_KEY_OLD_000000")
    assert path.read_text() == "S1_A=aaaa\n"


def _lines_named(name):
    path = factory.secrets_path()
    if not path.exists():
        return []
    return [l for l in path.read_text().splitlines() if l.split("=", 1)[0].strip() == name]


@pytest.fixture
def sp_root(data, monkeypatch):
    monkeypatch.setattr(search_providers, "_root_override", None)
    return data


def test_provider_removal_leaves_no_empty_line(sp_root):
    keep = search_providers.add_provider("tavily", "", DUMMY + "-keep")["id"]
    pid = search_providers.add_provider("brave", "", DUMMY)["id"]
    env = search_providers.env_name_for(pid)
    assert len(_lines_named(env)) == 1
    assert search_providers.delete_provider(pid) is True
    assert _lines_named(env) == []
    assert search_providers.has_secret(keep) is True


def test_provider_add_rollback_leaves_no_empty_line(sp_root, monkeypatch):
    def broken_save(_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(search_providers, "_save", broken_save)
    with pytest.raises(OSError):
        search_providers.add_provider("brave", "", DUMMY)
    assert not any(l.startswith(search_providers.SECRET_PREFIX)
                   for l in factory.secrets_path().read_text().splitlines())



# ---------------------------------------------------------------- 保留名：来源与动态配置

def test_reserved_set_covers_backend_service_keys():
    assert {"AGENT_API_KEY", "INFER_API_KEY", "RAG_API_KEY", "RAG_COMPUTE_API_KEY",
            "MAIL_SMTP_PASSWORD", "CLOUD_OPENAI_API_KEY",
            "CLOUD_ANTHROPIC_API_KEY"} <= factory.RESERVED_SECRET_NAMES


def test_configured_cloud_key_env_is_reserved(monkeypatch):
    """config 里把云端顾问的 key_env 改成别的名字：那个名字同样保留（现读 config）。"""
    from framework.utils import config_loader
    real = config_loader.load_section

    def fake(name):
        if name == "cloud":
            return {"providers": [{"name": "x", "key_env": "S1_RENAMED_CLOUD_KEY"},
                                  {"name": "y"}, "junk"]}
        return real(name)

    assert factory._validate(_decl("S1_RENAMED_CLOUD_KEY")) is None
    monkeypatch.setattr(config_loader, "load_section", fake)
    assert "保留" in factory._validate(_decl("S1_RENAMED_CLOUD_KEY"))
    assert "保留" in factory._validate(_decl("s1_renamed_cloud_key"))
    assert factory._validate(_decl(ORDINARY)) is None


def test_broken_cloud_config_does_not_break_validation(monkeypatch):
    from framework.utils import config_loader
    monkeypatch.setattr(config_loader, "load_section",
                        lambda name: {"providers": 42} if name == "cloud" else {})
    assert factory._validate(_decl(ORDINARY)) is None
    assert "保留" in factory._validate(_decl("INFER_API_KEY"))


def test_repo_declarations_still_valid():
    """仓库 api_tools/ 里现有的手写声明（只用普通变量名）不受保留名影响。"""
    from pathlib import Path
    repo_dir = Path(factory.__file__).resolve().parents[4] / "api_tools"
    items = factory.load_declarations(repo_dir, "repo")
    assert items, "expected repo declarations"
    assert [i["file"] for i in items if i["problem"]] == []


# ---------------------------------------------------------------- 名字 / 值校验

BAD_NAMES = ["", "S1 A", "S1_A=B", "S1_A\n", "S1\rA", "\tS1", "S1\u2028A", None, 7]
BAD_VALUES = ["a\nS1_B=evil", "a\rb", "a\x0bb", "a\x0cb", "a\x1cb", "a\x1db", "a\x1eb",
              "a\x85b", "a\u2028b", "a\u2029b", "trailing\n", None, 7]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_write_secret_rejects_bad_name_and_leaves_file(data, name):
    factory.write_secret("S1_A", "aaaa")
    before = factory.secrets_path().read_bytes()
    with pytest.raises(ValueError) as e:
        factory.write_secret(name, "vvvv")
    assert factory.secrets_path().read_bytes() == before
    assert _secrets_dir_listing() == [".secrets.env"]
    assert "vvvv" not in str(e.value)


@pytest.mark.parametrize("value", BAD_VALUES)
def test_write_secret_rejects_line_break_value_and_leaves_file(data, value):
    factory.write_secret("S1_A", "aaaa")
    factory.write_secret("S1_B", "bbbb")
    before = factory.secrets_path().read_bytes()
    with pytest.raises(ValueError) as e:
        factory.write_secret("S1_A", value)
    assert factory.secrets_path().read_bytes() == before
    assert _secrets_dir_listing() == [".secrets.env"]
    if isinstance(value, str):
        assert value not in str(e.value) and "evil" not in str(e.value)
    assert factory.read_secret("S1_B") == "bbbb"


def test_write_secret_rejects_on_fresh_root_without_creating_anything(data):
    with pytest.raises(ValueError):
        factory.write_secret("S1_A", "a\nS1_B=evil")
    assert not factory.secrets_path().exists()


def test_write_secret_accepts_ordinary_value_with_inner_spaces_and_equals(data):
    factory.write_secret("S1_A", "abc=def ghi")
    assert factory.read_secret("S1_A") == "abc=def ghi"


@pytest.mark.parametrize("name", BAD_NAMES)
def test_delete_secret_rejects_bad_name_and_leaves_file(data, name):
    factory.write_secret("S1_A", "aaaa")
    before = factory.secrets_path().read_bytes()
    with pytest.raises(ValueError):
        factory.delete_secret(name)
    assert factory.secrets_path().read_bytes() == before


# ---------------------------------------------------------------- 管理清单不泄露「是否已设」

@pytest.mark.parametrize("env", RESERVED)
def test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed(
        req, monkeypatch, env):
    """纵深：就算某天 _validate 放过了保留名，清单也不读、不回「是否已设」。"""
    factory.write_secret(env, DUMMY)
    monkeypatch.setenv(env, DUMMY)
    decl_dir = factory.user_decl_dir()
    (decl_dir / "s1_tool.yaml").write_text(yaml.safe_dump(_decl(env)))
    monkeypatch.setattr(factory, "_validate", lambda decl: None)
    item = asyncio.run(routes.list_api_tools(req))["tools"][0]
    assert item["problem"] is None and item["auth_env"] == env
    assert item["has_secret"] is False


def test_list_api_tools_has_secret_true_for_ordinary(req):
    factory.write_secret(ORDINARY, DUMMY)
    decl_dir = factory.user_decl_dir()
    (decl_dir / "s1_tool.yaml").write_text(yaml.safe_dump(_decl(ORDINARY)))
    assert asyncio.run(routes.list_api_tools(req))["tools"][0]["has_secret"] is True


@pytest.mark.parametrize("env", RESERVED)
def test_list_registrations_has_secret_false_for_reserved(req, monkeypatch, env):
    """改动前落盘、点名保留变量的注册单：待确认清单里 has_secret 恒 False。"""
    factory.write_secret(env, DUMMY)
    monkeypatch.setenv(env, DUMMY)
    pending.submit("api_tool", "s1_tool", _decl(env))
    pending.submit("api_tool", "s1_ok", _decl(ORDINARY, name="s1_ok"))
    factory.write_secret(ORDINARY, DUMMY)
    items = {i["payload"]["name"]: i for i in
             asyncio.run(routes.list_registrations(req))["registrations"]}
    assert items["s1_tool"]["has_secret"] is False
    assert items["s1_ok"]["has_secret"] is True
