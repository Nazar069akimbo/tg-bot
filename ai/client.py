import os
import json
import re
import logging
import requests
from datetime import datetime, timedelta
from openai import OpenAI
from database.db import get_setting, get_model_setting, get_tariffs

logger = logging.getLogger(__name__)

ADMIN_EMAIL = "mychannell069@gmail.com"


def get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("❌ OPENAI_API_KEY не найден")
        return None
    try:
        return OpenAI(api_key=api_key, base_url="https://openai.bothub.chat/v1")
    except Exception as e:
        logger.error(f"❌ Ошибка клиента: {e}")
        return None


def _get_user_context(user_id: int, ask_about_self: bool = False):
    try:
        from utils.user_storage import load_profile, get_recent_history
        profile = load_profile(user_id)
        prefs = profile.get("preferences", {}) if profile else {}
        lines = []
        if profile.get("name"):
            lines.append(f"Имя: {profile['name']}")
        if ask_about_self:
            facts = prefs.get("facts", [])
            if facts:
                lines.append("Факты:")
                for f in facts[-5:]:
                    lines.append(f"  - {f}")
        history = get_recent_history(user_id, limit=10)
        return "\n".join(lines), history
    except Exception as e:
        logger.warning(f"⚠️ Контекст [{user_id}]: {e}")
        return "", []


def _try_model(client, m, messages, max_tokens=600, allow_reasoning=False):
    try:
        resp = client.chat.completions.create(
            model=m, messages=messages, max_tokens=max_tokens, temperature=0.4
        )
        choice = resp.choices[0]
        msg_obj = choice.message
        content = getattr(msg_obj, "content", None)
        if content and content.strip():
            return content.strip()
        if allow_reasoning:
            reasoning = getattr(msg_obj, "reasoning_content", None)
            if reasoning and reasoning.strip():
                return reasoning.strip()
        return None
    except Exception as e:
        logger.error(f"❌ {m}: {e}")
        return None


def _fallback_models(primary):
    all_models = [primary, "gpt-4.1-nano", "deepseek-v4-flash", "gpt-4.1-mini"]
    seen = set()
    result = []
    for m in all_models:
        if m and m not in seen:
            seen.add(m)
            result.append(m)
    return result


def smart_reply(user_id: int, text: str, reminder_state: dict = None) -> dict:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return {"action": "reply", "reply": "⚠️ Сервис недоступен. Напиши админу: " + ADMIN_EMAIL}

    client = get_openai_client()
    if not client:
        return {"action": "reply", "reply": "⚠️ Сервис недоступен. Напиши админу: " + ADMIN_EMAIL}

    user_model = get_model_setting("text_chat") or "gpt-4.1-nano"

    low = text.lower()
    ask_about_self = any(k in low for k in ("что я люблю", "что ты обо мне", "что я за", "помнишь обо мне", "что знаешь обо мне"))

    context, history = _get_user_context(user_id, ask_about_self=ask_about_self)
    # Лимит и кол-во напоминаний (для промпта)
    reminders_limit_for_prompt = "∞"
    reminders_used_for_prompt = 0
    try:
        from database.db import get_user as _gu, get_user_reminders as _gur
        _u = _gu(user_id)
        _plan = dict(_u).get("plan", "basic") if _u else "basic"
        _lim_map = {"basic": 2, "premium": 20, "premium_plus": 999999}
        _lim = _lim_map.get(_plan, 2)
        reminders_limit_for_prompt = "∞" if _lim >= 999999 else str(_lim)
        try:
            reminders_used_for_prompt = len(_gur(user_id) or [])
        except Exception:
            reminders_used_for_prompt = 0
    except Exception:
        pass


    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M (%A)")
    today_str = now.strftime("%Y-%m-%d")
    tomorrow_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    reminder_context = ""
    if reminder_state:
        reminder_context = f"""
АКТИВНЫЙ ДИАЛОГ НАПОМИНАНИЯ (НЕ переспрашивай заполненные поля!):
- text: {reminder_state.get('text', '')!r}
- time: {reminder_state.get('time', '')!r}
- date: {reminder_state.get('date', '')!r}
- repeat: {reminder_state.get('repeat', 'once')!r}
Последний вопрос: {reminder_state.get('question', '')!r}
"""

    system_prompt = f"""Ты — ИИ-ассистент Telegram-бота Vertex AI. Верни ТОЛЬКО JSON.

СЕЙЧАС: {now_str}
СЕГОДНЯ: {today_str}, ЗАВТРА: {tomorrow_str}

О ПОЛЬЗОВАТЕЛЕ:
{context if context else "(пока ничего)"}
{reminder_context}
НАПОМИНАНИЯ: лимит {reminders_limit_for_prompt}, уже стоит {reminders_used_for_prompt}. Не ставь больше, чем (лимит − уже стоит).

Формат JSON:
{{
  "action": "reply | generate_image | set_reminder | cancel_reminder | delete_reminder | delete_all_reminders | list_reminders | search_web | remember | change_name | show_profile | show_balance | show_referral | show_prices | show_credits | show_help | buy_tariff",
  "reply": "текст для пользователя (ВСЕГДА заполняй)",
  "prompt": "...", "text": "...", "time": "HH:MM", "date": "YYYY-MM-DD",
  "repeat": "once | daily | hourly | interval",
  "end_time": "HH:MM (конец для interval)",
  "repeat_interval": 0,
  "reminders": [{{"text": "...", "time": "HH:MM", "date": "...", "repeat": "once"}}],
  "need_clarification": true/false, "question": "...",
  "query": "...", "fact": "...",
  "tariff_name": "Старт | Базовый | Выгодный | Профи | Максимум | Premium | Premium+",
  "name": "новое имя (для change_name)"
}}

ДЕЙСТВИЯ:
- reply — просто ответ. Поле "reply".
- generate_image — картинка. Поле "prompt".
- set_reminder — напоминание. Поля text/time/date/repeat/repeat_interval.
- remember — запомнить. Поле "fact" И "reply".
- change_name — сменить имя. Поле "name" И "reply".
- search_web — поиск. Поле "query".
- delete_reminder / delete_all_reminders / list_reminders / cancel_reminder.
- show_profile / show_balance / show_referral / show_prices / show_credits / show_help.
- buy_tariff — выставить счёт. Поле "tariff_name" = точное имя тарифа.

ПРАВИЛА (строго):
1. ВСЕГДА заполняй "reply" — живой текст.
2. Отвечай ТОЛЬКО на последнее сообщение пользователя. НЕ возвращайся к прошлым темам, если пользователь сам не спросил.
3. НЕ упоминай цены, тарифы, пакеты, подписки, «токены», «₽», «Stars», «⭐», «Premium», «купи», «пополни» в тексте reply — если пользователь НЕ спросил об этом явно. Если спросил о ценах — верни action="show_prices". Если хочет купить — action="show_credits" или action="buy_tariff".
4. НЕ повторяй один и тот же ответ. Если не знаешь — скажи «Не знаю» или «Не уверен».
5. НЕ выдумывай факты. Если в «О ПОЛЬЗОВАТЕЛЕ» нет фактов — не говори «ты любишь X».
6. При активном напоминании — не переспрашивай уже собранные поля.
7. Невалидное время (24:61) → reply="24:61 — такого времени не существует." + need_clarification=true.
8. «сегодня» → date="today", «завтра» → date="tomorrow".
9. Напоминания:
- Одно: action="set_reminder", поля "text", "time" (HH:MM), "date", "repeat".
- Несколько в одном сообщении (например, «на 12:00 и на 13:00 помыть пол»): action="set_reminder", поле "reminders": [{{"text": "...", "time": "HH:MM", "date": "...", "repeat": "..."}}, ...]. НЕ дублируй их в "text"/"time".
- Если не хватает времени или текста — need_clarification=true, question="...", reply="Уточни: ...". НЕ пиши «установлено», пока не заполнил поля.
- В reply пиши «Установлено», ТОЛЬКО если реально вернул "reminders" (или "text"+"time").
- «каждый час» → repeat="hourly". «каждый день» → repeat="daily". «каждые N минут» → repeat="interval", repeat_interval=N, time="HH:MM" (начало), end_time="HH:MM" (конец, если указан диапазон). «каждые 30 минут с 12 до 15» → repeat="interval", repeat_interval=30, time="12:00", end_time="15:00".
10. remember: «я люблю X» → fact="пользователь любит X", reply="Круто! Запомнил 😊".
11. change_name: «меня зовут Илья» / «смени имя на Илья» → action="change_name", name="Илья", reply="Ок, теперь ты Илья! 😊".
12. Если пользователь опровергает факт («я не люблю морковку» после «люблю морковку») → action="remember", fact="не любит морковку", reply="Понял, исправил!".
13. Соблюдай грамматику русского языка. «Тебя зовут X» (не «Вы зовут X»).
14. Если пользователь отвечает «да» / «ага» на твоё предложение — ВЫПОЛНИ предложенное, не переспрашивай.
15. Общайся дружелюбно, тепло, по-человечески. Умеренно эмодзи. Без канцелярита.

Отвечай ТОЛЬКО JSON."""

    messages = [{"role": "system", "content": system_prompt}]
    for msg in history:
        role = "user" if msg.get("role") == "user" else "assistant"
        messages.append({"role": role, "content": msg.get("text", "")})
    messages.append({"role": "user", "content": text})

    raw = None
    for m in _fallback_models(user_model):
        raw = _try_model(client, m, messages, allow_reasoning=False)
        if raw:
            break

    if not raw:
        return {"action": "reply", "reply": "😔 Не смог ответить. Попробуй ещё раз."}

    json_match = re.search(r'\{.*\}', raw, re.DOTALL)
    if not json_match:
        return {"action": "reply", "reply": raw}

    try:
        data = json.loads(json_match.group())
    except Exception as e:
        logger.error(f"❌ JSON: {e}")
        return {"action": "reply", "reply": raw}

    logger.info(f"🧠 [{user_id}] {data.get('action', 'reply')} | {str(data.get('reply', ''))[:60]}")
    return data


def search_web(query):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return "⚠️ Сервис недоступен"
    client = get_openai_client()
    if not client:
        return "⚠️ Сервис недоступен"

    user_model = get_model_setting("text_chat") or "gpt-4.1-nano"
    messages = [
        {"role": "system", "content": "Ты — поисковый ассистент. Найди актуальную информацию и дай краткий ответ."},
        {"role": "user", "content": query}
    ]
    for m in _fallback_models(user_model):
        answer = _try_model(client, m, messages, max_tokens=500, allow_reasoning=True)
        if answer:
            return answer
    return "Не смог найти информацию."