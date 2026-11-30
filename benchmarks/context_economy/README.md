# context_economy：工具 / 剧本上下文精简的逐件 token 账

计划：`docs/plans/2026-11-18-context-economy-tools-playbooks.md`（第 0 期基线；之后每批精简都重跑做前后对照）。

## 怎么跑

仓库根目录下，干净 shell 即可（只载两家分词器，不载权重、不联网、不起服务）：

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 backend/.venv/bin/python \
    benchmarks/context_economy/ledger.py --out benchmarks/context_economy/<批次目录>
```

输出 `<批次目录>/ledger.csv`（逐件一行）与 `ledger.md`（合计、A/B 排序表、剧本、套话、重复句）。
终端会打印 full / catalog 两个口径的逐件声明之和，应与
`cd backend && PYTHONUNBUFFERED=1 .venv/bin/python -m pytest tests/test_model_visible_text.py -q -s`
打印的 `[budget]` 行一致（脚本不存预期值、不判一致，两边数字要人工对照；
精简后数字变小是预期的）。

依赖：`backend/models/gemma-4-31b-it-4bit/` 与 `backend/models/Qwen3.8-27B-4bit/` 里的 tokenizer 文件。

## 口径

- 取数复用 `backend/scripts/tool_token_audit.py`（与预算闸同一实现：密封构造、生产形 skill_invoke、
  排除 rag_admin 与动态 api_tools）；core 清单取 `config.yaml` `agent.tool_routing.core`。
- 计数 = HF `tokenizer.encode(text, add_special_tokens=False)`；与预算闸用的 llguidance `tokenize_str`
  在 59 件声明上逐件相等（2026-11-18 核对）。
- 频率分级：A = catalog 模式每轮都在（system 提示词、元工具与 core 完整声明、其余工具目录行、
  get_tool_schema、声明块包裹、环境块、模板骨架）；A? = 有条件常驻、不计入 A 合计（笔记索引外壳、任务状态块
  外壳）；B = 非 core 工具完整声明（被路由到才出现）；C = 被调用才出现（剧本正文、工具结果套话）。
- CSV 列：`g4_A` / `q35_A` 是该件对 A 合计的贡献（core / 元工具 = 完整声明；`level=B` 的工具 = 目录行）；
  `*_desc`、`*_params`、`*_param_desc` 是差分值（完整声明减去去掉该部分后的声明）。
- 合成值：日期固定 2026-11-18；环境块静态三行（OS / 时区 / locale）是格式正确的样例值，不读本机；
  截断中缝的载荷与落盘路径是合成的。page 剧本只量仓库副本 `docs/plans/demo-20261111/page.md`，
  数据目录里装的那份不读。

## 批次

- `baseline-20261118/`：**build 87 波改动未提交时的工作树状态**（含 S3 已定稿的三处模型可见文本改动；
  HEAD ad6709a4 + 约 48 个未提交改动）。build 87 定稿提交后要重量一次，以那次为精简前的正式基线。
