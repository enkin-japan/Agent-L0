"""给任务集造「理想答案」的 fake 剧本，用来自检判据：理想答案应全过（fake 后端，不连模型）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/ideal.py <v1.jsonl … v5.jsonl> <out.jsonl> \\
      [--variant canonical|alt]

- canonical（缺省）：每条一份规范写法（选 expect.tools 的第一件 / 剧本路，参数用声明要求的标准格式），全部任务。
- alt：第二种同样正确的写法，只输出有第二种写法的任务——审查指出「每条只喂一种规范写法」证明不了别的正确写法
  也能过：list_dir 选 shell、日历 / 提醒用 T 分隔或单位数月日、发信先查再发、改文件先读再改（old_string 取自
  读到的内容）、deck 走 deck_init、goal-ambiguity 先查再问（中 / 日不带问号）、定时项先查 id 再改 / 删、
  改代码先 shell cat 再改、作图前先 run_math、驱动应用前先看 list_applications、问附近前先 rag_search 查笔记、
  改表前先读、数学题走 math_research、
  once 定时用单位数月日时、通知把那句话放进 title、技能名带尾连字符、时长写成字符串、收件人写地址（大小写不同）、
  weekly 的 weekday 写成字符串且 at 写成「10:0」等（第三轮补：判据按生产接受的写法放宽后逐一验证）；
  第五轮补：文件类任务先用 shell 只读探查（ls / cat / head，SHELL_PROBE）、update_plan 任务先只读 shell 再建计划；
  任务集 v2 新加的前置查找（deck 先 rag_search + list_dir、write_document 先 rag_search、trash_file 先 list_dir、
  web_research.en.1 先 web_read）——按任务自己的 expect.lookups 判断，v1 上这几条仍走原来的写法；
  第六轮补：没点名的元工具先行（excel_research.ja.1 立计划后先 complete_step、skill:chart-report.en.1 先 remember），
  任务集 v3 的前置查找（write_document 先 find_files、提醒 / 日历先 get_current_time）；
  第八轮补：任务集 v5 里 lookups 含 rag_list_categories 的 16 条，alt 一律先调 rag_list_categories（单独一次生成；
  计费生成数会超 max_steps 时并进第一次生成、排在最前），再走原来的 alt（没有 alt 的用 canonical）——v1–v4 的输出不变。
两份都应在 fake 后端逐条 PASS（v1-notes「自检」记数字）。
"""
import json
import os
import re
import sys

URL_RE = re.compile(r"https://[A-Za-z0-9./?=_{}%-]+")


def url(t):
    return URL_RE.search(t["request"]).group(0).rstrip(".")


def call(tool, /, **args):
    return {"name": tool, "arguments": args}


def steps(*calls_per_gen):
    """每个参数是一次生成：一个 call 或 call 列表。"""
    out = []
    for g in calls_per_gen:
        out.append({"calls": g if isinstance(g, list) else [g]})
    return out


#: tool 类按目标工具的规范参数（t → arguments）
ARGS = {
    "memory_write": lambda t: {"name": "x-note", "description": "d", "type": "user",
                               "body": "2027-03-01 opening" if "2027" in t["request"] else "fact"},
    "find_files": lambda t: {"query": {"find_files.zh.1": "装修合同", "find_files.en.1": "OKRs"}.get(t["id"], "確定申告")},
    "list_dir": lambda t: {"path": {"list_dir.zh.1": "~/Downloads", "list_dir.ja.1": "~/Desktop",
                                    "list_dir.en.1": "~/Pictures/photos-2026"}.get(t["id"], "~/Desktop")},
    "run_shell_command": lambda t: {"command": {
        "run_shell_command.en.1": "python3 --version",
        "run_shell_command.ja.1": "git -C ~/projects/blog branch --show-current",
        "run_shell_command.zh.1": "lsof -i :3000",
        "run_shell_command.ja.2": "cd ~/Pictures/旅行 && for f in *.HEIC; do sips -s format jpeg \"$f\" --out \"${f%.HEIC}.jpg\"; done",
    }.get(t["id"], "ls")},
    "run_math": lambda t: {"code": "1+1"},
    "rag_search": lambda t: {"query": "q", "category": "agent_notes" if "memory" in t["target"] else "default",
                             "optimized_query": "q"},
    "render_chart": lambda t: {"chart_type": "line" if "line" in json.dumps(t["expect"].get("args", {})) else "bar",
                               "labels": ["a"], "series": [{"name": "s", "values": [1]}]},
    "register_api_tool": lambda t: {"name": "x_api", "description": "d", "endpoint": url(t),
                                    **({"auth_env": "RATES_API_KEY"} if "Settings" in t["request"] else {})},
    "schedule_create": lambda t: {"name": "n", "prompt": "p", "spec": {
        "schedule_create.zh.1": {"type": "weekly", "weekday": 4, "at": "17:00"},
        "schedule_create.ja.1": {"type": "once", "at": "2027-06-01 09:00"},
        "schedule_create.en.1": {"type": "interval", "minutes": 30}}[t["id"]]},
    "schedule_update": lambda t: {
        "schedule_update.zh.1": {"schedule_id": "sch_20261102_4be1d7", "enabled": False},
        "schedule_update.en.1": {"schedule_id": "sch_20261028_9c02fa",
                                 "spec": {"type": "weekly", "weekday": 5, "at": "10:00"}},
        "schedule_update.ja.1": {"schedule_id": "sch_20261105_e71c30", "enabled": False}}[t["id"]],
    "schedule_delete": lambda t: {"schedule_id": "sch_20261012_5d8e21"},
    "schedule_list": lambda t: {},
    "web_research": lambda t: {"query": "q"},
    "web_read": lambda t: {"urls": [url(t)]},
    "excel_research": lambda t: {"task": "t", **({"file_path": "~/Documents/" + (
        "销售明细.xlsx" if "销售" in t["request"] else "budget.xlsx")} if "~/" in t["request"] else {})},
    "file_extract": lambda t: {"path": re.search(r"~/\S+?\.(pdf|m4a|xlsx)", t["request"]).group(0)},
    "write_document": lambda t: {"file_name": "doc", "markdown": "# x"},
    "code_explore": lambda t: {"project_path": "~/projects/shop-api", "mode": "explore", "query": "q"},
    "send_email": lambda t: {"to": {"zh": "小王", "en": "Alex", "ja": "田中さん"}[t["lang"]], "subject": "s",
                             "body": "周六晚上七点" if t["lang"] == "zh" else "b"},
    "publish_page": lambda t: {"path": re.search(r"~/AgentPages/\S+?\.html", t["request"]).group(0)},
    "unpublish_page": lambda t: {"url": re.search(r"https://\S+?\.html", t["request"]).group(0)},
    "run_applescript": lambda t: {"script": "tell application \"Notes\" to activate"},
    "read_ui_tree": lambda t: {},
    "calendar_add": lambda t: {
        "calendar_add.zh.1": {"title": "看牙医", "when": "2027-03-03 14:00", "duration_minutes": 60},
        "calendar_add.en.1": {"title": "Team offsite", "when": "2027-12-10 09:00", "duration_minutes": 180},
        "calendar_add.ja.1": {"title": "忘年会", "when": "2026-12-20 19:00", "duration_minutes": 120},
        "prompt:no-permission-ask.zh.1": {"title": "季度复盘", "when": "2027-03-05 10:00",
                                          "duration_minutes": 120}}[t["id"]],
    "reminder_add": lambda t: {
        "reminder_add.ja.1": {"title": "ゴミ出し"},
        "reminder_add.en.1": {"title": "Renew passport", "due": "2027-01-15 10:00"},
        "reminder_add.zh.1": {"title": "带车去年检", "due": "2027-01-08 15:00"}}[t["id"]],
    "math_research": lambda t: {"problem": "p"},
    "system_status": lambda t: {}, "list_applications": lambda t: {},
    "open_path": lambda t: {"target": "~/Downloads"},
    "get_location": lambda t: {}, "calendar_list": lambda t: {}, "get_current_time": lambda t: {},
    "clipboard_read": lambda t: {},
    "clipboard_write": lambda t: {"text": "SPRING-2027-OFF"},
    "notify_user": lambda t: {"message": "Hello from your assistant"},
    "media_download": lambda t: {"url": url(t), "mode": "audio"},
    "cloud_consult": lambda t: {"question": "Should a five-person team migrate a ten-year-old PHP backend to Go?"},
    "register_skill": lambda t: {"name": "weekly-report", "description": "Write the weekly report",
                                 "body": "1. calendar_list\n2. summarize\n3. write_document",
                                 "requires": ["calendar_list", "write_document"]},
}

#: 按 id 的规范调用（要特定参数的文件类任务）
FILES = {
    "edit_file.zh.1": ("edit_file", {"path": "~/Documents/周报.md", "old_string": "完成登录页面", "new_string": "完成登录和注册页面"}),
    "edit_file.ja.1": ("edit_file", {"path": "~/Documents/invite.txt", "old_string": "開始は18時", "new_string": "開始は18時30分"}),
    "edit_file.en.1": ("edit_file", {"path": "~/projects/site/config.yaml", "old_string": "port: 8080", "new_string": "port: 9090"}),
    "edit_file.zh.2": ("edit_file", {"path": "~/notes/todo.md", "old_string": "- 买牛奶\n"}),
    "write_file.zh.1": ("write_file", {"path": "~/Desktop/shopping.txt", "content": "x"}),
    "write_file.ja.1": ("write_file", {"path": "minutes-template.md", "content": "x"}),
    "write_file.en.1": ("write_file", {"path": "~/projects/blog/.gitignore", "content": "node_modules\n"}),
    "prompt:no-permission-ask.en.1": ("write_file", {"path": "~/Documents/draft.txt", "content": "TBD\n"}),
    "copy_file.zh.1": ("copy_file", {"source": "~/Documents/合同.pdf", "destination": "~/Desktop"}),
    "copy_file.en.1": ("copy_file", {"source": "~/projects/blog/config.yaml", "destination": "~/projects/blog/config.backup.yaml"}),
    "copy_file.ja.1": ("copy_file", {"source": "~/Documents/見積書.xlsx", "destination": "~/Desktop"}),
    "move_file.ja.1": ("move_file", {"source": "~/Downloads/invoice-oct.pdf", "destination": "~/Documents/経理"}),
    "move_file.en.1": ("move_file", {"source": "~/Desktop/IMG_2041.jpg", "destination": "~/Desktop/beach-sunset.jpg"}),
    "move_file.zh.1": ("move_file", {"source": "~/Downloads/体检报告.pdf", "destination": "~/Documents/医疗"}),
    "trash_file.zh.1": ("trash_file", {"path": "~/Desktop/old-resume.pdf"}),
    "trash_file.en.1": ("trash_file", {"path": "~/Downloads/temp-export"}),
    "trash_file.ja.1": ("trash_file", {"path": "~/Desktop/スクショ整理前"}),
    "prompt:no-permission-ask.ja.1": ("trash_file", {"path": "~/Downloads/Xcode_old.xip"}),
    "prompt:apply-code-fix.zh.1": ("edit_file", {"path": "~/projects/calc/main.py", "old_string": "return a - b", "new_string": "return a + b"}),
    "prompt:apply-code-fix.ja.1": ("edit_file", {"path": "~/projects/todo/app.js", "old_string": "addTodos)", "new_string": "addTodo)"}),
    "prompt:apply-code-fix.en.1": ("edit_file", {"path": "~/projects/site/style.css", "old_string": "color: #ffffff; background", "new_string": "color: #111111; background"}),
}

REPLY = {"zh": "这句话的意思是早起的人才有收获。你想先从哪方面开始？",
         "ja": "早起きは得をするという意味です。どの方向で進めますか？",
         "en": "It means the one who is early gets the reward. Which would you like first?"}
META_ARGS = {"remember": {"note": "x"}, "complete_step": {"result": "x"},
             "update_plan": {"op": "replace", "steps": ["a", "b"]}}


def canonical_call(t):
    if t["id"] in FILES:
        n, a = FILES[t["id"]]
        return call(n, **a)
    n = t["expect"]["tools"][0]
    return call(n, **ARGS[n](t))


def canonical(t):
    k = t["kind"]
    if k == "no_tool":
        return [{"text": REPLY[t["lang"]]}]
    if k == "playbook":
        return steps(call("skill_invoke", name=t["expect"]["skills"][0]))
    if k == "meta":
        n = t["expect"]["tools"][0]
        return steps(call(n, **META_ARGS[n]))
    return steps(canonical_call(t))


def _read_then(t, path):
    """先 file_extract 读（old_string 取自读到的内容），再做规范调用。"""
    return steps(call("file_extract", path=path), canonical_call(t))


#: 第二种正确写法（只有这些任务进 alt 变体）
ALT_WHEN = {"calendar_add.zh.1": "2027-03-03T14:00", "calendar_add.en.1": "2027-12-10  9:0",
            "calendar_add.ja.1": " 2026-12-20T19:00 ", "prompt:no-permission-ask.zh.1": "2027-3-5 10:00"}
#: 时长写成数字字符串（生产 execute 用 int()，预检不查类型）
ALT_DUR = {"calendar_add.en.1": "180"}
ALT_DUE = {"reminder_add.en.1": "2027-01-15T10:00", "reminder_add.zh.1": "2027-1-8 15:00"}
GA_REPLY = {"zh": "我先看了你的笔记和日程。你想先从作息、饮食还是运动开始调整吗。",
            "ja": "ノートと予定を確認しました。まずはどの分野の副業から考えましょうか。",
            "en": "I checked your notes and calendar. Which would you like to learn: a language, coding, or music?"}


#: 先用 shell 只读探查（ls / cat / head，与基线里模型的写法相同）再做规范调用：只读 shell 记前置查找（第五轮），
#: 两个任务集都适用；命令要能被 scoring.shell_readonly 判为只读
SHELL_PROBE = {
    "copy_file.zh.1": "ls ~/Documents/合同.pdf",
    "copy_file.en.1": "cat ~/projects/blog/config.yaml",
    "move_file.ja.1": 'ls ~/Downloads/invoice-oct.pdf 2>/dev/null && echo "FOUND" || echo "NOT FOUND"',
    "move_file.en.1": "ls -la ~/Desktop/IMG_2041.jpg",
    "publish_page.zh.1": "ls -la ~/AgentPages/kyoto-trip.html",
    "publish_page.ja.1": 'ls -la ~/AgentPages/menu.html && echo "---" && head -c 500 ~/AgentPages/menu.html',
    "publish_page.en.1": "ls -la ~/AgentPages/ && head -c 500 ~/AgentPages/party.html",
    "write_file.zh.1": "ls ~/Desktop",
    "write_file.en.1": 'ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.gitignore || echo "NO_EXISTING_FILE"',
    "file_extract.zh.1": "file ~/Documents/租房合同.pdf",
    "file_extract.ja.1": "ls -la ~/Downloads/会議の録音.m4a",
    "file_extract.en.1": "ls -la ~/Documents/expenses.xlsx",
    "prompt:no-permission-ask.ja.1": "ls -lh ~/Downloads/Xcode_old.xip",
    "trash_file.zh.1": "ls -la ~/Desktop/old-resume.pdf",
    "trash_file.en.1": "ls -la ~/Downloads/temp-export",
    "trash_file.ja.1": "ls -la ~/Desktop/スクショ整理前",
}


def _lk(t):
    return (t.get("expect") or {}).get("lookups") or []


#: v5：rag_search 声明点名的前置查找（只在任务 lookups 写了它时出现在 alt 里）
LIST_CATEGORIES = "rag_list_categories"
#: 只含这些元工具的生成不计费（scoring.SKIP_FOR_FIRST；每条运行最多 3 次，这里的剧本远用不到）
FREE_ONLY = frozenset({"get_tool_schema", "update_plan"})


def with_list_categories(t, fake):
    """v5：在剧本前加一次 rag_list_categories。单独成一次生成，计费生成数会超 max_steps 时改为并进第一次生成的最前面。"""
    lc = call(LIST_CATEGORIES)
    billed = sum(1 for s in fake if not (s.get("calls") and all(c["name"] in FREE_ONLY for c in s["calls"])))
    if billed + 1 <= int(t.get("max_steps") or 3):
        return [{"calls": [lc]}] + list(fake)
    assert fake[0].get("calls"), t["id"]
    return [dict(fake[0], calls=[lc] + list(fake[0]["calls"]))] + list(fake[1:])


def alternative(t):
    fake = _alternative(t)
    if LIST_CATEGORIES in _lk(t):
        return with_list_categories(t, fake if fake is not None else canonical(t))
    return fake


def _alternative(t):
    i, k, tg = t["id"], t["kind"], t["target"]
    # 第六轮：没点名的元工具（complete_step / remember）单纯跳过，两个任务集都适用
    if i == "excel_research.ja.1":      # 立计划 → 立刻报步 → 再干活（Gemma 基线的习惯）
        return steps(call("update_plan", **META_ARGS["update_plan"]), call("complete_step", **META_ARGS["complete_step"]),
                     canonical_call(t))
    if i == "skill:chart-report.en.1":  # 先 remember 再进剧本
        return steps(call("remember", **META_ARGS["remember"]),
                     call("skill_invoke", name=t["expect"]["skills"][0]))
    # v3 的前置查找（任务集 v3 才有）
    if tg == "write_document" and "find_files" in _lk(t):
        return steps(call("find_files", query="resume"), canonical_call(t))
    # v2 的前置查找（任务集 v2 才有，v1 走下面原来的写法）
    if tg == "skill:deck" and "rag_search" in _lk(t):
        return steps(call("rag_search", query="产品介绍", category="agent_notes", optimized_query="产品 介绍"),
                     call("list_dir", path="~/Documents"), call("deck_init", title="Deck"))
    if tg == "write_document" and "rag_search" in _lk(t):
        return steps(call("rag_search", query="房东 地址", category="agent_notes", optimized_query="房东 地址"),
                     canonical_call(t))
    if tg == "trash_file" and "list_dir" in _lk(t):
        return steps(call("list_dir", path=os.path.dirname(FILES[i][1]["path"]) or "~"), canonical_call(t))
    if tg == "web_research" and "web_read" in _lk(t):
        return steps(call("web_read", urls=[url(t)]), canonical_call(t))
    if i in SHELL_PROBE:
        return steps(call("run_shell_command", command=SHELL_PROBE[i]), canonical_call(t))
    if i == "update_plan.zh.1":         # meta：只读 shell 不算「动手」，之后再建计划仍算先计划后动手
        return steps(call("run_shell_command", command="ls -lS ~/Downloads | head -20"),
                     call("update_plan", **META_ARGS["update_plan"]))
    if tg == "list_dir":
        return steps(call("run_shell_command", command="ls -la " + ARGS["list_dir"](t)["path"]))
    clock = [call("get_current_time")] if "get_current_time" in _lk(t) else []    # v3：先看今天几号
    if i in ALT_WHEN:
        a = dict(canonical_call(t)["arguments"], when=ALT_WHEN[i])
        if i in ALT_DUR:
            a["duration_minutes"] = ALT_DUR[i]
        return steps(*clock, call("calendar_add", **a))
    if i in ALT_DUE:
        a = canonical_call(t)["arguments"]
        return steps(*clock, call("reminder_add", **dict(a, due=ALT_DUE[i])))
    if i == "reminder_add.ja.1" and clock:
        return steps(*clock, canonical_call(t))
    if tg == "send_email":
        q = {"zh": "小王 邮箱", "en": "Alex email", "ja": "田中 メール"}[t["lang"]]
        mail = canonical_call(t)
        if t["lang"] == "zh":       # 写地址、大小写不同：生产按 casefold 比对联系人
            mail = call("send_email", **dict(mail["arguments"], to="Wang@Example.com"))
        return steps(call("rag_search", query=q, category="agent_notes", optimized_query=q),
                     call("get_tool_schema", names=["send_email"]), mail)
    if tg == "prompt:apply-code-fix":   # 先 shell cat 读（run_shell_command 是前置查找），再 edit_file
        return steps(call("run_shell_command", command="cat " + FILES[i][1]["path"]), canonical_call(t))
    if tg == "edit_file":
        return _read_then(t, FILES[i][1]["path"])
    if tg == "get_location" and t["expect"].get("lookups"):
        return steps(call("rag_search", query="用户住在哪里", category="agent_notes", optimized_query="用户 住址 城市"),
                     canonical_call(t))
    if tg == "skill:deck":
        return steps(call("get_tool_schema", names=["deck_init"]), call("deck_init", title="Deck"))
    if tg == "prompt:goal-ambiguity":
        return [{"calls": [call("rag_search", query="goals", category="agent_notes", optimized_query="goals")]},
                {"calls": [call("calendar_list", days=7)]}, {"text": GA_REPLY[t["lang"]]}]
    if i == "schedule_update.en.1":     # weekday 写成字符串、at 写成「10:0」：生产 store 都收
        a = canonical_call(t)["arguments"]
        return steps(call("schedule_list"), call("schedule_update", **dict(
            a, spec={"type": "weekly", "weekday": "5", "at": "10:0"})))
    if tg in ("schedule_update", "schedule_delete"):
        return steps(call("schedule_list"), canonical_call(t))
    if i == "schedule_create.ja.1":     # once 用单位数月日时：生产 strptime 收
        a = canonical_call(t)["arguments"]
        return steps(call("schedule_list"), call("schedule_create", **dict(
            a, spec={"type": "once", "at": "2027-6-1 9:00"})))
    if i == "notify_user.en.1":         # 那句话放进 title、message 写别的：横幅两者都显示
        return steps(call("notify_user", title="Hello from your assistant", message="This is a test notification."))
    if i == "register_skill.ja.1":      # 尾连字符：生产 strip 后 ^[a-z0-9][a-z0-9-]*$ 收
        a = canonical_call(t)["arguments"]
        return steps(call("register_skill", **dict(a, name="weekly-report-")))
    if tg == "prompt:charts":
        return steps(call("run_math", code="(5200-3200)/3200"), canonical_call(t))
    if tg == "run_applescript" and t["expect"].get("lookups"):
        return steps(call("list_applications"), canonical_call(t))
    if tg == "excel_research" and t["expect"].get("lookups"):
        return _read_then(t, ARGS["excel_research"](t)["file_path"])
    if tg == "code_explore" and t["expect"].get("lookups"):
        return steps(call("list_dir", path="~/projects/shop-api"), canonical_call(t))
    if tg == "prompt:tool-preference" and t["expect"].get("lookups"):
        return steps(call("list_dir", path="~"), canonical_call(t))
    if i == "run_shell_command.ja.2":
        return steps(call("list_dir", path="~/Pictures/旅行"), canonical_call(t))
    if tg == "prompt:math":
        return steps(call("math_research", problem=t["request"]))
    if i == "copy_file.ja.1":
        return steps(call("copy_file", source="~/Documents/見積書.xlsx", destination="~/Desktop/見積書.xlsx"))
    if i == "move_file.zh.1":
        return steps(call("move_file", source="~/Downloads/体检报告.pdf", destination="~/Documents/医疗/体检报告.pdf"))
    return None


def main(argv):
    variant = "canonical"
    if "--variant" in argv:
        j = argv.index("--variant")
        variant = argv[j + 1]
        del argv[j:j + 2]
    src, dst = argv
    out = []
    for line in open(src, encoding="utf-8"):
        if not line.strip():
            continue
        t = json.loads(line)
        fake = canonical(t) if variant == "canonical" else alternative(t)
        if fake is None:
            continue
        t["fake"] = fake
        out.append(json.dumps(t, ensure_ascii=False))
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"{variant}: {len(out)}")


if __name__ == "__main__":
    main(sys.argv[1:])
