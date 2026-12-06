#!/bin/bash
# 第二批 Qwen 三臂补跑（计划 §7.29–§7.31）的起机外层。主会话亲手写；付费算力入口，只在用户的起机令之下运行
# （用户 2026-12-01「补跑」）。由 phase2-b2.launch.sh 删去 Gemma 部分而来，停止规则相同。
# 一轮接一轮调链脚本，直到跑成、出现不可重试的结局、或申请窗口结束（缺省 2026-12-02 08:00）。
# 停止规则：某一轮的返回码不是 0、也不是「14 且链日志最后一条 no READY host 带 transient=1」（申请被暂时拒绝、没有 VM）
#   就停下，不再起机——含 15（停机失败）、11（某臂驱动失败）、14 且 transient=0（分到了但没就绪，或有人显式 stop）。
# 起停 VM 的全部动作都在链脚本 run_baseline_colab.sh 里（每轮退出前必停机一次）；本脚本只决定要不要再调它。
# 用法：phase2-b2r.launch.sh <三棵树的根目录，绝对路径>
# 测试用环境变量：CHAIN_SCRIPT（替身链脚本）、N_PREFIX（标记与链目录前缀）、END_EPOCH（窗口结束时刻）。
set -u
cd /Volumes/enkin/project/Agent || exit 2
TR=${1:?trees root}
R=benchmarks/context_economy/toolsel/results
S=${CHAIN_SCRIPT:-benchmarks/context_economy/toolsel/run_baseline_colab.sh}
N=${N_PREFIX:-$R/phase2-b2r}
END=${END_EPOCH:-$(date -j -f '%Y-%m-%d %H:%M:%S' '2026-12-02 08:00:00' +%s)}
[ -e "$N.ALL_DONE" ] && { echo "stale $N.ALL_DONE" >&2; exit 64; }
echo $$ > "$N.pid"
WL=$N.wrapper.log
log(){ echo "$(date '+%m-%d %H:%M:%S') $*" >> "$WL"; }

cpid=""; stopping=0
on_sig(){ stopping=1; log "signal: forwarding TERM to chain ${cpid:-none}"; [ -n "$cpid" ] && kill -TERM "$cpid" 2>/dev/null; }
trap on_sig INT TERM HUP

rc=none; transient=0; rounds=0
finish(){
  log "ALL_DONE qwen=$rc rounds=$rounds $*"
  echo "ALL_DONE qwen=$rc rounds=$rounds $*" > "$N.ALL_DONE"
  exit 0
}

log "launch pid=$$ trees=$TR end=$END chain=$S"
chain=$N-qwen
while :; do
  left=$(( END - $(date +%s) ))
  [ "$left" -gt 240 ] || finish "application window over"
  n=$(( (left - 180) / 940 + 1 )); [ "$n" -gt 10 ] && n=10
  env START=1 START_TRIES="$n" RETRY_WAIT_SEC=900 MODEL=RedHatAI/Qwen3.8-27B-INT4 MINUTES=240 PASS_BUDGET_SEC=4200 \
      ARMS="base=$TR/base r2=$TR/r2 s1=$TR/s1" \
      OUT=benchmarks/data/toolsel-phase2-b2-qwen27b-20261201 CHAIN="$chain" "$S" &
  cpid=$!
  while :; do wait "$cpid"; rc=$?; kill -0 "$cpid" 2>/dev/null || break; done   # 信号打断 wait 时接着等：链脚本要先停机
  cpid=""; rounds=$((rounds + 1))
  transient=0
  if [ "$rc" = 14 ] && grep -a 'no READY host' "$chain/run_colab.log" 2>/dev/null | tail -1 | grep -q 'transient=1'; then transient=1; fi
  log "qwen round $rounds: tries=$n rc=$rc transient=$transient done=$(cat "$chain/DONE" 2>/dev/null)"
  # 链脚本每轮清空自己的时间线：把这一轮的要点留一份
  grep -aE 'START deploy|allocation refused|no READY host|deploy state=|READY$|stop |RUN_RC|OVER_BUDGET|arm ' "$chain/run_colab.log" 2>/dev/null \
    | tail -30 | cut -c1-160 | sed 's/^/    /' >> "$WL"
  [ "$stopping" -eq 1 ] && finish INTERRUPTED
  [ "$rc" = 0 ] && finish
  { [ "$rc" = 14 ] && [ "$transient" -eq 1 ]; } || finish "HALT"
done
