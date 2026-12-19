"""Ombor zakaz prognozi — omborchi uchun «nima tugayapti, nimani qachon zakaz qilish kerak».

Nega sarf tarixidan hisoblanadi: ERPNext'ning o'z reorder mexanizmi (Item Reorder /
safety_stock / lead_time_days) bu bazada UMUMAN sozlanmagan (0 ta qator), Purchase Order
ham ishlatilmaydi — xarid to'g'ridan-to'g'ri Purchase Invoice (update_stock=1) bilan
kiritiladi. Shuning uchun chegara qo'lda kiritilgan raqamdan emas, haqiqiy chiqimdan
olinadi va o'zi yangilanib turadi.

Hisob zanjiri (har mahsulot/ombor kesimida):

    kunlik sarf  = davr chiqimi / faol kun   (yangi yarmiga 0.6, eskisiga 0.4 vazn —
                   o'sayotgan sarf tezroq sezilsin)
    yetadi       = qoldiq / kunlik sarf
    nuqta        = kunlik sarf x (yetkazish + zaxira)      <- shu yerga tushsa zakaz vaqti
    zakaz        = kunlik sarf x (yetkazish + zaxira + qoplash) - qoldiq

«faol kun» — mahsulot omborda harakatlangan kun soni, davrdan katta bo'lolmaydi: yangi
kiritilgan mahsulotning 60 kunlik o'rtachasi sun'iy ravishda past chiqmasligi uchun.

Yetkazish/zaxira muddati mahsulotga qarab har xil: Item'dagi `custom_yetkazish_kuni` va
`custom_zaxira_kuni` (add_ombor_prognoz_fields patchi). To'ldirilmagan bo'lsa umumiy
standart qo'llanadi.

Prognozga faqat HAQIQATAN xarid qilinadigan mahsulot kiradi: oxirgi `xarid_oyna` kun
ichida tasdiqlangan xarid fakturasida uchragani. Item.is_purchase_item bu bazada
yaroqsiz — u 608 ta mahsulotning hammasida 1 qilib qo'yilgan, ishlab chiqariladigan
tayyor mahsulotda ham.
"""

import frappe
from frappe.utils import add_days, cint, flt, getdate, nowdate

# standartlar (hisobot filtri va kunlik ogohlantirish shu qiymatlardan boshlanadi)
DAVR_KUN = 60  # sarf o'rtachasi necha kunlik tarixdan olinadi
YETKAZISH_KUN = 7  # zakaz berilgandan tovar kelguncha
ZAXIRA_KUN = 3  # xavfsizlik zaxirasi
QOPLASH_KUN = 30  # bir zakaz necha kunga yetsin
XARID_OYNA = 180  # shuncha kun ichida xarid qilingan mahsulotlargina prognozga kiradi

YANGI_VAZN = 0.6  # davrning yangi yarmi vazni (eskisiga 1 - YANGI_VAZN)
EPS = 0.001

# holat kodi -> (belgi, nom, shoshilinchlik tartibi)
HOLATLAR = {
    "tugagan": ("🔴", "Tugagan", 0),
    "shoshilinch": ("🔴", "Shoshilinch", 1),
    "zakaz": ("🟠", "Zakaz kerak", 2),
    "kuzatuv": ("🟡", "Kuzatuv", 3),
    "yetarli": ("🟢", "Yetarli", 4),
    "harakatsiz": ("⚪", "Harakatsiz", 5),
}
OGOHLANTIRISH_HOLATLARI = ("tugagan", "shoshilinch", "zakaz")


def _xarid_qilinadigan(gacha, oyna):
    """{item_code: (oxirgi_sana, oxirgi_narx, postavshik)} — oxirgi `oyna` kunda haqiqatan xarid qilinganlar.

    Har mahsulot bo'yicha eng oxirgi tasdiqlangan (qaytarish emas) xarid fakturasi qatori.
    """
    rows = frappe.db.sql(
        """
        SELECT pii.item_code,
               p.posting_date AS sana,
               pii.base_rate AS narx,
               COALESCE(NULLIF(p.supplier_name, ''), p.supplier) AS postavshik
        FROM `tabPurchase Invoice Item` pii
        INNER JOIN `tabPurchase Invoice` p ON p.name = pii.parent
        WHERE p.docstatus = 1 AND p.is_return = 0
          AND p.posting_date BETWEEN %(dan)s AND %(gacha)s
        ORDER BY pii.item_code, p.posting_date, p.posting_time, p.creation, pii.idx
        """,
        {"dan": add_days(gacha, -cint(oyna)), "gacha": gacha},
        as_dict=True,
    )
    # ORDER BY o'sish tartibida — oxirgisi ustiga yozilib, eng yangisi qoladi
    return {r.item_code: (r.sana, flt(r.narx), r.postavshik) for r in rows}


def _sarf(dan, gacha, orta):
    """{(item_code, warehouse): {...}} — davrdagi chiqim, yangi/eski yarimga ajratilgan."""
    rows = frappe.db.sql(
        """
        SELECT item_code, warehouse,
               SUM(CASE WHEN posting_date >= %(orta)s THEN -actual_qty ELSE 0 END) AS yangi,
               SUM(CASE WHEN posting_date <  %(orta)s THEN -actual_qty ELSE 0 END) AS eski,
               MIN(posting_date) AS birinchi
        FROM `tabStock Ledger Entry`
        WHERE is_cancelled = 0 AND actual_qty < 0
          AND posting_date BETWEEN %(dan)s AND %(gacha)s
        GROUP BY item_code, warehouse
        """,
        {"dan": dan, "gacha": gacha, "orta": orta},
        as_dict=True,
    )
    return {(r.item_code, r.warehouse): r for r in rows}


def _faol_kun(birinchi_harakat, dan, gacha, davr_kun):
    """Mahsulot shu davrda necha kun «yashagan» — o'rtacha shunga bo'linadi.

    Davrning o'rtasida kiritilgan mahsulotning sarfini butun davrga bo'lish uni sun'iy
    ravishda sekin ko'rsatadi va zakaz kech beriladi.
    """
    if not birinchi_harakat:
        return davr_kun
    b = getdate(birinchi_harakat)
    if b <= getdate(dan):
        return davr_kun
    return max(1, (getdate(gacha) - b).days + 1)


def _holat(qoldiq, kunlik, yetadi, yetkazish, zaxira, qoplash):
    if kunlik <= EPS:
        return "harakatsiz" if qoldiq > EPS else "tugagan"
    if qoldiq <= EPS:
        return "tugagan"
    if yetadi < yetkazish:
        return "shoshilinch"
    if yetadi < yetkazish + zaxira:
        return "zakaz"
    if yetadi < yetkazish + zaxira + qoplash:
        return "kuzatuv"
    return "yetarli"


def hisobla(
    warehouse=None,
    item_group=None,
    davr_kun=DAVR_KUN,
    yetkazish_kun=YETKAZISH_KUN,
    zaxira_kun=ZAXIRA_KUN,
    qoplash_kun=QOPLASH_KUN,
    xarid_oyna=XARID_OYNA,
    bugun=None,
):
    """Prognoz qatorlari, eng shoshilinchi birinchi.

    Qaytadi: [{item_code, item_name, item_group, warehouse, stock_uom, qoldiq, kunlik,
               tendensiya, yetadi, nuqta, zakaz, holat, holat_nom, belgi, oxirgi_xarid,
               oxirgi_narx, postavshik, summa}]
    """
    gacha = getdate(bugun or nowdate())
    davr_kun = max(7, cint(davr_kun) or DAVR_KUN)
    dan = add_days(gacha, -(davr_kun - 1))
    orta = add_days(gacha, -(davr_kun // 2 - 1))

    xaridlar = _xarid_qilinadigan(gacha, xarid_oyna)
    if not xaridlar:
        return []

    shart = ["b.item_code IN %(itemlar)s", "i.disabled = 0"]
    params = {"itemlar": tuple(xaridlar)}
    if warehouse:
        shart.append("b.warehouse = %(warehouse)s")
        params["warehouse"] = warehouse
    if item_group:
        shart.append("i.item_group = %(item_group)s")
        params["item_group"] = item_group

    qoldiqlar = frappe.db.sql(
        f"""
        SELECT b.item_code, b.warehouse, b.actual_qty AS qoldiq,
               COALESCE(NULLIF(i.item_name, ''), i.name) AS item_name,
               i.item_group, i.stock_uom,
               i.custom_yetkazish_kuni AS item_yetkazish,
               i.custom_zaxira_kuni AS item_zaxira,
               i.custom_prognozdan_chiqar AS chiqarilgan
        FROM `tabBin` b
        INNER JOIN `tabItem` i ON i.name = b.item_code
        WHERE {' AND '.join(shart)}
        """,
        params,
        as_dict=True,
    )

    sarflar = _sarf(dan, gacha, orta)
    yarim = davr_kun / 2.0
    out = []

    for r in qoldiqlar:
        if cint(r.chiqarilgan):
            continue
        s = sarflar.get((r.item_code, r.warehouse))
        qoldiq = flt(r.qoldiq)
        if not s and abs(qoldiq) <= EPS:
            continue  # na qoldiq, na sarf — ro'yxatni shishirmasin

        faol = _faol_kun(s and s.birinchi, dan, gacha, davr_kun)
        if s:
            # vaznli o'rtacha: yangi yarmi og'irroq, shuning uchun o'sayotgan sarf tezroq seziladi
            yangi_kunlik = flt(s.yangi) / min(yarim, faol) if min(yarim, faol) else 0.0
            eski_kunlik = flt(s.eski) / max(1.0, faol - yarim) if faol > yarim else yangi_kunlik
            kunlik = YANGI_VAZN * yangi_kunlik + (1 - YANGI_VAZN) * eski_kunlik
            tendensiya = ((yangi_kunlik / eski_kunlik - 1) * 100) if eski_kunlik > EPS else None
        else:
            kunlik = 0.0
            tendensiya = None

        yetkazish = cint(r.item_yetkazish) or cint(yetkazish_kun) or YETKAZISH_KUN
        zaxira = cint(r.item_zaxira) if cint(r.item_zaxira) else cint(zaxira_kun)
        qoplash = cint(qoplash_kun) or QOPLASH_KUN

        yetadi = (qoldiq / kunlik) if kunlik > EPS else None
        nuqta = kunlik * (yetkazish + zaxira)
        zakaz = max(0.0, kunlik * (yetkazish + zaxira + qoplash) - qoldiq)
        holat = _holat(qoldiq, kunlik, yetadi if yetadi is not None else 1e9, yetkazish, zaxira, qoplash)

        sana, narx, postavshik = xaridlar.get(r.item_code, (None, 0.0, None))
        out.append(
            {
                "item_code": r.item_code,
                "item_name": r.item_name,
                "item_group": r.item_group,
                "warehouse": r.warehouse,
                "stock_uom": r.stock_uom,
                "qoldiq": flt(qoldiq, 2),
                "kunlik": flt(kunlik, 2),
                "tendensiya": flt(tendensiya, 0) if tendensiya is not None else None,
                "yetadi": flt(yetadi, 1) if yetadi is not None else None,
                "nuqta": flt(nuqta, 2),
                "zakaz": flt(zakaz, 2),
                "yetkazish_kun": yetkazish,
                "holat": holat,
                "belgi": HOLATLAR[holat][0],
                "holat_nom": HOLATLAR[holat][1],
                "oxirgi_xarid": sana,
                "oxirgi_narx": flt(narx, 2),
                "postavshik": postavshik,
                "summa": flt(zakaz * narx, 2),
            }
        )

    # eng shoshilinchi birinchi; ichida — qoldiq tezroq tugaydigani
    out.sort(key=lambda x: (HOLATLAR[x["holat"]][2], x["yetadi"] if x["yetadi"] is not None else 1e9))
    return out


def zakaz_kerak(**kw):
    """Faqat ogohlantirishga arziydigan qatorlar (tugagan / shoshilinch / zakaz kerak)."""
    return [r for r in hisobla(**kw) if r["holat"] in OGOHLANTIRISH_HOLATLARI]
