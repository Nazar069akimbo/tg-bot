from aiogram import Router, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import *
from . import helpers
import logging

router = Router()
logger = logging.getLogger(__name__)


@router.callback_query(F.data == "referral")
async def referral_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    count = get_referral_count(user_id)
    link = f"https://t.me/Vertex1bot?start={user_id}"
    text = (
        "👥 <b>Рефералы</b>\n\n"
        f"👤 Приглашено: <b>{count}</b>\n"
        f"🎁 Бонус: <b>+20 токенов</b> за друга\n\n"
        f"🔗 Твоя ссылка:\n<code>{link}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Мои рефералы", callback_data="referral_list")],
        [InlineKeyboardButton(text="📤 Поделиться", url=f"https://t.me/share/url?url={link}&text=🤖 Vertex AI!")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "referral_list")
async def referral_list_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    refs = get_referrals_list(user_id)
    if not refs:
        text = "👥 <b>Мои рефералы</b>\n\nПока никого нет.\nПригласи друга — получишь +20 токенов!"
    else:
        text = "👥 <b>Мои рефералы</b>\n\n"
        for r in refs:
            name = r.get('name') or r.get('username') or str(r['referred_id'])
            text += f"• {name} (<code>{r['referred_id']}</code>)\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Назад", callback_data="referral")]])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)