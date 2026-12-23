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

# ============ 1. database/db.py — max_uses=0 (безлимит), days=0 (бессрочно) ============
patch("database/db.py", [
    # use_promocode: max_uses=0 -> безлимит
    ('    if promo[\'used\'] >= promo[\'max_uses\']: return False, "❌ Промокод использован"',
     '    if promo[\'max_uses\'] > 0 and promo[\'used\'] >= promo[\'max_uses\']: return False, "❌ Промокод использован"'),
    # create_promocode: days=0 -> None (бессрочно)
    ('    expires = (datetime.now() + timedelta(days=days)).isoformat()',
     '    expires = (datetime.now() + timedelta(days=days)).isoformat() if days > 0 else None'),
], "db.py: max_uses=0 / days=0 = бесконечно")

# ============ 2. handlers/admin/menu.py — подсказка про 4 поля ============
patch("handlers/admin/menu.py", [
    ('        [InlineKeyboardButton(text="➕ Создать (КОД | токены | дни)", callback_data="a_create_promo")]',
     '        [InlineKeyboardButton(text="➕ Создать (КОД | токены | дни | макс_вводов)", callback_data="a_create_promo")]'),
    ('    await safe_edit(callback, "🎫 Введи: <code>КОД | токены | дни</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_promocodes", "🔙 Отмена")]]))',
     '    await safe_edit(callback, "🎫 Введи: <code>КОД | токены | дни | макс_вводов</code>\\n\\n<i>0 = бесконечно</i>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_promocodes", "🔙 Отмена")]]))'),
], "admin/menu.py: подсказка 4 поля")

# ============ 3. handlers/text.py — waiting_promo_code: 4 поля ============
patch("handlers/text.py", [
    ('''            try:
                parts = [p.strip() for p in text.split("|")]
                create_promocode(parts[0].upper(), int(parts[1]), 100, int(parts[2]) if len(parts) > 2 else 30)
                await message.answer("✅ Промокод создан!", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}", reply_markup=helpers.admin_kb())''',
     '''            try:
                parts = [p.strip() for p in text.split("|")]
                code = parts[0].upper()
                tokens = int(parts[1])
                days = int(parts[2]) if len(parts) > 2 and parts[2] else 30
                max_uses = int(parts[3]) if len(parts) > 3 and parts[3] else 0
                create_promocode(code, tokens, max_uses, days)
                await message.answer(f"✅ Промокод <code>{code}</code> создан!\\nТокены: {tokens}, дней: {days if days > 0 else '∞'}, вводов: {max_uses if max_uses > 0 else '∞'}", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}\\n\\nФормат: <code>КОД | токены | дни | макс_вводов</code>", reply_markup=helpers.admin_kb())'''),
], "text.py: waiting_promo_code 4 поля")

# ============ 4. handlers/bonus.py — кнопка отключить уведомления ============
patch("handlers/bonus.py", [
    ('    rows.append([InlineKeyboardButton(text="🏆 Мои ачивки", callback_data="my_achievements")])',
     '    rows.append([InlineKeyboardButton(text="🏆 Мои ачивки", callback_data="my_achievements")])\n    notify_on = get_setting(f"bonus_notify_{user_id}") != "no"\n    rows.append([InlineKeyboardButton(text="🔕 Отключить напоминания" if notify_on else "🔔 Включить напоминания", callback_data="toggle_bonus_notify")])'),
    ('def bonus_menu_kb(streak: int, claimed_today: bool):',
     'def bonus_menu_kb(streak: int, claimed_today: bool, user_id: int = 0):'),
    ('    return InlineKeyboardMarkup(inline_keyboard=rows)',
     '    return InlineKeyboardMarkup(inline_keyboard=rows)\n\n\n@router.callback_query(F.data == "toggle_bonus_notify")\nasync def toggle_bonus_notify_cb(callback: types.CallbackQuery):\n    user_id = callback.from_user.id\n    cur = get_setting(f"bonus_notify_{user_id}")\n    new = "no" if cur != "no" else "yes"\n    set_setting(f"bonus_notify_{user_id}", new)\n    await helpers.safe_answer(callback, "🔕 Напоминания отключены" if new == "no" else "🔔 Напоминания включены", show_alert=True)\n    await show_bonus(callback.message, user_id)'),
], "bonus.py: кнопка отключить напоминания")

# ============ 5. handlers/bonus.py — передать user_id в bonus_menu_kb ============
patch("handlers/bonus.py", [
    ('    try:\n        await message.edit_text(text, reply_markup=bonus_menu_kb(streak, claimed_today))\n    except Exception:\n        await message.answer(text, reply_markup=bonus_menu_kb(streak, claimed_today))',
     '    kb = bonus_menu_kb(streak, claimed_today, user_id)\n    try:\n        await message.edit_text(text, reply_markup=kb)\n    except Exception:\n        await message.answer(text, reply_markup=kb)'),
    ('    await callback.message.edit_text(text, reply_markup=bonus_menu_kb(streak, True))',
     '    await callback.message.edit_text(text, reply_markup=bonus_menu_kb(streak, True, user_id))'),
], "bonus.py: user_id в bonus_menu_kb")

# ============ 6. bot.py — воркер напоминаний о бонусе ============
PATH_BOT = os.path.join(BASE, "bot.py")
with open(PATH_BOT, "r", encoding="utf-8") as f:
    content = f.read()

if "bonus_reminder_worker" not in content:
    # добавить воркер перед main
    worker_code = '''
async def bonus_reminder_worker():
    """Раз в день в 10:00 напоминает тем, кто не забрал бонус и не отключил уведомления."""
    while True:
        try:
            now = datetime.now()
            if now.hour == 10 and now.minute == 0:
                from database.db import get_all_active_user_ids, get_streak_info, get_setting
                users = get_all_active_user_ids()
                sent = 0
                for uid in users:
                    try:
                        if get_setting(f"bonus_notify_{uid}") == "no":
                            continue
                        streak, last_date, claimed = get_streak_info(uid)
                        if claimed:
                            continue
                        amount = min(5 + (streak // 7) * 5, 50) if streak else 5
                        await bot.send_message(
                            uid,
                            f"🎁 <b>Забери свой бонус!</b>\\n\\n🔥 Streak: <b>{streak}</b> дн.\\n📦 Сегодня: <b>+{amount} токенов</b>",
                            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
                                types.InlineKeyboardButton(text="🎁 Забрать", callback_data="daily_bonus")
                            ]])
                        )
                        sent += 1
                        await asyncio.sleep(0.05)
                    except Exception:
                        pass
                if sent:
                    logger.info(f"🎁 Напоминания о бонусе отправлены: {sent}")
        except Exception as e:
            logger.error(f"❌ Ошибка воркера бонусов: {e}")
        await asyncio.sleep(60)

'''
    content = content.replace("async def main():", worker_code + "async def main():", 1)
    # запустить воркер в main
    content = content.replace(
        "    asyncio.create_task(reminder_worker())\n    asyncio.create_task(subscription_worker())",
        "    asyncio.create_task(reminder_worker())\n    asyncio.create_task(subscription_worker())\n    asyncio.create_task(bonus_reminder_worker())",
        1
    )
    with open(PATH_BOT, "w", encoding="utf-8") as f:
        f.write(content)
    print("✅ bot.py: bonus_reminder_worker добавлен")
else:
    print("ℹ️ bot.py: bonus_reminder_worker уже есть")

print("\nDONE. Check: python -m py_compile database\\db.py handlers\\admin\\menu.py handlers\\text.py handlers\\bonus.py bot.py")