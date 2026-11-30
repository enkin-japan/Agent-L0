import SwiftUI

/// 设置页「邮件发送」「页面发布」两节的编辑草稿，由 SettingsView 持有（用户决定 2026-11-18：
/// 两节不再各带「保存」，整页只有一个保存动作）。两节只是这份草稿的编辑器；读取仍由各节自己
/// 出现时 GET，保存由页级按钮经 `saveDirty(store:)` 只 PUT 有改动的节。
///
/// 每节记：读到的值（`loaded`，nil = 尚未读到）、编辑中的值（`edit`）、是否有未保存改动
/// （`isDirty`，两者规整后比较）、上次保存的错误（`saveError`）。
/// 密码红线不变：新密码只在 SecureField、这份内存草稿与那一次 PUT 请求体里出现——不进
/// UserDefaults、不进日志、不进错误提示；保存成功即清空，草稿随设置页关闭一起释放。
@MainActor
final class SettingsDraft: ObservableObject {
    /// 两节的值都在这一个值类型里：作废 / 回包落地的判定是纯值逻辑，原生单编测试直接测它。
    @Published private(set) var sections = DraftSections()
    @Published private(set) var saving = false

    /// 各节编辑器（`$draft.mail.edit.host` 之类的绑定）照旧按节读写。
    var mail: MailDraft {
        get { sections.mail }
        set { sections.mail = newValue }
    }
    var publish: PublishDraft {
        get { sections.publish }
        set { sections.publish = newValue }
    }

    /// 任一节有未保存改动（页级按钮据此在「保存」/「完成」间切换，iOS 据此禁止下滑关闭）。
    var isDirty: Bool { sections.isDirty }

    /// 换了 client 之后调用（SettingsView 观察 store 变化调用；saveDirty 发请求前也先调用）：
    /// 读自**别的后端地址**的节作废、回到未读取状态，`isDirty` 随之为 false。静默：不发请求、
    /// 不算保存失败、不加提示——那些编辑存不回原处，也绝不能发给新的后端（一审 M1）。
    /// 同一地址只是换了 client 对象（凭据升级、iCloud 同步重 apply、重新生成 key）不作废。
    func dropStale(for client: AgentClient?) {
        // 先在副本上判：没有作废的节就不写 @Published，免得每次 store 变化都重算设置页
        var next = sections
        if next.dropStale(for: client) { sections = next }
    }

    /// 只 PUT 有改动、且读自当前后端地址的节；返回 true = 该存的都已存好（本无改动也算）。
    /// 读自别的地址的节先作废（见 dropStale），不发、不算失败。
    /// 端口非法时一个请求都不发（节内已就地提示）。各节独立：一节失败不拦另一节，成功的节
    /// 变干净，失败的节保留编辑并在节内显示后端原因。
    /// 回包与作废同一判定（`DraftSections.settle*`）：回包时当前 client 的地址与发请求时相同
    /// 才落地；地址变了的回包丢弃并返回 false。
    func saveDirty(store: AgentStore) async -> Bool {
        guard !saving else { return false }
        let current = store.client
        dropStale(for: current)
        let plan = DraftSavePlan(sections, client: current)
        if plan.portInvalid { return false }
        guard let client = current, !plan.isEmpty else { return true }
        saving = true
        defer { saving = false }
        var ok = true
        if let body = plan.mail {
            mail.saveError = nil
            mail.savedNote = false
            let reply: SaveReply<MailSettings>
            do { reply = .saved(try await client.updateMailSettings(body)) }
            catch { reply = .failed(L("保存失败：") + ApprovalPolicySection.serverMessage(error)) }
            guard sections.settleMail(reply, sentTo: client, current: store.client) else { return false }
            if case .failed = reply { ok = false }
        }
        if let body = plan.publish {
            publish.saveError = nil
            publish.savedNote = false
            let reply: SaveReply<PublishSettings>
            do { reply = .saved(try await client.updatePublishSettings(body)) }
            catch { reply = .failed(L("保存失败：") + ApprovalPolicySection.serverMessage(error)) }
            guard sections.settlePublish(reply, sentTo: client, current: store.client) else { return false }
            if case .failed = reply { ok = false }
        }
        return ok
    }
}

// MARK: - 草稿值类型（纯值、不依赖 SwiftUI / store；原生单编测试从这里截到文件尾）

/// 草稿归属：**按后端地址的值**（`AgentClient.baseURL`），不按 client 对象（二次一审 m5）。
/// 同一台 Mac 会被重新 apply 出新的 client 对象（iPhone 凭据升级为设备票据、iCloud 同步的
/// applyIfChanged、macOS 重新生成 key）——后端没变，草稿（含刚输入的新密码）仍能存回原处，
/// 不得作废；地址变了（iPhone 切到另一台 Mac、macOS 改连接地址）才是另一个后端。
/// 只比地址、不用 cacheNamespace：后者含 key，换 key 不等于换后端。
/// 值比较也不怕旧 client 释放后对象地址被复用（一审 m6）。
private func sameBackend(_ url: URL?, _ client: AgentClient?) -> Bool {
    guard let url, let client else { return false }
    return url == client.baseURL
}

/// 一次保存的单节结果（错误文案由调用方按界面语言拼好）。
enum SaveReply<Value> {
    case saved(Value)
    case failed(String)
}

/// 设置页两节草稿的值。`SettingsDraft` 只是它的 @Published 外壳。
struct DraftSections {
    var mail = MailDraft()
    var publish = PublishDraft()

    var isDirty: Bool { mail.isDirty || publish.isDirty }

    /// 读到过值、但读自别的后端地址的节作废（回到未读取）；另一节不动。
    /// 返回是否作废了任何一节（false 时调用方不写 @Published）。
    mutating func dropStale(for client: AgentClient?) -> Bool {
        var dropped = false
        if mail.isStale(for: client) { mail = MailDraft(); dropped = true }
        if publish.isStale(for: client) { publish = PublishDraft(); dropped = true }
        return dropped
    }

    /// 邮件节的保存回包落地：此刻的 client 与发请求的是同一后端地址才采用（成功 adopt、
    /// 失败记节内错误）并返回 true；地址变了返回 false，草稿不动（随后由 dropStale 作废）。
    mutating func settleMail(_ reply: SaveReply<MailSettings>, sentTo client: AgentClient,
                             current: AgentClient?) -> Bool {
        guard sameBackend(client.baseURL, current) else { return false }
        switch reply {
        case .saved(let res): mail.adopt(res, client: client); mail.savedNote = true
        case .failed(let message): mail.saveError = message
        }
        return true
    }

    mutating func settlePublish(_ reply: SaveReply<PublishSettings>, sentTo client: AgentClient,
                                current: AgentClient?) -> Bool {
        guard sameBackend(client.baseURL, current) else { return false }
        switch reply {
        case .saved(let res): publish.adopt(res, client: client); publish.savedNote = true
        case .failed(let message): publish.saveError = message
        }
        return true
    }
}

/// 一次页级保存的去向。只有「有改动且读自 `client` 的后端地址」的节才有请求体；读自别的
/// 地址的节一律没有，由 dropStale 作废。邮件端口非法时整次不发。
struct DraftSavePlan {
    private(set) var mail: MailSettingsBody?
    private(set) var publish: PublishSettingsBody?
    private(set) var portInvalid = false

    var isEmpty: Bool { mail == nil && publish == nil }

    init(_ sections: DraftSections, client: AgentClient?) {
        if sections.mail.holdsEdits(for: client) {
            if let body = sections.mail.requestBody() { mail = body } else { portInvalid = true }
        }
        if sections.publish.holdsEdits(for: client) { publish = sections.publish.requestBody() }
        if portInvalid { mail = nil; publish = nil }
    }
}

private func trimmed(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }

/// 邮件联系人的一行编辑态（id 只给 ForEach 用，不参与改动判断）。
struct MailContactRow: Identifiable, Equatable {
    let id = UUID()
    var name: String
    var address: String
}

/// 邮件表单里的非密钥字段。端口按文本编辑，合法值只认 1–65535 的整数。
struct MailForm: Equatable {
    static let defaultPort = 465

    var host = ""
    var portText = String(MailForm.defaultPort)
    var username = ""
    var fromAddr = ""
    var contacts: [MailContactRow] = []

    init() {}

    init(_ s: MailSettings) {
        host = s.host
        portText = String(s.port)
        username = s.username
        fromAddr = s.fromAddr
        contacts = s.contacts.map { MailContactRow(name: $0.name, address: $0.address) }
    }

    /// 合法端口；nil = 非法（空、非数字、越界）。
    var port: Int? {
        guard let value = Int(trimmed(portText)), (1...65535).contains(value) else { return nil }
        return value
    }

    /// 与保存请求同一口径的联系人：去首尾空白，丢掉两栏都空的行。
    var normalizedContacts: [MailContact] {
        contacts
            .map { MailContact(name: trimmed($0.name), address: trimmed($0.address)) }
            .filter { !($0.name.isEmpty && $0.address.isEmpty) }
    }

    /// 改动判断的口径：只比较会被发出去的内容（首尾空白、两栏都空的联系人行、行 id 不算
    /// 改动）。非法端口记为 nil，与读到的合法端口必不相等 → 算改动，由保存时拦下。
    fileprivate struct Normalized: Equatable {
        let host: String
        let port: Int?
        let username: String
        let fromAddr: String
        let contacts: [MailContact]
    }

    fileprivate var normalized: Normalized {
        Normalized(host: trimmed(host), port: port, username: trimmed(username),
                   fromAddr: trimmed(fromAddr), contacts: normalizedContacts)
    }
}

struct MailDraft {
    /// 上次读到 / 存好的值；nil = 尚未读到（表单不显示，也不会有改动）。
    var loaded: MailForm?
    /// `loaded` 读自哪个后端地址（见 sameBackend）：换了地址的草稿作废重读。
    private(set) var backendURL: URL?
    var hasPassword = false
    var configured = false
    var edit = MailForm()
    var newPassword = ""
    var clearPassword = false
    var saveError: String?
    var savedNote = false

    var isDirty: Bool {
        guard let loaded else { return false }
        return edit.normalized != loaded.normalized
            || !trimmed(newPassword).isEmpty
            || clearPassword
    }

    /// 端口栏的就地提示条件（只在表单已显示时）。
    var portInvalid: Bool { loaded != nil && edit.port == nil }

    /// 当前草稿是否属于这个 client 且有未保存改动（重新出现时不得用后端值覆盖；保存只发这种节）。
    func holdsEdits(for client: AgentClient?) -> Bool {
        isDirty && sameBackend(backendURL, client)
    }

    /// 读到过值、但不属于这个 client：须作废（SettingsDraft.dropStale）。
    func isStale(for client: AgentClient?) -> Bool {
        loaded != nil && !sameBackend(backendURL, client)
    }

    /// 采用后端的值（读取或保存的回包）：编辑值 = 读到的值，密码栏清空。
    mutating func adopt(_ s: MailSettings, client: AgentClient) {
        let form = MailForm(s)
        loaded = form
        edit = form
        backendURL = client.baseURL
        hasPassword = s.hasPassword
        configured = s.configured
        newPassword = ""
        clearPassword = false
    }

    /// PUT 体；端口非法时 nil。密码只在用户输入了新密码且没选「清除」时随这一次请求发出。
    func requestBody() -> MailSettingsBody? {
        guard let port = edit.port else { return nil }
        let password = trimmed(newPassword)
        return MailSettingsBody(host: trimmed(edit.host), port: port, username: trimmed(edit.username),
                                fromAddr: trimmed(edit.fromAddr), contacts: edit.normalizedContacts,
                                password: clearPassword || password.isEmpty ? nil : password,
                                clearPassword: clearPassword ? true : nil)
    }
}

/// 页面发布表单。
struct PublishForm: Equatable {
    var rootDir = ""
    var baseUrl = ""

    init() {}

    init(_ s: PublishSettings) {
        rootDir = s.rootDir
        baseUrl = s.baseUrl
    }

    fileprivate var normalized: PublishForm {
        var form = PublishForm()
        form.rootDir = trimmed(rootDir)
        form.baseUrl = trimmed(baseUrl)
        return form
    }
}

struct PublishDraft {
    var loaded: PublishForm?
    private(set) var backendURL: URL?
    var configured = false
    var edit = PublishForm()
    var saveError: String?
    var savedNote = false

    var isDirty: Bool {
        guard let loaded else { return false }
        return edit.normalized != loaded.normalized
    }

    func holdsEdits(for client: AgentClient?) -> Bool {
        isDirty && sameBackend(backendURL, client)
    }

    func isStale(for client: AgentClient?) -> Bool {
        loaded != nil && !sameBackend(backendURL, client)
    }

    mutating func adopt(_ s: PublishSettings, client: AgentClient) {
        let form = PublishForm(s)
        loaded = form
        edit = form
        backendURL = client.baseURL
        configured = s.configured
    }

    func requestBody() -> PublishSettingsBody {
        PublishSettingsBody(rootDir: trimmed(edit.rootDir), baseUrl: trimmed(edit.baseUrl))
    }
}
