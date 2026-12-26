from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.types import LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton, PreCheckoutQuery
from database.db import *
from . import helpers
from datetime import datetime
import asyncio, secrets, logging, os

router = Router()
logger = logging.getLogger(__name__)
PROVIDER_TOKEN = os.getenv('PROVIDER_TOKEN', '')

STARS_TO_TOKENS = 15  # 1 ⭐ = 15 токенов


def is_premium(user_id):
    try:
        user = get_user(user_id)
        if not user: return False
        user = dict(user)
        plan = user.get("plan") or "basic"
        until = user.get("premium_until")
        if plan in ("premium", "premium_plus") and until:
            return datetime.fromisoformat(until) > datetime.now()
    except Exception:
        pass
    return False


def prices_text():
    tokens_tariffs = get_tariffs("tokens")
    premium_tariffs = get_tariffs("premium")
    text = "💰 Цены Vertex\n\n📦 Пакеты токенов:\n"
    for t in tokens_tariffs:
        text += f"• {t['name']} — {t['price_rub']}₽ = {t['tokens']} токенов ({t['stars']} ⭐)\n"
    text += "\n"
    if premium_tariffs:
        text += "💎 Подписки:\n"
        for t in premium_tariffs:
            text += f"• {t['name']} — {t['price_rub']}₽ / {t['days']} дн ({t['stars']} ⭐), +{t['tokens']} токенов\n"
        text += "\n"
    text += "🎛 Генерации:\n• 🖼 Flux Schnell — 15 токенов\n\n"
    text += "Оплата в Stars ⭐\nКупить: /credits"
    return text


def prices_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼 Картинки", callback_data="prices_images"),
         InlineKeyboardButton(text="🧠 Текст", callback_data="prices_text")],
        [InlineKeyboardButton(text="📦 Пакеты и подписки", callback_data="buy_tokens")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")],
    ])


@router.message(Command("prices"))
async def prices_cmd(message: types.Message):
    await message.answer(prices_text(), reply_markup=prices_kb())


@router.callback_query(F.data == "prices")
async def prices_cb(callback: types.CallbackQuery):
    try:
        await callback.message.edit_text(prices_text(), reply_markup=prices_kb())
    except Exception:
        await callback.message.answer(prices_text(), reply_markup=prices_kb())
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "prices_images")
async def prices_images_cb(callback: types.CallbackQuery):
    models = helpers.AVAILABLE_MODELS.get("image_generate", [])
    text = "🖼 <b>Цены — Картинки</b>\n\n"
    for mid, mname, cost, _ in models:
        text += f"• {mname} — <b>{cost}</b> токенов\n"
    text += "\n💎 Premium / Premium+ — без водяного знака"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Назад", callback_data="prices")]])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "prices_text")
async def prices_text_cb(callback: types.CallbackQuery):
    models = helpers.AVAILABLE_MODELS.get("text_chat", [])
    text = "🧠 <b>Цены — Текст</b>\n\n"
    for mid, mname, cost, _ in models:
        text += f"• {mname} — <b>{cost}</b> токенов\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Назад", callback_data="prices")]])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


async def buy_tokens_screen(callback=None, message=None):
    user_id = (callback.from_user.id if callback else message.from_user.id)
    prem = is_premium(user_id)
    tariffs = get_tariffs("tokens")
    kb_rows = []

    text = "📦 <b>Пакеты токенов и подписки</b>\n\n"
    if prem:
        text += "💎 <b>У тебя Premium! Скидка 20% на все пакеты!</b>\n\n"

    for t in tariffs:
        price = t['price_rub']
        if prem:
            price = int(price * 0.8)
        kb_rows.append([InlineKeyboardButton(
            text=f"{t['name']} — {price}₽ = {t['tokens']} токенов",
            callback_data=f"select_pay|{t['id']}|{price}"
        )])
        text += f"• {t['name']} — {price}₽ = {t['tokens']} токенов\n"

    kb_rows.append([InlineKeyboardButton(text="⭐ Своя сумма (Stars)", callback_data="custom_stars")])
    kb_rows.append([InlineKeyboardButton(text="💎 Подписки", callback_data="subscription")])
    kb_rows.append([InlineKeyboardButton(text="🔙 В меню", callback_data="back_to_main")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    if callback:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except Exception:
            await callback.message.answer(text, reply_markup=kb)
        await helpers.safe_answer(callback)
    else:
        await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("select_pay|"))
async def select_pay_cb(callback: types.CallbackQuery):
    parts = callback.data.split("|")
    tid = int(parts[1])
    price = int(parts[2])
    t = get_tariff(tid)
    if not t: return
    has_tribute = bool(t.get('tribute_link'))
    text = (
        f"💳 <b>Выберите способ оплаты</b>\n\n"
        f"Товар: <b>{t['name']}</b>\n"
        f"Сумма: <b>{price} ₽</b>\n\n"
        f"⚠️ <b>Важно для карт из Беларуси:</b>\n"
        f"<i>Если у вас карта БЕЛКАРТ, включите «ИнтернетПароль» в приложении банка. Карты Mastercard и МИР могут отклоняться из-за ограничений. Лучше всего работают Visa и UnionPay.</i>"
    )
    kb_rows = []
    if has_tribute:
        kb_rows.append([InlineKeyboardButton(text="💳 Оплатить картой (Tribute)", callback_data=f"go_tribute|{tid}|{price}")])
    kb_rows.append([InlineKeyboardButton(text=f"⭐ Оплатить звёздами ({t['stars']} ⭐)", callback_data=f"buy_tariff_{tid}")])
    kb_rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="buy_tokens")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("go_tribute|"))
async def go_tribute_cb(callback: types.CallbackQuery):
    parts = callback.data.split("|")
    tid = int(parts[1])
    price = int(parts[2])
    t = get_tariff(tid)
    if not t or not t.get('tribute_link'):
        await helpers.safe_answer(callback, "❌ Ссылка не найдена", show_alert=True)
        return
    link = t['tribute_link']
    text = (
        f"💳 <b>Переход к оплате</b>\n\n"
        f"Вы выбрали: <b>{t['name']}</b>\n"
        f"Сумма: <b>{price} ₽</b>\n\n"
        f"🛡 <b>Tribute</b> — официальный сервис для приема платежей в Telegram.\n\n"
        f"<i>Вы перейдете на защищенную страницу оплаты, где сможете оплатить картой или через СБП. Ваши данные в безопасности.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Перейти к оплате", url=link)],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="buy_tokens")]
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "buy_tokens")
async def buy_tokens_cb(callback: types.CallbackQuery):
    force_create_user(callback.from_user.id, callback.from_user.username or "")
    await buy_tokens_screen(callback=callback)


@router.message(Command("credits"))
async def credits_cmd(message: types.Message):
    await buy_tokens_screen(message=message)


@router.callback_query(F.data.startswith("buy_tariff_"))
async def buy_tariff_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    try:
        tariff_id = int(callback.data.replace("buy_tariff_", ""))
    except ValueError:
        return
    t = get_tariff(tariff_id)
    if not t:
        await helpers.safe_answer(callback, "❌ Не найден", show_alert=True)
        return
    payload = secrets.token_hex(16)
    await asyncio.to_thread(create_payment, user_id, t['stars'], payload, f"tokens_{tariff_id}")
    logger.info(f"💰 buy_tariff: user={user_id}, tariff={tariff_id}, payload={payload}")
    try:
        await callback.bot.send_invoice(
            chat_id=user_id, title=f"{t['name']} · {t['tokens']} токенов",
            description=f"{t['tokens']} токенов = {t['tokens'] // 10} картинок",
            payload=payload, provider_token=PROVIDER_TOKEN, currency="XTR",
            prices=[LabeledPrice(label=f"{t['tokens']} токенов", amount=t['stars'])],
            start_parameter="buy_tokens"
        )
    except Exception as e:
        logger.error(f"❌ Инвойс: {e}")
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "subscription")
async def subscription_cb(callback: types.CallbackQuery):
    tariffs = get_tariffs("premium")
    kb_rows = []
    for t in tariffs:
        kb_rows.append([InlineKeyboardButton(
            text=f"{t['name']} — {t['price_rub']}₽ ({t['stars']} ⭐)",
            callback_data=f"sub_tariff_{t['id']}"
        )])
    kb_rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="buy_tokens")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    text = "💎 <b>Подписки</b>\n\n"
    for t in tariffs:
        text += f"• {t['name']} — {t['price_rub']}₽ / {t['days']} дн ({t['stars']} ⭐)\n  +{t['tokens']} токенов\n"
    text += (
        "\n✨ <b>Плюсы Premium:</b>\n"
        "• Без водяного знака\n"
        "• Скидка 20% на пакеты\n"
        "• Приоритетная поддержка\n"
        "• Галерея картинок\n"
        "• Ранний доступ\n"
        "• Больше памяти\n\n"
        "👑 <b>Плюсы Premium+:</b>\n"
        "• Всё из Premium\n"
        "• Прямая линия с админом\n"
        "• Бейдж 👑\n"
    )
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("sub_tariff_"))
async def sub_tariff_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    try:
        tariff_id = int(callback.data.replace("sub_tariff_", ""))
    except ValueError:
        return
    t = get_tariff(tariff_id)
    if not t:
        await helpers.safe_answer(callback, "❌ Не найден", show_alert=True)
        return
    payload = secrets.token_hex(16)
    await asyncio.to_thread(create_payment, user_id, t['stars'], payload, f"subscription_{tariff_id}")
    logger.info(f"💰 sub_tariff: user={user_id}, tariff={tariff_id}, payload={payload}")
    try:
        await callback.bot.send_invoice(
            chat_id=user_id, title=f"{t['name']} · подписка",
            description=f"Подписка {t['days']} дней, {t['tokens']} токенов в подарок",
            payload=payload, provider_token=PROVIDER_TOKEN, currency="XTR",
            prices=[LabeledPrice(label=t['name'], amount=t['stars'])],
            start_parameter="subscribe"
        )
    except Exception as e:
        logger.error(f"❌ Инвойс: {e}")
    await helpers.safe_answer(callback)


# ============ CUSTOM STARS ============
@router.callback_query(F.data == "custom_stars")
async def custom_stars_cb(callback: types.CallbackQuery):
    text = (
        "⭐ <b>Своя сумма</b>\n\n"
        "Выбери, что тебе удобнее:\n"
        "• «Сколько ⭐ готов оплатить» — введёшь, сколько Stars заплатить\n"
        "• «Сколько токенов нужно» — введёшь, сколько токенов хочешь получить\n\n"
        f"1 ⭐ = {STARS_TO_TOKENS} токенов"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Сколько Stars готов оплатить", callback_data="custom_stars_mode|stars")],
        [InlineKeyboardButton(text="🪙 Сколько токенов нужно", callback_data="custom_stars_mode|tokens")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="buy_tokens")]
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data.startswith("custom_stars_mode|"))
async def custom_stars_mode_cb(callback: types.CallbackQuery):
    mode = callback.data.split("|")[1]  # stars | tokens
    if mode == "stars":
        prompt = "⭐ Введи, сколько <b>Stars</b> хочешь заплатить (от 1 до 500):"
        st = {"state": "waiting_stars_amount", "mode": "stars"}
    else:
        prompt = "🪙 Введи, сколько <b>токенов</b> хочешь получить (от 18 до 9000):"
        st = {"state": "waiting_stars_amount", "mode": "tokens"}
    helpers.user_pages[callback.from_user.id] = st
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Отмена", callback_data="buy_tokens")]])
    try:
        await callback.message.edit_text(prompt + "\n\n⏹ /cancel — отмена", reply_markup=kb)
    except Exception:
        await callback.message.answer(prompt + "\n\n⏹ /cancel — отмена", reply_markup=kb)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "stars_confirm_yes")
async def stars_confirm_yes_cb(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    state = helpers.user_pages.get(user_id, {})
    stars = state.get("stars")
    tokens = state.get("tokens")
    if not stars or not tokens:
        await helpers.safe_answer(callback, "❌ Сессия истекла. Начни заново.", show_alert=True)
        helpers.user_pages.pop(user_id, None)
        return
    payload = secrets.token_hex(16)
    await asyncio.to_thread(create_payment, user_id, stars, payload, f"tokens_custom_{stars}")
    logger.info(f"💰 custom_stars: user={user_id}, stars={stars}, tokens={tokens}, payload={payload}")
    try:
        await callback.bot.send_invoice(
            chat_id=user_id,
            title=f"⭐ {stars} Stars → {tokens} токенов",
            description=f"Покупка {tokens} токенов за {stars} ⭐",
            payload=payload,
            provider_token=PROVIDER_TOKEN,
            currency="XTR",
            prices=[LabeledPrice(label=f"{stars} ⭐", amount=stars)],
            start_parameter="custom_stars"
        )
    except Exception as e:
        logger.error(f"❌ Инвойс: {e}")
        await helpers.safe_answer(callback, f"❌ Ошибка: {str(e)[:100]}", show_alert=True)
    helpers.user_pages.pop(user_id, None)
    await helpers.safe_answer(callback)


@router.callback_query(F.data == "stars_confirm_no")
async def stars_confirm_no_cb(callback: types.CallbackQuery):
    helpers.user_pages.pop(callback.from_user.id, None)
    await callback.message.edit_text("❌ Отменено.", reply_markup=helpers.main_menu())
    await helpers.safe_answer(callback)


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def payment_success(message: types.Message):
    payload = message.successful_payment.invoice_payload
    user_id = message.from_user.id
    stars_paid = message.successful_payment.total_amount
    logger.info(f"💰 successful_payment: payload={payload}, user={user_id}, stars={stars_paid}")

    payment = await asyncio.to_thread(complete_payment, payload)
    logger.info(f"💰 complete_payment: {payment}")

    plan = None
    if payment:
        plan = payment['plan']

    if not plan:
        logger.warning(f"⚠️ payment_success: payload не найден, fallback по user_id={user_id}, stars={stars_paid}")
        from database.db import db_connection
        try:
            with db_connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT user_id, stars_amount, plan FROM payments WHERE user_id = ? AND stars_amount = ? AND status = 'pending' ORDER BY id DESC LIMIT 1",
                    (user_id, stars_paid)
                )
                row = cur.fetchone()
                if row:
                    plan = row['plan']
                    cur.execute("UPDATE payments SET status = 'completed' WHERE user_id = ? AND stars_amount = ? AND status = 'pending'", (user_id, stars_paid))
                    logger.info(f"✅ fallback: найден pending план={plan}")
        except Exception as e:
            logger.error(f"❌ fallback: {e}")

    if not plan:
        plan = f"tokens_unknown_{stars_paid}"
        logger.warning(f"⚠️ fallback: план не найден, используем {plan}")

    if plan.startswith("subscription_"):
        try:
            tariff_id = int(plan.replace("subscription_", ""))
        except ValueError:
            tariff_id = None
        t = get_tariff(tariff_id) if tariff_id else None
        if not t:
            for tt in get_tariffs("premium"):
                if tt['stars'] == stars_paid:
                    t = tt
                    break
        if t:
            plan_name = "premium_plus" if "plus" in t['name'].lower() else "premium"
            await asyncio.to_thread(add_premium, user_id, t['days'], plan_name, True)
            await asyncio.to_thread(add_tokens, user_id, t['tokens'])
            try:
                from backup import GitHubBackup
                await asyncio.to_thread(GitHubBackup().backup_db, reason='после оплаты Stars')
            except Exception:
                pass
            await message.answer(
                f"✅ Подписка {t['name']} активирована!\n🎁 +{t['tokens']} токенов",
                reply_markup=helpers.main_menu()
            )
            return
        await message.answer("❌ Тариф подписки не найден. Напиши админу.")
        return

    if plan.startswith("tokens_custom_"):
        try:
            stars_custom = int(plan.replace("tokens_custom_", ""))
        except ValueError:
            stars_custom = stars_paid
        tokens = stars_custom * STARS_TO_TOKENS
        if tokens > 0:
            await asyncio.to_thread(add_tokens, user_id, tokens)
            try:
                from backup import GitHubBackup
                await asyncio.to_thread(GitHubBackup().backup_db, reason='после оплаты Stars (custom)')
            except Exception:
                pass
            await message.answer(f"✅ +{tokens} токенов!", reply_markup=helpers.main_menu())
        else:
            await message.answer("❌ Ошибка начисления")
        return

    if plan.startswith("tokens_"):
        try:
            tariff_id = int(plan.replace("tokens_", ""))
        except ValueError:
            tariff_id = None
        tokens = 0
        if tariff_id:
            t = get_tariff(tariff_id)
            if t:
                tokens = t['tokens']
        if tokens == 0:
            for t in get_tariffs("tokens"):
                if t['stars'] == stars_paid:
                    tokens = t['tokens']
                    break
        if tokens > 0:
            await asyncio.to_thread(add_tokens, user_id, tokens)
            try:
                from backup import GitHubBackup
                await asyncio.to_thread(GitHubBackup().backup_db, reason='после оплаты Stars')
            except Exception:
                pass
            await message.answer(f"✅ +{tokens} токенов!", reply_markup=helpers.main_menu())
        else:
            await message.answer("❌ Ошибка начисления")
        return

    if plan == "tokens":
        tokens = 0
        for t in get_tariffs("tokens"):
            if t['stars'] == stars_paid:
                tokens = t['tokens']
                break
        if tokens > 0:
            await asyncio.to_thread(add_tokens, user_id, tokens)
            try:
                from backup import GitHubBackup
                await asyncio.to_thread(GitHubBackup().backup_db, reason='после оплаты Stars')
            except Exception:
                pass
            await message.answer(f"✅ +{tokens} токенов!", reply_markup=helpers.main_menu())
        else:
            await message.answer("❌ Ошибка начисления")