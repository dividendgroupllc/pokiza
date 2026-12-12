"""Sotuvda to'lov intizomi nazorati — OGOHLANTIRISH, tanlanganlarga TAQIQ.

Egasi qarori (2026-12-12): «limitdan oshib ketsa hozircha cheklov
qo'ymasin, ogohlantirish bo'lsin. Va shunaqa ptichka bo'lsinki
belgilangan mijozlarga sotish taqiqlansin, qolganlariga faqat
ogohlantirish chiqsin.»

Shuning uchun ERPNext'ning o'z kredit limiti (`check_credit_limit`)
ISHLATILMAYDI: u doim bloklaydi, «ba'zisiga ogohlantirish, ba'zisiga
taqiq» degan holatni bera olmaydi. Nazorat shu yerda bitta joyda:
    chegaradan oshdi + ptichka yo'q  -> sariq ogohlantirish, hujjat saqlanadi
    chegaradan oshdi + ptichka bor   -> saqlanmaydi (throw)

CHEGARA ikki xil kelishuvga qarab:
  * «Limit» turi  — kartadagi «Qoldiq limiti (so'm)».
  * «Foiz» turi   — o'tgan davrda mijozda qolishi mumkin bo'lgan summa
    (70/30 da savdoning 30%). Ya'ni «kelishuv bo'yicha ruxsat etilgan
    qarz». Undan oshgani = kelishuv buzilgani.

TEZLIK: schyot saqlash tezligi alohida og'riq nuqtasi bo'lgani uchun bu
yerda og'ir hisob yurgizilmaydi — chegara avval tayyor «Mijoz Tolov
Rejasi» hujjatidan olinadi (1 ta yengil so'rov), faqat reja bo'lmasa
bitta SI yig'indisi hisoblanadi. Kelishuvi yo'q mijozda umuman
tekshiruv yo'q.
"""

import frappe
from frappe import _
from frappe.utils import (add_days, flt, fmt_money, get_first_day, getdate,
                          nowdate)

BARDOSHLIK = 1000  # so'm — tiyin darajasidagi oshish buzish emas


def sales_order(doc, method=None):
    _tekshir(doc, doc.get("customer"), flt(doc.get("base_grand_total")),
             _("buyurtma"))


def sales_invoice(doc, method=None):
    if doc.get("is_return"):
        return  # qaytarish qarzni kamaytiradi — to'sib bo'lmaydi
    _tekshir(doc, doc.get("customer"), flt(doc.get("base_grand_total")),
             _("schyot"))


def _tekshir(doc, mijoz, summa, hujjat_nomi):
    if not mijoz or doc.docstatus == 2:
        return
    holat = chegara_holati(mijoz, qoshimcha=summa)
    if not holat or not holat.get("oshdi"):
        return

    karta = holat["karta"]
    matn = _(
        "<b>{mijoz}</b> — to'lov kelishuvi chegarasidan oshdi.<br><br>"
        "Kelishuv bo'yicha qolishi mumkin: <b>{chegara}</b><br>"
        "Hozirgi qarzi: <b>{qarz}</b><br>"
        "Shu {hujjat} bilan: <b>{jami}</b><br>"
        "<span style='color:var(--red-600)'>Oshgan summa: "
        "<b>{oshgan}</b></span>"
    ).format(
        mijoz=frappe.utils.escape_html(mijoz),
        chegara=_pul(holat["chegara"]), qarz=_pul(holat["qarz"]),
        hujjat=hujjat_nomi, jami=_pul(holat["jami"]),
        oshgan=_pul(holat["oshgan"]),
    )

    if karta.get("sotuv_taqiq"):
        sabab = karta.get("taqiq_sabab")
        if sabab:
            matn += "<br><br><b>" + _("Sabab") + ":</b> " + \
                frappe.utils.escape_html(sabab)
        matn += "<br><br>" + _(
            "Bu mijozda «chegaradan oshsa sotish taqiqlansin» belgisi "
            "yoqilgan. Davom etish uchun mijoz to'lovni yopishi yoki "
            "kartadagi belgi olinishi kerak."
        )
        frappe.throw(matn, title=_("Sotish taqiqlangan"))

    frappe.msgprint(matn, title=_("Diqqat: kelishuv chegarasidan oshdi"),
                    indicator="orange")


# ------------------------------------------------------------- chegara

def chegara_holati(mijoz, qoshimcha=0.0):
    """{oshdi, chegara, qarz, jami, oshgan, karta} yoki None.

    None — mijozda to'lov kelishuvi yo'q (nazorat qilinmaydi).
    """
    karta = _karta(mijoz)
    if not karta:
        return None

    chegara = _chegara(karta, mijoz)
    if chegara is None:
        return None

    qarz = _qarz(mijoz)
    jami = flt(qarz) + flt(qoshimcha)
    oshgan = jami - flt(chegara)
    return {
        "oshdi": oshgan > BARDOSHLIK, "chegara": flt(chegara),
        "qarz": flt(qarz), "jami": jami, "oshgan": oshgan, "karta": karta,
    }


def _karta(mijoz):
    # Kelishuv zanjiri bo'lsa — BUGUN amalda bo'lgani ustun (karta
    # maydonlari baribir undan to'ldiriladi, lekin zanjir manba).
    from pokiza.pokiza_for_business.doctype.mijoz_tolov_kelishuvi\
        .mijoz_tolov_kelishuvi import amaldagi

    kel = amaldagi(mijoz)
    if kel:
        return {
            "turi": kel["qoldiq_turi"],
            "qoladigan_foiz": kel["qoladigan_foiz"],
            "tolov_foiz": 100.0 - kel["qoladigan_foiz"],
            "limit": kel["qoldiq_limiti"],
            "davr_turi": kel["davr_turi"],
            "davr_boshi_kuni": kel["davr_boshi_kuni"],
            "sotuv_taqiq": kel["sotuv_taqiq"],
            "taqiq_sabab": kel["taqiq_sabab"],
        }

    k = frappe.get_cached_value(
        "Customer", mijoz,
        ["custom_qoldiq_turi", "custom_qoladigan_foiz", "custom_limit_summa",
         "custom_tolov_foiz", "custom_kredit_blok", "custom_taqiq_sabab",
         "custom_davr_turi", "custom_davr_boshi_kuni"],
        as_dict=True,
    ) or {}
    turi = k.get("custom_qoldiq_turi")
    if not turi and not flt(k.get("custom_tolov_foiz")):
        return None  # kelishuvsiz mijoz — hukm qilinmaydi
    return {
        "turi": turi or "Foiz",
        "qoladigan_foiz": flt(k.get("custom_qoladigan_foiz")),
        "tolov_foiz": flt(k.get("custom_tolov_foiz")),
        "limit": flt(k.get("custom_limit_summa")),
        "davr_turi": k.get("custom_davr_turi"),
        "davr_boshi_kuni": k.get("custom_davr_boshi_kuni"),
        "sotuv_taqiq": k.get("custom_kredit_blok"),
        "taqiq_sabab": k.get("custom_taqiq_sabab"),
    }


def _chegara(karta, mijoz):
    """Kelishuv bo'yicha ruxsat etilgan qarz. None — aniqlab bo'lmadi
    (bunday holatda hech qanday xabar chiqmaydi: noto'g'ri ogohlantirish
    sotuvchini chalg'itishdan ko'ra jim turish ma'qul)."""
    if karta["turi"] == "Limit":
        return karta["limit"] if karta["limit"] > 0 else None

    foiz = (karta["qoladigan_foiz"] if karta["qoladigan_foiz"]
            else max(0.0, 100.0 - karta["tolov_foiz"]))
    if foiz <= 0:
        return 0.0  # NAXT (100% yopiladi) — qarz qolmasligi kerak

    _f, davr_oxiri = _oxirgi_davr(karta)

    # 1-manba: oy boshida muzlatilgan reja (tayyor raqam, 1 yengil so'rov)
    tayyor = frappe.db.sql(
        """SELECT qolishi_mumkin, davr_oxiri FROM `tabMijoz Tolov Rejasi`
           WHERE mijoz = %s AND reja_oyi <= %s
           ORDER BY reja_oyi DESC LIMIT 1""",
        (mijoz, get_first_day(getdate(nowdate()))))
    if tayyor and flt(tayyor[0][0]) > 0:
        qoldiq, davr_oxiri = flt(tayyor[0][0]), getdate(tayyor[0][1])
    else:
        # 2-manba: o'tgan yopilgan davr savdosi x foiz
        savdo = _savdo(mijoz, _f, davr_oxiri)
        if not savdo:
            return None
        qoldiq = savdo * foiz / 100.0

    # OCHIQ DAVR: davr yopilgandan keyin olingan tovarning muddati hali
    # kelmagan — uni «chegaradan oshgan» deb hisoblash noto'g'ri bo'lardi
    # (aks holda muntazam savdo qiladigan deyarli HAR mijoz doim qizil
    # turardi va ogohlantirish ma'nosini yo'qotardi).
    return qoldiq + _savdo(mijoz, add_days(davr_oxiri, 1), getdate(nowdate()))


def _savdo(mijoz, f, t):
    if f > t:
        return 0.0
    return flt(frappe.db.sql(
        """SELECT SUM(base_grand_total) FROM `tabSales Invoice`
           WHERE docstatus = 1 AND customer = %s
             AND posting_date BETWEEN %s AND %s""", (mijoz, f, t))[0][0])


def _oxirgi_davr(karta):
    """Reja hujjati yo'q bo'lgan holat uchun — oxirgi yopilgan davr.
    pokiza.api.tolov_taqvimi.davr_oraligi bilan bir xil qoida."""
    from pokiza.api.tolov_taqvimi import davr_oraligi

    return davr_oraligi(
        {"davr_turi": karta["davr_turi"],
         "davr_boshi_kuni": karta["davr_boshi_kuni"]},
        get_first_day(getdate(nowdate())))


def _qarz(mijoz):
    return flt(frappe.db.sql(
        """SELECT SUM(debit - credit) FROM `tabGL Entry`
           WHERE is_cancelled = 0 AND party_type = 'Customer' AND party = %s""",
        mijoz)[0][0])


def _pul(x):
    return fmt_money(flt(x), currency=frappe.defaults.get_global_default("currency"))
