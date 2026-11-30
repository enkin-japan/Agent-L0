# 第 2 期第一批：token 账（基线 / M1 / +工具 / +提示词）

取数：`benchmarks/context_economy/ledger.py`（第 0 期逐件账；工具清单、生产形 skill_invoke、catalog 披露都经
`backend/scripts/tool_token_audit.py` 取，渲染 gemma4 DSL / qwen35 JSON，计数 HF `AutoTokenizer.encode`，
`add_special_tokens=False`；只载 `backend/models/` 下两家分词器，不载权重、不联网）。
`tool_token_audit.py` 自己的 `main()` 只有一家分词器（按 model_selection 决议）且只出 gemma4 渲染，给不出两家 × 一轮固定开销，
所以用复用它的 ledger.py。四个状态分别在四棵树里跑，主检出也跑了一遍，与 `base` 树逐字节相同。

```sh
# 在每棵树根（或主检出根）下：
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 backend/.venv/bin/python benchmarks/context_economy/ledger.py --out <账目录>/<状态>
python3 benchmarks/context_economy/patches/phase2-batch1/mk_token_delta.py <账目录> <输出.md>   # 账目录下需有 main base m1 r1t r1p 五份
```

口径说明：「目录模式一轮固定开销」= ledger 的 A 级合计（system + 元工具与 core 完整声明 + 其余目录行 + get_tool_schema
+ 包裹 + 合成环境块 + 模板骨架），与「整段前缀实测（catalog）」一次 encode 相等。ledger.md 里「预算闸打印 / 一致」一列
对照的是脚本里写死的基线值，改动后显示「否」是预期的。另：**基线（base 树与主检出）本身** full 那一行就显示「否」（ledger 12423 / 12536 对写死的 12420 / 12533）——
`ledger.py` 的 `EXPECT_BUDGET` 记的是 11-18 的预算闸打印值，此后主检出的工具文本已变；同一棵 base 树里预算闸实测打印的正是 12423 / 12536。
与本批补丁无关。B 级件只在被路由到时整件出现；deck 剧本正文是 C 级（被调用才出现）。
被改各件里 memory_write / run_shell_command / run_math / rag_search / list_dir 是 core（完整声明每轮都在），update_plan 是元工具。

## 合计

| 件 | 级 | 分词器 | 基线 | M1 | +工具 | +提示词 | 累计差 |
|---|---|---|---:|---:|---:|---:|---:|
| 目录模式一轮固定开销（A 级合计 = 整段前缀实测） | — | gemma4 | 6199 | 6114 (-85) | 5994 (-120) | 5885 (-109) | -314 |
| 目录模式一轮固定开销（A 级合计 = 整段前缀实测） | — | qwen35 | 6188 | 6103 (-85) | 5986 (-117) | 5879 (-107) | -309 |
| catalog 逐件声明之和（60 件） | — | gemma4 | 4564 | 4504 (-60) | 4384 (-120) | 4384 (+0) | -180 |
| catalog 逐件声明之和（60 件） | — | qwen35 | 4526 | 4465 (-61) | 4348 (-117) | 4348 (+0) | -178 |
| full 逐件声明之和（59 件） | — | gemma4 | 12423 | 12303 (-120) | 12183 (-120) | 12183 (+0) | -240 |
| full 逐件声明之和（59 件） | — | qwen35 | 12536 | 12416 (-120) | 12299 (-117) | 12299 (+0) | -237 |
| 整段前缀实测（full） | — | gemma4 | 14056 | 13911 (-145) | 13791 (-120) | 13682 (-109) | -374 |
| 整段前缀实测（full） | — | qwen35 | 14197 | 14053 (-144) | 13936 (-117) | 13829 (-107) | -368 |

## 被改各件

| 件 | 级 | 分词器 | 基线 | M1 | +工具 | +提示词 | 累计差 |
|---|---|---|---:|---:|---:|---:|---:|
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段） | A | gemma4 | 1436 | 1411 (-25) | 1411 (+0) | 1302 (-109) | -134 |
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段） | A | qwen35 | 1395 | 1371 (-24) | 1371 (+0) | 1264 (-107) | -131 |
| memory_write（完整声明，core） | A | gemma4 | 520 | 483 (-37) | 458 (-25) | 458 (+0) | -62 |
| memory_write（完整声明，core） | A | qwen35 | 522 | 484 (-38) | 458 (-26) | 458 (+0) | -64 |
| run_shell_command（完整声明，core） | A | gemma4 | 459 | 459 (+0) | 430 (-29) | 430 (+0) | -29 |
| run_shell_command（完整声明，core） | A | qwen35 | 454 | 454 (+0) | 424 (-30) | 424 (+0) | -30 |
| run_math（完整声明，core） | A | gemma4 | 387 | 380 (-7) | 355 (-25) | 355 (+0) | -32 |
| run_math（完整声明，core） | A | qwen35 | 383 | 376 (-7) | 352 (-24) | 352 (+0) | -31 |
| rag_search（完整声明，core） | A | gemma4 | 361 | 356 (-5) | 315 (-41) | 315 (+0) | -46 |
| rag_search（完整声明，core） | A | qwen35 | 349 | 344 (-5) | 307 (-37) | 307 (+0) | -42 |
| list_dir（完整声明，core；M1 A13） | A | gemma4 | 137 | 134 (-3) | 134 (+0) | 134 (+0) | -3 |
| list_dir（完整声明，core；M1 A13） | A | qwen35 | 137 | 134 (-3) | 134 (+0) | 134 (+0) | -3 |
| update_plan（元工具；M1 A11） | A | gemma4 | 315 | 307 (-8) | 307 (+0) | 307 (+0) | -8 |
| update_plan（元工具；M1 A11） | A | qwen35 | 307 | 299 (-8) | 299 (+0) | 299 (+0) | -8 |
| render_chart（完整声明；M1 B2、B11） | B | gemma4 | 502 | 473 (-29) | 473 (+0) | 473 (+0) | -29 |
| render_chart（完整声明；M1 B2、B11） | B | qwen35 | 509 | 480 (-29) | 480 (+0) | 480 (+0) | -29 |
| code_explore（完整声明；M1 B7） | B | gemma4 | 299 | 282 (-17) | 282 (+0) | 282 (+0) | -17 |
| code_explore（完整声明；M1 B7） | B | qwen35 | 297 | 280 (-17) | 280 (+0) | 280 (+0) | -17 |
| schedule_update（完整声明；M1 B9） | B | gemma4 | 322 | 308 (-14) | 308 (+0) | 308 (+0) | -14 |
| schedule_update（完整声明；M1 B9） | B | qwen35 | 323 | 310 (-13) | 310 (+0) | 310 (+0) | -13 |
| deck 剧本正文（skills/deck.md；M1 P4） | C | gemma4 | 516 | 499 (-17) | 499 (+0) | 499 (+0) | -17 |
| deck 剧本正文（skills/deck.md；M1 P4） | C | qwen35 | 505 | 487 (-18) | 487 (+0) | 487 (+0) | -18 |
