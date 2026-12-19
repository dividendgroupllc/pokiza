"""Customer ro'yxatidagi «Shu oy savdosi» ustuni (egasi talabi 2026-12-19).

Frappe ro'yxat ustuni faqat bazadagi maydondan olinadi — jonli hisoblab ko'rsatib
bo'lmaydi. Shuning uchun qiymat `Customer.custom_oylik_savdo` ga yozib boriladi va
uch joyda yangilanadi:

    Sales Invoice saqlanganda / bekor qilinganda / o'chirilganda -> o'sha mijoz
    har kuni 00:05 da                                            -> hamma mijoz

Kunlik to'liq yangilash ikki narsa uchun kerak: (1) oy almashganda eski oyning
summasi nolga tushishi shart — 1-dekabrda noyabrning raqami qolib ketmasin;
(2) orqaga sana qo'yilgan yoki amend qilingan schyotlar hodisadan o'tmay qolsa ham
ertasiga o'z joyiga tushadi.

QORALAMA SCHYOTLAR HAM SANALADI (`docstatus < 2`) — egasi talabi 2026-12-19.
Sabab: bu biznesda schyotlar oy davomida qoralamada turadi va oy yopilgandan keyin
ommaviy tasdiqlanadi (avgust–noyabrda qoralama 0, dekabrda esa 195 ta qoralama va 0 ta
tasdiqlangan). Faqat tasdiqlanganini sanaganda ustun butun oy davomida 0 ko'rsatardi.

Shuning uchun bu raqam rahbar hisobotlaridagi «Savdo» (A2) ko'rsatkichidan FARQ QILADI —
u faqat `docstatus = 1` ni sanaydi (`pokiza.nazorat.metrics.savdo`). Qolgan ta'rif bir xil:
`base_net_total`, qaytarishlar manfiy bo'lib ayiriladi.
"""

import frappe
from frappe.utils import flt, get_first_day, get_last_day, getdate, nowdate

MAYDON = "custom_oylik_savdo"


def _oy(sana=None):
    """(oy boshi, oy oxiri) — berilgan sana tushadigan oy."""
    d = getdate(sana or nowdate())
    return get_first_day(d), get_last_day(d)


def hisobla(customer, sana=None):
    """Mijozning shu oydagi sof savdosi: qoralama + tasdiqlangan, qaytarishlar ayirilgan."""
    f, t = _oy(sana)
    return flt(
        frappe.db.sql(
            """SELECT SUM(base_net_total) FROM `tabSales Invoice`
            WHERE docstatus < 2 AND customer = %s AND posting_date BETWEEN %s AND %s""",
            (customer, f, t),
        )[0][0]
    )


def yangila(customer, sana=None):
    """Bitta mijozning ustunini yangilash. Qiymat o'zgarmagan bo'lsa yozilmaydi."""
    if not customer:
        return
    yangi = hisobla(customer, sana)
    eski = flt(frappe.db.get_value("Customer", customer, MAYDON))
    if abs(yangi - eski) > 0.009:
        frappe.db.set_value("Customer", customer, MAYDON, yangi, update_modified=False)
    return yangi


def sales_invoice(doc, method=None):
    """Sales Invoice hook (on_update / on_cancel / on_trash) — faqat shu schyotning mijozi."""
    try:
        yangila(doc.customer, doc.posting_date)
    except Exception:
        # ustun kosmetik — schyot tasdiqlanishini hech qachon to'xtatmasin
        frappe.log_error(title="Oylik savdo ustuni yangilanmadi")


def hammasi(sana=None):
    """Kunlik to'liq yangilash: savdosi borlarga summa, qolganlarga 0.

    `update_modified=False` — mijozning «oxirgi o'zgargan» vaqti har kuni
    surilib ketmasin (ro'yxatdagi saralash va «3 d» ko'rsatkichi buzilmasin).
    """
    f, t = _oy(sana)
    rows = frappe.db.sql(
        """SELECT customer, SUM(base_net_total) AS summa FROM `tabSales Invoice`
        WHERE docstatus < 2 AND posting_date BETWEEN %s AND %s GROUP BY customer""",
        (f, t),
        as_dict=True,
    )
    savdo = {r.customer: flt(r.summa) for r in rows}

    yangilandi = 0
    for nom, eski in frappe.db.sql(
        f"SELECT name, IFNULL(`{MAYDON}`, 0) FROM `tabCustomer` WHERE disabled = 0"
    ):
        yangi = savdo.get(nom, 0.0)
        if abs(yangi - flt(eski)) > 0.009:
            frappe.db.set_value("Customer", nom, MAYDON, yangi, update_modified=False)
            yangilandi += 1
    frappe.db.commit()
    return {"oy": f"{f:%Y-%m}", "mijoz": len(savdo), "yangilandi": yangilandi}
