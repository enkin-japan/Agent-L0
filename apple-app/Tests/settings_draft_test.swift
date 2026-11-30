import Foundation

// 设置页草稿（SettingsDraft.swift 的纯值部分）的原生单编测试：驱动是
// backend/tests/test_native_settings_draft.py，它把生产源码截出来与本文件一起编译，
// 并提供 AgentClient 的替身类（只有 baseURL：草稿归属按后端地址判定）。全部是合成值。

private func decode<T: Decodable>(_ type: T.Type, _ json: String) -> T {
    try! JSONDecoder().decode(T.self, from: Data(json.utf8))
}

private let mailFixture = decode(MailSettings.self, """
    {"host": "smtp.fixture.invalid", "port": 465, "username": "sender@fixture.invalid",
     "from_addr": "", "contacts": [{"name": "Alpha", "address": "alpha@fixture.invalid"}],
     "has_password": true, "configured": true}
    """)
private let publishFixture = decode(PublishSettings.self, """
    {"root_dir": "/fixture/root", "base_url": "https://fixture.invalid/p", "configured": true}
    """)

private func encoded<T: Encodable>(_ value: T?) -> Any {
    guard let value else { return NSNull() }
    let data = try! JSONEncoder().encode(value)
    return try! JSONSerialization.jsonObject(with: data)
}

private func planJSON(_ plan: DraftSavePlan) -> [String: Any] {
    ["mail": encoded(plan.mail), "publish": encoded(plan.publish),
     "port_invalid": plan.portInvalid, "empty": plan.isEmpty]
}

/// 两节都读自 `client` 且都有改动的草稿（邮件含新输入的密码）。
private func dirtySections(from client: AgentClient) -> DraftSections {
    var sections = DraftSections()
    sections.mail.adopt(mailFixture, client: client)
    sections.mail.edit.contacts.append(MailContactRow(name: "Beta", address: "beta@fixture.invalid"))
    sections.mail.newPassword = "synthetic-password"
    sections.publish.adopt(publishFixture, client: client)
    sections.publish.edit.rootDir = "/fixture/other"
    return sections
}

/// 作废 / 回包之后两节的状态（只取测试要看的字段）。
private func state(_ s: DraftSections) -> [String: Any] {
    ["mail_loaded": s.mail.loaded != nil, "mail_password": s.mail.newPassword,
     "mail_contacts": s.mail.edit.contacts.count, "mail_saved_note": s.mail.savedNote,
     "mail_error": s.mail.saveError ?? NSNull(), "mail_dirty": s.mail.isDirty,
     "publish_loaded": s.publish.loaded != nil, "publish_root": s.publish.edit.rootDir,
     "publish_saved_note": s.publish.savedNote, "publish_error": s.publish.saveError ?? NSNull(),
     "publish_dirty": s.publish.isDirty, "dirty": s.isDirty]
}

private func portCases() -> [String: Any] {
    var out: [String: Any] = [:]
    for text in ["0", "65536", "", "abc", "1", "65535", " 465 ", "-1", "4.5"] {
        var form = MailForm()
        form.portText = text
        out[text] = form.port.map { $0 as Any } ?? NSNull()
    }
    return out
}

private func dirtyCases() -> [String: Bool] {
    let client = AgentClient(baseURL: URL(string: macA)!)
    func mail(_ change: (inout MailDraft) -> Void) -> Bool {
        var draft = MailDraft()
        draft.adopt(mailFixture, client: client)
        change(&draft)
        return draft.isDirty
    }
    func publish(_ change: (inout PublishDraft) -> Void) -> Bool {
        var draft = PublishDraft()
        draft.adopt(publishFixture, client: client)
        change(&draft)
        return draft.isDirty
    }
    return [
        "unloaded": MailDraft().isDirty,
        "untouched": mail { _ in },
        "host_whitespace": mail { $0.edit.host = "  smtp.fixture.invalid \n" },
        "port_whitespace": mail { $0.edit.portText = " 465 " },
        "blank_contact_row": mail { $0.edit.contacts.append(MailContactRow(name: "", address: "")) },
        "whitespace_contact_row": mail { $0.edit.contacts.append(MailContactRow(name: "  ", address: " ")) },
        "contact_whitespace": mail { $0.edit.contacts[0].address = " alpha@fixture.invalid " },
        "host_changed": mail { $0.edit.host = "smtp2.fixture.invalid" },
        "contact_added": mail { $0.edit.contacts.append(MailContactRow(name: "", address: "b@fixture.invalid")) },
        "contact_removed": mail { $0.edit.contacts.removeAll() },
        "port_invalid": mail { $0.edit.portText = "70000" },
        "password_whitespace": mail { $0.newPassword = "   " },
        "password_entered": mail { $0.newPassword = "synthetic-password" },
        "clear_password": mail { $0.clearPassword = true },
        "publish_whitespace": publish { $0.edit.rootDir = " /fixture/root " },
        "publish_changed": publish { $0.edit.baseUrl = "https://fixture.invalid/q" },
    ]
}

private func bodyCases() -> [String: Any] {
    let client = AgentClient(baseURL: URL(string: macA)!)
    func body(password: String, clear: Bool) -> Any {
        var draft = MailDraft()
        draft.adopt(mailFixture, client: client)
        draft.edit.host = " smtp.fixture.invalid "
        draft.edit.contacts.append(MailContactRow(name: " ", address: ""))
        draft.newPassword = password
        draft.clearPassword = clear
        return encoded(draft.requestBody())
    }
    var invalid = MailDraft()
    invalid.adopt(mailFixture, client: client)
    invalid.edit.portText = "0"
    return [
        "none": body(password: "", clear: false),
        "password": body(password: " synthetic-password ", clear: false),
        "clear": body(password: "", clear: true),
        "password_and_clear": body(password: "synthetic-password", clear: true),
        "invalid_port": encoded(invalid.requestBody()),
    ]
}

private let macA = "http://mac-a.fixture.invalid:14159"
private let macB = "http://mac-b.fixture.invalid:14159"

private func ownershipCases() -> [String: Any] {
    var out: [String: Any] = [:]
    let a = AgentClient(baseURL: URL(string: macA)!)
    let aAgain = AgentClient(baseURL: URL(string: macA)!)   // 同一台 Mac 重新 apply 出的新对象
    let b = AgentClient(baseURL: URL(string: macB)!)
    let sections = dirtySections(from: a)

    out["same_client"] = planJSON(DraftSavePlan(sections, client: a))
    out["same_address_new_client"] = planJSON(DraftSavePlan(sections, client: aAgain))
    out["same_address_stale"] = [sections.mail.isStale(for: aAgain), sections.publish.isStale(for: aAgain)]

    // M1：读自 A 的草稿，当前 client 已指向 B——不得产生任何请求体，两节都判作废
    out["foreign_client"] = planJSON(DraftSavePlan(sections, client: b))
    out["foreign_client_stale"] = [sections.mail.isStale(for: b), sections.publish.isStale(for: b)]
    out["foreign_client_holds"] = [sections.mail.holdsEdits(for: b), sections.publish.holdsEdits(for: b)]
    out["no_client"] = planJSON(DraftSavePlan(sections, client: nil))
    out["no_client_stale"] = [sections.mail.isStale(for: nil), sections.publish.isStale(for: nil)]

    // 端口非法：读自当前地址时整次不发（发布节也不发）；读自别的地址时只作废、不拦
    var badPort = sections
    badPort.mail.edit.portText = "65536"
    out["invalid_port_own"] = planJSON(DraftSavePlan(badPort, client: a))
    out["invalid_port_foreign"] = planJSON(DraftSavePlan(badPort, client: b))

    // 只有一节读自当前地址：只发那一节
    var mixed = sections
    mixed.publish = dirtySections(from: b).publish
    mixed.publish.edit.baseUrl = "https://fixture.invalid/b"
    out["mixed"] = planJSON(DraftSavePlan(mixed, client: b))
    return out
}

private func dropCases() -> [String: Any] {
    var out: [String: Any] = [:]
    let a = AgentClient(baseURL: URL(string: macA)!)
    let aAgain = AgentClient(baseURL: URL(string: macA)!)
    let b = AgentClient(baseURL: URL(string: macB)!)
    func drop(_ start: DraftSections, _ client: AgentClient?) -> [String: Any] {
        var s = start
        let dropped = s.dropStale(for: client)
        return ["dropped": dropped, "state": state(s)]
    }
    // 二次一审 m5：同一地址换了 client 对象——两节原样保留（编辑值、新密码都在），不作废
    out["same_address_new_client"] = drop(dirtySections(from: a), aAgain)
    out["same_client"] = drop(dirtySections(from: a), a)
    out["other_address"] = drop(dirtySections(from: a), b)
    out["no_client"] = drop(dirtySections(from: a), nil)
    // 只有一节过期：另一节不动
    var mixed = dirtySections(from: a)
    mixed.publish = dirtySections(from: b).publish
    out["one_stale"] = drop(mixed, b)
    // 没读到过值的节无所谓归属：不作废、不报
    var mailOnly = dirtySections(from: a)
    mailOnly.publish = PublishDraft()
    out["no_client_mail_only"] = drop(mailOnly, nil)
    out["nothing_loaded"] = drop(DraftSections(), nil)
    return out
}

private func settleCases() -> [String: Any] {
    var out: [String: Any] = [:]
    let a = AgentClient(baseURL: URL(string: macA)!)
    let aAgain = AgentClient(baseURL: URL(string: macA)!)
    let b = AgentClient(baseURL: URL(string: macB)!)
    func settle(_ mail: SaveReply<MailSettings>, _ publish: SaveReply<PublishSettings>,
                current: AgentClient?) -> [String: Any] {
        var s = dirtySections(from: a)
        let mailTaken = s.settleMail(mail, sentTo: a, current: current)
        let publishTaken = s.settlePublish(publish, sentTo: a, current: current)
        return ["taken": [mailTaken, publishTaken], "state": state(s)]
    }
    let saved = (SaveReply<MailSettings>.saved(mailFixture), SaveReply<PublishSettings>.saved(publishFixture))
    let failed = (SaveReply<MailSettings>.failed("synthetic failure"), SaveReply<PublishSettings>.failed("synthetic failure"))
    out["saved_same_client"] = settle(saved.0, saved.1, current: a)
    out["saved_same_address_new_client"] = settle(saved.0, saved.1, current: aAgain)
    out["saved_other_address"] = settle(saved.0, saved.1, current: b)
    out["saved_no_client"] = settle(saved.0, saved.1, current: nil)
    out["failed_same_address_new_client"] = settle(failed.0, failed.1, current: aAgain)
    out["failed_other_address"] = settle(failed.0, failed.1, current: b)
    return out
}

@main
struct SettingsDraftTest {
    static func main() {
        let result: Any
        switch CommandLine.arguments[1] {
        case "port": result = portCases()
        case "dirty": result = dirtyCases()
        case "body": result = bodyCases()
        case "ownership": result = ownershipCases()
        case "drop": result = dropCases()
        case "settle": result = settleCases()
        default: fatalError("unknown mode")
        }
        let data = try! JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
