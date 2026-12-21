import os, sys

BASE = os.path.dirname(os.path.abspath(__file__))

def read(path):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"❌ {path} не найден")
        return None, None
    with open(full, "r", encoding="utf-8") as f:
        return full, f.read()

def write(full, content, path):
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"💾 {path} сохранён")

def patch_file(path, replacements, add_import=None):
    full, content = read(path)
    if content is None:
        return
    orig = content
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new, 1)
            print(f"✅ {path}: заменён фрагмент ({old[:50]!r}...)")
        else:
            print(f"⚠️  {path}: не найден фрагмент ({old[:50]!r}...) — пропуск")
    if add_import and add_import not in content:
        # вставить после первой строки import
        lines = content.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("import ") or line.startswith("from "):
                lines.insert(i, add_import + "\n")
                content = "".join(lines)
                print(f"✅ {path}: добавлен импорт {add_import}")
                break
    if content != orig:
        write(full, content, path)
    else:
        print(f"ℹ️  {path}: изменений нет")

# ============ 1. handlers/text.py ============
patch_file("handlers/text.py", [
    # убрать trigger_smart_backup в handle_text
    (
        "    # Умный бэкап при любой активности\n    try:\n        from backup import trigger_smart_backup\n        trigger_smart_backup()\n    except: pass\n",
        "    # Умный бэкап отключён (см. smart_backup_worker по расписанию)\n"
    ),
    # smart_reply → to_thread (в process_text)
    (
        "        result = smart_reply(user_id, text, reminder_state=reminder_state)\n",
        "        result = await asyncio.to_thread(smart_reply, user_id, text, reminder_state)\n"
    ),
    # search_web → to_thread (в process_text, action == search_web)
    (
        "        answer = search_web(result.get(\"query\", text))\n",
        "        answer = await asyncio.to_thread(search_web, result.get(\"query\", text))\n"
    ),
    # _buy_tariff_by_name — он async, но внутри send_invoice (async) — ок. Не трогаем.
])

# ============ 2. handlers/image.py ============
patch_file("handlers/image.py", [
    # убрать trigger_smart_backup
    (
        "    # Умный бэкап при генерации\n    try:\n        from backup import trigger_smart_backup\n        trigger_smart_backup()\n    except: pass\n",
        "    # Умный бэкап отключён (см. smart_backup_worker по расписанию)\n"
    ),
    # prompt_resp = requests.post(...)
    (
        "        prompt_resp = requests.post(\n",
        "        prompt_resp = await asyncio.to_thread(requests.post,\n"
    ),
    # img_resp = requests.post(...)
    (
        "        img_resp = requests.post(\n",
        "        img_resp = await asyncio.to_thread(requests.post,\n"
    ),
    # img_response = requests.get(...)
    (
        "                    img_response = requests.get(img_url, timeout=30)\n",
        "                    img_response = await asyncio.to_thread(requests.get, img_url, timeout=30)\n"
    ),
], add_import="import asyncio")

# ============ 3. handlers/search.py ============
patch_file("handlers/search.py", [
    (
        "    result = search_duckduckgo(query)\n",
        "    result = await asyncio.to_thread(search_duckduckgo, query)\n"
    ),
    (
        "        ai_result = smart_reply(message.from_user.id, f\"Ответь на вопрос: {query}\")\n",
        "        ai_result = await asyncio.to_thread(smart_reply, message.from_user.id, f\"Ответь на вопрос: {query}\")\n"
    ),
], add_import="import asyncio")

# ============ 4. handlers/file.py ============
patch_file("handlers/file.py", [
    (
        "        result = smart_reply(user_id, f\"Проанализируй текст и дай краткое резюме:\\n\\n{text[:3000]}\")\n",
        "        result = await asyncio.to_thread(smart_reply, user_id, f\"Проанализируй текст и дай краткое резюме:\\n\\n{text[:3000]}\")\n"
    ),
], add_import="import asyncio")

# ============ 5. database/db.py — дефолты backup_* ============
patch_file("database/db.py", [
    (
        "        default_settings = [\n"
        "            ('free_input_chars', '500'),\n"
        "            ('free_output_words', '50'),\n"
        "            ('premium_input_chars', '3000'),\n"
        "            ('premium_output_words', '300'),\n"
        "        ]\n",
        "        default_settings = [\n"
        "            ('free_input_chars', '500'),\n"
        "            ('free_output_words', '50'),\n"
        "            ('premium_input_chars', '3000'),\n"
        "            ('premium_output_words', '300'),\n"
        "            ('backup_db_freq', '60'),\n"
        "            ('backup_users_freq', '60'),\n"
        "            ('backup_time', '05:00'),\n"
        "        ]\n"
    ),
])

print("\n🎉 Готово. Проверь: git diff")
print("Потом: git add . && git commit -m 'fix: async to_thread, remove trigger_smart_backup, backup defaults' && git push")