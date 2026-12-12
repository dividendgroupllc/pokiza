# Muddatli to'lov kelishuvi (2026-12-12, egasi talabi): «qaysidir
# sanagacha biror qoida, qaysidir sanadan boshqa qoidaga bo'ysunadi».
#
# Kartaga kelishuvlar zanjiri ko'rinadigan HTML bo'lim qo'shiladi va
# shartlar maydonlari READ-ONLY qilinadi: endi ular «bugun amalda bo'lgan
# kelishuv»ning nusxasi, qo'lda tahrirlanmaydi. Shunda bitta haqiqat
# manbai qoladi va o'tgan davrlar hech qachon o'zgarmaydi.
#
# MUHIM: mavjud mijozlarning hozirgi shartlari YO'QOLMASIN — har biriga
# birinchi kelishuv yozuvi quriladi. Amal boshlanishi: kartochka sanasi
# yoki (bo'lmasa) joriy yilning boshi — undan oldingi davrlar baribir
# kelishuvsiz hisoblanadi (eski tartib).
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt, getdate, nowdate

PL = 2

# Kelishuv zanjiri boshqaradigan maydonlar — endi qo'lda tahrirlanmaydi
BOSHQARILADI = (
    "custom_qoldiq_turi", "custom_qoladigan_foiz", "custom_limit_summa",
    "custom_davr_turi", "custom_davr_boshi_kuni", "custom_ish_kuniga_surish",
    "custom_kredit_blok", "custom_taqiq_sabab", "custom_tolov_foiz",
    # kunlar jadvali ham endi kelishuv ichida yuritiladi
    "custom_tolov_kunlari",
)

FIELDS = {
    "Customer": [
        {
            "fieldname": "custom_kelishuv_tarixi_sec", "fieldtype": "Section Break",
            "label": "To'lov kelishuvlari (muddat bo'yicha)",
            "insert_after": "custom_karta_nazorat_sec",
            "description": (
                "Shartlar o'zgarsa YANGI kelishuv ochiladi — o'tgan davrlar "
                "eski qoida bilan qoladi. Pastdagi maydonlar bugun amalda "
                "bo'lgan kelishuvdan avto to'ladi."
            ),
        },
        {
            "fieldname": "custom_kelishuv_tarixi_html", "fieldtype": "HTML",
            "label": "Kelishuvlar",
            "insert_after": "custom_kelishuv_tarixi_sec",
        },
    ],
}


def execute():
    create_custom_fields(FIELDS, update=True, ignore_validate=True)

    yaratildi = 0
    for c in frappe.db.sql(
        """SELECT name, IFNULL(custom_qoldiq_turi, '') qoldiq_turi,
                  IFNULL(custom_qoladigan_foiz, 0) qoladigan_foiz,
                  IFNULL(custom_limit_summa, 0) qoldiq_limiti,
                  IFNULL(custom_tolov_foiz, 0) tolov_foiz,
                  IFNULL(custom_tolov_kuni, 0) tolov_kuni,
                  custom_davr_turi, IFNULL(custom_davr_boshi_kuni, 0) davr_kuni,
                  IFNULL(custom_ish_kuniga_surish, 0) surish,
                  IFNULL(custom_kredit_blok, 0) taqiq,
                  custom_taqiq_sabab, IFNULL(custom_bonus_foiz, 0) bonus,
                  custom_kartochka_sana
           FROM `tabCustomer`
           WHERE IFNULL(custom_qoldiq_turi, '') != ''
              OR IFNULL(custom_tolov_foiz, 0) > 0""",
        as_dict=True,
    ):
        if frappe.db.exists("Mijoz Tolov Kelishuvi", {"mijoz": c.name}):
            continue

        turi = c.qoldiq_turi or ("Limit" if flt(c.qoldiq_limiti) > 0 else "Foiz")
        qoladigan = (flt(c.qoladigan_foiz) if flt(c.qoladigan_foiz)
                     else max(0.0, 100.0 - flt(c.tolov_foiz)))
        boshi = (getdate(c.custom_kartochka_sana) if c.custom_kartochka_sana
                 else getdate(nowdate()).replace(month=1, day=1))

        doc = frappe.new_doc("Mijoz Tolov Kelishuvi")
        doc.update({
            "mijoz": c.name, "amal_boshlanishi": boshi, "holat": "Amalda",
            "qoldiq_turi": turi, "qoladigan_foiz": qoladigan,
            "qoldiq_limiti": flt(c.qoldiq_limiti), "bonus_foiz": flt(c.bonus),
            "davr_turi": c.custom_davr_turi or "Kalendar oy",
            "davr_boshi_kuni": c.davr_kuni, "ish_kuniga_surish": c.surish,
            "sotuv_taqiq": c.taqiq, "taqiq_sabab": c.custom_taqiq_sabab,
            "izoh": "Kartadagi mavjud shartlardan avto ko'chirildi (2026-12-12)",
        })
        # kartadagi «To'lov kunlari» jadvali bo'lsa — u ham ko'chadi
        for r in frappe.get_all(
            "Mijoz Tolov Kuni",
            filters={"parent": c.name, "parenttype": "Customer"},
            fields=["kun", "oy_siljishi", "ulush"], order_by="idx",
        ):
            doc.append("tolov_kunlari", r)
        doc.flags.ignore_permissions = True
        doc.insert()
        yaratildi += 1

    # Endi shartlar faqat kelishuv orqali o'zgaradi
    for f in BOSHQARILADI:
        nom = "Customer-" + f
        if frappe.db.exists("Custom Field", nom):
            frappe.db.set_value("Custom Field", nom, "read_only", 1,
                                update_modified=False)

    frappe.clear_cache(doctype="Customer")
    print("To'lov kelishuvi yaratildi: %d" % yaratildi)
