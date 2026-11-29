"""
daily_backup.py — Automated daily SQLite database backup for Electrodesk.

- Uses sqlite3.Connection.backup() for a safe, consistent online snapshot.
- Saves timestamped files to <project_root>/backups/electrodesk_YYYYMMDD_HHMMSS.db.
- Retains the most recent 14 backups and deletes older ones.
- Can be run directly (`python daily_backup.py`) via Windows Task Scheduler
  or started as a lightweight background scheduler from app.py.
"""
import os
import glob
import time
import datetime
import sqlite3
import threading
import logging
import config

log = logging.getLogger('electrodesk.backup')

BACKUP_DIR = os.path.join(config.BASE_DIR, 'backups')
KEEP_LAST = 14


def run_backup(db_path=None, backup_dir=None, keep_last=KEEP_LAST):
    """Create a timestamped SQLite backup using Connection.backup() and prune old ones."""
    db_path = db_path or config.SQLITE_DB_PATH
    backup_dir = backup_dir or BACKUP_DIR

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found: {db_path}")

    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    dest_path = os.path.join(backup_dir, f"electrodesk_{ts}.db")

    src = sqlite3.connect(db_path, timeout=30)
    dst = sqlite3.connect(dest_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    # Prune backups older than the most recent `keep_last`
    pattern = os.path.join(backup_dir, "electrodesk_*.db")
    all_backups = sorted(glob.glob(pattern))
    deleted = []
    if len(all_backups) > keep_last:
        for old_path in all_backups[:-keep_last]:
            try:
                os.remove(old_path)
                deleted.append(os.path.basename(old_path))
            except OSError as exc:
                log.warning("Could not delete old backup %s: %s", old_path, exc)

    log.info("Database backup created: %s (pruned %d old)", dest_path, len(deleted))
    return dest_path, deleted


def has_todays_backup(backup_dir=None):
    """Return True if a backup for today's date already exists."""
    backup_dir = backup_dir or BACKUP_DIR
    today_prefix = datetime.datetime.now().strftime('electrodesk_%Y%m%d_')
    if not os.path.isdir(backup_dir):
        return False
    return any(name.startswith(today_prefix) and name.endswith('.db')
               for name in os.listdir(backup_dir))


def ensure_daily_backup():
    """Run a backup if one has not already been taken today."""
    if not has_todays_backup():
        return run_backup()
    return None, []


def start_daily_backup_scheduler():
    """Start a daemon thread that ensures a daily backup is taken once every 24h."""
    def _loop():
        while True:
            try:
                ensure_daily_backup()
            except Exception as exc:
                log.warning("Scheduled daily backup failed: %s", exc)
            # Check again in 6 hours so midnight rollovers are caught promptly
            time.sleep(6 * 3600)

    t = threading.Thread(target=_loop, name="DailyDBBackup", daemon=True)
    t.start()
    return t


if __name__ == '__main__':
    path, pruned = run_backup()
    print(f"Backup created: {path}")
    if pruned:
        print(f"Pruned old backups: {pruned}")
