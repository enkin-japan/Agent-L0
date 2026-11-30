#!/bin/zsh
# build 87 S3 验证一体化：起 Colab（Qwen3.8 27B）→ 等 READY → 用工具选择评测驱动跑发信任务 → 无论结果都 stop。
# 付费算力铁则（CLAUDE.md「Long tasks」）：消费动作与租约链在同一个后台脚本里，全程不依赖主会话被唤醒；
# 密钥只经 `set -a; . .env.local` 注入子进程，不打印。付费算力入口，主会话亲自改（CLAUDE.md「Never delegate」）。
# 骨架取自 benchmarks/w3_vision_smoke/run_colab.sh；差别：本脚本自己不把算力端主机名写进任何文件，
# 评测进程带墙钟预算、超时即杀，起机前先做一次不连网的干跑，链日志落在 gitignore 的目录里。
# 注意：$CHAIN 下的 run_colab.log（deploy 的输出）与 toolsel.log（远端后端的连接行）会带主机名——
# 这两个文件不得归档进 git；$OUT 里驱动写的产物已脱敏，可以归档。
#
# 用法（仓库根目录，主会话 Bash run_in_background）：
#   benchmarks/build87_s3_mail/run_colab.sh
# 环境变量：MODEL（默认 RedHatAI/Qwen3.8-27B-INT4）、MINUTES（租约，默认 75，最少 40：READY 最晚在到期前
#   25 分钟，否则放弃）、REPS（默认 3）、RUN_BUDGET_SEC（评测进程墙钟上限，默认 1200，60–1320：
#   READY 后租约至少还剩 25 分钟，留 3 分钟给停机）、TASKS（默认 benchmarks/build87_s3_mail/tasks.jsonl）、
#   OUT（评测产物目录，默认 benchmarks/data/build87-s3-mail-<YYYYMMDD>/，须不存在或为空）、
#   CHAIN（链日志目录，默认 benchmarks/context_economy/toolsel/results/build87-s3-mail-chain/，不进 git）。
# 产物：$CHAIN/run_colab.log（时间线）、$CHAIN/estimate.log（干跑）、$CHAIN/toolsel.log（驱动标准输出）、
#   $CHAIN/DONE（一行：RUN_RC=<驱动退出码> / FAIL_PRECHECK / FAIL_START / FAIL_READY / OVER_BUDGET /
#   INTERRUPTED / STOP_FAILED）、$OUT/（驱动产物）。
# 退出码：0 = 驱动跑完；11 = 驱动非零退出（具体码见 DONE 的 RUN_RC）；12 干跑失败（未起机）；
#   13 起机失败；14 超时未 READY；15 停机失败（VM 可能仍在计费，最长到租约到期）；
#   16 评测超过墙钟预算被杀；130 被信号打断；64 用法错误或另一份链在跑。
# 起机命令发出后，任何路径（起机失败、驱动失败 / 崩溃 / 超预算、INT/TERM/HUP）都经 EXIT trap 停机一次；
#   停机失败一律记 STOP_FAILED / 15，不被别的结局盖掉。
set -u
ROOT=${0:A:h:h:h}
cd "$ROOT" || exit 2
MODEL=${MODEL:-RedHatAI/Qwen3.8-27B-INT4}
MINUTES=${MINUTES:-75}
REPS=${REPS:-3}
RUN_BUDGET_SEC=${RUN_BUDGET_SEC:-1200}
START_TRIES=${START_TRIES:-5}
RETRY_WAIT_SEC=${RETRY_WAIT_SEC:-120}
TASKS=${TASKS:-benchmarks/build87_s3_mail/tasks.jsonl}
OUT=${OUT:-benchmarks/data/build87-s3-mail-$(date +%Y%m%d)}
CHAIN=${CHAIN:-benchmarks/context_economy/toolsel/results/build87-s3-mail-chain}
PY=backend/.venv/bin/python
TOOLSEL=benchmarks/context_economy/toolsel/run_toolsel.py
[[ "$MINUTES" == <40-240> ]] || { echo "MINUTES 须为 40–240 的整数（现 $MINUTES）" >&2; exit 64; }
[[ "$REPS" == <1-> ]] || { echo "REPS 须为正整数（现 $REPS）" >&2; exit 64; }
[[ "$RUN_BUDGET_SEC" == <60-1320> ]] || { echo "RUN_BUDGET_SEC 须为 60–1320 的整数（现 $RUN_BUDGET_SEC）" >&2; exit 64; }
[[ "$START_TRIES" == <1-10> ]] || { echo "START_TRIES 须为 1–10 的整数（现 $START_TRIES）" >&2; exit 64; }
[[ "$RETRY_WAIT_SEC" == <30-900> ]] || { echo "RETRY_WAIT_SEC 须为 30–900 的整数（现 $RETRY_WAIT_SEC）" >&2; exit 64; }
[ -f "$TASKS" ] || { echo "任务文件不存在：$TASKS" >&2; exit 64; }
# 产物目录须不存在或为空（比驱动自己的检查严：驱动只拒绝已有 runs.jsonl）；先查，免得起了机才发现
if [ -e "$OUT" ]; then
  [ -d "$OUT" ] && [ -r "$OUT" ] && [ -z "$(ls -A "$OUT")" ] || { echo "产物目录非空或不可读：$OUT（换 OUT 或先挪走）" >&2; exit 64; }
fi
mkdir -p "$CHAIN" || exit 2
# 同一时刻只许一份链：第二份不得碰第一份的日志与 DONE
LOCK=$CHAIN/lock
mkdir "$LOCK" 2>/dev/null || { echo "另一份链在跑（$LOCK 存在；确认没有进程后手工 rmdir）" >&2; exit 64; }
LOG=$CHAIN/run_colab.log
: > "$LOG"; rm -f "$CHAIN/DONE"
log(){ print -r -- "$(date '+%F %T') $*" >> "$LOG"; }
finish(){ print -r -- "$1" > "$CHAIN/DONE"; }

started=0; stopped=0; stop_rc=0; final_rc=""; final_word=""; child=""; interrupted=0
stop_colab(){
  [ $stopped -eq 1 ] && return $stop_rc   # 已停过：把那一次的结果原样报回，失败不被吞
  stopped=1
  log "STOP colab"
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
  trap '' INT TERM HUP   # 收尾期间不再响应信号：否则第二个信号会在停机之前把脚本带走
  kill_child
  rmdir "$LOCK" 2>/dev/null
  [ $started -eq 1 ] || return 0
  if ! stop_colab; then
    log "STOP FAILED: VM 可能仍在计费（最长到租约到期），需人工 ./colab/deploy.sh status / stop"
    finish STOP_FAILED
    exit 15
  fi
  if [ $interrupted -eq 1 ]; then finish INTERRUPTED; exit 130; fi
  [ -n "$final_word" ] && finish "$final_word"
  [ -n "$final_rc" ] && exit $final_rc
}
trap on_exit EXIT
trap 'interrupted=1; log "interrupted (signal)"; exit 130' INT TERM HUP

# 干跑（不连网、不起机）：任务文件、工具名、模型解析、分词器有问题就在这里停，不花钱
if ! "$PY" "$TOOLSEL" --estimate --model "$MODEL" --tasks "$TASKS" --reps "$REPS" > "$CHAIN/estimate.log" 2>&1; then
  log "precheck (--estimate) FAILED; not starting"
  finish FAIL_PRECHECK; exit 12
fi
log "precheck ok"

# 起机前先看租约：已有未停租约（state 非 stopped）就拒绝起机、也绝不停机——否则起机失败后的
# 防御性 stop 会停掉已有的那台 VM；status 本身跑不起来同样只记 FAIL_START。
# （status 的 stdout 里 colab CLI usage 行先于租约 JSON：按第一个行首 { 取租约 JSON）
lease_state=$(./colab/deploy.sh status 2>>"$LOG" | python3 -c '
import sys, json, re
s = sys.stdin.read(); m = re.search(r"^\{", s, re.M)
d, _ = json.JSONDecoder().raw_decode(s[m.start():])
print(d.get("state") or "none")' 2>>"$LOG") || lease_state=error
case $lease_state in
  none|stopped) ;;
  *) log "refuse to start: existing lease state=$lease_state (not ours; no stop)"; finish FAIL_START; exit 13;;
esac
# 起机命令发出前就置 started=1：deploy start 预约租约并派出 worker 后即返回，这段时间里收到信号也要停机。
# 申请被服务端暂时拒绝（5xx）且回收路径已核对无残留时（租约 stopped ∧ allocation_failed=cli-error ∧
# allocation_transient=true，与 compute_ctl.retryable_failure 同判据：没有 VM、没有计费），隔
# RETRY_WAIT_SEC 再申请，最多 START_TRIES 次；其余失败（VM 分配后又被回收、超时未 READY 等）不重试。
# 两次尝试之间不 stop（租约已 stopped）；退出时照常 stop 一次。
started=1
host=""; attempt=0
while :; do
  attempt=$((attempt + 1))
  log "START deploy $MODEL lease ${MINUTES}min (attempt $attempt/$START_TRIES)"
  ./colab/deploy.sh start --no-retry --model "$MODEL" --minutes "$MINUTES" >> "$LOG" 2>&1; start_rc=$?
  if [ $start_rc -ne 0 ]; then
    log "deploy start FAILED rc=$start_rc; defensive stop"
    final_word=FAIL_START; final_rc=13; exit 13
  fi
  transient=0
  deadline=$(( $(date +%s) + (MINUTES - 25) * 60 ))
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
    sleep 30
  done
  [ -n "$host" ] && break
  if [ $transient -eq 1 ] && [ $attempt -lt $START_TRIES ]; then
    log "allocation refused transiently (no VM, nothing billed); retry in ${RETRY_WAIT_SEC}s"
    sleep $RETRY_WAIT_SEC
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
log "READY; running toolsel ($TASKS × $REPS, budget ${RUN_BUDGET_SEC}s)"   # 主机名不进时间线
( set -a; . ./.env.local; set +a
  INFER_REMOTE_HOST="$host" PYTHONUNBUFFERED=1 exec "$PY" "$TOOLSEL" \
    --backend remote --model "$MODEL" --tasks "$TASKS" --reps "$REPS" --run-timeout 180 --out "$OUT" ) \
  > "$CHAIN/toolsel.log" 2>&1 &
child=$!
t0=$(date +%s); over=0
while kill -0 "$child" 2>/dev/null; do
  if [ $(( $(date +%s) - t0 )) -gt $RUN_BUDGET_SEC ]; then
    log "toolsel over budget ${RUN_BUDGET_SEC}s; killing"
    over=1; break
  fi
  sleep 5
done
if [ $over -eq 1 ]; then
  kill_child
  final_word=OVER_BUDGET; final_rc=16; exit 16
fi
wait "$child"; rc=$?; child=""
log "toolsel rc=$rc"
final_word="RUN_RC=$rc"
[ $rc -eq 0 ] && final_rc=0 || final_rc=11
exit $final_rc
