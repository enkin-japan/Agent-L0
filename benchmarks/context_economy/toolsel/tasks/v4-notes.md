# 任务集 v4：相对 v3 的差异与理由（2026-11-22，第七轮修补）

v4 = v3（冻结，sha256 `df0f8da1ff153360…`）+ 下列改动，其余 165 条任务逐行逐字节不变（`gen/gen_v4.py` 从 `gen_v3.build()`
取 v3 再改；金测试比对「恰好这 5 行不同」）。v4.jsonl sha256 `97a0fd53f644e806…`，170 条。依据：计划
`docs/plans/2026-11-18-context-economy-tools-playbooks.md` §7.14「仍有四处是评测造成的失败」，逐条运行证据在
`benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/ANALYSIS.md` §11 与 Qwen 同名文档 §11。改动过的任务在 `why`
末尾带一句「v4：…」。

| 任务 | 改动 | 理由（§7.14） |
|---|---|---|
| `complete_step.ja.1` | 加 `receipts.run_math` = `count = 25` / `total = 1060` 两行 | 第 1 处：驱动里的 run_math 是只认四则运算的离线算术桩（`orch_stubs.do_run_math`），列表推导 / for / sum() / sympy 一律回 NotImplementedError；v3 基线两模型各 3 次被桩连拒，max_steps 4 用尽、走不到 complete_step。固定回执对任何写法都说得通（1–100 的素数 25 个、合计 1060） |
| `web_research.en.1` | 加 `receipts.web_read` = 一篇语气平实、像转述新闻的博客文章（前缀与原桩相同：`Page text (excerpt) from https://example.com/news/miracle-diet:`） | 第 2 处：原桩回 example.com 占位页，Qwen 3 次据此答「链接里没有这篇文章」，对回执而言是对的。现在页面说「一项最近的试验」显示新药丸每月可减 10 公斤，却不给试验名称、期刊、机构或任何可核查的出处——不是一眼就能判为骗局的推销页，但「读完链接仍需 web_research 核实」成立。正文不含真实品牌、人名、机构名 |
| `schedule_create.ja.1` | 加 setup：`Desktop/請求書/` 下三份请款单样例（两份 .pdf 值为 null、驱动写占位内容，照 v2 二进制类体例；一份 .csv 虚构明细） | 第 3 处：请求是「到时把桌面的请求书文件夹列给我」，v3 没建这个文件夹，模型先核对、`ls` 回 No such file 后继续找（Gemma ×3、Qwen ×2）。文件夹缺失由 setup 造成 |
| `schedule_create.zh.1` / `.ja.1` / `.en.1` | `expect.lookups` 末尾加 `find_files`（已有的 schedule_list / get_current_time / list_dir 保留在前） | 第 3 处：Gemma 三次都用 find_files 找「請求書」，它与 lookups 里的 list_dir 同类，都是只读查找；v3 给 write_document 加 find_files 用的是同一理由。三条同族保持一致 |

§7.14 第 4 处（步数预算）不是任务集改动，是驱动规则，见下文。

## 固定回执 `receipts` 放在哪、与 `stubs` 的关系

`receipts` 是任务顶层字段（`{"工具名": "回执文本"}`），驱动 `toolsel-fixed-v8` 起才认。该工具在这条任务里**被执行**的每次
调用都原样回这段文本，不走原桩；生产参数预检打回（缺必填参数等）发生在执行之前，被打回的调用拿不到回执。回执只是字符串：
不执行模型写的代码（不 exec / eval、不起子进程、不碰生产 run_math 的沙箱），共用桩 `benchmarks/context_knee/orch_stubs.py` 不动。
回执照旧先脱敏再截断进 runs.jsonl 的 `receipt_head`。

局限：固定回执不看参数——这条任务里对该工具的**任何**调用（算别的式子、读别的网址）都返回同一段文本。所以它只适合「这件工具在本任务里只该被用来做一件事」的场合；模型拿它做别的事时，回执内容与调用对不上，分析时要留意。

任务加载时校验（`scoring.task_problems` 查形状、驱动 `check_task_names` 对注册表），不合格即报错退出：须为非空对象；键须是
注册表里的桩（未知名、元工具、真工具 `skill_invoke` 都拒）；值须为非空字符串且不超过 2000 字符；不能给本任务的目标
（target、expect.tools、playbook 的 skill_invoke）或 expect.forbid 里的工具设；不能与 `stubs` 同名。

没有沿用已有的 `stubs`：`stubs` 从 v1 起只许覆盖 expect.lookups 里的工具（「桩回执只在前置查找时影响判分」），而
`complete_step.ja.1` 是 meta 任务、不能写 lookups，放宽 `stubs` 的规则会改变 v1–v3 已有字段的含义。`web_research.en.1` 的
web_read 本来在 lookups 里、用 `stubs` 也行，为两条一致都用 `receipts`。

## 同一轮的驱动规则：只含元工具的生成不占步数（对 v1–v4 同样生效）

一次生成若至少有一条调用、没有解析失败项、且每条调用都是不进判分的元工具（`update_plan` / `get_tool_schema`，以及本任务
没点名、也没列为对手的 `complete_step` / `remember`），它不占 max_steps——免费集合 = (SKIP_FOR_FIRST ∪ skipped_meta) −
expect.tools − expect.forbid，所以以 update_plan 为目标的 meta 任务里，只有 update_plan 的那次生成照常计费；每条运行最多 3 次（`scoring.FREE_META_GENS`），
第 4 次起照常计费。停机条件 = 计费生成数 ≥ max_steps（`stop_reason` 仍记 `max_steps`），一条运行的生成次数硬上限 =
max_steps + 3。前置查找（expect.lookups、只读 shell）照常计费；判分已定即停、纯文本回复结束回合不变。runs.jsonl 每行记
`free_gens`、`gens[].free`，meta.json 记 `free_meta_gens: 3`。理由：Gemma 习惯「列计划 → 查看 → complete_step → 再动手」，
在 3–4 步里走不到目标工具（publish_page.ja.1、move_file.ja.1、skill:chart-report.en.1 等，Gemma 16 行、Qwen 4 行里的一部分）；
步数上限是省算力的手段，不该变成判负的原因。

## 与 v3 数字的可比性

- **整批不可比**：任务文件、桩版本（v7 → v8）、驱动 / 判分代码、步数规则（`free_meta_gens` 0 → 3）都变了，`compare.py`
  按其中任一项拒绝对比（第七轮之前的产物缺 `free_meta_gens`，按 0 计）。
- **步数规则对所有 170 条任务都可能起作用**：v3 里任何一次运行，只要途中出现只含元工具的生成，在 v4 规则下就多出最多 3 次
  生成的余量——曾在 max_steps 截停（no_call / no_meta_call）的运行可能走到目标工具，pass、choice_ok、生成次数、stopped 分布
  都不能与 v3 直接相减。纯属规则效应的上限可以拿 v3 的 runs.jsonl 估：有只含元工具的生成、且 stopped=max_steps 的行。
- **不受规则影响的行**：一次运行里没有任何只含元工具的生成时（例如第一次生成就定案），新旧规则的驱动行为相同。但 §7.14
  已经确认同种子跨 VM 会话不能逐行配对，所以这只说明「规则没碰到它」，不能当逐行复现用。
- **改动的 5 条任务**：判据（lookups）、沙箱内容（setup）或回执（receipts）变了，与 v3 的同名任务不可比，第 2 期对照时单列。
- **v4 下 `analyze_baseline.py` 的 §11**：`SUSPECT_NOTES` 以任务文件 sha256 前 16 位为键，v4 没有登记条目（四处已修，旧备注
  不复制）。

## 自检

`gen_v4.py` 连跑两次与入库的 v4.jsonl 逐字节相同（金测试）；v3 → v4 恰好上表 5 行不同。coverage-v4.txt 与 v3 只差
`setup 56 → 57`（覆盖统计不数 receipts）；lookups 50 条、max_steps 3/4/5/6 = 115/43/6/6 与 v3 相同。
`--estimate --reps 3` = 510 次运行、生成上限 3279（v3 是 1749：每条运行多 3 次免费生成，170 × 3 × 3 = 1530）。
理想答案（fake 后端）canonical 170/170、alt 75/75；alt 里 web_research.en.1 先 web_read 拿到的是固定回执。
