# 健康检查按时长宽限：变异证明的存档（2026-12-01）

对象：`colab/compute_ctl.py` 的 `check_compute` / `monitor_ready`（提交 9e3a3a2d；被变异文件的 sha256 前缀 `fc9fd5610b1fa37e`），
测试 `colab/test_compute_ctl.py`。由 verifier 串行执行，每个变异后跑测试、再从副本还原并核对 sha256；基线与收尾都是
`pytest colab` 178 过（`baseline.txt`、`final.txt`）。主会话另外亲自复跑了 M1。经过记在计划
`docs/plans/2026-11-18-context-economy-tools-playbooks.md` §7.31 与该提交的说明里。

| 变异 | 改动 | 结果 | 输出 |
|---|---|---|---|
| M1 | 回收判据改成 `>= 0`（一失败就回收） | 4 条红 | `m1.txt` |
| M2 | 去掉「通过一轮后重新计时」 | 红 | `m2.txt` |
| M3 | 回收判据改成 `if False`（永不回收） | 红 | `m3.txt` |
| M4 | 去掉「模型切换后重新计时」 | 红 | `m4.txt` |
| M5 | `HEALTH_GRACE_SECONDS` 改成 60 | 4 条红 | `m5.txt` |
| M6 | 计时起点从轮首改成轮末 | 红 | `m6.txt` |
| M7 | 失败种类记成 `str(exc)` 而不是异常类型名 | 红 | `m7.txt` |
| M8 | `except ValueError` 改成 `except KeyError` | 红 | `m8.txt` |

`mutate.py` 是当时用的单行替换脚本（`行号 期望的原行 新行`；目标文件路径写死为本仓库的 `colab/compute_ctl.py`，行号对应上面那个
sha256 的版本）。各变异的确切行号与新行文本没有单独存成清单，只能从输出里变红的测试与上表对照；要重放需按表重写参数。
输出里的家目录前缀已替换为 `/Users/<用户>`。
