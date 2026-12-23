import os

BASE = os.path.dirname(os.path.abspath(__file__))

def ensure_asyncio_import(path):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        return False
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()
    if "import asyncio" in content:
        return True
    lines = content.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("import ") or line.startswith("from "):
            lines.insert(i, "import asyncio\n")
            content = "".join(lines)
            break
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return True

def patch(path, replacements, label):
    full = os.path.join(BASE, path)
    if not os.path.exists(full):
        print(f"ERROR: {path} not found")
        return
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()
    orig = content
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new, 1)
            print(f"OK: {path} -> {label}")
        else:
            print(f"SKIP: {path} -> {label} (не найден)")
    if content != orig:
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"SAVED: {path}")
    else:
        print(f"NOCHANGE: {path}")

# ============ 1. handlers/payments.py ============
if ensure_asyncio_import("handlers/payments.py"):
    print("OK: import asyncio в payments.py")

patch("handlers/payments.py", [
    # payment_success — subscription
    ('        add_premium(user_id, t[\'days\'], plan_name, True)\n        add_tokens(user_id, t[\'tokens\'])\n        # Мгновенный бэкап после оплаты\n        try:\n            from backup import GitHubBackup\n            GitHubBackup().backup_db(reason=\'после оплаты Stars\')\n        except: pass',
     '        await asyncio.to_thread(add_premium, user_id, t[\'days\'], plan_name, True)\n        await asyncio.to_thread(add_tokens, user_id, t[\'tokens\'])\n        # Мгновенный бэкап после оплаты\n        try:\n            from backup import GitHubBackup\n            await asyncio.to_thread(GitHubBackup().backup_db, reason=\'после оплаты Stars\')\n        except: pass'),
    # payment_success — tokens
    ('        if tokens > 0:\n            add_tokens(user_id, tokens)\n            try:\n                from backup import GitHubBackup\n                GitHubBackup().backup_db(reason=\'после оплаты Stars\')\n            except: pass',
     '        if tokens > 0:\n            await asyncio.to_thread(add_tokens, user_id, tokens)\n            try:\n                from backup import GitHubBackup\n                await asyncio.to_thread(GitHubBackup().backup_db, reason=\'после оплаты Stars\')\n            except: pass'),
    # buy_tariff_cb — create_payment
    ('    payload = secrets.token_hex(16)\n    create_payment(user_id, t[\'stars\'], payload, "tokens")',
     '    payload = secrets.token_hex(16)\n    await asyncio.to_thread(create_payment, user_id, t[\'stars\'], payload, "tokens")'),
    # sub_tariff_cb — create_payment
    ('    payload = secrets.token_hex(16)\n    create_payment(user_id, t[\'stars\'], payload, f"subscription_{tariff_id}")',
     '    payload = secrets.token_hex(16)\n    await asyncio.to_thread(create_payment, user_id, t[\'stars\'], payload, f"subscription_{tariff_id}")'),
    # payment_success — complete_payment
    ('    payment = complete_payment(payload)',
     '    payment = await asyncio.to_thread(complete_payment, payload)'),
], "payments.py: to_thread для БД/бэкапа")

# ============ 2. handlers/admin/backup_settings.py ============
if ensure_asyncio_import("handlers/admin/backup_settings.py"):
    print("OK: import asyncio в backup_settings.py")

patch("handlers/admin/backup_settings.py", [
    ('    try:\n        GitHubBackup().backup_all(reason=\'вручную из админки\')\n        await safe_edit(callback, "✅ Бэкап БД и папок юзеров успешно создан!", backup_settings_kb())\n    except Exception as e:\n        await safe_edit(callback, f"❌ Ошибка бэкапа: {e}", backup_settings_kb())',
     '    try:\n        await asyncio.to_thread(GitHubBackup().backup_all, reason=\'вручную из админки\')\n        await safe_edit(callback, "✅ Бэкап БД и папок юзеров успешно создан!", backup_settings_kb())\n    except Exception as e:\n        await safe_edit(callback, f"❌ Ошибка бэкапа: {e}", backup_settings_kb())'),
], "admin/backup_settings.py: backup_all в to_thread")

# ============ 3. handlers/admin/menu.py ============
if ensure_asyncio_import("handlers/admin/menu.py"):
    print("OK: import asyncio в admin/menu.py")

patch("handlers/admin/menu.py", [
    ('    from backup import GitHubBackup\n    GitHubBackup().backup_all(reason=\'вручную\')\n    await safe_edit(callback, "✅ Бэкап создан!", admin_kb())',
     '    from backup import GitHubBackup\n    await asyncio.to_thread(GitHubBackup().backup_all, reason=\'вручную\')\n    await safe_edit(callback, "✅ Бэкап создан!", admin_kb())'),
], "admin/menu.py: backup_all в to_thread")

print("\nDONE. Check: python -m py_compile handlers\\payments.py handlers\\admin\\backup_settings.py handlers\\admin\\menu.py")