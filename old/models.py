from datetime import datetime

def empty_db():
    return {
        "meta": {"schema_version": "6.0", "revision": 0,
                 "last_saved_by": "", "last_saved_at": "",
                 "backups_keep": 20, "att_max_mb": 10},
        "device_types": [
            {"id":"DIS_ALFA_1M","name":"Скоростемер ДИС Альфа 1М","category":"Скоростемер","kip":12,"rep":24,"warn":30,"unit":"км/ч"},
            {"id":"RT_02","name":"Регулятор температуры РТ-02","category":"Регулятор температуры","kip":6,"rep":12,"warn":14,"unit":"°C"},
            {"id":"RT_02M","name":"Регулятор температуры РТ-02М","category":"Регулятор температуры","kip":6,"rep":12,"warn":14,"unit":"°C"},
            {"id":"RDK_77M","name":"Регулятор давления РДК-77М","category":"Регулятор давления","kip":12,"rep":24,"warn":30,"unit":"кПа"},
            {"id":"RDE","name":"Регулятор давления РДЭ","category":"Регулятор давления","kip":12,"rep":24,"warn":30,"unit":"кПа"},
            {"id":"KVB_6","name":"Коммутатор КВБ-6","category":"Коммутатор","kip":12,"rep":36,"warn":30,"unit":"—"},
        ],
        "locations": [
            {"id":"STOCK_UCH","name":"Запас участка","kind":"запас_участка","active":True},
            {"id":"KIP","name":"КИП","kind":"кип","active":True},
            {"id":"WRITE_OFF","name":"Списание","kind":"списание","active":True},
            {"id":"G1_P03","name":"Горка 1 / путь 3","kind":"рабочее","active":True},
            {"id":"G1_P04","name":"Горка 1 / путь 4","kind":"рабочее","active":True},
            {"id":"G2_P01","name":"Горка 2 / путь 1","kind":"рабочее","active":True},
        ],
        "employees": [
            {"id":"emp-001","fio":"Иванов И.И.","position":"Мастер горки","active":True},
            {"id":"emp-002","fio":"Петров П.П.","position":"Слесарь участка","active":True},
        ],
        "devices": [],
        "events": [],
        "pilot_runs": [],
        "audit_log": [],
    }