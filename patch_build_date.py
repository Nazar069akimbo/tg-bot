import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "handlers", "admin", "menu.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content

# 1. Заменить BOT_BUILD = "2026-12-23" на datetime.now()
old = 'BOT_BUILD = "2026-12-23"'
new = 'BOT_BUILD = datetime.now().strftime("%Y-%m-%d")'

if old in content:
    content = content.replace(old, new, 1)
    print("OK: BOT_BUILD -> datetime.now()")
elif 'BOT_BUILD = datetime.now()' in content:
    print("INFO: BOT_BUILD уже datetime.now()")
else:
    print("SKIP: не нашёл BOT_BUILD = \"...\" — проверь вручную")

# 2. Добавить import datetime (если нет)
if "from datetime import datetime" not in content:
    # добавить после import os, sys, ...
    lines = content.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("import ") or line.startswith("from "):
            # вставить после первой строки импорта
            lines.insert(i + 1, "from datetime import datetime\n")
            content = "".join(lines)
            print("OK: import datetime добавлен")
            break

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: handlers/admin/menu.py")
else:
    print("NOCHANGE: handlers/admin/menu.py")

print("\nDONE. Check: python -m py_compile handlers\\admin\\menu.py")