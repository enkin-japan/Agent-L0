#!/bin/bash
# 第二批对照（计划 §7.24 + §7.26）的起机外层。主会话亲手写；付费算力入口，只在用户的起机令之下运行。
# 顺序：Gemma 四臂一轮（4 次申请）→ Qwen 三臂循环到申请窗口结束 → Gemma 第一轮没分到的话再循环到窗口结束。
# 停止规则：某一轮的返回码不是 0、也不是「14 且链日志最后一条 no READY host 带 transient=1」（申请被暂时拒绝、没有 VM）
#   就整个停下，不再起机——含 15（停机失败）、14 且 transient=0（分到了但没就绪，或有人显式 stop）。
# 起停 VM 的全部动作都在链脚本 run_baseline_colab.sh 里（每轮退出前必停机一次）；本脚本只决定要不要再调它。
# 用法：phase2-b2.launch.sh <四棵树的根目录，绝对路径>
# 测试用环境变量：CHAIN_SCRIPT（替身链脚本）、N_PREFIX（标记与链目录前缀）、END_EPOCH（窗口结束时刻）。
set -u
cd /Volumes/enkin/project/Agent || exit 2
TR=${1:?trees root}
R=benchmarks/context_economy/toolsel/results
S=${CHAIN_SCRIPT:-benchmarks/context_economy/toolsel/run_baseline_colab.sh}
N=${N_PREFIX:-$R/phase2-b2}
END=${END_EPOCH:-$(date -j -f '%Y-%m-%d %H:%M:%S' '2026-12-01 08:00:00' +%s)}
[ -e "$N.ALL_DONE" ] && { echo "stale $N.ALL_DONE" >&2; exit 64; }
echo $$ > "$N.pid"
WL=$N.wrapper.log
log(){ echo "$(date '+%m-%d %H:%M:%S') $*" >> "$WL"; }

cpid=""; stopping=0
on_sig(){ stopping=1; log "signal: forwarding TERM to chain ${cpid:-none}"; [ -n "$cpid" ] && kill -TERM "$cpid" 2>/dev/null; }
trap on_sig INT TERM HUP

g_rc=-; q_rc=-; rc=none; transient=0
finish(){
  log "ALL_DONE gemma=$g_rc qwen=$q_rc $*"
  echo "ALL_DONE gemma=$g_rc qwen=$q_rc $*" > "$N.ALL_DONE"
  exit 0
}

# one_round <gemma|qwen> <申请次数>：调一次链脚本，等它退出（含它自己的停机）；设 rc 与 transient
one_round(){
  local label=$1 tries=$2 chain=$N-$1
  case $label in
    gemma) env START=1 START_TRIES="$tries" RETRY_WAIT_SEC=900 MODEL=google/gemma-4-31B-it-qat-w4a16-ct MINUTES=240 PASS_BUDGET_SEC=3000 \
             ARMS="base=$TR/base p0=$TR/p0 r2=$TR/r2 s1=$TR/s1" \
             OUT=benchmarks/data/toolsel-phase2-b2-gemma31b-20261130 CHAIN="$chain" "$S" & ;;
    qwen)  env START=1 START_TRIES="$tries" RETRY_WAIT_SEC=900 MODEL=RedHatAI/Qwen3.8-27B-INT4 MINUTES=240 PASS_BUDGET_SEC=4200 \
             ARMS="base=$TR/base r2=$TR/r2 s1=$TR/s1" \
             OUT=benchmarks/data/toolsel-phase2-b2-qwen27b-20261130 CHAIN="$chain" "$S" & ;;
    *) log "bad label $label"; rc=64; transient=0; return;;
  esac
  cpid=$!
  while :; do wait "$cpid"; rc=$?; kill -0 "$cpid" 2>/dev/null || break; done   # 信号打断 wait 时接着等：链脚本要先停机
  cpid=""
  transient=0
  if [ "$rc" = 14 ] && grep -a 'no READY host' "$chain/run_colab.log" 2>/dev/null | tail -1 | grep -q 'transient=1'; then transient=1; fi
  log "$label round: tries=$tries rc=$rc transient=$transient done=$(cat "$chain/DONE" 2>/dev/null)"
  # 链脚本每轮清空自己的时间线：把这一轮的要点留一份
  grep -aE 'START deploy|allocation refused|no READY host|deploy state=|READY$|stop |RUN_RC|OVER_BUDGET' "$chain/run_colab.log" 2>/dev/null \
    | tail -30 | sed 's/^/    /' >> "$WL"
}

# loop_model <gemma|qwen>：一轮接一轮，直到跑成、出现不可重试的结局、或申请窗口结束。一轮没跑时 rc=none
loop_model(){
  local label=$1 left n
  rc=none; transient=0
  while :; do
    left=$(( END - $(date +%s) ))
    [ "$left" -gt 240 ] || { log "$label: application window over"; return; }
    n=$(( (left - 180) / 940 + 1 )); [ "$n" -gt 10 ] && n=10
    one_round "$label" "$n"
    [ "$stopping" -eq 1 ] && return
    { [ "$rc" = 14 ] && [ "$transient" -eq 1 ]; } || return
  done
}

retryable(){ [ "$1" = 14 ] && [ "$2" -eq 1 ]; }   # 申请被暂时拒绝：没有 VM、没有计费

log "launch pid=$$ trees=$TR end=$END chain=$S"
one_round gemma 4; g_rc=$rc; g_tr=$transient
[ "$stopping" -eq 1 ] && finish INTERRUPTED
if [ "$g_rc" != 0 ] && ! retryable "$g_rc" "$g_tr"; then finish "HALT after gemma"; fi

loop_model qwen; q_rc=$rc; q_tr=$transient
[ "$stopping" -eq 1 ] && finish INTERRUPTED
if [ "$q_rc" != 0 ] && [ "$q_rc" != none ] && ! retryable "$q_rc" "$q_tr"; then finish "HALT after qwen"; fi

if [ "$g_rc" = 14 ]; then
  loop_model gemma
  [ "$rc" != none ] && g_rc=$rc
  [ "$stopping" -eq 1 ] && finish INTERRUPTED
fi
finish
