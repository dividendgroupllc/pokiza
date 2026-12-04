# Mijoz Kartochkasi -> Customer ko'chirish, 3-qadam (2026-12-04, YAKUNIY):
# eski doctype'ni o'chirish. Bunga qadar:
#   1) add_mijoz_karta_customer_fields — Customer'da maydonlar,
#   2) move_kartochka_to_customer — ma'lumot ko'chirildi,
#   3) barcha kod Customer'dan o'qiydigan qilib yozildi.
#
# Yetim qatorlar (Customer o'chirilgan «YaTT Mingishev Umid Qo'qon»
# kartochkasining 7 qatori) ham o'chadi — mijozi yo'q ma'lumotning
# iste'molchisi yo'q; o'chirishdan oldingi to'liq nusxa lokal dump'da
# saqlab qo'yilgan (kochirish/ochirishdan_oldin_dump.json).
#
# Workspace shortcutlari (Investor, Kassa-admin) Customer ro'yxatiga
# qayta yo'naltiriladi — aks holda ikki workspace singan havola bilan
# qolardi. Bola doctype'lar (Mijoz Kartochka Qatori, Mijoz Oylik Maqsad)
# va Kartochka Ozgarish Jurnali O'CHMAYDI — ular endi Customer'niki.
import frappe


def execute():
    # avval workspace havolalari — delete_doc link tekshiruviga ilinmasin
    frappe.db.sql("""
        UPDATE `tabWorkspace Shortcut`
        SET link_to = 'Customer', label = 'Mijozlar (Kartochka)'
        WHERE link_to = 'Mijoz Kartochkasi'
    """)
    frappe.db.sql("""
        UPDATE `tabWorkspace Link` SET link_to = 'Customer'
        WHERE link_to = 'Mijoz Kartochkasi'
    """)

    if frappe.db.exists("DocType", "Mijoz Kartochkasi"):
        # yetim child qatorlar (parent'i o'chirilayotgan doctype'da qolganlar)
        frappe.db.sql(
            "DELETE FROM `tabMijoz Kartochka Qatori` WHERE parenttype = 'Mijoz Kartochkasi'")
        frappe.db.sql(
            "DELETE FROM `tabMijoz Oylik Maqsad` WHERE parenttype = 'Mijoz Kartochkasi'")
        frappe.delete_doc("DocType", "Mijoz Kartochkasi",
                          force=True, ignore_permissions=True, ignore_missing=True)

    # delete_doc jadvalni har doim ham tashlamaydi — aniq tashlab yuboramiz
    frappe.db.sql_ddl("DROP TABLE IF EXISTS `tabMijoz Kartochkasi`")
    frappe.clear_cache()
