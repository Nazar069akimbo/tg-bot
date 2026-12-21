import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "database", "db.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content

old = '''            ("is_soft_blocked", "INTEGER", "0"),
        ]:'''
new = '''            ("is_soft_blocked", "INTEGER", "0"),
            ("no_watermark", "INTEGER", "0"),
        ]:'''

if old in content:
    content = content.replace(old, new, 1)
    print("OK: no_watermark добавлен в migrate_db()")
else:
    if '"no_watermark"' in content and '("no_watermark"' in content:
        print("INFO: no_watermark уже есть в migrate_db()")
    else:
        print("SKIP: не найден фрагмент is_soft_blocked — проверь вручную")

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: database/db.py")
else:
    print("NOCHANGE: database/db.py")

print("\nDONE. Check: python -m py_compile database\\db.py")
print("Then: git add . && git commit -m 'fix: migrate no_watermark column' && git push")