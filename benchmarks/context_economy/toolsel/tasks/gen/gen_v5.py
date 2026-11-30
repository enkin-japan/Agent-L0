"""生成 benchmarks/context_economy/toolsel/tasks/v5.jsonl（唯一出处：v5.jsonl 不手改，改这里再重新生成）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/gen_v5.py \\
      benchmarks/context_economy/toolsel/tasks/v5.jsonl \\
      [--coverage benchmarks/context_economy/toolsel/tasks/gen/coverage-v5.txt]

v5 = v4（gen_v4.build()，v4.jsonl 冻结不动）+ 下面 PATCHES 里逐条列出的改动，别的一个字节不变。来历：计划 §7.22
（第八轮：驱动 toolsel-fixed-v9 起评测注册表补齐 rag_admin 7 件）。只有两类改动：
1. 凡 expect.lookups 里有 rag_search、或 target 是 rag_search 的任务，expect.lookups 末尾加 rag_list_categories——
   rag_search 声明的 category 说明点名它是查当前类别的办法（前置只读查找）。其它 rag_admin 工具不进任何任务。
2. run_shell_command.en.1 的 why 引的旧声明原文「PRIMARY tool」改成现行声明的说法（why 不进模型输入、不进判分）。
理由见 ../v5-notes.md。
"""
import copy
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(f"toolsel_gen_{name}", os.path.join(HERE, f"gen_{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V4 = _load("v4")
V2 = V4.V2

LIST_CATEGORIES = "rag_list_categories"
#: 第 1 类：v4 里 expect.lookups 含 rag_search 的 13 条 + target 为 rag_search 的 3 条（build() 断言这张表与 v4 现算的
#: 集合相同，v4 冻结，表不会漂）
RAG_LOOKUP_IDS = ("rag_search.zh.1", "rag_search.ja.1", "rag_search.en.1",
                  "write_document.zh.1", "write_document.ja.1", "write_document.en.1",
                  "send_email.zh.1", "send_email.en.1", "send_email.ja.1",
                  "get_location.zh.1",
                  "skill:deck.zh.1", "skill:deck.ja.1", "skill:deck.en.1",
                  "prompt:goal-ambiguity.zh.1", "prompt:goal-ambiguity.ja.1", "prompt:goal-ambiguity.en.1")
#: 第 2 类：why 里的旧声明引文 → 现行声明（shell_exec.py RunShellCommandTool.description）的说法
SHELL_WHY_ID = "run_shell_command.en.1"
OLD_SHELL_QUOTE = "「PRIMARY tool… system queries」"
NEW_SHELL_QUOTE = "「your general-purpose tool when no dedicated tool covers the job (… system queries)」"

PATCHES = {}


def patch(*ids):
    def deco(fn):
        for i in ids:
            PATCHES.setdefault(i, []).append(fn)
        return fn
    return deco


def _note(t, text):
    t["why"] = t["why"].rstrip() + f" v5：{text}"


def needs_list_categories(t):
    """第 1 类的判据（对 v4 的任务现算）：expect.lookups 含 rag_search，或 target 是 rag_search。"""
    exp = t.get("expect") or {}
    return t["target"] == "rag_search" or "rag_search" in (exp.get("lookups") or [])


@patch(*RAG_LOOKUP_IDS)
def _list_categories_lookup(t):
    exp = t.setdefault("expect", {})
    lk = list(exp.get("lookups") or [])
    assert needs_list_categories(t), t["id"]
    assert LIST_CATEGORIES not in lk and LIST_CATEGORIES not in (exp.get("forbid") or []) \
        and LIST_CATEGORIES not in (exp.get("tools") or []), t["id"]
    exp["lookups"] = lk + [LIST_CATEGORIES]
    _note(t, "lookups 加 rag_list_categories：驱动 toolsel-fixed-v9 起注册表含 rag_admin 7 件（RAG 在线时的生产形态），"
             "rag_search 声明的 category 说明点名用它查当前类别，先调它属前置只读查找。")


@patch(SHELL_WHY_ID)
def _shell_why(t):
    assert t["why"].count(OLD_SHELL_QUOTE) == 1, t["why"]
    t["why"] = t["why"].replace(OLD_SHELL_QUOTE, NEW_SHELL_QUOTE)
    _note(t, "why 的声明引文改成现行 run_shell_command 声明的原文；判据不变。")


def build():
    tasks = V4.build()
    ids = {t["id"] for t in tasks}
    missing = sorted(set(PATCHES) - ids)
    assert not missing, f"PATCHES 里有 v4 不存在的 id：{missing}"
    want = {t["id"] for t in tasks if needs_list_categories(t)}
    assert want == set(RAG_LOOKUP_IDS), f"RAG_LOOKUP_IDS 与 v4 现算的集合不同：{sorted(want ^ set(RAG_LOOKUP_IDS))}"
    out = []
    for t in tasks:
        t = copy.deepcopy(t)
        for fn in PATCHES.get(t["id"], []):
            fn(t)
        out.append(V4._ordered(t))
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
