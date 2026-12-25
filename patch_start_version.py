import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "handlers", "start.py")

with open(PATH, "r", encoding="utf-8") as f:
    c = f.read()

if "BOT_VERSION" in c:
    print("INFO: BOT_VERSION уже есть в start.py")
else:
    # добавить импорт/чтение
    if "from . import helpers" in c:
        c = c.replace("from . import helpers", "from . import helpers\nfrom .admin.menu import BOT_VERSION", 1)
    # добавить строку версии в финальный текст /start
    if 'f"📧 Проблемы? Пиши: {ADMIN_EMAIL}"' in c:
        c = c.replace(
            'f"📧 Проблемы? Пиши: {ADMIN_EMAIL}"',
            'f"📦 Версия: <b>{BOT_VERSION}</b>\\n\\n📧 Проблемы? Пиши: {ADMIN_EMAIL}"'
        )
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(c)
    print("OK: версия добавлена в /start")

try:
    os.remove(os.path.abspath(__file__))
    print("OK: скрипт удалён")
except Exception:
    pass

print("\nDONE. Check: python -m py_compile handlers\\start.py")