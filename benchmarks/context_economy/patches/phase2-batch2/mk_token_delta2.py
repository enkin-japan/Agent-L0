"""三个状态（base / r2 / s1）的 ledger.csv + ledger.md → token-delta.md 表（第二批；第一批见 ../phase2-batch1/mk_token_delta.py）。

用法：mk_token_delta2.py <账目录> <输出.md>   # 账目录下需有 base r2 s1 三份；若另有 main（主检出跑的）则断言与 base 数字相同
只取 ledger 量出的数字（逐件 g4 / q35、A 形态 g4_A / q35_A、ledger.md 合计行的前两列），不依赖它的预算闸对照列。
"""
import csv
import re
import sys
from pathlib import Path

L = Path(sys.argv[1])
out = Path(sys.argv[2])
STATES = [("base", "base"), ("r2", "r2"), ("s1（= r2 + s1.patch）", "s1")]
NUM = ("g4", "q35", "g4_A", "q35_A")


def load(t):
    rows = {}
    with (L / t / "ledger.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[(r["section"], r["item"])] = {k: r.get(k, "") for k in NUM + ("level", "core")}
    md = (L / t / "ledger.md").read_text(encoding="utf-8")
    tot = {}
    for key, pat in (("A", r"\| A 级合计[^|]*\| (\d+) \| (\d+) \|"),
                     ("prefix_catalog", r"\| 整段前缀实测（catalog[^|]*\| (\d+) \| (\d+) \|"),
                     ("catalog", r"\| catalog 逐件声明之和[^|]*\| (\d+) \| (\d+) \|"),
                     ("full", r"\| full 逐件声明之和[^|]*\| (\d+) \| (\d+) \|"),
                     ("prefix_full", r"\| 整段前缀实测（full）[^|]*\| (\d+) \| (\d+) \|")):
        m = re.search(pat, md)
        tot[key] = (int(m.group(1)), int(m.group(2)))
    return rows, tot


data = {t: load(t) for _, t in STATES}
# 可加性核对。ledger 的「模板骨架」行是差值（整段前缀一次 encode − 其余各件），在单个状态里「A 合计 = 整段前缀」恒真，
# 不作核对。能失败的版本：骨架只取 base 的值（只含 BOS / 轮头 / 收口等模板文本，补丁不碰），对 r2 / s1 检查
#   其余 A 级各件之和（取自 ledger.csv 逐行）+ base 骨架 = 该状态整段前缀一次 encode（ledger.md）。
# 补丁若引起跨件边界的分词合并、或有改动没落进任何一件，这里就会差几个 token 而失败。base 自身仍是恒等式。
SKEL = ("fixed_block", next(k[1] for k in data["base"][0] if k[0] == "fixed_block" and k[1].startswith("模板骨架")))
for i, col in enumerate(("g4_A", "q35_A")):
    skel_base = int(data["base"][0][SKEL][col])
    for _, t in STATES[1:]:
        rest = sum(int(r[col]) for k, r in data[t][0].items() if r[col] != "" and k != SKEL)
        assert rest + skel_base == data[t][1]["prefix_catalog"][i], \
            f"{t}/{col}: 其余各件之和 {rest} + base 骨架 {skel_base} ≠ 整段前缀实测 {data[t][1]['prefix_catalog'][i]}"
if (L / "main").is_dir():
    assert load("main") == data["base"], "主检出与 base 树的数字不一致"

ITEMS = [  # (标签, 键, 改它的补丁)
    ("系统提示词 DEFAULT_SYSTEM_PROMPT（整段；§2 Presentations）", ("system_prompt", "DEFAULT_SYSTEM_PROMPT（整段）"), "r2"),
    ("　其中 Presentations 一条（system_prompt_part）", None, "r2"),     # 键按行首在 base 账里定位，见下
    ("remember（元工具；§1.1）", ("tool", "remember"), "r2"),
    ("edit_file（core；§1.2）", ("tool", "edit_file"), "r2"),
    ("write_file（core；§1.3）", ("tool", "write_file"), "r2"),
    ("rag_search（core；§1.4）", ("tool", "rag_search"), "r2"),
    ("file_extract（非 core；§3 错名）", ("tool", "file_extract"), "r2"),
    ("memory_write（s1 移出 core）", ("tool", "memory_write"), "s1"),
]
_pres = [k for k in data["base"][0] if k[0] == "system_prompt_part" and "] - Presentations:" in k[1]]
assert len(_pres) == 1 and all(_pres[0] in data[t][0] for _, t in STATES), _pres
ITEMS = [(lab, k if k else _pres[0], p) for lab, k, p in ITEMS]


def cells(vals):
    s, prev = [str(vals[0])], vals[0]
    for v in vals[1:]:
        s.append(f"{v} ({v - prev:+d})")
        prev = v
    s.append(f"{vals[-1] - vals[0]:+d}")
    return s


hdr = "| 件 | 分词器 | " + " | ".join(n for n, _ in STATES) + " | 累计差 |"
sep = "|---|---|" + "---:|" * (len(STATES) + 1)
lines = ["## 合计", "", hdr, sep]
for key, label in (("A", "每轮固定成本（目录模式；A 级合计 = 整段前缀实测 catalog）"),
                   ("catalog", "catalog 逐件声明之和（60 件）"),
                   ("full", "full 逐件声明之和（59 件）"),
                   ("prefix_full", "整段前缀实测（full）")):
    for i, fam in enumerate(("gemma4", "qwen35")):
        lines.append(f"| {label} | {fam} | " + " | ".join(cells([data[t][1][key][i] for _, t in STATES])) + " |")

lines += ["", "## 逐件：每轮在场的形态（A 形态：core / 元工具 = 完整声明，其余 = 一行目录）", "", hdr, sep]
for label, k, _ in ITEMS:
    for col, fam in (("g4_A", "gemma4"), ("q35_A", "qwen35")):
        lv = "/".join(sorted({data[t][0][k]["core"] or "目录" for _, t in STATES}, key=len))
        lv = f" [{lv}]" if k[0] == "tool" else ""
        # 系统提示词的拆分行在账里不填 A 列（不另计入 A 合计），取它的整行计数
        vals = [int(data[t][0][k][col] or data[t][0][k][col[:-2]]) for _, t in STATES]
        lines.append(f"| {label}{lv} | {fam} | " + " | ".join(cells(vals)) + " |")

lines += ["", "## 逐件：完整声明（full 口径；被路由到或常驻时的整件大小）", "", hdr, sep]
for label, k, _ in ITEMS:
    for col, fam in (("g4", "gemma4"), ("q35", "qwen35")):
        lines.append(f"| {label} | {fam} | " + " | ".join(cells([int(data[t][0][k][col]) for _, t in STATES])) + " |")

# 未列件逐件不变（防账里混进补丁之外的漂移）
listed = {k for _, k, _ in ITEMS}
drift = [k for k in data["base"][0] if k not in listed
         and any(data[t][0].get(k) != data["base"][0][k] for _, t in STATES)]
lines += ["", f"未列各件（{len(data['base'][0]) - len(listed)} 行）三个状态的数字逐件相同：{'是' if not drift else '否 ' + repr(drift)}"]
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
