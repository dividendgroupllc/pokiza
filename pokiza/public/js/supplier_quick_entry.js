// Supplier tezkor kiritish oynasi (List → Add Supplier): faqat Nomi, Supplier Group va Valyuta.
// ERPNext bu oynani o'zining ContactAddressQuickEntryForm'i bilan ochadi (Primary Contact / Address bo'limlari bilan)
// va majburiy Supplier Type'ni ham chiqaradi. Bu yerda oddiy QuickEntryForm asosida o'z variantimiz:
//  - Supplier Type ko'rsatilmaydi (standart "Company" qiymati baribir yoziladi);
//  - "Edit Full Form" orqali to'liq forma avvalgidek hamma maydon bilan ochiladi.
frappe.provide("frappe.ui.form");

frappe.ui.form.SupplierQuickEntryForm = class PokizaSupplierQuickEntry extends frappe.ui.form.QuickEntryForm {
	set_meta_and_mandatory_fields() {
		this.meta = frappe.get_meta(this.doctype);
		const kerak = ["supplier_name", "supplier_group", "default_currency"];
		this.mandatory = kerak
			.map((f) => this.meta.fields.find((df) => df.fieldname === f))
			.filter(Boolean)
			.map((df) => Object.assign({}, df, { hidden: 0, read_only: 0 }));
	}
};
