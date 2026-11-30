# 任务集 v5：相对 v4 的差异与理由（2026-11-30，第八轮修补）

v5 = v4（冻结，sha256 `97a0fd53f644e806…`）+ 下列改动，其余 153 条任务逐行逐字节不变（`gen/gen_v5.py` 从 `gen_v4.build()`
取 v4 再改；金测试比对「恰好这 17 行不同、只差 `expect.lookups` 与 `why`」）。170 条。依据：计划
`docs/plans/2026-11-18-context-economy-tools-playbooks.md` §7.22 与侦察记录 `benchmarks/context_economy/phase3-recon-20261130.md`
T3 / T4。改动过的任务在 `why` 末尾带一句「v5：…」。

| 任务 | 改动 | 理由 |
|---|---|---|
| `rag_search.{zh,ja,en}.1`（target 是 rag_search）、`write_document.{zh,ja,en}.1`、`send_email.{zh,en,ja}.1`、`get_location.zh.1`、`skill:deck.{zh,ja,en}.1`、`prompt:goal-ambiguity.{zh,ja,en}.1`（lookups 已含 rag_search），共 16 条 | `expect.lookups` 末尾加 `rag_list_categories`（原有的保留在前；rag_search 三条原来没有 lookups，新建为 `["rag_list_categories"]`） | 驱动 `toolsel-fixed-v9` 起注册表含 rag_admin 7 件（RAG 在线时的生产形态，56 → 63 件）。`rag_search` 声明的 category 说明点名「rag_list_categories shows the current list」，先查类别再检索是声明引导的只读准备动作，不该判成选错。其它 rag_admin 工具（入库、建 / 删类别等）不进任何任务的 lookups：它们有写入，调了就是实质调用 |
| `run_shell_command.en.1` | 只改 `why`：引文「PRIMARY tool… system queries」→「your general-purpose tool when no dedicated tool covers the job (… system queries)」 | 现行 `run_shell_command` 声明已不再自称 PRIMARY tool（`shell_exec.py` 的 description）。`why` 不进模型输入、不进判分（`scoring.TASK_KEYS` 只校验键名，驱动只把 `request` 送给模型），判据不变 |

## 与 v4 数字的可比性

v5 任务集与 v9 驱动同时生效：注册表多 7 件（目录多 7 行、BM25 路由候选多 7 件），16 条任务多一个可跳过的前置查找。
用 v8 驱动 + v4 跑出的批次与 v9 + v5 的批次 `stub_impl` / `code_hashes` / `tasks_sha256` 都不同，`compare.py` 判不可比；
新基线要用 v9 + v5 重跑。判分规则本身没变：`rag_list_categories` 只在 lookups 写了它的任务里跳过（不定案、计入
`lookups_before`）；其它任务里调它是实质调用，照常判选错（与任何不在 lookups 里的工具相同）。v8 及以前它不在注册表，
调它记「unknown tool」、生产回执 `System Error: No tool named 'rag_list_categories' was found in the MCP registry.`。

## v9 桩里 rag_admin 回执的已知简化

rag_admin 7 件的回执是固定文本（`run_toolsel.rag_admin_text`），写入类一律回生产成功路径的形状，**不改**、只记下与生产的差异：
`rag_insert_document` 的 category 不 strip（生产 `rag_admin.py` 与 rag 服务都 strip）；空 document（生产回 System Error）、
空 category 或不存在的类别（生产回 Insert REJECTED 与现有目录；桩对空 category 回「目标分类: 」）、非法类别 id（生产回
Category REJECTED）桩都回成功；`rag_delete_document` / `rag_mark_stale` 不看路径是否命中（生产零命中回教学式提示）。
v5 没有任务以这几件为目标，只影响目标之前的旁路调用（例如 meta 任务里先入库再 remember）。
