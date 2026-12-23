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

# 1. ai/client.py — facts 30, limit 20
patch("ai/client.py", [
    ('    for f in facts[-15:]:\n        lines.append(f"  - {f}")',
     '    for f in facts[-30:]:\n        lines.append(f"  - {f}")'),
    ('    history = get_recent_history(user_id, limit=10)',
     '    history = get_recent_history(user_id, limit=20)'),
], "ai/client.py: facts 30, limit 20")

# 2. handlers/memory.py — показывать facts
patch("handlers/memory.py", [
    ('        f"💬 Любимые темы: {\', \'.join(prefs.get(\'favorite_topics\') or []) or \'—\'}\\n\\n"',
     '        f"💬 Любимые темы: {\', \'.join(prefs.get(\'favorite_topics\') or []) or \'—\'}\\n\\n"\n        f"📌 Факты:\\n{chr(10).join(\'  • \' + f for f in (prefs.get(\'facts\') or [])[-20:]) if prefs.get(\'facts\') else \'  —\'}\\n\\n"'),
], "handlers/memory.py: показывать facts")

# 3. handlers/text.py — append_history для всех action'ов (если ещё нет)
PATH = os.path.join(BASE, "handlers", "text.py")
with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

if "append_history" not in content:
    # добавить импорт в process_text
    content = content.replace(
        "async def process_text(message: types.Message, user_id: int, text: str, state: dict):",
        "async def process_text(message: types.Message, user_id: int, text: str, state: dict):\n    from utils.user_storage import append_history",
        1
    )
    # reply
    content = content.replace(
        '    if action == "reply":\n        await message.answer(result.get("reply", "Не понял."))',
        '    if action == "reply":\n        reply_text = result.get("reply", "Не понял.")\n        await message.answer(reply_text)\n        try:\n            append_history(user_id, "user", text)\n            append_history(user_id, "assistant", reply_text)\n        except Exception:\n            pass',
        1
    )
    # generate_image
    content = content.replace(
        '    if action == "generate_image":\n        await generate_image(message, result.get("prompt", text), user_id)\n        return',
        '    if action == "generate_image":\n        try:\n            append_history(user_id, "user", text)\n            append_history(user_id, "assistant", f"[картинка: {result.get(\'prompt\', text)[:60]}]")\n        except Exception:\n            pass\n        await generate_image(message, result.get("prompt", text), user_id)\n        return',
        1
    )
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("OK: handlers/text.py -> append_history добавлен")
else:
    print("INFO: append_history уже есть в text.py")

print("\nDONE. Check: python -m py_compile ai\\client.py handlers\\memory.py handlers\\text.py")