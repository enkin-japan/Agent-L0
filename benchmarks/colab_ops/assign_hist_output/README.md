# Colab 分配请求统计的输出表（2026-11-18 重跑）

来源：Colab CLI 的本机日志（私有，不入库）。脚本 `../assign_hist.py` 只取每行的时间戳与
`POST /tun/m/assign` 的状态码，不输出日志原文。用户 2026-11-18 授权读取该日志。

```
backend/.venv/bin/python benchmarks/colab_ops/assign_hist.py <CLI 日志> attempts.txt > by_day.txt
```

- `attempts.txt`：每行一次 `colab new` 调用（相邻请求间隔 < 100 s 归为同一次调用内的重试）——开始时间、
  各请求的状态码（`(无响应)` = 最后一个请求在日志里没有等到响应）、各响应的耗时秒数。
- `by_day.txt`：按天汇总——次数、首发即成、重试后成、未成。

覆盖 2026-10-23（CLI 安装）到 2026-11-17。`docs/plans/2026-11-10-build85-demo-hardening.md` §6.5 引用的是
其中 11-10 19:20 之前的部分；之后的行（11-10 20:20 起）是后来的起机。
