"""Run the production settings-page draft logic (SettingsDraft.swift value types) natively.

The value-type half of SettingsDraft.swift (from its MARK line to the end of file) is
compiled together with the mail / publish models sliced from Models.swift and a stand-in
``AgentClient`` class carrying only ``baseURL`` (drafts belong to a backend address, not to a
client object). All values are synthetic.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("xcrun"),
                                reason="requires Swift toolchain")

DRAFT_MARK = "// MARK: - 草稿值类型"


def _slice_models(models: str) -> str:
    start = models.index("// ---------- 邮件发送设置")
    body = models.index("struct MailSettingsBody: Encodable {", start)
    return models[start:models.index("\n}\n", body) + 3]


@pytest.fixture(scope="module")
def native_draft(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("settings-draft")
    source = ROOT / "apple-app/Sources"
    draft = (source / "Views/SettingsDraft.swift").read_text()
    assert DRAFT_MARK in draft, "SettingsDraft.swift lost its value-type marker"
    mapped = tmp / "Draft.swift"
    mapped.write_text("import Foundation\nfinal class AgentClient {\n    let baseURL: URL\n    init(baseURL: URL) { self.baseURL = baseURL }\n}\n"
                      + _slice_models((source / "API/Models.swift").read_text())
                      + "\n" + draft[draft.index(DRAFT_MARK):])
    binary = tmp / "draft"
    result = subprocess.run(["xcrun", "swiftc", "-parse-as-library", "-module-cache-path", str(tmp / "modules"),
        str(mapped), str(ROOT / "apple-app/Tests/settings_draft_test.swift"), "-o", str(binary)],
        capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr

    def run(mode):
        out = subprocess.run([str(binary), mode], capture_output=True, text=True, timeout=10)
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout)
    return run


def test_port_bounds(native_draft):
    assert native_draft("port") == {"0": None, "65536": None, "": None, "abc": None, "1": 1,
                                    "65535": 65535, " 465 ": 465, "-1": None, "4.5": None}


def test_dirty_uses_normalized_comparison(native_draft):
    dirty = native_draft("dirty")
    clean = {"unloaded", "untouched", "host_whitespace", "port_whitespace", "blank_contact_row",
             "whitespace_contact_row", "contact_whitespace", "password_whitespace", "publish_whitespace"}
    assert {name for name, value in dirty.items() if not value} == clean
    assert all(dirty[name] for name in ("host_changed", "contact_added", "contact_removed", "port_invalid",
                                        "password_entered", "clear_password", "publish_changed"))


def test_password_and_clear_password_request_bodies(native_draft):
    bodies = native_draft("body")
    base = {"host": "smtp.fixture.invalid", "port": 465, "username": "sender@fixture.invalid",
            "from_addr": "", "contacts": [{"name": "Alpha", "address": "alpha@fixture.invalid"}]}
    assert bodies["none"] == base
    assert bodies["password"] == {**base, "password": "synthetic-password"}
    assert bodies["clear"] == {**base, "clear_password": True}
    # clearing wins: a typed password is never sent alongside clear_password
    assert bodies["password_and_clear"] == {**base, "clear_password": True}
    assert bodies["invalid_port"] is None


EMPTY_PLAN = {"mail": None, "publish": None, "port_invalid": False, "empty": True}


def test_foreign_client_sections_never_produce_requests(native_draft):
    """M1 guard: drafts read from another backend address are dropped, never PUT to the current one."""
    cases = native_draft("ownership")
    for name in ("same_client", "same_address_new_client"):
        own = cases[name]
        assert own["mail"]["password"] == "synthetic-password", name
        assert own["publish"]["root_dir"] == "/fixture/other", name
    assert cases["same_address_stale"] == [False, False]
    for name in ("foreign_client", "no_client"):
        assert cases[name] == EMPTY_PLAN, name
    assert cases["foreign_client_stale"] == [True, True]
    assert cases["foreign_client_holds"] == [False, False]
    assert cases["no_client_stale"] == [True, True]
    mixed = cases["mixed"]
    assert mixed["mail"] is None and mixed["publish"]["base_url"] == "https://fixture.invalid/b"


def test_invalid_port_blocks_only_own_saves(native_draft):
    cases = native_draft("ownership")
    assert cases["invalid_port_own"] == {"mail": None, "publish": None, "port_invalid": True, "empty": True}
    assert cases["invalid_port_foreign"] == EMPTY_PLAN


KEPT = {"mail_loaded": True, "mail_password": "synthetic-password", "mail_contacts": 2, "mail_dirty": True,
        "publish_loaded": True, "publish_root": "/fixture/other", "publish_dirty": True, "dirty": True}


def _subset(state, expected):
    return {key: state[key] for key in expected}


def test_drop_stale_keeps_drafts_of_the_same_backend_address(native_draft):
    """m5 guard: a new client object for the same Mac (credential upgrade, re-apply) keeps the edits."""
    cases = native_draft("drop")
    for name in ("same_address_new_client", "same_client"):
        assert cases[name]["dropped"] is False, name
        assert _subset(cases[name]["state"], KEPT) == KEPT, name


def test_drop_stale_drops_drafts_of_another_address(native_draft):
    cases = native_draft("drop")
    for name in ("other_address", "no_client"):
        assert cases[name]["dropped"] is True, name
        state = cases[name]["state"]
        assert (state["mail_loaded"], state["publish_loaded"], state["dirty"]) == (False, False, False), name
        assert state["mail_password"] == "", name
    one = cases["one_stale"]
    assert one["dropped"] is True
    assert (one["state"]["mail_loaded"], one["state"]["mail_password"]) == (False, "")
    assert (one["state"]["publish_loaded"], one["state"]["publish_root"], one["state"]["publish_dirty"]) == \
        (True, "/fixture/other", True)
    mail_only = cases["no_client_mail_only"]
    assert mail_only["dropped"] is True and mail_only["state"]["mail_loaded"] is False
    assert cases["nothing_loaded"]["dropped"] is False


def test_save_reply_lands_only_on_the_same_backend_address(native_draft):
    cases = native_draft("settle")
    for name in ("saved_same_client", "saved_same_address_new_client"):
        case = cases[name]
        assert case["taken"] == [True, True], name
        state = case["state"]
        assert (state["mail_password"], state["mail_saved_note"], state["dirty"]) == ("", True, False), name
        assert state["publish_root"] == "/fixture/root" and state["publish_saved_note"] is True, name
    failed = cases["failed_same_address_new_client"]
    assert failed["taken"] == [True, True]
    assert failed["state"]["mail_error"] == failed["state"]["publish_error"] == "synthetic failure"
    assert _subset(failed["state"], KEPT) == KEPT
    for name in ("saved_other_address", "saved_no_client", "failed_other_address"):
        case = cases[name]
        assert case["taken"] == [False, False], name
        state = case["state"]
        assert _subset(state, KEPT) == KEPT, name
        assert (state["mail_saved_note"], state["mail_error"], state["publish_saved_note"], state["publish_error"]) == \
            (False, None, False, None), name
