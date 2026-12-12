// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

frappe.ui.form.on("Mijoz Tolov Kelishuvi", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Mijoz kartasi"), () =>
			frappe.set_route("Form", "Customer", frm.doc.mijoz)
		);
		frm.add_custom_button(__("Taqvimda ko'rish"), () =>
			frappe.set_route("query-report", "Tolov Taqvimi", {
				mijoz: frm.doc.mijoz, korinish: "Oylik nazorat", faqat_qarzdor: 0,
			})
		);
		if (frm.doc.amal_tugashi) {
			frm.dashboard.set_headline(
				__("Amal qilgan davri: {0} — {1}", [
					frappe.datetime.str_to_user(frm.doc.amal_boshlanishi),
					frappe.datetime.str_to_user(frm.doc.amal_tugashi),
				])
			);
		} else {
			frm.dashboard.set_headline(
				__("{0} dan buyon amalda (joriy kelishuv)", [
					frappe.datetime.str_to_user(frm.doc.amal_boshlanishi),
				])
			);
		}
	},

	mijoz(frm) {
		// Yangi kelishuv — oldingisining shartlari bilan to'ldiriladi,
		// odatda bitta-ikkita band o'zgaradi (70/30 -> 60/40 kabi)
		if (!frm.doc.mijoz || !frm.is_new()) return;
		if (frm.doc.qoladigan_foiz || frm.doc.qoldiq_limiti) return;
		frappe.db
			.get_list("Mijoz Tolov Kelishuvi", {
				filters: { mijoz: frm.doc.mijoz, holat: ["!=", "Bekor"] },
				fields: ["name"],
				order_by: "amal_boshlanishi desc",
				limit: 1,
			})
			.then((r) => {
				if (!r.length) return;
				frappe.db.get_doc("Mijoz Tolov Kelishuvi", r[0].name).then((d) => {
					["qoldiq_turi", "qoladigan_foiz", "qoldiq_limiti", "bonus_foiz",
					 "davr_turi", "davr_boshi_kuni", "ish_kuniga_surish"
					].forEach((f) => frm.set_value(f, d[f]));
					(d.tolov_kunlari || []).forEach((k) => {
						const row = frm.add_child("tolov_kunlari");
						Object.assign(row, { kun: k.kun, oy_siljishi: k.oy_siljishi, ulush: k.ulush });
					});
					frm.refresh_field("tolov_kunlari");
					frappe.show_alert({
						message: __("Oldingi kelishuv shartlari ko'chirildi — o'zgartirgan bandingizni to'g'rilang"),
						indicator: "blue",
					});
				});
			});
	},
});
