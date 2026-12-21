import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def read(path):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"ERROR: {path} not found")
        return None, None
    with open(full, "r", encoding="utf-8") as f:
        return full, f.read()


def write(full, content, path):
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"SAVED: {path}")


def patch_file(path, replacements):
    full, content = read(path)
    if content is None:
        return False
    orig = content
    changed = 0
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new, 1)
            print(f"OK: {path} -> replaced: {old[:60]!r}")
            changed += 1
        else:
            print(f"SKIP: {path} -> not found: {old[:60]!r}")
    if content != orig:
        write(full, content, path)
        return True
    print(f"NOCHANGE: {path}")
    return False


print("=== Patching handlers/image.py ===")
patch_file("handlers/image.py", [
    # has_no_watermark
    ("        no_wm = has_no_watermark(user_id)\n",
     "        no_wm = await asyncio.to_thread(has_no_watermark, user_id)\n"),
    ("        if not has_no_watermark(user_id):\n",
     "        if not await asyncio.to_thread(has_no_watermark, user_id):\n"),
    # get_user
    ("        user = get_user(user_id)\n",
     "        user = await asyncio.to_thread(get_user, user_id)\n"),
    # get_tokens
    ("        balance = get_tokens(user_id)\n",
     "        balance = await asyncio.to_thread(get_tokens, user_id)\n"),
    # get_model_setting (two occurrences)
    ("        current_model = get_model_setting(\"image_generate\") or \"flux-schnell\"\n",
     "        current_model = (await asyncio.to_thread(get_model_setting, \"image_generate\")) or \"flux-schnell\"\n"),
    ("    current_model = get_model_setting(\"image_generate\") or \"flux-schnell\"\n",
     "    current_model = (await asyncio.to_thread(get_model_setting, \"image_generate\")) or \"flux-schnell\"\n"),
    # get_setting
    ("    ask_model = get_setting(f\"ask_image_model_{user_id}\") != \"no\"\n",
     "    ask_model = (await asyncio.to_thread(get_setting, f\"ask_image_model_{user_id}\")) != \"no\"\n"),
    # spend_tokens
    ("    spend_tokens(user_id, image_cost)\n",
     "    await asyncio.to_thread(spend_tokens, user_id, image_cost)\n"),
    # save_image_to_history
    ("        image_id, session_id = save_image_to_history(user_id=user_id, prompt=prompt, enhanced_prompt=enhanced, model=current_model, image_data=img_data)\n",
     "        image_id, session_id = await asyncio.to_thread(save_image_to_history, user_id=user_id, prompt=prompt, enhanced_prompt=enhanced, model=current_model, image_data=img_data)\n"),
    # log_model_usage
    ("        log_model_usage(user_id, current_model, image_cost)\n",
     "        await asyncio.to_thread(log_model_usage, user_id, current_model, image_cost)\n"),
    # increment_counter
    ("            increment_counter(user_id, \"images_total\")\n",
     "            await asyncio.to_thread(increment_counter, user_id, \"images_total\")\n"),
    # buy_no_watermark
    ("    buy_no_watermark(user_id)\n",
     "    await asyncio.to_thread(buy_no_watermark, user_id)\n"),
    # spend_tokens(10) in buy_no_watermark_cb
    ("    spend_tokens(user_id, 10)\n",
     "    await asyncio.to_thread(spend_tokens, user_id, 10)\n"),
])

print("\n=== Patching handlers/text.py ===")
patch_file("handlers/text.py", [
    # get_user (handle_text)
    ("    user = get_user(user_id)\n",
     "    user = await asyncio.to_thread(get_user, user_id)\n"),
    # get_user (process_text)
    ("        user = get_user(user_id)\n",
     "        user = await asyncio.to_thread(get_user, user_id)\n"),
    # get_setting ask_model
    ("    ask_model = get_setting(f\"ask_model_{user_id}\") != \"no\"\n",
     "    ask_model = (await asyncio.to_thread(get_setting, f\"ask_model_{user_id}\")) != \"no\"\n"),
    # get_tokens
    ("    balance = get_tokens(user_id)\n",
     "    balance = await asyncio.to_thread(get_tokens, user_id)\n"),
    # spend_tokens
    ("    if not spend_tokens(user_id, cost):\n",
     "    if not await asyncio.to_thread(spend_tokens, user_id, cost):\n"),
    # log_model_usage + increment_counter
    ("        from database.db import log_model_usage, increment_counter\n        log_model_usage(user_id, current_model, cost)\n        increment_counter(user_id, \"texts_total\")\n",
     "        from database.db import log_model_usage, increment_counter\n        await asyncio.to_thread(log_model_usage, user_id, current_model, cost)\n        await asyncio.to_thread(increment_counter, user_id, \"texts_total\")\n"),
])

print("\nDONE. Check: git diff")
print("Then: git add . && git commit -m 'fix: asyncio.to_thread for db ops' && git push")