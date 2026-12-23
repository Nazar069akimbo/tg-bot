from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import (claim_daily_bonus, get_streak_info,
                          check_and_unlock_achievements, get_achievements,
                          achievements_list, get_tokens, add_tokens,
                          get_setting, set_setting)
from . import helpers
import logging

router = Router()
logger = logging.getLogger(__name__)


ACHIEVEMENT_REWARDS = {
    "first_step": 10,
    "week_active": 50,
    "month_active": 200,
    "artist_10": 30,
    "artist_100": 200,
    "artist_500": 1000,
    "talker_50": 50,
    "referrer_3": 100,
    "referrer_10": 500,
    "rich_1000": 0,
}


def _save_bonus_to_folder(user_id, streak, last_claim_date):
    try:
        from utils.user_storage import save_user_bonus
        save_user_bonus(user_id, streak, last_claim_date)
    except Exception as e:
        logger.warning(f"⚠️ save_user_bonus: {e}")


def _save_achievements_to_folder(user_id):
    try:
        from database.db import get_achievements
        from utils.user_storage import save_user_achievements
        ach = get_achievements(user_id)
        save_user_achievements(user_id, ach)
    except Exception as e:
        logger.warning(f"⚠️ save_user_achievements: {e}")


def bonus_menu_kb(streak: int, claimed_today: bool, user_id: int = 0):
    rows = []
    if claimed_today:
        rows.append([InlineKeyboardButton(text="✅ Уже забрал сегодня", callback_data="noop")])
        rows.append([InlineKeyboardButton(text=f"🔥 Streak: {streak} дн.", callback_data="noop")])
    else:
        amount = min(5 + (streak // 7) * 5, 50) if streak else 5
        rows.append([InlineKeyboardButton(text=f"🎁 Забрать +{amount} токенов", callback_data="claim_bonus")])
    rows.append([InlineKeyboardButton(text="🏆 Мои ачивки", callback_data="my_achievements")])
    notify_on = get_setting(f"bonus_notify_{user_id}") != "no"
    rows.append([InlineKeyboardButton(text="🔕 Отключить напоминания" if notify_on else "🔔 Включить напоминания", callback_data="toggle_bonus_notify")])
    rows.append([InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "toggle_bonus_notify")
async def toggle_bonus_notify_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    cur = get_setting(f"bonus_notify_{user_id}")
    new = "no" if cur != "no" else "yes"
    set_setting(f"bonus_notify_{user_id}", new)
    await helpers.safe_answer(callback, "🔕 Напоминания отключены" if new == "no" else "🔔 Напоминания включены", show_alert=True)
    await show_bonus(callback.message, user_id)


def progress_bar(current: int, target: int, width: int = 10) -> str:
    filled = min(int(current / target * width), width)
    return "▰" * filled + "▱" * (width - filled)


async def show_bonus(message: types.Message, user_id: int = None):
    if user_id is None:
        user_id = message.from_user.id
    streak, last_date, claimed_today = get_streak_info(user_id)
    tokens = get_tokens(user_id)

    text = "🎁 <b>Ежедневный бонус</b>\n\n"
    text += f"💰 Токенов: <b>{tokens}</b>\n"
    text += f"🔥 Streak: <b>{streak}</b> дн.\n\n"

    if streak > 0:
        next_level = ((streak // 7) + 1) * 7
        current_progress = streak % 7 if streak % 7 != 0 else 7
        bar = progress_bar(current_progress, 7)
        text += f"<b>До следующего уровня:</b>\n"
        text += f"{bar} {next_level - streak} дн.\n\n"

    if claimed_today:
        text += "✅ Сегодня бонус уже забран.\n"
        text += "🔥 Не пропусти завтра — streak сохранится!"
    else:
        bonus = min(5 + (streak // 7) * 5, 50) if streak else 5
        text += f"📦 <b>Следующий бонус: +{bonus} токенов</b>\n\n"
        text += "🔥 Уровни:\n"
        text += "  • 1–6 дней — +5 токенов\n"
        text += "  • 7–13 дней — +10 токенов\n"
        text += "  • 14–20 дней — +15 токенов\n"
        text += "  • 21–27 дней — +20 токенов\n"
        text += "  • 28+ дней — до +50 токенов\n"

    kb = bonus_menu_kb(streak, claimed_today, user_id)
    try:
        await message.edit_text(text, reply_markup=kb)
    except Exception:
        await message.answer(text, reply_markup=kb)


@router.message(Command("bonus"))
async def bonus_cmd(message: types.Message):
    await show_bonus(message)


@router.callback_query(F.data == "daily_bonus")
async def bonus_cb(callback: types.CallbackQuery):
    await show_bonus(callback.message, callback.from_user.id)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "claim_bonus")
async def claim_bonus_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    ok, amount, streak, already = claim_daily_bonus(user_id)

    if not ok and already:
        await helpers.safe_answer(callback, "✅ Уже забрал сегодня", show_alert=True)
        return

    if not ok:
        await helpers.safe_answer(callback, "❌ Ошибка", show_alert=True)
        return

    # Сохраняем streak в папку
    from datetime import datetime
    _save_bonus_to_folder(user_id, streak, datetime.now().date().isoformat())

    new_ach = check_and_unlock_achievements(user_id)
    tokens_now = get_tokens(user_id)

    text = f"🎁 <b>+{amount} токенов!</b>\n\n"
    text += f"💰 Баланс: <b>{tokens_now}</b>\n"
    text += f"🔥 Streak: <b>{streak}</b> дн.\n\n"

    if streak >= 7:
        next_bonus = min(5 + ((streak + 1) // 7) * 5, 50)
        text += f"💎 Завтра: +{next_bonus} токенов\n"

    if new_ach:
        text += "\n🏆 <b>Новые ачивки:</b>\n"
        ach_map = {c: (e, n) for c, e, n, _ in achievements_list()}
        for code in new_ach:
            e, n = ach_map.get(code, ("🏆", code))
            reward = ACHIEVEMENT_REWARDS.get(code, 0)
            text += f"  {e} <b>{n}</b>"
            if reward:
                text += f" +{reward}"
                add_tokens(user_id, reward)
            text += "\n"

        # Сохраняем ачивки в папку
        _save_achievements_to_folder(user_id)

    await callback.message.edit_text(text, reply_markup=bonus_menu_kb(streak, True, user_id))
    await helpers.safe_answer(callback, f"✅ +{amount} токенов!")


@router.callback_query(F.data == "my_achievements")
async def achievements_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    unlocked = get_achievements(user_id)

    text = "🏆 <b>Ачивки</b>\n\n"
    for code, emoji, name, desc in achievements_list():
        mark = "✅" if code in unlocked else "🔒"
        reward = ACHIEVEMENT_REWARDS.get(code, 0)
        reward_str = f" — <b>+{reward}</b>" if reward else ""
        text += f"{mark} {emoji} <b>{name}</b>{reward_str}\n     <i>{desc}</i>\n"

    total = len(achievements_list())
    done = len(unlocked)
    total_reward = sum(ACHIEVEMENT_REWARDS.get(c, 0) for c in unlocked)
    text += f"\n📊 Открыто: <b>{done}/{total}</b>"
    if total_reward:
        text += f"\n💰 Заработано: <b>{total_reward}</b> токенов"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="daily_bonus")]
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "noop")
async def noop_cb(callback: types.CallbackQuery):
    await helpers.safe_answer(callback)


async def notify_achievements(bot, user_id: int):
    """Вызывается после действий — проверяет новые ачивки и уведомляет."""
    try:
        new_ach = check_and_unlock_achievements(user_id)
        if not new_ach:
            return
        ach_map = {c: (e, n) for c, e, n, _ in achievements_list()}
        lines = []
        total_reward = 0
        for code in new_ach:
            e, n = ach_map.get(code, ("🏆", code))
            reward = ACHIEVEMENT_REWARDS.get(code, 0)
            if reward:
                add_tokens(user_id, reward)
                total_reward += reward
                lines.append(f"{e} <b>{n}</b> — <b>+{reward} токенов</b>")
            else:
                lines.append(f"{e} <b>{n}</b>")

        # Сохраняем в папку
        _save_achievements_to_folder(user_id)

        if lines:
            msg = "🏆 <b>Новая ачивка!</b>\n\n" + "\n".join(lines)
            if total_reward:
                msg += f"\n\n💰 Итого: <b>+{total_reward}</b> токенов"
            await bot.send_message(user_id, msg)
    except Exception as e:
        logger.warning(f"⚠️ notify_achievements: {e}")
