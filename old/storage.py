import os, json, shutil, tempfile
from datetime import datetime

class Storage:
    def __init__(self, path, backup_dir, attach_dir):
        self.path = path
        self.backup_dir = backup_dir
        self.attach_dir = attach_dir

    def ensure(self):
        """Создаёт папки и пустой файл, если их нет. Без рекурсии."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        os.makedirs(self.attach_dir, exist_ok=True)
        if not os.path.exists(self.path):
            from models import empty_db
            # пишем напрямую, не через self.write, чтобы не уйти в рекурсию
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(empty_db(), f, ensure_ascii=False, indent=2)

    def read(self):
        self.ensure()
        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def write(self, data):
        """Атомарная запись с бэкапом предыдущей версии."""
        # папки уже созданы в ensure(); на всякий случай проверим
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)

        # бэкап текущего файла перед перезаписью
        if os.path.exists(self.path):
            ts = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            shutil.copy2(self.path, os.path.join(self.backup_dir, f"alpha-data-{ts}.json"))
            self._rotate_backups(data.get("meta", {}).get("backups_keep", 20))

        # атомарная запись
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except Exception:
            # если что-то пошло не так — убираем временный файл
            if os.path.exists(tmp):
                try: os.remove(tmp)
                except OSError: pass
            raise

    def _rotate_backups(self, keep):
        if keep <= 0:
            return
        files = sorted(f for f in os.listdir(self.backup_dir)
                       if f.startswith("alpha-data-") and f.endswith(".json"))
        for f in files[:-keep]:
            try: os.remove(os.path.join(self.backup_dir, f))
            except OSError: pass

    def attach_path(self, name):
        return os.path.join(self.attach_dir, name)