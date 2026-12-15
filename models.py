from datetime import datetime

def empty_db():
    return {
        "meta": {"schema_version": "7.0", "revision": 0,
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
        "slot_types": [
            {"id": "speedometer", "name": "Скоростемер"},
            {"id": "temperature_regulator", "name": "Регулятор температуры"},
            {"id": "pressure_regulator", "name": "Регулятор давления"},
            {"id": "switch_commutator", "name": "Коммутатор"},
            {"id": "transformer", "name": "Трансформатор"},
            {"id": "fuse", "name": "Предохранитель"},
            {"id": "resistor", "name": "Резистор"},
            {"id": "varistor", "name": "Варистор"},
            {"id": "arrester", "name": "Разрядник"},
            {"id": "relay", "name": "Реле"},
            {"id": "motor", "name": "Двигатель"},
            {"id": "db_sensor", "name": "Датчик ДБ"},
            {"id": "lens_set", "name": "Линзовый комплект"},
            {"id": "other", "name": "Прочее"},
        ],
        "vupz_types": [
            {"id": "VUPZ-72", "name": "ВУПЗ-72"},
            {"id": "VUPZ-05M", "name": "ВУПЗ-05М"},
            {"id": "VUPZ-05E", "name": "ВУПЗ-05Э"},
            {"id": "VUPZ-02E", "name": "ВУПЗ-02Э"},
            {"id": "VUPZ-12E", "name": "ВУПЗ-12Э"},
            {"id": "VUPZ-15E", "name": "ВУПЗ-15Э"},
            {"id": "VUPZ-25A", "name": "ВУПЗ-25А"},
        ],
        "valve_types": [
            {"id": "VALVE_STD", "name": "Клапан стандартный"},
            {"id": "VALVE_HP", "name": "Клапан высокого давления"},
        ],
        "kzp_types": [
            {"id": "KZP_GTSS", "name": "КЗП ГТСС"},
            {"id": "KZP_IZD", "name": "КЗП ИЗД"},
        ],
        "kip": [
            {"id": "kip_ars", "name": "КИП АРС", "kind": "ars", "owner": "", "active": True},
            {"id": "kip_schb_7", "name": "КИП СЦБ (ШЧ-7)", "kind": "schb", "owner": "ШЧ-7", "active": True},
            {"id": "kip_schb_10", "name": "КИП СЦБ (ШЧ-10)", "kind": "schb", "owner": "ШЧ-10", "active": True},
            {"id": "kip_schb_14", "name": "КИП СЦБ (ШЧ-14)", "kind": "schb", "owner": "ШЧ-14", "active": True},
        ],
        "employees": [
            {"id": "emp-001", "fio": "Иванов И.И.", "position": "Мастер горки", "active": True},
            {"id": "emp-002", "fio": "Петров П.П.", "position": "Слесарь участка", "active": True},
        ],
        "objects": [],
        "devices": [],
        "events": [],
        "pilot_runs": [],
        "audit_log": [],
    }