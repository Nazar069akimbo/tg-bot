import os

BASE = os.path.dirname(os.path.abspath(__file__))

def patch(path, old, new, label):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"ERROR: {path} not found")
        return
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()
    if old in content:
        content = content.replace(old, new, 1)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"OK: {path} — {label}")
    else:
        print(f"SKIP: {path} — {label} (не найден фрагмент)")

# 1. no_watermark в migrate_db
patch("database/db.py",
      '            ("is_soft_blocked", "INTEGER", "0"),\n        ]:',
      '            ("is_soft_blocked", "INTEGER", "0"),\n            ("no_watermark", "INTEGER", "0"),\n        ]:',
      "no_watermark в migrate_db")

# 2. правило 7a в ai/client.py
patch("ai/client.py",
      '7. Вопросы о цене, подписке, тарифах → отвечай ТОЧНЫМИ цифрами из «АКТУАЛЬНЫЕ ЦЕНЫ БОТА». НЕ выдумывай.',
      '7. Вопросы о цене, подписке, тарифах → отвечай ТОЧНЫМИ цифрами из «АКТУАЛЬНЫЕ ЦЕНЫ БОТА». НЕ выдумывай.\n7a. НЕ упоминай цены, тарифы, пакеты токенов, подписки и «купи токены» в ответах, если пользователь НЕ спросил об этом явно. Обычный ответ — без рекламы.',
      "правило 7a (не рекламировать)")

# 3. /start — убрать «Купи токены: /credits»
patch("handlers/start.py",
      '        balance_line = "🪙 Токенов: <b>0</b>\\n💎 Купи токены: /credits"',
      '        balance_line = "🪙 Токенов: <b>0</b>"',
      "/start — без рекламы")

# 4. /balance — убрать «Купи токены: /credits»
patch("handlers/balance.py",
      '            f"💎 Купи токены, чтобы пользоваться ботом: /credits"\n',
      '',
      "/balance — без рекламы")

print("\nDONE. Check: python -m py_compile database\\db.py ai\\client.py handlers\\start.py handlers\\balance.py")
print("Then: git add . && git commit -m 'fix: no_watermark migration + no ads' && git push")