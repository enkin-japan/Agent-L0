import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { EventEnvelope } from "@/types/protocol"
import type { PendingTool } from "@/types/agent-api"

// Real store + API + SSE parser over an in-process fetch transport (pattern: approval-binding.test.ts).
// PROTOCOL.md「仅卡片批准」: the web approval card sends card_ack only for batches with a card_only call
// whose preview the card actually shows (same predicate as the card, lib/approval-preview.ts), and a 409
// must reach the user: card_confirmation_required in the UI language, other reasons with the server's message.
let streams: Map<string, ReadableStreamDefaultController<Uint8Array>>
let rawBodies: string[]
let historyReads: number
let response: (() => Promise<Response>) | undefined
const target = { turnId: "t_mail", seq: 3 }
const mailTool: PendingTool = {
  name: "send_email",
  arguments: { to: "alice", subject: "Hi", body: "line 1\nline 2" },
  preview: [{ key: "to", value: "Alice <alice@example.com>" }, { key: "subject", value: "Hi" }, { key: "body", value: "line 1\nline 2" }],
  card_only: true,
}
const plainTool: PendingTool = { name: "write_file", arguments: { path: "/fixture/a.txt", content: "A" } }

function awaiting(tools: PendingTool[]): EventEnvelope[] {
  return [
    { seq: 1, turn_id: "t_mail", ts: 1, type: "turn_queued", data: { prompt: "mail" } },
    { seq: 2, turn_id: "t_mail", ts: 1, type: "turn_started", data: {} },
    { seq: 3, turn_id: "t_mail", ts: 1, type: "awaiting_approval", data: { pending_tools: tools } },
  ] as EventEnvelope[]
}

beforeEach(() => {
  vi.resetModules()
  streams = new Map()
  rawBodies = []
  historyReads = 0
  response = undefined
  const storage = new Map<string, string>()
  vi.stubGlobal("localStorage", { getItem: (k: string) => storage.get(k) ?? null, setItem: (k: string, v: string) => storage.set(k, v) })
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const sid = url.split("/chat/")[1]?.split("/")[0]
    if (url.includes("/events?")) {
      const stream = new ReadableStream<Uint8Array>({ start(controller) {
        streams.set(sid, controller)
        init?.signal?.addEventListener("abort", () => controller.close(), { once: true })
      } })
      return new Response(stream)
    }
    if (url.endsWith("/turn")) return Response.json({ turn: null, last_seq: 0 })
    if (url.endsWith("/history")) { historyReads++; return Response.json({ turns: [] }) }
    if (url.endsWith("/turns/approval")) {
      rawBodies.push(String(init?.body))
      return response ? response() : Response.json({ status: true, turn_id: "t_mail" }, { status: 202 })
    }
    throw new Error(`Unexpected fake request ${url}`)
  }))
})
afterEach(() => {
  for (const controller of streams.values()) { try { controller.close() } catch { /* already aborted */ } }
  vi.unstubAllGlobals()
})

async function setup(tools: PendingTool[]) {
  const { useChatStore: store } = await import("./useChatStore")
  store.setState({ activeId: "s1", conversations: [{ id: "s1", title: "s1", updatedAt: 0, turnCount: 0, pinned: false, historyLoaded: true, messages: [] }] })
  await store.getState().loadHistory("s1")
  await vi.waitFor(() => expect(streams.has("s1")).toBe(true))
  streams.get("s1")!.enqueue(new TextEncoder().encode(awaiting(tools).map((env) => `data: ${JSON.stringify(env)}\n\n`).join("")))
  await vi.waitFor(() => expect(store.getState().pendingApprovals.s1).toBeDefined())
  return store
}

/** 409 path: wait until the store has detached, re-read history and re-attached a fresh event stream. */
async function reloaded(before: ReadableStreamDefaultController<Uint8Array>) {
  await vi.waitFor(() => {
    expect(historyReads).toBe(2)
    expect(streams.get("s1")).not.toBe(before)
  })
}

describe("card-only approval (card_ack)", () => {
  it("approving a batch with a card_only tool sends card_ack: true", async () => {
    const store = await setup([plainTool, mailTool])
    await store.getState().respondApproval("s1", true, target)
    expect(JSON.parse(rawBodies[0])).toEqual({ approve: true, expected_turn_id: "t_mail", expected_approval_seq: 3, card_ack: true })
  })
  it("a batch without card_only tools keeps today's body byte-for-byte (no card_ack key)", async () => {
    const store = await setup([plainTool, { ...plainTool, card_only: false }])
    await store.getState().respondApproval("s1", true, target)
    expect(rawBodies[0]).toBe(JSON.stringify({ approve: true, expected_turn_id: "t_mail", expected_approval_seq: 3 }))
  })
  it("rejecting a card_only batch is unchanged (no card_ack)", async () => {
    const store = await setup([mailTool])
    await store.getState().respondApproval("s1", false, target)
    expect(rawBodies[0]).toBe(JSON.stringify({ approve: false, expected_turn_id: "t_mail", expected_approval_seq: 3 }))
  })
  // Guard (review m2): without a preview the card falls back to raw arguments, so approving it is not a
  // card confirmation. Each case must send today's plain body; the server then answers 409.
  const plainApproveBody = JSON.stringify({ approve: true, expected_turn_id: "t_mail", expected_approval_seq: 3 })
  it.each([
    ["missing", { ...mailTool, preview: undefined }],
    ["empty", { ...mailTool, preview: [] }],
    ["not an array", { ...mailTool, preview: { to: "Alice" } }],
    ["a row without a string value", { ...mailTool, preview: [{ key: "to", value: "Alice" }, { key: "subject", value: 5 }] }],
    ["a non-object row", { ...mailTool, preview: ["to: Alice"] }],
  ] as [string, unknown][])("a card_only call whose preview is %s gets no card_ack", async (_, tool) => {
    const store = await setup([plainTool, tool as PendingTool])
    await store.getState().respondApproval("s1", true, target)
    expect(rawBodies[0]).toBe(plainApproveBody)
  })
  it("one card_only call without a shown preview withholds card_ack for the whole batch", async () => {
    const store = await setup([mailTool, { ...mailTool, preview: [] }])
    await store.getState().respondApproval("s1", true, target)
    expect(rawBodies[0]).toBe(plainApproveBody)
  })
  it("preview rows and card_only reach the pending approval state the card renders", async () => {
    const store = await setup([mailTool])
    expect(store.getState().pendingApprovals.s1).toEqual([mailTool])
  })
})

describe("approval 409 explanation", () => {
  it("card_confirmation_required shows the localized text, not the server's English message, and keeps it after the reload", async () => {
    const message = "This approval includes an action that can only be approved from the approval card in the app."
    const store = await setup([mailTool])
    response = async () => Response.json({ status: false, reason: "card_confirmation_required", message }, { status: 409 })
    const before = streams.get("s1")!
    await store.getState().respondApproval("s1", true, target)
    await reloaded(before)
    // The reloaded stream replays the still-waiting batch: the card comes back, the explanation stays.
    streams.get("s1")!.enqueue(new TextEncoder().encode(awaiting([mailTool]).map((env) => `data: ${JSON.stringify(env)}\n\n`).join("")))
    await vi.waitFor(() => expect(store.getState().pendingApprovals.s1).toEqual([mailTool]))
    const { currentDict } = await import("./useUiStore")
    expect(store.getState().notice).toBe(currentDict().store.approvalCardRequired)
    expect(store.getState().notice).not.toBe(message)
    expect(store.getState().generating.s1).toBe(false)
  })
  it("other 409 reasons show the server's message as given", async () => {
    const message = "The approval target was replaced by a newer request."
    const store = await setup([plainTool])
    response = async () => Response.json({ status: false, reason: "approval_target_mismatch", message }, { status: 409 })
    const before = streams.get("s1")!
    await store.getState().respondApproval("s1", true, target)
    await reloaded(before)
    expect(store.getState().notice).toBe(message)
  })
  it("falls back to a local text when the 409 body carries no message", async () => {
    const store = await setup([plainTool])
    response = async () => Response.json({ reason: "approval_target_mismatch" }, { status: 409 })
    const before = streams.get("s1")!
    await store.getState().respondApproval("s1", true, target)
    await reloaded(before)
    const { currentDict } = await import("./useUiStore")
    expect(store.getState().notice).toBe(currentDict().store.approvalConflict)
  })
})
