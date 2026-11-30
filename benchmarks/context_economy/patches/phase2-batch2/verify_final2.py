"""核对 r2.patch：树里重生成的快照，其渲染文本与定稿（phase2-rewrite-batch2-20261130.md §1–§3）的「新」逐字一致，
且定稿没列的件 / 参数 / 系统提示词条目与基线逐字相同（file_extract 只差那一个词）。

用法：verify_final2.py <定稿.md> <基线快照> <r2 快照>
定稿文本从 md 里程序化抽取（代码块、反引号段），不手抄。s1.patch 只改 config.yaml 的 core 清单，
不改快照（快照是全量确定性工具面，与 core 无关），所以 r2 / s1 两棵树的快照应逐字节相同，另行比 sha256 即可。
"""
import re
import sys
from pathlib import Path

Q = '<|"|>'


def sections(p):
    out, name = {}, None
    for line in Path(p).read_text(encoding="utf-8").split("\n"):
        m = re.fullmatch(r"===== (.+) =====", line)
        if m:
            name = m.group(1); out[name] = []
        elif name is not None:
            out[name].append(line)
    return {k: "\n".join(v).rstrip("\n") for k, v in out.items()}


def decl_desc(sec, name):
    pre = f"declaration:{name}{{description:{Q}"
    assert sec.startswith(pre), name
    return sec[len(pre):sec.index(Q, len(pre))]


def params(sec):
    """顶层 properties 下 {参数: description}（本批涉及的参数都是平坦的 STRING/INTEGER）。"""
    return dict(re.findall(r"(\w+):\{description:" + re.escape(Q) + r"(.*?)" + re.escape(Q), sec, re.S))


def strip_desc(sec):
    """去掉声明 description 与各参数 description 文本，剩结构骨架（用来证明结构未变）。"""
    return re.sub(r"description:" + re.escape(Q) + r".*?" + re.escape(Q), "description:<D>", sec, flags=re.S)


doc = Path(sys.argv[1]).read_text(encoding="utf-8")
prev, cur = sections(sys.argv[2]), sections(sys.argv[3])


def segment(heading, stop):
    i = doc.index(heading)
    j = doc.find(stop, i + len(heading))
    return doc[i:j if j > 0 else None]


def block(heading):
    """heading 之后第一个 ``` 代码块的内容。"""
    i = doc.index(heading)
    return re.search(r"```\n(.*?)\n```", doc[i:], re.S).group(1)


def param_spec(heading, pname):
    """该小节里 `- 参数名：`文本`` 的反引号文本；定稿写「不动」的参数抽不到 → None。"""
    m = re.search(r"^- " + re.escape(pname) + r"：`(.*?)`", segment(heading, "\n### "), re.M)
    return m.group(1) if m else None


fails, checks = [], 0


def eq(label, got, want):
    global checks
    checks += 1
    if got != want:
        fails.append(f"{label}\n   got : {got!r}\n   want: {want!r}")


# ── §1 工具声明：description 整段替换；参数按定稿（反引号文本）或「不动」（= 基线）；结构骨架不变
TOOLS = {  # 件名 → (定稿小节, 参数清单)
    "remember": ("### 1.1 remember", ("note",)),
    "edit_file": ("### 1.2 edit_file", ("path", "old_string", "new_string")),
    "write_file": ("### 1.3 write_file", ("path", "content")),
    "rag_search": ("### 1.4 rag_search", None),     # 「参数说明：全部不动」→ 全部与基线比
}
for name, (heading, plist) in TOOLS.items():
    s, sp = cur[name], prev[name]
    want_desc = block(heading)
    eq(f"{name}.description = 定稿", decl_desc(s, name), want_desc)
    eq(f"{name}.description 确有改动", decl_desc(sp, name) != want_desc, True)
    pp, pv = params(s), params(sp)
    eq(f"{name} 参数集合", sorted(pp), sorted(pv))
    for pn in sorted(pv):
        want = param_spec(heading, pn) if plist else None
        eq(f"{name}.{pn}" + (" = 定稿" if want else "(不动)"), pp.get(pn), want if want else pv[pn])
    eq(f"{name} 结构骨架", strip_desc(s), strip_desc(sp))
# 定稿点名改了的参数确实抽到了（防抽取静默落空把「改」当成「不动」）
eq("edit_file.old_string 抽到定稿文本", param_spec("### 1.2 edit_file", "old_string"), "The exact text to replace.")

# ── §3 错名修正：基线 description 里把定稿「旧」换成「新」恰好一处
sec3 = segment("## 3. 错名修正", "\n## 4.")
old3 = re.search(r"^- 旧：`(.*?)`", sec3, re.M).group(1)
new3 = re.search(r"^- 新：`(.*?)`", sec3, re.M).group(1)
d_prev, d_cur = decl_desc(prev["file_extract"], "file_extract"), decl_desc(cur["file_extract"], "file_extract")
eq("file_extract 基线里「旧」恰好一处", d_prev.count(old3), 1)
eq("file_extract.description = 基线换一词", d_cur, d_prev.replace(old3, new3))
eq("file_extract 只差 search_files → find_files", d_prev.replace("search_files", "find_files"), d_cur)
eq("file_extract 去掉 description 后逐字相同", strip_desc(cur["file_extract"]), strip_desc(prev["file_extract"]))
eq("file_extract 参数逐字相同", params(cur["file_extract"]), params(prev["file_extract"]))

# ── §2 系统提示词：只替换 Presentations 一条，其余行逐字不变
new2 = block("## 2. 系统提示词")
sp_prev = prev["DEFAULT_SYSTEM_PROMPT"].split("\n")
sp_cur = cur["DEFAULT_SYSTEM_PROMPT"].split("\n")
hits = [k for k, l in enumerate(sp_prev) if l.startswith("- Presentations:")]
eq("基线 Presentations 恰好一行", len(hits), 1)
eq("定稿新条目是单行且以 - Presentations: 起头", ("\n" not in new2, new2.startswith("- Presentations:")), (True, True))
expected = list(sp_prev)
expected[hits[0]] = new2
eq("DEFAULT_SYSTEM_PROMPT 全文 = 基线只换 Presentations 一条", sp_cur, expected)
eq("Presentations 确有改动", sp_prev[hits[0]] != new2, True)

# ── 其余件必须与基线逐字相同
changed = set(TOOLS) | {"file_extract", "DEFAULT_SYSTEM_PROMPT"}
eq("件集合", sorted(cur), sorted(prev))
for k in sorted(set(prev) | set(cur)):
    if k not in changed:
        eq(f"{k}(未列，应不变)", cur.get(k), prev.get(k))

print(f"[r2] 检查 {checks} 项，失败 {len(fails)}；改动件：{', '.join(sorted(changed))}；"
      f"未列 {len(set(cur) - changed)} 件逐字不变")
for f in fails:
    print(" ✗", f)
sys.exit(1 if fails else 0)
