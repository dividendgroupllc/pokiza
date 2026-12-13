# Shart matnini kelishuvga bog'lash (2026-12-13).
#
# MUAMMO (Jizzakh holati): kartochkada «To'lov sharti» matni «50/50 7-SANA»
# turgan, raqamli foiz maydonida esa 70. Kelishuv qayta kelishilganda odam
# matnni yangilagan, raqamni esa unutgan. Hisobot raqamdan yuradi —
# natijada «qolishi mumkin» 81,8 mln deb hisoblangan, aslida 136,3 mln.
# Butun bazada matnli 29 kartochkaning qolganlari mos edi, ya'ni matn
# tashlab qo'yilgan maydon emas: unga qarab ish qilinadi.
#
# YECHIM — ikkalasini BITTA hujjatga ko'chirish. Endi matn ham, raqam ham
# «Mijoz Tolov Kelishuvi» ichida yonma-yon turadi va saqlashda bir-biriga
# tekshiriladi. Kartadagi nusxalar faqat ko'rsatish uchun (read-only).
#
# Shu bilan foydalanuvchini chalg'itadigan holat ham yo'qoladi: oldin
# kartadagi raqamni tahrirlash mumkindek ko'rinardi, lekin hisobot
# kelishuvdan o'qiydi — tahrir hech narsaga ta'sir qilmasdi.
import frappe


def execute():
	# 1) mavjud kartochka matnini amaldagi kelishuvga ko'chirish
	kochdi = 0
	for nom, mijoz in frappe.db.sql(
		"""SELECT k.name, k.mijoz FROM `tabMijoz Tolov Kelishuvi` k
		   WHERE IFNULL(k.tolov_sharti, '') = ''"""
	):
		matn = frappe.db.get_value("Customer", mijoz, "custom_tolov_sharti")
		if not matn:
			continue
		frappe.db.set_value("Mijoz Tolov Kelishuvi", nom, "tolov_sharti", matn,
		                    update_modified=False)
		kochdi += 1

	# 2) kartadagi matn endi kelishuvning nusxasi — qo'lda tahrirlanmaydi
	if frappe.db.exists("Custom Field", "Customer-custom_tolov_sharti"):
		frappe.db.set_value(
			"Custom Field", "Customer-custom_tolov_sharti",
			{
				"read_only": 1,
				"label": "To'lov sharti (matn)",
				"description": (
					"Amaldagi kelishuvdan avto to'ladi. O'zgartirish uchun "
					"yuqoridagi «To'lov kelishuvlari» bo'limidan yangi "
					"kelishuv oching."
				),
			},
			update_modified=False)

	# 3) nazorat bo'limining izohi: raqamlar qayerdan kelishi aniq bo'lsin
	if frappe.db.exists("Custom Field", "Customer-custom_karta_nazorat_sec"):
		frappe.db.set_value(
			"Custom Field", "Customer-custom_karta_nazorat_sec", "description",
			("Bu bo'limdagi barcha qiymatlar BUGUN amalda bo'lgan to'lov "
			 "kelishuvidan avto to'ladi va qo'lda tahrirlanmaydi. "
			 "O'zgartirish uchun yuqoridagi «To'lov kelishuvlari» "
			 "bo'limidan yangi kelishuv oching — o'tgan davrlar eski "
			 "qoida bilan qoladi."),
			update_modified=False)

	frappe.clear_cache(doctype="Customer")
	print("Shart matni kelishuvga ko'chirildi: %d" % kochdi)
