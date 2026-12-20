#!/usr/bin/env bash
# xai-call.sh - 通过 curl 调用 xAI (grok)
# [2026-12-12] 代理冲突修复: 调用方清代理后此处强制恢复(xAI必须走代理)
set -euo pipefail
MODE="text"
if [ "${1:-}" = "-s" ]; then MODE="search"; shift; fi
if [ "${1:-}" = "-j" ]; then MODE="json"; shift; fi
PROMPT="${1:?usage: xai-call.sh [-s|-j] question}"
KEY_FILE=$(ls -1t "$HOME/.openclaw/media/inbound/xai-"*.txt 2>/dev/null | head -1)
[ -z "$KEY_FILE" ] && { echo "ERROR: no key file" >&2; exit 1; }
KEY=$(tr -d "[:space:]" < "$KEY_FILE")
PROXY="${XAI_PROXY:-${https_proxy:-${HTTPS_PROXY:-http://192.168.96.1:7897}}}"
BODY=$(python3 ${LB_WORKSPACE:-.}/workspace/scripts/system/xai-body.py "$PROMPT" "$MODE")
RESP=$(curl -s --max-time 180 --proxy "$PROXY" https://api.x.ai/v1/responses -H "Authorization: Bearer ${KEY}" -H "Content-Type: application/json" -d "$BODY")
if [ "$MODE" = "json" ]; then echo "$RESP"; exit 0; fi
echo "$RESP" | python3 ${LB_WORKSPACE:-.}/workspace/scripts/system/xai-parse.py
