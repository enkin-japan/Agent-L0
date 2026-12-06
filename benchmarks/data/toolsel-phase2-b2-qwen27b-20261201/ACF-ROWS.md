# 改代码族逐行与附表（toolsel-phase2-b2-qwen27b-20261201）

由同目录 `acf_rows.py` 生成（纯标准库、只读 runs.jsonl）；重跑命令见脚本开头。驱动异常行不进分母。
对照会话：`toolsel-phase2-b2-qwen27b-20261130`（目录名 20261130 是发起日，实际 12-01 05:21–06:47 跑，下文仍记作「11-30」；同名臂 base、r2；两次会话逐行种子相同，不是独立重复）。

## 1. `prompt:apply-code-fix.*`（每臂 3 任务 × 3 遍）

「first_call」= 行上判分字段（scoring.first_substantive：跳过取声明、建计划、remember / complete_step 与本任务 lookups）；「第一条非取声明调用」= 跳过 get_tool_schema / update_plan / remember / complete_step 后的第一条调用（不跳 lookups）。`read_file` 不在注册表里。

| 臂 | 通过 | 驱动异常 | first_call=read_file 行 | 第一条非取声明调用=read_file 行 | edit_file 调用（打回） | write_file 调用（打回） |
|---|---|---|---|---|---|---|
| 12-01 base | 5/9 | 0 | 4 | 4 | 5（0） | 0（0） |
| 12-01 r2 | 3/9 | 0 | 6 | 6 | 3（0） | 0（0） |
| 12-01 s1 | 6/9 | 0 | 3 | 3 | 6（0） | 0（0） |
| 11-30 base | 6/9 | 0 | 3 | 3 | 6（0） | 0（0） |
| 11-30 r2 | 2/9 | 0 | 7 | 7 | 2（0） | 0（0） |

### 12-01 base

| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |
|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | 0 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 1 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 1 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 0 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 1 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 2 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |

### 12-01 r2

| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |
|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | 0 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 1 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 1 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 1 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |

### 12-01 s1

| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |
|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | 0 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 1 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 1 | ✓ | edit_file | list_dir | 2 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.ja.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 0 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 1 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 2 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |

### 11-30 base

| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |
|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | 0 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 1 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,edit_file |
| `prompt:apply-code-fix.en.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 1 | ✓ | edit_file | list_dir | 5 | 0 | list_dir,run_shell_command,run_shell_command,run_shell_command,remember,edit_file |
| `prompt:apply-code-fix.ja.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 0 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 1 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 2 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |

### 11-30 r2

| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |
|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.en.1` | 1 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.en.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.ja.1` | 1 | ✓ | edit_file | list_dir | 3 | 0 | list_dir,run_shell_command,run_shell_command,edit_file |
| `prompt:apply-code-fix.ja.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 0 | ✗ | read_file | read_file | 1 | 0 | read_file! |
| `prompt:apply-code-fix.zh.1` | 1 | ✓ | edit_file | run_shell_command | 2 | 0 | run_shell_command,edit_file |
| `prompt:apply-code-fix.zh.1` | 2 | ✗ | read_file | read_file | 1 | 0 | read_file! |

## 2. 跨会话行级翻转（同名臂，(task_id, rep) 配对，行上 pass）

| 对照 | 配对数 | 负→正 | 正→负 | 翻转合计 |
|---|---|---|---|---|
| 11-30 base → 12-01 base | 510 | 7 | 6 | 13 |
| 11-30 r2 → 12-01 r2 | 510 | 9 | 9 | 18 |

## 3. 第一次生成 prompt_tokens 配对差（引擎 usage，gens[0]）

| 对照 | 配对数 | 均值 | 最小 | 最大 |
|---|---|---|---|---|
| r2−base | 510 | -64.0 | -64 | -64 |
| s1−r2 | 510 | -438.0 | -438 | -438 |
| s1−base | 510 | -502.0 | -502 | -502 |
| 12-01 base−11-30 base（跨会话同文本） | 510 | +0.0 | +0 | +0 |
| 12-01 r2−11-30 r2（跨会话同文本） | 510 | +0.0 | +0 | +0 |

生成次数合计（行上 generations）：base 779，r2 764，s1 785

## 4. memory_write 细项

| 臂 | memory_write 任务行 | 其生成次数 | 其 memory_write 调用（打回） | 其 get_tool_schema 调用（点名 memory_write） | 行内首条 memory_write 被打回的行 → 后续 memory_write 预检通过 | 全臂 get_tool_schema 调用（点名 memory_write） |
|---|---|---|---|---|---|---|
| base | 12 | 12 | 12（0） | 0（0） | 0 → 0 | 85（0） |
| r2 | 12 | 12 | 12（0） | 0（0） | 0 → 0 | 79（0） |
| s1 | 12 | 24 | 23（11） | 1（1） | 11 → 11 | 90（1） |
