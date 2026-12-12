# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""Customer ichidagi «Kartochka» bo'limi — mijoz + SKU + norma + narx/bonus.

2026-12-04 (egasi qarori): alohida «Mijoz Kartochkasi» doctype'i Customer
ichiga ko'chirildi. Vazifasi o'zgarmagan (PDF spec 2026-09-21): mijoz+SKU
tanlanganda norma va sotuv shartlari shu bo'limdan olinadi; tannarx
muzlatilgan Tannarx Davridan; bonusdan keyingi narx va marja server tomonda
hisoblanadi (brauzerdan kelgan qiymatga ishonilmaydi).

Muzlatish qoidasi avvalgidek: kartochka o'zgarishi O'TGAN davrga ta'sir
qilmaydi — sotuv paytida qiymatlar schyot qatoriga ko'chiriladi, har
o'zgarish Kartochka Ozgarish Jurnaliga yoziladi va o'chirilmaydi.

QO'RIQCHI (guard): Customer'ni ERPNext o'zi ham ko'p joyda saqlaydi
(kontakt, portal, boshqa oqimlar). Kartochka zanjiri FAQAT kartochka
maydonlari o'zgargandagina yuradi — aks holda kartochkasida nuqsoni bor
mijozning telefonini ham o'zgartirib bo'lmay qolardi (ma'lum holat:
SKU guruhi ko'chsa validate_guruhlar throw qiladi).
"""

import frappe
from frappe import _
from frappe.utils import flt

from pokiza.guruhlar import SOTUV_ILDIZ, sotuv_guruhlari  # noqa: E402

# 2026-11: ГП itemlari «Фарш» guruhiga ko'chirildi — ikkala guruh ham norma
NORMA_GURUHLAR = ("Готовый продукт", "Фарш")

# Jurnalga yoziladigan qator maydonlari — faqat odam kiritadiganlar
# (tannarx/marja hisoblanadi, ularning o'zgarishi BOM/ombordan kelib chiqadi)
KUZATILADIGAN = ("norma", "sotuv_narxi", "bonus_foiz", "amal_sana", "status")

# Guard kuzatadigan sarlavha maydonlari (custom_bonus_foiz ham kartochka
# umumiy bonusi hisoblanadi)
KARTA_SARLAVHA = (
    "custom_karta_holat", "custom_hudud", "custom_masul", "custom_tolov_sharti",
    "custom_bonus_foiz", "custom_limit_summa", "custom_kartochka_sana",
    "custom_karta_izoh", "custom_tolov_foiz", "custom_tolov_kuni",
    "custom_oldingi_tovar_sharti",
    # to'lov taqvimi kelishuvi (2026-12-12)
    "custom_qoldiq_turi", "custom_qoladigan_foiz", "custom_davr_turi",
    "custom_davr_boshi_kuni", "custom_ish_kuniga_surish", "custom_kredit_blok",
)


def _qator_izi(doc):
    """Guard uchun jadval «izi»: qatorlar tarkibi, qiymatlari va TARTIBI."""
    iz = []
    for q in doc.get("custom_karta_qatorlar") or []:
        iz.append((q.name, q.sku, q.norma, flt(q.sotuv_narxi, 2),
                   flt(q.bonus_foiz, 2), str(q.amal_sana or ""), q.status))
    for m in doc.get("custom_oylik_maqsadlar") or []:
        iz.append((m.name, m.yil, m.oy, flt(m.maqsad_kg), flt(m.maqsad_summa),
                   m.izoh or ""))
    for t in doc.get("custom_tolov_kunlari") or []:
        iz.append((t.name, t.kun, t.oy_siljishi or "", flt(t.ulush, 2),
                   t.izoh or ""))
    return iz


def _karta_ozgardimi(doc):
    old = doc.get_doc_before_save()
    if old is None:
        # yangi Customer: kartochka ma'lumoti kiritilgan bo'lsagina yuramiz
        return bool(
            doc.get("custom_karta_qatorlar") or doc.get("custom_oylik_maqsadlar")
            or any(doc.get(f) for f in KARTA_SARLAVHA)
        )
    for f in KARTA_SARLAVHA:
        if str(old.get(f) or "") != str(doc.get(f) or ""):
            return True
    return _qator_izi(old) != _qator_izi(doc)


def validate(doc, method=None):
    doc.flags.pokiza_karta_ozgardi = _karta_ozgardimi(doc)
    if not doc.flags.pokiza_karta_ozgardi:
        return
    bonus_defaultla(doc)
    validate_tolov_sharti(doc)
    validate_maqsadlar(doc)
    validate_guruhlar(doc)
    validate_takror(doc)
    kredit_limitni_sinxronla(doc)
    tartibga_keltir(doc)
    hisobla(doc)
    jurnalga_yoz(doc)


def on_update(doc, method=None):
    if not doc.flags.get("pokiza_karta_ozgardi"):
        return
    # aktiv_map() so'rov doirasida keshlanadi — kartochka shu so'rov
    # ichida o'zgarsa (masalan qoralama_toldir), kesh eskiradi
    frappe.local.pokiza_aktiv_karta_keshi = {}
    # kartochka narxi -> mijoz kesimidagi Item Price (pokiza/api/narx.py):
    # shundan keyin kartochka narxini ERPNext'ning o'zi ustun qo'yadi
    from pokiza.api.narx import sinxronla

    sinxronla(doc.name)


def validate_tolov_sharti(doc):
    """Nazorat (TZ C2): yopiladigan qism 0..100%, to'lov kuni 0..28 (0 = naqd)."""
    if not 0 <= (doc.custom_tolov_foiz or 0) <= 100:
        frappe.throw(_("Har oy yopiladigan qism 0 dan 100 % gacha bo'lishi kerak"))
    if not 0 <= (doc.custom_tolov_kuni or 0) <= 28:
        frappe.throw(_("To'lov kuni 0 dan 28 gacha bo'lishi kerak (0 = naqd)"))
    validate_taqvim_kelishuvi(doc)


def validate_taqvim_kelishuvi(doc):
    """To'lov taqvimi kelishuvi (2026-12-12).

    IKKI FOIZNI SINXRONLASH: «qoladigan» (mijoz bilan gaplashish tili,
    70/30 dagi 30) va «yopiladigan» (eski maydon, FIFO shkala shundan
    yuradi, 70/30 dagi 70). Ikkita haqiqat manbai bo'lib qolmasligi uchun
    bittasi o'zgarsa ikkinchisi avto to'g'rilanadi. Ustunlik qaysi maydon
    HAQIQATAN o'zgarganiga beriladi — shunda eski mijozlarda 70 ni
    tahrirlash ham, yangi mijozda 30 ni kiritish ham ishlaydi."""
    turi = doc.get("custom_qoldiq_turi")
    if not turi:
        return

    if turi == "Foiz":
        if not 0 <= flt(doc.custom_qoladigan_foiz) <= 100:
            frappe.throw(_("Qoladigan foiz 0 dan 100 % gacha bo'lishi kerak"))
        old = doc.get_doc_before_save()
        qoladigan_ozgardi = old is not None and (
            flt(old.get("custom_qoladigan_foiz")) != flt(doc.custom_qoladigan_foiz))
        if qoladigan_ozgardi or old is None or not flt(doc.custom_tolov_foiz):
            doc.custom_tolov_foiz = 100.0 - flt(doc.custom_qoladigan_foiz)
        else:
            doc.custom_qoladigan_foiz = 100.0 - flt(doc.custom_tolov_foiz)
        # «Foiz» kelishuvida limit ishlatilmaydi — Excelda ham 0 turadi
        doc.custom_limit_summa = 0
    elif turi == "Limit":
        if flt(doc.custom_limit_summa) <= 0:
            frappe.throw(_("«Limit» turidagi kelishuvda «Qoldiq limiti (so'm)» "
                           "to'ldirilishi shart"))
        doc.custom_qoladigan_foiz = 0

    if doc.get("custom_davr_turi") == "Siljuvchi davr":
        kun = int(doc.get("custom_davr_boshi_kuni") or 0)
        if not 1 <= kun <= 28:
            frappe.throw(_("Davr boshlanish kuni 1 dan 28 gacha bo'lishi kerak "
                           "(oy uzunligi turlicha bo'lgani uchun 29–31 qabul "
                           "qilinmaydi)"))

    qatorlar = doc.get("custom_tolov_kunlari") or []
    if not qatorlar:
        return
    korilgan, jami = set(), 0.0
    for r in qatorlar:
        if not 1 <= int(r.kun or 0) <= 31:
            frappe.throw(_("To'lov kunlari: kun 1 dan 31 gacha bo'lishi kerak"))
        kalit = (int(r.kun), r.oy_siljishi or "Keyingi oy")
        if kalit in korilgan:
            frappe.throw(_("To'lov kunlari: {0} ({1}) ikki marta kiritilgan")
                         .format(r.kun, kalit[1]))
        korilgan.add(kalit)
        jami += flt(r.ulush)
    if len(qatorlar) == 1 and not flt(qatorlar[0].ulush):
        qatorlar[0].ulush = 100
        jami = 100.0
    if abs(jami - 100.0) > 0.01:
        frappe.throw(_("To'lov kunlaridagi ulushlar yig'indisi 100 % bo'lishi "
                       "kerak (hozir {0} %)").format(flt(jami, 2)))


def kredit_limitni_sinxronla(doc):
    """«Qoldiq limiti» -> ERPNext'ning o'z kredit limiti (2026-12-12).

    Nega native jadval: ERPNext'da `check_credit_limit()` allaqachon bor —
    u Sales Order/Sales Invoice saqlanganda ishga tushadi, oshgan bo'lsa
    bloklaydi va faqat «Credit Controller» roli (Accounts Settings) ochadi.
    Parallel ogohlantirish yozishdan ko'ra shu mexanizmga ulanish to'g'ri:
    bitta haqiqat, standart xabar, standart chetlab o'tish yo'li.

    FAQAT biz boshqargan qatorga tegamiz: «Limitdan oshsa bloklasin»
    o'chirilsa yoki tur «Foiz» bo'lsa qator o'chiriladi, qo'lda kiritilgan
    boshqa kompaniyalar qatori saqlanadi.
    """
    kompaniya = (frappe.defaults.get_user_default("Company")
                 or frappe.db.get_single_value("Global Defaults", "default_company"))
    if not kompaniya:
        return

    yoqilgan = (doc.get("custom_kredit_blok")
                and doc.get("custom_qoldiq_turi") == "Limit"
                and flt(doc.custom_limit_summa) > 0)

    qatorlar = [r for r in (doc.get("credit_limits") or [])
                if r.company != kompaniya]
    if yoqilgan:
        qatorlar.append(frappe._dict({
            "doctype": "Customer Credit Limit",
            "company": kompaniya,
            "credit_limit": flt(doc.custom_limit_summa),
            "bypass_credit_limit_check": 0,
        }))
    doc.credit_limits = []
    for r in qatorlar:
        doc.append("credit_limits", {
            "company": r.company,
            "credit_limit": flt(r.credit_limit),
            "bypass_credit_limit_check": r.get("bypass_credit_limit_check") or 0,
        })


def validate_maqsadlar(doc):
    """Oylik maqsad: har oy bir marta, qiymat manfiy emas."""
    korilgan = set()
    for r in doc.get("custom_oylik_maqsadlar") or []:
        kalit = (r.yil, r.oy)
        if kalit in korilgan:
            frappe.throw(_("Maqsadlar jadvalida {0} {1} ikki marta kiritilgan").format(r.oy, r.yil))
        korilgan.add(kalit)
        if not 2020 <= (r.yil or 0) <= 2100:
            frappe.throw(_("Maqsadlar: yil noto'g'ri ({0})").format(r.yil))
        if (r.maqsad_kg or 0) < 0 or (r.maqsad_summa or 0) < 0:
            frappe.throw(_("Maqsad manfiy bo'lishi mumkin emas"))


def tartibga_keltir(doc):
    """Qatorlarni «Mahsulot Tartibi» ro'yxatiga qarab joylashtiradi.

    Накладная ketma-ketligi butun tizimda bitta joyda yuritiladi
    (egasi qarori 2026-10-31); kartochka undan o'qiydi — qatorlar qanday
    kiritilganidan qat'i nazar doim bir xil tartibda turadi.
    """
    from pokiza.pokiza_for_business.doctype.mahsulot_tartibi.mahsulot_tartibi import saralangan

    doc.custom_karta_qatorlar = saralangan(doc.custom_karta_qatorlar)


def bonus_defaultla(doc):
    """YANGI qatorga bonus Customer'ning umumiy foizidan default tushadi
    (egasi talabi 2026-09-24). Faqat bo'sh joyga — keyin istalgancha
    o'zgartirsa bo'ladi. (Avvalgi «kartochka bonusi vs Customer bonusi»
    ikkilanishi ko'chirishda yo'qoldi: endi manba bitta maydon.)"""
    b = flt(doc.custom_bonus_foiz)
    if not b:
        return
    for q in doc.get("custom_karta_qatorlar") or []:
        if q.is_new() and not flt(q.bonus_foiz):
            q.bonus_foiz = b


def validate_guruhlar(doc):
    """SKU faqat sotuv guruhidan, norma faqat ГП guruhidan bo'lsin.

    TEZLIK (2026-10-29): guruhlar BITTA so'rovda olinadi (batafsil tarix
    api/kartochka.py'da).
    """
    qatorlar = doc.get("custom_karta_qatorlar") or []
    itemlar = {q.sku for q in qatorlar if q.sku}
    itemlar |= {q.norma for q in qatorlar if q.norma}
    if not itemlar:
        return

    guruh = dict(frappe.db.sql(
        """
        SELECT name, item_group FROM `tabItem` WHERE name IN %(itemlar)s
        """,
        {"itemlar": tuple(itemlar)},
    ))

    for q in qatorlar:
        if q.sku and guruh.get(q.sku) not in sotuv_guruhlari():
            frappe.throw(_("{0}-qator: {1} «{2}» guruhidan emas").format(
                q.idx, q.sku, SOTUV_ILDIZ))
        if q.norma and guruh.get(q.norma) not in NORMA_GURUHLAR:
            frappe.throw(_("{0}-qator: {1} norma («{2}») guruhidan emas").format(
                q.idx, q.norma, " / ".join(NORMA_GURUHLAR)))


def validate_takror(doc):
    """Bitta SKU uchun bittadan ortiq Aktiv qator bo'lmasin."""
    aktiv = set()
    for q in doc.get("custom_karta_qatorlar") or []:
        if q.status != "Aktiv" or not q.sku:
            continue
        if q.sku in aktiv:
            frappe.throw(_("{0}-qator: «{1}» uchun ikkinchi Aktiv qator. "
                           "Eskisini Disabled qiling.").format(q.idx, q.sku_nomi or q.sku))
        aktiv.add(q.sku)


def hisobla(doc):
    """Tannarx MUZLATILGAN DAVRDAN o'qiladi, bu yerda hisoblanMAYDI.

    Manba bitta: pokiza.api.tannarx (Tannarx Davri) — tarix va sabab
    api/kartochka.py hamda eski mijoz_kartochkasi.py izohlarida.
    """
    from pokiza.api.tannarx import davr_map, joriy_tannarx

    karta = davr_map()
    for q in doc.get("custom_karta_qatorlar") or []:
        if q.sku:
            t = karta.get(q.sku) or joriy_tannarx(q.sku, norma=q.norma)
            q.tannarx = t["tannarx"]
            q.tannarx_tafsilot = "%s — %s" % (
                t.get("manba") or "?", t.get("izoh") or "")
        q.bonus_keyin_narx = flt(q.sotuv_narxi) * (1 - flt(q.bonus_foiz) / 100)
        q.marja_som = flt(q.bonus_keyin_narx) - flt(q.tannarx)
        q.marja_foiz = (
            q.marja_som / q.bonus_keyin_narx * 100 if flt(q.bonus_keyin_narx) else 0
        )


def jurnalga_yoz(doc):
    """Har bir qator maydoni o'zgarishini jurnalga yozadi (o'chirilmas iz).

    QATOR BIRLIGI — `name` (2026-10-29): bitta SKU ikki qatorda bo'lishi
    QONUNIY (eski Disabled + yangi Aktiv), SKU bo'yicha dict shunday
    juftlikni yo'qotardi. Bola qatorining `name`i o'zgarmaydi —
    identifikator shu (migratsiyada ham saqlanib qolgan).
    """
    if doc.is_new():
        return

    eski = {
        q.name: q
        for q in frappe.get_all(
            "Mijoz Kartochka Qatori",
            filters={"parent": doc.name, "parenttype": "Customer",
                     "parentfield": "custom_karta_qatorlar"},
            fields=["name", "sku"] + list(KUZATILADIGAN),
        )
    }

    yozuvlar = []
    for q in doc.get("custom_karta_qatorlar") or []:
        e = eski.pop(q.name, None)
        if e is None:
            yozuvlar.append((q.sku, "qator", "", "qo'shildi"))
            continue
        for maydon in KUZATILADIGAN:
            old_v, new_v = e.get(maydon), q.get(maydon)
            if maydon in ("sotuv_narxi", "bonus_foiz"):
                if flt(old_v, 2) == flt(new_v, 2):
                    continue
            elif str(old_v or "") == str(new_v or ""):
                continue
            yozuvlar.append((q.sku, maydon, old_v, new_v))

    # pop'dan keyin qolganlar — o'chirilgan qatorlar
    for e in eski.values():
        yozuvlar.append((e.sku, "qator", "bor edi", "o'chirildi"))

    _jurnal_koptrib(doc, yozuvlar)


def _jurnal_koptrib(doc, yozuvlar):
    """Jurnal qatorlarini BITTA INSERT'da yozadi.

    Jurnal faqat yoziladigan (in_create) jadval, hook'lari yo'q —
    to'g'ridan-to'g'ri bulk insert xavfsiz va tartib saqlanadi.
    """
    if not yozuvlar:
        return

    from frappe.utils import now

    # NOMLASH: autoname «format:KJL-{#####}» → frappe `{#####}` ni
    # getseries("", 5) bilan oladi, ya'ni hisoblagich tabSeries'dagi
    # BO'SH kalitda turadi (frappe'ning o'z xususiyati). Hisoblagichni
    # bir marta N ga oshirib, aynan shu oraliqni band qilamiz.
    n = len(yozuvlar)
    frappe.db.sql(
        """
        INSERT INTO `tabSeries` (`name`, `current`) VALUES ('', %(n)s)
        ON DUPLICATE KEY UPDATE `current` = `current` + %(n)s
        """,
        {"n": n},
    )
    boshi = frappe.db.sql("SELECT `current` FROM `tabSeries` WHERE `name` = ''")[0][0] - n
    vaqt, kim = now(), frappe.session.user

    frappe.db.bulk_insert(
        "Kartochka Ozgarish Jurnali",
        fields=[
            "name", "creation", "modified", "owner", "modified_by",
            "mijoz", "sku", "maydon", "eski_qiymat", "yangi_qiymat", "kim",
        ],
        values=[
            (
                "KJL-%05d" % (boshi + i),
                vaqt, vaqt, kim, kim,
                doc.name, sku, maydon,
                "" if eski is None else str(eski),
                "" if yangi is None else str(yangi),
                kim,
            )
            for i, (sku, maydon, eski, yangi) in enumerate(yozuvlar, start=1)
        ],
    )
