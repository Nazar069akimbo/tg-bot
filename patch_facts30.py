import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "ai", "client.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content

# 1. Заменить facts[-15:] -> facts[-30:]
if "facts[-30:]" in content:
    print("INFO: facts[-30:] уже есть")
else:
    if "facts[-15:]" in content:
        content = content.replace("facts[-15:]", "facts[-30:]", 1)
        print("OK: facts[-15:] -> facts[-30:]")
    else:
        print("SKIP: facts[-15:] не найден")

# 2. Добавить правило 17 (если нет)
if "17. Если пользователь просит изменить имя" not in content:
    rule = '\n17. Если пользователь просит изменить имя (например, «меня зовут Илья», «смени имя на Илья», «зови меня Илья») — верни action="change_name", поле "name" = новое имя, и "reply" = живой ответ (например, «Ок, теперь ты Илья! 😊»).'
    anchors = [
        '16. Если пользователь рассказывает о себе факт',
        '15. Если пользователь отвечает «да»',
        '13. Соблюдай грамматику русского языка',
        '7a. ',
    ]
    added = False
    for a in anchors:
        if a in content:
            idx = content.find(a)
            end = content.find('\n', idx)
            if end == -1:
                content += rule
            else:
                content = content[:end] + rule + content[end:]
            print(f"OK: правило 17 добавлено после: {a[:40]!r}")
            added = True
            break
    if not added:
        if 'Отвечай ТОЛЬКО JSON."""' in content:
            content = content.replace('Отвечай ТОЛЬКО JSON."""', rule + '\n\nОтвечай ТОЛЬКО JSON."""', 1)
            print("OK: правило 17 добавлено перед 'Отвечай ТОЛЬКО JSON'")
        else:
            print("SKIP: не нашёл место для правила 17")
else:
    print("INFO: правило 17 уже есть")

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: ai/client.py")
else:
    print("NOCHANGE: ai/client.py")

print("\nDONE. Check: python -m py_compile ai\\client.py")