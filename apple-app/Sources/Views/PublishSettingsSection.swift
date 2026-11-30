import SwiftUI

/// 设置页「页面发布」（publish_page 工具），双平台共用：紧跟「邮件发送」一节。
/// publish_page 把 ~/AgentPages 里的一个 HTML 页面复制进这里设置的发布文件夹（用户自己的
/// web 服务器对外提供的目录）下一个长随机目录，返回「公开网址前缀/随机目录/文件名」的链接。
///
/// 后端是权威（照 MailSettingsSection）：出现时 GET。编辑态在 SettingsView 持有的
/// `SettingsDraft.publish` 里；本节不带保存按钮，由设置页的页级「保存」整体 PUT（2026-11-18
/// 用户决定），失败就地显示后端的校验原因。两个字段都清空 = 关闭页面发布。
struct PublishSettingsSection: View {
    @EnvironmentObject var store: AgentStore
    @ObservedObject var draft: SettingsDraft
    @State private var loading = false
    @State private var errorText: String?

    private var loaded: Bool { draft.publish.loaded != nil }

    var body: some View {
        Section {
            if loading && !loaded {
                Text(L("正在读取页面发布设置…")).font(.caption).foregroundStyle(.secondary)
            }
            if loaded {
                Text(draft.publish.configured ? L("已配置，可以发布页面。") : L("尚未配置：需要发布文件夹和公开网址。"))
                    .font(.callout).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                TextField(L("发布文件夹（由网站对外提供的文件夹）"), text: $draft.publish.edit.rootDir)
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    #endif
                TextField(L("公开网址前缀"), text: $draft.publish.edit.baseUrl, prompt: Text(verbatim: "https://…"))
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    .keyboardType(.URL)
                    #endif
                if let saveError = draft.publish.saveError {
                    Text(saveError).font(.caption).foregroundStyle(Theme.danger)
                        .fixedSize(horizontal: false, vertical: true)
                } else if draft.publish.savedNote && !draft.publish.isDirty {
                    Text(L("已保存")).font(.caption).foregroundStyle(.secondary)
                }
            }
            if let errorText {
                HStack(alignment: .firstTextBaseline) {
                    Text(errorText).font(.caption).foregroundStyle(Theme.danger)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: Theme.s2)
                    if !loaded {
                        Button(L("重试")) { Task { await load() } }.font(.caption)
                    }
                }
            }
        } header: {
            Text(L("页面发布"))
        } footer: {
            Text(L("发布的页面任何拿到链接的人都能打开。"))
                .font(.caption).foregroundStyle(.secondary)
        }
        // 保存飞行中不收编辑：回包会整体覆盖编辑值
        .disabled(draft.saving)
        .task(id: store.client.map { ObjectIdentifier($0) }) { await load() }
    }

    private func load() async {
        guard let client = store.client else {
            draft.publish = PublishDraft(); errorText = L("尚未连接后端。"); return
        }
        // 同一后端上还有未保存的编辑：保留草稿，不拿后端值覆盖（同 MailSettingsSection）
        if draft.publish.holdsEdits(for: client) { errorText = nil; return }
        loading = true
        defer { loading = false }
        do {
            let res = try await client.publishSettings()
            guard store.client === client else { return }
            if draft.publish.holdsEdits(for: client) { errorText = nil; return }
            draft.publish.adopt(res, client: client)
            draft.publish.saveError = nil
            draft.publish.savedNote = false
            errorText = nil
        } catch {
            guard store.client === client else { return }
            if draft.publish.holdsEdits(for: client) { return }
            draft.publish = PublishDraft()
            if case AgentError.http(404, _) = error {
                errorText = L("当前后端不支持页面发布设置（需要更新执行层）。")
            } else {
                errorText = L("页面发布设置加载失败：") + ApprovalPolicySection.serverMessage(error)
            }
        }
    }
}
