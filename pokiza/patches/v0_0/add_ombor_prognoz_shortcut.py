"""«Ombor» workspace'iga zakaz prognozi yorlig'i (2026-12-19).

Omborchi shu sahifaga tushadi — hisobot «Ombor qoldig'i (fakt)» yonida tursin,
izlab yurmasin.

DIQQAT: Workspace'da yorliq IKKI joyga yozilishi kerak — `shortcuts` bolalar
jadvaliga VA `content` dagi joylashuv JSON'iga. Faqat jadvalga qo'shilsa yorliq
bazada turadi, lekin sahifada CHIZILMAYDI (content — bloklar tartibi, Frappe shuni
o'qib chizadi).
"""

import json

import frappe

WORKSPACE = "Ombor"
HISOBOT = "Ombor Buyurtma Prognozi"
NOM = "Zakaz prognozi"


def execute():
    if not frappe.db.exists("Workspace", WORKSPACE) or not frappe.db.exists("Report", HISOBOT):
        return

    ws = frappe.get_doc("Workspace", WORKSPACE)
    ozgardi = False

    # 1) shortcuts jadvali
    if not any(s.link_to == HISOBOT for s in ws.shortcuts):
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
        ozgardi = True

    # 2) content — sahifada chizilishi uchun
    try:
        content = json.loads(ws.content or "[]")
    except ValueError:
        content = []
    if not any(b.get("data", {}).get("shortcut_name") == NOM for b in content):
        content.append(
            {
                "id": frappe.generate_hash(length=10),
                "type": "shortcut",
                "data": {"shortcut_name": NOM, "col": 3},
            }
        )
        ws.content = json.dumps(content)
        ozgardi = True

    if ozgardi:
        ws.save(ignore_permissions=True)
        frappe.clear_cache()
