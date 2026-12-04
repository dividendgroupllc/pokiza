# Mijoz Kartochkasi -> Customer ko'chirish, 2-qadam (2026-12-04):
# ma'lumotni ko'chirish. Maydonlar add_mijoz_karta_customer_fields'da
# yaratilgan (patches.txt tartibi shuni kafolatlaydi).
#
# MUHIM FAKT: kartochka autoname'i «field:mijoz» edi, ya'ni kartochka nomi
# = Customer nomi. Shuning uchun child qatorlarning `parent`i allaqachon
# to'g'ri qiymatda — faqat parenttype/parentfield almashadi, qator `name`i
# va `idx`i o'zgarmaydi (jurnal diff'i va tartib uzilmaydi).
#
# BONUS BIRLASHUVI (egasi bilan kelishilgan default): kartochka bonusi
# Customer.custom_bonus_foiz dan farq qilsa — kartochka qiymati g'olib
# (default shundoq ham Customer'dan kelgan, farq = keyin ataylab
# o'zgartirilgan).
#
# YETIM kartochka (Customer o'chirilgan) ko'chirilmaydi — log'ga yoziladi,
# qatorlari eski parenttype'da qoladi va doctype o'chirilganda u bilan ketadi.
import frappe
from frappe.utils import flt


def execute():
    if not frappe.db.exists("DocType", "Mijoz Kartochkasi"):
        return  # yangi o'rnatish — ko'chiradigan narsa yo'q

    kartalar = frappe.db.sql(
        """
        SELECT name, mijoz, holat, hudud, masul, tolov_sharti, bonus_foiz,
               limit_summa, kartochka_sana, izoh,
               tolov_foiz, tolov_kuni, oldingi_tovar_sharti
        FROM `tabMijoz Kartochkasi`
        """,
        as_dict=True,
    )

    kochdi, yetim = 0, []
    for k in kartalar:
        if not frappe.db.exists("Customer", k.mijoz):
            yetim.append(k.name)
            continue

        vals = {
            "custom_karta_holat": k.holat,
            "custom_hudud": k.hudud,
            "custom_masul": k.masul,
            "custom_tolov_sharti": k.tolov_sharti,
            "custom_limit_summa": k.limit_summa,
            "custom_kartochka_sana": k.kartochka_sana,
            "custom_karta_izoh": k.izoh,
            "custom_tolov_foiz": k.tolov_foiz,
            "custom_tolov_kuni": k.tolov_kuni,
            "custom_oldingi_tovar_sharti": k.oldingi_tovar_sharti,
        }
        if flt(k.bonus_foiz):
            vals["custom_bonus_foiz"] = k.bonus_foiz
        frappe.db.set_value("Customer", k.mijoz, vals, update_modified=False)

        for jadval, parentfield in (
            ("tabMijoz Kartochka Qatori", "custom_karta_qatorlar"),
            ("tabMijoz Oylik Maqsad", "custom_oylik_maqsadlar"),
        ):
            frappe.db.sql(
                """
                UPDATE `%s`
                SET parent = %%(mijoz)s, parenttype = 'Customer',
                    parentfield = %%(pf)s
                WHERE parent = %%(nom)s AND parenttype = 'Mijoz Kartochkasi'
                """ % jadval,
                {"mijoz": k.mijoz, "pf": parentfield, "nom": k.name},
            )
        kochdi += 1

    if yetim:
        frappe.log_error(
            "Yetim kartochkalar (Customer yo'q), ko'chirilmadi: %s" % ", ".join(yetim),
            "move_kartochka_to_customer",
        )

    frappe.clear_cache(doctype="Customer")
    print("move_kartochka_to_customer: %d ko'chdi, %d yetim %s"
          % (kochdi, len(yetim), yetim or ""))
