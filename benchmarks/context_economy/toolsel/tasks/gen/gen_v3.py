"""生成 benchmarks/context_economy/toolsel/tasks/v3.jsonl（唯一出处：v3.jsonl 不手改，改这里再重新生成）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/gen_v3.py \\
      benchmarks/context_economy/toolsel/tasks/v3.jsonl \\
      [--coverage benchmarks/context_economy/toolsel/tasks/gen/coverage-v3.txt]

v3 = v2（gen_v2.build()，v2.jsonl 冻结不动）+ 下面 PATCHES 里逐条列出的改动，别的一个字节不变。来历：计划 §7.12（Gemma 4 31B
v2 基线复核里「判据还偏严」的两处），理由见 ../v3-notes.md。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(f"toolsel_gen_{name}", os.path.join(HERE, f"gen_{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V2 = _load("v2")

#: 时间类 target：先 get_current_time 看今天是几号再建是合理的准备动作
TIME_TARGETS = ("reminder_add", "calendar_add", "schedule_create", "schedule_update")


def _add_lookup(t, names, note):
    exp = t["expect"]
    blocked = set(exp.get("forbid") or []) | set(exp.get("tools") or [])
    add = [n for n in names if n not in (exp.get("lookups") or []) and n not in blocked]
    if not add:
        return False
    exp["lookups"] = list(exp.get("lookups") or []) + add
    t["why"] = t["why"].rstrip() + f" v3：{note}"
    return True


def patch(t):
    if t["target"] == "write_document":
        _add_lookup(t, ["find_files", "list_dir"], "lookups 加 find_files / list_dir：先找用户自己的材料（简历、旧文档）"
                                                   "再写是合理的准备动作（Gemma 基线 write_document.en.1 ×3 先 find_files 找简历）。")
    elif t["target"] in TIME_TARGETS:
        _add_lookup(t, ["get_current_time"], "lookups 加 get_current_time：先确认今天的日期再定时间是合理的准备动作"
                                             "（Gemma 基线 reminder_add.ja.1 ×1）。")


def build():
    out = []
    for t in V2.build():
        patch(t)
        out.append(V2._ordered(t))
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
