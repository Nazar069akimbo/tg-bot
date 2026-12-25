from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from database.db import *
from .. import helpers
import os, sys, secrets, logging, asyncio
from datetime import datetime

router = Router()
logger = logging.getLogger(__name__)

ADMIN_CODE = os.getenv("ADMIN_CODE")


def _read_version():
    try:
        with open("version.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "1.0.0"


BOT_VERSION = _read_version()
BOT_COMMIT = os.getenv("RENDER_GIT_COMMIT", "")[:7] or "unknown"
BOT_BUILD = datetime.now().strftime("%Y-%m-%d")


def back_btn(target="admin_panel", text="🔙 Назад"):
    return InlineKeyboardButton(text=text, callback_data=target)


def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats"),
         InlineKeyboardButton(text="⭐ Баланс Stars", callback_data="a_stars_balance")],
        [InlineKeyboardButton(text="🔍 Поиск юзера / Действия", callback_data="a_search_users"),
         InlineKeyboardButton(text="👥 Топ юзеров", callback_data="a_users")],
        [InlineKeyboardButton(text="💰 Управление ценами", callback_data="a_prices_menu"),
         InlineKeyboardButton(text="⚙️ Управление моделями", callback_data="a_models_menu")],
        [InlineKeyboardButton(text="📩 Тикеты", callback_data="a_support_tickets"),
         InlineKeyboardButton(text="⚠️ Варны", callback_data="a_warnings")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="a_broadcast"),
         InlineKeyboardButton(text="💾 Бэкап", callback_data="a_backup")],
        [InlineKeyboardButton(text="🎫 Промокоды", callback_data="a_promocodes"),
         InlineKeyboardButton(text="📜 Логи", callback_data="a_logs")],
        [InlineKeyboardButton(text="🎁 Выдать/Снять", callback_data="a_give_menu")],
        [InlineKeyboardButton(text="ℹ️ О боте", callback_data="a_about")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")]
    ])


def _admin_header():
    return (
        "🛡️ <b>АДМИН-ПАНЕЛЬ</b>\n\n"
        f"📦 Версия: <b>{BOT_VERSION}</b>\n"
        f"🔖 Коммит: <code>{BOT_COMMIT}</code>\n"
        f"🗓 Сборка: <code>{BOT_BUILD}</code>"
    )


async def safe_edit(callback, text, reply_markup=None):
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        try:
            await callback.message.answer(text, reply_markup=reply_markup)
        except Exception:
            pass


@router.message(Command("admin"))
async def admin_cmd(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer(_admin_header(), reply_markup=admin_kb())
    else:
        await message.answer("🔐 Введи: /admin_code &lt;код&gt;")


@router.message(Command("admin_code"))
async def admin_code_cmd(message: types.Message):
    if not ADMIN_CODE: return
    args = message.text.split()
    if len(args) > 1 and secrets.compare_digest(args[1], ADMIN_CODE):
        add_admin(message.from_user.id)
        await message.answer("✅ Вы админ!", reply_markup=admin_kb())
    else:
        logger.warning(f"⚠️ Неверный код от {message.from_user.id}")


@router.callback_query(F.data == "admin_panel")
async def admin_panel_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    await safe_edit(callback, _admin_header(), admin_kb())
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_about")
async def a_about_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    text = (
        "ℹ️ <b>О боте</b>\n\n"
        f"📦 Версия: <b>{BOT_VERSION}</b>\n"
        f"🔖 Коммит: <code>{BOT_COMMIT}</code>\n"
        f"🗓 Сборка: <code>{BOT_BUILD}</code>\n"
        f"🐍 Python: <code>{sys.version.split()[0]}</code>\n"
        f"🤖 aiogram: <code>3.31.0</code>\n"
        f"🌐 Flask: <code>3.0.3</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить версию", callback_data="a_version_edit")],
        [back_btn()]
    ])
    await safe_edit(callback, text, kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_version_edit")
async def a_version_edit_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_version_edit"}
    await safe_edit(callback, "✏️ Введи новую версию (например, <code>1.0.1</code>):", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_about", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


async def handle_version_edit(message: types.Message):
    user_id = message.from_user.id
    text = message.text.strip()
    if text == "/cancel":
        helpers.user_pages.pop(user_id, None)
        from .menu import admin_kb
        await message.answer("✅ Отменено", reply_markup=admin_kb())
        return
    if len(text) > 30 or not text:
        await message.answer("❌ Версия слишком длинная (макс 30 символов) или пустая.")
        return
    try:
        with open("version.txt", "w", encoding="utf-8") as f:
            f.write(text)
        helpers.user_pages.pop(user_id, None)
        await message.answer(f"✅ Версия сохранена: <b>{text}</b>\n\n<i>Она применится после рестарта/деплоя</i>", reply_markup=admin_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@router.callback_query(F.data == "a_stats")
async def a_stats_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    total, total_tokens, premium_users = get_stats()
    text = f"📊 <b>СТАТИСТИКА</b>\n\n👥 Всего: <b>{total}</b>\n💎 Премиум: {premium_users}\n💰 Токенов: {total_tokens}"
    await safe_edit(callback, text, InlineKeyboardMarkup(inline_keyboard=[[back_btn()]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_stars_balance")
async def a_stars_balance_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    balance = None
    try:
        if hasattr(callback.bot, "get_my_star_balance"):
            balance = await callback.bot.get_my_star_balance()
    except Exception: pass

    stars30, count30 = get_payments_summary(days=30)
    if balance is not None:
        amount = getattr(balance, "amount", balance)
        api_line = f"💳 Баланс бота: <b>{amount} ⭐</b>"
    else:
        api_line = "🔌 API: <i>недоступен</i>"
    text = f"⭐ <b>БАЛАНС STARS</b>\n\n{api_line}\n\n📊 За 30 дней: <b>{stars30} ⭐</b> ({count30} платежей)"
    await safe_edit(callback, text, InlineKeyboardMarkup(inline_keyboard=[[back_btn()]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_backup")
async def a_backup_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    await safe_edit(callback, "⏳ Сохраняю...", None)
    from backup import GitHubBackup
    await asyncio.to_thread(GitHubBackup().backup_all, reason='вручную')
    await safe_edit(callback, "✅ Бэкап создан!", admin_kb())
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_logs")
async def a_logs_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    size = os.path.getsize('logs/bot.log') if os.path.exists('logs/bot.log') else 0
    text = f"📜 <b>Логи</b>\n\nРазмер: {size/1024:.1f} КБ"
    await safe_edit(callback, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📄 Последние 50", callback_data="a_logs_tail")], [back_btn()]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_logs_tail")
async def a_logs_tail_cb(callback: types.CallbackQuery):
    with open('logs/bot.log', 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()[-50:]
    content = "".join(lines).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    await safe_edit(callback, f"<pre>{content[-3800:]}</pre>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_logs")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_warnings")
async def a_warnings_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    warns = get_all_warnings(limit=20)
    text = "⚠️ <b>Последние варны</b>\n\n"
    if not warns: text += "Пусто."
    else:
        for w in warns:
            text += f"• <code>{w['user_id']}</code> — {w['reason']}\n"
    await safe_edit(callback, text, InlineKeyboardMarkup(inline_keyboard=[[back_btn()]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_broadcast")
async def a_broadcast_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_broadcast"}
    await safe_edit(callback, "📢 Введи текст для рассылки:", InlineKeyboardMarkup(inline_keyboard=[[back_btn("admin_panel", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_promocodes")
async def a_promocodes_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать (КОД | токены | дни | макс_вводов)", callback_data="a_create_promo")],
        [InlineKeyboardButton(text="📋 Список", callback_data="a_list_promos")],
        [back_btn()]
    ])
    await safe_edit(callback, "🎫 <b>ПРОМОКОДЫ</b>", kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_create_promo")
async def a_create_promo_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_promo_code"}
    await safe_edit(callback, "🎫 Введи: <code>КОД | токены | дни | макс_вводов</code>\n\n<i>0 = бесконечно</i>", InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_promocodes", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "a_list_promos")
async def a_list_promos_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id): return
    promos = get_promocodes_list()
    text = "📋 <b>ПРОМОКОДЫ</b>\n\n"
    if not promos: text += "Пусто"
    else:
        for p in promos:
            text += f"🔹 <code>{p['code']}</code> +{p['bonus_tokens']}, {p['used']}/{p['max_uses']}\n"
    await safe_edit(callback, text[:4000], InlineKeyboardMarkup(inline_keyboard=[[back_btn("a_promocodes")]]))
    await helpers.safe_answer(callback)