/**
 * 审批卡 preview 的唯一判定（PROTOCOL.md §2.2 `preview`、「仅卡片批准」）。
 *
 * 卡片（chat-area.tsx）据 `approvalPreviewRows` 决定「按行显示 preview」还是「回落显示 arguments」；
 * store 据同一个函数决定批准时发不发 `card_ack`——「用户在显示了该批 preview 的卡上按了批准」。
 * 两处必须共用这里，不得各写一份条件（一审 m2）。
 */
import type { ApprovalPreviewRow, PendingTool } from "@/types/agent-api"

/** 卡片要显示的 preview 行。非空数组且每一行都是 `{key: string, value: string}` 才算有 preview；
 *  缺失 / 空数组 / 任一行形态不对 = 无 preview（整体回落显示 arguments，不显示半张）。 */
export function approvalPreviewRows(tool: PendingTool): ApprovalPreviewRow[] {
  const rows: unknown = tool.preview
  if (!Array.isArray(rows) || rows.length === 0) return []
  const wellFormed = rows.every((row: unknown) => {
    if (!row || typeof row !== "object") return false
    const { key, value } = row as Record<string, unknown>
    return typeof key === "string" && typeof value === "string"
  })
  return wellFormed ? (rows as ApprovalPreviewRow[]) : []
}

/** 批准这一批时可否带 `card_ack: true`：批次里有 `card_only` 调用，且每个 `card_only` 调用的
 *  preview 都会被卡片按行显示。否则不发（服务端会以 409 card_confirmation_required 拒绝）。 */
export function approvalCardAck(tools: PendingTool[]): boolean {
  const cardOnly = tools.filter((tool) => tool.card_only === true)
  return cardOnly.length > 0 && cardOnly.every((tool) => approvalPreviewRows(tool).length > 0)
}
