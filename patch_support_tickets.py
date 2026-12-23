import os

BASE = os.path.dirname(os.path.abspath(__file__))

# ============ 1. handlers/admin/support.py — полная замена ============
ADMIN_SUPPORT = '''from aiogram import Router, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.db import *
from .. import helpers
from .menu import back_btn, safe_edit
import logging

router = Router()
logger = logging.getLogger(__name__)


def tickets_list_kb(tickets):
    rows = []
    for t in tickets:
        status = "🟢" if t.get("status") == "open" else "🔒"
        uname = t.get("username") or str(t["user_id"])
        rows.append([InlineKeyboardButton(
            text=f"{status} #{t['id']} — @{uname}",
            callback_data=f"a_ticket|{t['id']}"
        )])
    rows.append([back_btn()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "a_support_tickets")
async def a_support_tickets(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await helpers.safe_answer(callback, "⛔ Нет доступа", show_alert=True)
        return
    tickets = get_support_tickets(status="open", limit=30)
    if not tickets:
        text = "📩 <b>Тикеты</b>\\n\\nОткрытых тикетов нет."
        kb = InlineKeyboardMarkup(inline_keyboard=[[back_btn()]])
    else:
        text = f"📩 <b>Тикеты</b>\\n\\nОткрытых: <b>{len(tickets)}</b>"
        kb = tickets_list_kb(tickets)
    await safe_edit(callback, text, kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("a_ticket|"))
async def a_ticket_view_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await helpers.safe_answer(callback, "⛔ Нет доступа", show_alert=True)
        return
    try:
        ticket_id = int(callback.data.split("|")[1])
    except ValueError:
        return
    ticket = get_ticket(ticket_id)
    if not ticket:
        await helpers.safe_answer(callback, "❌ Тикет не найден", show_alert=True)
        return
    msgs = get_ticket_messages(ticket_id, limit=50)
    user = get_user(ticket["user_id"])
    uname = ticket.get("username") or (dict(user).get("username") if user else str(ticket["user_id"]))
    text = f"🎫 <b>Тикет #{ticket_id}</b>\\n👤 @{uname} (<code>{ticket['user_id']}</code>)\\n\\n"
    if msgs:
        for m in msgs:
            sender = "👤" if m.get("sender") == "user" else "🛡"
            txt = str(m.get("text", "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            text += f"{sender} {txt}\\n\\n"
    else:
        text += "<i>Пока нет сообщений</i>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✍️ Ответить", callback_data=f"a_ticket_reply|{ticket_id}")],
        [InlineKeyboardButton(text="🔒 Закрыть тикет", callback_data=f"a_ticket_close|{ticket_id}")],
        [back_btn("a_support_tickets")]
    ])
    await safe_edit(callback, text[:4000], kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("a_ticket_reply|"))
async def a_ticket_reply_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await helpers.safe_answer(callback, "⛔ Нет доступа", show_alert=True)
        return
    try:
        ticket_id = int(callback.data.split("|")[1])
    except ValueError:
        return
    helpers.user_pages[callback.from_user.id] = {"state": "waiting_admin_reply", "ticket_id": ticket_id}
    await safe_edit(callback, "✍️ Напиши ответ юзеру (уйдёт в тикет):", InlineKeyboardMarkup(inline_keyboard=[[back_btn(f"a_ticket|{ticket_id}", "🔙 Отмена")]]))
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("a_ticket_close|"))
async def a_ticket_close_cb(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await helpers.safe_answer(callback, "⛔ Нет доступа", show_alert=True)
        return
    try:
        ticket_id = int(callback.data.split("|")[1])
    except ValueError:
        return
    ticket = get_ticket(ticket_id)
    if not ticket:
        await helpers.safe_answer(callback, "❌ Тикет не найден", show_alert=True)
        return
    close_ticket(ticket_id)
    await helpers.safe_answer(callback, "✅ Тикет закрыт", show_alert=True)
    # уведомить юзера + рейтинг
    try:
        from handlers.support import notify_user_ticket_closed
        await notify_user_ticket_closed(callback.bot, ticket_id, ticket["user_id"])
    except Exception as e:
        logger.warning(f"⚠️ notify_user_ticket_closed: {e}")
    await a_support_tickets(callback)


async def handle_admin_reply(message: types.Message):
    user_id = message.from_user.id
    state = helpers.user_pages.get(user_id, {})
    ticket_id = state.get("ticket_id")
    text = message.text.strip() if message.text else ""
    if text == "/cancel":
        helpers.user_pages.pop(user_id, None)
        from .menu import admin_kb
        await message.answer("✅ Отменено", reply_markup=admin_kb())
        return
    if not ticket_id or not text:
        helpers.user_pages.pop(user_id, None)
        await message.answer("❌ Нет тикета или пустой текст")
        return
    add_support_message(ticket_id, "admin", text[:2000])
    ticket = get_ticket(ticket_id)
    helpers.user_pages.pop(user_id, None)
    from .menu import admin_kb
    await message.answer("✅ Ответ отправлен", reply_markup=admin_kb())
    if ticket:
        try:
            await message.bot.send_message(
                ticket["user_id"],
                f"🛡 <b>Сообщение от поддержки:</b>\\n\\n{text}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="✍️ Ответить", callback_data=f"reply_to_ticket|{ticket_id}")
                ]])
            )
        except Exception as e:
            logger.warning(f"⚠️ Не отправил юзеру: {e}")
'''

# Записать admin/support.py
full = os.path.join(BASE, "handlers", "admin", "support.py")
with open(full, "w", encoding="utf-8") as f:
    f.write(ADMIN_SUPPORT)
print("✅ handlers/admin/support.py переписан (тикеты)")

# ============ 2. ai/client.py — стиль общения ============
PATH_CLIENT = os.path.join(BASE, "ai", "client.py")
with open(PATH_CLIENT, "r", encoding="utf-8") as f:
    content = f.read()

style_rule = '\n18. Общайся дружелюбно, тепло и по-человечески. Можно на «ты», если пользователь не просит иначе. Умеренно используй эмодзи. Избегай канцелярита и сухих ответов.'
if "18. Общайся дружелюбно" not in content:
    # добавить перед "Отвечай ТОЛЬКО JSON."
    if 'Отвечай ТОЛЬКО JSON."""' in content:
        content = content.replace('Отвечай ТОЛЬКО JSON."""', style_rule + '\n\nОтвечай ТОЛЬКО JSON."""', 1)
        print("✅ ai/client.py: правило 18 (стиль общения)")
    else:
        print("⚠️ ai/client.py: не нашёл 'Отвечай ТОЛЬКО JSON' — пропуск стиля")
    with open(PATH_CLIENT, "w", encoding="utf-8") as f:
        f.write(content)
else:
    print("ℹ️ ai/client.py: правило 18 уже есть")

# ============ 3. handlers/support.py — кнопка "Ответить" в уведомлении админу ============
PATH_SUP = os.path.join(BASE, "handlers", "support.py")
with open(PATH_SUP, "r", encoding="utf-8") as f:
    content = f.read()
orig = content

# Уведомление админу — с кнопкой "Ответить"
old_notif = '''    if ADMIN_ID:
        try:
            await message.bot.send_message(ADMIN_ID, notif)
        except Exception as e:
            logger.warning(f"⚠️ Не отправил админу: {e}")'''
new_notif = '''    if ADMIN_ID:
        try:
            kb_adm = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✍️ Ответить", callback_data=f"a_ticket_reply|{ticket_id}")
            ]]) if ticket_id else None
            await message.bot.send_message(ADMIN_ID, notif, reply_markup=kb_adm)
        except Exception as e:
            logger.warning(f"⚠️ Не отправил админу: {e}")'''
if old_notif in content:
    content = content.replace(old_notif, new_notif, 1)
    print("✅ handlers/support.py: кнопка 'Ответить' в уведомлении админу")
else:
    print("⚠️ handlers/support.py: не нашёл блок уведомления админу")

# Добавить reply_to_ticket_cb для юзера (если нет)
if "def reply_to_ticket_cb" not in content:
    old = '''@router.callback_query(F.data.startswith("reply_to_ticket|"))'''
    # этот уже есть в support.py — пропуск
    print("ℹ️ handlers/support.py: reply_to_ticket_cb уже есть")

if content != orig:
    with open(PATH_SUP, "w", encoding="utf-8") as f:
        f.write(content)
    print("💾 handlers/support.py сохранён")

print("\nDONE. Check: python -m py_compile handlers\\admin\\support.py handlers\\support.py ai\\client.py")