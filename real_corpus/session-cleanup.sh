#!/usr/bin/env bash
# session-cleanup.sh - 每日会话清理
# 清理过期的会话数据、临时文件、旧日志，防止磁盘膨胀
set -euo pipefail

WORKSPACE="$HOME/.openclaw/workspace"
OPENCLAW="$HOME/.openclaw"
BACKUP_DIR="$OPENCLAW/backups/session-cleanup"
TIMESTAMP=$(date +%Y-%m-%d-%H%M)
LOG_FILE="$WORKSPACE/logs/session-cleanup-$TIMESTAMP.log"

mkdir -p "$BACKUP_DIR" "$WORKSPACE/logs"

exec > >(tee "$LOG_FILE") 2>&1

echo "========================================="
echo "  Session Cleanup - $(date '+%Y-%m-%d %H:%M:%S')"
echo "========================================="

TOTAL_SAVED=0

# --- 1. 清理 30 天前的会话快照 ---
echo ""
echo "[1/5] 清理过期会话快照..."
SESSION_DIR="$OPENCLAW/agents"
if [ -d "$SESSION_DIR" ]; then
  SESSIONS_BEFORE=$(du -sb "$SESSION_DIR" 2>/dev/null | cut -f1)
  # 删除 30 天前的会话 JSON（保留主会话）
  find "$SESSION_DIR" -name "*.json" -mtime +30 ! -path "*/main/*" -delete 2>/dev/null || true
  find "$SESSION_DIR" -name "*.jsonl" -mtime +30 ! -path "*/main/*" -delete 2>/dev/null || true
  SESSIONS_AFTER=$(du -sb "$SESSION_DIR" 2>/dev/null | cut -f1)
  SAVED=$(( SESSIONS_BEFORE - SESSIONS_AFTER ))
  TOTAL_SAVED=$(( TOTAL_SAVED + SAVED ))
  echo "  会话目录: $(du -sh "$SESSION_DIR" 2>/dev/null | cut -f1)"
else
  echo "  跳过（无会话目录）"
fi

# --- 2. 清理 14 天前的旧日志 ---
echo ""
echo "[2/5] 清理过期日志..."
LOG_DIRS=(
  "$WORKSPACE/logs"
  "$OPENCLAW/logs"
)
for dir in "${LOG_DIRS[@]}"; do
  if [ -d "$dir" ]; then
    BEFORE=$(du -sb "$dir" 2>/dev/null | cut -f1)
    find "$dir" -type f -mtime +14 -name "*.log" -delete 2>/dev/null || true
    find "$dir" -type f -mtime +14 -name "*.log.*" -delete 2>/dev/null || true
    AFTER=$(du -sb "$dir" 2>/dev/null | cut -f1)
    SAVED=$(( BEFORE - AFTER ))
    TOTAL_SAVED=$(( TOTAL_SAVED + SAVED ))
    echo "  $dir: $(du -sh "$dir" 2>/dev/null | cut -f1)"
  fi
done

# --- 3. 清理临时文件 ---
echo ""
echo "[3/5] 清理临时文件..."
TMP_COUNT=0
for pattern in "*.tmp" "*.bak" "*.swp" "*.swo"; do
  while IFS= read -r -d '' f; do
    rm -f "$f"
    TMP_COUNT=$(( TMP_COUNT + 1 ))
  done < <(find "$WORKSPACE" -name "$pattern" -print0 2>/dev/null)
done
echo "  删除临时文件: $TMP_COUNT 个"

# --- 4. 清理 7 天前的爬虫临时数据 ---
echo ""
echo "[4/5] 清理过期采集数据..."
DATA_DIR="$WORKSPACE/data"
if [ -d "$DATA_DIR" ]; then
  BEFORE=$(du -sb "$DATA_DIR" 2>/dev/null | cut -f1)
  # 清理过期的 search_results（保留最近 7 天的）
  find "$DATA_DIR" -name "search_results_*.json" -mtime +7 -delete 2>/dev/null || true
  # 清理过期的临时采集文件
  find "$DATA_DIR" -name "*.tmp" -mtime +1 -delete 2>/dev/null || true
  find "$DATA_DIR" -name "*.partial" -mtime +1 -delete 2>/dev/null || true
  AFTER=$(du -sb "$DATA_DIR" 2>/dev/null | cut -f1)
  SAVED=$(( BEFORE - AFTER ))
  TOTAL_SAVED=$(( TOTAL_SAVED + SAVED ))
  echo "  数据目录: $(du -sh "$DATA_DIR" 2>/dev/null | cut -f1)"
fi

# --- 5. 清理 30 天前的备份 ---
echo ""
echo "[5/5] 清理过期备份..."
if [ -d "$BACKUP_DIR" ]; then
  find "$BACKUP_DIR" -type f -mtime +30 -delete 2>/dev/null || true
  find "$OPENCLAW/backups" -type f -mtime +30 -delete 2>/dev/null || true
  echo "  备份目录: $(du -sh "$OPENCLAW/backups" 2>/dev/null | cut -f1)"
fi

# --- 汇总 ---
echo ""
echo "========================================="
echo "  清理完成"
echo "  释放空间: ~$(( TOTAL_SAVED / 1024 / 1024 )) MB"
echo "  日志: $LOG_FILE"
echo "========================================="

exit 0
