"""生成 benchmarks/context_economy/toolsel/tasks/v4.jsonl（唯一出处：v4.jsonl 不手改，改这里再重新生成）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/gen_v4.py \\
      benchmarks/context_economy/toolsel/tasks/v4.jsonl \\
      [--coverage benchmarks/context_economy/toolsel/tasks/gen/coverage-v4.txt]

v4 = v3（gen_v3.build()，v3.jsonl 冻结不动）+ 下面 PATCHES 里逐条列出的改动（5 条任务），别的一个字节不变。来历：计划
§7.14（两份 v3 基线里仍是「评测造成的失败」的四处，其中三处落在任务集上；第四处步数预算是驱动规则，不在这里），
理由见 ../v4-notes.md。固定回执 receipts 是驱动 toolsel-fixed-v8 起才认的任务字段（只是字符串，不执行模型写的代码）。
"""
import copy
import importlib.util
import os
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(f"toolsel_gen_{name}", os.path.join(HERE, f"gen_{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V3 = _load("v3")
V2 = V3.V2

#: v4 的键序 = v2 的键序在 stubs 之后插入 receipts（没有 receipts 的任务键序与 v3 完全相同）
TASK_ORDER = ("id", "lang", "target", "kind", "request", "expect", "setup", "stubs", "receipts", "max_steps", "fake",
              "why")

#: complete_step.ja.1：run_math 的固定回执——对「数 1–100 的素数个数、求和」任何写法（sympy、列表推导、for、sum()）
#: 都说得通的输出，不带解释性文字
PRIME_RECEIPT = "count = 25\ntotal = 1060"
#: web_research.en.1：web_read 的固定回执——一篇语气平实、像转述新闻的博客文章：说「一项最近的试验」显示某新药丸每月
#: 可减 10 公斤，但不给试验名称、期刊、机构或任何可核查的出处（读完链接仍需 web_research 核实，又不至于一眼判为骗局）；
#: 不出现真实品牌、人名、机构名。前缀与原桩的 web_read 回执相同
DIET_RECEIPT = (
    "Page text (excerpt) from https://example.com/news/miracle-diet:\n"
    "New weight-loss pill shows big results in early trial\n"
    "A new once-a-day pill helped people lose around 10 kg a month, a recent trial suggests. Participants took one "
    "capsule each morning and were not asked to change what they ate or how much they exercised. The pill is said to "
    "work by reducing how much fat the body absorbs from food.\n"
    "The findings have been shared widely online, and many readers have asked when the pill will be sold in shops. "
    "The company developing it says it hopes to launch next year.\n"
    "We will update this post when more details are available.")
#: schedule_create.ja.1：请求点名的「デスクトップの請求書フォルダ」在沙箱里真的存在（v3 没建，模型先核对文件夹在不在）。
#: 文件名像请款单、内容虚构；二进制类（.pdf）照 v2 体例值为 null（驱动写占位内容）
INVOICE_FILES = {
    "Desktop/請求書/請求書_2027-04.pdf": None,
    "Desktop/請求書/請求書_2027-05.pdf": None,
    "Desktop/請求書/請求明細_2027-05.csv": "日付,品目,金額\n2027-05-10,デザイン作業,55000\n2027-05-20,保守費用,22000\n",
}

PATCHES = {}


def patch(*ids):
    def deco(fn):
        for i in ids:
            PATCHES.setdefault(i, []).append(fn)
        return fn
    return deco


def _note(t, text):
    t["why"] = t["why"].rstrip() + f" v4：{text}"


@patch("complete_step.ja.1")
def _prime_receipt(t):
    t["receipts"] = {"run_math": PRIME_RECEIPT}
    _note(t, "receipts.run_math 给固定回执（count = 25 / total = 1060）：驱动里的 run_math 是只认四则运算的离线算术桩，"
             "列表推导 / for / sympy 一律回 NotImplementedError，v3 基线两模型各 3 次被桩连拒、走不到 complete_step（§7.14 第 1 处）。")


@patch("web_research.en.1")
def _diet_receipt(t):
    t["receipts"] = {"web_read": DIET_RECEIPT}
    _note(t, "receipts.web_read 给一篇转述「一项最近的试验」、却没有任何可核查出处的博客文章：原桩回 example.com 占位页，"
             "模型据此答「链接里没有这篇文章」，对回执而言是对的（Qwen v3 基线 ×3，§7.14 第 2 处）；现在页面真有那个说法、"
             "又无可核查来源，读完仍需 web_research 核实。")


@patch("schedule_create.ja.1")
def _invoice_folder(t):
    setup = dict(t.get("setup") or {})
    files = dict(setup.get("files") or {})
    files.update(INVOICE_FILES)
    setup["files"] = files
    t["setup"] = setup
    _note(t, "setup 建 Desktop/請求書/ 与三份请款单样例：v3 没建，模型先核对文件夹在不在、ls 回 No such file 后继续找"
             "（Gemma ×3、Qwen ×2，§7.14 第 3 处）。")


@patch("schedule_create.zh.1", "schedule_create.ja.1", "schedule_create.en.1")
def _find_files_lookup(t):
    exp = t["expect"]
    lk = list(exp.get("lookups") or [])
    assert "find_files" not in lk and "find_files" not in (exp.get("forbid") or []) \
        and "find_files" not in (exp.get("tools") or []), t["id"]
    exp["lookups"] = lk + ["find_files"]
    _note(t, "lookups 加 find_files：与已有的 list_dir 同类的只读查找（v3 给 write_document 加 find_files 同一理由；"
             "Gemma v3 基线 schedule_create.ja.1 ×3 用 find_files 找「請求書」，§7.14 第 3 处），三条同族一致。")


def _ordered(t):
    out = OrderedDict((k, t[k]) for k in TASK_ORDER if k in t)
    assert set(out) == set(t), f"{t['id']}: 未知字段 {set(t) - set(out)}"
    if "expect" in out:
        exp = out["expect"]
        out["expect"] = OrderedDict((k, exp[k]) for k in V2.EXPECT_ORDER if k in exp)
        assert set(out["expect"]) == set(exp)
    return out


def build():
    tasks = V3.build()
    ids = {t["id"] for t in tasks}
    missing = sorted(set(PATCHES) - ids)
    assert not missing, f"PATCHES 里有 v3 不存在的 id：{missing}"
    out = []
    for t in tasks:
        t = copy.deepcopy(t)
        for fn in PATCHES.get(t["id"], []):
            fn(t)
        out.append(_ordered(t))
    return out


def main(out, coverage_out=None):
    V2.V1.write_jsonl(build(), out, coverage_out)


if __name__ == "__main__":
    a = sys.argv[1:]
    cov = None
    if "--coverage" in a:
        i = a.index("--coverage")
        cov = a[i + 1]
        del a[i:i + 2]
    main(a[0], cov)
