#!/usr/bin/env bash
# heartbeat-log.sh — append-only logger for the heartbeat agent.
#
# 背景（2026-10-14）: 心跳日志的「验证」行长期把 AFTER 记成「追加验证行之前」的行数，
# 导致 AFTER 恒比真实终值小 1（行 19163/19169/19175/19185/19193 连续 5 轮）。
# 本工具统一入口，保证:
#   1) 只用追加语义（>>），绝不整体覆写；
#   2) AFTER 在写完验证行之后重新取数，必然 [只增不减] 且等于真实终值；
#   3) 每行带真实时间戳，绝不写入未展开的 $VAR / $(...) 字面量。
#
# 二次加固（2026-10-14 由心跳自主发起）:
#   现象: 当日出现 8 条截断行「验证: 行数 BEFORE=N」——只有 BEFORE 无 AFTER，
#   核对结论缺失（行 19434/19495/19515/19521/19601/19611/19620/19629）。
#   根因: 调用方绕过 `end`，改用 `note` 手写半截验证行；且 `end` 的 EXPECTED
#   恒由「BEFORE + 本轮实际写入行数」决定，调用方不写数字时二者仅差一个固定偏移。
#   修法: (a) `note` 拒绝含「验证: 行数 BEFORE=<数字>」却无 AFTER 的半截行；
#         (b) `end` 显式打印本轮偏移 OFFSET=AFTER-BEFORE，使算术自证。
#
# 用法:
#   scripts/heartbeat-log.sh begin
#   scripts/heartbeat-log.sh check "检查内容"
#   scripts/heartbeat-log.sh action "动作内容"
#   scripts/heartbeat-log.sh end          # 写「心跳结束」+ 自动写正确「验证」行
#   scripts/heartbeat-log.sh note "任意一行"
set -euo pipefail

LOG="${HEARTBEAT_LOG:-logs/heartbeat-agent.log}"
cd "$(dirname "$0")/.."

ts() { date '+%Y-%m-%d %H:%M:%S'; }

append() {
  printf '%s\n' "[$(ts)] $1" >> "$LOG"
}

cmd="${1:-}"
shift || true
body="${1:-}"

case "$cmd" in
  begin)
    BEFORE_ROUND=$(wc -l < "$LOG")
    printf '%s\n' "$BEFORE_ROUND" > ".heartbeat-round-before"
    append "心跳开始"
    ;;
  check)  append "检查: $body" ;;
  action) append "动作: $body" ;;
  note)
    # 拒绝「验证: 行数 BEFORE=<数字>」但缺 AFTER 的半截主验证行
    # （允许非主验证行，如『验证补:』『验证终:』『订正:』）
    case "$body" in
      '验证: 行数 BEFORE='*)
        case "$body" in
          *AFTER=*) : ;;
          *)
            echo "heartbeat-log: 拒绝半截验证行（只有 BEFORE、无 AFTER），请改用 end 或补全 AFTER 后重试: $body" >&2
            exit 2
            ;;
        esac
        ;;
    esac
    append "$body"
    ;;
  end)
    append "心跳结束"
    # 修正: 先算好本轮应达到的终值（含即将写入的验证行本身），再写、再复核
    if [ -f .heartbeat-round-before ]; then
      BEFORE=$(cat .heartbeat-round-before)
      EXPECTED=$(( $(wc -l < "$LOG") + 1 ))   # +1 = 本验证行
      # 先写主验证行，再重新取数核对；同时报出本轮固定偏移（=本轮写入行数）
      append "验证: 行数 BEFORE=$BEFORE AFTER=$EXPECTED（只增不减；AFTER 含本验证行）"
      ACTUAL=$(wc -l < "$LOG")
      if [ "$ACTUAL" -ne "$EXPECTED" ]; then
        append "验证失败: 预期 AFTER=$EXPECTED 实际=$ACTUAL（请排查并发写入）"
        exit 1
      fi
      append "验证: 实测量 AFTER=$ACTUAL = $BEFORE + $((ACTUAL - BEFORE))（本轮 OFFSET=$((ACTUAL - BEFORE))）"
      rm -f .heartbeat-round-before
    else
      append "验证: 未找到本轮 BEFORE（begin 未执行），跳过行数核对"
    fi
    ;;
  *)
    echo "usage: $0 {begin|check|action|note|end} [text]" >&2
    exit 2
    ;;
esac
