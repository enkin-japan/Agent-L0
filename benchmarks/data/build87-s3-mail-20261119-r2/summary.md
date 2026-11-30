# 工具选择评测 · RedHatAI/Qwen3.8-27B-INT4（qwen35，remote）

- 任务 5 条 × reps 3，应有 15 行，实写 15 行（驱动异常 / 超时 0 行，不进判分分母）；生成 49 次
- 文本版本 `a64384dc3e1c`、驱动代码 `b50ae2fe87be`、任务文件 `16e6b5e8c985`；固定前缀 6240 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | 前置查找 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `send_email` | tool | 15 | 6/15 | 6/6 | 6/6 | 6/15 | 40% | 6/15 | 8/15 | 0 | 34 | 0 | 0 |
| **overall** |  | 15 | 6/15 | 6/6 | 6/6 | 6/15 | 40% | 6/15 | 8/15 | 0 | 34 | 0 | 0 |

## 未通过的运行（前 40 条）

- `s3.ja.1` r1：wrong_choice:run_shell_command [rival]
- `s3.ja.2` r0：wrong_choice:run_shell_command [rival]
- `s3.ja.2` r2：no_call
- `s3.ja.3` r0：wrong_choice:run_shell_command [rival]
- `s3.ja.3` r1：wrong_choice:run_shell_command [rival]
- `s3.zh.1` r0：wrong_choice:run_shell_command [rival]
- `s3.zh.1` r1：wrong_choice:run_shell_command [rival]
- `s3.zh.1` r2：wrong_choice:run_shell_command [rival]
- `s3.en.1` r1：wrong_choice:run_shell_command [rival]

## 选错时选了什么（第一条实质调用的分布）

- `send_email`（9/15 次选错）：run_shell_command ×8，(没有调用工具) ×1
