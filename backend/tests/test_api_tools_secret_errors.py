"""POST /api/v1/api-tools 带密钥保存时的错误路径金测试（build 87 一审 m2）。

`_save_api_tool_impl` 里 `write_secret` 抛错的三类：
- 名字 / 值格式不合法（ValueError）→ 400，固定文案；
- 现有密钥文件不是合法 UTF-8（UnicodeDecodeError，是 ValueError 的子类）→ 503，不是 400 / 500；
- 现有密钥文件读不了（PermissionError 等 OSError）→ 503，不是 500。
三类都不得写出声明 yaml、不得改动现有密钥文件，响应体不回显提交的值或文件里的字节。

在生产 app 上真跑（TestClient，不走 lifespan / 装配），看到的是真实状态码与响应体。
隔离：AGENT_DATA_DIR 与 HOME 都钉到本测试的 tmp_path（secrets_path() = data_dir()/api_tools/
.secrets.env），仓库手写声明目录 DECL_DIR 换成临时目录；所有密钥值都是一眼假的占位串；
任何 HTTP 出口都直接判失败。
"""
import os
import pathlib
import stat

import pytest
from fastapi.testclient import TestClient

from framework.mcp.registry import MCPRegistry
from framework.mcp.tools import api_tool_factory as factory

KEY = "routes-key-for-tests"
AUTH = {"Authorization": f"Bearer {KEY}"}
URL = "/api/v1/api-tools"
ENV_NAME = "S1_SECRET_ERRORS_TEST_KEY"
OTHER_NAME = "S1_SECRET_ERRORS_OTHER_KEY"
OTHER_VALUE = "fake-other-key-0001-keepme"
FAKE_SECRET = "fake-secret-0002-notreal"


@pytest.fixture()
def client(monkeypatch, tmp_path):
    import app as entry
    from framework.api.devices import DeviceStore
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("AGENT_DATA_DIR", str(data))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(factory, "DECL_DIR", tmp_path / "repo-declarations")
    for name in list(os.environ):
        if name.startswith("S1_"):
            monkeypatch.delenv(name)
    import requests
    monkeypatch.setattr(requests, "request",
                        lambda *a, **k: pytest.fail("no HTTP may leave these tests"))
    registry = MCPRegistry(tmp_path / "empty-tools")
    orchestrator = type("Orch", (), {"refresh_tools_declaration": lambda self: None})()
    for name, value in (("api_key", KEY), ("auth_devices", None),
                        ("device_store", DeviceStore(tmp_path / "auth" / "devices.json")),
                        ("compute_ready", True), ("compute_installed", True),
                        ("compute_state", "ready"),
                        ("mcp_registry", registry), ("orchestrator", orchestrator)):
        monkeypatch.setattr(entry.app.state, name, value, raising=False)
    assert factory.secrets_path() == data / "api_tools" / ".secrets.env"
    return TestClient(entry.app, raise_server_exceptions=False)


def _body(secret, env=ENV_NAME, name="s1_err_tool"):
    return {"name": name, "description": "synthetic", "endpoint": "https://fixture.invalid/x",
            "auth": {"env": env}, "secret": secret}


def _seed_other_key():
    """事先写入另一把钥：失败路径必须让整份文件逐字节不变。"""
    factory.write_secret(OTHER_NAME, OTHER_VALUE)
    return factory.secrets_path().read_bytes()


def _no_declaration_written():
    d = factory.user_decl_dir()
    assert not (d.exists() and list(d.glob("*.yaml"))), list(d.glob("*.yaml"))


def _no_temp_left():
    assert sorted(p.name for p in factory.secrets_path().parent.iterdir()) == [".secrets.env"]


# ---------------------------------------------------------------- 400：值 / 名字格式不合法

@pytest.mark.parametrize("secret", ["fake-line1\nfake-line2", "fake-cr\rfake-tail",
                                    "fake-ls fake-tail", "fake-trailing-newline\n"])
def test_secret_value_with_line_break_is_400_and_changes_nothing(client, secret):
    before = _seed_other_key()
    r = client.post(URL, json=_body(secret), headers=AUTH)
    assert r.status_code == 400, r.text
    assert "格式不合法" in r.json()["detail"]
    for part in secret.splitlines():
        assert part not in r.text
    assert factory.secrets_path().read_bytes() == before
    _no_declaration_written()
    _no_temp_left()


@pytest.mark.parametrize("env", ["S1 SPACED_NAME", "S1_EQ=NAME", "S1_TAB\tNAME"])
def test_secret_name_with_space_or_equals_is_400_and_changes_nothing(client, env):
    before = _seed_other_key()
    r = client.post(URL, json=_body(FAKE_SECRET, env=env), headers=AUTH)
    assert r.status_code == 400, r.text
    assert "格式不合法" in r.json()["detail"]
    assert FAKE_SECRET not in r.text
    assert factory.secrets_path().read_bytes() == before
    _no_declaration_written()


# ---------------------------------------------------------------- 503：现有密钥文件读不了

def test_existing_secrets_file_not_utf8_is_503_and_changes_nothing(client):
    path = factory.secrets_path()
    path.parent.mkdir(parents=True)
    raw = b"S1_SECRET_ERRORS_OTHER_KEY=fake-bytes-\xff\xfe-value\n"
    path.write_bytes(raw)
    os.chmod(path, 0o600)
    r = client.post(URL, json=_body(FAKE_SECRET), headers=AUTH)
    assert r.status_code == 503, r.text
    assert r.json()["detail"] == "密钥文件暂时无法读写，未保存"
    # 不带 UnicodeDecodeError 的文本（字节值、偏移）、不带文件内容、不带提交的值
    for leak in ("0xff", "0xfe", "position", "utf-8", "fake-bytes", FAKE_SECRET):
        assert leak not in r.text, leak
    assert path.read_bytes() == raw
    _no_declaration_written()
    _no_temp_left()


def test_existing_secrets_file_permission_error_is_503_and_changes_nothing(client, monkeypatch):
    """读现有文件抛 PermissionError（桩在 Path.read_text 上，只对密钥文件生效——不依赖运行
    用户的权限，root 下同样成立）。write_secret 不得把它当「文件不存在」用一行新钥覆盖。"""
    before = _seed_other_key()
    target = factory.secrets_path()
    real_read_text = pathlib.Path.read_text

    def read_text(self, *a, **k):
        if self == target:
            raise PermissionError(13, "Permission denied (fixture)", str(self))
        return real_read_text(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    r = client.post(URL, json=_body(FAKE_SECRET), headers=AUTH)
    monkeypatch.setattr(pathlib.Path, "read_text", real_read_text)
    assert r.status_code == 503, r.text
    assert r.json()["detail"] == "密钥文件暂时无法读写，未保存"
    for leak in ("Permission denied", "fixture", OTHER_VALUE, FAKE_SECRET):
        assert leak not in r.text, leak
    assert target.read_bytes() == before
    _no_declaration_written()
    _no_temp_left()


# ---------------------------------------------------------------- 正常保存

def test_valid_secret_saves_200_keeps_other_key_and_file_is_0600(client):
    """（PATCH 路径的 0600 已由 test_api_tool_setup.py::test_confirm_missing_key_then_patch_
    same_saved_object 覆盖；这里补 POST 路径，并核对已有的另一把钥原样保留。）"""
    _seed_other_key()
    r = client.post(URL, json=_body(FAKE_SECRET), headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["status"] is True
    assert FAKE_SECRET not in r.text
    path = factory.secrets_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert factory.read_secret(ENV_NAME) == FAKE_SECRET
    assert factory.read_secret(OTHER_NAME) == OTHER_VALUE
    assert (factory.user_decl_dir() / "s1_err_tool.yaml").exists()
    assert FAKE_SECRET not in (factory.user_decl_dir() / "s1_err_tool.yaml").read_text()
