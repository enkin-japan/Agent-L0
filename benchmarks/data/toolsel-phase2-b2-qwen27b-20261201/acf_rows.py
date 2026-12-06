"""工具选择评测第二批 Qwen 补跑（12-01）的附表：改代码族逐行 + 跨会话翻转 + 首次生成 prompt token 配对差 + s1 memory_write 细项。

纯标准库，只读 runs.jsonl，不调模型、不联网；输出逐字节确定。驱动异常行（error 字段非空）不进任何分母。
用法（仓库根目录下）：
  backend/.venv/bin/python benchmarks/data/toolsel-phase2-b2-qwen27b-20261201/acf_rows.py \
      benchmarks/data/toolsel-phase2-b2-qwen27b-20261201 benchmarks/data/toolsel-phase2-b2-qwen27b-20261130 \
      --out benchmarks/data/toolsel-phase2-b2-qwen27b-20261201/ACF-ROWS.md
"""
import argparse
import json
import os
from collections import Counter

FAMILY = "prompt:apply-code-fix."
# 判分口径：scoring.SKIP_FOR_FIRST 加上 scoring 的 skipped_meta（remember / complete_step）。
# 本脚本不重判，「通过」与 first_call 读行上字段；重判关在 b2_watch.py（同数据根的 B2-WATCH.md）。
SKIP_FOR_FIRST = {"get_tool_schema", "update_plan", "remember", "complete_step"}
EDIT_TOOLS = ("edit_file", "write_file")


def load(root, arm):
    with open(os.path.join(root, f"arm-{arm}", "runs.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return {(r["task_id"], r["rep"]): r for r in rows}


def ok(r):
    return not r.get("error")


def raw_first(r):
    """第一条非元工具（SKIP_FOR_FIRST）、非解析失败的调用名（不跳前置查找）。"""
    for c in r.get("calls") or []:
        if c.get("name") and not c.get("parse_error") and c["name"] not in SKIP_FOR_FIRST:
            return c["name"]
    return None


def seq(r):
    return ",".join(f"{c.get('name')}{'!' if c.get('precheck_ok') is False else ''}"
                    for c in r.get("calls") or []) or "-"


def acf_block(label, rows):
    rs = sorted((r for k, r in rows.items() if k[0].startswith(FAMILY)), key=lambda r: (r["task_id"], r["rep"]))
    good = [r for r in rs if ok(r)]
    npass = sum(1 for r in good if r.get("pass"))
    rf_first = sum(1 for r in good if r.get("first_call") == "read_file")
    rf_raw = sum(1 for r in good if raw_first(r) == "read_file")
    rej = Counter()
    calls_n = Counter()
    for r in good:
        for c in r.get("calls") or []:
            if c.get("name") in EDIT_TOOLS:
                calls_n[c["name"]] += 1
                if c.get("precheck_ok") is False:
                    rej[c["name"]] += 1
    summary = (label, npass, len(good), len(rs) - len(good), rf_first, rf_raw,
               calls_n["edit_file"], rej["edit_file"], calls_n["write_file"], rej["write_file"])
    lines = [f"### {label}", "",
             "| 任务 | rep | 通过 | first_call（判分口径） | 第一条非取声明调用 | 生成次数 | edit/write 打回 | 调用序列（! = 预检打回） |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rs:
        if not ok(r):
            lines.append(f"| `{r['task_id']}` | {r['rep']} | 驱动异常 `{r.get('error_kind')}` | | | | | |")
            continue
        n_rej = sum(1 for c in r.get("calls") or [] if c.get("name") in EDIT_TOOLS and c.get("precheck_ok") is False)
        lines.append(f"| `{r['task_id']}` | {r['rep']} | {'✓' if r.get('pass') else '✗'} | {r.get('first_call') or '—'} | "
                     f"{raw_first(r) or '—'} | {r.get('generations')} | {n_rej} | {seq(r)} |")
    reasons = sorted({str(c.get("precheck_reason"))[:90] for r in good for c in r.get("calls") or []
                      if c.get("name") in EDIT_TOOLS and c.get("precheck_ok") is False})
    if reasons:
        lines += ["", "edit_file / write_file 预检打回原因（去重，前 90 字）：" + "；".join(f"`{x}`" for x in reasons)]
    return summary, lines + [""]


def first_prompt(r):
    g = r.get("gens") or []
    return g[0].get("prompt_tokens") if g else None


def paired_tokens(a, b):
    ds = [first_prompt(b[k]) - first_prompt(a[k]) for k in sorted(a) if k in b and ok(a[k]) and ok(b[k])
          and first_prompt(a[k]) is not None and first_prompt(b[k]) is not None]
    return len(ds), sum(ds) / len(ds), min(ds), max(ds)


def flips(a, b):
    keys = [k for k in sorted(a) if k in b and ok(a[k]) and ok(b[k])]
    up = sum(1 for k in keys if not a[k].get("pass") and b[k].get("pass"))
    down = sum(1 for k in keys if a[k].get("pass") and not b[k].get("pass"))
    return len(keys), up, down


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("prev_root", help="前一次会话的产物根（目录名 20261130 是发起日；实际 12-01 05:21–06:47 跑；同名臂 base、r2）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cur = {arm: load(a.root, arm) for arm in ("base", "r2", "s1")}
    prev = {arm: load(a.prev_root, arm) for arm in ("base", "r2")}
    rname, pname = os.path.basename(os.path.normpath(a.root)), os.path.basename(os.path.normpath(a.prev_root))

    out = [f"# 改代码族逐行与附表（{rname}）", "",
           "由同目录 `acf_rows.py` 生成（纯标准库、只读 runs.jsonl）；重跑命令见脚本开头。驱动异常行不进分母。",
           f"对照会话：`{pname}`（目录名 20261130 是发起日，实际 12-01 05:21–06:47 跑，下文仍记作「11-30」；同名臂 base、r2；两次会话逐行种子相同，不是独立重复）。", "",
           "## 1. `prompt:apply-code-fix.*`（每臂 3 任务 × 3 遍）", "",
           "「first_call」= 行上判分字段（scoring.first_substantive：跳过取声明、建计划、remember / complete_step 与本任务 lookups）；"
           "「第一条非取声明调用」= 跳过 get_tool_schema / update_plan / remember / complete_step 后的第一条调用（不跳 lookups）。`read_file` 不在注册表里。", "",
           "| 臂 | 通过 | 驱动异常 | first_call=read_file 行 | 第一条非取声明调用=read_file 行 | edit_file 调用（打回） | write_file 调用（打回） |",
           "|---|---|---|---|---|---|---|"]
    blocks = []
    for label, rows in [(f"12-01 {k}", v) for k, v in cur.items()] + [(f"11-30 {k}", v) for k, v in prev.items()]:
        s, lines = acf_block(label, rows)
        out.append(f"| {s[0]} | {s[1]}/{s[2]} | {s[3]} | {s[4]} | {s[5]} | {s[6]}（{s[7]}） | {s[8]}（{s[9]}） |")
        blocks += lines
    out += [""] + blocks

    out += ["## 2. 跨会话行级翻转（同名臂，(task_id, rep) 配对，行上 pass）", "",
            "| 对照 | 配对数 | 负→正 | 正→负 | 翻转合计 |", "|---|---|---|---|---|"]
    for arm in ("base", "r2"):
        n, up, down = flips(prev[arm], cur[arm])
        out.append(f"| 11-30 {arm} → 12-01 {arm} | {n} | {up} | {down} | {up + down} |")
    out += ["", "## 3. 第一次生成 prompt_tokens 配对差（引擎 usage，gens[0]）", "",
            "| 对照 | 配对数 | 均值 | 最小 | 最大 |", "|---|---|---|---|---|"]
    for x, y in (("base", "r2"), ("r2", "s1"), ("base", "s1")):
        n, m, lo, hi = paired_tokens(cur[x], cur[y])
        out.append(f"| {y}−{x} | {n} | {m:+.1f} | {lo:+d} | {hi:+d} |")
    for arm in ("base", "r2"):
        n, m, lo, hi = paired_tokens(prev[arm], cur[arm])
        out.append(f"| 12-01 {arm}−11-30 {arm}（跨会话同文本） | {n} | {m:+.1f} | {lo:+d} | {hi:+d} |")
    out += ["", "生成次数合计（行上 generations）：" + "，".join(
        f"{arm} {sum(r.get('generations') or 0 for r in cur[arm].values() if ok(r))}" for arm in cur), ""]

    out += ["## 4. memory_write 细项", "",
            "| 臂 | memory_write 任务行 | 其生成次数 | 其 memory_write 调用（打回） | 其 get_tool_schema 调用（点名 memory_write） | "
            "行内首条 memory_write 被打回的行 → 后续 memory_write 预检通过 | 全臂 get_tool_schema 调用（点名 memory_write） |",
            "|---|---|---|---|---|---|---|"]
    for arm, rows in cur.items():
        good = [r for r in rows.values() if ok(r)]
        mw = [r for r in good if r.get("target") == "memory_write"]
        gens = sum(r.get("generations") or 0 for r in mw)
        mwc = [c for r in mw for c in r.get("calls") or [] if c.get("name") == "memory_write"]
        mwr = sum(1 for c in mwc if c.get("precheck_ok") is False)

        def gts(rs):
            cs = [c for r in rs for c in r.get("calls") or [] if c.get("name") == "get_tool_schema"]
            named = sum(1 for c in cs if "memory_write" in json.dumps(c.get("arguments"), ensure_ascii=False))
            return len(cs), named
        first_rej = rec = 0
        for r in mw:
            cs = [c for c in r.get("calls") or [] if c.get("name") == "memory_write"]
            if cs and cs[0].get("precheck_ok") is False:
                first_rej += 1
                rec += any(c.get("precheck_ok") is not False for c in cs[1:])
        g1, g1n = gts(mw)
        g2, g2n = gts(good)
        out.append(f"| {arm} | {len(mw)} | {gens} | {len(mwc)}（{mwr}） | {g1}（{g1n}） | {first_rej} → {rec} | {g2}（{g2n}） |")
    out.append("")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"写出 {a.out}（{len(out)} 行）")


if __name__ == "__main__":
    main()
