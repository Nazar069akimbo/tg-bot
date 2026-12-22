import os

BASE = os.path.dirname(os.path.abspath(__file__))

def patch(path, replacements, label):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"ERROR: {path} not found")
        return
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()
    orig = content
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new, 1)
            print(f"OK: {path} -> {label}")
        else:
            print(f"SKIP: {path} -> {label} (не найден)")
    if content != orig:
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"SAVED: {path}")
    else:
        print(f"NOCHANGE: {path}")

# 1. has_no_watermark — только Premium (не no_watermark)
patch("database/db.py", [
    ('''@db_read
def has_no_watermark(conn, cursor, user_id):
    cursor.execute("SELECT no_watermark, plan, premium_until FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row: return False
    if row[0] == 1: return True
    plan = row[1] or "basic"
    until = row[2]
    if plan in ('premium', 'premium_plus') and until:
        try:
            from datetime import datetime
            if datetime.fromisoformat(until) > datetime.now():
                return True
        except Exception:
            pass
    return False''',
     '''@db_read
def has_no_watermark(conn, cursor, user_id):
    cursor.execute("SELECT plan, premium_until FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row: return False
    plan = row[0] or "basic"
    until = row[1]
    if plan in ('premium', 'premium_plus') and until:
        try:
            from datetime import datetime
            if datetime.fromisoformat(until) > datetime.now():
                return True
        except Exception:
            pass
    return False'''),
], "has_no_watermark -> только Premium")

# 2. buy_no_watermark_cb — не ставить no_watermark=1, разовый алерт
patch("handlers/image.py", [
    ('    await asyncio.to_thread(spend_tokens, user_id, 10)\n    await asyncio.to_thread(buy_no_watermark, user_id)\n    from database.db import get_last_clean_image\n    clean = await asyncio.to_thread(get_last_clean_image, user_id)\n    if clean:\n        await callback.message.answer_photo(\n            BufferedInputFile(file=clean, filename="image_clean.png"),\n            caption="✅ Водяной знак убран! Вот твоя картинка без знака."\n        )\n    await helpers.safe_answer(callback, "✅ Водяной знак убран навсегда!", show_alert=True)',
     '    await asyncio.to_thread(spend_tokens, user_id, 10)\n    from database.db import get_last_clean_image\n    clean = await asyncio.to_thread(get_last_clean_image, user_id)\n    if clean:\n        await callback.message.answer_photo(\n            BufferedInputFile(file=clean, filename="image_clean.png"),\n            caption="✅ Вот твоя картинка без водяного знака!"\n        )\n    else:\n        await helpers.safe_answer(callback, "❌ Не нашёл картинку для переотправки.", show_alert=True)\n        return\n    await helpers.safe_answer(callback, "✅ Водяной знак убран (разово)!", show_alert=True)'),
], "buy_no_watermark_cb -> разово")

print("\nDONE. Check: python -m py_compile database\\db.py handlers\\image.py")
print("Then: git add . && git commit -m 'fix: one-time watermark removal (not forever)' && git push")