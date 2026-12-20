#!/bin/bash
# Session trajectory file archiver
# Moves old .trajectory.jsonl files to monthly archive directories
#
# ⚠️ 2026-09-05 会话路径迁移治理(source=session-path-migration-fix)：
#   OpenClaw 8.x 后活跃会话不再写 agents/main/sessions/*.jsonl（已入 sqlite transcript_events），
#   且 Gateway 会把归档文件落地为同目录 .deleted.*.zst。本脚本已无有效 .jsonl 可归档（log 显示
#   "Remaining in sessions: 0 files"），对 8.x 属孤儿/失效工具，仅注释标注保持可追溯，不实跑。
SESSIONS_DIR="${LB_WORKSPACE:-.}/workspace/agents/main/sessions"
ARCHIVE_DIR="${SESSIONS_DIR}/archive"
DAYS_TO_KEEP=7
LOG_FILE="/tmp/session-archive.log"

echo "=== Session Archive Started $(date) ===" | tee "$LOG_FILE"

# Create archive directory
mkdir -p "$ARCHIVE_DIR"

# Find files older than 7 days (trajectory + 普通jsonl，修正2026-08-23：之前只归档trajectory导致jsonl膨胀)
for pattern in "*.jsonl" "*.trajectory.jsonl"; do
find "$SESSIONS_DIR" -maxdepth 1 -name "$pattern" -mtime +$DAYS_TO_KEEP | while read file; do
    case "$file" in *.archived.*) continue;; esac
    # Get file modification date
    file_date=$(date -r "$file" +%Y-%m)
    target_dir="${ARCHIVE_DIR}/${file_date}"
    
    # Create monthly directory if needed
    mkdir -p "$target_dir"
    
    # Move file
    filename=$(basename "$file")
    mv "$file" "$target_dir/$filename"
    
    echo "Archived: $filename -> $file_date/" | tee -a "$LOG_FILE"
done
done

echo "" | tee -a "$LOG_FILE"
echo "=== Archive Summary ===" | tee -a "$LOG_FILE"

# Count files in each archive directory
for dir in "$ARCHIVE_DIR"/*/; do
    if [ -d "$dir" ]; then
        count=$(find "$dir" -name "*.trajectory.jsonl" | wc -l)
        month=$(basename "$dir")
        echo "$month: $count files" | tee -a "$LOG_FILE"
    fi
done

# Count remaining files
remaining=$(find "$SESSIONS_DIR" -maxdepth 1 -name "*.trajectory.jsonl" | wc -l)
echo "" | tee -a "$LOG_FILE"
echo "Remaining in sessions: $remaining files (last $DAYS_TO_KEEP days)" | tee -a "$LOG_FILE"

# Calculate space saved
archive_size=$(du -sh "$ARCHIVE_DIR" 2>/dev/null | cut -f1)
echo "Archive size: $archive_size" | tee -a "$LOG_FILE"

echo "" | tee -a "$LOG_FILE"
echo "=== Archive Completed $(date) ===" | tee -a "$LOG_FILE"
