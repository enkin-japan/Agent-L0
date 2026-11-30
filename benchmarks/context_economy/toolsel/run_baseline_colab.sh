#!/bin/zsh
# 工具选择评测的基线链：接手一台已经 READY 的 Colab VM（默认）或自己起机（START=1）→ 跑 PASSES 遍（默认 1）或 ARMS 里的各臂各一遍 → 无论结果都 stop。
# 付费算力铁则（CLAUDE.md「Long tasks」）：消费动作与停机链在同一个后台脚本里，不依赖主会话被唤醒。
# 付费算力入口，主会话亲自改（CLAUDE.md「Never delegate」）。骨架取自 benchmarks/build87_s3_mail/run_colab.sh；
# 差别：本脚本不起机（VM 由用户先起好，可以是 --retain 的），只核对租约是 ready 且装的是 $MODEL；
# 核对通过即「接手」，此后任何路径都停机一次。接手之前的失败（干跑、租约不符）不停机——那台 VM 不归本脚本管。
# 密钥只经 `set -a; . .env.local` 注入子进程，不打印；主机名只在 shell 变量里，不写进任何文件。
# 注意：$CHAIN 下的 run_colab.log（deploy 的输出）与 toolsel.*.log（远端后端的连接行）会带主机名——
# 不得归档进 git；$OUT 里的产物（驱动写的 + lease_options.json）已脱敏，可以归档。
#
# 用法（仓库根目录）：
#   SMOKE_ONLY=1 benchmarks/context_economy/toolsel/run_baseline_colab.sh   # 前台冒烟：任务文件前 3 条 × 1，不停机
#   benchmarks/context_economy/toolsel/run_baseline_colab.sh                # 主会话 Bash run_in_background：整链，必停机
#   START=1 MINUTES=120 PASS_BUDGET_SEC=4200 benchmarks/context_economy/toolsel/run_baseline_colab.sh
#       # 自己起机（要用户的起机令）：没有未停租约才起 → 等 READY → 跑 → 停。租约不带 --retain，到期自停是第二道保险
#   START=1 MINUTES=240 PASS_BUDGET_SEC=4200 ARMS="base=/abs/trees/base m1=/abs/trees/m1 r1=/abs/trees/r1p" OUT=… benchmarks/…/run_baseline_colab.sh
#       # 同一租约里按顺序跑多臂（第 2 期前后对照）：每臂一棵用 benchmarks/context_economy/phase2_build_tree.sh 建的工作树副本，
#       # 驱动取自该树（模型可见文本随树走），解释器、密钥、任务文件、产物目录仍在主检出。基线臂也用零补丁的树，各臂只差补丁。
# 环境变量：MODEL（默认 RedHatAI/Qwen3.8-27B-INT4，须与租约里的一致）、REPS（默认 3）、PASSES（默认 1，1–4；各遍种子相同，多跑只验证能否复现，量不出噪声）、
#   PASS_BUDGET_SEC（每遍 / 每臂墙钟上限，默认 5400，60–7200；超时即杀并停机）、
#   ARMS（空 = 不分臂。否则是空格分隔的「标签=树的绝对路径」，标签 [a-z0-9][a-z0-9-]*、不重复，最多 6 臂；此时 PASSES 须为 1，
#     与 SMOKE_ONLY 互斥。每棵树须：路径规范（不经软链、无多余斜杠）、互不相同、不在任何 git 仓库里、有 backend/models 与快照文件、
#     harness 的 10 个代码文件和任务文件与主检出逐字节相同——任一项不符即退出 64（与其它用法错误一样，发生在加锁之前，不写 DONE：
#     上一次链留下的 DONE 原样还在，起链后先看进程退出码）。之后每臂在自己的树上干跑一遍，失败是 FAIL_PRECHECK / 12。都不碰 VM。
#     接手模式（START=0）不核对租约还剩多久：分臂时总时长成倍增加，租约要自己留够）、
#   RUN_TIMEOUT（单 run 墙钟上限秒，默认 300，30–900；第七轮起每 run 最多 max_steps + 3 次生成，原先写死的 180 相应放宽）、
#   START（=1 自己起机，默认 0 接手已有 VM；与 SMOKE_ONLY 互斥）、MINUTES（START=1 时的租约分钟数，默认 120，40–240——上限同 colab/compute_ctl.py 的 LIMITS['minutes']；
#     须 ≥ 各遍（臂）预算之和 + 5 分钟余量 + 25 分钟起机；READY 最晚在「到期 − 各遍（臂）预算之和 − 5 分钟」，否则放弃）、
#   START_TRIES / RETRY_WAIT_SEC（起机申请被服务端暂时拒绝时的重试次数与间隔，默认 5 / 120，同 build87_s3_mail/run_colab.sh）、
#   TASKS（默认 benchmarks/context_economy/toolsel/tasks/v5.jsonl）、
#   OUT（产物根目录，默认 benchmarks/data/toolsel-baseline-qwen27b-<YYYYMMDD>/，须不存在或为空；每遍写 $OUT/pass<n>/，
#     分臂时每臂写 $OUT/arm-<标签>/，另写 $OUT/arms.tsv：标签、树目录名、该树快照文件的 sha256）、
#   CHAIN（链日志目录，默认 benchmarks/context_economy/toolsel/results/baseline-chain/，不进 git）、
#   SMOKE_ONLY（=1 只冒烟：不接手、不停机，墙钟上限 300 秒，产物在 $CHAIN/smoke-out-<时刻>/）。
# 产物：$CHAIN/run_colab.log（时间线）、$CHAIN/estimate.log（干跑；分臂时另有 estimate.<标签>.log）、
#   $CHAIN/toolsel.pass<n>.log 或 toolsel.arm-<标签>.log（驱动标准输出）、
#   $CHAIN/DONE（一行：RUN_RC=0 passes=<n> / RUN_RC=<码> pass=<n> / OVER_BUDGET pass=<n>，分臂时是 RUN_RC=0 arms=<n> /
#   RUN_RC=<码> arm=<标签> / OVER_BUDGET arm=<标签>；另有 FAIL_PRECHECK /
#   FAIL_LEASE / FAIL_BUSY（已有未停租约，没碰它）/ FAIL_START（起机失败，已停机）/ FAIL_READY / INTERRUPTED / STOP_FAILED / ABORTED（接手后意外中止，已停机）；停机进行中是 STOPPING）、
#   $OUT/lease_options.json、$OUT/pass<n>/。冒烟模式的时间线与结局另写 $CHAIN/smoke.log、
#   $CHAIN/SMOKE_DONE（SMOKE_RC=<码|timeout> / FAIL_PRECHECK / FAIL_LEASE / INTERRUPTED），不碰整链的 DONE。
# 退出码：0 = 全部遍数（臂）跑完；11 = 某遍（臂）驱动非零退出（后面的不跑；RUN_RC=97 是 .env.local 读不到）；
#   12 干跑失败（未接手，不停机）；13 租约不是 ready 或模型不符（未接手，不停机），START=1 时是已有未停租约
#   （不是本脚本的，不停机）或起机命令失败（照常停机一次）；14 START=1 时没等到 READY（超时、起机后落到 stopped / failed、或重试用完；已停机）；
#   15 停机失败（VM 可能仍在计费）；16 某遍（臂）超过墙钟预算被杀（后面的不跑）；17 冒烟失败（冒烟模式，不停机）；
#   130 被信号打断；64 用法错误或另一份链在跑；2 进不了仓库根或建不了链目录；1 意外中止（接手后照样停机，DONE=ABORTED）。
# 接手之后，任何路径（驱动失败 / 崩溃 / 超预算、$SIGS 里的信号）都经 EXIT trap 停机一次，而且停机排在等子进程之前；
#   停机失败一律记 STOP_FAILED / 15，不被别的结局盖掉。SIGKILL 接不住：被强杀后须人工 ./colab/deploy.sh stop。
# 已知限制：核对租约读的是 deploy status 的第一段 JSON（本机记录）；记录过时地写着 ready 时会照样接手，
#   随后驱动连不上、非零退出、停机——结局安全，白跑几次。前台冒烟时 Bash 的 timeout 要给到 450 秒以上。
#   收尾期间 deploy stop 继承了对 $SIGS 的忽略：stop 挂住时只能 KILL。ABRT / SEGV 之类与 SIGSTOP 不在信号集里。
set -u
ROOT=${0:A:h:h:h:h}
cd "$ROOT" || exit 2
MODEL=${MODEL:-RedHatAI/Qwen3.8-27B-INT4}
REPS=${REPS:-3}
PASSES=${PASSES:-1}
PASS_BUDGET_SEC=${PASS_BUDGET_SEC:-5400}
SMOKE_ONLY=${SMOKE_ONLY:-0}
START=${START:-0}
MINUTES=${MINUTES:-120}
START_TRIES=${START_TRIES:-5}
RETRY_WAIT_SEC=${RETRY_WAIT_SEC:-120}
TASKS=${TASKS:-benchmarks/context_economy/toolsel/tasks/v5.jsonl}
ARMS=${ARMS:-}
RUN_TIMEOUT=${RUN_TIMEOUT:-300}
OUT=${OUT:-benchmarks/data/toolsel-baseline-qwen27b-$(date +%Y%m%d)}
CHAIN=${CHAIN:-benchmarks/context_economy/toolsel/results/baseline-chain}
PY=backend/.venv/bin/python
TOOLSEL=benchmarks/context_economy/toolsel/run_toolsel.py
[[ "$REPS" == <1-> ]] || { echo "REPS 须为正整数（现 $REPS）" >&2; exit 64; }
[[ "$PASSES" == <1-4> ]] || { echo "PASSES 须为 1–4 的整数（现 $PASSES）" >&2; exit 64; }
[[ "$PASS_BUDGET_SEC" == <60-7200> ]] || { echo "PASS_BUDGET_SEC 须为 60–7200 的整数（现 $PASS_BUDGET_SEC）" >&2; exit 64; }
[[ "$RUN_TIMEOUT" == <30-900> ]] || { echo "RUN_TIMEOUT 须为 30–900 的整数（现 $RUN_TIMEOUT）" >&2; exit 64; }
[[ "$SMOKE_ONLY" == (0|1) ]] || { echo "SMOKE_ONLY 须为 0 或 1（现 $SMOKE_ONLY）" >&2; exit 64; }
[[ "$START" == (0|1) ]] || { echo "START 须为 0 或 1（现 $START）" >&2; exit 64; }
[ $START -eq 1 ] && [ $SMOKE_ONLY -eq 1 ] && { echo "START 与 SMOKE_ONLY 不能同时为 1" >&2; exit 64; }
if [ $START -eq 1 ]; then   # 起机模式才看这三项：接手模式下环境里残留的取值不该让脚本退出
  [[ "$MINUTES" == <40-240> ]] || { echo "MINUTES 须为 40–240 的整数（现 $MINUTES）" >&2; exit 64; }
  [[ "$START_TRIES" == <1-10> ]] || { echo "START_TRIES 须为 1–10 的整数（现 $START_TRIES）" >&2; exit 64; }
  [[ "$RETRY_WAIT_SEC" == <30-900> ]] || { echo "RETRY_WAIT_SEC 须为 30–900 的整数（现 $RETRY_WAIT_SEC）" >&2; exit 64; }
fi
[ -f "$TASKS" ] || { echo "任务文件不存在：$TASKS" >&2; exit 64; }
[ -f "$TOOLSEL" ] && [ -x "$PY" ] && [ -x colab/deploy.sh ] || { echo "驱动、解释器或 deploy.sh 不在位" >&2; exit 64; }
# 分臂：每臂一棵工作树副本。下面的清单是 run_toolsel.py CODE_FILES 的抄本——只为在花钱之前拦住陈旧或被改过的树；
# 抄本漏了也不会放过去：compare.py 遇到代码文件或任务文件不同照样拒绝比较。
HARNESS_FILES=(benchmarks/context_economy/toolsel/run_toolsel.py benchmarks/context_economy/toolsel/scoring.py
  benchmarks/context_economy/toolsel/pathcheck.py benchmarks/context_knee/prefix.py benchmarks/context_knee/orch_stubs.py
  benchmarks/context_knee/orch_tools.py benchmarks/context_knee/run_knee.py benchmarks/context_economy/ledger.py
  backend/scripts/tool_token_audit.py backend/tests/fake_engine.py)
arm_labels=(); arm_trees=()
if [ -n "$ARMS" ]; then
  [ $SMOKE_ONLY -eq 1 ] && { echo "ARMS 与 SMOKE_ONLY 不能同时用" >&2; exit 64; }
  [ "$PASSES" -eq 1 ] || { echo "分臂时 PASSES 须为 1（现 $PASSES）" >&2; exit 64; }
  [[ "$TASKS" != /* ]] || { echo "分臂时 TASKS 须是相对仓库根的路径（要与各树里的同名文件比对）" >&2; exit 64; }
  command -v git > /dev/null || { echo "分臂时要用 git 核对树不在仓库里，PATH 里没有 git" >&2; exit 64; }
  for tok in ${=ARMS}; do
    [[ "$tok" =~ '^[a-z0-9][a-z0-9-]*=/.+$' ]] || { echo "ARMS 的每一项须是「标签=绝对路径」，标签 [a-z0-9][a-z0-9-]*（现 $tok）" >&2; exit 64; }
    a_label=${tok%%=*}; a_tree=${tok#*=}
    (( ${arm_labels[(Ie)$a_label]} )) && { echo "ARMS 标签重复：$a_label" >&2; exit 64; }
    # 规范路径才收：经软链、带尾部或重复斜杠的写法一律拒（${x:A} 解析软链并规整），同一棵树也不许挂两个标签
    [ -d "$a_tree" ] && [ "${a_tree:A}" = "$a_tree" ] || { echo "臂 $a_label：树须是真目录且路径规范（不经软链、无多余斜杠）：$a_tree" >&2; exit 64; }
    (( ${arm_trees[(Ie)$a_tree]} )) && { echo "ARMS 里同一棵树出现两次：$a_tree" >&2; exit 64; }
    env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE git -C "$a_tree" rev-parse --is-inside-work-tree > /dev/null 2>&1 \
      && { echo "臂 $a_label：树在某个 git 仓库里（产物会记下那个仓库的 HEAD）：$a_tree" >&2; exit 64; }
    [ -d "$a_tree/backend/models/." ] || { echo "臂 $a_label：$a_tree/backend/models 不在（分词器取不到）" >&2; exit 64; }
    [ -f "$a_tree/backend/tests/data/model_visible_text.snap" ] || { echo "臂 $a_label：树里没有快照文件 backend/tests/data/model_visible_text.snap" >&2; exit 64; }
    for f in $HARNESS_FILES "$TASKS"; do
      cmp -s "$f" "$a_tree/$f" || { echo "臂 $a_label：$f 与主检出不同或不存在（树陈旧？重建）" >&2; exit 64; }
    done
    arm_labels+=("$a_label"); arm_trees+=("$a_tree")
  done
  [[ ${#arm_labels} == <1-6> ]] || { echo "ARMS 须有 1–6 臂（现 ${#arm_labels}）" >&2; exit 64; }
fi
n_runs=$PASSES; [ ${#arm_labels} -gt 0 ] && n_runs=${#arm_labels}   # 要跑几遍驱动：预算与 READY 截止都按它算
if [ $START -eq 1 ] && [ $(( MINUTES * 60 )) -lt $(( n_runs * PASS_BUDGET_SEC + 300 + 1500 )) ]; then
  echo "租约太短：MINUTES×60 须 ≥ 遍数（臂数）×PASS_BUDGET_SEC + 300 + 1500（现 $MINUTES 分钟、$n_runs 遍 × ${PASS_BUDGET_SEC}s）" >&2; exit 64
fi
# 产物目录须不存在或为空；先查，免得接手了才发现
if [ $SMOKE_ONLY -eq 0 ] && [ -e "$OUT" ]; then
  [ -d "$OUT" ] && [ -r "$OUT" ] && [ -z "$(ls -A "$OUT")" ] || { echo "产物目录非空或不可读：$OUT（换 OUT 或先挪走）" >&2; exit 64; }
fi
mkdir -p "$CHAIN" || exit 2
# 同一时刻只许一份链：第二份不得碰第一份的日志与 DONE
LOCK=$CHAIN/lock
mkdir "$LOCK" 2>/dev/null || { echo "另一份链在跑（$LOCK 存在；确认没有进程后手工 rmdir）" >&2; exit 64; }
LOG=$CHAIN/run_colab.log; DONEF=$CHAIN/DONE
[ $SMOKE_ONLY -eq 1 ] && { LOG=$CHAIN/smoke.log; DONEF=$CHAIN/SMOKE_DONE; }   # 冒烟不碰整链的时间线与 DONE
: > "$LOG"; rm -f "$DONEF"
log(){ print -r -- "$(date '+%F %T') $*" >> "$LOG"; }
finish(){ print -r -- "$1" > "$DONEF"; }

owned=0; stopped=0; stop_rc=0; final_rc=""; final_word=""; child=""; interrupted=0; host=""
# 会终止 shell 的信号都要接住：没接住的（实测 USR1 / PIPE / ALRM）直接带走脚本、不跑 EXIT trap，也就不停机
# PIPE 不接：管道左端的子 shell（print … | grep -m1）收到 SIGPIPE 是常态，接了会在子 shell 里跑收尾并挂死（一审实测）
SIGS=(INT TERM HUP QUIT USR1 USR2 ALRM XCPU XFSZ VTALRM PROF)
stop_colab(){
  [ $stopped -eq 1 ] && return $stop_rc   # 已停过：把那一次的结果原样报回，失败不被吞
  stopped=1
  log "STOP colab"
  finish STOPPING   # stop 没有超时：万一挂住，DONE 停在 STOPPING，监视循环按停滞报警
  ./colab/deploy.sh stop >> "$LOG" 2>&1; stop_rc=$?
  log "stop rc=$stop_rc"
  return $stop_rc
}
kill_child(){
  local i
  [ -n "$child" ] || return 0
  kill -TERM "$child" 2>/dev/null
  for i in {1..20}; do kill -0 "$child" 2>/dev/null || break; sleep 1; done   # 给驱动收尾（写 meta）的时间
  kill -0 "$child" 2>/dev/null && kill -KILL "$child" 2>/dev/null   # 实测 SIGTERM 不一定杀得掉
  child=""
}
on_exit(){
  local stop_failed=0
  trap '' $SIGS   # 收尾期间不再响应信号：否则第二个信号会在停机之前把脚本带走
  if [ $owned -eq 1 ]; then
    # 停机排在最前：只给驱动发 TERM、不等它。租约可能带 --retain（到期不自停），
    # 先等子进程的那 20 秒里脚本若被强杀，VM 就没人停了。
    [ -n "$child" ] && kill -TERM "$child" 2>/dev/null
    stop_colab || stop_failed=1
  fi
  kill_child
  if [ $owned -ne 1 ]; then
    # 未接手：不停机；结局字已由各退出点写好，这里只补「被信号打断」
    [ $interrupted -eq 1 ] && finish INTERRUPTED
    rmdir "$LOCK" 2>/dev/null
    return 0
  fi
  # 锁最后才放：停机期间第二份链拿不到锁，清不掉这份的时间线与 DONE
  if [ $stop_failed -eq 1 ]; then
    log "STOP FAILED: VM 可能仍在计费，需人工 ./colab/deploy.sh status / stop"
    finish STOP_FAILED; rmdir "$LOCK" 2>/dev/null
    exit 15
  fi
  if [ $interrupted -eq 1 ]; then finish INTERRUPTED; rmdir "$LOCK" 2>/dev/null; exit 130; fi
  if [ -n "$final_word" ]; then finish "$final_word"; else finish ABORTED; fi   # ABORTED：接手后意外中止（已停机）
  rmdir "$LOCK" 2>/dev/null
  [ -n "$final_rc" ] && exit $final_rc
}
trap on_exit EXIT
trap '(( ZSH_SUBSHELL )) && exit 143; interrupted=1; log "interrupted (signal)"; exit 130' $SIGS   # 子 shell 只退出，收尾归主 shell
# 可被信号打断的等待写成「sleep N & wait $!」，而且必须写在顶层：前台 sleep 期间陷阱要等它结束才跑；
# 包进函数则陷阱里的 exit 会被拖到后台 sleep 结束（zsh 5.9 实测：顶层立刻收尾，函数里晚了整段 sleep）。

# 跑一次驱动，带墙钟预算。$1 任务文件 $2 重复次数 $3 产物目录 $4 标准输出文件 $5 预算秒 $6 驱动路径（缺省主检出的）。
# 返回：0 跑完且退出码 0；1 驱动非零退出（码在 run_rc）；2 超预算被杀。
run_rc=0
run_driver(){
  local t0 over=0
  # 先把已核对的值存进不会与 .env.local 撞名的变量，再 source；文件读不到就退出（97），不在没有密钥的情况下白跑
  ( _bl_py=$PY _bl_drv=${6:-$TOOLSEL} _bl_model=$MODEL _bl_host=$host _bl_rt=$RUN_TIMEOUT
    set +u; set -a; . ./.env.local || exit 97; set +a
    INFER_REMOTE_HOST="$_bl_host" PYTHONUNBUFFERED=1 exec "$_bl_py" "$_bl_drv" \
      --backend remote --model "$_bl_model" --tasks "$1" --reps "$2" --run-timeout "$_bl_rt" --out "$3" ) \
    > "$4" 2>&1 &
  child=$!
  t0=$(date +%s)
  while kill -0 "$child" 2>/dev/null; do
    if [ $(( $(date +%s) - t0 )) -gt $5 ]; then over=1; break; fi
    sleep 5
  done
  if [ $over -eq 1 ]; then kill -TERM "$child" 2>/dev/null; [ $owned -eq 1 ] || kill_child; return 2; fi   # 已接手：不在这里等，on_exit 先停机再收子进程
  wait "$child"; run_rc=$?; child=""
  [ $run_rc -eq 0 ] && return 0
  return 1
}

# 干跑（不连网）：任务文件、工具名、模型解析、分词器有问题就在这里停，不碰 VM
if ! "$PY" "$TOOLSEL" --estimate --model "$MODEL" --tasks "$TASKS" --reps "$REPS" > "$CHAIN/estimate.log" 2>&1; then
  log "precheck (--estimate) FAILED; VM untouched"
  finish FAIL_PRECHECK; exit 12
fi
# 分臂：每棵树用自己的驱动再干跑一遍（树里缺文件、补丁把声明改坏，都在这里停）
i=0
for a_label in $arm_labels; do
  i=$((i + 1))
  if ! "$PY" "${arm_trees[$i]}/$TOOLSEL" --estimate --model "$MODEL" --tasks "${arm_trees[$i]}/$TASKS" --reps "$REPS" > "$CHAIN/estimate.$a_label.log" 2>&1; then
    log "precheck (--estimate) FAILED for arm $a_label; VM untouched"
    finish FAIL_PRECHECK; exit 12
  fi
done
log "precheck ok (arms: ${arm_labels:-none})"

# 核对租约：必须是 ready（state 与 progress.phase 都是）、装的是 $MODEL、有主机名。不符就退出、不停机。
# （status 的 stdout 里 colab CLI usage 行先于租约 JSON：按第一个行首 { 取租约 JSON）
# 输出四行：state / phase / model / host；第二个参数给了路径时，把不含主机信息的租约选项写进去。
read_lease(){
  ./colab/deploy.sh status 2>>"$LOG" | python3 -c '
import sys, json, re
s = sys.stdin.read(); m = re.search(r"^\{", s, re.M)
d, _ = json.JSONDecoder().raw_decode(s[m.start():])
if len(sys.argv) > 1 and sys.argv[1]:
    keep = {k: d.get(k) for k in ("model", "gpu", "vm", "retain", "started", "options")}
    json.dump(keep, open(sys.argv[1], "w"), ensure_ascii=False, indent=2, sort_keys=True)
print(d.get("state") or "none")
print((d.get("progress") or {}).get("phase") or "none")
print(d.get("model") or "none")
print(d.get("host") or "")' "${1:-}" 2>>"$LOG"
}
lease=$(read_lease) || lease=error
lines=("${(@f)lease}")
l_state=${lines[1]:-error}; l_phase=${lines[2]:-none}; l_model=${lines[3]:-none}; host=${lines[4]:-}
if [ $START -eq 0 ]; then
  if [ "$l_state" != ready ] || [ "$l_phase" != ready ] || [ "$l_model" != "$MODEL" ] || [ -z "$host" ]; then
    log "lease not usable: state=$l_state phase=$l_phase model=$l_model host=$([ -n "$host" ] && echo set || echo empty); VM untouched"
    finish FAIL_LEASE; exit 13
  fi
  log "lease ok: state=ready model=$l_model"
else
  # 自己起机（骨架与判据同 build87_s3_mail/run_colab.sh）。已有未停租约（state 非 none / stopped）就拒绝、也绝不停机——
  # 那台 VM 不是本脚本的；status 跑不起来（error）同样拒绝。
  case $l_state in
    none|stopped) ;;
    *) log "refuse to start: existing lease state=$l_state (not ours; no stop)"; finish FAIL_BUSY; exit 13;;
  esac
  # 起机命令发出前就接手：deploy start 预约租约并派出 worker 后即返回，这段时间里收到信号也要停机。
  # 申请被服务端暂时拒绝（租约 stopped ∧ allocation_failed=cli-error ∧ allocation_transient=true：没有 VM、没有计费）时，
  # 隔 RETRY_WAIT_SEC 再申请，最多 START_TRIES 次；其余失败不重试。两次尝试之间不 stop；退出时照常 stop 一次。
  owned=1
  host=""; attempt=0
  while :; do
    attempt=$((attempt + 1))
    log "START deploy $MODEL lease ${MINUTES}min (attempt $attempt/$START_TRIES)"
    t_start=$(date +%s)   # 租约从起机命令起算：截止时间在命令发出前取，start / status 自身的耗时不吃余量
    ./colab/deploy.sh start --no-retry --model "$MODEL" --minutes "$MINUTES" >> "$LOG" 2>&1; start_rc=$?
    if [ $start_rc -ne 0 ]; then
      # 防御性停机：上面已核对过本机记录没有未停租约；记录若过时（服务端其实还有本工具的 VM），这次 stop 会停掉它
      log "deploy start FAILED rc=$start_rc; defensive stop"
      final_word=FAIL_START; final_rc=13; exit 13
    fi
    transient=0
    deadline=$(( t_start + MINUTES * 60 - n_runs * PASS_BUDGET_SEC - 300 ))
    while [ $(date +%s) -lt $deadline ]; do
      st=$(./colab/deploy.sh status 2>/dev/null)
      phase=$(print -r -- "$st" | grep -m1 -E '^\s*"phase":' | sed -E 's/.*: *"([^"]*)".*/\1/')
      state=$(print -r -- "$st" | grep -m1 -E '^\s*"state":' | sed -E 's/.*: *"([^"]*)".*/\1/')
      if [ "$phase" = "ready" ]; then
        host=$(print -r -- "$st" | grep -m1 -E '^\s*"host":' | sed -E 's/.*: *"([^"]*)".*/\1/')
        [ -n "$host" ] && break
      fi
      case "$state" in
        stopped|stopping|failed|release-unconfirmed)
          log "deploy state=$state before READY"
          if [ "$state" = stopped ] \
             && print -r -- "$st" | grep -qE '^\s*"allocation_failed": *"cli-error"' \
             && print -r -- "$st" | grep -qE '^\s*"allocation_transient": *true' \
             && ! print -r -- "$st" | grep -qE '^\s*"stop_requested": *[0-9]'; then   # 有人显式 stop 过：不重试
            transient=1
          fi
          break;;
      esac
      sleep 30 & wait $! 2>/dev/null
    done
    [ -n "$host" ] && break
    if [ $transient -eq 1 ] && [ $attempt -lt $START_TRIES ]; then
      log "allocation refused transiently (no VM, nothing billed); retry in ${RETRY_WAIT_SEC}s"
      sleep $RETRY_WAIT_SEC & wait $! 2>/dev/null
      # 等待期间有人显式 stop（deploy.sh stop 会记 stop_requested）：尊重它，不再申请（同 compute_ctl.wait_for_retry）
      if ./colab/deploy.sh status 2>/dev/null | grep -qE '^\s*"stop_requested": *[0-9]'; then
        log "no READY host (attempt $attempt, transient=0, stop requested during retry wait)"
        final_word=FAIL_READY; final_rc=14; exit 14
      fi
      continue
    fi
    log "no READY host (attempt $attempt, transient=$transient)"
    final_word=FAIL_READY; final_rc=14; exit 14
  done
  log "READY"   # 主机名不进时间线
fi

if [ $SMOKE_ONLY -eq 1 ]; then
  smoke_tasks=$CHAIN/smoke.tasks.jsonl
  head -n 3 "$TASKS" > "$smoke_tasks"
  smoke_out=$CHAIN/smoke-out-$(date +%H%M%S)
  log "smoke: first 3 tasks × 1 -> $smoke_out (no stop)"
  [ $RUN_TIMEOUT -gt 90 ] && RUN_TIMEOUT=90   # 冒烟整段只有 300 秒：单 run 上限压到 90，卡住的 run 才来得及由驱动自己报超时
  run_driver "$smoke_tasks" 1 "$smoke_out" "$CHAIN/toolsel.smoke.log" 300; r=$?
  case $r in
    0) log "smoke ok"; finish "SMOKE_RC=0"; exit 0;;
    1) log "smoke FAILED rc=$run_rc"; finish "SMOKE_RC=$run_rc"; exit 17;;
    *) log "smoke over 300s; killed"; finish "SMOKE_RC=timeout"; exit 17;;
  esac
fi

# 接手：从这里起任何退出都停机
owned=1
mkdir -p "$OUT" && read_lease "$OUT/lease_options.json" > /dev/null || log "lease_options.json not written"
if [ ${#arm_labels} -gt 0 ]; then
  n=0
  for a_label in $arm_labels; do
    n=$((n + 1)); a_tree=${arm_trees[$n]}
    print -r -- "$a_label"$'\t'"${a_tree:t}"$'\t'"$(shasum -a 256 "$a_tree/backend/tests/data/model_visible_text.snap" 2>/dev/null | cut -d' ' -f1)" >> "$OUT/arms.tsv"
    log "arm $n/${#arm_labels} [$a_label]: toolsel ($TASKS × $REPS, budget ${PASS_BUDGET_SEC}s) -> $OUT/arm-$a_label"   # 主机名不进时间线
    # 任务文件也取树里的那份（已核对与主检出逐字节相同）：驱动以树为仓库根，这样 meta 里的任务文件标签与脱敏口径和不分臂时一致
    run_driver "$a_tree/$TASKS" "$REPS" "$OUT/arm-$a_label" "$CHAIN/toolsel.arm-$a_label.log" "$PASS_BUDGET_SEC" "$a_tree/$TOOLSEL"; r=$?
    case $r in
      0) log "arm $a_label rc=0";;
      1) log "arm $a_label rc=$run_rc; skipping the rest"
         final_word="RUN_RC=$run_rc arm=$a_label"; final_rc=11; exit 11;;
      *) log "arm $a_label over budget ${PASS_BUDGET_SEC}s; killed"
         final_word="OVER_BUDGET arm=$a_label"; final_rc=16; exit 16;;
    esac
  done
  final_word="RUN_RC=0 arms=${#arm_labels}"; final_rc=0
  exit 0
fi
n=0
while [ $n -lt $PASSES ]; do
  n=$((n + 1))
  log "pass $n/$PASSES: toolsel ($TASKS × $REPS, budget ${PASS_BUDGET_SEC}s) -> $OUT/pass$n"   # 主机名不进时间线
  run_driver "$TASKS" "$REPS" "$OUT/pass$n" "$CHAIN/toolsel.pass$n.log" "$PASS_BUDGET_SEC"; r=$?
  case $r in
    0) log "pass $n rc=0";;
    1) log "pass $n rc=$run_rc; skipping the rest"
       final_word="RUN_RC=$run_rc pass=$n"; final_rc=11; exit 11;;
    *) log "pass $n over budget ${PASS_BUDGET_SEC}s; killed"
       final_word="OVER_BUDGET pass=$n"; final_rc=16; exit 16;;
  esac
done
final_word="RUN_RC=0 passes=$PASSES"; final_rc=0
exit 0
