import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "handlers", "image.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

if "clean_data = img_data" in content:
    print("INFO: clean_data = img_data уже есть")
else:
    old = "        # Водяной знак (проверяем no_watermark)\n"
    new = "        clean_data = img_data\n        # Водяной знак (проверяем no_watermark)\n"
    if old in content:
        content = content.replace(old, new, 1)
        print("OK: clean_data = img_data добавлена")
    else:
        # альтернатива — перед no_wm
        old2 = "        no_wm = await asyncio.to_thread(has_no_watermark, user_id)\n"
        new2 = "        clean_data = img_data\n        no_wm = await asyncio.to_thread(has_no_watermark, user_id)\n"
        if old2 in content:
            content = content.replace(old2, new2, 1)
            print("OK: clean_data = img_data добавлена (альтернатива)")
        else:
            print("SKIP: не найден фрагмент для вставки clean_data")
            exit(1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(content)
print("SAVED: handlers/image.py")