"""build 87 S9：build 86「审批卡预览 / 只认卡」的原生守卫（CPU-only，无 UI、无系统通知、无网络）。
真 L10n.swift + 真 JSONValue / Models / ProtocolModels / TurnReducer，加从生产源码原样切出的三段
（ApprovalArguments、ApprovalCard.previewLabel、PushManager 文件尾的审批通知纯判定）单编成一个二进制，
跑 apple-app/Tests/approval_preview_test.swift。AgentStore 调用处经真实全局 feed 的端到端用例在
test_native_approval_binding.py 的 notify-card-only。"""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apple-app/Sources"
pytestmark = pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("xcrun"),
                                reason="requires macOS Swift")


def _between(text, start, end):
    assert text.count(start) == 1, start
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


def sliced_sources() -> str:
    """生产源码原样切片：切点任一处漂移（重命名 / 挪走）即在这里失败，而不是悄悄测到旧副本。"""
    card = (SRC / "Views/ApprovalCard.swift").read_text()
    presentation = _between(card, "struct ApprovalArguments {", "/// 敏感工具审批卡片")
    label = _between(card, "    /// 预览行标签", "    /// 预览值：")
    assert "static func previewLabel(_ key: String) -> String" in label
    push = (SRC / "App/PushManager.swift").read_text()
    category_line = '    static let approvalCategoryId = "APPROVAL"\n'
    assert push.count(category_line) == 1
    marker = "// MARK: - 审批通知的纯判定"
    assert push.count(marker) == 1
    pure = push[push.index(marker):]
    assert "static func approvalCategory(cardOnly: Bool) -> String?" in pure
    assert "static func approvalConflictMessage(reason: String) -> String" in pure
    return ("import Foundation\n" + presentation
            + "enum ApprovalCard {\n" + label + "}\n"
            + "@MainActor final class PushManager {\n" + category_line + "}\n" + pure)


def build(tmp_path, sliced: str):
    harness = tmp_path / "ApprovalPreviewSlices.swift"
    harness.write_text(sliced)
    binary = tmp_path / "approval_preview"
    r = subprocess.run(
        ["xcrun", "swiftc", "-parse-as-library", "-module-cache-path", str(tmp_path / "modules"),
         str(SRC / "API/JSONValue.swift"), str(SRC / "API/ProtocolModels.swift"),
         str(SRC / "API/Models.swift"), str(SRC / "Store/TurnReducer.swift"),
         str(SRC / "App/L10n.swift"), str(harness),
         str(ROOT / "apple-app/Tests/approval_preview_test.swift"), "-o", str(binary)],
        capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    return binary


def test_approval_preview_labels_body_decoding_and_push_rules(tmp_path):
    binary = build(tmp_path, sliced_sources())
    out = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "OK approval_preview" in out.stdout, out.stdout + out.stderr


def test_production_call_sites_use_the_tested_helpers():
    """切片测的是纯函数；这里锁住生产调用处真的用它们（而不是另写一份内联判断）。"""
    card = (SRC / "Views/ApprovalCard.swift").read_text()
    # 预览行：标签走 previewLabel；只有 body 走 multiLine，其余行走 singleLine
    assert "Text(Self.previewLabel(row.key))" in card
    assert 'let isBody = row.key == "body"' in card
    assert ("Text(isBody ? ApprovalArguments.multiLine(row.value)\n"
            "                               : ApprovalArguments.singleLine(row.value))") in card
    push = (SRC / "App/PushManager.swift").read_text()
    assert push.count("categoryId = Self.approvalCategory(cardOnly: cardOnly)") == 1
    assert push.count("body: Self.approvalConflictMessage(reason: conflict.reason)") == 1
    # 判定只此一处：类别与 409 文案不在别处内联
    assert push.count("cardOnly ? nil") == 1
    assert push.count('"card_confirmation_required"') == 1
    store = (SRC / "Store/AgentStore.swift").read_text()
    assert store.count("cardOnly: item.hasCardOnlyTool())") == 1


def test_card_confirmation_reason_matches_backend_constant():
    """app 侧 PushManager 的字面量、web 侧 useChatStore 的字面量都要跟后端的 409 原因码常量同值；
    后端把常量改名 / 改值时这条会红（这条测试本身不编译 Swift，只比对字符串）。"""
    from framework.core.turn_runner import CARD_CONFIRMATION_REQUIRED

    assert CARD_CONFIRMATION_REQUIRED == "card_confirmation_required"
    push = (SRC / "App/PushManager.swift").read_text()
    assert f'== "{CARD_CONFIRMATION_REQUIRED}"' in push
    chat_store = (ROOT / "frontend/src/store/useChatStore.ts").read_text()
    assert f'"{CARD_CONFIRMATION_REQUIRED}"' in chat_store
