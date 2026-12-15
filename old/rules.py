from datetime import date, datetime


class RuleError(Exception):
    pass

def now_iso():
    return datetime.now().strftime("%Y-%m-%dT%H:%M")

def add_months(datestr, m):
    if not datestr or m is None:
        return None
    try:
        d = datetime.strptime(datestr, "%Y-%m-%d").date()
    except ValueError:
        return None
    day = d.day
    # ручной сдвиг месяцев без dateutil
    y = d.year + (d.month - 1 + m) // 12
    mo = (d.month - 1 + m) % 12 + 1
    # если день выходит за границу месяца — берём последний день
    import calendar
    last = calendar.monthrange(y, mo)[1]
    return date(y, mo, min(day, last))

def parse_d(s):
    try: return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception: return None

def uid(prefix):
    return f"{prefix}-{int(datetime.now().timestamp()*1000)}"

def type_of(data, tid): return next((t for t in data["device_types"] if t["id"]==tid), None)
def loc_of(data, lid): return next((l for l in data["locations"] if l["id"]==lid), None)
def dev_of(data, did): return next((d for d in data["devices"] if d["id"]==did), None)
def emp_of(data, eid): return next((e for e in data["employees"] if e["id"]==eid), None)

def audit(data, who, entity, eid, field, old, new):
    data["audit_log"].append({"ts": now_iso(), "who": who, "entity": entity,
                              "id": eid, "field": field, "old": old, "new": new})

def status_of(data, d):
    t = type_of(data, d["type_id"])
    kip_next = add_months(d.get("kip_last"), t["kip"]) if d.get("kip_last") else None
    rep_next = add_months(d.get("rep_last"), t["rep"]) if d.get("rep_last") else None
    T = date.today()
    kd = (kip_next - T).days if kip_next else None
    rd = (rep_next - T).days if rep_next else None
    crit, label, cls, badge = "ok", "в норме", "row-ok", "b-ok"
    if kd is not None and kd < 0: crit, label, cls, badge = "bad","просрочена проверка КИП","row-bad","b-bad"
    elif rd is not None and rd < 0: crit, label, cls, badge = "bad","просрочена замена","row-bad","b-bad"
    elif kd is not None and kd <= t["warn"]: crit, label, cls, badge = "warn",f"скоро КИП ({kd} дн.)","row-warn","b-warn"
    elif rd is not None and rd <= t["warn"]: crit, label, cls, badge = "warn",f"скоро замена ({rd} дн.)","row-warn","b-warn"
    if d["state"] == "В КИП": cls, badge, label = "row-kip","b-kip","в КИП"
    if d["state"] == "Запас участка": cls, badge, label = "row-stock","b-stock","запас участка"
    if d["state"] == "Списание": cls, badge, label = "row-off","b-off","списано"
    if d.get("pilot") and d["state"] == "Эксплуатация": cls, badge, label = "row-pilot","b-pilot","опытная эксплуатация"
    return {"kip_next": kip_next, "rep_next": rep_next, "crit": crit,
            "label": label, "cls": cls, "badge": badge}

def summary(data):
    T = date.today()
    exp=stock=kip=off=pilot=ok=warn=bad_kip=bad_rep=0
    for d in data["devices"]:
        if d["state"]=="Эксплуатация":
            exp+=1
            if d.get("pilot"): pilot+=1
        elif d["state"]=="Запас участка": stock+=1
        elif d["state"]=="В КИП": kip+=1
        elif d["state"]=="Списание": off+=1
        if d["state"]=="Эксплуатация":
            s = status_of(data, d)
            if s["crit"]=="bad":
                if s["label"].startswith("просрочена проверка"): bad_kip+=1
                else: bad_rep+=1
            elif s["crit"]=="warn": warn+=1
            else: ok+=1
    works = [l for l in data["locations"] if l["kind"]=="рабочее" and l["active"]]
    busy = sum(1 for l in works if any(d["state"]=="Эксплуатация" and d["loc"]==l["id"] for d in data["devices"]))
    crit_rows = []
    for d in data["devices"]:
        if d["state"] in ("Эксплуатация","В КИП"):
            s = status_of(data, d)
            if s["crit"]!="ok" or d["state"]=="В КИП":
                crit_rows.append((d, s))
    order = {"bad":0,"warn":1,"ok":2}
    crit_rows.sort(key=lambda x: order.get(x[1]["crit"],3))
    return {"total":len(data["devices"]),"exp":exp,"stock":stock,"kip":kip,"off":off,
            "pilot":pilot,"ok":ok,"warn":warn,"bad_kip":bad_kip,"bad_rep":bad_rep,
            "busy":busy,"works":len(works),"crit_rows":crit_rows}

def filter_devices(data, ftype, fstate, fpilot):
    out = []
    for d in data["devices"]:
        if ftype and d["type_id"]!=ftype: continue
        if fstate and d["state"]!=fstate: continue
        if fpilot=="1" and not d.get("pilot"): continue
        if fpilot=="0" and d.get("pilot"): continue
        out.append((d, status_of(data, d)))
    return out

# ---------- ЗАМЕНА ----------
def do_swap(data, form, who):
    place = form.get("place","")
    off_id = form.get("off_id","")
    off_to = form.get("off_to","KIP")
    on_from = form.get("on_from","STOCK_UCH")
    on_id = form.get("on_id","")
    reason = form.get("reason","SCHEDULE")
    fault = (form.get("fault") or "").strip()
    comment = (form.get("comment") or "").strip()
    ev_date = form.get("date") or date.today().isoformat()

    off = dev_of(data, off_id); on = dev_of(data, on_id)
    if not off or not on: raise RuleError("Выберите приборы")
    if off["id"]==on["id"]: raise RuleError("Снятый и установленный — разные приборы")
    
    if on["state"] == "Эксплуатация":
        raise RuleError(f"Прибор {on['serial']} уже в эксплуатации")
    if on["state"] not in ("Запас участка", "В КИП"):
        raise RuleError("Установленный должен быть в запасе или КИП")
    expected_state = "Запас участка" if on_from == "STOCK_UCH" else "В КИП"
    if on["state"] != expected_state:
        raise RuleError(f"Источник не совпадает: прибор {on['serial']} сейчас в состоянии «{on['state']}»")
    
    # if off["state"]!="Эксплуатация": raise RuleError("Снятый должен быть в эксплуатации")
    # if off["loc"]!=place: raise RuleError("Снятый не на выбранном месте")
    # occ = next((d for d in data["devices"] if d["id"]!=off["id"] and d["state"]=="Эксплуатация" and d["loc"]==place), None)
    # if occ: raise RuleError(f"Место занято: {occ['serial']}")
    # if on["state"]=="Эксплуатация": raise RuleError(f"Прибор {on['serial']} уже в эксплуатации")
    # if on["state"] not in ("Запас участка","В КИП"): raise RuleError("Установленный должен быть в запасе или КИП")
    
    if reason=="FAULT" and not fault: raise RuleError("Укажите характер проявления неисправности")
    if off_to=="SAME" and not comment: raise RuleError("При возврате на место обязателен комментарий")

    grp = uid("grp")
    old_off = (off["state"], off["loc"]); old_on = (on["state"], on["loc"])
    off["state"] = "Эксплуатация" if off_to=="SAME" else "В КИП"
    off["loc"] = place if off_to=="SAME" else "KIP"
    on_from_actual = "KIP" if on["state"]=="В КИП" else "STOCK_UCH"
    on["state"]="Эксплуатация"; on["loc"]=place

    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"REPLACE",
        "group":grp,"device":off["id"],"from":place,"to":off["loc"],"who":who,
        "reason":reason,"fault":fault,"comment":comment})
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"MOVE",
        "group":grp,"device":on["id"],"from":on_from_actual,"to":place,"who":who,"comment":""})

    audit(data, who, "device", off["id"], "state", old_off[0], off["state"])
    audit(data, who, "device", off["id"], "loc", old_off[1], off["loc"])
    audit(data, who, "device", on["id"], "state", old_on[0], on["state"])
    audit(data, who, "device", on["id"], "loc", old_on[1], on["loc"])

# ---------- КИП ОТПРАВКА/ВОЗВРАТ ----------
def kip_send(data, dev_id, ev_date, who):
    d = dev_of(data, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"] not in ("Эксплуатация","Запас участка"): raise RuleError("В КИП можно отправить из эксплуатации или запаса")
    old = (d["state"], d["loc"])
    d["state"]="В КИП"; d["loc"]="KIP"
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"KIP_SEND",
        "device":d["id"],"from":old[1],"to":"KIP","who":who,"comment":""})
    audit(data, who, "device", d["id"], "state", old[0], d["state"])
    audit(data, who, "device", d["id"], "loc", old[1], d["loc"])

def kip_return(data, dev_id, form, who):
    d = dev_of(data, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"]!="В КИП": raise RuleError("Прибор не в КИП")
    target = form.get("target","STOCK")  # STOCK или WORK
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d["loc"])
    if target=="STOCK":
        d["state"]="Запас участка"; d["loc"]="STOCK_UCH"
    else:
        loc = form.get("work_loc","")
        loc_obj = loc_of(data, loc)
        if not loc_obj or loc_obj["kind"]!="рабочее":
            raise RuleError("Выберите рабочее место")
        occ = next((x for x in data["devices"] if x["id"]!=d["id"] and x["state"]=="Эксплуатация" and x["loc"]==loc), None)
        if occ: raise RuleError(f"Место занято: {occ['serial']}")
        d["state"]="Эксплуатация"; d["loc"]=loc
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"MOVE",
        "device":d["id"],"from":"KIP","to":d["loc"],"who":who,"comment":""})
    audit(data, who, "device", d["id"], "state", old[0], d["state"])
    audit(data, who, "device", d["id"], "loc", old[1], d["loc"])

def install_device(data, dev_id, form, who):
    d = dev_of(data, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"] == "Эксплуатация": raise RuleError("Прибор уже в эксплуатации")
    
    target = form.get("target", "WORK")
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d.get("slot_id", ""))
    # --- НОВАЯ ПРОВЕРКА ---
    if not d.get("kip_last"):
        raise RuleError("Нельзя установить прибор без даты проверки КИП")
    # if not d.get("rep_last"):
        # raise RuleError("Нельзя установить прибор без даты замены")
    # ----------------------
    if target == "STOCK":
        d["state"] = "Запас участка"
        d["slot_id"] = ""
    else:
        slot_id = form.get("work_loc", "")
        if not slot_id:
            raise RuleError("Выберите место (слот)")
        
        # Проверяем, свободно ли место
        occ = next((x for x in data["devices"] if x["id"] != d["id"] and x.get("slot_id") == slot_id), None)
        if occ: raise RuleError(f"Место занято: {occ['serial']}")
        
        d["state"] = "Эксплуатация"
        d["slot_id"] = slot_id
        
    data["events"].append({"id": uid("ev"), "ts": now_iso(), "date": ev_date, "kind": "INSTALL",
        "device": d["id"], "from": old[1], "to": d.get("slot_id", ""), "who": who, "comment": ""})
        
    audit(data, who, "device", d["id"], "state", old[0], d["state"])
    audit(data, who, "device", d["id"], "slot_id", old[1], d.get("slot_id", ""))

# ---------- СПИСАНИЕ ----------
def write_off(data, dev_id, form, who):
    d = dev_of(data, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"]=="Списание": raise RuleError("Уже списан")
    reason = (form.get("reason") or "").strip()
    if not reason: raise RuleError("Укажите причину")
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d["loc"])
    d["state"]="Списание"; d["loc"]="WRITE_OFF"
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"WRITE_OFF",
        "device":d["id"],"from":old[1],"to":"WRITE_OFF","who":who,"comment":reason})
    audit(data, who, "device", d["id"], "state", old[0], d["state"])
    audit(data, who, "device", d["id"], "loc", old[1], d["loc"])

# ---------- ДОБАВИТЬ ПРИБОР ----------
def add_device(data, form, who):
    serial = (form.get("serial") or "").strip()
    if not serial: raise RuleError("Укажите зав. номер")
    if any(d["serial"]==serial for d in data["devices"]): raise RuleError("Такой зав. номер уже есть")
    state = form.get("state","Запас участка")
    # --- НОВАЯ ПРОВЕРКА ---
    kip_last = form.get("kip_last", "")
    rep_last = form.get("rep_last", "")
    
    # Если ставим в запас или эксплуатацию, дата КИП обязательна
    if state in ("Запас участка", "Эксплуатация") and not kip_last:
        raise RuleError("Для прибора в запасе или эксплуатации обязательно укажите дату проверки КИП")
        
    # Если ставим в эксплуатацию, дата замены обязательна
    if state == "Эксплуатация" and not rep_last:
        raise RuleError("Для прибора в эксплуатации обязательно укажите дату замены")
    # ----------------------
    loc = form.get("loc","")
    if state=="Эксплуатация":
        l = loc_of(data, loc)
        if not l or l["kind"]!="рабочее": raise RuleError("Для эксплуатации нужно рабочее место")
        if any(d["state"]=="Эксплуатация" and d["loc"]==loc for d in data["devices"]):
            raise RuleError("Место занято")
    if state=="Запас участка": loc="STOCK_UCH"
    if state=="В КИП": loc="KIP"
    d = {"id":uid("dev"),"type_id":form.get("type_id"),"serial":serial,
         "year":int(form.get("year") or 0),"kip_last":form.get("kip_last",""),
         "rep_last":form.get("rep_last",""),"state":state,"loc":loc,
         "pilot":False,"note":""}
    data["devices"].append(d)
    audit(data, who, "device", d["id"], "created", "", serial)

# ---------- ОПЫТНАЯ ----------
def pilot_start(data, dev_id, ev_date, who):
    d = dev_of(data, dev_id)
    if not d or d["state"]!="Эксплуатация": raise RuleError("Опытная — только для прибора в эксплуатации")
    if d.get("pilot"): raise RuleError("Уже в опытной эксплуатации")
    d["pilot"]=True
    run = {"id":uid("pilot"),"device":d["id"],"started":ev_date,"closed":None,
           "result":None,"conclusion":None,"who":who,"notes":[]}
    data["pilot_runs"].append(run)
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"PILOT_SET",
        "device":d["id"],"who":who,"comment":""})
    audit(data, who, "device", d["id"], "pilot", "False", "True")

def pilot_add_note(data, run_id, text, who):
    if not text.strip(): raise RuleError("Пустая заметка")
    run = next((r for r in data["pilot_runs"] if r["id"]==run_id), None)
    if not run or run["closed"]: raise RuleError("Эпизод не найден или закрыт")
    run["notes"].append({"ts":now_iso(),"who":who,"text":text.strip()})
    audit(data, who, "pilot", run_id, "note", "", text.strip())

def pilot_close(data, run_id, form, who):
    run = next((r for r in data["pilot_runs"] if r["id"]==run_id), None)
    if not run or run["closed"]: raise RuleError("Эпизод не найден или закрыт")
    result = form.get("result","")
    conclusion = (form.get("conclusion") or "").strip()
    if result not in ("успешно","с замечаниями","неудачно"): raise RuleError("Укажите результат")
    if not conclusion: raise RuleError("Укажите вывод")
    ev_date = form.get("date") or date.today().isoformat()
    run["closed"]=ev_date; run["result"]=result; run["conclusion"]=conclusion
    d = dev_of(data, run["device"])
    if d: d["pilot"]=False
    data["events"].append({"id":uid("ev"),"ts":now_iso(),"date":ev_date,"kind":"PILOT_CLEAR",
        "device":run["device"],"who":who,"comment":f"{result}; {conclusion}"})
    audit(data, who, "pilot", run_id, "closed", "", ev_date)
    
def add_employee(data, form, who):
    fio = (form.get("fio") or "").strip()
    position = (form.get("position") or "").strip()
    if not fio: raise RuleError("Укажите ФИО")
    if any(e["fio"] == fio and e.get("active") for e in data["employees"]):
        raise RuleError("Такой сотрудник уже есть в списке действующих")
    emp = {"id": uid("emp"), "fio": fio, "position": position, "active": True}
    data["employees"].append(emp)
    audit(data, who, "employee", emp["id"], "created", "", fio)

def dismiss_employee(data, emp_id, who):
    emp = next((e for e in data["employees"] if e["id"] == emp_id), None)
    if not emp: raise RuleError("Сотрудник не найден")
    if not emp.get("active"): raise RuleError("Сотрудник уже уволен")
    # проверка: не за ним ли последние действия — предупреждение, но не блокировка
    emp["active"] = False
    audit(data, who, "employee", emp_id, "active", "True", "False")
    
# ---------------- Работа с деревом объектов ----------------

# Допустимые типы родителя для каждого типа объекта
ALLOWED_PARENTS = {
    "station": [None],
    "hill": ["station"],
    "part_nadvizhnaya": ["hill"],
    "part_spusknaya": ["hill"],
    "part_parkovaya": ["hill"],
    "track": ["part_nadvizhnaya", "part_spusknaya", "part_parkovaya", "station"],
    "gac_post": ["station"],
    "apparatnaya": ["gac_post"],
    "relaynaya": ["gac_post"],
    "uvk": ["gac_post"],
    "pitayushchaya": ["gac_post"],
    "krossovaya": ["gac_post"],
    "control_panel": ["apparatnaya"],
    "panel_section": ["control_panel"],
    "arm_dspg": ["panel_section"],
    "traffic_light": ["part_nadvizhnaya", "part_spusknaya", "part_parkovaya"],
    "track_box": ["part_nadvizhnaya", "part_spusknaya", "part_parkovaya",
                  "retarder", "kzp_common", "kzp_path_equipment", "track"],
    "switch": ["part_nadvizhnaya", "part_spusknaya"],
    "switch_drive": ["switch"],
    "brake_position": ["part_spusknaya", "part_parkovaya"],
    "retarder": ["brake_position"],
    "vupz": ["retarder"],
    "buk": ["vupz"],
    "valve": ["vupz"],
    "junction_box": ["vupz"],
    "kzp": ["station"],
    "kzp_common": ["kzp"],
    "kzp_path_equipment": ["kzp"],
    "kzp_cabinet": ["kzp_common"],
    "kzp_subblock": ["kzp_cabinet"],
    "kzp_module": ["kzp_common", "kzp_path_equipment", "track_box"],
    "device_slot": ["traffic_light", "track_box", "switch_drive", "vupz", "buk",
                    "junction_box", "panel_section", "arm_dspg", "kzp_subblock",
                    "kzp_module", "track"],
}

# Человекопонятные названия типов
KIND_NAMES = {
    "station": "Станция",
    "hill": "Горка",
    "part_nadvizhnaya": "Надвижная часть",
    "part_spusknaya": "Спускная часть",
    "part_parkovaya": "Парковая часть",
    "track": "Путь",
    "gac_post": "Пост ГАЦ",
    "apparatnaya": "Аппаратная",
    "relaynaya": "Релейная",
    "uvk": "УВК",
    "pitayushchaya": "Питающая",
    "krossovaya": "Кроссовая",
    "control_panel": "Пульт",
    "panel_section": "Секция пульта",
    "arm_dspg": "АРМ ДСПГ",
    "traffic_light": "Светофор",
    "track_box": "Путевой ящик",
    "switch": "Стрелочный перевод",
    "switch_drive": "Электропривод",
    "brake_position": "Тормозная позиция",
    "retarder": "Замедлитель",
    "vupz": "ВУПЗ",
    "buk": "БУК",
    "valve": "Клапан",
    "junction_box": "Распред. коробка",
    "kzp": "КЗП",
    "kzp_common": "КЗП общее",
    "kzp_path_equipment": "КЗП на пути",
    "kzp_cabinet": "Шкаф КЗП",
    "kzp_subblock": "Субблок КЗП",
    "kzp_module": "Модуль КЗП",
    "device_slot": "Гнездо",
}

def obj_of(data, oid):
    return next((o for o in data["objects"] if o["id"] == oid), None)

def objects_by_parent(data, parent_id):
    return [o for o in data["objects"] if o.get("parent_id") == parent_id]

def object_path(data, oid):
    """Возвращает список объектов от корня до oid включительно."""
    path = []
    cur = obj_of(data, oid)
    guard = 0
    while cur and guard < 100:
        path.append(cur)
        cur = obj_of(data, cur.get("parent_id")) if cur.get("parent_id") else None
        guard += 1
    return list(reversed(path))

def object_path_str(data, oid, sep=" / "):
    return sep.join(o["name"] for o in object_path(data, oid))

def add_object(data, form, who):
    kind = form.get("kind", "")
    name = (form.get("name") or "").strip()
    parent_id = form.get("parent_id") or None

    if kind not in ALLOWED_PARENTS:
        raise RuleError("Неизвестный тип объекта")
    if not name:
        raise RuleError("Укажите наименование")

    # проверка родителя
    if parent_id:
        parent = obj_of(data, parent_id)
        if not parent:
            raise RuleError("Родительский объект не найден")
        if parent["kind"] not in ALLOWED_PARENTS[kind]:
            raise RuleError(f"Нельзя вложить «{KIND_NAMES[kind]}» в «{KIND_NAMES.get(parent['kind'], parent['kind'])}»")
    else:
        if None not in ALLOWED_PARENTS[kind]:
            raise RuleError(f"«{KIND_NAMES[kind]}» должен иметь родителя")

    obj = {
        "id": uid("obj"),
        "parent_id": parent_id,
        "kind": kind,
        "name": name,
        "code": (form.get("code") or "").strip(),
        "note": (form.get("note") or "").strip(),
    }

    # специфичные поля
    if kind == "vupz":
        obj["vupz_type"] = form.get("vupz_type", "")
        obj["number"] = form.get("number", "")
        obj["year"] = form.get("year", "")
        obj["plant"] = form.get("plant", "")
    if kind == "valve":
        obj["valve_type_id"] = form.get("valve_type_id", "")
        obj["number"] = form.get("number", "")
        obj["year"] = form.get("year", "")
        obj["check_last_date"] = form.get("check_last_date", "")
        obj["check_interval_months"] = form.get("check_interval_months", 12)
    if kind == "control_panel":
        obj["type"] = form.get("type", "")
        obj["number"] = form.get("number", "")
        obj["year"] = form.get("year", "")
        obj["plant"] = form.get("plant", "")
    if kind == "kzp":
        obj["kzp_type"] = form.get("kzp_type", "")
    if kind == "device_slot":
        obj["slot_type_id"] = form.get("slot_type_id", "other")

    data["objects"].append(obj)
    audit(data, who, "object", obj["id"], "created", "", name)
    return obj

def move_object(data, oid, new_parent_id, who):
    obj = obj_of(data, oid)
    if not obj:
        raise RuleError("Объект не найден")
    new_parent = obj_of(data, new_parent_id) if new_parent_id else None
    if new_parent_id and not new_parent:
        raise RuleError("Новый родитель не найден")
    if new_parent and new_parent["kind"] not in ALLOWED_PARENTS[obj["kind"]]:
        raise RuleError("Недопустимый родитель для этого типа")
    old = obj.get("parent_id")
    obj["parent_id"] = new_parent_id
    audit(data, who, "object", oid, "parent_id", old, new_parent_id)
    