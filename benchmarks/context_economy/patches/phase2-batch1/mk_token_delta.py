"""四个状态（base / m1 / r1t / r1p）的 ledger.csv + ledger.md → token-delta.md 表。"""
import csv
import re
import sys
from pathlib import Path

L = Path(sys.argv[1])
out = Path(sys.argv[2])
STATES = [("基线", "base"), ("M1", "m1"), ("+工具", "r1t"), ("+提示词", "r1p")]


def load(t):
    rows = {}
    with (L / t / "ledger.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[(r["section"], r["item"])] = r
    md = (L / t / "ledger.md").read_text(encoding="utf-8")
    tot = {}
    for key, pat in (("A", r"\| A 级合计[^|]*\| (\d+) \| (\d+) \|"),
                     ("catalog", r"\| catalog 逐件声明之和[^|]*\| (\d+) \| (\d+) \|"),
                     ("full", r"\| full 逐件声明之和[^|]*\| (\d+) \| (\d+) \|"),
                     ("prefix_full", r"\| 整段前缀实测（full）[^|]*\| (\d+) \| (\d+) \|")):
        m = re.search(pat, md)
        tot[key] = (int(m.group(1)), int(m.group(2)))
    return rows, tot


data = {t: load(t) for _, t in STATES}
main_rows, main_tot = load("main")
assert (main_rows, main_tot) == data["base"], "主检出与 base 树账不一致"

ITEMS = [
    ("A", "系统提示词 DEFAULT_SYSTEM_PROMPT（整段）", ("system_prompt", "DEFAULT_SYSTEM_PROMPT（整段）")),
    ("A", "memory_write（完整声明，core）", ("tool", "memory_write")),
    ("A", "run_shell_command（完整声明，core）", ("tool", "run_shell_command")),
    ("A", "run_math（完整声明，core）", ("tool", "run_math")),
    ("A", "rag_search（完整声明，core）", ("tool", "rag_search")),
    ("A", "list_dir（完整声明，core；M1 A13）", ("tool", "list_dir")),
    ("A", "update_plan（元工具；M1 A11）", ("tool", "update_plan")),
    ("B", "render_chart（完整声明；M1 B2、B11）", ("tool", "render_chart")),
    ("B", "code_explore（完整声明；M1 B7）", ("tool", "code_explore")),
    ("B", "schedule_update（完整声明；M1 B9）", ("tool", "schedule_update")),
    ("C", "deck 剧本正文（skills/deck.md；M1 P4）", ("skill_body", "deck（skills/deck.md）")),
]


def cells(vals):
    base = vals[0]
    s = [str(base)]
    prev = base
    for v in vals[1:]:
        s.append(f"{v} ({v - prev:+d})")
        prev = v
    s.append(f"{vals[-1] - base:+d}")
    return s


lines = []
hdr = "| 件 | 级 | 分词器 | " + " | ".join(n for n, _ in STATES) + " | 累计差 |"
sep = "|---|---|---|" + "---:|" * (len(STATES) + 1)
lines += ["## 合计", "", hdr, sep]
for key, label in (("A", "目录模式一轮固定开销（A 级合计 = 整段前缀实测）"),
                   ("catalog", "catalog 逐件声明之和（60 件）"),
                   ("full", "full 逐件声明之和（59 件）"),
                   ("prefix_full", "整段前缀实测（full）")):
    for i, fam in enumerate(("gemma4", "qwen35")):
        vals = [data[t][1][key][i] for _, t in STATES]
        lines.append(f"| {label} | — | {fam} | " + " | ".join(cells(vals)) + " |")
lines += ["", "## 被改各件", "", hdr, sep]
for lvl, label, k in ITEMS:
    for col, fam in (("g4", "gemma4"), ("q35", "qwen35")):
        vals = [int(data[t][0][k][col]) for _, t in STATES]
        lines.append(f"| {label} | {lvl} | {fam} | " + " | ".join(cells(vals)) + " |")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines[:12]))
