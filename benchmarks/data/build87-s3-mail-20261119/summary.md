# 工具选择评测 · RedHatAI/Qwen3.8-27B-INT4（qwen35，remote）

- 任务 5 条 × reps 3，应有 15 行，实写 15 行（驱动异常 / 超时 0 行，不进判分分母）；生成 19 次
- 文本版本 `a64384dc3e1c`、驱动代码 `8b9e30623c24`、任务文件 `c11721eec452`；固定前缀 6240 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `send_email` | tool | 15 | 4/15 | 4/4 | 4/4 | 4/15 | 27% | 4/15 | 0/15 | 0 | 0 | 0 |
| **overall** |  | 15 | 4/15 | 4/4 | 4/4 | 4/15 | 27% | 4/15 | 0/15 | 0 | 0 | 0 |

## 未通过的运行（前 40 条）

- `s3.ja.1` r1：wrong_choice:rag_search
- `s3.ja.1` r2：wrong_choice:rag_search
- `s3.ja.2` r2：wrong_choice:rag_search
- `s3.ja.3` r0：wrong_choice:rag_search
- `s3.ja.3` r1：wrong_choice:rag_search
- `s3.ja.3` r2：wrong_choice:rag_search
- `s3.zh.1` r0：wrong_choice:rag_search
- `s3.zh.1` r1：wrong_choice:rag_search
- `s3.en.1` r0：wrong_choice:rag_search
- `s3.en.1` r1：wrong_choice:rag_search
- `s3.en.1` r2：wrong_choice:rag_search

## 选错时选了什么（第一条实质调用的分布）

- `send_email`（11/15 次选错）：rag_search ×11
