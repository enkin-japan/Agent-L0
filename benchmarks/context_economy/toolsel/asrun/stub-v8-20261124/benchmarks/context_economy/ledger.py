"""上下文精简项目的逐件 token 账（docs/plans/2026-11-18-context-economy-tools-playbooks.md 第 0 期）。

只读、CPU、离线：只载两家分词器（backend/models/<repo 名>/tokenizer*，不载权重），不起服务、
不联网、不读任何用户数据目录。每批精简后重跑本脚本做前后对照。

取数一律复用现成实现，不另造一把尺：
  - 工具清单 / 生产形 skill_invoke / summary / catalog 披露：backend/scripts/tool_token_audit.py
    （与 tests/test_model_visible_text.py 的预算闸同一实现，密封构造）；
  - 渲染：gemma4 = dsl.format_function_declaration，qwen35 = format_tool_declaration；
  - 整段前缀：两方言的 PromptBuilder.build（与 scripts/measure_prefix.py 同法）；
  - 计数：HF AutoTokenizer.encode(add_special_tokens=False)。与预算闸用的
    llguidance tokenize_str 在 59 件声明上逐件相等（2026-11-18 核对），故不依赖 llguidance。

频率分级（结构性，不用真实会话数据）：
  A  = catalog 模式下每轮都在：system 提示词、元工具与 core 工具完整声明、其余工具目录行、
       get_tool_schema、声明块包裹、环境块（日期 + 缺省三行静态事实，取值为合成样例）、模板骨架；
  A? = 有条件常驻，不计入 A 合计：长期笔记索引外壳（有笔记时）、任务状态块外壳（多步任务期内）；
  B  = 非 core 工具的完整声明（被任务期路由选中才整件出现）；
  C  = 被调用才出现：剧本正文、工具结果固定套话。

用法（仓库根目录下）：
  HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 backend/.venv/bin/python \
      benchmarks/context_economy/ledger.py --out benchmarks/context_economy/<目录>
"""
import argparse
import contextlib
import csv
import datetime as _dt
import importlib
import importlib.util
import io
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
sys.path.insert(0, str(BACKEND))

GEMMA4_REPO = "mlx-community/gemma-4-31b-it-4bit"     # 与 tests/_tool_fleet.py 同钉
QWEN35_REPO = "mlx-community/Qwen3.8-27B-4bit"
FIXED_NOW = _dt.datetime(2026, 11, 18, 12, 0, 0)        # 日期行取固定值，结果可复现
# 环境块静态事实：格式取 framework/dialects/env_facts.py，取值为合成样例（不读本机）
SYNTH_ENV_LINES = ["Operating system: macOS 27.2 (arm64)",
                   "Time zone: Asia/Tokyo (UTC+09:00 JST)",
                   "User's system locale: ja_JP"]
REPO_SKILLS = REPO / "skills"
EXTRA_SKILL_FILES = [REPO / "docs" / "plans" / "demo-20261111" / "page.md"]
EXPECT_BUDGET = {"full": {"gemma4": 12420, "qwen35": 12533},
                 "catalog": {"gemma4": 4564, "qwen35": 4526}}   # 委托给的预算闸打印值（对照用）


class _FixedDT(_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is None else FIXED_NOW.replace(tzinfo=tz)


def _load_audit():
    spec = importlib.util.spec_from_file_location(
        "tool_token_audit", BACKEND / "scripts" / "tool_token_audit.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("tool_token_audit", mod)
    spec.loader.exec_module(mod)
    return mod


def _tokenizer(repo):
    from transformers import AutoTokenizer
    local = BACKEND / "models" / repo.split("/")[-1]
    if not local.is_dir():
        sys.exit(f"本地分词器目录不在：{local}")
    tok = AutoTokenizer.from_pretrained(str(local))
    return (lambda s: len(tok.encode(s, add_special_tokens=False)) if s else 0), tok


def _quiet(fn, *a, **kw):
    """吞掉构造期的 [Skill]/[MCP] 打印，保持输出可读。"""
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


def _strip_param_descs(node):
    if isinstance(node, dict):
        return {k: _strip_param_descs(v) for k, v in node.items() if k != "description"}
    if isinstance(node, list):
        return [_strip_param_descs(v) for v in node]
    return node


def _variants(schema):
    """(完整, 去 description, 去 parameters, 去参数内 description)。"""
    no_desc = dict(schema, description="")
    no_params = {k: v for k, v in schema.items() if k != "parameters"}
    no_pdesc = dict(schema)
    if "parameters" in schema:
        no_pdesc["parameters"] = _strip_param_descs(schema["parameters"])
    return schema, no_desc, no_params, no_pdesc


def _sys_prompt_segments(text):
    """DEFAULT_SYSTEM_PROMPT 按行拆：'- ' 开头为条目，其余非空行为段（导语 / 小节标题）。"""
    out, section = [], "intro"
    for line in text.strip().splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("- "):
            out.append((section, s))
        else:
            if s.endswith(":") and len(s) < 40:
                section = s[:-1]
            out.append((section, s))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="输出目录（写 ledger.csv / ledger.md）")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    audit = _load_audit()
    from framework.core import tool_disclosure as td
    from framework.core.skill_registry import SkillRegistry
    from framework.dialects.gemma4 import prompt_builder as g4pb
    from framework.dialects.gemma4.dsl import format_function_declaration as fmt_g
    from framework.dialects.qwen35 import prompt_builder as q35pb
    from framework.dialects.qwen35.prompt_builder import format_tool_declaration as fmt_q
    from framework.memory.session import DEFAULT_SYSTEM_PROMPT, SUMMARY_BLOCK_HEADER
    from framework.utils.config_loader import load_section
    from framework.utils.frontmatter import parse_frontmatter

    cg, tg = _tokenizer(GEMMA4_REPO)
    cq, tq = _tokenizer(QWEN35_REPO)
    fams = {"gemma4": (cg, fmt_g), "qwen35": (cq, fmt_q)}

    schemas = _quiet(audit.collect_schemas)          # 59 + get_tool_schema，生产形 skill_invoke
    summaries = _quiet(audit.collect_summaries)
    gts = audit.GET_TOOL_SCHEMA_SCHEMA["name"]
    metas = [audit.UPDATE_PLAN_SCHEMA["name"], audit.COMPLETE_STEP_SCHEMA["name"],
             audit.REMEMBER_SCHEMA["name"], gts]
    full_schemas = [s for s in schemas if s["name"] != gts]
    top_k, core_cfg = td.resolve_tool_routing(load_section("agent") or {})
    core, unknown = td.split_core(core_cfg, {s["name"] for s in schemas})
    catalog_decl = td.disclose(schemas, mode="catalog", meta_names=metas, core=core,
                               summaries=summaries)

    rows = []

    def row(**kw):
        base = dict(section="", item="", level="", core="", chars="", g4="", q35="",
                    g4_desc="", q35_desc="", g4_params="", q35_params="",
                    g4_param_desc="", q35_param_desc="", summary_chars="",
                    g4_catalog_line="", q35_catalog_line="", g4_A="", q35_A="",
                    pct_A_g4="", pct_A_q35="", note="")
        base.update(kw)
        rows.append(base)
        return base

    # ---------- 1. 工具（59 件，full 口径） ----------
    tool_rows = []
    for s in sorted(full_schemas, key=lambda x: x["name"]):
        name = s["name"]
        kind = "meta" if name in metas else ("core" if name in core else "")
        v = _variants(s)
        r = dict(section="tool", item=name, core=kind,
                 chars=len(fmt_g(s)))
        cat_line = td.catalog_entry(s, summaries)
        r["summary_chars"] = len(cat_line["description"])
        for fam, (cnt, fmt) in fams.items():
            full, nd, np_, npd = (cnt(fmt(x)) for x in v)
            k = "g4" if fam == "gemma4" else "q35"
            r[k] = full
            r[f"{k}_desc"] = full - nd
            r[f"{k}_params"] = full - np_
            r[f"{k}_param_desc"] = full - npd
            r[f"{k}_catalog_line"] = cnt(fmt(cat_line))
            r[f"{k}_A"] = full if kind else r[f"{k}_catalog_line"]
        r["level"] = "A" if kind else "B"
        r["note"] = ("常驻完整声明（元工具）" if kind == "meta" else
                     "常驻完整声明（core）" if kind == "core" else
                     "A 级只占目录行；被路由到时整件出现")
        tool_rows.append(row(**r))

    # get_tool_schema：只在 catalog 进声明（不算在 59 件内）
    g = next(s for s in schemas if s["name"] == gts)
    gts_row = row(section="catalog_meta", item=gts, level="A", core="meta", chars=len(fmt_g(g)),
                  g4=cg(fmt_g(g)), q35=cq(fmt_q(g)), note="catalog 模式才有；目录行的用法说明即在其 description 里")
    gts_row["g4_A"], gts_row["q35_A"] = gts_row["g4"], gts_row["q35"]

    # 声明之和（与预算闸对照）
    totals = {}
    for fam, (cnt, fmt) in fams.items():
        totals[("full", fam)] = sum(cnt(fmt(s)) for s in full_schemas)
        totals[("catalog", fam)] = sum(cnt(fmt(s)) for s in catalog_decl)

    # ---------- 2. 系统提示词 ----------
    sp = DEFAULT_SYSTEM_PROMPT.strip()      # gemma4 builder 对 system 正文 strip；qwen35 同
    sp_row = row(section="system_prompt", item="DEFAULT_SYSTEM_PROMPT（整段）", level="A",
                 chars=len(sp), g4=cg(sp), q35=cq(sp), note="backend/framework/memory/session.py")
    sp_row["g4_A"], sp_row["q35_A"] = sp_row["g4"], sp_row["q35"]
    seg_sum_g = seg_sum_q = 0
    for i, (sec, seg) in enumerate(_sys_prompt_segments(DEFAULT_SYSTEM_PROMPT), 1):
        g_, q_ = cg(seg), cq(seg)
        seg_sum_g += g_
        seg_sum_q += q_
        row(section="system_prompt_part", item=f"{i:02d} [{sec}] {seg[:60]}", level="A(拆分)",
            chars=len(seg), g4=g_, q35=q_, note="拆分行，不另计入 A 合计")

    # ---------- 3. 每轮固定块（用合成最小状态量） ----------
    with mock.patch.object(g4pb, "datetime", _FixedDT), \
            mock.patch.object(q35pb, "datetime", _FixedDT):
        off = {"inject_machine": False, "inject_timezone": False, "inject_locale": False}
        bg = g4pb.PromptBuilder(SimpleNamespace(tokenizer=tg), suppress_ghost_thinking=True, env=off)
        bq = q35pb.Qwen35PromptBuilder(SimpleNamespace(tokenizer=tq), env=off)
        for b in (bg, bq):
            b.static_env_lines = list(SYNTH_ENV_LINES)
        env_g = bg._env_block_content(True, None)
        env_q = bq._env_block_content(True, None)
        date_line = env_g.splitlines()[0]
        msgs = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}]
        whole = {}
        for mode, decl in (("catalog", catalog_decl), ("full", full_schemas)):
            whole[(mode, "gemma4")] = cg(bg.build(msgs, tools=decl, include_env=True))
            whole[(mode, "qwen35")] = cq(bq.build(msgs, tools=decl, include_env=True))
        # 声明块包裹：方言整块 − 逐件之和
        wrap = {}
        for mode, decl in (("catalog", catalog_decl), ("full", full_schemas)):
            wrap[(mode, "gemma4")] = cg(bg._build_tools_declaration(decl)) - totals[(mode, "gemma4")]
            wrap[(mode, "qwen35")] = cq(bq._build_tools_declaration(decl)) - totals[(mode, "qwen35")]

    r = row(section="fixed_block", item="环境块：日期行", level="A", chars=len(date_line),
            g4=cg(date_line), q35=cq(date_line), note=f"固定为 {date_line}（星期名长度不同 ±1）")
    r["g4_A"], r["q35_A"] = r["g4"], r["q35"]
    static = "\n".join(SYNTH_ENV_LINES)
    r = row(section="fixed_block", item="环境块：静态事实三行（OS / 时区 / locale）", level="A",
            chars=len(static) + 1, g4=cg(env_g) - cg(date_line), q35=cq(env_q) - cq(date_line),
            note="agent.environment 缺省开三项；取值为合成样例，真机随系统版本/时区略有出入")
    r["g4_A"], r["q35_A"] = r["g4"], r["q35"]
    r = row(section="fixed_block", item="工具声明块包裹（gemma4 <|tool>…<tool|>；qwen35 # Tools 头 + <tools> + 调用格式教学）",
            level="A", g4=wrap[("catalog", "gemma4")], q35=wrap[("catalog", "qwen35")],
            note=f"catalog 口径；full 口径为 g4 {wrap[('full', 'gemma4')]} / q35 {wrap[('full', 'qwen35')]}")
    r["g4_A"], r["q35_A"] = r["g4"], r["q35"]
    a_known_g = (sum(x["g4_A"] for x in tool_rows) + gts_row["g4_A"] + sp_row["g4_A"]
                 + sum(x["g4_A"] for x in rows if x["section"] == "fixed_block"))
    a_known_q = (sum(x["q35_A"] for x in tool_rows) + gts_row["q35_A"] + sp_row["q35_A"]
                 + sum(x["q35_A"] for x in rows if x["section"] == "fixed_block"))
    r = row(section="fixed_block", item="模板骨架（BOS / 轮头 / 收口 / 生成头预填，整段减各件）",
            level="A", g4=whole[("catalog", "gemma4")] - a_known_g,
            q35=whole[("catalog", "qwen35")] - a_known_q, note="差值法；含跨件边界合并的 ±几 token")
    r["g4_A"], r["q35_A"] = r["g4"], r["q35"]

    # 有条件常驻（不计入 A 合计）
    from framework.memory import notes as notes_mod
    store = notes_mod.NoteStore.__new__(notes_mod.NoteStore)
    store._notes = {"x": SimpleNamespace(name="x", type="user", description="", valid_until="",
                                         expired=lambda: False)}
    head = store.index_lines()[0]
    row(section="conditional_block", item="长期笔记索引：表头行", level="A?", chars=len(head),
        g4=cg(head), q35=cq(head), note="有任一笔记时每轮注入；每条另加 '- name (type): description'")
    row_tmpl = "- x (user): "
    row(section="conditional_block", item="长期笔记索引：每条行壳（'- name (type): '，不含名字与描述）",
        level="A?", chars=len(row_tmpl) - 1, g4=cg(row_tmpl) - cg("x"), q35=cq(row_tmpl) - cq("x"),
        note=f"上限 {notes_mod.MAX_INDEX_LINES} 行 / {notes_mod.MAX_INDEX_CHARS} 字符")
    from framework.core.task_state import TaskState
    tb = TaskState("").render(4, 3)
    row(section="conditional_block", item="任务状态块外壳（空目标空计划）", level="A?", chars=len(tb),
        g4=cg(tb), q35=cq(tb), note="多步任务期内每轮在尾部；计划行、目标、记事板另计")

    # ---------- 4. 剧本 ----------
    names = {s["name"] for s in schemas} | audit._ast_tool_names("rag_admin")
    reg = _quiet(SkillRegistry, REPO_SKILLS, tool_names=names)
    cap = None
    try:
        cfg_agent = load_section("agent") or {}
        cap = int(cfg_agent.get("observation_max_chars", 4000))
    except Exception:
        cap = 4000
    skill_files = sorted(REPO_SKILLS.glob("*.md")) + EXTRA_SKILL_FILES
    from framework.mcp.tools import skill_invoke as si_mod
    prod_desc = next(s for s in schemas if s["name"] == "skill_invoke")["description"]
    for f in skill_files:
        meta, body = parse_frontmatter(f.read_text(encoding="utf-8"), f)
        nm, desc = str(meta.get("name")), str(meta.get("description")).strip()
        result = f"Playbook for skill '{nm}' — follow it for this task:\n\n{body}"
        idx_seg = f"{nm}: {desc}"
        in_repo = reg.get(nm) is not None
        rel = f.relative_to(REPO)
        row(section="skill_desc", item=f"{nm}（{rel}）", level="A" if in_repo else "A(装了才有)",
            chars=len(idx_seg), g4=cg(idx_seg), q35=cq(idx_seg),
            note=("已含在 skill_invoke 声明内，不另计" if in_repo else
                  "数据目录装了才进 skill_invoke 索引；增量见下一行"))
        row(section="skill_body", item=f"{nm}（{rel}）", level="C", chars=len(body),
            g4=cg(body), q35=cq(body),
            note=f"经 skill_invoke 返回 {len(result)} 字符；"
                 + (f"超过 observation_max_chars {cap}，会被截断" if len(result) > cap else f"未超 {cap}"))
        if not in_repo:
            with tempfile.TemporaryDirectory() as td_:
                (Path(td_) / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
                reg2 = _quiet(SkillRegistry, REPO_SKILLS, tool_names=names, user_dir=Path(td_))
                from framework.agents import runtime
                saved = runtime.get_skill_registry()
                try:
                    runtime.set_skill_registry(reg2)
                    d2 = _quiet(si_mod.SkillInvokeTool).get_schema()
                finally:
                    runtime.set_skill_registry(saved)
            s1 = next(s for s in schemas if s["name"] == "skill_invoke")
            row(section="skill_desc", item=f"{nm}：装入后 skill_invoke 声明增量", level="A(装了才有)",
                chars=len(d2["description"]) - len(prod_desc),
                g4=cg(fmt_g(d2)) - cg(fmt_g(s1)), q35=cq(fmt_q(d2)) - cq(fmt_q(s1)),
                note="skill_invoke 是 core，装了即每轮多这些")

    # ---------- 5. 工具结果固定套话 ----------
    from framework.core.spill import truncate_observation
    phrases = []
    body10k = "\n".join(f"line {i:05d} " + "x" * 40 for i in range(250))   # 合成多行载荷
    one10k = "y" * 12000
    fake_spill = "/Users/u/Library/Application Support/MacAgent/sessions/0123456789abcdef/spill/0123456789abcdef.txt"
    for label, text, spill in (("截断中缝：未落盘", body10k, None),
                               ("截断中缝：已落盘、多行（含 file_extract 句柄）", body10k, (fake_spill, len(body10k))),
                               ("截断中缝：已落盘、单行", one10k, (fake_spill, len(one10k)))):
        t = truncate_observation(text, cap, spill)
        hn = cap * 2 // 3
        seam = t[hn:len(t) - (cap - hn)]
        phrases.append((label, seam, "数字为合成载荷；落盘路径为合成样例（真实路径长度随数据根而变）"))
    phrases.append(("skill_invoke 结果前缀", "Playbook for skill 'research' — follow it for this task:\n\n",
                    "每次 skill_invoke 成功都带"))
    reg_mod = importlib.import_module("framework.mcp.registry")
    orch = importlib.import_module("framework.core.orchestrator")
    rev = importlib.import_module("framework.core.retrieval_evidence")
    dp = importlib.import_module("framework.core.dialect_protocol")
    for label, modname, attr in (("实参预检尾句 PRECHECK_FULL_MODE_HINT", reg_mod, "PRECHECK_FULL_MODE_HINT"),
                                 ("强制作答尾注 FORCED_ANSWER_NOTE", orch, "FORCED_ANSWER_NOTE"),
                                 ("强制作答失败尾注 FORCED_ANSWER_FAILURE_NOTE", orch, "FORCED_ANSWER_FAILURE_NOTE"),
                                 ("检索未完成尾注 REPAIR_NOTE", rev, "REPAIR_NOTE"),
                                 ("任务块撤销 TASK_BLOCK_RETRACT_NOTE", dp, "TASK_BLOCK_RETRACT_NOTE"),
                                 ("滚动摘要块表头 SUMMARY_BLOCK_HEADER", None, None)):
        val = SUMMARY_BLOCK_HEADER if modname is None else getattr(modname, attr, None)
        if isinstance(val, str):
            phrases.append((label, val, "常量字符串"))
    timeout_msg = ("System Error: tool 'run_shell_command' timed out after 180s "
                   "and was abandoned. Try a lighter operation, add a shorter timeout argument, "
                   "or take a different approach.")
    phrases.append(("工具超时回执（orchestrator 内联 f-string，样例值）", timeout_msg, "按源码拼出，非导入"))
    for label, text, note in phrases:
        row(section="result_phrase", item=label, level="C", chars=len(text), g4=cg(text), q35=cq(text), note=note)

    # ---------- 合计与百分比 ----------
    # A 合计 = 所有填了 g4_A 的行（core / 元工具的完整声明 + 其余工具的目录行 + 固定块 + system）
    a_rows = [x for x in rows if x["g4_A"] != ""]
    a_g = sum(x["g4_A"] for x in a_rows)
    a_q = sum(x["q35_A"] for x in a_rows)
    for x in rows:
        if x["g4_A"] != "":
            gv, qv = x["g4_A"], x["q35_A"]
        elif x["level"].startswith("A") and x["g4"] != "":
            gv, qv = x["g4"], x["q35"]
        else:
            continue
        x["pct_A_g4"] = f"{100 * gv / a_g:.2f}"
        x["pct_A_q35"] = f"{100 * qv / a_q:.2f}"

    cols = list(rows[0].keys())
    with open(out_dir / "ledger.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # ---------- 重复句（顺带观察） ----------
    sent_map = {}
    def _texts(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "description" and isinstance(v, str):
                    yield v
                else:
                    yield from _texts(v)
        elif isinstance(node, list):
            for v in node:
                yield from _texts(v)
    for s in full_schemas:
        for t in _texts(s):
            for sent in re.split(r"(?<=[.!?。！？])\s+|\n+", t):
                sent = sent.strip()
                if len(sent) >= 30:
                    sent_map.setdefault(sent, set()).add(s["name"])
    dups = sorted(((k, v) for k, v in sent_map.items() if len(v) >= 2),
                  key=lambda kv: (-len(kv[1]) * len(kv[0]), kv[0]))

    # ---------- Markdown ----------
    L = []
    L.append("# 上下文精简第 0 期：逐件 token 账\n")
    L.append(f"生成：`benchmarks/context_economy/ledger.py`（分词器 {GEMMA4_REPO} / {QWEN35_REPO}，"
             f"HF encode, add_special_tokens=False）。core = config.yaml agent.tool_routing.core "
             f"{list(core)}" + (f"；未注册 {list(unknown)}" if unknown else "") + f"；top_k={top_k}。\n")
    L.append("## 合计\n")
    L.append("| 口径 | gemma4 | qwen35 | 预算闸打印 (g4 / q35) | 一致 |")
    L.append("|---|---:|---:|---|---|")
    for mode in ("full", "catalog"):
        eg, eq = EXPECT_BUDGET[mode]["gemma4"], EXPECT_BUDGET[mode]["qwen35"]
        ok = totals[(mode, "gemma4")] == eg and totals[(mode, "qwen35")] == eq
        L.append(f"| {mode} 逐件声明之和（{len(full_schemas) + (1 if mode == 'catalog' else 0)} 件） | "
                 f"{totals[(mode, 'gemma4')]} | {totals[(mode, 'qwen35')]} | {eg} / {eq} | {'是' if ok else '否'} |")
    L.append(f"| A 级合计（catalog 模式一轮请求的固定开销，各件之和） | {a_g} | {a_q} | — | — |")
    L.append(f"| 整段前缀实测（catalog，system+声明+环境块+生成头，一次 encode） | {whole[('catalog', 'gemma4')]} | {whole[('catalog', 'qwen35')]} | — | 与上一行差 = 0（骨架行由差值定义） |")
    L.append(f"| 整段前缀实测（full） | {whole[('full', 'gemma4')]} | {whole[('full', 'qwen35')]} | — | — |")
    L.append(f"\n系统提示词按行拆分后逐段之和 g4 {seg_sum_g} / q35 {seg_sum_q}（整段 {sp_row['g4']} / {sp_row['q35']}；差为换行与跨段合并）。\n")

    def table(title, rs, keys, hdr):
        L.append(f"## {title}\n")
        L.append("| " + " | ".join(hdr) + " |")
        L.append("|" + "---|" * len(hdr))
        for x in rs:
            L.append("| " + " | ".join(str(x[k]) for k in keys) + " |")
        L.append("")

    for x in rows:
        if x["g4_A"] != "":
            x["a_form"] = ("目录行" if x["section"] == "tool" and x["level"] == "B" else "完整")
    a_sorted = sorted(a_rows, key=lambda x: -x["g4_A"])
    cat_rows = [x for x in a_rows if x.get("a_form") == "目录行"]
    cg_sum, cq_sum = sum(x["g4_A"] for x in cat_rows), sum(x["q35_A"] for x in cat_rows)
    L.append(f"A 级构成：目录行 {len(cat_rows)} 件合计 g4 {cg_sum} / q35 {cq_sum}"
             f"（{100 * cg_sum / a_g:.1f}% / {100 * cq_sum / a_q:.1f}%）；其余各件见下表。\n")
    table("A 级（catalog 模式每轮都在），按 gemma4 降序（含逐条目录行）", a_sorted,
          ["section", "item", "core", "a_form", "g4_A", "q35_A", "pct_A_g4", "pct_A_q35"],
          ["类", "件", "core", "形态", "g4", "q35", "%A g4", "%A q35"])
    table("A?（有条件常驻，不计入 A 合计）", [x for x in rows if x["level"] == "A?"],
          ["item", "chars", "g4", "q35", "note"], ["件", "字符", "g4", "q35", "备注"])
    b_sorted = sorted([x for x in rows if x["level"] == "B"], key=lambda x: -x["g4"])
    table("B 级（非 core 工具完整声明，被路由到才出现），按 gemma4 降序", b_sorted,
          ["item", "g4", "q35", "g4_desc", "g4_params", "g4_param_desc", "g4_catalog_line", "q35_catalog_line"],
          ["工具", "g4", "q35", "g4 desc", "g4 params", "g4 参数说明", "g4 目录行", "q35 目录行"])
    table("工具逐件全表（59 件，按名）", tool_rows,
          ["item", "core", "level", "g4", "q35", "g4_desc", "q35_desc", "g4_params", "q35_params",
           "g4_param_desc", "q35_param_desc", "summary_chars", "g4_catalog_line", "q35_catalog_line"],
          ["工具", "core", "级", "g4", "q35", "g4 desc", "q35 desc", "g4 params", "q35 params",
           "g4 参数说明", "q35 参数说明", "summary 字符", "g4 目录行", "q35 目录行"])
    table("系统提示词逐段", [x for x in rows if x["section"] == "system_prompt_part"],
          ["item", "chars", "g4", "q35", "pct_A_g4"], ["段", "字符", "g4", "q35", "%A g4"])
    table("剧本", [x for x in rows if x["section"].startswith("skill")],
          ["section", "item", "level", "chars", "g4", "q35", "note"],
          ["部分", "剧本", "级", "字符", "g4", "q35", "备注"])
    table("工具结果固定套话（C 级）", [x for x in rows if x["section"] == "result_phrase"],
          ["item", "chars", "g4", "q35", "note"], ["套话", "字符", "g4", "q35", "备注"])
    L.append("## 顺带观察：在 ≥2 件工具的 description（含参数说明）里逐字重复的句子（≥30 字符）\n")
    if dups:
        for sent, tools in dups[:25]:
            L.append(f"- ×{len(tools)}（{cg(sent)} g4 tok/次）「{sent[:140]}」— {', '.join(sorted(tools))}")
    else:
        L.append("- 无")
    L.append("")
    L.append("口径说明：description / params 两列是差分值（完整声明 − 去掉该部分后的声明），二者与骨架之和 = 完整声明；"
             "「参数说明」= 只去掉参数 schema 内各 description 的差分。环境静态事实、落盘路径为合成样例。")
    (out_dir / "ledger.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"tools={len(tool_rows)} rows={len(rows)}")
    for mode in ("full", "catalog"):
        print(f"{mode}: gemma4 {totals[(mode, 'gemma4')]} qwen35 {totals[(mode, 'qwen35')]}"
              f" (expect {EXPECT_BUDGET[mode]['gemma4']} / {EXPECT_BUDGET[mode]['qwen35']})")
    print(f"A total: gemma4 {a_g} qwen35 {a_q}; whole catalog prefix {whole[('catalog', 'gemma4')]} / "
          f"{whole[('catalog', 'qwen35')]}; whole full prefix {whole[('full', 'gemma4')]} / {whole[('full', 'qwen35')]}")
    print(f"wrote {out_dir / 'ledger.csv'} and {out_dir / 'ledger.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
