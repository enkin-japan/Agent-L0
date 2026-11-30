"""核对：树里重生成的快照，其渲染文本与定稿（phase2-rewrite-batch1-20261124.md）的「新」逐字一致，
且定稿没列的部分与前一状态逐字相同。

用法：verify_final.py <定稿.md> <前一状态快照> <本状态快照> tools|prompt
定稿文本从 md 里程序化抽取（代码块、反引号段），不手抄。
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
prev, cur, mode = sections(sys.argv[2]), sections(sys.argv[3]), sys.argv[4]


def block(heading):
    """heading 之后第一个 ``` 代码块的内容。"""
    i = doc.index(heading)
    m = re.search(r"```\n(.*?)\n```", doc[i:], re.S)
    return m.group(1)


def param_spec(section_heading, pname):
    i = doc.index(section_heading)
    j = doc.find("\n### ", i + 1)
    seg = doc[i:j if j > 0 else None]
    m = re.search(r"^- " + re.escape(pname) + r"：`(.*?)`", seg, re.M)
    return m.group(1) if m else None


fails, checks = [], 0


def eq(label, got, want):
    global checks
    checks += 1
    if got != want:
        fails.append(f"{label}\n   got : {got!r}\n   want: {want!r}")


changed_items = set()
if mode == "tools":
    # 1.1 memory_write
    s = cur["memory_write"]
    eq("memory_write.description", decl_desc(s, "memory_write"), block("### 1.1 memory_write"))
    pp, pv = params(s), params(prev["memory_write"])
    for pn in ("body", "description", "name", "valid_until"):
        want = param_spec("### 1.1 memory_write", pn)     # 定稿写「不动」的参数抽不到反引号文本 → 与前一状态比
        eq(f"memory_write.{pn}" + ("" if want else "(不动)"), pp[pn], want if want else pv[pn])
    eq("memory_write 结构", strip_desc(s), strip_desc(prev["memory_write"]))
    # 1.2 run_shell_command
    s = cur["run_shell_command"]
    d, dprev = decl_desc(s, "run_shell_command"), decl_desc(prev["run_shell_command"], "run_shell_command")
    paras, paras_prev = d.split("\n"), dprev.split("\n")
    eq("run_shell_command 段数", len(paras), 3)
    p1 = block("第一段：")
    p2 = block("第二段：")
    eq("run_shell_command 第一段", paras[0], p1)
    eq("run_shell_command 第二段", paras[1], p2)
    eq("run_shell_command 第三段(不动)", paras[2], paras_prev[2])
    pp, pv = params(s), params(prev["run_shell_command"])
    for pn in ("command", "cwd", "timeout"):
        want = param_spec("### 1.2 run_shell_command", pn)   # 「不动」→ 与前一状态比
        eq(f"run_shell_command.{pn}" + ("" if want else "(不动)"), pp[pn], want if want else pv[pn])
    eq("run_shell_command 结构", strip_desc(s), strip_desc(prev["run_shell_command"]))
    # 1.3 run_math
    s = cur["run_math"]
    eq("run_math.description", decl_desc(s, "run_math"), block("### 1.3 run_math"))
    pp, pv = params(s), params(prev["run_math"])
    eq("run_math.code(M1 之后)", pp["code"], "Self-contained Python code to run.")
    eq("run_math.code(不动)", pp["code"], pv["code"])
    eq("run_math.timeout(不动)", pp["timeout"], pv["timeout"])
    eq("run_math 结构", strip_desc(s), strip_desc(prev["run_math"]))
    # 1.4 rag_search
    s = cur["rag_search"]
    eq("rag_search.description(不动)", decl_desc(s, "rag_search"), decl_desc(prev["rag_search"], "rag_search"))
    pp, pv = params(s), params(prev["rag_search"])
    cat = param_spec("### 1.4 rag_search", "category").replace("<现有的动态类目列表，格式不变>", "default")
    eq("rag_search.category(密封构造类目=default)", pp["category"], cat)
    for pn in ("optimized_query", "query"):
        eq(f"rag_search.{pn}", pp[pn], param_spec("### 1.4 rag_search", pn))
    eq("rag_search.rerank_top_k(不动)", pp["rerank_top_k"], pv["rerank_top_k"])
    eq("rag_search 结构", strip_desc(s), strip_desc(prev["rag_search"]))
    changed_items = {"memory_write", "run_shell_command", "run_math", "rag_search"}
else:
    sp_prev = prev["DEFAULT_SYSTEM_PROMPT"].split("\n")
    sp_cur = cur["DEFAULT_SYSTEM_PROMPT"].split("\n")
    sec2 = doc[doc.index("## 2. 系统提示词"):doc.index("## 3.")]
    blocks = re.findall(r"```\n(.*?)\n```", sec2, re.S)
    eq("定稿代码块数", len(blocks), 8)
    core12, goal, ltm, chk, task1, sens, math, code1 = blocks
    # 前一状态里被替换的行（按行首定位，各自恰好一行）
    def find(prefix):
        hits = [k for k, l in enumerate(sp_prev) if l.startswith(prefix)]
        assert len(hits) == 1, (prefix, hits)
        return hits[0]
    repl = {
        find("- Find things out yourself"): core12.split("\n"),
        find("- Only ask the user when"): [],
        find("- When the user mentions something on the system"): [],
        find("- Goal ambiguity"): [goal],
        find("- Long-term memory"): [ltm],
        find("- Check memory BEFORE asking"): [chk],
        find("- For tasks that need multiple steps"): [task1],
        find("- For sensitive or side-effectful"): [sens],
        find("- Math:"): [math],
        find("- When the user asks you to fix or change code"): [code1],
    }
    eq("Core behavior 第1–3条相邻", sorted(repl)[:3] == list(range(sorted(repl)[0], sorted(repl)[0] + 3)), True)
    expected = []
    for k, l in enumerate(sp_prev):
        expected.extend(repl.get(k, [l]))
    eq("DEFAULT_SYSTEM_PROMPT 全文 = 前一状态按定稿逐条替换", sp_cur, expected)
    for b in blocks:
        for line in b.split("\n"):
            checks += 1
            if line not in sp_cur:
                fails.append(f"定稿行不在快照里：{line[:80]!r}")
    changed_items = {"DEFAULT_SYSTEM_PROMPT"}

# 其余件必须与前一状态逐字相同
for k in sorted(set(prev) | set(cur)):
    if k in changed_items:
        continue
    eq(f"{k}(未列，应不变)", cur.get(k), prev.get(k))

print(f"[{mode}] 检查 {checks} 项，失败 {len(fails)}")
for f in fails:
    print(" ✗", f)
sys.exit(1 if fails else 0)
