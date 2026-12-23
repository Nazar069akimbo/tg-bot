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

# 1. ai/client.py — action change_name + поле name + правило 17
patch("ai/client.py", [
    ('"tariff_name": "Старт | Базовый | Выгодный | Профи | Максимум | Premium | Premium+"',
     '"tariff_name": "Старт | Базовый | Выгодный | Профи | Максимум | Premium | Premium+",\n  "name": "новое имя (для change_name)"'),
    ('"action": "reply | generate_image | set_reminder | cancel_reminder | delete_reminder | delete_all_reminders | list_reminders | search_web | remember | show_profile | show_balance | show_referral | show_prices | show_credits | show_help | buy_tariff"',
     '"action": "reply | generate_image | set_reminder | cancel_reminder | delete_reminder | delete_all_reminders | list_reminders | search_web | remember | change_name | show_profile | show_balance | show_referral | show_prices | show_credits | show_help | buy_tariff"'),
    ('16. Если пользователь рассказывает о себе факт (например, «я летал на Мальдивы», «люблю кофе», «работаю программистом») — верни action="remember", поле "fact" = краткая запись (например, «летал на Мальдивы», «любит кофе»), и "reply" = живой ответ (например, «Круто! Запомнил 😊»). НЕ пиши факт в reply — только в поле fact.',
     '16. Если пользователь рассказывает о себе факт (например, «я летал на Мальдивы», «люблю кофе», «работаю программистом») — верни action="remember", поле "fact" = краткая запись (например, «летал на Мальдивы», «любит кофе»), и "reply" = живой ответ (например, «Круто! Запомнил 😊»). НЕ пиши факт в reply — только в поле fact.\n17. Если пользователь просит изменить имя (например, «меня зовут Илья», «смени имя на Илья», «зови меня Илья») — верни action="change_name", поле "name" = новое имя, и "reply" = живой ответ (например, «Ок, теперь ты Илья! 😊»).'),
], "ai/client.py: change_name + правило 17")

# 2. handlers/text.py — обработка change_name
patch("handlers/text.py", [
    ('    if action == "remember":',
     '''    if action == "change_name":
        new_name = (result.get("name") or "").strip()
        if new_name:
            from utils.user_storage import set_user_name
            await asyncio.to_thread(set_user_name, user_id, new_name[:50])
            await message.answer(result.get("reply", f"Ок, теперь ты {new_name}! 😊"))
        else:
            await message.answer("❌ Не понял новое имя. Попробуй: «меня зовут Илья»")
        return

    if action == "remember":'''),
], "handlers/text.py: обработка change_name")

print("\nDONE. Check: python -m py_compile ai\\client.py handlers\\text.py")