import os, re

BASE = os.path.dirname(os.path.abspath(__file__))

def patch(path, replacements, label):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"ERROR: {path} not found")
        return
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()
    orig = content
    changed = 0
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new, 1)
            changed += 1
            print(f"OK: {path} -> {label} ({old[:40]!r})")
        else:
            print(f"SKIP: {path} -> {label} (не найден)")
    if content != orig:
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"SAVED: {path}")
    else:
        print(f"NOCHANGE: {path}")

# 1. database/db.py — миграция, save_image_to_history, get_last_clean_image
patch("database/db.py", [
    # миграция image_data_clean
    ('        # === НОВАЯ МИГРАЦИЯ ДЛЯ ТАРИФОВ ===',
     '        # === МИГРАЦИЯ image_data_clean ===\n        try:\n            cursor.execute("ALTER TABLE images_history ADD COLUMN image_data_clean TEXT")\n        except Exception:\n            pass\n\n        # === НОВАЯ МИГРАЦИЯ ДЛЯ ТАРИФОВ ==='),
    # save_image_to_history
    ('@db_operation\ndef save_image_to_history(conn, cursor, user_id, prompt, enhanced_prompt, model, image_data):\n    session_id = secrets.token_hex(8)\n    cursor.execute("INSERT INTO images_history (user_id, prompt, enhanced_prompt, model, image_data, session_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (user_id, prompt, enhanced_prompt, model, image_data, session_id, datetime.now().isoformat()))\n    return cursor.lastrowid, session_id',
     '@db_operation\ndef save_image_to_history(conn, cursor, user_id, prompt, enhanced_prompt, model, image_data, image_data_clean=None):\n    session_id = secrets.token_hex(8)\n    cursor.execute("INSERT INTO images_history (user_id, prompt, enhanced_prompt, model, image_data, image_data_clean, session_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (user_id, prompt, enhanced_prompt, model, image_data, image_data_clean, session_id, datetime.now().isoformat()))\n    return cursor.lastrowid, session_id'),
], "db.py: миграция + save_image_to_history")

# 2. get_last_clean_image — добавить в конец db.py
full = os.path.join(BASE, "database", "db.py")
with open(full, "r", encoding="utf-8") as f:
    content = f.read()
if "def get_last_clean_image" not in content:
    content += '''

@db_read
def get_last_clean_image(conn, cursor, user_id):
    cursor.execute("""
        SELECT image_data_clean FROM images_history
        WHERE user_id = ? AND image_data_clean IS NOT NULL
        ORDER BY id DESC LIMIT 1
    """, (user_id,))
    row = cursor.fetchone()
    if not row or not row[0]:
        return None
    try:
        import base64
        return base64.b64decode(row[0])
    except Exception:
        return None
'''
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    print("OK: database/db.py -> get_last_clean_image добавлена")
else:
    print("INFO: get_last_clean_image уже есть")

# 3. handlers/image.py — base64, clean_data, кнопки, buy_no_watermark_cb
patch("handlers/image.py", [
    # import base64
    ('import logging, requests, os',
     'import logging, requests, os, base64'),
    # clean_data + сохранение с знаком
    ('            # Водяной знак (проверяем no_watermark)',
     '            clean_data = img_data\n            # Водяной знак (проверяем no_watermark)'),
    # save_image_to_history с image_data_clean
    ('            image_id, session_id = await asyncio.to_thread(save_image_to_history, user_id=user_id, prompt=prompt, enhanced_prompt=enhanced, model=current_model, image_data=img_data)',
     '            image_id, session_id = await asyncio.to_thread(save_image_to_history, user_id=user_id, prompt=prompt, enhanced_prompt=enhanced, model=current_model, image_data=img_data, image_data_clean=base64.b64encode(clean_data).decode("utf-8"))'),
    # buy_no_watermark_cb — переотправить чистую
    ('    await asyncio.to_thread(spend_tokens, user_id, 10)\n    await asyncio.to_thread(buy_no_watermark, user_id)\n    await helpers.safe_answer(callback, "✅ Водяной знак убран навсегда!", show_alert=True)',
     '    await asyncio.to_thread(spend_tokens, user_id, 10)\n    await asyncio.to_thread(buy_no_watermark, user_id)\n    from database.db import get_last_clean_image\n    clean = await asyncio.to_thread(get_last_clean_image, user_id)\n    if clean:\n        await callback.message.answer_photo(\n            BufferedInputFile(file=clean, filename="image_clean.png"),\n            caption="✅ Водяной знак убран! Вот твоя картинка без знака."\n        )\n    await helpers.safe_answer(callback, "✅ Водяной знак убран навсегда!", show_alert=True)'),
], "image.py: base64 + clean_data + переотправка")

print("\nDONE. Check: python -m py_compile database\\db.py handlers\\image.py")
print("Then: git add . && git commit -m 'feat: clean image resend after buy_no_watermark' && git push")