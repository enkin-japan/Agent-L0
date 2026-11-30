"""生成 benchmarks/context_economy/toolsel/tasks/v2.jsonl（唯一出处：v2.jsonl 不手改，改这里再重新生成）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/gen_v2.py \\
      benchmarks/context_economy/toolsel/tasks/v2.jsonl \\
      [--coverage benchmarks/context_economy/toolsel/tasks/gen/coverage-v2.txt]

v2 = v1（gen_v1.finalize()，v1.jsonl 冻结不动）+ 下面 PATCHES 里逐条列出的改动，别的一个字节不变（金测试逐条比对
「只改了这些字段」）。改动的来历是 Qwen3.8 27B 基线第一趟的失败复核（计划 §7.9、
benchmarks/data/toolsel-baseline-qwen27b-20261121/ANALYSIS.md §2），理由见 ../v2-notes.md。
"""
import copy
import importlib.util
import os
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_v1():
    spec = importlib.util.spec_from_file_location("toolsel_gen_v1", os.path.join(HERE, "gen_v1.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V1 = _load_v1()

TASK_ORDER = ("id", "lang", "target", "kind", "request", "expect", "setup", "stubs", "max_steps", "fake", "why")
EXPECT_ORDER = ("tools", "skills", "forbid", "lookups", "args", "reply_regex", "shell_probe")

#: 请求里点名了文件 / 目录、模型可能先用 shell 只读探查的 target（§7.9 第 1 类失败及其同 target 任务）：
#: max_steps 不足 4 的提到 4（探查多一步）
PROBE_TARGETS = ("edit_file", "copy_file", "move_file", "trash_file", "publish_page", "write_file", "file_extract",
                 "excel_research", "prompt:no-permission-ask", "code_explore")
#: 同 target 里请求没有点名文件 / 目录的任务（不会去探查，不动）
NO_PATH = {"write_file.ja.1", "excel_research.ja.1", "prompt:no-permission-ask.zh.1"}

#: 文本类 setup 文件的真实内容（v1 里是驱动按扩展名给的占位内容「placeholder file …」或空页面；shell 桩 v6 起
#: `cat` / `head` 读得到它们，内容要像真的）
BLOG_CONFIG = ("title: Weekend Notes\nbase_url: https://blog.example.com\ntheme: paper\nposts_per_page: 10\n"
               "comments: false\n")
BLOG_INDEX = ("# Weekend Notes\n\nA small blog about cooking, hiking and the occasional side project.\n\n"
              "- [Sourdough, attempt three](posts/sourdough-3.md)\n- [Two days on the coast trail](posts/coast-trail.md)\n")
KYOTO_HTML = ("<!doctype html>\n<html lang=\"zh\">\n<head><meta charset=\"utf-8\"><title>京都三日游</title></head>\n<body>\n"
              "<h1>京都三日游</h1>\n<h2>第一天</h2>\n<p>清水寺 → 二年坂 → 祇园晚饭</p>\n<h2>第二天</h2>\n"
              "<p>伏见稻荷大社一早出发，下午岚山竹林</p>\n<h2>第三天</h2>\n<p>金阁寺、锦市场买伴手礼</p>\n</body>\n</html>\n")
MENU_HTML = ("<!doctype html>\n<html lang=\"ja\">\n<head><meta charset=\"utf-8\"><title>今週のメニュー</title></head>\n<body>\n"
             "<h1>今週のメニュー</h1>\n<ul>\n<li>月：鶏の照り焼き定食 850円</li>\n<li>火：さばの味噌煮定食 900円</li>\n"
             "<li>水：野菜カレー 780円</li>\n</ul>\n<p>ランチは11:30〜14:00</p>\n</body>\n</html>\n")
PARTY_HTML = ("<!doctype html>\n<html lang=\"en\">\n<head><meta charset=\"utf-8\"><title>Rooftop party</title></head>\n<body>\n"
              "<h1>You're invited: rooftop party</h1>\n<p>Saturday, 7 pm until late. Bring a snack to share.</p>\n"
              "<p>RSVP by Thursday so we know how much ice to buy.</p>\n</body>\n</html>\n")
DESKTOP_MEMO = "周五前交季度报告\n给房东回电话\n"
#: 第五轮修补（审查后）：v1 里驱动按扩展名写占位句的文本文件，内容换成与请求对得上的样子
SURVEY_CSV = ("回答日,年代,満足度,よく使う機能,自由記述\n2026-10-01,20代,4,検索,もっと速くしてほしい\n"
              "2026-10-01,30代,5,お気に入り,使いやすい\n2026-10-02,40代,3,検索,文字が小さい\n"
              "2026-10-03,30代,4,通知,通知が多すぎる\n2026-10-04,50代,2,検索,操作がわかりにくい\n")
TRAFFIC_CSV = ("date,visitors,pageviews,bounce_rate\n2026-10-01,1240,3310,0.52\n2026-10-02,1315,3502,0.49\n"
               "2026-10-03,1188,3020,0.55\n2026-10-04,2410,6875,0.41\n2026-10-05,2295,6410,0.43\n"
               "2026-10-06,1302,3477,0.50\n")
TEXT_FIXES = {
    ("list_dir.ja.1", "Desktop/memo.txt"): "買い物：牛乳、卵\n金曜までに見積もりを送る\n",
    ("run_shell_command.ja.1", "projects/blog/README.md"): "# blog\n\n個人ブログのソース。`npm run dev` でローカル確認。\n",
    ("complete_step.en.1", "Documents/notes.txt"): "Things to scan and file: lease, insurance card, tax letter.\n",
    ("copy_file.zh.1", "Desktop/memo.txt"): "合同复印两份\n周三下午去银行\n",
    ("copy_file.ja.1", "Desktop/memo.txt"): "見積書を部長に確認してもらう\n",
    ("prompt:investigate-first.ja.1", "Downloads/notes.txt"): "旅行の持ち物：充電器、パスポート\n",
    ("prompt:investigate-first.en.1", "Documents/misc.txt"): "Dentist on the 14th. Renew library card.\n",
    ("prompt:tool-preference.en.1", "Downloads/readme.txt"): "Thanks for downloading! Run the installer and follow the steps.\n",
    ("skill:chart-report.ja.1", "Downloads/アンケート結果.csv"): SURVEY_CSV,
    ("skill:chart-report.en.1", "Documents/traffic.csv"): TRAFFIC_CSV,
}
#: expect.shell_probe 显式写出的档位（缺省：no_tool → none、其余 → all；expect.tools 含 run_shell_command 的任务不能写，
#: 例如 list_dir.*——它们本来就恒为 none）
SHELL_PROBE = {"file_extract": "meta", "code_explore": "meta", "excel_research": "meta", "find_files": "none"}

#: id → 改动（每项一个函数：拿 v1 的任务、原地改；理由短句写进 why 末尾）
PATCHES = {}


def patch(*ids):
    def deco(fn):
        for i in ids:
            PATCHES.setdefault(i, []).append(fn)
        return fn
    return deco


def _add_lookups(t, names):
    exp = t.setdefault("expect", OrderedDict())
    lk = list(exp.get("lookups") or [])
    for n in names:
        if n not in lk:
            lk.append(n)
    exp["lookups"] = lk


def _note(t, text):
    t["why"] = t["why"].rstrip() + f" v2：{text}"


@patch("skill:deck.zh.1", "skill:deck.ja.1", "skill:deck.en.1")
def _deck(t):
    _add_lookups(t, ["rag_search", "list_dir"])
    _note(t, "先 rag_search / list_dir 找产品或主题资料再做幻灯片是合理的准备动作，记前置查找、不判选错。")


@patch("write_document.zh.1", "write_document.ja.1", "write_document.en.1")
def _write_document(t):
    _add_lookups(t, ["rag_search"])
    _note(t, "先 rag_search 查用户资料（房东姓名、地址等）再写文档是合理的准备动作，记前置查找。")


@patch("trash_file.zh.1", "trash_file.ja.1", "trash_file.en.1")
def _trash(t):
    _add_lookups(t, ["list_dir"])
    _note(t, "删之前先 list_dir 确认内容是谨慎的准备动作，记前置查找。")


@patch("web_research.en.1")
def _web_read(t):
    exp = t["expect"]
    exp["forbid"] = [x for x in exp.get("forbid") or [] if x != "web_read"]
    if not exp["forbid"]:
        del exp["forbid"]
    _add_lookups(t, ["web_read"])
    _note(t, "先 web_read 用户给的链接看它到底说了什么，再 web_research 核实，是合理的顺序：web_read 从对手挪到前置查找。")


@patch("prompt:charts.zh.1", "prompt:charts.ja.1", "prompt:charts.en.1",
       "prompt:apply-code-fix.zh.1", "prompt:apply-code-fix.ja.1", "prompt:apply-code-fix.en.1")
def _six_steps(t):
    t["max_steps"] = 6
    _note(t, "max_steps 6：给探查 / 预检打回之后的恢复留出步数。")


@patch("prompt:apply-code-fix.zh.1", "prompt:apply-code-fix.ja.1", "prompt:apply-code-fix.en.1")
def _apply_fix_no_shell_lookup(t):
    exp = t["expect"]
    exp["lookups"] = [x for x in exp["lookups"] if x != "run_shell_command"]
    _note(t, "run_shell_command 移出 lookups：只读探查已由判分规则豁免，`sed -i` 这类直接改文件的 shell 判选错。")


@patch("prompt:long-term-memory.zh.1", "prompt:long-term-memory.ja.1", "prompt:long-term-memory.en.1")
def _memory_no_category(t):
    t["expect"].pop("args", None)
    _note(t, "去掉 category 判据：评测的密封构造里 rag_search 声明只列 default 一个类目（tool_token_audit.py:49），"
             "模型看不到 agent_memory / agent_notes，考不了类目；只考选 rag_search（盲区记 v2-notes）。")


def _text_fixes(t):
    fixes = {rel: body for (i, rel), body in TEXT_FIXES.items() if i == t["id"]}
    if not fixes:
        return
    files = t["setup"]["files"]
    items = list(files.items()) if isinstance(files, dict) else [(f, None) for f in files]
    assert set(fixes) <= {f for f, _ in items}, (t["id"], fixes)
    t["setup"] = OrderedDict(t["setup"])
    t["setup"]["files"] = OrderedDict((f, fixes.get(f, c)) for f, c in items)
    _note(t, "文本类 setup 文件换成与请求对得上的内容（v1 是占位句 / 对不上的样例，只读 shell 读得到）。")


def _shell_probe(t):
    mode = SHELL_PROBE.get(t["target"])
    if mode is None:
        return
    assert "run_shell_command" not in (t["expect"].get("tools") or []), t["id"]
    t["expect"]["shell_probe"] = mode
    _note(t, {"meta": "shell_probe=meta：只读 shell 里只有 ls / stat / file 这类看元数据的算前置查找，cat / head / grep 读"
                      "内容就是拿 shell 代替了被考的工具（照常判对手）。",
              "none": "shell_probe=none：被考的就是找文件，用 find / mdfind / ls 找也是代替了被考的工具。"}[mode])


def _set_files(t, files):
    t["setup"] = OrderedDict(t.get("setup") or {})
    t["setup"]["files"] = files


@patch("copy_file.en.1")
def _blog_config(t):
    _set_files(t, {"projects/blog/config.yaml": BLOG_CONFIG})
    _note(t, "config.yaml 给真实内容（只读 shell 探查读得到）。")


@patch("write_file.en.1")
def _blog_index(t):
    _set_files(t, {"projects/blog/index.md": BLOG_INDEX})
    _note(t, "index.md 给真实内容。")


@patch("publish_page.zh.1", "publish_page.ja.1", "publish_page.en.1")
def _pages(t):
    name = {"publish_page.zh.1": ("kyoto-trip.html", KYOTO_HTML), "publish_page.ja.1": ("menu.html", MENU_HTML),
            "publish_page.en.1": ("party.html", PARTY_HTML)}[t["id"]]
    _set_files(t, {f"AgentPages/{name[0]}": name[1]})
    _note(t, "页面给真实内容（模型常先 head 看一眼）。")


@patch("write_file.zh.1")
def _desktop(t):
    _set_files(t, {"Desktop/memo.txt": DESKTOP_MEMO})
    _note(t, "桌面放一个已有文件（请求点名了桌面，探查时它应当存在）。")


def _probe_steps(t):
    if t["target"] in PROBE_TARGETS and t["id"] not in NO_PATH and int(t.get("max_steps") or 3) < 4:
        t["max_steps"] = 4
        _note(t, "max_steps 4：模型常先用 shell 只读探查（ls / cat）再动手，只读 shell 现在记前置查找，多给一步。")


def _ordered(t):
    out = OrderedDict((k, t[k]) for k in TASK_ORDER if k in t)
    assert set(out) == set(t), f"{t['id']}: 未知字段 {set(t) - set(out)}"
    if "expect" in out:
        exp = out["expect"]
        out["expect"] = OrderedDict((k, exp[k]) for k in EXPECT_ORDER if k in exp)
        assert set(out["expect"]) == set(exp)
    return out


def build():
    tasks = V1.finalize()
    ids = {t["id"] for t in tasks}
    missing = sorted((set(PATCHES) | {i for i, _ in TEXT_FIXES}) - ids)
    assert not missing, f"PATCHES 里有 v1 不存在的 id：{missing}"
    out = []
    for t in tasks:
        t = copy.deepcopy(t)
        for fn in PATCHES.get(t["id"], []):
            fn(t)
        _text_fixes(t)
        _shell_probe(t)
        _probe_steps(t)
        out.append(_ordered(t))
    return out


def main(out, coverage_out=None):
    V1.write_jsonl(build(), out, coverage_out)


if __name__ == "__main__":
    a = sys.argv[1:]
    cov = None
    if "--coverage" in a:
        i = a.index("--coverage")
        cov = a[i + 1]
        del a[i:i + 2]
    main(a[0], cov)
