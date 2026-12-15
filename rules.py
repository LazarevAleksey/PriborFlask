from datetime import date, datetime
import calendar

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
    y = d.year + (d.month - 1 + m) // 12
    mo = (d.month - 1 + m) % 12 + 1
    last = calendar.monthrange(y, mo)[1]
    return date(y, mo, min(day, last))

def parse_d(s):
    try: return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception: return None

def uid(prefix):
    return f"{prefix}-{int(datetime.now().timestamp()*1000)}"

# ---------- ВСПОМОГАТЕЛЬНЫЕ ----------
def type_of(refs, tid): 
    return next((t for t in refs.get("device_types", []) if t["id"]==tid), None)

def loc_of(refs, lid): 
    return next((l for l in refs.get("locations", []) if l["id"]==lid), None)

def dev_of(devices, did): 
    return next((d for d in devices if d["id"]==did), None)

def audit(events_data, who, entity, eid, field, old, new):
    if "audit_log" not in events_data:
        events_data["audit_log"] = []
    events_data["audit_log"].append({
        "ts": now_iso(), "who": who, "entity": entity,
        "id": eid, "field": field, "old": str(old), "new": str(new)
    })

def add_event(events_data, kind, device_id, from_loc, to_loc, who, comment="", date_str=None, extra=None):
    ev_date = date_str or date.today().isoformat()
    ev = {
        "id": uid("ev"), "ts": now_iso(), "date": ev_date, "kind": kind,
        "device": device_id, "from": from_loc, "to": to_loc,
        "who": who, "comment": comment
    }
    if extra:
        ev.update(extra)
    events_data.setdefault("events", []).append(ev)

def status_of(d, t):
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

def summary(devices, refs):
    exp=stock=kip=off=pilot=ok=warn=bad_kip=bad_rep=0
    for d in devices:
        if d["state"]=="Эксплуатация":
            exp+=1
            if d.get("pilot"): pilot+=1
        elif d["state"]=="Запас участка": stock+=1
        elif d["state"]=="В КИП": kip+=1
        elif d["state"]=="Списание": off+=1
        
        if d["state"]=="Эксплуатация":
            t = type_of(refs, d["type_id"])
            if t:
                s = status_of(d, t)
                if s["crit"]=="bad":
                    if s["label"].startswith("просрочена проверка"): bad_kip+=1
                    else: bad_rep+=1
                elif s["crit"]=="warn": warn+=1
                else: ok+=1
                
    busy = sum(1 for d in devices if d["state"]=="Эксплуатация" and d.get("slot_id"))
    crit_rows = []
    for d in devices:
        if d["state"] in ("Эксплуатация","В КИП"):
            t = type_of(refs, d["type_id"])
            if t:
                s = status_of(d, t)
                if s["crit"]!="ok" or d["state"]=="В КИП":
                    crit_rows.append((d, s))
                    
    order = {"bad":0,"warn":1,"ok":2}
    crit_rows.sort(key=lambda x: order.get(x[1]["crit"],3))
    return {"total":len(devices),"exp":exp,"stock":stock,"kip":kip,"off":off,
            "pilot":pilot,"ok":ok,"warn":warn,"bad_kip":bad_kip,"bad_rep":bad_rep,
            "busy":busy,"works":0,"crit_rows":crit_rows}

def filter_devices(devices, refs, ftype, fstate, fpilot):
    out = []
    for d in devices:
        if ftype and d["type_id"]!=ftype: continue
        if fstate and d["state"]!=fstate: continue
        if fpilot=="1" and not d.get("pilot"): continue
        if fpilot=="0" and d.get("pilot"): continue
        t = type_of(refs, d["type_id"])
        if t:
            out.append((d, status_of(d, t)))
    return out

# ---------- ЗАМЕНА ----------
def do_swap(devices, events_data, form, who):
    place = form.get("place","")
    off_id = form.get("off_id","")
    off_to = form.get("off_to","KIP")
    on_from = form.get("on_from","STOCK_UCH")
    on_id = form.get("on_id","")
    reason = form.get("reason","SCHEDULE")
    fault = (form.get("fault") or "").strip()
    comment = (form.get("comment") or "").strip()
    ev_date = form.get("date") or date.today().isoformat()

    off = dev_of(devices, off_id); on = dev_of(devices, on_id)
    if not off or not on: raise RuleError("Выберите приборы")
    if off["id"]==on["id"]: raise RuleError("Снятый и установленный — разные приборы")
    
    if on["state"] == "Эксплуатация":
        raise RuleError(f"Прибор {on['serial']} уже в эксплуатации")
    if on["state"] not in ("Запас участка", "В КИП"):
        raise RuleError("Установленный должен быть в запасе или КИП")
        
    expected_state = "Запас участка" if on_from == "STOCK_UCH" else "В КИП"
    if on["state"] != expected_state:
        raise RuleError(f"Источник не совпадает: прибор {on['serial']} сейчас в состоянии «{on['state']}»")
        
    if reason=="FAULT" and not fault: raise RuleError("Укажите характер проявления неисправности")
    if off_to=="SAME" and not comment: raise RuleError("При возврате на место обязателен комментарий")

    grp = uid("grp")
    old_off = (off["state"], off.get("slot_id", "")); old_on = (on["state"], on.get("slot_id", ""))
    
    off["state"] = "Эксплуатация" if off_to=="SAME" else "В КИП"
    off["slot_id"] = place if off_to=="SAME" else ""
    
    on_from_actual = "KIP" if on["state"]=="В КИП" else "STOCK_UCH"
    on["state"]="Эксплуатация"; on["slot_id"]=place

    add_event(events_data, "REPLACE", off["id"], place, off["slot_id"], who, 
              comment=comment, date_str=ev_date, 
              extra={"group":grp, "reason":reason, "fault":fault})
    add_event(events_data, "MOVE", on["id"], on_from_actual, place, who, 
              date_str=ev_date, extra={"group":grp})

    audit(events_data, who, "device", off["id"], "state", old_off[0], off["state"])
    audit(events_data, who, "device", off["id"], "slot_id", old_off[1], off.get("slot_id", ""))
    audit(events_data, who, "device", on["id"], "state", old_on[0], on["state"])
    audit(events_data, who, "device", on["id"], "slot_id", old_on[1], on.get("slot_id", ""))

# ---------- КИП ОТПРАВКА/ВОЗВРАТ ----------
def kip_send(devices, events_data, dev_id, ev_date, who):
    d = dev_of(devices, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"] not in ("Эксплуатация","Запас участка"): raise RuleError("В КИП можно отправить из эксплуатации или запаса")
    old = (d["state"], d.get("slot_id", ""))
    d["state"]="В КИП"; d["slot_id"]=""
    add_event(events_data, "KIP_SEND", d["id"], old[1], "KIP", who, date_str=ev_date)
    audit(events_data, who, "device", d["id"], "state", old[0], d["state"])
    audit(events_data, who, "device", d["id"], "slot_id", old[1], "")

def kip_return(devices, events_data, dev_id, form, who):
    d = dev_of(devices, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"]!="В КИП": raise RuleError("Прибор не в КИП")
    target = form.get("target","STOCK")
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d.get("slot_id", ""))
    
    if target=="STOCK":
        d["state"]="Запас участка"; d["slot_id"]=""
    else:
        loc = form.get("work_loc","")
        if not loc: raise RuleError("Выберите место")
        occ = next((x for x in devices if x["id"]!=d["id"] and x.get("slot_id")==loc), None)
        if occ: raise RuleError(f"Место занято: {occ['serial']}")
        d["state"]="Эксплуатация"; d["slot_id"]=loc
        
    add_event(events_data, "MOVE", d["id"], "KIP", d.get("slot_id", ""), who, date_str=ev_date)
    audit(events_data, who, "device", d["id"], "state", old[0], d["state"])
    audit(events_data, who, "device", d["id"], "slot_id", old[1], d.get("slot_id", ""))

# ---------- УСТАНОВКА НА МЕСТО ----------
def install_device(devices, events_data, dev_id, form, who):
    d = dev_of(devices, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"] == "Эксплуатация": raise RuleError("Прибор уже в эксплуатации")
    
    if not d.get("kip_last"):
        raise RuleError("Нельзя установить прибор без даты проверки КИП")
        
    target = form.get("target", "WORK")
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d.get("slot_id", ""))
    
    if target == "STOCK":
        d["state"] = "Запас участка"
        d["slot_id"] = ""
    else:
        slot_id = form.get("work_loc", "")
        if not slot_id:
            raise RuleError("Выберите место (слот)")
        
        occ = next((x for x in devices if x["id"] != d["id"] and x.get("slot_id") == slot_id), None)
        if occ: raise RuleError(f"Место занято: {occ['serial']}")
        
        d["state"] = "Эксплуатация"
        d["slot_id"] = slot_id
        
    add_event(events_data, "INSTALL", d["id"], old[1], d.get("slot_id", ""), who, date_str=ev_date)
    audit(events_data, who, "device", d["id"], "state", old[0], d["state"])
    audit(events_data, who, "device", d["id"], "slot_id", old[1], d.get("slot_id", ""))

# ---------- СПИСАНИЕ ----------
def write_off(devices, events_data, dev_id, form, who):
    d = dev_of(devices, dev_id)
    if not d: raise RuleError("Прибор не найден")
    if d["state"]=="Списание": raise RuleError("Уже списан")
    reason = (form.get("reason") or "").strip()
    if not reason: raise RuleError("Укажите причину")
    ev_date = form.get("date") or date.today().isoformat()
    old = (d["state"], d.get("slot_id", ""))
    d["state"]="Списание"; d["slot_id"]=""
    add_event(events_data, "WRITE_OFF", d["id"], old[1], "", who, comment=reason, date_str=ev_date)
    audit(events_data, who, "device", d["id"], "state", old[0], d["state"])
    audit(events_data, who, "device", d["id"], "slot_id", old[1], "")

# ---------- ДОБАВИТЬ ПРИБОР ----------
def add_device(devices, events_data, refs, form, who):
    serial = (form.get("serial") or "").strip()
    if not serial: raise RuleError("Укажите зав. номер")
    if any(d["serial"]==serial for d in devices): raise RuleError("Такой зав. номер уже есть")
    
    state = form.get("state","Запас участка")
    kip_last = form.get("kip_last", "")
    rep_last = form.get("rep_last", "")
    
    if state in ("Запас участка", "Эксплуатация") and not kip_last:
        raise RuleError("Для прибора в запасе или эксплуатации обязательно укажите дату проверки КИП")
    if state == "Эксплуатация" and not rep_last:
        raise RuleError("Для прибора в эксплуатации обязательно укажите дату замены")
        
    slot_id = ""
    if state=="Эксплуатация":
        slot_id = form.get("loc","")
        if not slot_id: raise RuleError("Для эксплуатации нужно рабочее место")
        if any(d["state"]=="Эксплуатация" and d.get("slot_id")==slot_id for d in devices):
            raise RuleError("Место занято")
            
    d = {
        "id":uid("dev"), "type_id":form.get("type_id"), "serial":serial,
        "year":int(form.get("year") or 0), "kip_last":kip_last,
        "rep_last":rep_last, "state":state, "slot_id":slot_id,
        "pilot":False, "note":""
    }
    devices.append(d)
    audit(events_data, who, "device", d["id"], "created", "", serial)

# ---------- ОПЫТНАЯ ЭКСПЛУАТАЦИЯ ----------
def pilot_start(devices, events_data, dev_id, ev_date, who):
    d = dev_of(devices, dev_id)
    if not d or d["state"]!="Эксплуатация": raise RuleError("Опытная — только для прибора в эксплуатации")
    if d.get("pilot"): raise RuleError("Уже в опытной эксплуатации")
    d["pilot"]=True
    run = {"id":uid("pilot"),"device":d["id"],"started":ev_date,"closed":None,
           "result":None,"conclusion":None,"who":who,"notes":[]}
           
    # В новой структуре pilot_runs можно хранить в events_data или в devices (пока в devices)
    # Для простоты оставим в devices_data, но лучше вынести. Здесь считаем, что это глобальный список.
    events_data.setdefault("pilot_runs", []).append(run)
    
    add_event(events_data, "PILOT_SET", d["id"], "", "", who, date_str=ev_date)
    audit(events_data, who, "device", d["id"], "pilot", "False", "True")

def pilot_add_note(events_data, run_id, text, who):
    if not text.strip(): raise RuleError("Пустая заметка")
    run = next((r for r in events_data.get("pilot_runs", []) if r["id"]==run_id), None)
    if not run or run["closed"]: raise RuleError("Эпизод не найден или закрыт")
    run["notes"].append({"ts":now_iso(),"who":who,"text":text.strip()})
    audit(events_data, who, "pilot", run_id, "note", "", text.strip())

def pilot_close(devices, events_data, run_id, form, who):
    run = next((r for r in events_data.get("pilot_runs", []) if r["id"]==run_id), None)
    if not run or run["closed"]: raise RuleError("Эпизод не найден или закрыт")
    result = form.get("result","")
    conclusion = (form.get("conclusion") or "").strip()
    if result not in ("успешно","с замечаниями","неудачно"): raise RuleError("Укажите результат")
    if not conclusion: raise RuleError("Укажите вывод")
    ev_date = form.get("date") or date.today().isoformat()
    run["closed"]=ev_date; run["result"]=result; run["conclusion"]=conclusion
    d = dev_of(devices, run["device"])
    if d: d["pilot"]=False
    add_event(events_data, "PILOT_CLEAR", run["device"], "", "", who, 
              comment=f"{result}; {conclusion}", date_str=ev_date)
    audit(events_data, who, "pilot", run_id, "closed", "", ev_date)