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


def _get_prices_context():
    """Актуальный прайс-лист из БД для системного промпта."""
    try:
        tokens_tariffs = get_tariffs("tokens")
        premium_tariffs = get_tariffs("premium")
    except Exception as e:
        logger.warning(f"⚠️ Не получил тарифы: {e}")
        return ""

    lines = []
    if tokens_tariffs:
        lines.append("ПАКЕТЫ ТОКЕНОВ:")
        for t in tokens_tariffs:
            lines.append(f"  • {t['name']} — {t['price_rub']}₽ = {t['tokens']} токенов ({t['stars']} ⭐)")
    if premium_tariffs:
        lines.append("")
        lines.append("ПОДПИСКИ:")
        for t in premium_tariffs:
            lines.append(f"  • {t['name']} — {t['price_rub']}₽ / {t['days']} дней ({t['stars']} ⭐), +{t['tokens']} токенов")
    return "\n".join(lines)


def _get_user_context(user_id: int):
    try:
        from utils.user_storage import load_profile, get_recent_history
        profile = load_profile(user_id)
        prefs = profile.get("preferences", {}) if profile else {}
        lines = []
        if profile.get("name"):
            lines.append(f"Имя: {profile['name']}")
        facts = prefs.get("facts", [])
        if facts:
            lines.append("Факты:")
            for f in facts[-30:]:
                lines.append(f"  - {f}")
        history = get_recent_history(user_id, limit=20)
        return "\n".join(lines), history
    except Exception as e:
        logger.warning(f"⚠️ Контекст [{user_id}]: {e}")
        return "", []


def _try_model(client, m, messages, max_tokens=600, allow_reasoning=False):
    """
    allow_reasoning=False (по умолчанию) — возвращаем ТОЛЬКО content.
    Это критично для шага разбора намерения: reasoning_content — не JSON.
    """
    try:
        resp = client.chat.completions.create(
            model=m, messages=messages, max_tokens=max_tokens, temperature=0.3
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
    """Разбор намерения + ответ."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return {"action": "reply", "reply": "⚠️ Сервис недоступен. Напиши админу: " + ADMIN_EMAIL}

    client = get_openai_client()
    if not client:
        return {"action": "reply", "reply": "⚠️ Сервис недоступен. Напиши админу: " + ADMIN_EMAIL}

    user_model = get_model_setting("text_chat") or "gpt-4.1-nano"

    context, history = _get_user_context(user_id)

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
Последний вопрос: {reminder_state.get('question', '')!r}
"""

    prices_context = _get_prices_context()

    system_prompt = f"""Ты — ИИ-ассистент Telegram-бота Vertex AI. Верни ТОЛЬКО JSON.

СЕЙЧАС: {now_str}
СЕГОДНЯ: {today_str}, ЗАВТРА: {tomorrow_str}

О ПОЛЬЗОВАТЕЛЕ:
{context if context else "(пока ничего)"}
{reminder_context}

ЦЕНЫ: не пиши цифры в ответе. Если юзер спрашивает о ценах — верни action="show_prices" (бот сам покажет). Если хочет купить — action="show_credits" или action="buy_tariff".

Формат JSON:
{{
  "action": "reply | generate_image | set_reminder | cancel_reminder | delete_reminder | delete_all_reminders | list_reminders | search_web | remember | change_name | show_profile | show_balance | show_referral | show_prices | show_credits | show_help | buy_tariff",
  "reply": "текст для пользователя (ВСЕГДА заполняй)",
  "prompt": "...", "text": "...", "time": "HH:MM", "date": "YYYY-MM-DD",
  "need_clarification": true/false, "question": "...",
  "query": "...", "fact": "...",
  "tariff_name": "Старт | Базовый | Выгодный | Профи | Максимум | Premium | Premium+",
  "name": "новое имя (для change_name)"
}}

ДЕЙСТВИЯ:
- reply — просто ответ. Поле "reply".
- generate_image — картинка. Поле "prompt".
- set_reminder — напоминание. Поля text/time/date.
- remember — запомнить. Поле "fact" И "reply".
- search_web — поиск. Поле "query".
- delete_reminder / delete_all_reminders / list_reminders / cancel_reminder.
- show_profile — открыть профиль.
- show_balance — открыть баланс.
- show_referral — открыть рефералку.
- show_prices — открыть цены.
- show_credits — открыть экран покупки токенов.
- show_help — открыть помощь.
- buy_tariff — ВЫБИТЬ ИНВОЙС. Поле "tariff_name" = точное имя тарифа.

ПРАВИЛА:
1. ВСЕГДА заполняй "reply" — живой текст.
2. При активном напоминании — не переспрашивай уже собранные поля.
3. Невалидное время (24:61) → reply="24:61 — такого времени не существует." + need_clarification=true.
4. "сегодня" → date="today", "завтра" → date="tomorrow".
5. Вопросы о хобби/имени → action="reply", используй "О ПОЛЬЗОВАТЕЛЕ".
6. remember: "я люблю X" → fact="пользователь любит X", reply="Круто! Запомнил 😊".
7. Вопросы о цене, подписке, тарифах → отвечай ТОЧНЫМИ цифрами из «АКТУАЛЬНЫЕ ЦЕНЫ БОТА». НЕ выдумывай.
7a. КАТЕГОРИЧЕСКИ НЕ упоминай цены, тарифы, пакеты токенов, подписки, «купи токены», «₽», «токенов» в тексте reply. Если юзер спрашивает о ценах — верни action="show_prices". Если хочет купить — action="show_credits" или action="buy_tariff". В reply — только живой ответ без цифр и рекламы.
17. Если пользователь просит изменить имя (например, «меня зовут Илья», «смени имя на Илья», «зови меня Илья») — верни action="change_name", поле "name" = новое имя, и "reply" = живой ответ (например, «Ок, теперь ты Илья! 😊»).
8. ЕСЛИ ЮЗЕР ГОВОРИТ «куплю», «хочу купить», «готов купить», «давай», «беру», «оформляй» — это action="buy_tariff", поле "tariff_name" = конкретный тариф (например "Старт", "Базовый", "Premium"). Если тариф не назван — action="reply" с уточнением «какой тариф?».
9. «Покажи профиль», «мой профиль» → action="show_profile".
10. «Баланс», «сколько токенов» → action="show_balance".
11. «Рефералы», «пригласить друга» → action="show_referral".
12. «Цены», «сколько стоит всё» → action="show_prices".
13. «Купить токены», «купить пакет» (без конкретного тарифа) → action="show_credits".


18. Общайся дружелюбно, тепло и по-человечески. Можно на «ты», если пользователь не просит иначе. Умеренно используй эмодзи. Избегай канцелярита и сухих ответов.

Отвечай ТОЛЬКО JSON."""

    messages = [{"role": "system", "content": system_prompt}]
    for msg in history:
        role = "user" if msg.get("role") == "user" else "assistant"
        messages.append({"role": role, "content": msg.get("text", "")})
    messages.append({"role": "user", "content": text})

    # ШАГ 1: Разбор намерения (reasoning НЕ используем — он не JSON)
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

    action = data.get("action", "reply")

    # ШАГ 2: Перегенерация ответа другой моделью (только для reply)
    if action == "reply" and user_model and user_model != "gpt-4.1-nano":
        reply_prompt = f"""Ответь пользователю кратко и живо.

Сообщение пользователя: {text}

Контекст о пользователе:
{context if context else "(нет данных)"}

Цены бота:
{prices_context if prices_context else "(нет данных)"}

Ответь 1-3 предложениями, без markdown и звёздочек. Учитывай контекст и точные цены."""

        messages2 = [
            {"role": "system", "content": "Ты — Vertex AI, дружелюбный ассистент. Отвечай кратко и по делу."},
            {"role": "user", "content": reply_prompt}
        ]

        for m in _fallback_models(user_model):
            answer = _try_model(client, m, messages2, max_tokens=400)
            if answer:
                data["reply"] = answer.strip()
                logger.info(f"🧠 [{user_id}] Ответ от {m}")
                break

    logger.info(f"🧠 [{user_id}] {action} | {data.get('reply', '')[:60]}")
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
        # Для поиска reasoning допустим — это не JSON-парсинг
        answer = _try_model(client, m, messages, max_tokens=500, allow_reasoning=True)
        if answer:
            return answer
    return "Не смог найти информацию."
