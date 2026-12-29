from aiogram import Router, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import *
from .. import helpers
from .menu import back_btn, safe_edit
import logging

router = Router()
logger = logging.getLogger(__name__)


def give_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🪙 Выдать токены", callback_data="a_give_tokens")],
        [InlineKeyboardButton(text="💎 Выдать Premium", callback_data="a_give_premium")],
        [InlineKeyboardButton(text="👑 Выдать Premium+", callback_data="a_give_premium_plus")],
        [InlineKeyboardButton(text="🚫 Снять токены", callback_data="a_take_tokens")],
        [InlineKeyboardButton(text="🔓 Снять Premium", callback_data="a_take_premium")],
        [back_btn("admin_panel")]
    ])


@router.callback_query(F.data == "a_give_menu")
async def a_give_menu_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    await safe_edit(callback, "🎁 <b>ВЫДАТЬ / СНЯТЬ</b>\n\nВыбери действие:", give_menu_kb())
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_give_tokens")
async def a_give_tokens_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_give_tokens", "action": "add"}
    await safe_edit(callback, "🪙 <b>Выдать токены</b>\n\nВведи: <code>ID | количество</code>\n\nПример: <code>123456789 | 500</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_give_menu", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_take_tokens")
async def a_take_tokens_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_give_tokens", "action": "take"}
    await safe_edit(callback, "🚫 <b>Снять токены</b>\n\nВведи: <code>ID | количество</code>\n\nПример: <code>123456789 | 100</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_give_menu", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


async def handle_give_tokens(message: types.Message):
    user_id = message.from_user.id
    state = helpers.user_pages.get(user_id, {})
    action = state.get("action", "add")
    text = message.text.strip()
    if text == "/cancel":
        helpers.user_pages.pop(user_id, None)
        from .menu import admin_kb
        await message.answer("✅ Отменено", reply_markup=admin_kb())
        return
    try:
        parts = [p.strip() for p in text.split("|")]
        target_id = int(parts[0])
        amount = int(parts[1])
        if amount <= 0:
            await message.answer("❌ Количество должно быть > 0")
            return
        u = get_user(target_id)
        if not u:
            await message.answer("❌ Юзер не найден")
            helpers.user_pages.pop(user_id, None)
            return
        if action == "take":
            cur = get_tokens(target_id)
            if cur < amount:
                amount = cur
            add_tokens(target_id, -amount)
            try:
                from backup import trigger_smart_backup
                trigger_smart_backup(immediate=True)
            except Exception:
                pass
            await message.answer(f"✅ Снято <b>{amount}</b> токенов у <code>{target_id}</code>", reply_markup=helpers.admin_kb())
        else:
            add_tokens(target_id, amount)
            try:
                from backup import trigger_smart_backup
                trigger_smart_backup(immediate=True)
            except Exception:
                pass
            await message.answer(f"✅ Выдано <b>{amount}</b> токенов <code>{target_id}</code>", reply_markup=helpers.admin_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}\n\nФормат: <code>ID | количество</code>", reply_markup=helpers.admin_kb())
    helpers.user_pages.pop(user_id, None)


@router.callback_query(F.data == "a_give_premium")
async def a_give_premium_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_give_premium", "plan": "premium"}
    await safe_edit(callback, "💎 <b>Выдать Premium</b>\n\nВведи: <code>ID | дни</code>\n\nПример: <code>123456789 | 30</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_give_menu", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_give_premium_plus")
async def a_give_premium_plus_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_give_premium", "plan": "premium_plus"}
    await safe_edit(callback, "👑 <b>Выдать Premium+</b>\n\nВведи: <code>ID | дни</code>\n\nПример: <code>123456789 | 30</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_give_menu", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


async def handle_give_premium(message: types.Message):
    user_id = message.from_user.id
    state = helpers.user_pages.get(user_id, {})
    plan = state.get("plan", "premium")
    text = message.text.strip()
    if text == "/cancel":
        helpers.user_pages.pop(user_id, None)
        from .menu import admin_kb
        await message.answer("✅ Отменено", reply_markup=admin_kb())
        return
    try:
        parts = [p.strip() for p in text.split("|")]
        target_id = int(parts[0])
        days = int(parts[1]) if len(parts) > 1 and parts[1] else 30
        u = get_user(target_id)
        if not u:
            await message.answer("❌ Юзер не найден")
            helpers.user_pages.pop(user_id, None)
            return
        add_premium(target_id, days, plan, True)
        try:
            from backup import trigger_smart_backup
            trigger_smart_backup(immediate=True)
        except Exception:
            pass
        plan_name = "Premium+" if plan == "premium_plus" else "Premium"
        await message.answer(f"✅ Выдан <b>{plan_name}</b> на <b>{days}</b> дн. юзеру <code>{target_id}</code>", reply_markup=helpers.admin_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}\n\nФормат: <code>ID | дни</code>", reply_markup=helpers.admin_kb())
    helpers.user_pages.pop(user_id, None)


@router.callback_query(F.data == "a_take_premium")
async def a_take_premium_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_take_premium"}
    await safe_edit(callback, "🔓 <b>Снять Premium</b>\n\nВведи: <code>ID</code>\n\nПример: <code>123456789</code>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_give_menu", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


async def handle_take_premium(message: types.Message):
    user_id = message.from_user.id
    text = message.text.strip()
    if text == "/cancel":
        helpers.user_pages.pop(user_id, None)
        from .menu import admin_kb
        await message.answer("✅ Отменено", reply_markup=admin_kb())
        return
    try:
        target_id = int(text)
        u = get_user(target_id)
        if not u:
            await message.answer("❌ Юзер не найден")
            helpers.user_pages.pop(user_id, None)
            return
        from database.db import db_connection
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET plan = 'basic', premium_until = NULL WHERE user_id = ?", (target_id,))
        try:
            from backup import trigger_smart_backup
            trigger_smart_backup(immediate=True)
        except Exception:
            pass
        await message.answer(f"✅ Premium снят у <code>{target_id}</code>", reply_markup=helpers.admin_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}", reply_markup=helpers.admin_kb())
    helpers.user_pages.pop(user_id, None)


async def handle_give_input(message: types.Message):
    user_id = message.from_user.id
    state = helpers.user_pages.get(user_id, {})
    state_name = state.get("state")
    if state_name == "waiting_give_tokens":
        await handle_give_tokens(message)
    elif state_name == "waiting_give_premium":
        await handle_give_premium(message)
    elif state_name == "waiting_take_premium":
        await handle_take_premium(message)