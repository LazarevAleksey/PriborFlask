import json
d = json.load(open("data/devices.json", encoding="utf-8"))
serials = [x.get("serial") for x in d["devices"] if x.get("serial")]
print(len(serials), len(set(serials)))