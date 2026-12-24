import os
import base64
import logging
import asyncio
from openai import OpenAI
from aiogram import Router, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import (get_user, get_tokens, spend_tokens, increment_counter,
                          get_setting, set_setting, log_model_usage)
from . import helpers

router = Router()
logger = logging.getLogger(__name__)

VISION_MODEL = "gpt-4.1-nano"
VISION_COST_TOKENS = 10
VISION_DAILY_LIMIT = {"basic": 2, "premium": 5, "premium_plus": 10}

ADMIN_EMAIL = "mychannell069@gmail.com"


def _get_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        return OpenAI(api_key=api_key, base_url="https://openai.bothub.chat/v1")
    except Exception as e:
        logger.error(f"❌ OpenAI client: {e}")
        return None


def _today_key(user_id):
    from datetime import datetime
    return f"vision_used_{user_id}_{datetime.now().date().isoformat()}"


def _get_used_today(user_id):
    try:
        val = get_setting(_today_key(user_id))
        return int(val) if val else 0
    except Exception:
        return 0


def _inc_used_today(user_id):
    try:
        cur = _get_used_today(user_id)
        set_setting(_today_key(user_id), str(cur + 1))
    except Exception:
        pass


def _daily_limit(user_id):
    try:
        u = get_user(user_id)
        plan = dict(u).get("plan", "basic") if u else "basic"
        return VISION_DAILY_LIMIT.get(plan, VISION_DAILY_LIMIT["basic"])
    except Exception:
        return VISION_DAILY_LIMIT["basic"]


async def _recognize(image_bytes, question):
    client = _get_client()
    if not client:
        return "⚠️ Сервис недоступен. Напиши админу: " + ADMIN_EMAIL
    try:
        b64 = base64.b64encode(image_bytes).decode()
        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": question or "Опиши это изображение кратко."},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
            ]
        }]
        resp = await asyncio.to_thread(
            client.chat.completions.create,
            model=VISION_MODEL,
            messages=messages,
            max_tokens=500,
        )
        return (resp.choices[0].message.content or "").strip() or "Не смог распознать."
    except Exception as e:
        logger.error(f"❌ vision: {e}")
        return f"❌ Ошибка распознавания: {str(e)[:150]}"


@router.message(F.photo)
async def handle_photo(message: types.Message):
    user_id = message.from_user.id

    u = get_user(user_id)
    if u:
        u_dict = dict(u)
        if u_dict.get("is_blocked"):
            await message.answer("⛔ Вы забанены. Доступна только поддержка (/support).")
            return
        if u_dict.get("is_soft_blocked"):
            await message.answer("🔇 Вы ограничены (Репорт). Доступна только поддержка (/support).")
            return

    limit = _daily_limit(user_id)
    used = _get_used_today(user_id)
    if used >= limit:
        await message.answer(
            f"❌ Лимит распознаваний на сегодня: <b>{limit}</b>.\n"
            f"💎 Купи Premium для большего лимита: /credits"
        )
        return

    balance = get_tokens(user_id)
    if balance < VISION_COST_TOKENS:
        await message.answer(
            f"❌ Не хватает токенов: нужно <b>{VISION_COST_TOKENS}</b>, у тебя <b>{balance}</b>.\n"
            f"💎 Пополни: /credits"
        )
        return

    photo = message.photo[-1]
    status = await message.answer("🔍 Распознаю изображение...")
    try:
        file = await message.bot.get_file(photo.file_id)
        file_bytes = await message.bot.download_file(file.file_path)
        image_bytes = file_bytes.read()
    except Exception as e:
        logger.error(f"❌ download: {e}")
        await status.edit_text("❌ Не удалось скачать изображение.")
        return

    question = (message.caption or "").strip() or "Опиши это изображение кратко."

    answer = await _recognize(image_bytes, question)

    if answer.startswith("❌") or answer.startswith("⚠️"):
        await status.edit_text(answer)
        return

    await asyncio.to_thread(spend_tokens, user_id, VISION_COST_TOKENS)
    await asyncio.to_thread(_inc_used_today, user_id)
    try:
        await asyncio.to_thread(log_model_usage, user_id, VISION_MODEL, VISION_COST_TOKENS)
        await asyncio.to_thread(increment_counter, user_id, "images_total")
    except Exception:
        pass

    safe_answer = answer.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    await status.edit_text(
        f"🔍 <b>Распознавание</b>\n\n{safe_answer}\n\n"
        f"💰 -{VISION_COST_TOKENS} токенов • 🤖 {VISION_MODEL}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")
        ]])
    )

    try:
        from backup import trigger_smart_backup
        trigger_smart_backup()
    except Exception:
        pass