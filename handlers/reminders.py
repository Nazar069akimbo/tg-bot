from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import *
from . import helpers
from datetime import datetime
import logging

router = Router()
logger = logging.getLogger(__name__)

REMINDER_LIMITS = {"basic": 2, "premium": 20, "premium_plus": 999999}


def _limit(user_id):
    try:
        u = get_user(user_id)
        plan = dict(u).get("plan", "basic") if u else "basic"
        return REMINDER_LIMITS.get(plan, 2)
    except Exception:
        return 2


def reminders_kb(reminders, user_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for r in reminders:
        enabled = r.get('enabled', 1)
        emoji = "🔔" if enabled else "🔕"
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{emoji} {r['text'][:20]}", callback_data=f"toggle_reminder_{r['id']}"),
            InlineKeyboardButton(text="❌", callback_data=f"del_reminder_{r['id']}")
        ])
    notify_on = get_setting(f"reminders_notify_{user_id}") != "no"
    kb.inline_keyboard.append([
        InlineKeyboardButton(text="🔔 Напоминания вкл" if notify_on else "🔕 Напоминания выкл", callback_data="toggle_reminders_all")
    ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🗑️ Удалить все", callback_data="del_all_reminders")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")])
    return kb


def no_reminders_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏰ Создать напоминание", callback_data="create_reminder_help")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")]
    ])


def _fmt_reminder(r):
    try:
        ts = datetime.fromisoformat(r.get('time_local', r['time'])).strftime('%d.%m %H:%M')
    except Exception:
        ts = r.get('time_local', r['time'])
    repeat = r.get('repeat') or "once"
    rep_str = {"once": "", "daily": " 🔁 ежедневно", "hourly": " 🔁 каждый час", "interval": " 🔁 повтор"}.get(repeat, "")
    return f"🕐 {ts} — {r['text']}{rep_str}"


@router.message(Command("remind"))
async def set_reminder_cmd(message: types.Message):
    text = message.text.replace("/remind", "").strip()
    if not text:
        await message.answer("❌ Формат: /remind 10:00 Текст\n\nИли напиши: «Напомни завтра в 10:00 купить хлеб»")
        return
    parts = text.split(" ", 1)
    if len(parts) < 2:
        await message.answer("❌ Формат: /remind 10:00 Текст\n\nИли напиши: «Напомни завтра в 10:00 купить хлеб»")
        return
    full_time = helpers.build_reminder_time("today", parts[0])
    if not full_time:
        # не смогли разобрать время — просим уточнить
        await message.answer(
            "❌ Не понял время.\n\n"
            "Примеры:\n"
            "• /remind 10:00 купить хлеб\n"
            "• /remind 18:30 позвонить\n"
            "• Или напиши в чат: «Напомни через 2 часа позвонить»\n"
            "• «Напомни завтра в 10:00 купить хлеб»"
        )
        return
    add_reminder(message.from_user.id, parts[1], full_time.isoformat())
    await message.answer(f"⏰ Установлено!\n\n📝 {parts[1]}\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")


@router.message(Command("reminders"))
async def list_reminders_cmd(message: types.Message):
    await list_reminders_msg(message)


async def list_reminders_msg(message: types.Message, user_id: int = None):
    if user_id is None:
        user_id = message.from_user.id
    reminders = get_user_reminders(user_id)
    if not reminders:
        await message.answer(
            "📭 Нет напоминаний\n\n"
            "Как создать:\n"
            "• «Напомни завтра в 10:00 купить хлеб»\n"
            "• «Напомни через 2 часа позвонить»\n"
            "• /remind 18:00 позвонить\n\n"
            "Или нажми «⏰ Создать напоминание»:",
            reply_markup=no_reminders_kb()
        )
        return
    text = "⏰ <b>Напоминания:</b>\n\n"
    for i, r in enumerate(reminders, 1):
        text += f"{i}. {_fmt_reminder(r)}\n"
    await message.answer(text, reply_markup=reminders_kb(reminders, user_id))


@router.callback_query(F.data == "my_reminders")
async def my_reminders_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    reminders = get_user_reminders(user_id)
    if not reminders:
        try:
            await callback.message.edit_text(
                "📭 Нет напоминаний\n\n"
                "Как создать:\n"
                "• «Напомни завтра в 10:00 купить хлеб»\n"
                "• «Напомни через 2 часа позвонить»\n"
                "• /remind 18:00 позвонить\n\n"
                "Или нажми «⏰ Создать напоминание»:",
                reply_markup=no_reminders_kb()
            )
        except Exception:
            await callback.message.answer(
                "📭 Нет напоминаний\n\n"
                "Как создать:\n"
                "• «Напомни завтра в 10:00 купить хлеб»\n"
                "• «Напомни через 2 часа позвонить»\n"
                "• /remind 18:00 позвонить",
                reply_markup=no_reminders_kb()
            )
        await helpers.safe_answer(callback)
        return
    text = "⏰ <b>Напоминания:</b>\n\n"
    for i, r in enumerate(reminders, 1):
        text += f"{i}. {_fmt_reminder(r)}\n"
    try:
        await callback.message.edit_text(text, reply_markup=reminders_kb(reminders, user_id))
    except Exception:
        await callback.message.answer(text, reply_markup=reminders_kb(reminders, user_id))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "create_reminder_help")
async def create_reminder_help_cb(callback: types.CallbackQuery):
    await callback.message.answer(
        "⏰ <b>Как создать напоминание</b>\n\n"
        "Просто напиши в чат:\n"
        "• «Напомни завтра в 10:00 купить хлеб»\n"
        "• «Напомни через 2 часа позвонить»\n"
        "• «Напомни каждый час делать перерыв»\n"
        "• /remind 18:00 позвонить\n\n"
        "Можно говорить в любом порядке — бот поймёт."
    )
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("toggle_reminder_"))
async def toggle_reminder_cb(callback: types.CallbackQuery):
    try:
        rid = int(callback.data.replace("toggle_reminder_", ""))
    except ValueError:
        return
    toggle_reminder(rid)
    await helpers.safe_answer(callback, "✅ Переключено", show_alert=True)
    await my_reminders_cb(callback)


@router.callback_query(F.data.startswith("del_reminder_"))
async def del_reminder_cb(callback: types.CallbackQuery):
    try:
        rid = int(callback.data.replace("del_reminder_", ""))
    except ValueError:
        return
    delete_reminder(rid)
    await helpers.safe_answer(callback, "✅ Удалено", show_alert=True)
    await my_reminders_cb(callback)


@router.callback_query(F.data == "del_all_reminders")
async def del_all_reminders_cb(callback: types.CallbackQuery):
    delete_all_reminders(callback.from_user.id)
    await callback.message.edit_text("🗑️ Все удалены", reply_markup=helpers.main_menu())
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "toggle_reminders_all")
async def toggle_reminders_all_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    cur = get_setting(f"reminders_notify_{user_id}")
    new = "no" if cur != "no" else "yes"
    set_setting(f"reminders_notify_{user_id}", new)
    await helpers.safe_answer(callback, "🔕 Напоминания выключены" if new == "no" else "🔔 Напоминания включены", show_alert=True)
    await my_reminders_cb(callback)