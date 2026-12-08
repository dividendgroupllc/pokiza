# Sales Invoice jadvalida «Қолдиқ» ustuni (egasi 2026-12-08): har qatorda
# tovarning shu ombordagi joriy qoldig'i. Qiymatni server (events/
# sales_invoice._qoldiq_yangila), schyot_qatorlari va forma JS'i yozadi.
#
# Jadval 11 ustunlik (Frappe grid chegarasi): avval item 4 + soni 2 +
# zakaz 1 + narx 2 + summa 2 = 12 bo'lib, «Amount» sig'may qolgan edi.
# Endi item 3 + soni 1 + qoldiq 1 + zakaz 1 + narx 2 + summa 2 = 11.
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
    create_custom_fields({
        "Sales Invoice Item": [{
            "fieldname": "custom_qoldiq", "fieldtype": "Float", "label": "Қолдиқ",
            "insert_after": "qty", "read_only": 1, "no_copy": 1, "print_hide": 1,
            "in_list_view": 1, "columns": 1,
            "description": "Shu ombordagi joriy qoldiq (schyot saqlangan paytdagi)",
        }],
    }, update=True)
    for field, cols in (("item_code", 3), ("qty", 1)):
        make_property_setter("Sales Invoice Item", field, "columns", cols, "Int",
                             validate_fields_for_doctype=False)
