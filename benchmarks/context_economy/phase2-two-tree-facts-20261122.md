# 两棵树跑 toolsel 驱动：代码事实证据（HEAD ad6709a4；harness 未入库，按工作树当前内容引用）

## 定位方式（全部 __file__.resolve() 相对）
- benchmarks/context_economy/toolsel/run_toolsel.py:60-67
    HERE = Path(__file__).resolve().parent / REPO = HERE.parents[2] / BACKEND = REPO / "backend"
    for _p in (BACKEND / "benchmarks", BACKEND): sys.path.insert(0, ...) ; sys.path.append(str(REPO / "benchmarks"))
- run_toolsel.py:75  spec_from_file_location(key, HERE / f"{name}.py")   (scoring / pathcheck)
- run_toolsel.py:87-89  REPO_SKILLS = REPO / "skills"; PAGE_SKILL = REPO / "docs" / "plans" / "demo-20261111" / "page.md"; LEDGER_PY = HERE.parent / "ledger.py"
- run_toolsel.py:1712-1714  剧本从 REPO_SKILLS / PAGE_SKILL 复制进沙箱
- benchmarks/context_knee/prefix.py:42  _BACKEND = Path(__file__).resolve().parents[2] / "backend"
- prefix.py:49-50  tool_token_audit 从 _BACKEND / "scripts" / "tool_token_audit.py" 载入
- prefix.py:190  local = _BACKEND / "models" / Path(repo).name   （分词器）
- benchmarks/context_knee/run_knee.py:31-38  同样的 __file__ 相对 + sys.path 插入
- benchmarks/context_economy/ledger.py:39-41,50-51  REPO = Path(__file__).resolve().parents[2]; REPO_SKILLS; page.md
- backend/scripts/tool_token_audit.py:26-27,35,176  BACKEND = Path(__file__).resolve().parents[1]; SkillRegistry(REPO_ROOT / "skills", ...)
- backend/benchmarks/model_eval/run_eval.py:18-19  sys.path.insert(0, str(HERE.parents[1]))
- backend/framework/utils/config_loader.py:18-20  BACKEND_DIR = Path(__file__).resolve().parents[2]; CONFIG_PATH = REPO_ROOT / "config.yaml"
- config_loader.py:33-34  data_dir = AGENT_DATA_DIR 或 BACKEND_DIR
- backend/framework/utils/model_selection.py:15,40  SELECTION_FILE = REPO_ROOT / ".model-selection"（remote 装配期经 backends/remote/backend.py:175 resolve_endpoints 读；缺失 -> 回落缺省，只影响被丢弃的 [0] 项）
- backend/framework/mcp/tools/api_tool_factory.py:64,359-360,400  DECL_DIR = parents[4]/"api_tools"；目录不存在返回空
- backend/framework/utils/path_guard.py:126-127, shell_exec.py:25-26  受保护路径以 config_loader.REPO_ROOT 为根（副本里 = 副本根）
- 沙箱：run_toolsel.py:294-300  HOME / AGENT_DATA_DIR / HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE 覆写；os.chdir(self.root)
- main：run_toolsel.py:2636-2642  tasks / out 在 sandbox.enter() 之前 resolve（相对路径按调用时 cwd）

## venv（backend/.venv，主检出里是真目录）
- site-packages/*.pth 只有 distutils-precedence.pth（setuptools shim，无路径）
- *.egg-link：无；site-packages 深度 2 内无 direct_url.json；无 framework / agent 相关包（只有 pyobjc_framework_* dist-info）
- pyvenv.cfg：include-system-site-packages = false；command 行写的是主检出 venv 路径（仅记录，不参与 import）
- grep backend/framework 等驱动依赖文件中无写死的 /Volumes 或 /Users 运行时路径（只有注释/示例文本）
- framework 读取的环境变量：INFER_API_KEY / AGENT_API_KEY / RAG_COMPUTE_HOST / RAG_API_KEY / PATH / MOE_SORT_MIN_SIZE / LANG /
  INFER_REMOTE_HOST / INFER_QUANT / INFER_KV_TTL_DAYS / INFER_KV_PERSIST / INFER_GPU_FRAC / AGENT_INSTANCE_ID / AGENT_DATA_DIR；无指向仓库的路径变量

## remote 运行时的非 git 输入
- run_toolsel.py:2557-2561  link = sandbox.data / "models"; link.symlink_to(BACKEND / "models")；K.make_engine(...)
- run_knee.py:628-634  host 空 -> SystemExit "remote 需要算力端地址：设环境变量 INFER_REMOTE_HOST"；无 INFER_API_KEY 只警告；resolve_tokenizer_only_path
- path_resolver.py:20-24,56-67  _models_root() = data_dir()/"models"；无 .download_complete / .tokenizer_only_complete 标记 -> snapshot_download（HF 离线已强制）
- backends/remote/backend.py:167  AutoTokenizer.from_pretrained(str(model_path))；:224 INFER_API_KEY
- backend/models/Qwen3.8-27B-INT4：19M，含 .tokenizer_only_complete、tokenizer.json 等（git 忽略：.gitignore:24 backend/models/）
## fake / estimate
- prefix.py:191-192  目录不在 -> (None, None, "本地分词器目录不在")；run_toolsel.py:1815-1816 -> "unavailable"，prefix_tokens = None
- fake 缺省模型 gemma-4-31b-it-4bit（run_toolsel.py:86），本地目录 17G（含权重）

## 链脚本（run_baseline_colab.sh）
- :41-42 ROOT=${0:A:h:h:h:h}; cd "$ROOT"   :52-56 TASKS/OUT/CHAIN/PY/TOOLSEL 均为相对 ROOT 的相对路径
- :146-150 run_driver 子 shell：set -a; . ./.env.local || exit 97；INFER_REMOTE_HOST="$_bl_host" PYTHONUNBUFFERED=1 exec "$_bl_py" "$_bl_drv" --backend remote --model ... --tasks "$1" --reps "$2" --run-timeout 180 --out "$3"
- :164 干跑 "$PY" "$TOOLSEL" --estimate（主检出驱动）
- :173-188 host 来自 ./colab/deploy.sh status 的 JSON "host"
- :268-279 PASSES 循环，每遍 run_driver "$TASKS" "$REPS" "$OUT/pass$n" "$CHAIN/toolsel.pass$n.log" "$PASS_BUDGET_SEC"

## compare.py
- :124-132 COMPARABLE_KEYS / DEFAULTED_KEYS / VERSION_KEYS / NOTE_KEYS（见报告）
- :161-166 comparability_problems；:326-331 不可比即拒（EXIT_REFUSED）除非 --force
- :354-358 NOTE_KEYS 只点名；git_dirty is True 才出警告
- :361-371 非同版本：列出文本不同的件、只在 A/B 的件、代码不同的件，继续出表

## 测试
- backend/tests/conftest.py:12-14  BACKEND_ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, ...)
- backend/tests/test_context_economy_toolsel.py:28-31,37-38  REPO = Path(__file__).resolve().parents[2]; DRIVER = REPO/benchmarks/.../run_toolsel.py；子进程用 sys.executable（:510,:789,:1049）
- backend/tests/_tool_fleet.py:13-19,42-44  tool_token_audit 按 BACKEND 载入；本地模型目录不在 -> pytest.skip
- backend/tests/test_model_visible_text.py:53  SNAP = Path(__file__).parent / "data" / "model_visible_text.snap"
- 主检出 backend/ 与仓库根均无 pytest.ini / pyproject.toml / setup.cfg / tox.ini / 根 conftest.py；backend/tests/__init__.py 存在

## du -sh（主检出）
backend 36G | backend/.venv 1.8G | backend/models 33G（另量）| backend/framework 2.8M（另量）| benchmarks 333M | benchmarks/data 326M
skills 20K | docs 1.9M | apple-app 7.9G | frontend 278M | colab 524K | protocol 268K | scripts 104K | rag 10G | .git 42M
backend/models 细分：Qwen3.8-27B-4bit 15G, Qwen3.8-27B-INT4 19M, Qwen3.8-27B-MTP-4bit 253M, gemma-4-26B-A4B-it 31M, gemma-4-31B-it 31M,
  gemma-4-31B-it-qat-w4a16-ct 31M, gemma-4-31b-it-4bit 17G
backend 小目录：benchmarks 19M, tests 3.5M, scripts 504K；benchmarks/context_knee 708K, benchmarks/context_economy 1.6M
