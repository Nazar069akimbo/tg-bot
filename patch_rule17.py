import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "ai", "client.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

if "17. Если пользователь просит изменить имя" in content:
    print("INFO: правило 17 уже есть")
else:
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
        # fallback — перед "Отвечай ТОЛЬКО JSON."
        if 'Отвечай ТОЛЬКО JSON."""' in content:
            content = content.replace('Отвечай ТОЛЬКО JSON."""', rule + '\n\nОтвечай ТОЛЬКО JSON."""', 1)
            print("OK: правило 17 добавлено перед 'Отвечай ТОЛЬКО JSON'")
            added = True
    if not added:
        print("SKIP: не нашёл место для правила 17 — добавь вручную")

    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: ai/client.py")