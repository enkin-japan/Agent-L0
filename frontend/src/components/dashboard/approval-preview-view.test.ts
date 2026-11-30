import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import type { Conversation } from "@/lib/agent-data"
import type { PendingTool } from "@/types/agent-api"

// Real ChatArea through React SSR (pattern: paused-edit-view.test.ts). The approval card must
// actually show the preview rows: the web sends card_ack on the strength of this card.
beforeEach(() => { vi.stubGlobal("localStorage", { getItem: () => "zh", setItem: () => {} }) })
afterEach(() => vi.unstubAllGlobals())

async function render(pendingTools: PendingTool[]) {
  const { ChatArea } = await import("./chat-area")
  const { TooltipProvider } = await import("@/components/ui/tooltip")
  const noop = () => {}
  const conversation: Conversation = { id: "A", title: "A", updatedAt: 0, historyLoaded: true, turnCount: 0,
    messages: [{ id: "u", role: "user", content: "send it" }] }
  return renderToStaticMarkup(createElement(TooltipProvider, {}, createElement(ChatArea, {
    conversation, thinkingEnabled: false, generating: false, turnPhase: "awaiting_approval", control: null,
    notice: null, metrics: null, sidebarHidden: false, pendingTools,
    suspended: false, taskProgress: null, activity: null, contextOpen: false,
    onToggleContext: noop, onApproval: noop, onSend: noop, onStop: noop, onSuspend: noop, onResume: noop, onAbandon: noop,
    onBranch: noop, onUpdateLast: noop, onDeleteLast: noop, onRename: noop, onDismissNotice: noop, onOpenMobileSidebar: noop, onShowSidebar: noop,
  })))
}

it("renders each preview row as plain text with localized labels, newlines preserved", async () => {
  const html = await render([{
    name: "send_email",
    arguments: { to: "alice", subject: "Hi", body: "RAW_ARG_BODY" },
    preview: [
      { key: "to", value: "Alice <alice@example.com>" },
      { key: "subject", value: "<b>Quarterly</b> report" },
      { key: "body", value: "PREVIEW_LINE_1\nPREVIEW_LINE_2" },
      { key: "custom_key", value: "CUSTOM_VALUE" },
    ],
    card_only: true,
  }])
  expect(html).toContain("收件人")
  expect(html).toContain("主题")
  expect(html).toContain("正文")
  expect(html).toContain("custom_key")
  expect(html).toContain("CUSTOM_VALUE")
  // No HTML interpretation: angle brackets come out escaped, never as markup.
  expect(html).toContain("Alice &lt;alice@example.com&gt;")
  expect(html).toContain("&lt;b&gt;Quarterly&lt;/b&gt; report")
  expect(html).not.toContain("<b>Quarterly</b>")
  // Line break kept in the text node of a pre-wrap, scrollable block.
  expect(html).toMatch(/class="[^"]*max-h-48[^"]*overflow-auto[^"]*whitespace-pre-wrap[^"]*break-words[^"]*">PREVIEW_LINE_1\nPREVIEW_LINE_2</)
  // The raw arguments stay available behind a disclosure.
  expect(html).toContain("<details")
  expect(html).toContain("完整参数")
  expect(html).toContain("RAW_ARG_BODY")
})

it("a tool without preview keeps today's raw-argument display", async () => {
  const html = await render([{ name: "write_file", arguments: { path: "/fixture/a.txt" } }])
  expect(html).toContain("write_file")
  expect(html).toContain("/fixture/a.txt")
  expect(html).not.toContain("<details")
  expect(html).not.toContain("收件人")
})

it("a malformed preview falls back to raw arguments as a whole (the store then withholds card_ack)", async () => {
  const html = await render([{
    name: "send_email",
    arguments: { to: "alice", body: "RAW_ARG_BODY" },
    preview: [{ key: "to", value: "PREVIEW_TO" }, { key: "subject", value: 5 }] as unknown as PendingTool["preview"],
    card_only: true,
  }])
  expect(html).toContain("RAW_ARG_BODY")
  expect(html).not.toContain("PREVIEW_TO")
  expect(html).not.toContain("收件人")
  expect(html).not.toContain("<details")
})
