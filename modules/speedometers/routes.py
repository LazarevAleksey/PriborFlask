# modules/speedometers/routes.py
from datetime import datetime
from flask import jsonify, render_template, request, flash, redirect, url_for, session

from . import speedometers_bp
from .logic import build_slots_view
from . import data as data_layer
from auth import login_required, role_required
from . import service
from . import verify


@speedometers_bp.route("/speedometers/slots", methods=["GET"])
def slots_view():
    # rows, nodes, devices, refs = service.collect_rows()
    rows, nodes, devices, refs, serials_by_type = service.collect_rows()
    filters_def = refs.get("filters", {}).get("devices_slots", {})
    view = request.args.get("view", "tree")
    filter_options = service.collect_filter_options(rows, refs, view)

    # zone_labels = _get_zone_labels(refs)
    zone_labels = service.get_zone_labels(refs)
    for r in rows:
        zone_id = r["place"].get("props", {}).get("zone")
        r["zone_display"] = zone_labels.get(zone_id, zone_id) if zone_id else "—"

    # Применяем фильтры
    search_query = request.args.get("q", "").strip()
    rows = service.apply_filters(rows, request.args, filters_def, refs, view)
    rows = service.apply_search(rows, search_query, view)
    
    # --- СОРТИРОВКА ---
    sort_field = request.args.get("sort", "")
    sort_dir = request.args.get("dir", "asc")
    rows = service.sort_rows(rows, sort_field, sort_dir, view)

    # Сборка цепочки для плоского вида
    if view == "flat":
        node_by_id = {n["id"]: n for n in nodes}
        for r in rows:
            if r["row_type"] == "fuse":
                chain = []
                current = r["place"]
                while current:
                    chain.append(current.get("name", current["id"]))
                    pid = current.get("parent_id") or current.get("props", {}).get("parent_id")
                    if not pid: break
                    current = node_by_id.get(pid)
                chain.reverse()
                r["chain"] = chain

    current_filters = {k: request.args.getlist(k) for k in filters_def}

    return render_template(
        "speedometers_slots.html",
        rows=rows,
        total_count=len(rows),
        filters_def=filters_def,
        current_filters=current_filters,
        filter_options=filter_options,
        view=view,
        sort_field=sort_field,
        device_types=refs.get("device_types", []),  # <-- НОВОЕ
        serials_by_type=serials_by_type,
        sort_dir=sort_dir      
    )
    

# ===== СВЕРКА =====

@speedometers_bp.route("/speedometers/verify/<device_id>", methods=["GET"])
@login_required
def verify_form(device_id):
    dev, _ = data_layer.find_device(device_id)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("speedometers.slots_view"))
    refs = data_layer.load_refs()
    dtype = next((t for t in refs.get("device_types", []) if t["id"] == dev.get("type_id")), None)
    return render_template("speedometers_verify.html", device=dev, device_type=dtype)


@speedometers_bp.route("/speedometers/verify_ok", methods=["POST"])
@login_required
def verify_ok():
    device_id = request.form.get("device_id")
    user = session.get("fio", "unknown")
    result = verify.do_verify_ok(device_id, user)
    flash(result["msg"], "success" if result["ok"] else "error")
    return_url = request.form.get("return_url")
    return redirect(return_url or request.referrer or url_for("speedometers.slots_view"))


@speedometers_bp.route("/speedometers/verify_mismatch", methods=["POST"])
@login_required
def verify_mismatch():
    device_id = request.form.get("device_id")
    user = session.get("fio", "unknown")
    role = session.get("role", "")

    replacement_id = request.form.get("replacement_id", "").strip()
    serial_manual = request.form.get("serial_manual", "").strip()
    tag_status = request.form.get("tag_unreadable") == "on" and "unreadable" or "ok"
    comment = request.form.get("comment", "").strip()

    # Собираем изменения полей (если без замены)
    changes = {}
    dev, _ = data_layer.find_device(device_id)
    if dev:
        for field in ("type_id", "serial", "year", "kip_last"):
            new_val = request.form.get(field, "").strip()
            old_val = dev.get(field)
            if new_val and str(new_val) != str(old_val):
                changes[field] = {"old": old_val, "new": new_val}

    result = verify.do_verify_mismatch(
        device_id, changes, user, role,
        replacement_id=replacement_id or None,
        serial_manual=serial_manual or None,
        tag_status=tag_status,
        comment=comment or None,
    )
    flash(result["msg"], "success" if result["ok"] else "error")
    return_url = request.form.get("return_url")
    return redirect(return_url or request.referrer or url_for("speedometers.slots_view"))


@speedometers_bp.route("/speedometers/verify_not_found", methods=["POST"])
@login_required
def verify_not_found():
    device_id = request.form.get("device_id")
    user = session.get("fio", "unknown")
    result = verify.do_verify_not_found(device_id, user)
    flash(result["msg"], "warning" if result["ok"] else "error")
    return_url = request.form.get("return_url")
    return redirect(return_url or request.referrer or url_for("speedometers.slots_view"))


# ===== PENDING =====

@speedometers_bp.route("/speedometers/pending", methods=["GET"])
@login_required
@role_required(["kip", "admin"])
def pending_list():
    pending = verify.get_pending_list()
    return render_template("speedometers_pending.html", pending=pending)


@speedometers_bp.route("/speedometers/pending/<pending_id>/approve", methods=["POST"])
@login_required
@role_required(["kip", "admin"])
def pending_approve(pending_id):
    user = session.get("fio", "unknown")
    result = verify.do_pending_approve(pending_id, user)
    flash(result["msg"], "success" if result["ok"] else "error")
    return redirect(url_for("speedometers.pending_list"))


@speedometers_bp.route("/speedometers/pending/<pending_id>/reject", methods=["POST"])
@login_required
@role_required(["kip", "admin"])
def pending_reject(pending_id):
    user = session.get("fio", "unknown")
    result = verify.do_pending_reject(pending_id, user)
    flash(result["msg"], "info")
    return redirect(url_for("speedometers.pending_list"))
    
    