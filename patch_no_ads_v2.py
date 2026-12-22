import os, re

BASE = os.path.dirname(os.path.abspath(__file__))

# 1. ai/client.py — убрать prices_context из промпта, добавить правило
PATH = os.path.join(BASE, "ai", "client.py")
with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content

# 1a. Убрать блок "АКТУАЛЬНЫЕ ЦЕНЫ БОТА" из system_prompt
old_block = '''АКТУАЛЬНЫЕ ЦЕНЫ БОТА (отвечай только этими значениями!):
{prices_context if prices_context else "(нет данных)"}
'''
new_block = '''ЦЕНЫ: не пиши цифры в ответе. Если юзер спрашивает о ценах — верни action="show_prices" (бот сам покажет). Если хочет купить — action="show_credits" или action="buy_tariff".
'''
if old_block in content:
    content = content.replace(old_block, new_block, 1)
    print("OK: prices_context убран из промпта (заменён на правило)")
else:
    print("SKIP: блок АКТУАЛЬНЫЕ ЦЕНЫ БОТА не найден")

# 1b. Усилить правило 7a
old_7a = '7a. НЕ упоминай цены, тарифы, пакеты токенов, подписки и «купи токены» в ответах, если пользователь НЕ спросил об этом явно. Обычный ответ — без рекламы.'
new_7a = '7a. КАТЕГОРИЧЕСКИ НЕ упоминай цены, тарифы, пакеты токенов, подписки, «купи токены», «₽», «токенов» в тексте reply. Если юзер спрашивает о ценах — верни action="show_prices". Если хочет купить — action="show_credits" или action="buy_tariff". В reply — только живой ответ без цифр и рекламы.'
if old_7a in content:
    content = content.replace(old_7a, new_7a, 1)
    print("OK: правило 7a усилено")
else:
    # если 7a нет — добавить после 7
    old_7 = '7. Вопросы о цене, подписке, тарифах → отвечай ТОЧНЫМИ цифрами из «АКТУАЛЬНЫЕ ЦЕНЫ БОТА». НЕ выдумывай.'
    new_7 = '7. Вопросы о цене, подписке, тарифах → верни action="show_prices" (бот сам покажет). НЕ пиши цифры в reply.\n7a. КАТЕГОРИЧЕСКИ НЕ упоминай цены, тарифы, пакеты токенов, подписки, «купи токены», «₽», «токенов» в тексте reply. Если юзер спрашивает о ценах — верни action="show_prices". Если хочет купить — action="show_credits" или action="buy_tariff". В reply — только живой ответ без цифр и рекламы.'
    if old_7 in content:
        content = content.replace(old_7, new_7, 1)
        print("OK: правило 7 + 7a добавлены")
    else:
        print("SKIP: правило 7 не найдено")

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: ai/client.py")
else:
    print("NOCHANGE: ai/client.py")

# 2. handlers/text.py — пост-обработка reply (вырезать рекламу)
PATH2 = os.path.join(BASE, "handlers", "text.py")
with open(PATH2, "r", encoding="utf-8") as f:
    content2 = f.read()

orig2 = content2

# Найти блок "if action == "reply":" и добавить пост-обработку
old_reply = '''    if action == "reply":
        await message.answer(result.get("reply", "Не понял."))'''
new_reply = '''    if action == "reply":
        reply_text = result.get("reply", "Не понял.")
        # Пост-обработка: вырезать рекламу цен/токенов
        import re as _re
        if _re.search(r'(токен|₽|руб|тариф|пакет|подписк|Premium|премиум)', reply_text, _re.IGNORECASE):
            # заменить на нейтральное
            reply_text = _re.sub(r'[^.!?]*?(токен|₽|руб|тариф|пакет|подписк|Premium|премиум)[^.!?]*?[.!?]?', '', reply_text, flags=_re.IGNORECASE).strip()
            if not reply_text:
                reply_text = "Готово! Если нужны цены — /prices"
        await message.answer(reply_text)'''
if old_reply in content2:
    content2 = content2.replace(old_reply, new_reply, 1)
    print("OK: post-processing reply (вырезать рекламу)")
else:
    print("SKIP: блок if action == reply не найден")

if content2 != orig2:
    with open(PATH2, "w", encoding="utf-8") as f:
        f.write(content2)
    print("SAVED: handlers/text.py")
else:
    print("NOCHANGE: handlers/text.py")

print("\nDONE. Check: python -m py_compile ai\\client.py handlers\\text.py")
print("Then: git add . && git commit -m 'fix: no ads in reply (remove prices from prompt + post-process)' && git push")