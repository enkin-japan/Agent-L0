"""publish_page（把 ~/AgentPages 的 HTML 发布成公开链接）金测试：源文件边界、发布目录只新建、
随机目录名 / 权限 / 文件名回落、撞名重抽与失败清理、未配置、审批分档（不钉死）、设置路由、审批卡预览。

隔离：数据根（AGENT_DATA_DIR → page_publish.json）、HOME（~/AgentPages）与发布 root 都是本测试的
临时目录；不联网。
"""
import os
import re
import stat

import pytest
from fastapi.testclient import TestClient

from framework.core import approval_policy
from framework.core.approval_policy import ApprovalPolicy
from framework.mcp.registry import MCPRegistry
from framework.mcp.tools import publish_page as pp
from framework.mcp.tools.publish_page import PublishPageTool
from framework.publish import settings as publish_settings

BASE_URL = "https://pages.example.com"
KEY = "routes-key-for-tests"
AUTH = {"Authorization": f"Bearer {KEY}"}
URL = "/api/v1/publish/settings"
PAGE = "<!doctype html><title>紅葉</title><h1>京都</h1>".encode("utf-8")


@pytest.fixture()
def env(monkeypatch, tmp_path):
    data, home, root = tmp_path / "data", tmp_path / "home", tmp_path / "www"
    data.mkdir()
    (home / "AgentPages").mkdir(parents=True)
    root.mkdir()
    monkeypatch.setenv("AGENT_DATA_DIR", str(data))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(publish_settings, "_root_override", None)
    return {"data": data, "home": home, "pages": home / "AgentPages", "root": root,
            "tmp": tmp_path}


@pytest.fixture()
def configured(env):
    publish_settings.update({"root_dir": str(env["root"]), "base_url": BASE_URL + "/"})
    assert publish_settings.is_configured()
    page = env["pages"] / "plan.html"
    page.write_bytes(PAGE)
    return {**env, "page": page}


def _snapshot(root):
    """root 下全部条目 → {相对路径: 字节或 'dir'}（用于「别的东西没被动」的断言）。"""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for d in dirnames:
            out[os.path.relpath(os.path.join(dirpath, d), root)] = "dir"
        for f in filenames:
            p = os.path.join(dirpath, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def _new_dirs(root, before):
    return sorted(set(os.listdir(root)) - set(before))


# ── 1. 源文件边界 ──────────────────────────────────────────────────────────────

def test_source_inside_agentpages_accepted_including_relative(configured):
    tool = PublishPageTool()
    for path in (str(configured["page"]), "~/AgentPages/plan.html", "plan.html"):
        assert tool.validate_arguments({"path": path}) is None, path


def test_source_refusals_create_nothing(configured):
    pages, tmp, root = configured["pages"], configured["tmp"], configured["root"]
    outside = tmp / "outside.html"
    outside.write_bytes(PAGE)
    (pages / "link.html").symlink_to(outside)
    (pages / "folder.html").mkdir()
    (pages / "notes.txt").write_text("x")
    (pages / "empty.html").write_bytes(b"")
    with open(pages / "big.html", "wb") as f:
        f.truncate(2 * 1024 * 1024 + 1)
    cases = {
        str(outside): "inside ~/AgentPages",
        "~/AgentPages/../../outside.html": "inside ~/AgentPages",
        str(pages / "link.html"): "inside ~/AgentPages",
        str(pages / "folder.html"): "not a regular file",
        str(pages / "missing.html"): "not found",
        str(pages / "notes.txt"): ".html / .htm",
        str(pages / "empty.html"): "empty",
        str(pages / "big.html"): "larger than 2 MB",
        str(pages): "inside ~/AgentPages",
        "": "'path' must be",
    }
    tool = PublishPageTool()
    for path, needle in cases.items():
        err = tool.validate_arguments({"path": path})
        assert err and err.startswith("System Error") and needle in err, (path, err)
        assert tool.execute(path=path).startswith("System Error")
    assert os.listdir(root) == []


def test_exactly_two_megabytes_and_uppercase_extension_accepted(configured):
    f = configured["pages"] / "OK.HTM"
    with open(f, "wb") as fh:
        fh.truncate(2 * 1024 * 1024)
    assert PublishPageTool().validate_arguments({"path": str(f)}) is None


@pytest.mark.parametrize("rel", ["secrets/page.html", ".ssh/page.html", ".env.html"])
def test_secret_looking_source_refused_by_the_real_detector(configured, rel):
    """真 shell_exec._secret_path_hit（不替身）：密钥目录段 / .env.* 名都拒，什么都不建。"""
    f = configured["pages"] / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(PAGE)
    tool = PublishPageTool()
    err = tool.validate_arguments({"path": str(f)})
    assert err and "credential" in err, err
    assert tool.execute(path=str(f)).startswith("System Error")
    assert os.listdir(configured["root"]) == []


# ── 2. 正常发布 ────────────────────────────────────────────────────────────────

def test_happy_path_modes_url_and_untouched_neighbours(configured):
    root = configured["root"]
    (root / "existing.txt").write_bytes(b"keep me")
    (root / "site").mkdir()
    (root / "site" / "index.html").write_bytes(b"<p>old</p>")
    before_snap = _snapshot(root)
    before = os.listdir(root)
    old_umask = os.umask(0o077)
    try:
        out = PublishPageTool().execute(path="plan.html")
    finally:
        os.umask(old_umask)
    assert not out.startswith("System Error"), out
    new = _new_dirs(root, before)
    assert len(new) == 1
    token = new[0]
    assert len(token) >= 32 and re.fullmatch(r"[A-Za-z0-9_-]+", token)
    token_dir = root / token
    assert os.listdir(token_dir) == ["plan.html"]
    assert (token_dir / "plan.html").read_bytes() == PAGE
    assert stat.S_IMODE(token_dir.stat().st_mode) == 0o755
    assert stat.S_IMODE((token_dir / "plan.html").stat().st_mode) == 0o644
    first_line = out.splitlines()[0]
    assert first_line == f"{BASE_URL}/{token}/plan.html"
    assert "Anyone who has this link" in out
    after = _snapshot(root)
    for k, v in before_snap.items():
        assert after[k] == v
    # 再发一次：另一个目录
    out2 = PublishPageTool().execute(path="plan.html")
    new2 = _new_dirs(root, before + [token])
    assert len(new2) == 1 and new2[0] != token and new2[0] in out2


# ── 3. 文件名回落 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["紅葉プラン.html", "-dash.html", "with space.html",
                                  "a" * 81 + ".html", ".hidden.html"])
def test_odd_names_fall_back_to_index_html(configured, name):
    (configured["pages"] / name).write_bytes(PAGE)
    root = configured["root"]
    out = PublishPageTool().execute(path=str(configured["pages"] / name))
    assert not out.startswith("System Error"), out
    (token,) = os.listdir(root)
    assert os.listdir(root / token) == ["index.html"]
    assert out.splitlines()[0] == f"{BASE_URL}/{token}/index.html"


def test_safe_name_kept():
    assert pp._published_name("/x/Plan_v2.1.HTM") == "Plan_v2.1.HTM"
    assert pp._published_name("/x/a.html") == "a.html"


# ── 4. 撞名重抽与失败清理 ───────────────────────────────────────────────────────

def test_collision_draws_a_new_token(configured, monkeypatch):
    root = configured["root"]
    real_mkdir, tokens, calls = os.mkdir, iter(["A" * 32, "B" * 32]), []
    monkeypatch.setattr(pp.secrets, "token_urlsafe", lambda n: next(tokens))

    def mkdir(path, mode=0o777):
        calls.append(path)
        if len(calls) == 1:
            raise FileExistsError(path)
        return real_mkdir(path, mode)

    monkeypatch.setattr(pp.os, "mkdir", mkdir)
    out = PublishPageTool().execute(path="plan.html")
    assert [os.path.basename(c) for c in calls] == ["A" * 32, "B" * 32]
    assert os.listdir(root) == ["B" * 32] and f"/{'B' * 32}/plan.html" in out


def test_collisions_exhausted_creates_nothing(configured, monkeypatch):
    def mkdir(path, mode=0o777):
        raise FileExistsError(path)

    monkeypatch.setattr(pp.os, "mkdir", mkdir)
    out = PublishPageTool().execute(path="plan.html")
    assert out.startswith("System Error") and os.listdir(configured["root"]) == []


def test_write_failure_removes_only_what_this_call_created(configured, monkeypatch):
    root = configured["root"]
    (root / "keep.txt").write_bytes(b"keep")
    (root / "other").mkdir()
    before = _snapshot(root)
    real_fdopen, seen = os.fdopen, []

    def failing_fdopen(fd, *a, **kw):
        seen.append(fd)                       # 真 fdopen 失败时不接管描述符
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(pp.os, "fdopen", failing_fdopen)
    out = PublishPageTool().execute(path="plan.html")
    monkeypatch.setattr(pp.os, "fdopen", real_fdopen)
    assert out.startswith("System Error") and "OSError" in out
    assert _snapshot(root) == before
    with pytest.raises(OSError):              # 目标描述符已被关掉，没有泄漏
        os.fstat(seen[0])


def test_failure_before_file_creation_removes_token_dir(configured, monkeypatch):
    root = configured["root"]

    real_open = os.open

    def failing_open(path, flags, *a, **kw):
        if flags & os.O_CREAT:                # 只让「建目标文件」失败；读源照常
            raise PermissionError(13, "denied")
        return real_open(path, flags, *a, **kw)

    monkeypatch.setattr(pp.os, "open", failing_open)
    out = PublishPageTool().execute(path="plan.html")
    assert out.startswith("System Error") and "PermissionError" in out
    assert os.listdir(root) == []


# ── 5. root 不存在 / 不是目录 ──────────────────────────────────────────────────

def test_missing_root_is_refused_and_not_created(env):
    page = env["pages"] / "p.html"
    page.write_bytes(PAGE)
    missing = env["tmp"] / "nowhere" / "www"
    publish_settings.update({"root_dir": str(missing), "base_url": BASE_URL})
    tool = PublishPageTool()
    assert tool.is_available() is True              # 只看设置，不碰文件系统
    out = tool.execute(path="p.html")
    assert out.startswith("System Error") and "publish folder" in out
    assert not missing.exists() and not missing.parent.exists()


def test_root_that_is_a_file_is_refused(env):
    (env["pages"] / "p.html").write_bytes(PAGE)
    f = env["tmp"] / "www-file"
    f.write_bytes(b"not a dir")
    publish_settings.update({"root_dir": str(f), "base_url": BASE_URL})
    out = PublishPageTool().execute(path="p.html")
    assert out.startswith("System Error") and f.read_bytes() == b"not a dir"


def test_is_available_does_not_touch_root(env, monkeypatch):
    publish_settings.update({"root_dir": str(env["tmp"] / "www"), "base_url": BASE_URL})
    root = str(env["tmp"] / "www")
    for name in ("stat", "lstat", "listdir", "scandir"):
        real = getattr(os, name)

        def guard(p, *a, _real=real, **kw):
            assert not str(p).startswith(root), f"is_available touched the publish root ({p})"
            return _real(p, *a, **kw)

        monkeypatch.setattr(os, name, guard)
    assert PublishPageTool().is_available() is True


# ── 6. 未配置 ──────────────────────────────────────────────────────────────────

def test_unconfigured_refuses(env):
    (env["pages"] / "p.html").write_bytes(PAGE)
    tool = PublishPageTool()
    assert tool.is_available() is False
    err = tool.validate_arguments({"path": "p.html"})
    assert err and "not set up" in err
    assert tool.execute(path="p.html").startswith("System Error")
    assert os.listdir(env["root"]) == []


# ── 7. 审批分档：写档工具、不钉死 ─────────────────────────────────────────────

@pytest.mark.parametrize("policy, expected", [
    (approval_policy.DEFAULT, True),
    (ApprovalPolicy(write="ask"), True),
    (ApprovalPolicy(write="auto"), False),
    (ApprovalPolicy(read="ask", write="auto"), False),
])
def test_follows_the_write_policy_and_is_not_pinned(tmp_path, policy, expected):
    registry = MCPRegistry(tmp_path / "no-tools")
    registry.register(PublishPageTool())
    assert PublishPageTool.approval_pinned is False and PublishPageTool.effect == "write"
    assert registry.approval_required("publish_page", {"path": "p.html"}, policy) is expected


# ── 8. 设置路由 ────────────────────────────────────────────────────────────────

@pytest.fixture()
def client(monkeypatch, env):
    import app as entry
    from framework.api.devices import DeviceStore
    for name, value in (("api_key", KEY), ("auth_devices", None),
                        ("device_store", DeviceStore(env["data"] / "auth" / "devices.json")),
                        ("compute_ready", True), ("compute_installed", True),
                        ("compute_state", "ready")):
        monkeypatch.setattr(entry.app.state, name, value, raising=False)
    return TestClient(entry.app, raise_server_exceptions=False)


def test_routes_get_put_normalise_and_mode(client, env):
    r = client.get(URL, headers=AUTH)
    assert r.status_code == 200 and r.json() == {"root_dir": "", "base_url": "",
                                                 "configured": False}
    r = client.put(URL, json={"root_dir": "~/www-root", "base_url": BASE_URL + "/p///"},
                   headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json() == {"root_dir": str(env["home"] / "www-root"),
                        "base_url": BASE_URL + "/p", "configured": True}
    path = env["data"] / publish_settings.FILENAME
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not (env["home"] / "www-root").exists()     # 保存不建目录
    r = client.put(URL, json={"root_dir": "", "base_url": ""}, headers=AUTH)
    assert r.status_code == 200 and r.json()["configured"] is False


_INVALID = [
    {"root_dir": "relative/dir"},
    {"root_dir": "/"},
    {"root_dir": "~"},
    {"root_dir": "~/"},
    {"root_dir": "/tmp/a\nb"},
    {"root_dir": ""},                                  # 只填一个
    {"base_url": ""},
    {"base_url": "http://pages.example.com"},
    {"base_url": "HTTPS://pages.example.com"},
    {"base_url": "ftp://pages.example.com"},
    {"base_url": "https://localhost"},
    {"base_url": "https://user@pages.example.com"},
    {"base_url": "https://user:pw@pages.example.com"},
    {"base_url": "https://pages.example.com:8443"},
    {"base_url": "https://pages.example.com/?q=1"},
    {"base_url": "https://pages.example.com/#frag"},
    {"base_url": "https://pages.example.com/a b"},
    {"base_url": "https://pages.example.com/a\tb"},
    {"base_url": "https://pag_es.example.com"},
    {"base_url": "pages.example.com"},
    {"base_url": "https://"},
    {"unknown": 1},
    {"root_dir": 5},
]


@pytest.mark.parametrize("patch", _INVALID)
def test_put_rejects_invalid_and_leaves_file_unchanged(client, env, patch):
    good = {"root_dir": str(env["root"]), "base_url": BASE_URL}
    assert client.put(URL, json=good, headers=AUTH).status_code == 200
    path = env["data"] / publish_settings.FILENAME
    before = path.read_bytes()
    r = client.put(URL, json={**good, **patch}, headers=AUTH)
    assert r.status_code == 422, (patch, r.status_code, r.text)
    assert path.read_bytes() == before


def test_put_requires_auth_and_accepts_paired_devices(client, env):
    import app as entry
    body = {"root_dir": str(env["root"]), "base_url": BASE_URL}
    assert client.get(URL).status_code == 401
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert client.put(URL, json=body, headers=headers).status_code == 401
    assert client.get(URL, headers=AUTH).json()["configured"] is False
    store = entry.app.state.device_store
    token, record, _ = store.issue(name="iPhone", via="qr")
    device = {"Authorization": f"Bearer {token}"}
    assert client.put(URL, json=body, headers=device).status_code == 200
    store.revoke(record["id"])
    assert client.put(URL, json=body, headers=device).status_code == 401


def test_routes_mount_same_auth_as_mail_and_work_before_compute(client, monkeypatch):
    import app as entry
    from framework.api import routes
    from framework.api.auth import require_owner, require_owner_or_paired
    deps = {}
    for r in entry.app.routes:
        if getattr(r, "path", "") == URL:
            for m in r.methods:
                deps[m] = {d.call for d in r.dependant.dependencies}
    assert set(deps) == {"GET", "PUT"}
    assert require_owner_or_paired in deps["PUT"] and require_owner not in deps["PUT"]
    assert require_owner_or_paired not in deps["GET"]
    assert entry.verify_api_key in deps["GET"] and entry.verify_api_key in deps["PUT"]
    for op in (("GET", URL), ("PUT", URL)):
        assert op in routes._LOCAL_READ_ROUTES and op not in routes._EXECUTION_ROUTES
    for name, value in (("compute_ready", False), ("compute_installed", False),
                        ("compute_state", "retrying")):
        monkeypatch.setattr(entry.app.state, name, value, raising=False)
    assert client.get(URL, headers=AUTH).status_code == 200


def test_settings_reread_after_file_change_and_corrupt_is_unconfigured(env):
    publish_settings.update({"root_dir": str(env["root"]), "base_url": BASE_URL})
    assert publish_settings.is_configured()
    path = env["data"] / publish_settings.FILENAME
    path.write_text("{broken")
    assert not publish_settings.is_configured()


# ── 9. 审批卡预览 ─────────────────────────────────────────────────────────────

def test_preview_rows(configured):
    with open(configured["pages"] / "big.html", "wb") as f:
        f.write(b"x" * 3072)
    rows = PublishPageTool().approval_preview({"path": "big.html"})
    assert rows == [{"key": "file", "value": "big.html (3.0 KB)"},
                    {"key": "site", "value": "pages.example.com"}]


def test_preview_in_pending_payload(configured, make_session):
    import asyncio
    from framework.core.orchestrator import Orchestrator
    from .fake_engine import FakeEngine, FakeRegistry, FakeTool, call
    from .test_orchestrator_lifecycles import GEN, begin_turn
    real = PublishPageTool()
    tool = FakeTool("publish_page", approval=True, read_only=False, concurrency_safe=False,
                    validate=real.validate_arguments, parameters=real.parameters)
    tool.approval_preview = real.approval_preview
    approval_policy.replace(approval_policy.DEFAULT)
    registry = FakeRegistry([tool])
    orch = Orchestrator(FakeEngine([{"tool_calls": [call("publish_page", path="plan.html")]},
                                    {"text": "done"}]),
                        registry, {"react_max_steps": 4, "max_total_iterations": 12})
    session = make_session()
    session.add_user_message("go")
    begin_turn(session)
    result = asyncio.run(orch.run_turn(session, journal=session.journal, **GEN))
    assert result["status"] == "pending_approval"
    assert result["pending_tools"] == [{
        "name": "publish_page", "arguments": {"path": "plan.html"},
        "preview": [{"key": "file", "value": f"plan.html ({len(PAGE)} B)"},
                    {"key": "site", "value": "pages.example.com"}]}]
    assert registry.executed == []


# ── 第二轮评审补的护栏 oracle ──────────────────────────────────────────────────

def test_execute_refuses_unknown_arguments_and_creates_nothing(configured):
    out = PublishPageTool().execute(path="plan.html", overwrite=True)
    assert out.startswith("System Error") and "unknown argument" in out
    assert os.listdir(configured["root"]) == []


def test_read_source_refuses_a_symlinked_last_component(configured, tmp_path):
    outside = tmp_path / "outside.html"
    outside.write_bytes(b"<p>not this</p>")
    link = configured["pages"] / "swapped.html"
    link.symlink_to(outside)
    data, err = pp.read_source(str(link))
    assert data is None and "cannot be opened" in err


def test_source_swapped_for_symlink_after_the_check_publishes_nothing(configured, tmp_path,
                                                                      monkeypatch):
    """检查通过之后、读之前，源文件最后一段被换成指向外面的软链：O_NOFOLLOW 打不开，什么都不发布。"""
    outside = tmp_path / "outside.html"
    outside.write_bytes(b"<p>secret elsewhere</p>")
    page = configured["page"]
    real_check = pp.check_call

    def check_then_swap(arguments):
        plan, err = real_check(arguments)
        page.unlink()
        page.symlink_to(outside)
        return plan, err

    monkeypatch.setattr(pp, "check_call", check_then_swap)
    out = PublishPageTool().execute(path="plan.html")
    assert out.startswith("System Error") and "cannot be opened" in out
    assert os.listdir(configured["root"]) == []


def test_read_source_refuses_non_regular_and_oversize(configured):
    assert pp.read_source(str(configured["pages"]))[0] is None          # 目录
    big = configured["pages"] / "big.html"
    with open(big, "wb") as f:
        f.truncate(2 * 1024 * 1024 + 1)
    assert "larger than 2 MB" in pp.read_source(str(big))[1]
    assert pp.read_source(str(configured["page"])) == (PAGE, None)


# ── 10. unpublish_page：只删 publish_page 建的那一对 ─────────────────────────────

from framework.mcp.tools.publish_page import UnpublishPageTool  # noqa: E402

GONE = "already not published"


def _tree(root):
    """root 下全部条目（lstat，不跟软链）→ {相对路径: (类型, 大小, 权限位, 软链目标)}。"""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            link = os.readlink(p) if stat.S_ISLNK(st.st_mode) else None
            out[os.path.relpath(p, root)] = (stat.S_IFMT(st.st_mode), st.st_size,
                                             stat.S_IMODE(st.st_mode), link)
    return out


@pytest.fixture()
def published(configured):
    """两页已发布 + root 里一个无关文件。"""
    root = configured["root"]
    (root / "unrelated.txt").write_bytes(b"keep me")
    (configured["pages"] / "other.html").write_bytes(PAGE)
    link1 = PublishPageTool().execute(path="plan.html").splitlines()[0]
    link2 = PublishPageTool().execute(path="other.html").splitlines()[0]
    tok1, tok2 = link1.split("/")[-2], link2.split("/")[-2]
    return {**configured, "link1": link1, "link2": link2, "tok1": tok1, "tok2": tok2}


def test_unpublish_removes_exactly_one_file_and_one_dir(published):
    root = published["root"]
    before = _tree(root)
    tool = UnpublishPageTool()
    assert tool.validate_arguments({"url": published["link1"]}) is None
    out = tool.execute(url=published["link1"])
    assert out.startswith("Unpublished") and published["link1"] in out, out
    after = _tree(root)
    removed = set(before) - set(after)
    assert removed == {published["tok1"], os.path.join(published["tok1"], "plan.html")}
    assert set(after) <= set(before) and all(after[k] == before[k] for k in after)
    assert (root / published["tok2"] / "other.html").read_bytes() == PAGE
    assert (root / "unrelated.txt").read_bytes() == b"keep me"


@pytest.mark.parametrize("variant", ["trailing", "bare"])
def test_unpublish_accepts_trailing_whitespace_and_bare_form(published, variant):
    tok = published["tok1"]
    url = published["link1"] + " \n" if variant == "trailing" else f"{tok}/plan.html"
    assert UnpublishPageTool().validate_arguments({"url": url}) is None
    assert UnpublishPageTool().execute(url=url).startswith("Unpublished")
    assert not (published["root"] / tok).exists()


def _bad_urls(p):
    tok, link = p["tok1"], p["link1"]
    return {
        f"https://other.example.com/{tok}/plan.html": "not on the configured publish site",
        f"http://pages.example.com/{tok}/plan.html": "not on the configured publish site",
        f"https://pages.example.com.evil.example/{tok}/plan.html": "not on the configured",
        f"//pages.example.com/{tok}/plan.html": "not on the configured",
        f"{BASE_URL}/{tok[:-1]}/plan.html": "page folder part",
        f"{BASE_URL}/{tok}X/plan.html": "page folder part",
        f"{BASE_URL}/{tok}/../plan.html": "no %, .. or",
        f"{BASE_URL}/{tok}/%2e%2e": "no %, .. or",
        f"{BASE_URL}/{tok}\\plan.html": "no %, .. or",
        f"{BASE_URL}/{tok}/sub/plan.html": "exactly as publish_page returned",
        f"{BASE_URL}/{tok}/plan.html/": "exactly as publish_page returned",
        f"{BASE_URL}/{tok}/plan.html?x=1": "file name part",
        f"{BASE_URL}/{tok}/plan.txt": "file name part",
        f"{BASE_URL}/{tok}": "exactly as publish_page returned",
        f"{BASE_URL}/{tok}/plan .html": "spaces or control",
        f"{BASE_URL}/{tok}/../{p['tok2']}/other.html": "no %, .. or",
        f"/{tok}/plan.html": "not on the configured",
        link.upper(): "not on the configured",
        "": "must be a link",
    }


def test_unpublish_parse_refusals_touch_nothing(published):
    root = published["root"]
    before = _tree(root)
    tool = UnpublishPageTool()
    for url, needle in _bad_urls(published).items():
        err = tool.validate_arguments({"url": url})
        assert err and err.startswith("System Error") and needle in err, (url, err)
        assert "nothing was removed" in err
        assert tool.execute(url=url).startswith("System Error"), url
    assert tool.execute(url=None).startswith("System Error")
    assert tool.execute(url=5).startswith("System Error")
    assert _tree(root) == before


def test_unpublish_refuses_symlinked_token_dir(published, tmp_path):
    root = published["root"]
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "plan.html").write_bytes(PAGE)
    tok = "L" * 32
    os.symlink(elsewhere, root / tok)
    before, outside = _tree(root), _tree(elsewhere)
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{tok}/plan.html")
    assert out.startswith("System Error") and "nothing was removed" in out
    assert _tree(root) == before and _tree(elsewhere) == outside


def test_unpublish_refuses_symlinked_token_dir_whose_target_has_the_same_name(published, tmp_path):
    """The spelling check alone does not stop this one: the link's target is a folder with the
    very same name, so its true path ends in the token too. Only O_NOFOLLOW refuses it."""
    root = published["root"]
    tok = "N" * 32
    target = tmp_path / "elsewhere" / tok
    target.mkdir(parents=True)
    (target / "plan.html").write_bytes(PAGE)
    os.symlink(target, root / tok)
    before, outside = _tree(root), _tree(tmp_path / "elsewhere")
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{tok}/plan.html")
    assert out.startswith("System Error") and "nothing was removed" in out
    assert _tree(root) == before and _tree(tmp_path / "elsewhere") == outside
    assert (target / "plan.html").read_bytes() == PAGE


def test_unpublish_refuses_symlinked_file(published, tmp_path):
    root = published["root"]
    outside_file = tmp_path / "victim.html"
    outside_file.write_bytes(b"<p>not mine</p>")
    tok = "S" * 32
    (root / tok).mkdir()
    os.symlink(outside_file, root / tok / "plan.html")
    before = _tree(root)
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{tok}/plan.html")
    assert out.startswith("System Error") and "regular file" in out
    assert _tree(root) == before and outside_file.read_bytes() == b"<p>not mine</p>"


@pytest.mark.parametrize("extra", [".DS_Store", "second.html"])
def test_unpublish_refuses_folder_with_extra_entries(published, extra):
    root, tok = published["root"], published["tok1"]
    (root / tok / extra).write_bytes(b"x")
    before = _tree(root)
    out = UnpublishPageTool().execute(url=published["link1"])
    assert out.startswith("System Error") and "by hand" in out and tok in out
    assert _tree(root) == before


def test_unpublish_refuses_non_directory_token_and_non_file_page(published):
    root = published["root"]
    tok_file = "F" * 32
    (root / tok_file).write_bytes(b"not a folder")
    tok_dir = "D" * 32
    (root / tok_dir / "plan.html").mkdir(parents=True)
    before = _tree(root)
    for tok in (tok_file, tok_dir):
        out = UnpublishPageTool().execute(url=f"{BASE_URL}/{tok}/plan.html")
        assert out.startswith("System Error") and "nothing was removed" in out, out
    assert _tree(root) == before


def test_unpublish_is_idempotent(published):
    tool = UnpublishPageTool()
    assert tool.execute(url=published["link1"]).startswith("Unpublished")
    before = _tree(published["root"])
    again = tool.execute(url=published["link1"])
    assert GONE in again and not again.startswith("System Error")
    never = tool.execute(url=f"{BASE_URL}/{'N' * 32}/plan.html")
    assert GONE in never and not never.startswith("System Error")
    assert _tree(published["root"]) == before


def test_unpublish_reports_leftover_empty_folder(published, monkeypatch):
    root, tok = published["root"], published["tok1"]
    real_rmdir = os.rmdir

    def failing_rmdir(path, *a, **kw):
        raise PermissionError(13, "denied")

    monkeypatch.setattr(pp.os, "rmdir", failing_rmdir)
    out = UnpublishPageTool().execute(url=published["link1"])
    assert not out.startswith("System Error") and "offline" in out and "empty folder" in out
    assert (root / tok).is_dir() and os.listdir(root / tok) == []
    monkeypatch.setattr(pp.os, "rmdir", real_rmdir)
    # 下一次调用：页面已不在，顺手收掉空目录
    assert GONE in UnpublishPageTool().execute(url=published["link1"])
    assert not (root / tok).exists()


def test_unpublish_unconfigured_refuses(env):
    tool = UnpublishPageTool()
    assert tool.is_available() is False
    err = tool.validate_arguments({"url": f"{BASE_URL}/{'A' * 32}/plan.html"})
    assert err and "not set up" in err
    assert tool.execute(url=f"{BASE_URL}/{'A' * 32}/plan.html").startswith("System Error")


def test_unpublish_missing_root_is_refused(env):
    missing = env["tmp"] / "nowhere"
    publish_settings.update({"root_dir": str(missing), "base_url": BASE_URL})
    assert UnpublishPageTool().is_available() is True
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{'A' * 32}/plan.html")
    assert out.startswith("System Error") and "publish folder" in out and not missing.exists()


def test_unpublish_unknown_arguments_refused(published):
    before = _tree(published["root"])
    out = UnpublishPageTool().execute(url=published["link1"], force=True)
    assert out.startswith("System Error") and "unknown argument" in out
    assert _tree(published["root"]) == before


def test_unpublish_preview_rows(published):
    rows = UnpublishPageTool().approval_preview({"url": published["link1"]})
    assert rows == [{"key": "file", "value": "plan.html"},
                    {"key": "site", "value": "pages.example.com"}]
    bad = UnpublishPageTool().approval_preview({"url": "https://other.example.com/x/y.html"})
    assert bad[0]["key"] == "file" and "invalid" in bad[0]["value"]
    assert bad[1] == {"key": "site", "value": "pages.example.com"}


def test_unpublish_class_flags():
    t = UnpublishPageTool
    assert (t.requires_approval, t.approval_pinned, t.approval_card_only) == (True, False, False)
    assert (t.is_read_only, t.is_concurrency_safe, t.timeout_seconds, t.effect) == \
        (False, False, 30, "write")
    assert t.parameters["required"] == ["url"] and list(t.parameters["properties"]) == ["url"]


@pytest.mark.parametrize("policy, expected", [
    (approval_policy.DEFAULT, True),
    (ApprovalPolicy(write="ask"), True),
    (ApprovalPolicy(write="auto"), False),
    (ApprovalPolicy(read="ask", write="auto"), False),
])
def test_unpublish_follows_the_write_policy_and_is_not_pinned(tmp_path, policy, expected):
    registry = MCPRegistry(tmp_path / "no-tools")
    registry.register(UnpublishPageTool())
    url = f"{BASE_URL}/{'A' * 32}/plan.html"
    assert registry.approval_required("unpublish_page", {"url": url}, policy) is expected


def test_unpublish_is_not_a_delivery_tool():
    """撤下是删除，不是把模型写的内容交付出去（与 trash_file / move_file 同侧）。"""
    from framework.core.retrieval_evidence import DELIVERY_TOOLS
    assert "unpublish_page" not in DELIVERY_TOOLS and "publish_page" in DELIVERY_TOOLS


def _case_insensitive(path):
    return os.path.exists(str(path).swapcase()) if str(path).swapcase() != str(path) else False


def test_unpublish_name_differing_only_in_case_is_refused(published):
    root, tok = published["root"], published["tok1"]
    before = _tree(root)
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{tok}/PLAN.html")
    assert out.startswith("System Error") and "by hand" in out and GONE not in out
    assert _tree(root) == before


def test_unpublish_token_differing_only_in_case_removes_nothing(published):
    root, tok = published["root"], published["tok1"]
    variant = tok.swapcase()
    if variant == tok or not _case_insensitive(root / tok):
        pytest.skip("needs a case-insensitive volume and a token with letters")
    before = _tree(root)
    out = UnpublishPageTool().execute(url=f"{BASE_URL}/{variant}/plan.html")
    assert out.startswith("System Error") and "letter case" in out
    assert _tree(root) == before


def test_unpublish_works_through_directory_descriptors(published, monkeypatch):
    """lstat / 路径式 unlink 不再出现：删除只经目录描述符（换成软链的窗口不存在）。"""
    tok, seen = published["tok1"], []
    real_lstat, real_unlink = os.lstat, os.unlink

    def spy(real):
        def wrapped(path, *a, **kw):
            if tok in str(path):               # 随机目录及其下的文件
                seen.append(path)
            return real(path, *a, **kw)
        return wrapped

    monkeypatch.setattr(pp.os, "lstat", spy(real_lstat))
    monkeypatch.setattr(pp.os, "unlink", spy(real_unlink))
    out = UnpublishPageTool().execute(url=published["link1"])
    monkeypatch.setattr(pp.os, "lstat", real_lstat)
    monkeypatch.setattr(pp.os, "unlink", real_unlink)
    assert out.startswith("Unpublished") and seen == [], (out, seen)
    assert not (published["root"] / published["tok1"]).exists()


def test_unpublish_without_f_getpath_refuses_and_removes_nothing(published, monkeypatch):
    """非 macOS 没有 fcntl.F_GETPATH：核不了磁盘上的真名就不删（fail closed）。"""
    monkeypatch.delattr(pp.fcntl, "F_GETPATH")
    before = _tree(published["root"])
    out = UnpublishPageTool().execute(url=published["link1"])
    assert out.startswith("System Error") and "by hand" in out
    assert _tree(published["root"]) == before
