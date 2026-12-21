import os, re

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "database", "db.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content
changed = 0

# ============ 1. db_read декоратор ============
if "def db_read(" not in content:
    anchor = "def reload_db_connection():"
    insert = '''def db_read(func):
    """Чтение — напрямую через db_connection(), без очереди."""
    def wrapper(*args, **kwargs):
        with db_connection() as conn:
            cursor = conn.cursor()
            return func(conn, cursor, *args, **kwargs)
    return wrapper


'''
    if anchor in content:
        content = content.replace(anchor, insert + anchor, 1)
        print("OK: db_read добавлен")
        changed += 1
    else:
        print("SKIP: reload_db_connection не найден")
else:
    print("INFO: db_read уже есть")

# ============ 2. Пул воркеров (3 вместо 1) ============
if "_DB_WORKERS = " not in content:
    old_worker = '''def _ensure_db_thread():
    global _db_thread
    if _db_thread is None or not _db_thread.is_alive():
        _db_thread = threading.Thread(target=_db_worker, daemon=True)
        _db_thread.start()
        print("✅ Поток БД запущен")
'''
    new_worker = '''_DB_WORKERS = 3
_db_threads = []


def _ensure_db_thread():
    global _db_threads
    # Убираем мёртвые
    _db_threads = [t for t in _db_threads if t.is_alive()]
    # Добиваем до _DB_WORKERS
    while len(_db_threads) < _DB_WORKERS:
        t = threading.Thread(target=_db_worker, daemon=True)
        t.start()
        _db_threads.append(t)
        print(f"✅ Поток БД запущен (всего {len(_db_threads)}/{_DB_WORKERS})")
'''
    if old_worker in content:
        content = content.replace(old_worker, new_worker, 1)
        print("OK: пул воркеров (3 вместо 1)")
        changed += 1
    else:
        print("SKIP: _ensure_db_thread не найден — пул не добавлен")
else:
    print("INFO: пул воркеров уже есть")

# ============ 3. Таймаут 30 -> 60 ============
if "timeout=30" in content:
    content = content.replace("result_queue.get(timeout=30)", "result_queue.get(timeout=60)")
    content = content.replace('raise TimeoutError("Запрос к БД не выполнен за 30 секунд")',
                              'raise TimeoutError("Запрос к БД не выполнен за 60 секунд")')
    print("OK: таймаут 30 -> 60")
    changed += 1
else:
    print("INFO: timeout=30 не найден (уже 60?)")

# ============ 4. Переключить SELECT-функции на @db_read ============
READ_FUNCS = [
    "get_user", "get_tokens", "get_setting", "get_model_setting",
    "get_tariffs", "get_all_tariffs", "get_tariff", "has_no_watermark",
    "is_admin", "get_referral_count", "get_user_reminders",
    "get_achievements", "get_streak_info", "get_warnings_count",
    "get_warned_users", "get_all_warnings", "get_stats",
    "get_payments_summary", "get_payments_list", "get_support_tickets",
    "get_ticket_messages", "get_user_ticket", "get_ticket",
    "get_ticket_rating", "get_avg_rating", "get_promocodes_list",
    "get_all_active_user_ids", "get_model_usage", "get_model_usage_total",
    "get_users_count", "get_users_count_today", "get_users_count_week",
    "search_users", "get_expiring_subscriptions",
    "was_subscription_notified_today", "get_all_model_settings",
]

switched = 0
for func in READ_FUNCS:
    pattern = re.compile(r"(@db_operation\n)(def " + re.escape(func) + r"\()")
    new_content, n = pattern.subn(r"@db_read\n\2", content)
    if n > 0:
        content = new_content
        switched += n
        changed += 1
        print(f"OK: {func} -> @db_read")
    else:
        print(f"SKIP: {func} не найден или уже @db_read")

print(f"\nПереключено функций: {switched}")

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: database/db.py")
else:
    print("NOCHANGE: database/db.py")

print("\nDONE. Check: python -m py_compile database\\db.py")
print("Then: git add . && git commit -m 'fix: db_read + worker pool + timeout 60' && git push")