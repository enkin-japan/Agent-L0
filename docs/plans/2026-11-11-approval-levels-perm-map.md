# Approval / permission map — /Volumes/enkin/project/Agent @ e7863de2 (read-only recon, 2026-11-11)

All code citations are HEAD == working tree (git status: code files cited are unmodified).
EXCEPTIONS (uncommitted working-tree text): docs/plans/2026-11-10-build85-demo-hardening.md:230-316 (§6.9/§6.10)
and DEFERRED.md:372-413 (§12). Paths relative to repo root.

## 0. How the registry finds tools
- registry.py:52-71 — `for file in sorted(self.tools_dir.iterdir())` → import `framework.mcp.tools.<mod>` →
  every BaseTool subclass in module → `obj()` → `is_available()` false ⇒ `_discarded`, else `register`.
- API tools: api_tool_factory.py:281-290 `_install()` "合成类挂进模块命名空间，交给 registry 的目录扫描发现";
  two dirs: repo `api_tools/` (only README.md + example.yaml) and data-root `api_tools/` (UI-added). UI saves via
  routes.py:579 `registry.queue_tool(tool)` → `load_tool`.
- app.py:685 `mcp_registry.load_tool(SkillInvokeTool())` (re-register production-form skill_invoke).
- Orchestrator meta-tools (NOT in registry, never gated): orchestrator.py:277
  `META_TOOL_NAMES = {"update_plan", "complete_step", "remember", "get_tool_schema"}`; split off before the gate at
  :1783-1784 (`meta_calls = [... in META_TOOL_NAMES]`, `phys_calls = [c for c in tool_calls if c not in meta_calls]`);
  handled in `_handle_meta_call` :2371-2419 — they only mutate in-memory session.task_state. → level 1 (session-local).
- Defaults in base.py: :46 `requires_approval: bool = False`; :51 `effect: str = "write"`; :56 `approval_pinned = False`;
  :60 `approval_card_only = False`; :67 `is_read_only: bool = None` (None ⇒ follows is_concurrency_safe, registry.py:383-386);
  :86-92 `needs_approval` returns requires_approval; :94-97 `effect_for` returns effect.
- effect normalisation registry.py:192-203: unknown tool / hook exception / non-literal "read" ⇒ "write".

## A. Tool table (62 shipped classes + API tools + 4 meta)
Cols: name | class file:line | requires_approval (own) | pinned | card_only | effect | per-call hook | what it can change outside the process | app-undo today
(effect "write*" = attribute absent ⇒ BaseTool default "write")

### Read class (effect="read", requires_approval=False, not pinned) — 18
| list_applications | accessibility.py:260 | F | F | F | read | – | none (enumerates apps) | n.a. |
| read_ui_tree | accessibility.py:292 | F | F | F | read | – | none (reads AX tree; writes in-proc index cache). NB DEFERRED.md:298 AXSecureTextField values not excluded | n.a. |
| get_current_time | datetime_now.py:12 | F | F | F | read | – | none | n.a. |
| deck_status | deck_tools.py:296 | F | F | F | read | – | none | n.a. |
| clipboard_read | desktop.py:117 | F | F | F | read | – | none (reads clipboard) | n.a. |
| system_status | desktop.py:205 | F | F | F | read | – | none | n.a. |
| file_extract | file_extract.py:27 | F | F | F | read | – | none, BUT reads any user-readable path incl. secret files (plan §6.9 X-b, build85 plan:268-271) | n.a. |
| find_files | file_nav.py:82 | F | F | F | read | – | none | n.a. |
| list_dir | file_nav.py:29 | F | F | F | read | – | none | n.a. |
| calendar_list | organizer.py:121 | F | F | F | read | – | none (Calendar via AppleScript, TCC) | n.a. |
| rag_list_categories | rag_admin.py:102 | F | F | F | read | – | none (HTTP GET to local RAG) | n.a. |
| rag_search | rag_search.py:99 | F | F | F | read | – | none | n.a. |
| rag_get_context | rag_search.py:260 | F | F | F | read | – | none | n.a. |
| schedule_list | schedule_manage.py:165 | F | F | F | read | – | none | n.a. |
| skill_invoke | skill_invoke.py:17 | F | F | F | read | – | none: returns playbook text only (skill_invoke.py:98-102); following steps go through the main gate (skill_invoke.py:3-5; core/skill_registry.py:9-14) | n.a. |
| get_location | user_location.py:22 | F | F | F | read | – | none; asks device client for location (client_query; TCC prompt is the consent, user_location.py:34) | n.a. |
| web_read | web_read.py:22 | F | F | F | read | – | sends HTTP GET to ARBITRARY public URL (SSRF-blocked: agents/web_tools.py:6,505-509) ⇒ URL/query can carry data out [inference]; acknowledged residual build76 plan:526 "read=auto 下 web_read 等出网读工具可被注入链式调用" | no |
| web_research | web_research.py:27 | F | F | F | read | – | sends query to public search engines/APIs ("The query goes out to public search engines", web_research.py:38) and opens URLs found in query (:23) | no |

### Write class, requires_approval=False (no card under default) — 25
| click_ui_element | accessibility.py:367 | F | F | F | write* | – | presses ANY AX element in ANY app (no app allow/deny list; only class attrs :375) | no |
| set_ui_element_value | accessibility.py:402 | F | F | F | write* | – | sets text in any field of any app | no |
| type_text | accessibility.py:439 | F | F | F | write* | – | synthesises keystrokes into focused element of any app (incl. Terminal ⇒ can run commands without shell gate) [inference] | no |
| press_keys | accessibility.py:477 | F | F | F | write* | – | any shortcut (cmd+q, return, cmd+delete…) in front app | no |
|   (DEFERRED.md:297 "四个 AX 写工具未声明 effect，默认策略下点击 / 键入不审批") |
| open_path | desktop.py:65 | F (static) | F | F | write* | needs_approval desktop.py:88-89 `return not _is_view_safe(...)` | opens path/URL in default app; http(s) always "view-safe" (desktop.py:47-48) ⇒ no card, browser GET to arbitrary URL; non-view ext / exec bit / .app / other schemes ⇒ card | no |
| clipboard_write | desktop.py:144 | F | F | F | write* | – | replaces clipboard content (pbcopy) "副作用轻且用户立即可见" :151 | no (old content not kept) |
| notify_user | desktop.py:171 | F | F | F | write* | – | shows a macOS banner | n.a. (ephemeral) |
| write_document | doc_write.py:18 | F | F | F | write* | – | creates a new .docx under sessions/{id}/assets only (doc_write.py:73-75; fname generated by asset_filename) | yes-ish: new file only, nothing overwritten; no delete tool |
| render_chart | render_chart.py:14 | F | F | F | write* | – | new file in session assets "(文件名由本层生成，无路径注入面)" :32 | same as above |
| deck_init | deck_tools.py:63 | F | F | F | write* | – | writes sessions/{id}/deck/deck.json; refuses existing deck unless overwrite=true (ppt/deck_ops.py:37-43) | no (overwrite=true loses deck) |
| deck_set_slide | deck_tools.py:93 | F | F | F | write* | – | read-modify-write deck.json | no |
| deck_remove_slide | deck_tools.py:145 | F | F | F | write* | – | pops a slide (deck_ops.py:115) | no |
| deck_export_pdf | deck_tools.py:167 | F | F | F | write* | – | new file in session assets (comment :175) | n.a. |
| deck_export_pptx | deck_tools.py:201 | F | F | F | write* | – | new file in session assets | n.a. |
| deck_critique | deck_tools.py:244 | F | F | F | write* | – | headless Chrome + rewrites session deck/assets (:255) | no |
| excel_research | excel_research.py:32 | F | F | F | write* | – | seatbelt no-net; writes only sessions/{id}/excel/work; originals copied read-only (excel_research.py:18-19) | n.a. (originals untouched) |
| math_research | math_research.py:27 | F | F | F | write* | – | sandbox `(allow default)(deny network*)(deny file-write*)` agents/math_tools.py:18-23 — still allows subprocess/Apple Events/clipboard (test_approval_policy.py:58-59) | n.a. |
| run_math | run_math.py:14 | F | F | F | write* | – | same sandbox (run_math.py:34) | n.a. |
| code_explore | code_explore.py:73 | F (static) | F | F | write* | needs_approval code_explore.py:110-112 `== "init"` ⇒ init asks | init writes .codegraph/ into the user's repo; queries sync index | no (rm dir by hand) |
| media_download | media_download.py:89 | F | F | F | write* | – | network fetch of user-named URL (yt-dlp); output only sessions/{id}/assets (media_download.py:156, outtmpl :42) | n.a. (new files) |
| memory_write | memory_write.py:15 | F | F | F | write* | – | writes/overwrites notes/<name>.md + MEMORY.md (memory/notes.py:188-195) + RAG sediment; "rewrite the same name to update" | no (overwrite, no backup; delete only via dream, notes.py:197) |
| rag_insert_document | rag_admin.py:136 | F | F | F | write* | – | POST to RAG; same title+category replaces old version ("raw file archived", rag_admin.py:149-151) | partial (RAG service archives raw; no app restore) |
| rag_upsert_category | rag_admin.py:212 | F | F | F | write* | – | creates/rewrites category routing description | no (old description lost) |
| rag_mark_stale | rag_admin.py:310 | F | F | F | write* | – | metadata flag; "可逆、不动内容" :324; empty reason clears | yes (self-inverse via same tool) |
| rag_reclassify_unclassified | rag_admin.py:347 | F | F | F | write* | – | triggers background re-sorting of unclassified pool | no |

### Write class, requires_approval=True, NOT pinned (card under default; write=auto ⇒ no card) — 12
| run_applescript | apple_script.py:24 | T :38 | F | F | write* | – | any app-level action via AppleScript/JXA (Mail send, Finder delete…) | no |
| cloud_consult | cloud_consult.py:22 | T :65 (dynamic) | property :94-97 = needs_approval({}) | F | write* | needs_approval :87-92 = config `cloud.require_approval` (default true) | sends question+context to cloud provider; ledger data_dir()/cloud/egress.jsonl | no |
|   ⇒ pinned whenever cloud.require_approval=true; then it is in "always asks" group. |
| edit_file | file_edit.py:219 | T :234 | F | F | write* | – | in-place replace in any user-writable path (`_resolve_path` file_edit.py:164; no data-root/secret exclusion, plan §6.9 SR-M2) | no backup (atomic write only, :289) |
| write_file | file_edit.py:299 | T :311 | F | F | write* | – | create/overwrite any user-writable path | partial: existing file copied to <path>.bak before overwrite (file_edit.py:342-345); a 2nd overwrite clobbers the .bak; new files: none |
| move_file | file_manage.py:31 | T :39 | F | F | write* | – | move/rename; refuses to overwrite (file_manage.py:20-29) | no manifest; inverse move possible by hand |
| copy_file | file_manage.py:69 | T :77 | F | F | write* | – | copy; refuses overwrite | n.a. (adds file) |
| trash_file | file_manage.py:125 | T :132 | F | F | write* | – | NSFileManager.trashItemAtURL → Trash (file_manage.py:111-120; Finder fallback :160-167) "保留 Finder「放回原处」" | via Finder "Put Back" only; resultingItemURL discarded (`ok, _resulting, err`, :117) ⇒ app cannot restore |
| calendar_add | organizer.py:59 | T :67 | F | F | write* | – | writes real Calendar, syncs to all iCloud devices (organizer.py:13-14) | no delete tool |
| reminder_add | organizer.py:180 | T :187 | F | F | write* | – | writes real Reminders (iCloud) | no |
| rag_delete_category | rag_admin.py:248 | T :259 | F | F | write* | – | deletes category on RAG ("删除类操作不可逆" rag_admin.py:5) | no |
| rag_delete_document | rag_admin.py:279 | T :292 | F | F | write* | – | deletes document on RAG | no (server-side archive not verified) |
| publish_page | publish_page.py:137 | T :150 "跟随写档策略（不钉死）" | F | F | write* | approval_preview :165 | copies ~/AgentPages/*.html (≤2MB) into new random dir under configured web root ⇒ PUBLIC link (publish_page.py:1-17) | no unpublish/expiry (DEFERRED.md:364-365) |

### Pinned (write=auto cannot clear; card under every policy when the tool asks) — 7 class-pinned
| run_shell_command | shell_exec.py:789 | F static :820 | T :824 | F | write* static; effect_for :877-882 read iff `_is_readonly` | needs_approval :872-875 `not _is_readonly(...)` | anything the user can do via /bin/zsh -c; read-only commands run with credential vars stripped | no |
| schedule_create | schedule_manage.py:51 | T :61 | T :63 | F | write* | – | persists a recurring unattended task | yes: schedule_delete (store.delete schedule/store.py:234) |
| schedule_update | schedule_manage.py:95 | T :103 | T :105 | F | write* | – | edits a task | no previous version kept |
| schedule_delete | schedule_manage.py:135 | T :143 | T :144 | F | write* | – | deletes a task | no |
| register_api_tool | register_tools.py:23 | T :74 | T :76 | F | write* | – | writes to pending registration queue only; 2nd gate = settings confirm (register_tools.py:4-11) | yes (reject in queue) |
| register_skill | register_tools.py:129 | T :157 | T :158 | F | write* | – | same pending queue | yes |
| send_email | send_email.py:123 | T :139 | T :141 | T :143 | write* | approval_preview :158; validate :154 | SMTP send to the single registered contact (send_email.py:12-15) | no (irreversible) |

### Dynamic API tools (api_tool_factory.py:131 `_ApiCore`, synthesised :239)
- :160-165: `ra = decl.get("requires_approval")`; `requires_approval = bool(ra) if ra is not None else method in _MUTATING`
  (_MUTATING = {POST,PUT,PATCH,DELETE} :53); `approval_pinned = ra is not None`; `is_read_only`/`is_concurrency_safe` = GET/HEAD;
  `effect = "read" if GET/HEAD else "write"`. Changes: arbitrary HTTP request to declared endpoint (GET params in query string; mutating in JSON body; api_tool_factory.py:33-34). Undo: no.
- UI tri-state: ApiToolsPanelView.swift:53 `var approval = "default" // default | require | skip`, :144 → requires_approval nil/true/false; :533-534 labels.

### Meta tools (orchestrator.py:277) — never gated, session state only → level 1.

Counts: 18 read + 44 write = 62 classes (test_approval_policy.py:38-61). build76 plan:490 says "18 read / 42 write" (before send_email/publish_page).

## B. Policy machinery
- approval_policy.py:25-27 `MODES = ("auto","default","ask")`, `CLASSES = ("read","write")`, `FILENAME = "approval_policy.json"`.
- :30-33 frozen dataclass `ApprovalPolicy(read="default", write="default")`; :41-45 `__getitem__` only read/write else KeyError.
- :51 `DEFAULT = ApprovalPolicy()`; :54 `ASK_ALL = ApprovalPolicy(read="ask", write="ask")` (corrupt file).
- :57-70 `validate(patch, base)`: non-dict / unknown key / bad mode ⇒ ValueError, no partial accept; merge onto base.
- :80-93 `load`: missing ⇒ DEFAULT; unreadable/corrupt ⇒ ASK_ALL. :96-113 `save` atomic, 0600. :144-153 `update` validate→save→swap.
- registry.py:205-234 `approval_required(name, arguments, policy)`:
    tool None ⇒ True (:214-215); pinned = `getattr(tool,"approval_pinned",False) is True` (:217);
    `if pinned and self.requires_approval(name, arguments): return True` (:221-222);
    `mode = policy[self.effect_of(name, arguments)]` (:224); auto⇒False (:228), ask⇒True (:230),
    default⇒`self.requires_approval(name, arguments)` (:232-233); anything else ⇒ True (:234).
- requires_approval (registry.py:178-190): unknown name ⇒ False (!), hook exception ⇒ True.
- is_card_only registry.py:352-358 (`is True`; exception ⇒ True).
- Orchestrator gate: orchestrator.py:1913-1942 `_policy = self._approval_policy_for(journal)`; `approval_needed = [... _gate_requires_approval(...)]`;
  card_only + no preview ⇒ not executed, not carded, error to model (:1923-1940). `_gate_requires_approval` :2336-2343 — unregistered names skip gate.
  Orchestrator-initiated cloud consult also gated: :1453-1455, :2096-2098.
- `_approval_policy_for` :2307-2314: `if turn_origin != "chat": return approval_policy.DEFAULT` else `approval_policy.current()`.
- `_suspend_for_approval` :1062-1089 stores `pending_card_meta` [{on_card, preview, card_only}]; `_pending_entry` :1091-1100 adds `preview`, `card_only: True`.
- `_recheck_approved_batch` :2847-2886: B2 off-card call that now needs approval ⇒ held (not executed); B3 on-card call with preview ⇒ recompute preview, mismatch ⇒ held; card_meta missing ⇒ all treated off-card (fail-closed).
- card_ack: turn_runner.py:30-33 reason `card_confirmation_required`; :658-661 `if approve and not card_ack and self._batch_card_only(session): raise TurnConflict(...)` (deny unaffected); :665-679 `_batch_card_only` = stored meta OR live registry (exception ⇒ True).
  routes.py:1393-1407 passes body.card_ack; 409 with message. schemas.py:190-192 `card_ack: bool = Field(default=False, strict=True)`.
- Scheduled runs: schedule/runner.py:11-13 "run_turn 返回 pending_approval 时立即以 approved=False 决议"; preamble :136-137 tells model approvals auto-DENIED;
  :241-261 emits awaiting_approval + approval_autodeny, resume_after_approval(approved=False); `_MAX_AUTO_DENIES = 3` (:26) ⇒ abort.
  Policy in unattended turns = DEFAULT (tool's own requires_approval), not stored policy.
- Push dispatcher.py:211-222: origin schedule ⇒ `_alert("approval_autodenied")` (no actions); else `_alert("approval", ... card_only=any(...))`;
  :254-261 `if not ctx.get("card_only"): aps["category"] = "APPROVAL"`, time-sensitive, TTL approval_ttl; :290-295 body tail "（请在 app 的审批卡上确认）"; pref keys :236-237.
- Other consumers of the tool's OWN requires_approval (not policy): core/retrieval_evidence.py:56-58 (shell delivery = requires_approval), DELIVERY_TOOLS :19-27; PROTOCOL.md:682 "C4 检索证据护栏继续读工具自身的 requires_approval".
  is_read_only consumers: orchestrator.py:138-145 `_is_local_mutation`, :1847, :2636, :2793.

### (effect, own requires_approval, pinned, mode) ⇒ result (interactive turn)
- unknown name to gate ⇒ no card, "No tool named" error (orchestrator :2340-2342); registry.approval_required alone ⇒ True.
- pinned ∧ needs_approval(args) ⇒ CARD under every mode (shell mutating, schedule_*, register_*, send_email, API decl with explicit requires_approval:true, cloud_consult when require_approval=true).
- pinned ∧ not needs_approval (shell read-only cmd; API decl explicit false) ⇒ falls to mode for its effect.
- mode auto ⇒ NO CARD; ask ⇒ CARD; default ⇒ CARD iff needs_approval(args).
  Matrix pinned by test_approval_policy.py:89-108 (12 rows).
- card_only (send_email): card shown only in app; push has no actions; approve w/o card_ack ⇒ 409; preview missing ⇒ refused before card.
- Scheduled/unattended (turn_origin != chat): mode forced to default ⇒ any call whose needs_approval is True ⇒ AUTO-DENIED (no card, push "approval_autodenied"); others run.
- Nothing is ever "refused by policy" except: card_only w/o preview (refused to model), off-card recheck/preview-mismatch (held), unattended (auto-deny).

## C. Protocol + clients
- PROTOCOL.md:94 awaiting_approval payload `{pending_tools: [{name, arguments, preview?, card_only?}]}`.
- PROTOCOL.md:400-407 expected_approval_seq; :409-418 "仅卡片批准" (card_ack, 409 card_confirmation_required, push without category, preview missing ⇒ no card, off-card re-gate).
- PROTOCOL.md:654-682 §2.11: :656 `effect ∈ read | write(缺省 write,宁严勿宽)`; :658-659 modes auto/default/ask, both default;
  :661-666 three hard rules: (1) 钉死 — API decl explicit requires_approval, cloud.require_approval, shell mutating cmds, schedule create/update/delete, API tool & skill registration, send_email "auto 不得越过(ask 仍可更严)"; (2) 无人值守 — turn_origin != chat 按 default; (3) 损坏即收紧 — corrupt ⇒ ask/ask;
  :671-675 GET/PATCH shapes; :677-679 paired devices may PATCH; :681-682 unaffected surfaces.
- Backend routes: routes.py:94 route table entry; :176-180 `_approval_policy_payload` = {read, write, tools: tool_effects(), dynamic}; :183-186 GET; :189-206 PATCH (require_owner_or_paired; 422/503; log line).
  schemas.py:143-151 `ApprovalPolicyResponse{read: str, write: str, tools: Dict[str,str], dynamic: List[str]}`; :141 tools list includes requires_approval/effect;
  registry.list_tools :390-404 (`requires_approval`, `effect`), static_effect :406-409, tool_effects :416-418, dynamic_effect_tools :411-414.
- Swift:
  - AppSettings.swift:176-183 `approvalPolicyRead/Write` (UserDefaults "approval.policy.read/write"); :232-236 local literal set `["auto","default","ask"]` (must stay local: AppSettings compiled standalone, build76 plan:536-538).
  - Models.swift:760-772 `struct ApprovalPolicy { static let modes = ["auto","default","ask"]; read; write; tools; dynamic }`, `ApprovalPolicyPatch{read?, write?}`; :80-93 `PendingTool.preview`, `cardOnly` ("card_only"); :355/:516 requiresApproval fields (tool info / API tool).
  - AgentClient.swift:840-846 GET/PATCH; :197-207 submitApproval(cardAck) → `card_ack: cardAck ? true : nil`; :319-322 ApprovalBody.
  - SettingsView.swift:708-799 `ApprovalPolicySection` (enum PolicyClass {read, write} :716; two Pickers :720-723; footer :739-741; modeOptions :747-751 tags auto/default/ask). Placement: macOS "权限" tab :181; iOS/else branch "审批策略" section :96.
  - L10n.swift:846-853 keys 权限/审批策略/读取 / 检索类/写入 / 删除类/自动放行/按工具默认/每次询问/正在读取…; :858 footer (omits send_email, schedule_delete, register_skill, cloud_consult — DEFERRED.md:387); :712 "轻点卡片进 App 允许"; :1011 card-only message.
  - ApprovalCard.swift:110 view; preview rows :165-181, previewLabel :230; buttons :280-300 (no level shown).
  - AgentStore.swift:1307-1328 decideApproval → `cardAck: true`; :2322 `cardOnly: item.hasCardOnlyTool()` (ProtocolModels.swift:116-122).
  - PushManager.swift:18-20 ids APPROVAL/APPROVE_ACTION/DENY_ACTION; :73-80 category registration; :202-226 postLocal (macOS local banners; `categoryId = cardOnly ? nil : approvalCategoryId`); :261-283 decideRemote (never card_ack; 409 message).
  - LiveActivity/ApprovalIntents.swift:1,13,56 iOS-only `DenyApprovalIntent` (deny only, `"approve": false`); Widgets/MacAgentWidgets.swift:144-146, 219-221 deny buttons only.
  - InspectorView.swift:370 badge on tool.requiresApproval; ApiToolsPanelView.swift:53,144,533-534 API tool approval tri-state.
  - iOS vs macOS: iOS gets APNs remote banners + Live Activity deny; macOS posts local notifications (PushManager.swift:200-201 "iOS 不走本函数"); settings placement differs.
- Web frontend: api/agent.ts:109-116 submitApproval sends no card_ack (DEFERRED.md:366-367); types/agent-api.ts:178-179 `requires_approval: boolean` (no effect); no policy editor found.

## D. Tests / fixtures pinning current behaviour
backend/tests/test_approval_policy.py (functions, no test classes):
- :38-61 READ_TOOLS (18) / WRITE_TOOLS (44) tables; :62 DYNAMIC_TOOLS={"run_shell_command"}; :66-67 PINNED_TOOLS = shell, schedule_create/update/delete, register_api_tool, register_skill, send_email.
- :89-108 MATRIX 12 rows (effect × own × mode); :111 ask/auto override; :119 unknown ⇒ always approve; :124 default == requires_approval; :133 effect_of fails to write; :148 key/mode validation.
- :157-202 shell per-command effect, pin keeps mutating asking under write=auto, read-only follows read knob.
- :228 tables disjoint; :233-244 every shipped class's effect == table, dynamic set, pinned set (exact equality); :247-260 GATE_TOOLS ask under all 9 policies; :263 real registry effects valid.
- :285 API effect follows method; :311 explicit API requires_approval pinned; :317 pin forces only when tool asks.
- :334-384 persistence (missing⇒default, corrupt/unreadable⇒ask, 0600 atomic, lazy load, validate merge).
- :418-488 routes (GET shape, PATCH persists live, 422, corrupt base, 503, auth, tools listing has effect); :788-856 paired-device PATCH, owner_or_paired.
- :519-655 orchestrator gate follows policy; unattended = pure default; scheduled auto-deny regardless of stored auto/ask; read=ask still runs read tools in schedule.
- :672-766 flaky hooks, orchestrator-initiated consult follows policy/classified write, hallucinated name.
Other: test_send_email.py:114 (asks under every policy), :718 (409 w/o card_ack), :742 (deny w/o ack), :759 (no ack needed w/o card_only), :683 push text;
test_publish_page.py:301 (follows write policy, not pinned); test_shell_exec_approval.py:34-264 (read-only classifier); test_desktop_tools.py:117 open_path matrix;
test_api_tool_factory.py:87,93; run_build78_mutations.py:62-316 (P-M1…P-M16 mutants on registry/policy/orchestrator/routes/shell/schedule).
protocol/fixtures: 002/005/006/009/010/011/012/016 events carry awaiting_approval; NONE carries `card_only` or approval `preview` (DEFERRED.md:368-369).
apple-app/Tests/approval_binding_test.swift: argument display escaping (:36-81), envelope identity capture (:101-116), request body approve/expected_turn_id/expected_approval_seq/card_ack==true (:122-126), legacy caller no card_ack (:132), retry after failure (:152).
backend/tests/test_model_visible_text.py:50 `BUDGET = 12450` (sum of real-tokenizer tokens of full tool declarations, gemma4 & qwen35); :51 `EXPECTED_DECLS = 58` = deterministic tool surface from scripts/tool_token_audit.py collect_schemas (:60-90: all tool classes except rag_admin module, plus meta update_plan/complete_step/remember; get_tool_schema excluded) = 55 + 3; :115 BUDGET_CATALOG = 4590; snapshot data/model_visible_text.snap. Affected only if descriptions/schemas change (e.g. adding level wording to tool descriptions).

## E. Undo today
- write_file `.bak`: file_edit.py:11 "覆盖已有文件前自动备份 path.bak", :342-345 `shutil.copy2(p, p + ".bak")`. Single generation.
- trash_file → macOS Trash: file_manage.py:3-4 "进的是废纸篓不是 rm，用户可恢复"; :111 "保留 Finder「放回原处」"; result URL discarded :117.
- move/copy refuse overwrite: file_manage.py:6, :20-29. No manifest anywhere (grep "manifest" in mcp/tools, publish: 0 hits besides api factory).
- rag_insert replace archives raw: rag_admin.py:149-151 (service side). rag_mark_stale reversible :324.
- schedule_create ↔ schedule_delete; register_* pending queue reject.
- Turn delete/rollback never undoes world effects: turn_runner.py:851 "终态只投影现有账本，不影响模型上下文回滚或撤销外部副作用"; frontend api/agent.ts:286 "completed external effects are not undone".
- No unpublish (DEFERRED.md:364; DEFERRED.md:375 (uncommitted) lists `unpublish_page` as being started).
- No undo for: edit_file, memory_write overwrite, calendar/reminder add, AX actions, clipboard, applescript, shell, send_email, cloud_consult, rag deletes, API tools.

## F. Design history
- docs/plans/2026-10-25-iphone-multi-device-build76.md:466-500 (§16.2 Contract P: effect read|write, default=build-77 behaviour, three hard rules), :514-520 (review: 3 Major on policy — math sandbox, API explicit approval, cloud consult bypassed by auto), :522-527 (residuals incl. read=auto web_read exfil), :547-559 (§16.6 M1: write=auto broke shell secret isolation ⇒ shell pinned), :561-564 (build 79: schedule_delete/register_skill pinned too).
- docs/plans/2026-10-30-next-wave.md:32-38,125 (policy to iPhone, paired-device PATCH, user decision 10-30).
- docs/plans/2026-11-10-build85-demo-hardening.md:177-187 (send_email pinned + card_only; publish_page follows write, not pinned), :261-277 (uncommitted §6.9: SR-M2 write=auto lets model rewrite mail whitelist; X-a write=auto ⇒ arbitrary code via ~/.zshenv; X-b file_extract reads secrets).
- docs/plans/2026-10-30-computer-use-design.md:48-52,227,287 (planned ui_actions pinned + per-batch risk; approval-policy ui_apps_allow/deny).
- DEFERRED.md:71-116 §1.5 (unattended = auto-deny on purpose; push "approval_autodenied" not an interactive card, "那是撒谎 UI"); :265-298 §6 (AX write tools lack effect); :354-371 §11; :373-389 §12 (uncommitted; :376 "审批三级化（方案讨论中）", :387 footer).
