from aiogram import Router, types, F
from database.db import *
from ai.client import smart_reply, search_web
from . import helpers
from .image import generate_image
from utils.user_storage import set_user_name, add_fact, save_user_settings
import logging
import asyncio
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

router = Router()
logger = logging.getLogger(__name__)

async def _open_referral(message: types.Message):
    user_id = message.from_user.id
    count = get_referral_count(user_id)
    link = f"https://t.me/Vertex1bot?start={user_id}"
    text = (
        "👥 <b>Рефералы</b>\n\n"
        f"👤 Приглашено: <b>{count}</b>\n"
        f"🎁 Бонус: <b>+20 токенов</b> за друга\n\n"
        f"🔗 Твоя ссылка:\n<code>{link}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Поделиться", url=f"https://t.me/share/url?url={link}&text=🤖 Vertex!")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
    ])
    await message.answer(text, reply_markup=kb)

async def _buy_tariff_by_name(message: types.Message, user_id: int, tariff_name: str, reply_text: str = ""):
    from database.db import get_tariffs, create_payment
    import secrets, os
    from aiogram.types import LabeledPrice

    if not tariff_name:
        await message.answer("❌ Какой тариф? Напиши: /credits")
        return

    all_tariffs = get_tariffs("tokens") + get_tariffs("premium")
    found = None
    name_lower = tariff_name.lower()
    for t in all_tariffs:
        if t['name'].lower() == name_lower or name_lower in t['name'].lower():
            found = t
            break

    if not found:
        await message.answer(f"❌ Тариф «{tariff_name}» не найден.\n\nВыбери из /credits")
        return

    if reply_text:
        await message.answer(reply_text)

    payload = secrets.token_hex(16)
    plan = found['kind']
    create_payment(user_id, found['stars'], payload, plan)

    provider_token = os.getenv('PROVIDER_TOKEN', '')
    try:
        await message.bot.send_invoice(
            chat_id=user_id,
            title=f"{found['name']} · {found['tokens']} токенов",
            description=f"{found['tokens']} токенов" + (f" · {found['days']} дней" if found['days'] else ""),
            payload=payload,
            provider_token=provider_token,
            currency="XTR",
            prices=[LabeledPrice(label=found['name'], amount=found['stars'])],
            start_parameter="buy_tokens"
        )
    except Exception as e:
        logger.error(f"❌ Инвойс: {e}")
        await message.answer(f"❌ Ошибка оплаты: {str(e)[:150]}")

@router.message(F.text)
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    text = message.text.strip()
    if not text or text.startswith("/"):
        return

    # Умный бэкап отключён (см. smart_backup_worker по расписанию)

    try:
        from backup import trigger_smart_backup
        trigger_smart_backup()
    except Exception:
        pass

    # 1. Проверка блокировок
    user = await asyncio.to_thread(get_user, user_id)
    if user:
        u_dict = dict(user)
        if u_dict.get("is_blocked"):
            state = helpers.user_pages.get(user_id, {})
            if state.get("state") != "waiting_support_message" and not text.startswith("/support"):
                return
                
        if u_dict.get("is_soft_blocked") and not u_dict.get("is_blocked"):
            state = helpers.user_pages.get(user_id, {})
            if state.get("state") != "waiting_support_message" and not text.startswith("/support"):
                await message.answer("🔇 Ваш аккаунт ограничен (Репорт). Доступна только поддержка (/support).")
                return

    state = helpers.user_pages.get(user_id, {})
    state_name = state.get("state")
    # если есть открытый тикет и юзер заблокирован/ограничен — направить в поддержку
    if state_name != "waiting_support_message" and not text.startswith("/"):
        u2 = await asyncio.to_thread(get_user, user_id)
        if u2:
            u2d = dict(u2)
            if u2d.get("is_blocked") or u2d.get("is_soft_blocked"):
                from .support import handle_support_message
                await handle_support_message(message)
                return

    # 2. Поддержка
    if state_name == "waiting_support_message":
        from .support import handle_support_message
        await handle_support_message(message)
        return

    # 2.5. УТОЧНЕНИЕ НАПОМИНАНИЯ
    if state_name == "waiting_reminder_clarification":
        pending = state
        r_text = (pending.get("text") or "").strip()
        r_time = (pending.get("time") or "").strip()
        r_date = (pending.get("date") or "").strip()
        r_repeat = (pending.get("repeat") or "once").strip()
        r_interval = pending.get("repeat_interval") or 0

        t_low = text.strip().lower()
        if "каждый час" in t_low:
            r_repeat = "hourly"
        elif "каждый день" in t_low or "ежедневно" in t_low:
            r_repeat = "daily"
        elif "каждые" in t_low and "мин" in t_low:
            m2 = re.search(r'каждые\s+(\d+)\s*мин', t_low)
            if m2:
                r_repeat = "interval"
                r_interval = int(m2.group(1))

        if not r_text:
            r_text = text.strip()
        if r_text and r_time:
            full_time = helpers.build_reminder_time(r_date, r_time)
            if full_time:
                add_reminder(user_id, r_text, full_time.isoformat(), r_end_time if r_repeat == "interval" else None)
                try:
                    from database.db import db_connection
                    with db_connection() as conn:
                        cur = conn.cursor()
                        cur.execute("UPDATE reminders SET repeat = ?, repeat_interval = ?, end_time = ? WHERE user_id = ? AND text = ? AND time = ?",
                                    (r_repeat, r_interval, r_end_time if r_repeat == "interval" else None, user_id, r_text, full_time.isoformat()))
                except Exception:
                    pass
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"⏰ <b>Напоминание установлено!</b>\n\n📝 {r_text}\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")
                return
        helpers.user_pages[user_id] = {"state": "waiting_reminder_clarification", "text": r_text, "time": r_time, "date": r_date, "repeat": r_repeat, "repeat_interval": r_interval}
        await message.answer("❓ Уточни: что и когда напомнить?")
        return


    # 3. АДМИН-ВВОД
    if state_name in [
        "waiting_broadcast", "waiting_give_tokens", "waiting_promo_code",
        "waiting_user_search", "waiting_admin_reply", "waiting_admin_reply_to_user",
        "waiting_warn_add", "waiting_warn_remove", "waiting_start_dialog_user", 
        "waiting_model_price_edit", "waiting_price_edit", "waiting_price_add",
        "waiting_backup_time", "waiting_tribute_link", "waiting_version_edit", "waiting_give_premium", "waiting_take_premium",
    ]:
        if not is_admin(user_id):
            helpers.user_pages.pop(user_id, None)
            return
        
        if state_name == "waiting_user_search":
            from .admin.users import handle_user_search
            await handle_user_search(message)
            return
        elif state_name == "waiting_model_price_edit":
            from .admin.models import handle_model_price_edit
            await handle_model_price_edit(message)
            return
        elif state_name == "waiting_admin_reply":
            from .admin.support import handle_admin_reply
            await handle_admin_reply(message)
            return
        elif state_name == "waiting_admin_reply_to_user":
            target_id = state.get("target_user_id")
            if not target_id: return
            safe_text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✍️ Ответить", callback_data=f"reply_to_ticket|admin")]])
            try:
                await message.bot.send_message(target_id, f"🛡 <b>Сообщение от поддержки:</b>\n\n{safe_text}", reply_markup=kb)
                await message.answer("✅ Отправлено!", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}", reply_markup=helpers.admin_kb())
            helpers.user_pages.pop(user_id, None)
            return
        elif state_name == "waiting_backup_time":
            from .admin.backup_settings import handle_backup_time
            await handle_backup_time(message)
            return
        elif state_name == "waiting_tribute_link":
            from .admin.prices import handle_tribute_link
            await handle_tribute_link(message)
            return
        elif state_name == "waiting_version_edit":
            from .admin.menu import handle_version_edit
            await handle_version_edit(message)
            return
        elif state_name in ("waiting_give_tokens", "waiting_give_premium", "waiting_take_premium"):
            from .admin.give import handle_give_input
            await handle_give_input(message)
            return
        elif state_name == "waiting_price_edit":
            tid = state.get("tariff_id")
            t = get_tariff(tid)
            try:
                parts = [p.strip() for p in text.split("|")]
                stars = round(int(parts[1]) / 2.0)
                if t['kind'] == "premium":
                    update_tariff(tid, name=parts[0], price_rub=int(parts[1]), stars=stars, tokens=int(parts[2]), days=int(parts[3]))
                else:
                    update_tariff(tid, name=parts[0], price_rub=int(parts[1]), stars=stars, tokens=int(parts[2]))
                await message.answer("✅ Цена обновлена!", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}", reply_markup=helpers.admin_kb())
            helpers.user_pages.pop(user_id, None)
            return
        elif state_name == "waiting_price_add":
            kind = state.get("kind", "tokens")
            try:
                parts = [p.strip() for p in text.split("|")]
                stars = round(int(parts[1]) / 2.0)
                days = int(parts[3]) if kind == "premium" else 0
                add_tariff(kind, parts[0], int(parts[1]), stars, int(parts[2]), days)
                await message.answer("✅ Добавлено!", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}", reply_markup=helpers.admin_kb())
            helpers.user_pages.pop(user_id, None)
            return
        elif state_name == "waiting_promo_code":
            try:
                parts = [p.strip() for p in text.split("|")]
                code = parts[0].upper()
                tokens = int(parts[1])
                days = int(parts[2]) if len(parts) > 2 and parts[2] else 30
                max_uses = int(parts[3]) if len(parts) > 3 and parts[3] else 0
                create_promocode(code, tokens, max_uses, days)
                await message.answer(f"✅ Промокод <code>{code}</code> создан!\nТокены: {tokens}, дней: {days if days > 0 else '∞'}, вводов: {max_uses if max_uses > 0 else '∞'}", reply_markup=helpers.admin_kb())
            except Exception as e:
                await message.answer(f"❌ Ошибка: {e}\n\nФормат: <code>КОД | токены | дни | макс_вводов</code>", reply_markup=helpers.admin_kb())
            helpers.user_pages.pop(user_id, None)
            return
        elif state_name == "waiting_broadcast":
            users = get_all_active_user_ids()
            sent = 0
            for uid in users:
                try:
                    await message.bot.send_message(uid, f"📢 {text}")
                    sent += 1
                    await asyncio.sleep(0.05)
                except Exception: pass
            await message.answer(f"✅ Отправлено: {sent}", reply_markup=helpers.admin_kb())
            helpers.user_pages.pop(user_id, None)
            return
        return

    # 3.5. СВОЯ СУММА STARS
    if state_name == "waiting_stars_amount":
        mode = state.get("mode", "stars")
        try:
            val = int(text.strip())
        except ValueError:
            await message.answer("❌ Введи число.")
            return
        if mode == "stars":
            if val < 1 or val > 500:
                await message.answer("❌ Сумма должна быть от 1 до 500 ⭐.")
                return
            stars = val
            tokens = stars * 15
        else:
            if val < 18 or val > 9000:
                await message.answer("❌ Сумма должна быть от 15 до 7500 токенов.")
                return
            tokens = val
            stars = (tokens + 14) // 15
        helpers.user_pages[user_id] = {"state": "waiting_stars_confirm", "stars": stars, "tokens": tokens}
        await message.answer(
            f"⭐ <b>Подтверждение</b>\n\n"
            f"Ты хочешь купить <b>{stars} ⭐</b>\n"
            f"Получишь: <b>{tokens} токенов</b>\n\n"
            f"Вы уверены?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Да, оплатить", callback_data="stars_confirm_yes")],
                [InlineKeyboardButton(text="❌ Нет, отмена", callback_data="stars_confirm_no")]
            ])
        )
        return    

    if state_name == "waiting_stars_confirm":
        helpers.user_pages.pop(user_id, None)
        await message.answer("Используй кнопки «Да» / «Нет».")
        return

    # 4. ПРОМОКОД (для юзеров)
    if state_name == "waiting_promo_use":
        code = text.strip().upper()
        success, msg = use_promocode(code, user_id)
        await message.answer(msg, reply_markup=helpers.main_menu())
        helpers.user_pages.pop(user_id, None)
        return

    # 5. ОТМЕНА (в контексте активного состояния)
    if state and text.strip().lower() in ("отмена", "передумал", "не хочу", "стоп", "cancel"):
        helpers.user_pages.pop(user_id, None)
        await message.answer("✅ Отменено", reply_markup=helpers.main_menu(user_id))
        return

    # 5.1. /cancel
    if text.strip() == "/cancel":
        helpers.user_pages.pop(user_id, None)
        await message.answer("✅ Отменено", reply_markup=helpers.main_menu())
        return

    # 6. ВВОД ИМЕНИ
    if state_name == "waiting_name":
        set_user_name(user_id, text[:50])
        helpers.user_pages.pop(user_id, None)
        await message.answer(f"Ок, <b>{text[:50]}</b>! Приятно познакомиться 😊")
        from .start import start_cmd
        await start_cmd(message)
        return

    # 7. ВЫБОР МОДЕЛИ
    ask_model = (await asyncio.to_thread(get_setting, f"ask_model_{user_id}")) != "no"

    if ask_model:
        user = await asyncio.to_thread(get_user, user_id)
        plan = dict(user).get("plan", "basic") if user else "basic"
        balance = await asyncio.to_thread(get_tokens, user_id)
        current_model = get_model_setting("text_chat") or "gpt-4.1-nano"

        await message.answer(
            f"🧠 Выбери модель:",
            reply_markup=helpers.model_choice_kb("text_chat", current_model, plan, balance)
        )
        helpers.user_pages[user_id] = {"state": "waiting_model_choice", "pending_text": text}
        return

    await process_text(message, user_id, text, state)


async def process_text(message: types.Message, user_id: int, text: str, state: dict):
    from utils.user_storage import append_history
    current_model = get_model_setting("text_chat") or "gpt-4.1-nano"
    cost = helpers.MODEL_COSTS.get(current_model, 1)

    if not helpers.can_use_model(user_id, current_model):
        await message.answer(f"🔒 Модель <b>{helpers.MODEL_NAMES.get(current_model)}</b> доступна только на Premium или с токенами.\n\n💎 Оформи: /credits")
        return

    balance = get_tokens(user_id)
    if balance < cost:
        await message.answer(f"❌ Не хватает токенов: нужно <b>{cost}</b>, у тебя <b>{balance}</b>.\n\n💎 Пополни: /credits")
        return

    status_msg = await message.answer("🤔 Думаю...")
    reminder_state = state if state.get("state") == "waiting_reminder_clarification" else None
    result = None
    try:
        result = await asyncio.to_thread(smart_reply, user_id, text, reminder_state)
    except Exception as e:
        logger.error(f"❌ smart_reply [{user_id}]: {e}", exc_info=True)

    try: await status_msg.delete()
    except: pass

    if not result or not result.get("reply"):
        await message.answer("😔 Не смог ответить. Токены не списаны. Попробуй ещё раз.")
        return

    if not await asyncio.to_thread(spend_tokens, user_id, cost):
        await message.answer("❌ Не удалось списать токены. Попробуй ещё раз.")
        return

    try:
        from database.db import log_model_usage, increment_counter
        await asyncio.to_thread(log_model_usage, user_id, current_model, cost)
        await asyncio.to_thread(increment_counter, user_id, "texts_total")
    except: pass

    action = result.get("action", "reply")
    logger.info(f"📤 [{user_id}] action={action}")

    if action == "show_profile":
        from .profile import show_profile
        await show_profile(message)
        return
    if action == "show_balance":
        from .balance import balance_cmd
        await balance_cmd(message)
        return
    if action == "show_referral":
        await _open_referral(message)
        return
    if action == "show_prices":
        from .payments import prices_text, prices_kb
        from .balance import balance_cmd
        await message.answer(prices_text(), reply_markup=prices_kb())
        await balance_cmd(message)
        return
    if action == "show_credits":
        from .payments import buy_tokens_screen
        await buy_tokens_screen(message=message)
        return
    if action == "show_help":
        from .help import HELP_TEXT
        await message.answer(HELP_TEXT, reply_markup=helpers.main_menu())
        return
    if action == "buy_tariff":
        tariff_name = (result.get("tariff_name") or "").strip()
        await _buy_tariff_by_name(message, user_id, tariff_name, result.get("reply", ""))
        return

    if action == "reply":
        reply_text = result.get("reply", "Не понял.")

        # Жёсткая пост-обработка: убрать рекламу/цены/повторы
        # 1. Убрать предложения с рекламой
        ad_patterns = [
            r'[^.!?\n]*?(токен|₽|руб|тариф|пакет|подписк|Premium|премиум|Stars|⭐|купи|пополни|лей)[^.!?\n]*?[.!?]?',
        ]
        for pat in ad_patterns:
            reply_text = re.sub(pat, '', reply_text, flags=re.IGNORECASE)

        # 2. Убрать повторы подряд (если одно и то же предложение дважды)
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', reply_text) if s.strip()]
        uniq = []
        for s in sentences:
            if not uniq or uniq[-1].lower() != s.lower():
                uniq.append(s)
        reply_text = " ".join(uniq)

        reply_text = reply_text.strip()
        if not reply_text:
            reply_text = "Готово! Если нужны цены — /prices"

        await message.answer(reply_text)
        try:
            from utils.user_storage import append_history
            append_history(user_id, "user", text)
            append_history(user_id, "assistant", reply_text)
        except Exception:
            pass
        if reminder_state:
            helpers.user_pages.pop(user_id, None)
        try:
            from .bonus import notify_achievements
            await notify_achievements(message.bot, user_id)
        except Exception:
            pass
        return


    if action == "generate_image":
        try:
            append_history(user_id, "user", text)
            append_history(user_id, "assistant", f"[картинка: {result.get('prompt', text)[:60]}]")
        except Exception:
            pass
        await generate_image(message, result.get("prompt", text), user_id)
        return

    if action == "set_reminder":
        # если LLM сказала "установлено", но нет ни reminders, ни time — уточнить
        _rl = result.get("reminders")
        _rt = (result.get("time") or "").strip()
        _rx = (result.get("text") or "").strip()
        if not _rl and not _rt:
            helpers.user_pages[user_id] = {"state": "waiting_reminder_clarification",
                                            "text": _rx, "time": "", "date": (result.get("date") or "").strip(),
                                            "question": "На когда и что напомнить?"}
            await message.answer("❓ Уточни: на когда и что напомнить?\n\nНапример: «на 12:00 и на 13:00 помыть пол» или «через 2 часа позвонить».")
            return

        from .reminders import _limit as _rem_limit
        _lim = _rem_limit(user_id)
        _cur = len(get_user_reminders(user_id) or [])
        _free = max(0, _lim - _cur) if _lim < 999999 else 999

        reminders_list = result.get("reminders")
        if reminders_list and isinstance(reminders_list, list):
            added = 0
            skipped = 0
            for rem in reminders_list:
                if added >= _free:
                    skipped += 1
                    continue
                r_text = (rem.get("text") or "").strip()
                r_time = (rem.get("time") or "").strip()
                r_date = (rem.get("date") or "").strip()
                r_repeat = (rem.get("repeat") or "once").strip()
                r_interval = rem.get("repeat_interval") or 0
                r_end_time = (rem.get("end_time") or "").strip()
                if r_text and r_time:
                    full_time = helpers.build_reminder_time(r_date, r_time)
                    if full_time:
                        add_reminder(user_id, r_text, full_time.isoformat(), r_end_time if r_repeat == "interval" else None)
                        try:
                            from database.db import db_connection
                            with db_connection() as conn:
                                cur = conn.cursor()
                                cur.execute("UPDATE reminders SET repeat = ?, repeat_interval = ?, end_time = ? WHERE user_id = ? AND text = ? AND time = ?",
                                            (r_repeat, r_interval, r_end_time if r_repeat == "interval" else None, user_id, r_text, full_time.isoformat()))
                        except Exception:
                            pass
                        added += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1
            helpers.user_pages.pop(user_id, None)
            if added:
                msg = f"⏰ <b>Установлено напоминаний: {added}</b>"
                if skipped:
                    msg += f"\n⚠️ Не влезло (лимит {_lim}): {skipped}"
                await message.answer(msg)
            else:
                if _free <= 0:
                    await message.answer(f"❌ Лимит напоминаний: {_lim}. Удали лишние или купи Premium.")
                else:
                    await message.answer("❌ Не смог разобрать напоминания. Попробуй по одному.")
            return

        # одиночное
        r_text = (result.get("text") or "").strip()
        r_time = (result.get("time") or "").strip()
        r_date = (result.get("date") or "").strip()
        need_clar = result.get("need_clarification", False)
        question = result.get("question", "")
        reply_text = result.get("reply", "")

        helpers.user_pages[user_id] = {"state": "waiting_reminder_clarification", "text": r_text, "time": r_time, "date": r_date, "question": question}

        if need_clar:
            await message.answer(reply_text or f"❓ {question}" or "❓ Уточни.")
            return

        r_repeat = (result.get("repeat") or "once").strip()
        r_end_time = (result.get("end_time") or "").strip()
        if r_repeat == "interval" and not r_time:
            helpers.user_pages[user_id] = {"state": "waiting_reminder_clarification", "text": (result.get("text") or "").strip(), "time": "", "date": "", "question": "С какого времени начать?"}
            await message.answer("❓ Уточни: с какого времени начать повтор?")
            return
        r_interval = result.get("repeat_interval") or 0
        if r_text and r_time:
            if _free <= 0:
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"❌ Лимит напоминаний: {_lim}. Удали лишние или купи Premium.")
                return
            full_time = helpers.build_reminder_time(r_date, r_time)
            if full_time:
                add_reminder(user_id, r_text, full_time.isoformat(), r_end_time if r_repeat == "interval" else None)
                try:
                    from database.db import db_connection
                    with db_connection() as conn:
                        cur = conn.cursor()
                        cur.execute("UPDATE reminders SET repeat = ?, repeat_interval = ?, end_time = ? WHERE user_id = ? AND text = ? AND time = ?",
                                    (r_repeat, r_interval, r_end_time if r_repeat == "interval" else None, user_id, r_text, full_time.isoformat()))
                except Exception:
                    pass
                helpers.user_pages.pop(user_id, None)
                await message.answer(f"⏰ <b>Напоминание установлено!</b>\n\n📝 {r_text}\n🕐 {full_time.strftime('%d.%m.%Y %H:%M')}")
                return
        await message.answer(reply_text or f"❓ {question}" or "❓ Уточни.")
        return

    if action == "cancel_reminder":
        helpers.user_pages.pop(user_id, None)
        await message.answer(result.get("reply", "✅ Отменено"), reply_markup=helpers.main_menu())
        return
    if action == "delete_reminder":
        target = result.get("text", "")
        if target:
            delete_reminder_by_text(user_id, target)
            await message.answer(f"✅ Удалено: {target}")
        else: await message.answer("❌ Не понял")
        return
    if action == "delete_all_reminders":
        delete_all_reminders(user_id)
        await message.answer("🗑️ Все удалены")
        return
    if action == "list_reminders":
        from .reminders import list_reminders_msg
        await list_reminders_msg(message)
        return
    if action == "search_web":
        search_status = await message.answer("🔍 Ищу...")
        answer = await asyncio.to_thread(search_web, result.get("query", text))
        await search_status.edit_text(f"🔍 {answer}")
        return
    if action == "change_name":
        new_name = (result.get("name") or "").strip()
        if new_name:
            from utils.user_storage import set_user_name
            await asyncio.to_thread(set_user_name, user_id, new_name[:50])
            await message.answer(result.get("reply", f"Ок, теперь ты {new_name}! 😊"))
        else:
            await message.answer("❌ Не понял новое имя. Попробуй: «меня зовут Илья»")
        return

    if action == "remember":
        fact = result.get("fact", "").strip()
        reply_text = result.get("reply", "").strip()
        if fact: add_fact(user_id, fact)
        await message.answer(reply_text or "Запомнил 😊")
        return

    await message.answer(result.get("reply", "Не понял."))

# CALLBACKS (pickmodel, always, change_model) остаются как были, они не тронуты
@router.callback_query(F.data.startswith("pickmodel|"))
async def pick_model_cb(callback: types.CallbackQuery):
    parts = callback.data.split("|")
    if len(parts) < 3: return
    task = parts[1]
    model_id = parts[2]

    if not helpers.can_use_model(callback.from_user.id, model_id):
        await helpers.safe_answer(callback, "🔒 Модель недоступна", show_alert=True)
        return
    set_model_setting(task, model_id)
    if task == "image_generate": set_setting(f"ask_image_model_{callback.from_user.id}", "no")
    elif task == "text_chat": set_setting(f"ask_model_{callback.from_user.id}", "no")

    try:
        save_user_settings(callback.from_user.id, ask_model=get_setting(f"ask_model_{callback.from_user.id}") or "yes", ask_image_model=get_setting(f"ask_image_model_{callback.from_user.id}") or "yes", text_chat=get_model_setting("text_chat"), image_generate=get_model_setting("image_generate"))
    except: pass

    state = helpers.user_pages.get(callback.from_user.id, {})
    pending_text = state.get("pending_text")
    pending_prompt = state.get("pending_prompt")

    if pending_text:
        helpers.user_pages.pop(callback.from_user.id, None)
        try: await callback.message.delete()
        except: pass
        await process_text(callback.message, callback.from_user.id, pending_text, {})
    elif pending_prompt:
        helpers.user_pages.pop(callback.from_user.id, None)
        try: await callback.message.delete()
        except: pass
        await generate_image(callback.message, pending_prompt, callback.from_user.id)
    else:
        try: await callback.message.edit_text(f"✅ Модель: <b>{helpers.MODEL_NAMES.get(model_id, model_id)}</b>")
        except: pass
    await helpers.safe_answer(callback)

@router.callback_query(F.data.startswith("always|"))
async def always_model_cb(callback: types.CallbackQuery):
    task = callback.data.replace("always|", "")
    if task == "image_generate":
        set_setting(f"ask_image_model_{callback.from_user.id}", "no")
    else:
        set_setting(f"ask_model_{callback.from_user.id}", "no")
    try:
        save_user_settings(callback.from_user.id, ask_model=get_setting(f"ask_model_{callback.from_user.id}") or "yes", ask_image_model=get_setting(f"ask_image_model_{callback.from_user.id}") or "yes")
    except: pass
    state = helpers.user_pages.get(callback.from_user.id, {})
    pending_text = state.get("pending_text")
    pending_prompt = state.get("pending_prompt")
    if pending_text:
        helpers.user_pages.pop(callback.from_user.id, None)
        try: await callback.message.delete()
        except: pass
        await process_text(callback.message, callback.from_user.id, pending_text, {})
    elif pending_prompt:
        helpers.user_pages.pop(callback.from_user.id, None)
        try: await callback.message.delete()
        except: pass
        await generate_image(callback.message, pending_prompt, callback.from_user.id)
    else:
        try: await callback.message.edit_text("✅ Больше не спрашиваю.")
        except: pass
    await helpers.safe_answer(callback)

@router.callback_query(F.data == "change_model")
async def change_model_cb(callback: types.CallbackQuery):
    try: await callback.message.edit_text("⚙️ Смена модели\n\nВыбери, что менять:", reply_markup=helpers.change_model_kb())
    except: await callback.message.answer("⚙️ Смена модели\n\nВыбери, что менять:", reply_markup=helpers.change_model_kb())
    await helpers.safe_answer(callback)

@router.callback_query(F.data == "change_model_text")
async def change_model_text_cb(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    plan = dict(user).get("plan", "basic") if user else "basic"
    balance = get_tokens(callback.from_user.id)
    current = get_model_setting("text_chat") or "gpt-4.1-nano"
    try: await callback.message.edit_text(f"🧠 Выбери текстовую модель:", reply_markup=helpers.model_choice_kb("text_chat", current, plan, balance))
    except: await callback.message.answer(f"🧠 Выбери текстовую модель:", reply_markup=helpers.model_choice_kb("text_chat", current, plan, balance))
    await helpers.safe_answer(callback)

@router.callback_query(F.data == "change_model_image")
async def change_model_image_cb(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    plan = dict(user).get("plan", "basic") if user else "basic"
    balance = get_tokens(callback.from_user.id)
    current = get_model_setting("image_generate") or "flux-schnell"
    try: await callback.message.edit_text(f"🎨 Выбери модель для картинок:", reply_markup=helpers.model_choice_kb("image_generate", current, plan, balance))
    except: await callback.message.answer(f"🎨 Выбери модель для картинок:", reply_markup=helpers.model_choice_kb("image_generate", current, plan, balance))
    await helpers.safe_answer(callback)
