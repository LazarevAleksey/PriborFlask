import os, json, shutil, tempfile
from datetime import datetime

class Storage:
    def __init__(self, data_dir, backup_dir, attach_dir):
        self.data_dir = data_dir
        self.backup_dir = backup_dir
        self.attach_dir = attach_dir
        self.paths = {
            "devices": os.path.join(data_dir, "devices.json"),
            "events": os.path.join(data_dir, "events.json"),
            "refs": os.path.join(data_dir, "refs.json")
        }

    def ensure(self):
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        os.makedirs(self.attach_dir, exist_ok=True)
        for p in self.paths.values():
            if not os.path.exists(p):
                with open(p, "w", encoding="utf-8") as f:
                    json.dump({}, f)

    def read(self, key):
        """Читает конкретный файл (devices, events или refs)"""
        path = self.paths.get(key)
        if not path or not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def write(self, key, data):
        """Атомарная запись с бэкапом"""
        path = self.paths.get(key)
        if not path:
            raise ValueError(f"Неизвестный ключ данных: {key}")

        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        # Бэкап (только для файла устройств, чтобы не засорять папку)
        if key == "devices" and os.path.exists(path):
            ts = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            shutil.copy2(path, os.path.join(self.backup_dir, f"devices-{ts}.json"))
            self._rotate_backups()

        # Атомарная запись
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    def _rotate_backups(self, keep=20):
        files = sorted(f for f in os.listdir(self.backup_dir) if f.startswith("devices-"))
        for f in files[:-keep]:
            try: os.remove(os.path.join(self.backup_dir, f))
            except OSError: pass