# 第 2 期第二批：token 账（base / r2 / s1）

取数同第一批（`../phase2-batch1/token-delta.md` 的口径说明）：`benchmarks/context_economy/ledger.py`（工具清单、生产形
skill_invoke、catalog 披露都经 `backend/scripts/tool_token_audit.py` 取，渲染 gemma4 DSL / qwen35 JSON，计数 HF
`AutoTokenizer.encode`，`add_special_tokens=False`；只载 `backend/models/` 下两家分词器，不载权重、不联网）。
三个状态分别在 `base`、`r2`、`s1` 三棵树里跑；主检出也跑了一遍，数字与 `base` 树逐件相同（脚本断言）。

```sh
# 在每棵树根下：
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 backend/.venv/bin/python benchmarks/context_economy/ledger.py --out <账目录>/<状态>
python3 benchmarks/context_economy/patches/phase2-batch2/mk_token_delta2.py <账目录> <输出.md>   # 账目录下需有 base r2 s1（可另有 main）
```

口径：「每轮固定成本」= 目录模式下每轮请求都在的部分（system + 元工具与 core 完整声明 + 其余工具目录行 + get_tool_schema
+ 包裹 + 合成环境块 + 模板骨架），取 ledger 的「整段前缀实测（catalog）」一次 encode。
「full」口径是全部 59 件完整声明，与 core 清单无关，所以 s1 那列在 full 口径下与 r2 相同。

可加性核对：ledger 的「模板骨架」行是差值（整段前缀 − 其余各件），所以单个状态里「A 合计 = 整段前缀」恒真，不算核对。
脚本做的是能失败的那一种：骨架只取 base 的值（只含 BOS / 轮头 / 收口等模板文本，补丁不碰它），对 r2、s1 断言
「其余 A 级各件之和 + base 骨架 = 该状态整段前缀一次 encode」，两家分词器都成立。补丁若引起跨件边界的分词合并，
或有改动没落进任何一件，这里会差几个 token 而失败（人为给 r2 的 edit_file 加 1 token，断言即报错）。
base 自身的骨架仍是差值，没有独立核对。

要点：
- r2 实测每轮省 gemma4 71 / qwen35 64 token（定稿预估约 110）。其中 remember 省 15 / 14，系统提示词 Presentations 一条只省 5 / 4。
- s1 的 `memory_write` 从完整声明（458 / 458）变成一行目录（21 / 20），每轮再省 437 / 438。它的完整声明本身不变，
  但只在立了任务的轮次才可能被词法路由选中、整件进前缀；不立计划的聊天轮不路由，模型只看到一行目录
  （写长期笔记的典型场景正是这种轮次，定稿 §4 第 6 条）。
- `file_extract` 的错名修正（`search_files` → `find_files`）在两家分词器上 token 数都不变；它只改文本哈希与路由语料。

## 合计

| 件 | 分词器 | base | r2 | s1（= r2 + s1.patch） | 累计差 |
|---|---|---:|---:|---:|---:|
| 每轮固定成本（目录模式；A 级合计 = 整段前缀实测 catalog） | gemma4 | 5885 | 5814 (-71) | 5377 (-437) | -508 |
| 每轮固定成本（目录模式；A 级合计 = 整段前缀实测 catalog） | qwen35 | 5879 | 5815 (-64) | 5377 (-438) | -502 |
| catalog 逐件声明之和（60 件） | gemma4 | 4384 | 4318 (-66) | 3881 (-437) | -503 |
| catalog 逐件声明之和（60 件） | qwen35 | 4348 | 4288 (-60) | 3850 (-438) | -498 |
| full 逐件声明之和（59 件） | gemma4 | 12183 | 12117 (-66) | 12117 (+0) | -66 |
| full 逐件声明之和（59 件） | qwen35 | 12299 | 12239 (-60) | 12239 (+0) | -60 |
| 整段前缀实测（full） | gemma4 | 13682 | 13611 (-71) | 13611 (+0) | -71 |
| 整段前缀实测（full） | qwen35 | 13829 | 13765 (-64) | 13765 (+0) | -64 |

## 逐件：每轮在场的形态（A 形态：core / 元工具 = 完整声明，其余 = 一行目录）

| 件 | 分词器 | base | r2 | s1（= r2 + s1.patch） | 累计差 |
|---|---|---:|---:|---:|---:|
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段；§2 Presentations） | gemma4 | 1302 | 1297 (-5) | 1297 (+0) | -5 |
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段；§2 Presentations） | qwen35 | 1264 | 1260 (-4) | 1260 (+0) | -4 |
| 　其中 Presentations 一条（system_prompt_part） | gemma4 | 107 | 102 (-5) | 102 (+0) | -5 |
| 　其中 Presentations 一条（system_prompt_part） | qwen35 | 102 | 98 (-4) | 98 (+0) | -4 |
| remember（元工具；§1.1） [meta] | gemma4 | 205 | 190 (-15) | 190 (+0) | -15 |
| remember（元工具；§1.1） [meta] | qwen35 | 202 | 188 (-14) | 188 (+0) | -14 |
| edit_file（core；§1.2） [core] | gemma4 | 276 | 247 (-29) | 247 (+0) | -29 |
| edit_file（core；§1.2） [core] | qwen35 | 270 | 245 (-25) | 245 (+0) | -25 |
| write_file（core；§1.3） [core] | gemma4 | 205 | 192 (-13) | 192 (+0) | -13 |
| write_file（core；§1.3） [core] | qwen35 | 208 | 195 (-13) | 195 (+0) | -13 |
| rag_search（core；§1.4） [core] | gemma4 | 315 | 306 (-9) | 306 (+0) | -9 |
| rag_search（core；§1.4） [core] | qwen35 | 307 | 299 (-8) | 299 (+0) | -8 |
| file_extract（非 core；§3 错名） [目录] | gemma4 | 22 | 22 (+0) | 22 (+0) | +0 |
| file_extract（非 core；§3 错名） [目录] | qwen35 | 23 | 23 (+0) | 23 (+0) | +0 |
| memory_write（s1 移出 core） [目录/core] | gemma4 | 458 | 458 (+0) | 21 (-437) | -437 |
| memory_write（s1 移出 core） [目录/core] | qwen35 | 458 | 458 (+0) | 20 (-438) | -438 |

## 逐件：完整声明（full 口径；被路由到或常驻时的整件大小）

| 件 | 分词器 | base | r2 | s1（= r2 + s1.patch） | 累计差 |
|---|---|---:|---:|---:|---:|
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段；§2 Presentations） | gemma4 | 1302 | 1297 (-5) | 1297 (+0) | -5 |
| 系统提示词 DEFAULT_SYSTEM_PROMPT（整段；§2 Presentations） | qwen35 | 1264 | 1260 (-4) | 1260 (+0) | -4 |
| 　其中 Presentations 一条（system_prompt_part） | gemma4 | 107 | 102 (-5) | 102 (+0) | -5 |
| 　其中 Presentations 一条（system_prompt_part） | qwen35 | 102 | 98 (-4) | 98 (+0) | -4 |
| remember（元工具；§1.1） | gemma4 | 205 | 190 (-15) | 190 (+0) | -15 |
| remember（元工具；§1.1） | qwen35 | 202 | 188 (-14) | 188 (+0) | -14 |
| edit_file（core；§1.2） | gemma4 | 276 | 247 (-29) | 247 (+0) | -29 |
| edit_file（core；§1.2） | qwen35 | 270 | 245 (-25) | 245 (+0) | -25 |
| write_file（core；§1.3） | gemma4 | 205 | 192 (-13) | 192 (+0) | -13 |
| write_file（core；§1.3） | qwen35 | 208 | 195 (-13) | 195 (+0) | -13 |
| rag_search（core；§1.4） | gemma4 | 315 | 306 (-9) | 306 (+0) | -9 |
| rag_search（core；§1.4） | qwen35 | 307 | 299 (-8) | 299 (+0) | -8 |
| file_extract（非 core；§3 错名） | gemma4 | 332 | 332 (+0) | 332 (+0) | +0 |
| file_extract（非 core；§3 错名） | qwen35 | 330 | 330 (+0) | 330 (+0) | +0 |
| memory_write（s1 移出 core） | gemma4 | 458 | 458 (+0) | 458 (+0) | +0 |
| memory_write（s1 移出 core） | qwen35 | 458 | 458 (+0) | 458 (+0) | +0 |

未列各件（105 行）三个状态的数字逐件相同：是
