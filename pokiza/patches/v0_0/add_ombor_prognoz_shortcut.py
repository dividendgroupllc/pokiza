"""«Ombor» workspace'iga zakaz prognozi yorlig'i (2026-12-18).

Omborchi shu sahifaga tushadi — hisobot «Ombor qoldig'i (fakt)» yonida tursin,
izlab yurmasin.
"""

import frappe

WORKSPACE = "Ombor"
HISOBOT = "Ombor Buyurtma Prognozi"
NOM = "Zakaz prognozi"


def execute():
    if not frappe.db.exists("Workspace", WORKSPACE) or not frappe.db.exists("Report", HISOBOT):
        return
    if frappe.db.exists("Workspace Shortcut", {"parent": WORKSPACE, "link_to": HISOBOT}):
        return

    ws = frappe.get_doc("Workspace", WORKSPACE)
    ws.append(
        "shortcuts",
        {
            "type": "Report",
            "label": NOM,
            "link_to": HISOBOT,
            "report_ref_doctype": frappe.db.get_value("Report", HISOBOT, "ref_doctype"),
            "color": "Orange",
        },
    )
    ws.save(ignore_permissions=True)
    frappe.clear_cache()
