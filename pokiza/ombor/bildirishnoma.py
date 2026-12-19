"""Omborchiga har kungi zakaz ogohlantirishi: ERP ichidagi qo'ng'iroqcha (email YO'Q).

hooks.py scheduler_events orqali har kuni ertalab ishlaydi. Yuboriladigan narsa —
hisobotdagi aynan o'sha raqamlar (`pokiza.ombor.prognoz`), faqat shoshilinch qatorlar.

Email ATAYIN yuborilmaydi (egasi talabi 2026-12-19: ERP'dagi manzillar soxta, xat
yuborish faqat Email Queue'ni xato bilan to'ldiradi). Frappe'ning o'zi ham bu yozuvga
xat yubormaydi: `type = "Alert"` uning standart `notification_skip_email_types`
ro'yxatida, shuning uchun `Notification Log.after_insert` email bosqichini o'tkazib
yuboradi. Ya'ni email qayta paydo bo'lishi uchun shu fayldagi kodni ATAYIN
o'zgartirish kerak bo'ladi.

Takrorlanmaslik: bir kunda bir foydalanuvchiga bir marta. Scheduler ikki marta ishlasa
ham ikkinchisi o'tmaydi — o'sha kungi Notification Log bor-yo'qligi tekshiriladi
(`nazorat` modulidagi «claim» yondashuvining yengil varianti; bu yerda alohida jurnal
doctype kerak emas, chunki Notification Log'ning o'zi jurnal vazifasini bajaradi).
"""

import frappe
from frappe.utils import flt, fmt_money, get_link_to_report, getdate, nowdate

from pokiza.ombor import prognoz

# Kimga kelsin: omborchi (Ombor) + rahbariyat/admin (Stock Manager)
ROLLAR = ("Ombor", "Stock Manager")
CHEGARA = 25  # bildirishnomada nechta qator ko'rsatilsin (qolgani «va yana N ta»)
HISOBOT = "Ombor Buyurtma Prognozi"


def _qabul_qiluvchilar():
    """[user] — faol, ROLLAR dagi roli bor tizim foydalanuvchilari."""
    users = frappe.get_all(
        "Has Role",
        filters={"role": ["in", ROLLAR], "parenttype": "User"},
        pluck="parent",
        distinct=True,
    )
    if not users:
        return []
    return frappe.get_all(
        "User",
        filters={"name": ["in", users], "enabled": 1, "user_type": "System User"},
        pluck="name",
    )


def _yuborilganmi(user, sana):
    """Shu kuni shu foydalanuvchiga allaqachon yuborilganmi."""
    return bool(
        frappe.db.exists(
            "Notification Log",
            {
                "for_user": user,
                "subject": ["like", f"%{sana:%d.%m.%Y}%"],
                "document_type": "Report",
                "document_name": HISOBOT,
            },
        )
    )


def _matn(rows, sana):
    """Bildirishnoma matni (HTML). Jadval — shoshilinchi birinchi."""
    pul = frappe.defaults.get_global_default("currency") or "UZS"
    jami_summa = sum(r["summa"] for r in rows)
    sanoq = {}
    for r in rows:
        sanoq[r["holat_nom"]] = sanoq.get(r["holat_nom"], 0) + 1
    boshlanish = ", ".join(f"{nom}: {n} ta" for nom, n in sanoq.items())

    qatorlar = []
    for r in rows[:CHEGARA]:
        yetadi = f"{r['yetadi']:.1f}" if r["yetadi"] is not None else "—"
        qatorlar.append(
            f"<tr>"
            f"<td>{r['belgi']} {frappe.utils.escape_html(r['item_name'])}</td>"
            f"<td style='text-align:right'>{flt(r['qoldiq'], 2)} {frappe.utils.escape_html(r['stock_uom'] or '')}</td>"
            f"<td style='text-align:right'>{yetadi}</td>"
            f"<td style='text-align:right'><b>{flt(r['zakaz'], 2)}</b></td>"
            f"<td style='text-align:right'>{fmt_money(r['summa'], currency=pul)}</td>"
            f"<td>{frappe.utils.escape_html(r['postavshik'] or '—')}</td>"
            f"</tr>"
        )

    qolgani = ""
    if len(rows) > CHEGARA:
        qolgani = f"<p><i>… va yana {len(rows) - CHEGARA} ta mahsulot — to'liq ro'yxat hisobotda.</i></p>"

    return f"""
<p><b>{sana:%d.%m.%Y}</b> holatiga ko'ra <b>{len(rows)} ta mahsulot</b> zakaz qilinishi kerak.</p>
<p>{boshlanish}. Taxminiy zakaz summasi: <b>{fmt_money(jami_summa, currency=pul)}</b>.</p>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px">
  <thead style="background:#f4f5f6">
    <tr>
      <th align="left">Mahsulot</th><th>Qoldiq</th><th>Yetadi (kun)</th>
      <th>Zakaz qilish</th><th>Summa</th><th align="left">Postavshik</th>
    </tr>
  </thead>
  <tbody>{''.join(qatorlar)}</tbody>
</table>
{qolgani}
<p>{get_link_to_report(HISOBOT, label="To'liq hisobotni ochish")}</p>
"""


def kunlik_ogohlantirish(bugun=None):
    """Har kungi tekshiruv: zakaz kerak bo'lsa — ERP ichidagi bildirishnoma."""
    sana = getdate(bugun or nowdate())
    rows = prognoz.zakaz_kerak(bugun=sana)
    if not rows:
        return {"qator": 0, "yuborildi": 0}

    mavzu = f"🟠 Ombor: {len(rows)} ta mahsulot zakaz kerak ({sana:%d.%m.%Y})"
    matn = _matn(rows, sana)
    yuborildi = 0

    for user in _qabul_qiluvchilar():
        if _yuborilganmi(user, sana):
            continue
        try:
            frappe.get_doc(
                {
                    "doctype": "Notification Log",
                    "for_user": user,
                    "type": "Alert",  # email yuborilmaydigan tur — fayl boshidagi izohga qarang
                    "subject": mavzu,
                    "email_content": matn,
                    "document_type": "Report",
                    "document_name": HISOBOT,
                }
            ).insert(ignore_permissions=True)
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title="Ombor prognoz: bildirishnoma yozilmadi")
            continue
        yuborildi += 1

    return {"qator": len(rows), "yuborildi": yuborildi}
