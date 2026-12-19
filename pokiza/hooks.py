app_name = "pokiza"
app_title = "Pokiza for business"
app_publisher = "Sardorbek Qamchibekov"
app_description = "Pokiza app custom app create 07.0.2026"
app_email = "sardorbekqamchibekov76@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "pokiza",
# 		"logo": "/assets/pokiza/logo.png",
# 		"title": "Pokiza for business",
# 		"route": "/pokiza",
# 		"has_permission": "pokiza.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = [
	"purchase_invoice_list.bundle.css",
	"sales_invoice_list.bundle.css",
]
# Supplier tezkor kiritish oynasi: faqat Nomi, Supplier Group, Valyuta (ERPNext varianti o'rniga)
app_include_js = ["/assets/pokiza/js/supplier_quick_entry.js"]

# include js, css files in header of web template
# web_include_css = "/assets/pokiza/css/pokiza.css"
# web_include_js = "/assets/pokiza/js/pokiza.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "pokiza/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"BOM": "public/js/bom.js",
	"User": "public/js/user_nazorat.js",
	# mijoz_kartochka.js — Customer ichidagi «Kartochka» tabi (2026-12-04:
	# Mijoz Kartochkasi doctype'i Customer'ga ko'chirildi)
	"Customer": ["public/js/mijoz_hisobot.js", "public/js/kontragent_balans.js",
		"public/js/mijoz_kartochka.js", "public/js/tolov_kelishuvi.js"],
	"Supplier": "public/js/kontragent_balans.js",
	"Payment Entry": "public/js/payment_entry.js",
	"Purchase Invoice": "public/js/purchase_invoice.js",
	"Sales Invoice": "public/js/sales_invoice.js",
	"Sales Order": "public/js/sales_order.js",
	"Material Request": "public/js/material_request.js",
}
doctype_list_js = {
	"Sales Order": "public/js/sales_order_list.js",
	"BOM": "public/js/bom_list.js",
	"Customer": "public/js/customer_list.js",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "pokiza/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# pdf_zoom — print format'larda ishlatiladi (wkhtmltopdf siqib qo'yadigan
# qurilishida sahifani A4 ga to'ldirish uchun zoom koeffitsienti)
jinja = {
	"methods": ["pokiza.utils.pdf_zoom"],
}

# Installation
# ------------

# before_install = "pokiza.install.before_install"
after_install = "pokiza.setup.after_install"
after_migrate = ["pokiza.setup.after_migrate"]

# Uninstallation
# ------------

# before_uninstall = "pokiza.uninstall.before_uninstall"
# after_uninstall = "pokiza.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "pokiza.utils.before_app_install"
# after_app_install = "pokiza.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "pokiza.utils.before_app_uninstall"
# after_app_uninstall = "pokiza.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "pokiza.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	"Vazifa": "pokiza.pokiza_for_business.doctype.vazifa.vazifa.get_permission_query_conditions",
}
has_permission = {
	"Vazifa": "pokiza.pokiza_for_business.doctype.vazifa.vazifa.has_permission",
}

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# revaluation jurnali tiyinigacha aniq (nol qatorlarsiz) -- pokiza/overrides/exchange_rate_revaluation.py
override_doctype_class = {
	"Exchange Rate Revaluation": "pokiza.overrides.exchange_rate_revaluation.PokizaExchangeRateRevaluation",
}

boot_session = "pokiza.guruhlar.boot"

doc_events = {
	"User": {
		# AI roli -> Telegram a'zosidagi nusxa (TG Azo rol/bolim)
		"on_update": "pokiza.events.user.on_update",
	},
	"BOM": {
		# qoralamada ichki bom_no doim default versiyaga to'g'rilanadi
		"before_validate": "pokiza.events.bom.before_validate",
		"validate": "pokiza.events.bom.validate",
		# yangi default versiya -> tashqi BOM'lardagi eski havolalar
		# BOM Update Tool (Replace BOM) bilan avto almashadi
		"on_submit": "pokiza.events.bom.on_submit",
		"on_update_after_submit": "pokiza.events.bom.on_update_after_submit",
	},
	# Customer ichidagi «Kartochka» bo'limi (pokiza/events/customer.py):
	# validate — kartochka zanjiri (guruh/takror tekshiruv, tartib, tannarx,
	# jurnal), FAQAT kartochka maydonlari o'zgarganda; on_update — kartochka
	# narxi -> mijoz kesimidagi Item Price sinxroni (pokiza/api/narx.py),
	# shundan keyin kartochka narxini ERPNext'ning o'zi ustun qo'yadi va
	# apply_price_list uni prays-list narxiga almashtirib yubormaydi
	"Customer": {
		"validate": "pokiza.events.customer.validate",
		"on_update": "pokiza.events.customer.on_update",
	},
	"Kassa": {
		"on_submit": [
			"pokiza.events.kassa.on_submit",
			"pokiza.nazorat.events.kassa_on_submit",
		],
		"on_cancel": "pokiza.nazorat.events.kassa_on_cancel",
	},
	"Journal Entry": {
		"on_submit": "pokiza.nazorat.events.je_on_submit",
		"on_cancel": "pokiza.nazorat.events.je_on_cancel",
	},
	"Sales Order": {
		"validate": [
			"pokiza.api.navbat.so_validate",
			# to'lov kelishuvi chegarasi: ogohlantirish yoki (ptichka bo'lsa) taqiq
			"pokiza.events.tolov_nazorat.sales_order",
		],
		"before_submit": "pokiza.api.navbat.so_before_submit",
		"on_submit": [
			"pokiza.events.sales_order.on_submit",
			"pokiza.api.navbat.so_on_submit_notify",
		],
		"before_cancel": "pokiza.api.navbat.so_before_cancel",
		"on_cancel": "pokiza.api.navbat.so_on_cancel",
		"on_trash": "pokiza.api.navbat.so_on_trash",
	},
	# Hujjat vaqti avtomatik (pokiza/events/vaqt.py): sana hujjatdagidek, vaqt — PI 09:00,
	# farsh 11:00, GP 14:00, SI 17:00 (kun ichida kirim -> ishlab chiqarish -> sotuv tartibi)
	"Purchase Invoice": {
		"before_validate": "pokiza.events.vaqt.purchase_invoice",
	},
	"Stock Entry": {
		"before_validate": "pokiza.events.vaqt.stock_entry",
	},
	"Sales Invoice": {
		"before_validate": [
			"pokiza.events.sales_invoice.before_validate",
			"pokiza.events.vaqt.sales_invoice",
		],
		"validate": "pokiza.events.tolov_nazorat.sales_invoice",
		"before_submit": "pokiza.events.sales_invoice.before_submit",
		"on_submit": [
			"pokiza.api.navbat.si_on_submit",
			"pokiza.events.sales_invoice.on_submit",
		],
		"before_cancel": "pokiza.events.sales_invoice.before_cancel",
		# Mijozlar ro'yxatidagi «Shu oy savdosi» ustuni. QORALAMA ham sanalgani uchun
		# on_submit yetarli emas — on_update har saqlashda (qoralama ham) ishlaydi.
		"on_update": "pokiza.events.oylik_savdo.sales_invoice",
		"on_cancel": "pokiza.events.oylik_savdo.sales_invoice",
		# o'chirishdan KEYIN: on_trash da schyot hali bazada, yana sanalib ketardi
		"after_delete": "pokiza.events.oylik_savdo.sales_invoice",
	},
	# Zapas (omborga) ishlab chiqarish — MIJOZSIZ standart hujjat
	# (Material Request, turi Manufacture); faqat shu turga ishlaydi
	"Material Request": {
		"before_submit": "pokiza.api.navbat.zapas_before_submit",
		"on_submit": "pokiza.api.navbat.zapas_on_submit",
		"before_cancel": "pokiza.api.navbat.zapas_before_cancel",
		"on_cancel": "pokiza.api.navbat.zapas_on_cancel",
	},
}

# Scheduled Tasks
# ---------------

# Nazorat tizimi: rahbar hisobotlari (vaqt — System Settings time_zone, Asia/Tashkent)
scheduler_events = {
	"cron": {
		# to'lov taqvimi: oylik reja 08:00 dagi hisobotdan OLDIN tayyor bo'lsin
		"0 7 1 * *": ["pokiza.nazorat.taqvim.oylik_reja"],
		"30 9 * * *": ["pokiza.nazorat.taqvim.kunlik_eskalatsiya"],
		"0 8 * * *": ["pokiza.nazorat.jadval.kunlik"],
		"0 8 * * 1": ["pokiza.nazorat.jadval.haftalik"],
		"0 8 1 * *": ["pokiza.nazorat.jadval.oylik"],
		"0 9 11 * *": ["pokiza.nazorat.jadval.tolov_intizomi"],
		"0 9 * * *": ["pokiza.nazorat.vazifa.kunlik_tekshir", "pokiza.nazorat.signallar.ish_signallari",
		              "pokiza.nazorat.jadval.jim_mijozlar_signal"],
		"5 9 * * 1": ["pokiza.nazorat.vazifa.haftalik_natija"],
		# omborchi: nima tugayapti / nimani zakaz qilish kerak (ERP bildirishnomasi)
		"15 8 * * *": ["pokiza.ombor.bildirishnoma.kunlik_ogohlantirish"],
		# mijozlar ro'yxatidagi «Shu oy savdosi» — oy almashganda nolga tushsin
		"5 0 * * *": ["pokiza.events.oylik_savdo.hammasi"],
	},
}

# scheduler_events = {
# 	"all": [
# 		"pokiza.tasks.all"
# 	],
# 	"daily": [
# 		"pokiza.tasks.daily"
# 	],
# 	"hourly": [
# 		"pokiza.tasks.hourly"
# 	],
# 	"weekly": [
# 		"pokiza.tasks.weekly"
# 	],
# 	"monthly": [
# 		"pokiza.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "pokiza.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "pokiza.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "pokiza.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["pokiza.utils.before_request"]
# after_request = ["pokiza.utils.after_request"]

# Job Events
# ----------
# before_job = ["pokiza.utils.before_job"]
# after_job = ["pokiza.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"pokiza.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
