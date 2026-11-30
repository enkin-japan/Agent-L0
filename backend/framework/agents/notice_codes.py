"""护栏终止说明 / 步骤失败原因的稳定代号表（build 87 S7：跟随客户端界面语言）。

与 progress_codes.py（build 84，`tool_progress` 的 code/args）同一条路：后端照旧发中文文本，
另附稳定代号 `code`（点分小写）与扁平参数 `args`（只含 str / int）；客户端认识代号且参数齐全
时按界面语言渲染模板，否则显示后端文本原样。

两个出口：
- 助手消息的 `notice`：`[{"code", "args"}, ...]`，一条句组一项（终止说明在前，追加的检索附注在后）。
  `content` 由本表按顺序渲染、以 NOTICE_JOINER 连接得到；客户端只在**每一项**都认识且参数齐全时
  按同一顺序、同一连接符重渲染，否则显示 `content`。`notice` 随消息落盘、经历史下发，但
  **永不进模型 prompt**（两个方言的 prompt_builder 只读 role / content / thoughts / tool_calls /
  tool_responses / name，见 backend/tests/test_notice_codes.py 的 prompt 中立性测试）。
- `step_failed` 事件的扁平 `code` / `args`（与 `tool_progress` 同形），描述 `reason`。

不变量：
- **文本由本表渲染**：`content` / `reason` 只经 render() 得到，文本与代号不会漂移；终止说明与
  检索附注的中文与改动前逐字节相同（test_notice_codes.py 以改动前源码的展开值为 golden 锁定）。
- **中文模板是权威**：app 侧 `StepText.noticeTemplates`（apple-app/Sources/Store/ChatMessage.swift）
  与本表逐字相同，日/英译文挂在 L10n.swift 以 zh 模板为键的表项里——同一测试文件三方对齐。
- 占位符写法 `{name}`（不带格式说明，模板里不出现字面花括号）；参数只准 str / int。
  千分位数字（上下文 token 数）由发送方格式化成字符串再传，客户端原样代入。
- 可选句段（如「期间另有子调研生成 N 次」）是独立模板，不把预渲染的中文片段塞进 args。
"""
from typing import Any, Dict, List, Mapping, Optional

from .progress_codes import ArgValue, clean_args

NOTICE_JOINER = "\n\n"

_RETRIEVAL_INCOMPLETE = ("知识库检索尚未完成，未取得所需资料的有效证据，因此暂时无法根据你的资料回答。"
                         "请稍后重试或检查知识库与计算端连接；本轮未用模拟数据补答。")
_SUB_GEN_TAIL = ("本轮主循环 {iterations} 次、子调研生成 {sub_generations} 次。"
                 "可以试试：①减少调研类工具的连续调用；②把任务拆小分别发起。")
_MAX_ITER_TAIL = ("可以试试：①把任务拆成几个更小的目标分别发起；②缩小范围（只处理一部分）；"
                  "③告诉我可以跳过哪些环节。")

# 代号 → 中文模板。新增发送点：在这里加一行，app 侧 StepText.noticeTemplates 与 L10n.table
# （以模板为键，补 ja / en）同步各加一行；测试逐项核对三处一致。
NOTICE_TEMPLATES: Dict[str, str] = {
    # 终止说明（助手消息 notice 的首项）
    "abort.context_ceiling": ("上下文已达模型上限（{tokens} / 上限 {limit} token，"
                              "生成预留 {reserve}），本轮已停止。可以试试：①新开会话继续；"
                              "②把任务拆小分别发起；③减少大输出工具的连续调用。"),
    "abort.retrieval_incomplete": _RETRIEVAL_INCOMPLETE,
    "abort.sub_generations_reached": "子调研生成已达预算上限（{max} 次），任务终止。" + _SUB_GEN_TAIL,
    "abort.sub_generations_near": ("子调研生成接近预算上限（{max} 次），且未能据已收集的材料作答，"
                                   "任务终止。" + _SUB_GEN_TAIL),
    "abort.repetition": "模型连续两次陷入重复输出，本轮已停止。",
    "abort.runaway_call": ("多次生成工具调用参数失控（超长复读），已终止本次任务。"
                           "可以试试：①把需求拆成几件更小的事分别发起；"
                           "②如果涉及长文本，让我分段处理。"),
    "abort.parse_loop": ("多次未能解析要调用的工具格式，已终止本次任务。"
                         "可以试试：①原样重发一次；②把需求说得更简单具体些；"
                         "③把任务拆成几个更小的步骤分别提出。"),
    "abort.max_iterations": "任务在 {max} 次主循环迭代内未能收敛，已终止。" + _MAX_ITER_TAIL,
    "abort.max_iterations_sub_generations": ("任务在 {max} 次主循环迭代内未能收敛"
                                             "（期间另有子调研生成 {sub_generations} 次），已终止。"
                                             + _MAX_ITER_TAIL),
    # 追加附注（终止说明之后的独立句组）
    "note.retrieval_incomplete": _RETRIEVAL_INCOMPLETE,
    # step_failed 的 reason
    "step.iteration_budget": "本步在 {max} 次迭代内未完成",
}


def render(code: str, args: Optional[Mapping] = None) -> str:
    """按中文模板渲染。未登记的代号抛 KeyError、缺参抛 KeyError——发送点写错应在测试里红，
    而不是在线上发出空文本或半截占位符。"""
    return NOTICE_TEMPLATES[code].format(**clean_args(args))


def notice_item(code: str, **args: ArgValue) -> Dict[str, Any]:
    """一项 notice：`{"code", "args"}`（args 已清洗）。构造时即渲染一次，缺参当场抛。"""
    cleaned = clean_args(args)
    render(code, cleaned)
    return {"code": code, "args": cleaned}


def render_notice(items: List[Mapping[str, Any]]) -> str:
    """notice 列表 → content：各项按序渲染，以 NOTICE_JOINER 连接。"""
    return NOTICE_JOINER.join(render(i["code"], i.get("args")) for i in items)


def step_failure(code: str, **args: ArgValue) -> Dict[str, Any]:
    """step_failed 的 `reason` / `code` / `args` 三键（reason 由模板渲染）。"""
    cleaned = clean_args(args)
    return {"reason": render(code, cleaned), "code": code, "args": cleaned}
