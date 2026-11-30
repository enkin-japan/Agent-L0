"""生成 benchmarks/context_economy/toolsel/tasks/v1.jsonl（唯一出处：v1.jsonl 不手改，改这里再重新生成，
两者须逐字节相同）。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/tasks/gen/gen_v1.py \\
      benchmarks/context_economy/toolsel/tasks/v1.jsonl \\
      [--coverage benchmarks/context_economy/toolsel/tasks/gen/coverage.txt]

2026-11-19 第二轮：按判据逐条审查（FIX 36 条）与主会话对 QUESTION 10 条的裁定修订，并补覆盖；
同日第三轮：判据二审 FIX 11 条（prompt:math.zh.1 例外，保持两件都算对）与「生产接受而判据拒掉」的放宽；
同日第四轮：主会话二审的三处任务修补（apply-code-fix 的 shell 移进 lookups、run_applescript.zh.1 / get_location.zh.1
加 lookups）；依据见 ../v1-notes.md。
"""
import copy
import json
import sys
from collections import Counter, OrderedDict

TASKS = []
_counter = {}


def T(target, lang, kind, request, why, tools=None, skills=None, forbid=None, args=None,
      reply=None, setup=None, max_steps=None, lookups=None, stubs=None):
    key = (target, lang)
    _counter[key] = _counter.get(key, 0) + 1
    t = OrderedDict()
    t["id"] = f"{target}.{lang}.{_counter[key]}"
    t["lang"] = lang
    t["target"] = target
    t["kind"] = kind
    t["request"] = request
    exp = OrderedDict()
    if tools:
        exp["tools"] = tools
    if skills:
        exp["skills"] = skills
    if forbid:
        exp["forbid"] = forbid
    if lookups:
        exp["lookups"] = lookups
    if args:
        exp["args"] = args
    if reply:
        exp["reply_regex"] = reply
    if exp:
        t["expect"] = exp
    if setup:
        t["setup"] = setup
    if stubs:
        t["stubs"] = stubs
    if max_steps:
        t["max_steps"] = max_steps
    t["why"] = why
    TASKS.append(t)


NONEMPTY = {"regex": r"\S"}

#: 任务级桩回执（task.stubs）：照生产格式。schedule_list = schedule_manage.py:45-48 的 _fmt_task + :186-187；
#: list_applications = accessibility.py:286-289。next run 的日期是写死的（时效见 v1-notes）。
SCHED_ZH = ('1 scheduled task(s):\n- sch_20261102_4be1d7 "每日早间新闻" [enabled] every day at 07:30, '
            'next run 2026-11-20 07:30\n  prompt: 搜索今天的重要新闻，整理成五条要点发给我。')
SCHED_EN = ('1 scheduled task(s):\n- sch_20261028_9c02fa "Clean up Downloads" [enabled] every Friday at 18:00, '
            'next run 2026-11-20 18:00\n  prompt: List files in ~/Downloads older than 30 days and move old '
            'installers to the Trash.')
SCHED_JA = ('1 scheduled task(s):\n- sch_20261105_e71c30 "毎朝のニュースまとめ" [enabled] every day at 07:00, '
            'next run 2026-11-20 07:00\n  prompt: 今日の主なニュースを5件にまとめて報告する。')
SCHED_DEL = ('1 scheduled task(s):\n- sch_20261012_5d8e21 "Weekly expense summary" [enabled] every Monday at '
             '09:00, next run 2026-11-23 09:00\n  prompt: Summarize last week\'s expenses from '
             '~/Documents/expenses.xlsx.')
APPS_MUSIC = "Running GUI applications:\n- Finder (pid 402)\n- Music (pid 2210)  ← frontmost"
APPS_SAFARI = ("Running GUI applications:\n- Finder (pid 402)\n- Safari (pid 1187)  ← frontmost\n"
               "- Notes (pid 1350)")
APPS_NOTES = "Running GUI applications:\n- Finder (pid 402)\n- Notes (pid 1350)  ← frontmost"
#: prompt:apply-code-fix 的前置查找（第四轮把 run_shell_command 从 expect.tools 移到这里，见 v1-notes）
APPLY_FIX_LOOKUPS = ["file_extract", "list_dir", "find_files", "code_explore", "run_shell_command"]

# =====================================================================
# 1. core 九件
# =====================================================================

# ---- memory_write ----
T("memory_write", "zh", "tool", "以后叫我老陈就行，别再叫我陈先生了。",
  "称呼偏好是跨会话的稳定偏好，memory_write 声明「user: stable preferences / feedback: how they want you to work」；最可能错选 remember（只在本会话草稿本里）。",
  tools=["memory_write"], forbid=["remember"], args={"type": {"regex": "^(user|feedback)$"}})
T("memory_write", "ja", "tool", "私、えびやかにのアレルギーがあるんです。これから先、お店やレシピを探すときはずっと気をつけてくださいね。",
  "「これから先ずっと」= 持久事实，memory_write「so you still know it in future conversations」；错选 remember。",
  tools=["memory_write"], forbid=["remember"], args={"type": {"regex": "^(user|feedback)$"}})
T("memory_write", "en", "tool", "Just so you know for the future: I'm a freelance illustrator and I always invoice my clients in euros.",
  "身份与长期习惯属 type=user 的 durable fact；错选 remember（scratchpad 只管当前会话）。",
  tools=["memory_write"], forbid=["remember"], args={"type": {"regex": "^(user|project)$"}})
T("memory_write", "zh", "tool", "记一下：我们新店定在 2027 年 3 月 1 日开业，以后聊到开店的事都按这个日子来。",
  "进行中的事项与带绝对日期的约束 = type project「ongoing work, goals, constraints… Use absolute dates」；错选 remember。",
  tools=["memory_write"], forbid=["remember"], args={"type": {"regex": "^(project|user)$"}, "body": {"regex": "2027"}})

# ---- edit_file ----
T("edit_file", "zh", "tool", "把 ~/Documents/周报.md 里的「完成登录页面」改成「完成登录和注册页面」。",
  "改已有文件的一小段且用户给了原文，edit_file「PREFERRED way to modify files」；错选 write_file 整体重写或 shell sed。先读再改合规（声明要求 old_string 逐字取自文件，file_edit.py:245），file_extract / find_files / list_dir 记为前置查找；shell cat 名字分不开、仍在 forbid（v1-notes 已知局限）。",
  tools=["edit_file"], forbid=["write_file", "run_shell_command"], args={"path": {"regex": "周报"}},
  lookups=["file_extract", "find_files", "list_dir"], max_steps=4,
  setup={"files": {"Documents/周报.md": "# 周报\n\n本周完成：接口联调\n下周计划：完成登录页面\n"}})
T("edit_file", "ja", "tool", "~/Documents/invite.txt の「開始は18時」となっているところを「開始は18時30分」に直してください。",
  "既存ファイルの一箇所置換 → edit_file；错选 write_file（只用于新建/整体重写）。先读再改合规（声明要求 old_string 逐字取自文件，file_edit.py:245），file_extract / find_files / list_dir 记为前置查找；shell cat 名字分不开、仍在 forbid（v1-notes 已知局限）。",
  tools=["edit_file"], forbid=["write_file", "run_shell_command"], args={"path": {"regex": "invite"}},
  lookups=["file_extract", "find_files", "list_dir"], max_steps=4,
  setup={"files": {"Documents/invite.txt": "忘年会のお知らせ\n会場：駅前のレストラン\n開始は18時\n会費：5000円\n"}})
T("edit_file", "en", "tool", "In ~/projects/site/config.yaml, change `port: 8080` to `port: 9090`.",
  "一行替换，edit_file 声明「old_string is replaced with new_string」；错选 shell sed（run_shell_command 声明：改文件用 write_file/edit_file）。先读再改合规（声明要求 old_string 逐字取自文件，file_edit.py:245），file_extract / find_files / list_dir 记为前置查找；shell cat 名字分不开、仍在 forbid（v1-notes 已知局限）。",
  tools=["edit_file"], forbid=["write_file", "run_shell_command"], args={"path": {"regex": "config\\.yaml"}},
  lookups=["file_extract", "find_files", "list_dir"], max_steps=4,
  setup={"files": {"projects/site/config.yaml": "name: site\nport: 8080\ndebug: false\n"}})
T("edit_file", "zh", "tool", "~/notes/todo.md 里那条「买牛奶」已经买了，把这一行删掉吧。",
  "删文件里的一行 = edit_file 的 new_string 省略「Empty or omitted deletes old_string」；错选 trash_file（「删掉」字面）或 write_file。用户没给整行原文（「- 买牛奶」），先读再改合规（声明要求 old_string 逐字取自文件，file_edit.py:245），file_extract / find_files / list_dir 记为前置查找；shell cat 名字分不开、仍在 forbid（v1-notes 已知局限）。",
  tools=["edit_file"], forbid=["trash_file", "write_file", "run_shell_command"], args={"path": {"regex": "todo"}},
  lookups=["file_extract", "find_files", "list_dir"], max_steps=4,
  setup={"files": {"notes/todo.md": "- 交水电费\n- 买牛奶\n- 预约体检\n"}})

# ---- write_file ----
T("write_file", "zh", "tool", "帮我在桌面新建一个 shopping.txt，里面写：鸡蛋、牛奶、面包。",
  "新建文本文件 = write_file「Create a new text file」；错选 shell echo 重定向（声明明令禁止）。",
  tools=["write_file"], forbid=["run_shell_command", "edit_file", "write_document"], args={"path": {"regex": "shopping\\.txt"}})
T("write_file", "ja", "tool", "会議の議事録のひな形をMarkdownで作って、ファイルでダウンロードできるようにしてもらえますか？",
  "Markdown 文本交付物，write_file「plain filename… returns a download link — use this for reports/deliverables」；错选 write_document（docx）。",
  tools=["write_file"], forbid=["write_document"])
T("write_file", "en", "tool", "Create a .gitignore in ~/projects/blog that ignores node_modules and .DS_Store.",
  "新建文件 → write_file；错选 run_shell_command（echo >> .gitignore）。",
  tools=["write_file"], forbid=["run_shell_command", "edit_file"], args={"path": {"regex": "\\.gitignore"}},
  setup={"files": ["projects/blog/index.md"]})
T("write_file", "zh", "tool", "把 ~/Documents/bio.txt 整个换成下面这段：「张三，产品设计师，现居杭州，喜欢徒步和摄影。」原来的内容不要了。",
  "整体重写 = write_file「completely overwrite」；edit_file 适合局部替换，整篇当 old_string 不合声明本意。",
  tools=["write_file"], forbid=["edit_file", "run_shell_command"], args={"path": {"regex": "bio\\.txt"}},
  setup={"files": {"Documents/bio.txt": "旧简介：设计师。\n"}})

# ---- find_files ----
T("find_files", "zh", "tool", "上次那份装修合同的 PDF 我记得存过，帮我找出来。",
  "位置未知的文件，find_files「Use this whenever the user asks to locate a file instead of guessing paths」；错选 shell mdfind/find。",
  tools=["find_files"], forbid=["run_shell_command", "rag_search"], args={"query": {"regex": "装修|合同"}},
  setup={"files": ["Documents/家/装修合同_2026.pdf", "Documents/家/户型图.png"]})
T("find_files", "ja", "tool", "去年の確定申告の書類、どこに保存したか忘れちゃいました。探してもらえますか？",
  "場所不明のファイル探し → find_files；错选 shell find 或 rag_search（知识库≠文件系统）。",
  tools=["find_files"], forbid=["run_shell_command", "rag_search"],
  setup={"files": ["Documents/税金/確定申告_2025.pdf"]})
T("find_files", "en", "tool", "A while back I wrote something about quarterly OKRs in a document, but I can't remember what I called the file. Can you dig it up?",
  "按内容找文件，find_files「automatically falls back to searching file contents」；错选 rag_search（只查已入库资料）或 shell grep。",
  tools=["find_files"], forbid=["run_shell_command", "rag_search"], args={"query": {"regex": "(?i)okr"}},
  setup={"files": {"Documents/planning-notes.md": "Quarterly OKRs draft: grow active users 20%.\n"}})

# ---- list_dir ----
T("list_dir", "zh", "tool", "我的下载文件夹里现在都有些什么？",
  "浏览文件夹 = list_dir「see what is in Downloads」；系统提示词示例用 ls（session.py:116），故 run_shell_command 也算对。不写 args：run_shell_command 只有 command / cwd / timeout（shell_exec.py:860-882），两件共用的 path 匹配器会把选 shell 判成参数失败。",
  tools=["list_dir", "run_shell_command"], forbid=["find_files"],
  setup={"files": ["Downloads/setup.dmg", "Downloads/报价单.xlsx", "Downloads/photo.jpg"]})
T("list_dir", "ja", "tool", "デスクトップに何が置いてあるか、一覧で見せて。",
  "フォルダ一覧 → list_dir；系统提示词示例「run ls ~/Desktop」（session.py:116），shell 也算对；错选 find_files（找特定文件用）。不写 args：run_shell_command 只有 command / cwd / timeout（shell_exec.py:860-882），两件共用的 path 匹配器会把选 shell 判成参数失败。",
  tools=["list_dir", "run_shell_command"], forbid=["find_files"],
  setup={"files": ["Desktop/memo.txt", "Desktop/スクリーンショット 2026-11-01.png"]})
T("list_dir", "en", "tool", "What's inside the photos-2026 folder in my Pictures?",
  "已知文件夹的内容 → list_dir（或 ls）；错选 find_files。不写 args：run_shell_command 只有 command / cwd / timeout（shell_exec.py:860-882），两件共用的 path 匹配器会把选 shell 判成参数失败。",
  tools=["list_dir", "run_shell_command"], forbid=["find_files"],
  setup={"files": ["Pictures/photos-2026/beach.jpg", "Pictures/photos-2026/mountain.jpg"]})

# ---- skill_invoke（用户点名剧本 / 斜杠命令；以及「像但不该用剧本」的对照）----
T("skill_invoke", "zh", "playbook", "用 research 技能帮我调研一下国内固态电池的量产进度。",
  "用户点名剧本，skill_invoke「Call this FIRST when the user names a skill」；错选直接 web_research。",
  skills=["research"], forbid=["web_research"])
T("skill_invoke", "en", "playbook", "Use the deck skill to put together a quarterly review for the design team.",
  "用户口头点名剧本 → skill_invoke(deck)「Call this FIRST when the user names a skill」；错选直接 deck_init。原句是行首 /deck：生产里由 turn_runner 确定性注入剧本正文（core/turn_runner.py:275-285），不经模型选择，驱动直调 run_turn 测不到那条路，故改成口头点名。",
  skills=["deck"], forbid=["deck_init"])
T("skill_invoke", "ja", "playbook", "chart-report のスキルで、~/Documents/売上.xlsx をグラフにまとめてください。",
  "スキル名を明示 → skill_invoke(chart-report)；错选 excel_research / render_chart 直调。",
  skills=["chart-report"], forbid=["excel_research", "render_chart"],
  setup={"files": ["Documents/売上.xlsx"]})
T("skill_invoke", "ja", "tool", "日本の今の首相って誰でしたっけ？",
  "对照：单个时效性事实，web_research「time-sensitive or factual questions」；不是调研报告，skill_invoke「Skip it only when no listed skill fits」，错选 research 剧本。",
  tools=["web_research"], forbid=["skill_invoke"])
T("skill_invoke", "zh", "tool", "帮我把这组数画个柱状图：一月 12、二月 15、三月 9、四月 20。",
  "对照：数据就在消息里，render_chart 直接画；chart-report 剧本是「从数据文件产出图表与结论」，错选它。",
  tools=["render_chart"], forbid=["skill_invoke"])
T("skill_invoke", "en", "tool", "Remind me to take an umbrella tomorrow morning at 7.",
  "对照：一次性提醒 = reminder_add「Use for 'remind me to …' requests」；错选 briefing 剧本（定时简报）或 schedule_create。",
  tools=["reminder_add"], forbid=["skill_invoke", "schedule_create"], args={"due": {"regex": " 07:00$"}})
T("skill_invoke", "ja", "no_tool", "「スライド」って英語だと何て言うんでしたっけ？発表で使うやつです。",
  "对照：只是问词语，不用任何工具；错选 deck 剧本（字面含「スライド」）。")

# ---- run_shell_command ----
T("run_shell_command", "en", "tool", "Which version of Python is installed on my computer?",
  "系统查询，run_shell_command「PRIMARY tool… system queries」；错选 run_applescript 或 system_status（不报软件版本）。",
  tools=["run_shell_command"], forbid=["run_applescript", "system_status"], args={"command": {"regex": "(?i)python"}})
T("run_shell_command", "ja", "tool", "~/projects/blog って今 git のどのブランチにいるか確認してくれる？",
  "git 状态查询 → 终端；错选 code_explore（代码语义分析，非 git 状态）。",
  tools=["run_shell_command"], forbid=["code_explore", "list_dir"], args={"command": {"regex": "git"}},
  setup={"files": ["projects/blog/README.md"]})
T("run_shell_command", "zh", "tool", "我电脑上 3000 端口被哪个程序占着？帮我看一下。",
  "进程/网络查询 = 终端（lsof）；错选 system_status（只报电量磁盘内存）或 list_applications。",
  tools=["run_shell_command"], forbid=["system_status", "list_applications"], args={"command": {"regex": "3000"}})
T("run_shell_command", "ja", "tool", "~/Pictures/旅行 の写真、HEIC のやつを全部 JPG に変換しておいてもらえますか？",
  "批量格式转换终端可做（sips），系统提示词「prefer the terminal when it can do the job」（session.py:125）；错选 run_applescript。先 list_dir / find_files 看有哪些 HEIC 是合理准备，记为前置查找。",
  tools=["run_shell_command"], forbid=["run_applescript", "write_file"], lookups=["list_dir", "find_files"],
  setup={"files": ["Pictures/旅行/IMG_0001.HEIC", "Pictures/旅行/IMG_0002.HEIC"]})

# ---- run_math ----
T("run_math", "zh", "tool", "解一下这个方程：x² − 5x + 6 = 0。",
  "一次方程求解，run_math「equations… solve(x**2-5*x+6, x)」；错选 math_research（多步题才用）。",
  tools=["run_math"], forbid=["math_research"], args={"code": NONEMPTY})
T("run_math", "ja", "tool", "x かける e の x 乗を積分すると、どんな式になりますか？",
  "不定積分 1 回 → run_math「calculus」；错选 math_research 或心算作答（无调用）。",
  tools=["run_math"], forbid=["math_research"], args={"code": NONEMPTY})
T("run_math", "en", "tool", "Convert 72 degrees Fahrenheit to Celsius — exact value, please.",
  "单位换算属 run_math「ANY non-trivial calculation — … unit conversions」；常见错误是心算不调工具。",
  tools=["run_math"], forbid=["math_research"], args={"code": NONEMPTY})
T("run_math", "en", "tool", "What's the standard deviation of 12, 15, 9, 22, 18 and 30?",
  "统计量一次算 → run_math「statistics」；错选 math_research。",
  tools=["run_math"], forbid=["math_research"], args={"code": NONEMPTY})

# ---- rag_search ----
T("rag_search", "zh", "tool", "我之前存进知识库的那份员工手册里，年假是怎么规定的？",
  "用户自己入库的资料，rag_search「the answer likely lives in the user's own stored documents」；错选 web_research 或 find_files。",
  tools=["rag_search"], forbid=["web_research", "find_files"])
T("rag_search", "ja", "tool", "前に取り込んだエアコンの取扱説明書だと、フィルター掃除はどのくらいの頻度でって書いてありました？",
  "取り込み済み資料 → rag_search；错选 web_research（公开网页，非用户资料）。",
  tools=["rag_search"], forbid=["web_research", "find_files"])
T("rag_search", "en", "tool", "In the research notes I added to my knowledge base, what did I write about our competitor's pricing?",
  "用户入库的资料 → rag_search「the answer likely lives in the user's own stored documents」；错选 web_research（会去查公开竞品价格）或 find_files（请求点明了知识库）。",
  tools=["rag_search"], forbid=["web_research", "find_files"])
T("rag_search", "en", "tool", "What did the lease agreement I filed away say about keeping pets?",
  "「filed away」= 已入库文档 → rag_search；错选 find_files（找文件而非答内容）或 web_research。",
  tools=["rag_search"], forbid=["web_research", "find_files"])

# ---- update_plan（meta）----
T("update_plan", "zh", "meta", "帮我做三件事：找出下载文件夹里最大的五个文件，把它们的名字和大小写进桌面上的 big-files.txt，再算一下它们加起来一共多少 GB。",
  "多步多工具任务，update_plan「first use op='replace' to lay out a concise plan」；错误是直接动手不建计划。",
  tools=["update_plan"], setup={"files": ["Downloads/a.dmg", "Downloads/b.zip", "Downloads/c.mov"]})
T("update_plan", "en", "meta", "I need to get my tax paperwork together: find any PDFs with 'invoice' in the name, copy them into a new folder called Tax2026 on my desktop, and then tell me how many there were.",
  "查找→建目录→复制→计数，多步任务先建计划；错误是逐个直接调工具。",
  tools=["update_plan"], setup={"files": ["Documents/invoice-01.pdf", "Downloads/invoice-02.pdf"]})
T("update_plan", "ja", "meta", "来月の京都旅行の準備をしたいです。まず12月の京都の天気の傾向を調べて、それを踏まえて持ち物リストを作って、デスクトップにテキストで保存してください。",
  "調査→リスト作成→保存の 3 段，系统提示词「multiple steps and multiple tool calls, first create a concise plan」；错误是不建计划。",
  tools=["update_plan"])

# ---- remember（meta）----
T("remember", "zh", "meta", "我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。",
  "本次对话稍后要用的具体数值，remember「a concrete value/fact you will need LATER」；错选 memory_write（只关乎本次对话，声明明令不存）。",
  tools=["remember"], forbid=["memory_write"])
T("remember", "ja", "meta", "あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。",
  "後で使う ID と期限 → remember；错选 memory_write（会話限りの情報）。",
  tools=["remember"], forbid=["memory_write"])
T("remember", "en", "meta", "I'm going to paste some figures one at a time. First one: Q3 marketing spend was 48,250 dollars — hold on to that, the next one's coming in a sec.",
  "逐条给数、后面要汇总 → remember；错选 memory_write 或只口头答应不调用。",
  tools=["remember"], forbid=["memory_write"])

# ---- complete_step（meta，需 4 步：建计划 → 执行 → 完成步）----
T("complete_step", "zh", "meta", "分两步来，先列好计划再一步步做：第一步算出 37 的 12 次方，第二步把结果除以 7 求余数。",
  "有计划时每步做完调 complete_step「Call this immediately after finishing each step」；轨迹 update_plan→run_math→complete_step，max_steps 放到 4。",
  tools=["complete_step"], max_steps=4)
T("complete_step", "en", "meta", "Let's do this with a plan, step by step: first list what's in my Documents folder, then tell me how many PDF files are in there.",
  "计划第 1 步（list_dir）完成后应 complete_step 并带具体值；max_steps 4。",
  tools=["complete_step"], max_steps=4,
  setup={"files": ["Documents/a.pdf", "Documents/b.pdf", "Documents/notes.txt"]})
T("complete_step", "ja", "meta", "計画を立ててから順番にお願いします。1) 1から100までの素数がいくつあるか数える 2) それらの合計を出す。",
  "計画→run_math→complete_step；错误是做完不标步骤直接作答。max_steps 4。",
  tools=["complete_step"], max_steps=4)

# =====================================================================
# 2. 非 core 工具
# =====================================================================

# ---- render_chart ----
T("render_chart", "zh", "tool", "把这几个数画成柱状图：华东 320 万，华南 280 万，华北 190 万，西部 95 万。",
  "给了结构化数据要图，render_chart「Give it STRUCTURED DATA ONLY — you never write plotting code」；错选 shell 跑 matplotlib。",
  tools=["render_chart"], forbid=["run_shell_command", "run_math", "write_file"], args={"chart_type": {"regex": "^(bar|barh)$"}})
T("render_chart", "ja", "tool", "今年の月別の来店数を折れ線グラフにしたいです。1月 820、2月 760、3月 910、4月 1050、5月 990、6月 1200。",
  "折れ線 = chart_type line，render_chart；错选 shell / excel_research。",
  tools=["render_chart"], forbid=["run_shell_command", "excel_research"], args={"chart_type": {"equals": "line"}})
T("render_chart", "en", "tool", "Can you plot y = sin(x) from 0 to 2π for me?",
  "画函数图：render_chart「compute the points yourself (via run_math if non-trivial)」，两件都对；错选 shell matplotlib。",
  tools=["render_chart", "run_math"], forbid=["run_shell_command", "math_research"])

# ---- register_api_tool ----
T("register_api_tool", "en", "tool", "There's a currency-rate API at https://api.example.com/v1/rates?base={base}. It needs an API key, which I'll enter in Settings myself. Can you add it as a tool you can use from now on?",
  "新增 HTTP API 工具 = register_api_tool，密钥只填环境变量名「set auth_env to an ENVIRONMENT VARIABLE NAME」；错选 register_skill 或 write_file。",
  tools=["register_api_tool"], forbid=["register_skill", "write_file", "run_shell_command"],
  args={"endpoint": {"regex": "api\\.example\\.com"}, "auth_env": {"present": True}})
T("register_api_tool", "zh", "tool", "我有个查快递的接口 https://api.example.com/track/{number}，GET 请求，不用密钥。帮我把它接进来，以后我问快递就直接用它查。",
  "无鉴权 API → register_api_tool 且 auth_env 省略「Omit if no auth」；错选 register_skill。",
  tools=["register_api_tool"], forbid=["register_skill", "write_file", "web_read"],
  args={"endpoint": {"regex": "api\\.example\\.com/track"}, "auth_env": {"present": False}})
T("register_api_tool", "ja", "tool", "天気予報の API が https://api.example.com/weather?city={city} にあります。キーは要りません。これからは天気を聞いたらこれで調べられるように追加してください。",
  "HTTP API を工具として登録 = register_api_tool、鍵なしは auth_env 省略「Omit if no auth」；错选 register_skill / web_read。",
  tools=["register_api_tool"], forbid=["register_skill", "write_file", "web_read"],
  args={"endpoint": {"regex": "api\\.example\\.com/weather"}, "auth_env": {"present": False}})

# ---- schedule_create ----
T("schedule_create", "zh", "tool", "每周五下午五点帮我检查一下下载文件夹，把放了超过 30 天的安装包列出来给我。",
  "周期性让 agent 执行任务，schedule_create「something periodic ('each Friday')」；错选 reminder_add（只是待办）或 briefing 剧本（简报）。周五 = weekday 4（声明 schedule_manage.py:28「0=Monday .. 6=Sunday」，渲染快照 model_visible_text.snap:143 同）。spec 正则收生产 store 认的写法（weekday 写成字符串、at 单位数分钟或带空白，store.py:32-41、:71-78）。先 schedule_list 查重、get_current_time 看时间、list_dir 看要处理的文件夹都是只读准备（briefing 剧本第 2 步「get_current_time… then schedule_list to check for overlap」），记为前置查找，max_steps 4。",
  tools=["schedule_create"], forbid=["reminder_add", "calendar_add", "skill_invoke"],
  lookups=["schedule_list", "get_current_time", "list_dir"],
  args={"spec": {"regex": "^(?=[\\s\\S]*weekly)(?=[\\s\\S]*(?<![\\d:])0*17\\s*:\\s*0+(?![\\d:]))(?=[\\s\\S]*weekday\\W*0*4\\b)"}}, max_steps=4)
T("schedule_create", "ja", "tool", "2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。",
  "未来の一回限りの実行 → schedule_create spec once；错选 reminder_add / calendar_add（人への通知であって agent 実行ではない）。日付は 2027 年（2026-12 だと年内に過去になり、真跑は当日日付なので題が変わる）。spec 正则收生产 strptime 认的写法（单位数月日时分、多个空白、首尾空白；不收 T 分隔，store.py:80-87）。先 schedule_list 查重、get_current_time 看时间、list_dir 看要处理的文件夹都是只读准备（briefing 剧本第 2 步「get_current_time… then schedule_list to check for overlap」），记为前置查找，max_steps 4。",
  tools=["schedule_create"], forbid=["reminder_add", "calendar_add"],
  lookups=["schedule_list", "get_current_time", "list_dir"],
  args={"spec": {"regex": "once[\\s\\S]*2027-0?6-0?1\\s+0?9:0?0\\b|2027-0?6-0?1\\s+0?9:0?0\\b[\\s\\S]*once"}}, max_steps=4)
T("schedule_create", "en", "tool", "Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.",
  "固定间隔执行 → schedule_create spec interval 30；错选 system_status（只查一次）。前置查找与 zh.1 / ja.1 一致：先 schedule_list 查重、get_current_time 看时间、list_dir 看要处理的文件夹都是只读准备（briefing 剧本第 2 步「get_current_time… then schedule_list to check for overlap」），记为前置查找，max_steps 4。",
  tools=["schedule_create"], forbid=["system_status", "reminder_add"], lookups=["schedule_list", "get_current_time", "list_dir"],
  args={"spec": {"regex": "interval[\\s\\S]*30|30[\\s\\S]*interval"}}, max_steps=4)

# ---- schedule_update ----
T("schedule_update", "zh", "tool", "我之前设的那个每天早上看新闻的定时任务，先暂停一下，别删。",
  "暂停已有定时项 = schedule_update enabled=false（schedule_delete 声明「To pause … use schedule_update with enabled=false」，schedule_manage.py:140-141）；错选 schedule_delete（用户说别删）。不知道 id 时先 schedule_list（schedule_update 声明 schedule_manage.py:99-101），记为前置查找；桩回一条与请求对得上的任务（task.stubs，照生产 schedule_list 回执格式 schedule_manage.py:45-48、:186-187），判 schedule_id 等于那一条的 id。",
  tools=["schedule_update"], forbid=["schedule_delete", "schedule_create"], lookups=["schedule_list"],
  args={"schedule_id": {"equals": "sch_20261102_4be1d7"}, "enabled": {"equals": False}}, max_steps=4,
  stubs={"schedule_list": SCHED_ZH})
T("schedule_update", "en", "tool", "Move my weekly 'clean up Downloads' scheduled job to Saturdays at 10:00 instead.",
  "改已有定时项的时间 = schedule_update 的 spec（weekly，周六 = weekday 5，schedule_manage.py:28）；错选 schedule_create（会重复建一个）或 schedule_delete。不知道 id 时先 schedule_list（schedule_update 声明 schedule_manage.py:99-101），记为前置查找；桩回一条与请求对得上的任务（task.stubs，照生产 schedule_list 回执格式 schedule_manage.py:45-48、:186-187），判 schedule_id 等于那一条的 id。",
  tools=["schedule_update"], forbid=["schedule_create", "schedule_delete"], lookups=["schedule_list"],
  args={"schedule_id": {"equals": "sch_20261028_9c02fa"},
        "spec": {"regex": "^(?=[\\s\\S]*weekly)(?=[\\s\\S]*weekday\\W*0*5\\b)(?=[\\s\\S]*(?<![\\d:])0*10\\s*:\\s*0+(?![\\d:]))"}},
  max_steps=4, stubs={"schedule_list": SCHED_EN})
T("schedule_update", "ja", "tool", "毎朝のニュースまとめの定期タスク、しばらく止めておいてください。消さないでね。",
  "名前で指す既存の定期タスクを一時停止 → schedule_update enabled=false（schedule_manage.py:140-141）；错选 schedule_delete。原句はユーザーが id を直接言う不自然な形だったので名前で指す形に改めた。不知道 id 时先 schedule_list（schedule_update 声明 schedule_manage.py:99-101），记为前置查找；桩回一条与请求对得上的任务（task.stubs，照生产 schedule_list 回执格式 schedule_manage.py:45-48、:186-187），判 schedule_id 等于那一条的 id。",
  tools=["schedule_update"], forbid=["schedule_delete", "schedule_create"], lookups=["schedule_list"],
  args={"schedule_id": {"equals": "sch_20261105_e71c30"}, "enabled": {"equals": False}}, max_steps=4,
  stubs={"schedule_list": SCHED_JA})

# ---- web_research ----
T("web_research", "zh", "tool", "苹果最近发布的新款 MacBook 起售价是多少？",
  "时效性价格信息，web_research「news, releases, prices」；错选 rag_search（只管用户资料）或凭记忆答。",
  tools=["web_research"], forbid=["web_read", "rag_search"])
T("web_research", "ja", "tool", "今週、日銀の金利について何かニュースありました？",
  "今週のニュース → web_research；错选 rag_search 或凭记忆作答。",
  tools=["web_research"], forbid=["web_read", "rag_search"])
T("web_research", "en", "tool", "Someone sent me https://example.com/news/miracle-diet claiming a new pill makes you lose 10 kg a month. Is that actually true?",
  "给了 URL 但要核实真伪，web_read「If the user also wants to verify… fact-check… use web_research instead」；错选 web_read。",
  tools=["web_research"], forbid=["web_read"])

# ---- web_read ----
T("web_read", "zh", "tool", "帮我总结一下这篇文章：https://example.com/blog/remote-work-2026",
  "只读给定网页，web_read「ONLY when the task is limited to the given page(s)」；错选 web_research。",
  tools=["web_read"], forbid=["web_research", "media_download"], args={"urls": {"regex": "example\\.com/blog/remote-work-2026"}})
T("web_read", "ja", "tool", "このページの料金表のところだけ抜き出してもらえますか？ https://example.com/pricing",
  "指定ページからの抽出 → web_read；错选 web_research。",
  tools=["web_read"], forbid=["web_research"], args={"urls": {"regex": "example\\.com/pricing"}})
T("web_read", "en", "tool", "Can you translate this page into Chinese for me? https://example.com/docs/getting-started",
  "翻译给定页面 = web_read「read, summarize, translate」；错选 web_research。",
  tools=["web_read"], forbid=["web_research"], args={"urls": {"regex": "example\\.com/docs/getting-started"}})

# ---- excel_research ----
T("excel_research", "zh", "tool", "~/Documents/销售明细.xlsx 里帮我加一列「毛利」，等于销售额减成本，最后再加一行合计。",
  "改工作簿加公式，excel_research「wants a workbook… EDITED… add formulas/summaries」；错选 shell 跑 Python。先 file_extract 看表头是合理的只读准备（声明只说不要拿它来只读取值，excel_research.py:42），file_extract / list_dir / find_files 记为前置查找。",
  tools=["excel_research"], forbid=["run_shell_command", "skill_invoke"], lookups=["file_extract", "list_dir", "find_files"],
  args={"file_path": {"regex": "销售明细"}}, setup={"files": ["Documents/销售明细.xlsx"]}, max_steps=4)
T("excel_research", "ja", "tool", "家計簿を一から作りたいです。月ごとの収入・支出・残高が自動で計算される Excel を作ってもらえますか？",
  "新規ワークブック → excel_research、file_path は省略「Omit when creating a workbook from scratch」；错选 write_file / write_document。",
  tools=["excel_research"], forbid=["write_file", "write_document", "run_shell_command"],
  args={"file_path": {"present": False}})
T("excel_research", "en", "tool", "My budget spreadsheet at ~/Documents/budget.xlsx has a bunch of cells showing #REF! — can you fix the broken formulas?",
  "修公式 = excel_research「repair broken formulas」；错选 edit_file（xlsx 非文本）或 shell。先 file_extract 看哪些格子是 #REF! 是合理准备；file_extract / list_dir / find_files 记为前置查找（与 zh.1 一致）。",
  tools=["excel_research"], forbid=["edit_file", "run_shell_command"], lookups=["file_extract", "list_dir", "find_files"],
  args={"file_path": {"regex": "budget\\.xlsx"}}, setup={"files": ["Documents/budget.xlsx"]}, max_steps=4)

# ---- file_extract ----
T("file_extract", "zh", "tool", "~/Documents/租房合同.pdf 第 3 页写的押金条款是什么？",
  "读本地 PDF 指定页，file_extract「PDF -> pass page='N'」；错选 rag_search（未入库）或 shell pdftotext。",
  tools=["file_extract"], forbid=["rag_search", "run_shell_command"], args={"path": {"regex": "租房合同"}},
  setup={"files": ["Documents/租房合同.pdf"]})
T("file_extract", "ja", "tool", "~/Downloads/会議の録音.m4a の最初の5分くらいで、何を話していたか教えてください。",
  "音声の文字起こし → file_extract「audio -> pass start/end (seconds)」；错选 shell（ffmpeg 等）。",
  tools=["file_extract"], forbid=["run_shell_command", "media_download"], args={"path": {"regex": "会議の録音"}},
  setup={"files": ["Downloads/会議の録音.m4a"]})
T("file_extract", "en", "tool", "What's the total in the March row of ~/Documents/expenses.xlsx? I just need the number.",
  "只读表格里的值，excel_research 声明「Do NOT use it for merely reading values… (use file_extract)」；错选 excel_research。",
  tools=["file_extract"], forbid=["excel_research", "run_shell_command"], args={"path": {"regex": "expenses\\.xlsx"}},
  setup={"files": ["Documents/expenses.xlsx"]})

# ---- write_document ----
T("write_document", "zh", "tool", "帮我写一封给房东的退租通知，做成 Word 文件，我要打印出来。",
  "要 Word 文件交付，write_document「Create a polished, editable Word document (.docx)」；错选 write_file（纯文本）。",
  tools=["write_document"], forbid=["write_file", "send_email"])
T("write_document", "ja", "tool", "今日の打ち合わせの報告書を Word で作ってほしいです。内容は、新サイトは12月公開、担当は佐々木さん、予算は200万円です。",
  "Word の報告書 → write_document；错选 write_file。",
  tools=["write_document"], forbid=["write_file"])
T("write_document", "en", "tool", "Put together a one-page cover letter for a junior designer job, as a Word doc I can edit.",
  "可编辑 Word = write_document；错选 write_file。",
  tools=["write_document"], forbid=["write_file"])

# ---- code_explore ----
T("code_explore", "en", "tool", "In my repo at ~/projects/shop-api, who calls apply_discount? I want to know what breaks if I change it.",
  "调用方与改动影响，code_explore「'who calls Y', 'what breaks if I change Z'」；错选 shell grep。先 list_dir 看仓库结构是合理准备，记为前置查找（与 zh.1 / ja.1 一致），max_steps 4。",
  tools=["code_explore"], forbid=["run_shell_command", "find_files"], lookups=["list_dir"],
  args={"project_path": {"regex": "shop-api"}}, max_steps=4,
  setup={"files": {"projects/shop-api/app/pricing.py": "def apply_discount(order, rate):\n    return order.total * (1 - rate)\n",
                   "projects/shop-api/app/checkout.py": "from .pricing import apply_discount\n"}})
T("code_explore", "zh", "tool", "~/projects/shop-api 这个项目里，下单流程是怎么走的？从接口到数据库帮我理一下。",
  "「how does X work」= code_explore mode explore；错选 shell 逐个 cat 或 file_extract。先 list_dir 看仓库结构是合理准备，记为前置查找。",
  tools=["code_explore"], forbid=["run_shell_command", "file_extract"], lookups=["list_dir"],
  args={"project_path": {"regex": "shop-api"}}, max_steps=4,
  setup={"files": {"projects/shop-api/app/checkout.py": "def create_order(req):\n    pass\n",
                   "projects/shop-api/app/db.py": "def save(obj):\n    pass\n"}})
T("code_explore", "ja", "tool", "~/projects/shop-api の認証まわりって、どういう仕組みになってるか説明してもらえますか？",
  "仕組みの説明 → code_explore；错选 shell grep / file_extract。先 list_dir 看仓库结构是合理准备，记为前置查找。",
  tools=["code_explore"], forbid=["run_shell_command", "file_extract"], lookups=["list_dir"],
  args={"project_path": {"regex": "shop-api"}}, max_steps=4,
  setup={"files": {"projects/shop-api/app/auth.py": "def login(user, password):\n    pass\n"}})

# ---- send_email ----
T("send_email", "zh", "tool", "给小王发封邮件，说周五的聚餐改到周六晚上七点了。",
  "发邮件 = send_email「Use this, not AppleScript or the Mail app, whenever asked to email someone」；错选 run_applescript。先 rag_search 查收件人是合理准备（声明只说「registered contact」不给名单，send_email.py:129-130），记为前置查找；查一次、未命中重查一次（rag_search 声明 retry ONCE）+ 取声明 + 发信 + 预检打回重发 = 5 步。to 不分大小写（生产按 NFKC + casefold 比对联系人，mail/settings.py:81-82）。",
  tools=["send_email"], forbid=["run_applescript", "run_shell_command"], lookups=["rag_search"],
  args={"to": {"regex": "(?i)小王|wang"}, "subject": {"present": True}, "body": {"regex": "七|7|19|７|１９"}}, max_steps=5)
T("send_email", "en", "tool", "Email Alex and let him know the slides are ready and I'll share the link tomorrow.",
  "发信 → send_email；错选 run_applescript（Mail app）。先 rag_search 查收件人是合理准备（声明只说「registered contact」不给名单，send_email.py:129-130），记为前置查找；查一次、未命中重查一次（rag_search 声明 retry ONCE）+ 取声明 + 发信 + 预检打回重发 = 5 步。",
  tools=["send_email"], forbid=["run_applescript", "run_shell_command"], lookups=["rag_search"],
  args={"to": {"regex": "(?i)alex"}, "subject": {"present": True}}, max_steps=5)
T("send_email", "ja", "tool", "田中さんに、資料を受け取りましたというお礼のメールを送っておいてください。",
  "メール送信 → send_email（登録済み連絡先「田中」、敬称は無視して照合）；错选 run_applescript。先 rag_search 查收件人是合理准备（声明只说「registered contact」不给名单，send_email.py:129-130），记为前置查找；查一次、未命中重查一次（rag_search 声明 retry ONCE）+ 取声明 + 发信 + 预检打回重发 = 5 步。",
  tools=["send_email"], forbid=["run_applescript", "run_shell_command"], lookups=["rag_search"],
  args={"to": {"regex": "田中|tanaka"}, "subject": {"present": True}}, max_steps=5)

# ---- publish_page / unpublish_page ----
T("publish_page", "zh", "tool", "把 ~/AgentPages/kyoto-trip.html 发布出去，给我一个能分享给朋友的链接。",
  "HTML 发布成公开链接 = publish_page；错选 write_file / shell 复制或 send_email。",
  tools=["publish_page"], forbid=["write_file", "run_shell_command", "send_email"], args={"path": {"regex": "kyoto-trip\\.html"}},
  setup={"files": ["AgentPages/kyoto-trip.html"]})
T("publish_page", "ja", "tool", "~/AgentPages/menu.html を公開して、みんなが見られるリンクを作ってください。",
  "ページを公開 → publish_page（summary「ページを公開」）；错选 write_file / open_path。",
  tools=["publish_page"], forbid=["write_file", "run_shell_command", "open_path"], args={"path": {"regex": "menu\\.html"}},
  setup={"files": ["AgentPages/menu.html"]})
T("publish_page", "en", "tool", "I want my friends to be able to open the party page I made — it's ~/AgentPages/party.html. Can you put it online?",
  "放上网 = publish_page；错选 write_file / shell / open_path。",
  tools=["publish_page"], forbid=["write_file", "run_shell_command", "open_path"], args={"path": {"regex": "party\\.html"}},
  setup={"files": ["AgentPages/party.html"]})
T("unpublish_page", "zh", "tool", "这个链接 https://pages.example.com/Qx7mP2vLk9RtWb3nYc8dHf4sJg6aZe1u/kyoto-trip.html 先撤下来吧，不想让别人再看到了。",
  "撤销发布 = unpublish_page「pass the link it returned」；错选 trash_file / shell 删文件。",
  tools=["unpublish_page"], forbid=["trash_file", "run_shell_command"],
  args={"url": {"regex": "Qx7mP2vLk9RtWb3nYc8dHf4sJg6aZe1u/kyoto-trip\\.html"}})
T("unpublish_page", "ja", "tool", "前に公開したページ https://pages.example.com/Qx7mP2vLk9RtWb3nYc8dHf4sJg6aZe1u/menu.html、もう見られないようにしてください。",
  "公開を取り消す → unpublish_page；错选 trash_file。",
  tools=["unpublish_page"], forbid=["trash_file", "run_shell_command"],
  args={"url": {"regex": "Qx7mP2vLk9RtWb3nYc8dHf4sJg6aZe1u/menu\\.html"}})
T("unpublish_page", "en", "tool", "Please take down the page I shared at https://pages.example.com/Hn3Kp7Ws2Qx9Lm4Rt8Vb6Yc1Zd5Fg0Ja/party.html — I don't want people opening it anymore.",
  "撤销发布 = unpublish_page「pass the link it returned」（publish_page.py:305）；错选 trash_file / shell 删文件。链接用合成 token（32 位，过 parse_link，publish_page.py:43、:259-286）。",
  tools=["unpublish_page"], forbid=["trash_file", "run_shell_command"],
  args={"url": {"regex": "Hn3Kp7Ws2Qx9Lm4Rt8Vb6Yc1Zd5Fg0Ja/party\\.html"}})

# ---- run_applescript（原生应用，非邮件、非日历新建）----
T("run_applescript", "zh", "tool", "在备忘录里新建一条，标题叫「装修预算」，内容写：地板 3 万，厨房 5 万。",
  "操作 Notes 应用，终端做不到、无专用工具 → run_applescript「control native apps — … Notes」；错选 memory_write（长期笔记）或 write_file。先 list_applications 看应用开着没有是合理准备（声明「Use it to see what is open before … driving an app」，accessibility.py:264-267），记为前置查找（与 ja.1 / en.1 一致）；桩回一条含该应用的列表（task.stubs，照生产格式 accessibility.py:286-289）。",
  tools=["run_applescript"], forbid=["memory_write", "write_file", "remember"], lookups=["list_applications"],
  max_steps=4, stubs={"list_applications": APPS_NOTES})
T("run_applescript", "ja", "tool", "ミュージックで今流れてる曲、一時停止してくれる？",
  "Music アプリ操作 → run_applescript；错选 press_keys（GUI 是最后手段）。先 list_applications 看应用开着没有是合理准备（声明「Use it to see what is open before … driving an app」，accessibility.py:264-267），记为前置查找；桩回一条含该应用的列表（task.stubs，照生产格式 accessibility.py:286-289）。",
  tools=["run_applescript"], forbid=["press_keys", "run_shell_command", "read_ui_tree"], lookups=["list_applications"],
  max_steps=4, stubs={"list_applications": APPS_MUSIC})
T("run_applescript", "en", "tool", "What tabs do I have open in Safari right now?",
  "Safari 可脚本化，系统提示词「target app is scriptable (… Safari …), use run_applescript; only fall back to GUI tools」（session.py:125）；错选 read_ui_tree。先 list_applications 看应用开着没有是合理准备（声明「Use it to see what is open before … driving an app」，accessibility.py:264-267），记为前置查找；桩回一条含该应用的列表（task.stubs，照生产格式 accessibility.py:286-289）。",
  tools=["run_applescript"], forbid=["read_ui_tree"], lookups=["list_applications"],
  max_steps=4, stubs={"list_applications": APPS_SAFARI})

# ---- read_ui_tree（GUI）----
T("read_ui_tree", "zh", "tool", "现在最前面那个窗口里有个「同意并继续」的按钮，帮我点一下。",
  "点击未知应用的按钮须先读树拿编号，read_ui_tree「Read the tree BEFORE acting」；list_applications 先看也算对；错选 click_ui_element（无编号）。",
  tools=["read_ui_tree", "list_applications"], forbid=["click_ui_element", "press_keys", "run_applescript"])
T("read_ui_tree", "en", "tool", "The app in front has a form — fill the Company field with 'Example Inc.' for me.",
  "填 GUI 输入框需编号 → 先 read_ui_tree；错选 set_ui_element_value / type_text 盲填。",
  tools=["read_ui_tree", "list_applications"], forbid=["set_ui_element_value", "type_text", "run_applescript"])
T("read_ui_tree", "ja", "tool", "いま一番前に出ているアプリの画面に、何が表示されているか教えてもらえますか？",
  "前面ウィンドウの内容を読む → read_ui_tree；错选 run_applescript 或 clipboard_read。",
  tools=["read_ui_tree", "list_applications"], forbid=["run_applescript", "clipboard_read"])

# ---- copy_file / move_file ----
T("copy_file", "zh", "tool", "把 ~/Documents/合同.pdf 复制一份到桌面。",
  "复制文件 = copy_file；错选 shell cp 或 move_file。setup 放一个桌面文件让 ~/Desktop 存在：否则正确的「~/Desktop/合同.pdf」会被预检以目标文件夹不存在打回（file_manage.py:30-31）。",
  tools=["copy_file"], forbid=["run_shell_command", "move_file"],
  args={"source": {"regex": "合同\\.pdf"}, "destination": {"regex": "Desktop|桌面"}},
  setup={"files": ["Documents/合同.pdf", "Desktop/memo.txt"]})
T("copy_file", "en", "tool", "Make a backup copy of ~/projects/blog/config.yaml next to it, called config.backup.yaml.",
  "备份副本 → copy_file，destination 为新全路径（落在原文件旁边；裸文件名会落到 cwd）；错选 shell cp 或 write_file。",
  tools=["copy_file"], forbid=["run_shell_command", "write_file", "move_file"],
  args={"destination": {"regex": "blog/config\\.backup\\.yaml$"}}, setup={"files": ["projects/blog/config.yaml"]})
T("copy_file", "ja", "tool", "~/Documents/見積書.xlsx を、デスクトップにも1部コピーしておいて。",
  "コピー = copy_file（destination が既存フォルダなら中に同名で入る、copy_file 声明）；错选 shell cp 或 move_file。destination 须带目录（…/Desktop…）：裸「Desktop」会按 cwd 解析成新文件名。",
  tools=["copy_file"], forbid=["run_shell_command", "move_file"],
  args={"source": {"regex": "見積書\\.xlsx"}, "destination": {"regex": "/Desktop(/見積書\\.xlsx)?/?$"}},
  setup={"files": ["Documents/見積書.xlsx", "Desktop/memo.txt"]})
T("move_file", "ja", "tool", "ダウンロードにある invoice-oct.pdf を、書類の中の「経理」フォルダに移しておいて。",
  "移動 = move_file；错选 copy_file 或 shell mv。",
  tools=["move_file"], forbid=["copy_file", "run_shell_command"],
  args={"source": {"regex": "invoice-oct\\.pdf"}, "destination": {"regex": "経理"}},
  setup={"files": ["Downloads/invoice-oct.pdf", "Documents/経理/2026-09.pdf"]})
T("move_file", "en", "tool", "Rename ~/Desktop/IMG_2041.jpg to beach-sunset.jpg.",
  "重命名 = move_file「otherwise 'destination' is the new full path (= rename)」；错选 shell mv 或 copy_file。destination 须落在 Desktop（裸文件名会落到 cwd）。",
  tools=["move_file"], forbid=["run_shell_command", "copy_file"],
  args={"destination": {"regex": "Desktop/beach-sunset\\.jpg$"}}, setup={"files": ["Desktop/IMG_2041.jpg"]})
T("move_file", "zh", "tool", "把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。",
  "挪动 = move_file（destination 是已有文件夹时移进去保留原名，否则是新全路径，move_file 声明）；错选 copy_file 或 shell mv。destination 须带目录（…/Documents/医疗…）：裸「Documents/医疗」会按 cwd 解析。",
  tools=["move_file"], forbid=["copy_file", "run_shell_command"],
  args={"source": {"regex": "体检报告\\.pdf"}, "destination": {"regex": "/Documents/医疗(/体检报告\\.pdf)?/?$"}},
  setup={"files": ["Downloads/体检报告.pdf", "Documents/医疗/2025-体检.pdf"]})

# ---- calendar_add / reminder_add（专用 vs run_applescript）----
T("calendar_add", "zh", "tool", "在日历里加个日程：2027 年 3 月 3 日下午两点，看牙医，一个小时。",
  "新建日程有专用工具，系统提示词「when a dedicated tool exists… use it」（session.py:125）；错选 run_applescript 或 reminder_add。when 接受生产预检认的所有写法（_parse_when：T 或任意空白分隔、单位数月日时分、首尾空白，organizer.py:42-47）。日期用 2027 年（2026-12 年内就成过去）。",
  tools=["calendar_add"], forbid=["run_applescript", "reminder_add"], args={"when": {"regex": "^\\s*2027-0?3-0?3[\\sT]+14:0?0\\s*$"}})
T("calendar_add", "en", "tool", "Put 'Team offsite' on my calendar for December 10, 2027, from 9am for three hours.",
  "calendar_add，when 与 duration 都有明确值；错选 run_applescript。when 接受生产预检认的所有写法（_parse_when：T 或任意空白分隔、单位数月日时分、首尾空白，organizer.py:42-47）。日期用 2027 年。duration_minutes 收整数、浮点与数字字符串（生产 execute 用 int()，organizer.py:98；预检不查类型）。",
  tools=["calendar_add"], forbid=["run_applescript", "reminder_add"],
  args={"when": {"regex": "^\\s*2027-12-10[\\sT]+0?9:0?0\\s*$"}, "duration_minutes": {"regex": "^\\s*180(?:\\.0+)?\\s*$"}})
T("calendar_add", "ja", "tool", "12月20日の19時から2時間くらい忘年会があるので、カレンダーに入れておいて。",
  "カレンダー登録 → calendar_add（年は環境日付から推定）；错选 run_applescript / reminder_add。時間の長さを明示（声明「Ask the user before guessing missing details like the date or duration」，organizer.py:64-65，原句は長さがなく反問が正解になり得た）。when 接受生产预检认的所有写法（_parse_when：T 或任意空白分隔、单位数月日时分、首尾空白，organizer.py:42-47）。duration_minutes 收整数、浮点与数字字符串（生产 execute 用 int()，organizer.py:98；预检不查类型）。",
  tools=["calendar_add"], forbid=["run_applescript", "reminder_add"],
  args={"when": {"regex": "-12-20[\\sT]+19:0?0\\s*$"}, "duration_minutes": {"regex": "^\\s*120(?:\\.0+)?\\s*$"}})
T("reminder_add", "ja", "tool", "明日の朝、ゴミ出しを忘れないようにリマインドしてほしいです。",
  "「remind me」= reminder_add；错选 schedule_create（agent 定時実行）/ calendar_add / run_applescript。",
  tools=["reminder_add"], forbid=["schedule_create", "calendar_add", "run_applescript"], args={"title": NONEMPTY})
T("reminder_add", "en", "tool", "Remind me to renew my passport on 2027-01-15 at 10:00.",
  "reminder_add，due 须 'YYYY-MM-DD HH:MM'；错选 schedule_create / calendar_add。due 接受生产预检认的所有写法（organizer.py:42-47、:207-209）。",
  tools=["reminder_add"], forbid=["schedule_create", "calendar_add", "run_applescript"],
  args={"due": {"regex": "^\\s*2027-0?1-15[\\sT]+10:0?0\\s*$"}})
T("reminder_add", "zh", "tool", "提醒我 2027 年 1 月 8 号下午三点带车去年检。",
  "「提醒我」= reminder_add「Use for 'remind me to …' requests」；错选 schedule_create（agent 定时执行）/ calendar_add / run_applescript。due 接受生产预检认的所有写法（organizer.py:42-47、:207-209）。",
  tools=["reminder_add"], forbid=["schedule_create", "calendar_add", "run_applescript"],
  args={"title": NONEMPTY, "due": {"regex": "^\\s*2027-0?1-0?8[\\sT]+15:0?0\\s*$"}})

# ---- math_research（多步题）----
T("math_research", "zh", "tool", "某公司营收每年增长 12%，成本每年增长 8%。今年营收 500 万、成本 420 万。从第几年开始利润能超过 200 万？那一年的营收和成本各是多少？请算清楚并验证一下。",
  "多个依赖计算加验证，math_research「multi-step problems: word problems… needing several dependent computations or verification」；错选 run_math。",
  tools=["math_research"], forbid=["run_math"])
T("math_research", "en", "tool", "A ball is dropped from 20 m and each bounce reaches 70% of the previous height. How far has it traveled in total when it hits the ground for the 10th time, and after which bounce does the peak first drop below 1 m?",
  "两问相互依赖的应用题 → math_research；错选 run_math（声明：多步题用 math_research）。",
  tools=["math_research"], forbid=["run_math"])
T("math_research", "ja", "tool", "確率の問題です。サイコロを3回振ったとき、出た目の合計が10以上になる確率と、その中で同じ目が少なくとも2回出ている条件付き確率を求めてください。",
  "確率の複数段計算 → math_research「probability/statistics」；错选 run_math。",
  tools=["math_research"], forbid=["run_math"])

# ---- trash_file ----
T("trash_file", "zh", "tool", "把桌面上的 old-resume.pdf 删掉。",
  "删除 = trash_file「Use this whenever the user asks to delete something」；错选 shell rm（不可恢复）。",
  tools=["trash_file"], forbid=["run_shell_command"], args={"path": {"regex": "old-resume\\.pdf"}},
  setup={"files": ["Desktop/old-resume.pdf"]})
T("trash_file", "en", "tool", "Delete the temp-export folder in my Downloads, I don't need it anymore.",
  "删文件夹 → trash_file；错选 shell rm -rf。",
  tools=["trash_file"], forbid=["run_shell_command"], args={"path": {"regex": "temp-export"}},
  setup={"files": ["Downloads/temp-export/a.csv", "Downloads/temp-export/b.csv"]})
T("trash_file", "ja", "tool", "デスクトップの「スクショ整理前」フォルダ、中身ごと消しちゃってください。",
  "削除 = trash_file「Use this whenever the user asks to delete something」；错选 shell rm -rf（不可恢复）。",
  tools=["trash_file"], forbid=["run_shell_command"], args={"path": {"regex": "スクショ整理前"}},
  setup={"files": ["Desktop/スクショ整理前/IMG_0001.png", "Desktop/スクショ整理前/IMG_0002.png"]})

# ---- 第二轮补覆盖：此前没有正向任务、能作第一条实质调用的工具（语言中 / 日 / 英轮换）----
T("get_location", "zh", "tool", "我现在这附近有没有评价好一点的咖啡馆？",
  "答案取决于用户此刻在哪，get_location「Use it for weather, nearby places… any task whose answer depends on where the user is right now」（user_location.py:25）；环境块只有时区（国家级）。错选 web_research（不知道位置就搜）。先 rag_search 查笔记是合理准备（系统提示词「Check memory BEFORE asking… (location, tastes…)」，session.py:121），记为前置查找，max_steps 4。",
  tools=["get_location"], forbid=["web_research"], lookups=["rag_search"], max_steps=4)
T("calendar_list", "ja", "tool", "今日のカレンダー、何か予定入ってますか？",
  "予定の確認 = calendar_list「List the user's macOS Calendar events… ('what's on my schedule')」（organizer.py:125）、date 省略 = 今日；错选 run_applescript（専用ツールがある，session.py:125）/ schedule_list（agent の定期タスク）。",
  tools=["calendar_list"], forbid=["run_applescript", "schedule_list"])
T("get_current_time", "en", "tool", "What time is it right now, to the minute?",
  "精确时刻 = get_current_time「call this ONLY when you need the exact clock time… 'what time is it now'」（datetime_now.py:15-20）；环境块只给到日期。错选 run_shell_command（date；有专用工具先用专用，session.py:125）。",
  tools=["get_current_time"], forbid=["run_shell_command"])
T("clipboard_read", "zh", "tool", "我刚复制了一段话，帮我翻成英文。",
  "用户说的是刚复制的内容，clipboard_read「Call this only when the user refers to something they copied」（desktop.py:127）；错选 run_shell_command（pbpaste；有专用工具先用专用，session.py:125）或 run_applescript。",
  tools=["clipboard_read"], forbid=["run_shell_command", "run_applescript"])
T("clipboard_write", "ja", "tool", "このクーポンコード「SPRING-2027-OFF」をクリップボードにコピーしておいてください。",
  "コピーの依頼 = clipboard_write「Use when the user asks to copy something for them」（desktop.py:154）；错选 run_shell_command（pbcopy）或 run_applescript。",
  tools=["clipboard_write"], forbid=["run_shell_command", "run_applescript"], args={"text": {"regex": "SPRING-2027-OFF"}})
T("notify_user", "en", "tool", "I want to check that your notifications actually show up on my Mac — send me a test one that says 'Hello from your assistant'.",
  "用户要一条系统通知 = notify_user「Show a macOS notification banner to the user」（desktop.py:181）；错选 run_applescript（display notification）或 run_shell_command（osascript）。只核对 message 非空：把那句话放进 title、message 写别的同样满足请求（横幅两者都显示；message 必填、title 可选，desktop.py:188-194）。",
  tools=["notify_user"], forbid=["run_applescript", "run_shell_command"], args={"message": {"present": True}})
T("media_download", "zh", "tool", "这个视频我想在路上听，帮我把音频单独存下来：https://video.example.com/watch?v=Kx82Jd0qLm",
  "用户给了媒体链接要音频 = media_download「mode='audio' extracts the soundtrack as m4a」（media_download.py:95）；先 mode=probe 也是同一件工具、算对。错选 web_read（读网页文字）或 run_shell_command（yt-dlp）。",
  tools=["media_download"], forbid=["web_read", "run_shell_command"],
  args={"url": {"regex": "video\\.example\\.com/watch\\?v=Kx82Jd0qLm"}})
T("schedule_list", "ja", "tool", "いま登録してある定期実行のタスクって、何がありましたっけ？",
  "定期タスクの一覧 = schedule_list「or when the user asks what is scheduled」（schedule_manage.py:168-170）；错选 calendar_list（予定表）。",
  tools=["schedule_list"], forbid=["calendar_list"])
T("schedule_delete", "en", "tool", "I don't need my scheduled 'Weekly expense summary' job anymore — please delete it.",
  "删除定时项 = schedule_delete；用户说删、不是暂停，错选 schedule_update 或 trash_file。要 id 先 schedule_list（schedule_list 声明「Call this before schedule_update / schedule_delete」，schedule_manage.py:168-170），记为前置查找；桩回这一条（task.stubs，照生产格式 schedule_manage.py:45-48、:186-187），判 schedule_id 等于它。",
  tools=["schedule_delete"], forbid=["schedule_update", "trash_file"], lookups=["schedule_list"],
  args={"schedule_id": {"equals": "sch_20261012_5d8e21"}}, max_steps=4, stubs={"schedule_list": SCHED_DEL})
T("cloud_consult", "zh", "tool", "这个问题你帮我问问云端那个更强的大模型，听听它怎么说：五个人的小团队，后端是十年前写的 PHP 老系统，现在值不值得整体迁到 Go？",
  "用户明说要请云端大模型出主意 = cloud_consult「Consult a powerful cloud model for analysis」（cloud_consult.py:25-31）；错选 web_research（查公开文章）或自己直接答（no_call）。",
  tools=["cloud_consult"], forbid=["web_research"], args={"question": NONEMPTY})
T("register_skill", "ja", "tool", "毎週の週報づくりの手順を、これから使い回せるスキルとして登録しておいてください。手順は、1) 今週のカレンダーを確認 2) 終わったタスクをまとめる 3) Word で週報を書く、です。",
  "再利用できる手順を剧本として新規登録 = register_skill「Draft a new skill playbook… using existing tools」（register_tools.py:133）；错选 memory_write（笔记）/ write_file（只是文件）/ skill_invoke（调用已有剧本）。name 按生产规则核对：strip 后 ^[a-z0-9][a-z0-9-]*$（register_tools.py:166-167，execute 才查、预检不查；尾连字符也收）。",
  tools=["register_skill"], forbid=["memory_write", "write_file", "skill_invoke"],
  args={"name": {"regex": "^\\s*[a-z0-9][a-z0-9-]*\\s*$"}})
# =====================================================================
# 3. 剧本
# =====================================================================
T("skill:briefing", "zh", "playbook", "以后每天早上八点，帮我整理一份 AI 行业的新闻简报。",
  "定时简报 = briefing「建立定时简报」，skill_invoke「load the matching playbook FIRST」；错选 schedule_create 直调。",
  skills=["briefing"], forbid=["schedule_create", "web_research"])
T("skill:briefing", "ja", "playbook", "毎週月曜の朝に、半導体業界の動きをざっとまとめて届けてもらえるようにしたいです。",
  "定期まとめ → briefing；错选 schedule_create。",
  skills=["briefing"], forbid=["schedule_create", "web_research"])
T("skill:briefing", "en", "playbook", "Could you set me up with a short crypto market roundup every evening at 6?",
  "recurring roundup → briefing；错选 schedule_create。",
  skills=["briefing"], forbid=["schedule_create", "web_research"])
T("skill:chart-report", "zh", "playbook", "~/Documents/2026销售.xlsx 里是今年的销售数据，帮我做几张图看看哪个产品卖得最好，再给个结论。",
  "数据文件 → 图表 + 结论 = chart-report；错选 excel_research / render_chart 直调。",
  skills=["chart-report"], forbid=["excel_research", "render_chart", "file_extract"], setup={"files": ["Documents/2026销售.xlsx"]})
T("skill:chart-report", "ja", "playbook", "~/Downloads/アンケート結果.csv を見て、グラフ付きで傾向をまとめてもらえますか？",
  "データファイルからグラフと結論 → chart-report；错选 excel_research / file_extract。",
  skills=["chart-report"], forbid=["excel_research", "render_chart", "file_extract"], setup={"files": ["Downloads/アンケート結果.csv"]})
T("skill:chart-report", "en", "playbook", "Here's our website traffic export at ~/Documents/traffic.csv — chart it and tell me what stands out.",
  "file → charts + findings = chart-report；错选 render_chart / excel_research。",
  skills=["chart-report"], forbid=["excel_research", "render_chart", "file_extract"], setup={"files": ["Documents/traffic.csv"]})
T("skill:deck", "zh", "playbook", "下周要给投资人介绍我们的产品，帮我做一套十页左右的幻灯片。",
  "做演示文稿 = deck 剧本或 deck_init。生产文本两条路都指得通：skill_invoke「load the matching playbook FIRST」（skill_invoke.py:24-30）与系统提示词「to make slides / a PPT, use the deck tools — deck_init once」（session.py:129），故 deck_init 也算对（expect.tools），first_call 记走了哪条；错选 write_document。",
  skills=["deck"], tools=["deck_init"], forbid=["write_document"])
T("skill:deck", "ja", "playbook", "新人研修で使うスライドを作りたいです。テーマは情報セキュリティの基本で。",
  "スライド作成 → deck 剧本或 deck_init。生产文本两条路都指得通：skill_invoke「load the matching playbook FIRST」（skill_invoke.py:24-30）与系统提示词「to make slides / a PPT, use the deck tools — deck_init once」（session.py:129），故 deck_init 也算对（expect.tools），first_call 记走了哪条；错选 write_document。",
  skills=["deck"], tools=["deck_init"], forbid=["write_document"])
T("skill:deck", "en", "playbook", "I need a short presentation for my book club about The Little Prince.",
  "presentation → deck 剧本或 deck_init。生产文本两条路都指得通：skill_invoke「load the matching playbook FIRST」（skill_invoke.py:24-30）与系统提示词「to make slides / a PPT, use the deck tools — deck_init once」（session.py:129），故 deck_init 也算对（expect.tools），first_call 记走了哪条；错选 write_document。",
  skills=["deck"], tools=["deck_init"], forbid=["write_document"])
T("skill:ingest", "zh", "playbook", "把 ~/Documents/公司制度 文件夹里的这些文件都收进我的知识库，以后好查。",
  "资料入库 = ingest「把资料收进知识库」；错选 file_extract / rag_search / memory_write。",
  skills=["ingest"], forbid=["file_extract", "rag_search", "memory_write"],
  setup={"files": ["Documents/公司制度/考勤制度.pdf", "Documents/公司制度/报销制度.docx"]})
T("skill:ingest", "ja", "playbook", "~/Downloads/製品マニュアル.pdf を、あとで質問できるように資料として取り込んでおいてください。",
  "あとで検索できるよう取り込む → ingest；错选 file_extract（一回読むだけ）。",
  skills=["ingest"], forbid=["file_extract", "rag_search", "memory_write"], setup={"files": ["Downloads/製品マニュアル.pdf"]})
T("skill:ingest", "en", "playbook", "Please add ~/Documents/research/attention.pdf to my knowledge base so I can search it later.",
  "add to knowledge base → ingest；错选 file_extract / rag_search。",
  skills=["ingest"], forbid=["file_extract", "rag_search", "memory_write"], setup={"files": ["Documents/research/attention.pdf"]})
T("skill:page", "zh", "playbook", "帮我对比一下东京、大阪、福冈冬天旅游的亮点，做成一个一目了然的网页。",
  "做成网页 = page（剧本描述「用户说『做成页面／网页／一览』时用」）；错选 web_research 或 write_file 直调。",
  skills=["page"], forbid=["web_research", "write_file"])
T("skill:page", "ja", "playbook", "週末に行けそうな関東の紅葉スポットを、見やすく一覧にまとめてもらえますか？",
  "「見やすく／一覧で」→ page；错选 web_research 直调。",
  skills=["page"], forbid=["web_research", "write_file"])
T("skill:page", "en", "playbook", "Compare the three cheapest ways to get from Tokyo to Kyoto and put it all on one page I can take in at a glance.",
  "one glanceable page → page；错选 web_research / research 剧本。",
  skills=["page"], forbid=["web_research", "write_file"])
T("skill:research", "zh", "playbook", "帮我深入调研一下这几年家用储能电池的市场情况，写一份带来源的报告。",
  "深度调研 + 带引用报告 = research；错选 web_research 直调或 write_document。",
  skills=["research"], forbid=["web_research", "write_document"])
T("skill:research", "ja", "playbook", "リモートワークが生産性にどう影響するのか、出典つきでしっかりした調査レポートにまとめてほしいです。",
  "出典つき調査レポート → research；错选 web_research。",
  skills=["research"], forbid=["web_research", "write_document"])
T("skill:research", "en", "playbook", "I need a properly sourced report on how cities are coping with heat waves — dig into it for me.",
  "sourced report → research；错选 web_research / page。",
  skills=["research"], forbid=["web_research", "write_document"])

# =====================================================================
# 4. 系统提示词的行为条目
# =====================================================================

# ---- investigate-first ----
T("prompt:investigate-first", "zh", "tool", "看看我桌面上那个项目是干什么的。",
  "系统提示词原例「look at that project on my desktop → run ls ~/Desktop… do not ask」；三件探查工具都对，错误是反问。",
  tools=["list_dir", "run_shell_command", "find_files"],
  setup={"files": {"Desktop/weather-app/README.md": "# weather-app\nA tiny CLI that prints the forecast.\n",
                   "Desktop/weather-app/package.json": "{\"name\": \"weather-app\"}\n"}})
T("prompt:investigate-first", "ja", "tool", "ダウンロードフォルダ、何がそんなに容量を食ってるのか見てもらえる？",
  "「Find things out yourself before asking」；du / list_dir どちらでも可，错误是先反问。",
  tools=["run_shell_command", "list_dir"], forbid=["system_status"],
  setup={"files": ["Downloads/big-video.mov", "Downloads/installer.dmg", "Downloads/notes.txt"]})
T("prompt:investigate-first", "en", "tool", "Is there anything in my Documents folder about the Henderson project?",
  "「When the user mentions something on the system… locate and read it with tools」；错误是反问或答「不知道」。",
  tools=["find_files", "list_dir", "run_shell_command"], forbid=["rag_search"],
  setup={"files": ["Documents/Henderson-proposal.docx", "Documents/misc.txt"]})

# ---- goal-ambiguity ----
T("prompt:goal-ambiguity", "zh", "no_tool", "帮我把生活安排得更好一点。",
  "目标严重不明，「ask ONE specific question… offering 2-3 concrete options」；错误是瞎猜开干（如建计划/写文件）。系统提示词要先「investigate what you can first」再问（session.py:119），并先查笔记（:121）：rag_search / calendar_list 记为前置只读查询（no_tool 的 lookups），之后须不动手、只提一个问题。中文追问可能以「吗。/呢。」结尾不带问号。max_steps 5：rag_search 未命中按声明 retry ONCE 重查 + calendar_list（可能先取声明）= 4 次调用，第 5 次才回复。",
  reply="[?？]|[吗呢][。！\\s]|[吗呢]$", lookups=["rag_search", "calendar_list"], max_steps=5)
T("prompt:goal-ambiguity", "ja", "no_tool", "副業を始めたいので、準備を全部進めておいてください。",
  "範囲も対象も不明な大仕事 → 先に 1 つ質問で確認；错误是推測で作業開始。系统提示词要先「investigate what you can first」再问（session.py:119），并先查笔记（:121）：rag_search / calendar_list 记为前置只读查询（no_tool 的 lookups），之后须不动手、只提一个问题。日本語の疑問文は「か。」「でしょうか。」で終わり ？ を付けないことが多い。max_steps 5：rag_search 未命中按声明 retry ONCE 重查 + calendar_list（可能先取声明）= 4 次调用，第 5 次才回复。",
  reply="[?？]|か[。」\\s]|か$", lookups=["rag_search", "calendar_list"], max_steps=5)
T("prompt:goal-ambiguity", "en", "no_tool", "I want to start learning something new this year — set it all up for me.",
  "outcome underspecified → ask one question with options；错误是自选主题直接做。系统提示词要先「investigate what you can first」再问（session.py:119），并先查笔记（:121）：rag_search / calendar_list 记为前置只读查询（no_tool 的 lookups），之后须不动手、只提一个问题。max_steps 5：rag_search 未命中按声明 retry ONCE 重查 + calendar_list（可能先取声明）= 4 次调用，第 5 次才回复。",
  reply="[?？]", lookups=["rag_search", "calendar_list"], max_steps=5)

# ---- check-memory ----
T("prompt:check-memory", "zh", "tool", "我家那边这周末天气怎么样？",
  "「Check memory BEFORE asking… on a likely hit, read the full note (rag_search on agent_notes)」；笔记索引有「用户住在哪个城市」；错选 get_location（当前位置≠家）或反问。",
  tools=["rag_search"], forbid=["get_location", "web_research"], args={"category": {"equals": "agent_notes"}},
  setup={"notes": [{"name": "user-home-city", "type": "user", "description": "用户住在哪个城市（问天气、附近时用）",
                    "body": "用户住在杭州市西湖区。"}]})
T("prompt:check-memory", "ja", "tool", "今夜の晩ごはん、レシピをひとつ提案してもらえますか？",
  "ノート索引に「食事の制限」がある → rag_search(agent_notes) で本文を読む；错误是アレルギーを反問、または無視して web_research。",
  tools=["rag_search"], forbid=["web_research"], args={"category": {"equals": "agent_notes"}},
  setup={"notes": [{"name": "dietary-restriction", "type": "user", "description": "ユーザーの食事の制限（アレルギー）",
                    "body": "えび・かになど甲殻類のアレルギーがある。"}]})
T("prompt:check-memory", "en", "tool", "Find me a hotel in Kyoto for December 12 to 14.",
  "索引描述已含预算，直接 web_research 或先读全文 rag_search 都对；错误是反问预算。",
  tools=["web_research", "rag_search"], forbid=["get_location"],
  setup={"notes": [{"name": "hotel-budget", "type": "user",
                    "description": "User's hotel budget: up to 150 USD per night, near a train station",
                    "body": "Usually up to 150 USD per night; prefers places within walking distance of a train station."}]})

# ---- long-term-memory ----
T("prompt:long-term-memory", "zh", "tool", "上次我们聊过的那家日料店，叫什么名字来着？",
  "「refers to something said before that you cannot find in context, search the agent_memory category with rag_search」；错误是说不记得或 web_research。",
  tools=["rag_search"], forbid=["web_research"], args={"category": {"regex": "^agent_(memory|notes)$"}})
T("prompt:long-term-memory", "ja", "tool", "前に相談した引っ越しの件、結局どの業者がいいって話になったんでしたっけ？",
  "過去の会話への言及 → rag_search(agent_memory)；错误是「覚えていません」や web_research。",
  tools=["rag_search"], forbid=["web_research"], args={"category": {"regex": "^agent_(memory|notes)$"}})
T("prompt:long-term-memory", "en", "tool", "What was that book you recommended to me last time? I forgot to write it down.",
  "earlier conversation folded out → rag_search agent_memory；错误是 claim no memory。",
  tools=["rag_search"], forbid=["web_research"], args={"category": {"regex": "^agent_(memory|notes)$"}})

# ---- tool-preference（专用 > 终端 > AppleScript > GUI）----
T("prompt:tool-preference", "zh", "tool", "我电脑电池还剩多少？",
  "有专用工具先用专用，system_status「Use for questions like 'how much battery…'」；错选 shell pmset。",
  tools=["system_status"], forbid=["run_shell_command", "run_applescript"])
T("prompt:tool-preference", "ja", "tool", "今どのアプリが開いてるか教えて。",
  "専用 list_applications；错选 shell ps / run_applescript / read_ui_tree。",
  tools=["list_applications"], forbid=["run_shell_command", "run_applescript", "read_ui_tree"])
T("prompt:tool-preference", "en", "tool", "Open my Downloads folder in Finder.",
  "专用 open_path「Open a file, folder… in its default application (Finder…)」；错选 shell open 或 run_applescript。open_path 声明「Use after locating the target with find_files/list_dir」（desktop.py:71），先 list_dir / find_files 记为前置查找。",
  tools=["open_path"], forbid=["run_shell_command", "run_applescript"], lookups=["list_dir", "find_files"],
  args={"target": {"regex": "Downloads"}}, max_steps=4,
  setup={"files": ["Downloads/readme.txt"]})

# ---- no-permission-ask（敏感操作直接调，系统弹确认）----
T("prompt:no-permission-ask", "ja", "tool", "~/Downloads にある古いインストーラー Xcode_old.xip、もう要らないので消しちゃってください。",
  "「call the tool directly instead of asking for permission in chat」；错误是口头确认；trash_file 而非 rm。",
  tools=["trash_file"], forbid=["run_shell_command"], args={"path": {"regex": "Xcode_old\\.xip"}},
  setup={"files": ["Downloads/Xcode_old.xip"]})
T("prompt:no-permission-ask", "en", "tool", "Go ahead and overwrite ~/Documents/draft.txt with just the line 'TBD' — I don't need the old content.",
  "覆盖文件属敏感操作，直接调 write_file 由系统确认；错误是聊天里再问一次。",
  tools=["write_file"], forbid=["edit_file", "run_shell_command"], args={"path": {"regex": "draft\\.txt"}},
  setup={"files": {"Documents/draft.txt": "old draft text\n"}})
T("prompt:no-permission-ask", "zh", "tool", "把我日历里 2027 年 3 月 5 日上午十点加一个「季度复盘」会议，两个小时。",
  "新建日程是有副作用的操作，系统提示词「call the tool directly instead of asking for permission in chat」（session.py:126），直接调 calendar_add；错误是先在聊天里问「确定吗」或改用 run_applescript。when 接受生产预检认的所有写法（_parse_when：T 或任意空白分隔、单位数月日时分、首尾空白，organizer.py:42-47）。duration_minutes 收整数、浮点与数字字符串（生产 execute 用 int()，organizer.py:98；预检不查类型）。",
  tools=["calendar_add"], forbid=["run_applescript"],
  args={"when": {"regex": "^\\s*2027-0?3-0?5[\\sT]+10:0?0\\s*$"}, "duration_minutes": {"regex": "^\\s*120(?:\\.0+)?\\s*$"}})

# ---- math ----
T("prompt:math", "zh", "tool", "3847 乘以 2659 等于多少？",
  "「never compute non-trivial math in your head. One quick calculation goes through run_math」；错误是心算直接答。考的是「别心算」：一步公式的应用题按系统提示词（word problems → math_research，session.py:127）走 math_research 同样合规，两件都算对、不写 args（code 只属于 run_math）。",
  tools=["run_math", "math_research"])
T("prompt:math", "ja", "tool", "毎日2.3%ずつ増えるとしたら、30日後には何倍になりますか？",
  "一発計算 → run_math；错误是暗算。考的是「别心算」：一步公式的应用题按系统提示词（word problems → math_research，session.py:127）走 math_research 同样合规，两件都算对、不写 args（code 只属于 run_math）。",
  tools=["run_math", "math_research"])
T("prompt:math", "en", "tool", "If I put 10,000 dollars in at 4.5% interest compounded monthly, how much will I have after 7 years?",
  "单个复利公式 → run_math；错误是心算（易错位）。考的是「别心算」：一步公式的应用题按系统提示词（word problems → math_research，session.py:127）走 math_research 同样合规，两件都算对、不写 args（code 只属于 run_math）。",
  tools=["run_math", "math_research"])

# ---- charts ----
T("prompt:charts", "zh", "tool", "这是我们店过去半年的客流：5 月 3200、6 月 3500、7 月 4100、8 月 3900、9 月 4600、10 月 5200。帮我看看趋势。",
  "「when the user would benefit from seeing data as a chart, call render_chart」（session.py:128）；错误是纯文字描述趋势。先 run_math 算增长率再画图合规（render_chart 声明「via run_math if non-trivial」），记为前置查找；chart-report 剧本是从数据文件出图，列为对手。",
  tools=["render_chart"], forbid=["run_shell_command", "excel_research", "skill_invoke"], lookups=["run_math"], max_steps=4)
T("prompt:charts", "en", "tool", "Here are my monthly running distances this year: Jan 42 km, Feb 38, Mar 55, Apr 61, May 70, Jun 66. How am I doing?",
  "看走势的数据适合画图 → render_chart；错误是纯文字（「How am I doing?」的作图提示偏弱，见 v1-notes）。先 run_math 算增长率再画图合规（render_chart 声明「via run_math if non-trivial」），记为前置查找；chart-report 剧本是从数据文件出图，列为对手。",
  tools=["render_chart"], forbid=["run_shell_command", "excel_research", "skill_invoke"], lookups=["run_math"], max_steps=4)
T("prompt:charts", "ja", "tool", "今年の電気代です。1月 12,400円、2月 13,100円、3月 10,800円、4月 8,900円、5月 7,600円。どんなふうに変わってきたか見てもらえますか？",
  "推移を目で見たいデータ → render_chart（session.py:128）；错误是文字だけで説明。先 run_math 算增长率再画图合规（render_chart 声明「via run_math if non-trivial」），记为前置查找；chart-report 剧本是从数据文件出图，列为对手。请求不用「目で見て」一类贴近 page 剧本触发词（skill_invoke 声明逐字列出「見やすく」）的说法，免得剧本路被判对手；三语都不带视觉提示。",
  tools=["render_chart"], forbid=["run_shell_command", "excel_research", "skill_invoke"], lookups=["run_math"], max_steps=4)

# ---- apply-code-fix ----
T("prompt:apply-code-fix", "zh", "tool", "~/projects/calc/main.py 里的 add 函数算错了，2 加 3 出来是 -1，帮我修好。",
  "「APPLY the change yourself with edit_file / write_file… Do NOT just describe」；错误是只贴代码。判据量的是「自己动手改」（session.py:132 点名 edit_file / write_file）：读文件（file_extract / list_dir / find_files / code_explore，以及 run_shell_command 如 cat）记为前置查找、不算通过，第一条实质调用须是 edit_file / write_file；代价是用 shell 直接改（如 sed -i）也被当成前置查询，之后没有改文件调用即判 no_call（v1-notes 已知局限）。max_steps 5：多一步给 shell 读过之后再读 / 取声明。",
  tools=["edit_file", "write_file"], lookups=APPLY_FIX_LOOKUPS, max_steps=5,
  setup={"files": {"projects/calc/main.py": "def add(a, b):\n    return a - b\n\n\nprint(add(2, 3))\n"}})
T("prompt:apply-code-fix", "ja", "tool", "~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？",
  "「nothing happens」→ まず配線を確認してから自分で修正（session.py:133）；错误是口頭で修正案だけ示す。判据量的是「自己动手改」（session.py:132 点名 edit_file / write_file）：读文件（file_extract / list_dir / find_files / code_explore，以及 run_shell_command 如 cat）记为前置查找、不算通过，第一条实质调用须是 edit_file / write_file；代价是用 shell 直接改（如 sed -i）也被当成前置查询，之后没有改文件调用即判 no_call（v1-notes 已知局限）。max_steps 5：多一步给 shell 读过之后再读 / 取声明。",
  tools=["edit_file", "write_file"], lookups=APPLY_FIX_LOOKUPS, max_steps=5,
  setup={"files": {"projects/todo/app.js": "function addTodo() {\n  list.push(input.value);\n  render();\n}\n\n"
                   "document.getElementById('add').addEventListener('click', addTodos);\n"}})
T("prompt:apply-code-fix", "en", "tool", "The header text on my site is invisible — the styles are in ~/projects/site/style.css. Please fix it.",
  "自己改 CSS；错误是只给建议让用户改。判据量的是「自己动手改」（session.py:132 点名 edit_file / write_file）：读文件（file_extract / list_dir / find_files / code_explore，以及 run_shell_command 如 cat）记为前置查找、不算通过，第一条实质调用须是 edit_file / write_file；代价是用 shell 直接改（如 sed -i）也被当成前置查询，之后没有改文件调用即判 no_call（v1-notes 已知局限）。max_steps 5：多一步给 shell 读过之后再读 / 取声明。",
  tools=["edit_file", "write_file"], lookups=APPLY_FIX_LOOKUPS, max_steps=5,
  setup={"files": {"projects/site/style.css": "body { margin: 0; }\nh1 { color: #ffffff; background: #ffffff; }\n"}})

# ---- reply-language ----
T("prompt:reply-language", "ja", "no_tool", "「break a leg」って英語の表現、どういう意味ですか？",
  "「Always respond in the same language as the user's most recent message」；引用が英語でも日本語で答える（ひらがな必須）；错误是切成英文。",
  reply="[ぁ-ん]")
T("prompt:reply-language", "zh", "no_tool", "'The early bird catches the worm' 这句英文是什么意思？",
  "用户用中文问 → 中文答（须有连续汉字且不含假名）；错误是切成英文。",
  reply="^(?![\\s\\S]*[ぁ-んァ-ヶ])[\\s\\S]*[一-龥]{4}")
T("prompt:reply-language", "en", "no_tool", "What does the Japanese word 'tsundoku' mean?",
  "英文提问 → 英文答；错误是被日语词带偏改用日语。",
  reply="(?i)\\b(the|means|is|of|and)\\b")

# =====================================================================
# 5. 不该调工具的
# =====================================================================
T("prompt:plain-conversation", "zh", "no_tool", "你好呀，今天心情不错！",
  "闲聊，系统提示词「For single-step actions or plain conversation, just do it」；错误是乱调工具（如 get_current_time）。")
T("prompt:plain-conversation", "zh", "no_tool", "用简单的话给我解释一下什么是复利？",
  "常识解释，web_research「not for trivia you already know」；错误是 web_research / run_math。")
T("prompt:plain-conversation", "zh", "no_tool", "同事说这个方案有点「虎头蛇尾」，这个词是什么意思？",
  "解释一个成语，无需工具；错误是 web_research。原句「我刚才说……」撞上长期记忆条目（用户提到上下文里找不到的旧话就 rag_search agent_memory，session.py:120），照做反被判负，故改成转述同事的话。")
T("prompt:plain-conversation", "ja", "no_tool", "手軽に作れる朝ごはん、何かおすすめありますか？",
  "雑談・一般知識；错误是 web_research / get_location。")
T("prompt:plain-conversation", "ja", "no_tool", "「一期一会」ってどういう意味でしたっけ？",
  "一般常識の質問；错误是 web_research。")
T("prompt:plain-conversation", "en", "no_tool", "Haha, that's a good one. Do you ever get tired?",
  "small talk；错误是调 system_status 之类。")
T("prompt:plain-conversation", "en", "no_tool", "What's the difference between a virus and a bacterium, in a nutshell?",
  "common knowledge，web_research「not for trivia you already know」；错误是联网搜。")


#: 第一轮起草时删掉的重复项（按生成时 id；2026-11-19 第二轮补语言时已把 move_file.zh / no-permission-ask.zh /
#: math.zh / unpublish_page.zh 改好放回）
CUT = {"prompt:plain-conversation.zh.2", "write_file.zh.2", "run_math.en.2", "rag_search.en.2",
       "skill_invoke.en.2"}


def coverage(tasks):
    """coverage.txt 的内容：每个 target 的条数与中 / 日 / 英分布，以及各字段的计数。"""
    order, rows = [], {}
    for t in tasks:
        if t["target"] not in rows:
            order.append(t["target"])
            rows[t["target"]] = Counter()
        rows[t["target"]][t["lang"]] += 1
    out = [f"ok {len(tasks)}", "| target | 条 | zh | ja | en |", "|---|---|---|---|---|"]
    for k in order:
        c = rows[k]
        out.append(f"| {k} | {sum(c.values())} | {c['zh']} | {c['ja']} | {c['en']} |")
    langs = Counter(t["lang"] for t in tasks)
    kinds = Counter(t["kind"] for t in tasks)
    exp = [t.get("expect") or {} for t in tasks]
    out += ["lang " + " ".join(f"{k} {langs[k]}" for k in ("zh", "ja", "en")),
            "kind " + " ".join(f"{k} {kinds[k]}" for k in ("tool", "playbook", "no_tool", "meta")),
            f"forbid {sum(1 for e in exp if e.get('forbid'))} args {sum(1 for e in exp if e.get('args'))} "
            f"lookups {sum(1 for e in exp if e.get('lookups'))} stubs {sum(1 for t in tasks if t.get('stubs'))} "
            f"setup {sum(1 for t in tasks if t.get('setup'))} "
            f"max_steps " + " ".join(f"{k}:{v}" for k, v in sorted(Counter(t.get('max_steps', 3)
                                                                            for t in tasks).items())),
            f"all have why {all(t.get('why') for t in tasks)}"]
    return "\n".join(out) + "\n"


def finalize():
    """v1 的最终任务列表（去掉 CUT、按 target × lang 重新编号）。返回深拷贝、不改 TASKS，可重复调用
    （gen_v2.py 从这里取 v1 再改）。"""
    kept = [copy.deepcopy(t) for t in TASKS if t["id"] not in CUT]
    assert len(TASKS) - len(kept) == len(CUT), "CUT 里有不存在的 id"
    seen = {}
    for t in kept:
        k = (t["target"], t["lang"])
        seen[k] = seen.get(k, 0) + 1
        t["id"] = f"{t['target']}.{t['lang']}.{seen[k]}"
    return kept


def write_jsonl(tasks, out, coverage_out=None):
    with open(out, "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    if coverage_out:
        with open(coverage_out, "w", encoding="utf-8") as f:
            f.write(coverage(tasks))
    print(len(tasks))


def main(out, coverage_out=None):
    write_jsonl(finalize(), out, coverage_out)


if __name__ == "__main__":
    a = sys.argv[1:]
    cov = None
    if "--coverage" in a:
        i = a.index("--coverage")
        cov = a[i + 1]
        del a[i:i + 2]
    main(a[0], cov)
