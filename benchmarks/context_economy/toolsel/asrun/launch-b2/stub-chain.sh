#!/bin/bash
# 替身链脚本：从 $STUB_SEQ 取第一行「rc 末行文本」，写链日志后以 rc 退出
line=$(head -1 "$STUB_SEQ"); tail -n +2 "$STUB_SEQ" > "$STUB_SEQ.t"; mv "$STUB_SEQ.t" "$STUB_SEQ"
rc=${line%% *}; msg=${line#* }
mkdir -p "$CHAIN"; echo "x START deploy $MODEL" > "$CHAIN/run_colab.log"; echo "x $msg" >> "$CHAIN/run_colab.log"; echo "D$rc" > "$CHAIN/DONE"
echo "${MODEL##*/} tries=$START_TRIES arms=$(echo $ARMS | wc -w | tr -d ' ') min=$MINUTES budget=$PASS_BUDGET_SEC out=${OUT##*/}" >> "$STUB_CALLS"
exit $rc
