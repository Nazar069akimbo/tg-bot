import os
import shutil
import logging
import base64
import time
import threading
from datetime import datetime
from urllib.parse import urlparse
import requests

logger = logging.getLogger(__name__)

_ALLOWED_DOWNLOAD_HOSTS = (
    "github.com",
    "raw.githubusercontent.com",
    "objects.githubusercontent.com",
    "githubusercontent.com",
)

def _is_safe_download_url(url: str) -> bool:
    if not url or not isinstance(url, str): return False
    if not url.startswith("https://"): return False
    try: host = (urlparse(url).hostname or "").lower()
    except: return False
    if not host: return False
    for allowed in _ALLOWED_DOWNLOAD_HOSTS:
        if host == allowed or host.endswith("." + allowed): return True
    return False


class GitHubBackup:
    def __init__(self):
        self.token = os.getenv('GITHUB_TOKEN')
        self.repo_db = os.getenv('GITHUB_BACKUP_REPO')
        self.repo_users = os.getenv('GITHUB_USERS_REPO')
        self.branch = os.getenv('GITHUB_BACKUP_BRANCH', 'main')
        self.headers = {
            'Authorization': f'token {self.token}',
            'Accept': 'application/vnd.github.v3+json'
        }

    def backup_db(self, db_path='data/repsolver.db', reason='автоматический'):
        try:
            if not self.repo_db or not os.path.exists(db_path): return False
            timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
            backup_name = f'repsolver_backup_{timestamp}.db'
            shutil.copy2(db_path, backup_name)
            with open(backup_name, 'rb') as f:
                content = base64.b64encode(f.read()).decode('utf-8')
            file_path = f'db/{backup_name}'
            ok = self._upload_file(self.repo_db, file_path, content, f'БД ({reason})')
            os.remove(backup_name)
            if ok:
                self._cleanup_old(self.repo_db, 'db', keep=5)
            return ok
        except Exception as e:
            logger.error(f"❌ Ошибка бэкапа БД: {e}")
            return False

    def restore_latest_backup(self, db_path='data/repsolver.db'):
        try:
            if not self.repo_db: return False
            url = f'https://api.github.com/repos/{self.repo_db}/contents/db'
            response = requests.get(url, headers=self.headers)
            if response.status_code != 200: return False
            files = response.json()
            db_files = [f for f in files if f['name'].endswith('.db')]
            if not db_files: return False
            db_files.sort(key=lambda x: x['name'], reverse=True)
            latest = db_files[0]
            response = requests.get(latest['download_url'])
            if response.status_code == 200:
                os.makedirs(os.path.dirname(db_path), exist_ok=True)
                with open(db_path, 'wb') as f:
                    f.write(response.content)
                return True
            return False
        except Exception as e:
            logger.error(f"❌ Ошибка восстановления БД: {e}")
            return False

    def backup_users(self, reason='изменение'):
        try:
            if not self.repo_users: return False
            base = 'data/users'
            if not os.path.exists(base): return True
            uploaded = 0
            for root, dirs, files in os.walk(base):
                for file in files:
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, base).replace('\\\\', '/')
                    repo_path = f'users/{rel_path}'
                    if '/images/' in repo_path or rel_path.startswith('images/'): continue
                    try:
                        with open(full_path, 'rb') as f:
                            content = base64.b64encode(f.read()).decode('utf-8')
                        if self._upload_file(self.repo_users, repo_path, content, f'{rel_path} ({reason})'):
                            uploaded += 1
                    except Exception: pass
            if uploaded > 0: logger.info(f"✅ Бэкап юзеров: {uploaded} файлов")
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка бэкапа пользователей: {e}")
            return False

    def backup_all(self, reason='полный'):
        db_ok = self.backup_db(reason=reason)
        users_ok = self.backup_users(reason=reason)
        return db_ok and users_ok

    def restore_users(self, base_dir='data/users', skip_images=True):
        try:
            if not self.repo_users: return False
            url = f'https://api.github.com/repos/{self.repo_users}/contents/users'
            response = requests.get(url, headers=self.headers)
            if response.status_code != 200: return False
            files = response.json()
            if not isinstance(files, list): return False
            os.makedirs(base_dir, exist_ok=True)
            downloaded = 0
            for item in files:
                if item.get('type') == 'dir':
                    self._restore_user_dir(item['name'], item['url'], base_dir, skip_images=skip_images)
                    downloaded += 1
            logger.info(f"✅ Восстановлено папок: {downloaded}")
            return downloaded > 0
        except Exception as e:
            logger.error(f"❌ Ошибка восстановления юзеров: {e}")
            return False

    def _restore_user_dir(self, folder_name, url, base_dir, skip_images=True):
        try:
            response = requests.get(url, headers=self.headers)
            if response.status_code != 200: return
            files = response.json()
            user_path = os.path.join(base_dir, folder_name)
            os.makedirs(user_path, exist_ok=True)
            os.makedirs(os.path.join(user_path, "images"), exist_ok=True)
            for item in files:
                if item['type'] == 'file' and item['name'].endswith(('.json', '.txt')):
                    self._download_file(item['download_url'], os.path.join(user_path, item['name']))
        except Exception as e:
            logger.warning(f"⚠️ Ошибка папки {folder_name}: {e}")

    def _download_file(self, url, path):
        if not _is_safe_download_url(url): return
        try:
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                with open(path, 'wb') as f:
                    f.write(response.content)
        except Exception: pass

    def _upload_file(self, repo, repo_path, content_b64, message, retry=3):
        url = f'https://api.github.com/repos/{repo}/contents/{repo_path}'
        for attempt in range(retry):
            try:
                response = requests.get(url, headers=self.headers)
                if response.status_code == 200:
                    sha = response.json().get('sha')
                    data = {'message': message, 'content': content_b64, 'sha': sha, 'branch': self.branch}
                else:
                    data = {'message': message, 'content': content_b64, 'branch': self.branch}
                response = requests.put(url, headers=self.headers, json=data, timeout=30)
                if response.status_code in (200, 201): return True
                if response.status_code in (409, 422) and attempt < retry - 1:
                    time.sleep(1.0)
                    continue
                return False
            except Exception:
                if attempt < retry - 1: time.sleep(1.0)
                else: return False
        return False

    def _cleanup_old(self, repo, folder_path, keep=5):
        try:
            url = f'https://api.github.com/repos/{repo}/contents/{folder_path}'
            response = requests.get(url, headers=self.headers)
            if response.status_code != 200: return
            files = response.json()
            db_files = [f for f in files if f['name'].endswith('.db')]
            db_files.sort(key=lambda x: x['name'], reverse=True)
            if len(db_files) <= keep: return
            for file in db_files[keep:]:
                delete_url = f'https://api.github.com/repos/{repo}/contents/{folder_path}/{file["name"]}'
                data = {'message': f'Удаление {file["name"]}', 'sha': file['sha'], 'branch': self.branch}
                requests.delete(delete_url, headers=self.headers, json=data)
        except Exception: pass

_users_backup_timer = None
_users_backup_lock = threading.Lock()
_users_backup_running = threading.Lock()

def schedule_users_backup(delay=60):
    pass

def _do_users_backup():
    pass

# === УМНЫЙ БЭКАП (DEBOUNCE 10 мин) ===
_smart_backup_timer = None
_smart_backup_lock = threading.Lock()

def trigger_smart_backup(immediate=False, delay=600):
    """immediate=True — сразу (для важных действий). delay — сек (600 = 10 мин)."""
    global _smart_backup_timer
    if immediate:
        try:
            logger.info("⏳ Срочный бэкап (важное действие)...")
            GitHubBackup().backup_db(reason='срочный (важное)')
        except Exception as e:
            logger.warning(f"⚠️ Срочный бэкап: {e}")
        return
    with _smart_backup_lock:
        if _smart_backup_timer is not None:
            _smart_backup_timer.cancel()
        _smart_backup_timer = threading.Timer(delay, _do_smart_backup)
        _smart_backup_timer.daemon = True
        _smart_backup_timer.start()

def _do_smart_backup():
    global _smart_backup_timer
    try:
        logger.info("⏳ Умный бэкап: сохранение изменений...")
        GitHubBackup().backup_all(reason='умный (после действий)')
    except Exception as e:
        logger.warning(f"⚠️ Умный бэкап: {e}")
    finally:
        with _smart_backup_lock:
            _smart_backup_timer = None
