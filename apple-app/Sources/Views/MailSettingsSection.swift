import SwiftUI

/// 设置页「邮件发送」（send_email 工具），双平台共用：紧跟「搜索 API」一节，同一标签页 /
/// 同一推入页。只有这里列出的联系人能收到 agent 发的邮件，每次发送前都会出审批卡确认。
///
/// 后端是权威（照 SearchProvidersSection）：出现时 GET。编辑态在 SettingsView 持有的
/// `SettingsDraft.mail` 里；本节不带保存按钮，由设置页的页级「保存」整体 PUT（2026-11-18
/// 用户决定），失败就地显示后端的校验原因（后端 422 不回显输入）。
/// 密码红线：密码只在 SecureField、内存草稿与那一次请求体里出现——不进 UserDefaults、不进日志、
/// 不进错误提示；已保存时输入框为空、显示占位「已保存」，不输入新密码就什么都不发。后端只回 has_password。
struct MailSettingsSection: View {
    @EnvironmentObject var store: AgentStore
    @ObservedObject var draft: SettingsDraft
    @State private var loading = false
    @State private var errorText: String?

    private var loaded: Bool { draft.mail.loaded != nil }

    var body: some View {
        Section {
            if loading && !loaded {
                Text(L("正在读取邮件设置…")).font(.caption).foregroundStyle(.secondary)
            }
            if loaded {
                Text(draft.mail.configured ? L("已配置，可以发送邮件。")
                                           : L("尚未配置完成：需要用户名、App 专用密码和至少一个联系人。"))
                    .font(.callout).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                TextField(L("服务器"), text: $draft.mail.edit.host)
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    .keyboardType(.URL)
                    #endif
                TextField(L("端口"), text: $draft.mail.edit.portText, prompt: Text(verbatim: String(MailForm.defaultPort)))
                    #if os(iOS)
                    .keyboardType(.numberPad)
                    #endif
                if draft.mail.portInvalid {
                    Text(L("端口须为 1–65535 之间的整数。"))
                        .font(.caption).foregroundStyle(Theme.danger)
                        .fixedSize(horizontal: false, vertical: true)
                }
                TextField(L("用户名（完整邮件地址）"), text: $draft.mail.edit.username)
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    .keyboardType(.emailAddress)
                    #endif
                TextField(L("发件地址（可空，默认同用户名）"), text: $draft.mail.edit.fromAddr)
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    .keyboardType(.emailAddress)
                    #endif
                SecureField(draft.mail.hasPassword ? L("已保存（输入新密码可替换）") : L("App 专用密码"),
                            text: $draft.mail.newPassword)
                    #if os(iOS)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    #endif
                    .disabled(draft.mail.clearPassword)
                if draft.mail.hasPassword {
                    Toggle(L("保存时清除已存的密码"), isOn: $draft.mail.clearPassword)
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
            Text(L("邮件发送"))
        }
        // 保存飞行中不收编辑：回包会整体覆盖编辑值
        .disabled(draft.saving)
        .task(id: store.client.map { ObjectIdentifier($0) }) { await load() }

        if loaded {
            Section {
                ForEach($draft.mail.edit.contacts) { $row in
                    HStack(spacing: Theme.s2) {
                        TextField(L("名字"), text: $row.name)
                        TextField(L("邮件地址"), text: $row.address)
                            #if os(iOS)
                            .textInputAutocapitalization(.never).autocorrectionDisabled()
                            .keyboardType(.emailAddress)
                            #endif
                        Button(role: .destructive) {
                            draft.mail.edit.contacts.removeAll { $0.id == row.id }
                        } label: {
                            Image(systemName: "minus.circle")
                        }
                        .buttonStyle(.borderless)
                        .accessibilityLabel(L("删除联系人"))
                    }
                }
                Button {
                    draft.mail.edit.contacts.append(MailContactRow(name: "", address: ""))
                } label: {
                    Label(L("添加联系人"), systemImage: "plus.circle")
                }
                .buttonStyle(.borderless)
                .disabled(draft.mail.edit.contacts.count >= 20)
                if let saveError = draft.mail.saveError {
                    Text(saveError).font(.caption).foregroundStyle(Theme.danger)
                        .fixedSize(horizontal: false, vertical: true)
                } else if draft.mail.savedNote && !draft.mail.isDirty {
                    Text(L("已保存")).font(.caption).foregroundStyle(.secondary)
                }
            } header: {
                Text(L("联系人"))
            } footer: {
                Text(L("只有列出的联系人能收到邮件；每次发送前都会请你确认。"))
                    .font(.caption).foregroundStyle(.secondary)
            }
            .disabled(draft.saving)
        }
    }

    private func load() async {
        guard let client = store.client else {
            draft.mail = MailDraft(); errorText = L("尚未连接后端。"); return
        }
        // 同一后端上还有未保存的编辑（iOS 返回后再推入、macOS 切走标签再切回、保存失败后
        // 跳回本页）：保留草稿，不拿后端值覆盖
        if draft.mail.holdsEdits(for: client) { errorText = nil; return }
        loading = true
        defer { loading = false }
        do {
            let res = try await client.mailSettings()
            guard store.client === client else { return }
            // 读取期间用户已开始编辑（表单在重读时仍显示）：编辑优先
            if draft.mail.holdsEdits(for: client) { errorText = nil; return }
            draft.mail.adopt(res, client: client)
            draft.mail.saveError = nil
            draft.mail.savedNote = false
            errorText = nil
        } catch {
            guard store.client === client else { return }
            if draft.mail.holdsEdits(for: client) { return }
            draft.mail = MailDraft()
            if case AgentError.http(404, _) = error {
                errorText = L("当前后端不支持邮件发送设置（需要更新执行层）。")
            } else {
                errorText = L("邮件设置加载失败：") + ApprovalPolicySection.serverMessage(error)
            }
        }
    }
}
