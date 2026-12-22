import asyncio
from aiogram import Router, types, F
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from database.db import *
from . import helpers
import logging, requests, os, base64
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

router = Router()
logger = logging.getLogger(__name__)

API_KEY = os.getenv('OPENAI_API_KEY')
PROMPT_MODEL = "gpt-4.1-nano"

async def generate_image(message: types.Message, prompt=None, user_id: int = None):
    if user_id is None:
        user_id = message.from_user.id
    if not prompt:
        prompt = message.text

    # Умный бэкап отключён (см. smart_backup_worker по расписанию)

    ask_model = (await asyncio.to_thread(get_setting, f"ask_image_model_{user_id}")) != "no"

    if ask_model:
        user = await asyncio.to_thread(get_user, user_id)
        plan = dict(user).get("plan", "basic") if user else "basic"
        balance = await asyncio.to_thread(get_tokens, user_id)
        current_model = (await asyncio.to_thread(get_model_setting, "image_generate")) or "flux-schnell"

        await message.answer(
            f"🎨 Выбери модель:",
            reply_markup=helpers.model_choice_kb("image_generate", current_model, plan, balance)
        )
        helpers.user_pages[user_id] = {"state": "waiting_image_model", "pending_prompt": prompt}
        return

    current_model = (await asyncio.to_thread(get_model_setting, "image_generate")) or "flux-schnell"
    image_cost = helpers.MODEL_COSTS.get(current_model, 10)

    if not helpers.can_use_model(user_id, current_model):
        await message.answer(f"🔒 Модель <b>{helpers.MODEL_NAMES.get(current_model)}</b> недоступна.\n\n💎 Оформи: /credits")
        return

    balance = get_tokens(user_id)
    if balance < image_cost:
        await message.answer(f"❌ Не хватает токенов: нужно <b>{image_cost}</b>, у тебя <b>{balance}</b>.\n\n💎 Пополни: /credits")
        return
    await asyncio.to_thread(spend_tokens, user_id, image_cost)

    try:
        from database.db import log_model_usage
        await asyncio.to_thread(log_model_usage, user_id, current_model, image_cost)
    except: pass

    if not API_KEY: return await message.answer("❌ API ключ не настроен")

    status_msg = await message.answer("🎨 Рисую картинку...")

    try:
        prompt_resp = await asyncio.to_thread(requests.post,
            "https://openai.bothub.chat/v1/chat/completions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={
                "model": PROMPT_MODEL,
                "messages": [
                    {"role": "system", "content": "Create detailed English prompt for image generation. Only the prompt!"},
                    {"role": "user", "content": f"Prompt for: {prompt}"}
                ],
                "max_tokens": 200
            },
            timeout=30
        )
        enhanced = prompt
        if prompt_resp.status_code == 200:
            try: enhanced = prompt_resp.json()['choices'][0]['message']['content'].strip('"')
            except: enhanced = prompt

        img_resp = await asyncio.to_thread(requests.post,
            "https://bothub.chat/api/v2/replicate/v1/images/generations",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={
                "model": current_model,
                "input": {"prompt": enhanced, "aspect_ratio": "1:1", "output_format": "webp"},
                "bothub": {"include_usage": True, "return_base64": False}
            },
            timeout=120
        )

        img_data = None
        if img_resp.status_code == 200:
            result = img_resp.json()
            img_url = result.get('url')
            if isinstance(img_url, list): img_url = img_url[0]
            if img_url:
                try:
                    img_response = await asyncio.to_thread(requests.get, img_url, timeout=30)
                    if img_response.status_code == 200 and len(img_response.content) > 1000:
                        img_data = img_response.content
                except Exception as e: logger.error(f"❌ [{user_id}] Скачивание: {e}")

        if not img_data:
            err_text = "Неизвестная ошибка"
            try:
                data = img_resp.json()
                if isinstance(data.get('error'), dict): err_text = data['error'].get('message', str(data['error']))
                elif data.get('detail'): err_text = str(data['detail'])
                elif data.get('message'): err_text = str(data['message'])
                else: err_text = f"HTTP {img_resp.status_code}"
            except: err_text = f"HTTP {img_resp.status_code}"
            err_text = str(err_text)[:300].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            await status_msg.edit_text(f"❌ Ошибка генерации ({img_resp.status_code})\n\nМодель: {current_model}\nОтвет: {err_text}")
            return

        clean_data = img_data
        # Водяной знак (проверяем no_watermark)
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
            except Exception as e: logger.warning(f"⚠️ [{user_id}] Водяной знак: {e}")

        image_id = None
        try:
            image_id, session_id = await asyncio.to_thread(save_image_to_history, user_id=user_id, prompt=prompt, enhanced_prompt=enhanced, model=current_model, image_data=img_data, image_data_clean=base64.b64encode(clean_data).decode("utf-8"))
            try:
                from utils.user_storage import save_user_image, update_meta
                save_user_image(user_id, image_id, img_data)
                update_meta(user_id, last_topics=[prompt[:50]])
            except: pass
        except: pass

        try:
            from database.db import increment_counter
            await asyncio.to_thread(increment_counter, user_id, "images_total")
        except: pass

        keyboard_rows = []
        if not await asyncio.to_thread(has_no_watermark, user_id):
            keyboard_rows.append([InlineKeyboardButton(text="✨ Убрать водяной знак (10 токенов)", callback_data="buy_no_watermark")])
            keyboard_rows.append([InlineKeyboardButton(text="💎 Купить Premium (без знака)", callback_data="subscription")])
        keyboard_rows.append([InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        safe_prompt = prompt[:50].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        await message.answer_photo(
            BufferedInputFile(file=img_data, filename="image.png"),
            caption=f"🖼️ <b>Твоя картинка</b>\n📝 {safe_prompt}\n🤖 {helpers.MODEL_NAMES.get(current_model, current_model)}\n💰 -{image_cost} токенов",
            reply_markup=keyboard
        )
        await status_msg.delete()

        try:
            from .bonus import notify_achievements
            await notify_achievements(message.bot, user_id)
        except: pass

    except Exception as e:
        logger.error(f"❌ [{user_id}] Ошибка: {e}", exc_info=True)
        try: await status_msg.edit_text(f"❌ Ошибка: {str(e)[:200]}")
        except: pass

@router.callback_query(F.data == "buy_no_watermark")
async def buy_no_watermark_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if has_no_watermark(user_id):
        await helpers.safe_answer(callback, "✅ У тебя уже нет водяного знака!", show_alert=True)
        return
        
    if get_tokens(user_id) < 10:
        await helpers.safe_answer(callback, "❌ Не хватает токенов (нужно 10).", show_alert=True)
        return
        
    await asyncio.to_thread(spend_tokens, user_id, 10)
    from database.db import get_last_clean_image
    clean = await asyncio.to_thread(get_last_clean_image, user_id)
    if clean:
        await callback.message.answer_photo(
            BufferedInputFile(file=clean, filename="image_clean.png"),
            caption="✅ Вот твоя картинка без водяного знака!"
        )
    else:
        await helpers.safe_answer(callback, "❌ Не нашёл картинку для переотправки.", show_alert=True)
        return
    await helpers.safe_answer(callback, "✅ Водяной знак убран (разово)!", show_alert=True)

@router.callback_query(F.data == "back_to_main")
async def back_main_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    name = helpers.get_user_name(user_id) or "друг"
    safe_name = str(name).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = f"✨ <b>Vertex</b>\n\n👋 Привет, <b>{safe_name}</b>!\n\n📧 Проблемы? Пиши: mychannell069@gmail.com"
    try: await callback.message.edit_text(text, reply_markup=helpers.main_menu())
    except: await callback.message.answer(text, reply_markup=helpers.main_menu())
    await helpers.safe_answer(callback)
