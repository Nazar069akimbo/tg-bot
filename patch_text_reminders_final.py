import os, re

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "handlers", "text.py")

with open(PATH, "r", encoding="utf-8") as f:
    c = f.read()

orig = c

# 1. В handle_text — «отмена» в контексте активного состояния
if 'if text.strip().lower() in ("отмена", "передумал", "не хочу", "стоп", "cancel"):' not in c:
    anchor = '    # 5. ОТМЕНА\n    if text.strip() == "/cancel":'
    if anchor in c:
        new_block = '''    # 5. ОТМЕНА (в контексте активного состояния)
    if state and text.strip().lower() in ("отмена", "передумал", "не хочу", "стоп", "cancel"):
        helpers.user_pages.pop(user_id, None)
        await message.answer("✅ Отменено", reply_markup=helpers.main_menu(user_id))
        return

    # 5.1. /cancel
    if text.strip() == "/cancel":'''
        c = c.replace(anchor, new_block, 1)
        print("OK: отмена в контексте добавлена")
    else:
        print("SKIP: не нашёл блок # 5. ОТМЕНА")

# 2. waiting_reminder_clarification — шаблон + repeat (если ещё нет repeat)
if "repeat" not in c.split("waiting_reminder_clarification")[1][:2000] if "waiting_reminder_clarification" in c else True:
    # заменить блок waiting_reminder_clarification на новый с repeat
    pattern = re.compile(
        r'    # 2\.5\. УТОЧНЕНИЕ НАПОМИНАНИЯ\n    if state_name == "waiting_reminder_clarification":.*?(?=\n    # 3\. АДМИН-ВВОД)',
        re.DOTALL
    )
    new_block = '''    # 2.5. УТОЧНЕНИЕ НАПОМИНАНИЯ
    if state_name == "waiting_reminder_clarification":
        pending = state
        r_text = (pending.get("text") or "").strip()
        r_time = (pending.get("time") or "").strip()
        r_date = (pending.get("date") or "").strip()
        r_repeat = (pending.get("repeat") or "once").strip()
        r_interval = pending.get("repeat_interval") or 0

        # попытаться распознать повтор из текста
        t_low = text.strip().lower()
        if "каждый час" in t_low or "каждый час" in r_text.lower():
            r_repeat = "hourly"
        elif "каждый день" in t_low or "ежедневно" in t_low:
            r_repeat = "daily"
        elif "каждые" in t_low and "мин" in t_low:
            m = re.search(r'каждые\\s+(\\d+)\\s*мин', t_low)
            if m:
                r_repeat = "interval"
                r_interval = int(m.group(1))

        # если текста нет — юзер, вероятно, написал текст
        if not r_text:
            r_text = text.strip()
        # попробовать установить, если есть текст и время
        if r_text and r_time:
            full_time = helpers.build_reminder_time(r_date, r_time)
            if full_time:
                add_reminder(user_id, r_text, full_time.isoformat())
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"⏰ <b>Напоминание установлено!</b>\\n\\n📝 {r_text}\\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")
                return
        # иначе — обновить состояние и переспросить
        helpers.user_pages[user_id] = {"state": "waiting_reminder_clarification", "text": r_text, "time": r_time, "date": r_date, "repeat": r_repeat, "repeat_interval": r_interval}
        await message.answer("❓ Уточни: что и когда напомнить?")
        return

'''
    new_c, n = pattern.subn(new_block, c)
    if n > 0:
        c = new_c
        print("OK: waiting_reminder_clarification обновлён (repeat)")
    else:
        print("SKIP: не нашёл блок waiting_reminder_clarification")

# 3. В set_reminder — сохранять repeat
if "r_repeat = (result.get(\"repeat\") or \"once\")" not in c:
    old_rem = '''        if r_text and r_time:
            full_time = helpers.build_reminder_time(r_date, r_time)
            if full_time:
                add_reminder(user_id, r_text, full_time.isoformat())
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"⏰ <b>Напоминание установлено!</b>\\n\\n📝 {r_text}\\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")
                return'''
    new_rem = '''        r_repeat = (result.get("repeat") or "once").strip()
        r_interval = result.get("repeat_interval") or 0
        if r_text and r_time:
            full_time = helpers.build_reminder_time(r_date, r_time)
            if full_time:
                add_reminder(user_id, r_text, full_time.isoformat())
                try:
                    from database.db import db_connection
                    with db_connection() as conn:
                        cur = conn.cursor()
                        cur.execute("UPDATE reminders SET repeat = ?, repeat_interval = ? WHERE user_id = ? AND text = ? AND time = ?",
                                    (r_repeat, r_interval, user_id, r_text, full_time.isoformat()))
                except Exception:
                    pass
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"⏰ <b>Напоминание установлено!</b>\\n\\n📝 {r_text}\\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")
                return'''
    if old_rem in c:
        c = c.replace(old_rem, new_rem, 1)
        print("OK: set_reminder -> repeat сохраняется")
    else:
        print("SKIP: не нашёл блок set_reminder")

if c != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(c)
    print("SAVED: handlers/text.py")
else:
    print("NOCHANGE")

try:
    os.remove(os.path.abspath(__file__))
    print("OK: скрипт удалён")
except Exception:
    pass

print("\nDONE. Check: python -m py_compile handlers\\text.py bot.py")