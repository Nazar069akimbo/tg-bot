import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "handlers", "image.py")

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

orig = content

# Найти блок с водяным знаком и заменить
old = '''        # Водяной знак (проверяем no_watermark)
        try:
            img = Image.open(BytesIO(img_data)).convert("RGBA")
            draw = ImageDraw.Draw(img)
            
            no_wm = await asyncio.to_thread(has_no_watermark, user_id)
            
            if no_wm:
                font_size = 10
                text_wm = "Vertex"
            else:
                font_size = 40
                text_wm = "Vertex (Купи Premium)"

            try: font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
            except: font = ImageFont.load_default()
                
            draw.text((10, 10), text_wm, font=font, fill=(255, 255, 255, 200))
            
            output = BytesIO()
            img.convert("RGB").save(output, format='PNG')
            output.seek(0)
            img_data = output.getvalue()
        except Exception as e: logger.warning(f"⚠️ [{user_id}] Водяной знак: {e}")'''

new = '''        # Водяной знак (проверяем no_watermark)
        no_wm = await asyncio.to_thread(has_no_watermark, user_id)
        if not no_wm:
            try:
                img = Image.open(BytesIO(img_data)).convert("RGBA")
                draw = ImageDraw.Draw(img)
                
                font_size = 40
                text_wm = "Vertex (Купи Premium)"

                try: font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
                except: font = ImageFont.load_default()
                    
                draw.text((10, 10), text_wm, font=font, fill=(255, 255, 255, 200))
                
                output = BytesIO()
                img.convert("RGB").save(output, format='PNG')
                output.seek(0)
                img_data = output.getvalue()
            except Exception as e: logger.warning(f"⚠️ [{user_id}] Водяной знак: {e}")'''

if old in content:
    content = content.replace(old, new, 1)
    print("OK: водяной знак — только если не no_wm")
else:
    print("SKIP: блок водяного знака не найден (возможно, уже другой)")

# Если остался старый вариант с has_no_watermark (без to_thread)
if old not in content and "no_wm = has_no_watermark(user_id)" in content:
    content = content.replace("no_wm = has_no_watermark(user_id)", "no_wm = await asyncio.to_thread(has_no_watermark, user_id)")
    print("OK: has_no_watermark -> to_thread")

if content != orig:
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("SAVED: handlers/image.py")
else:
    print("NOCHANGE: handlers/image.py")

print("\nDONE. Check: python -m py_compile handlers\\image.py")
print("Then: git add . && git commit -m 'fix: no watermark at all for no_wm' && git push")