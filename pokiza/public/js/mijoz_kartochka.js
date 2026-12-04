// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

// Customer ichidagi «Kartochka» tabi (2026-12-04: Mijoz Kartochkasi
// doctype'i Customer'ga ko'chirildi): SKU tanlanganda norma/narx/bonus
// avto-tushadi, marja jonli hisoblanadi. Yakuniy hisob baribir serverda
// (pokiza.events.customer.validate) qayta tekshiriladi — bu yerdagisi
// faqat foydalanuvchi ko'rishi uchun.

frappe.ui.form.on("Customer", {
	setup(frm) {
		frm.set_query("sku", "custom_karta_qatorlar", () => ({
			filters: { item_group: ["descendants of (inclusive)", "Сотув махсулотлари"], disabled: 0 },
		}));
		frm.set_query("norma", "custom_karta_qatorlar", () => ({
			// 2026-11: ГП itemlari «Фарш» guruhiga ko'chirildi
			filters: { item_group: ["in", ["Готовый продукт", "Фарш"]], disabled: 0 },
		}));
	},

	custom_bonus_foiz(frm) {
		// Umumiy bonus o'zgarsa — kartochkaning BARCHA qatorlariga qo'llanadi
		// (keyin istalgan qatorni alohida o'zgartirish mumkin)
		const b = flt(frm.doc.custom_bonus_foiz);
		const qatorlar = frm.doc.custom_karta_qatorlar || [];
		if (!qatorlar.length) return;
		qatorlar.forEach((q) => {
			q.bonus_foiz = b;
			const keyin = flt(q.sotuv_narxi) * (1 - b / 100);
			q.bonus_keyin_narx = keyin;
			q.marja_som = keyin - flt(q.tannarx);
			q.marja_foiz = keyin ? ((keyin - flt(q.tannarx)) / keyin) * 100 : 0;
		});
		frm.refresh_field("custom_karta_qatorlar");
		frm.dirty();
		frappe.show_alert({
			message: __("Bonus {0}% — {1} ta qatorga qo'llandi", [b, qatorlar.length]),
			indicator: "blue",
		});
	},

	refresh(frm) {
		if (!frm.is_new() && frm.perm && frm.perm[0] && frm.perm[0].write) {
			frm.add_custom_button(__("90 kunlik tarixdan to'ldirish"), () => {
				frappe.call({
					method: "pokiza.api.kartochka.qoralama_toldir",
					args: { mijoz: frm.doc.name },
					freeze: true,
					freeze_message: __("Sotuv tarixi o'qilmoqda..."),
					callback(r) {
						const n = r.message || {};
						frappe.show_alert({
							message: __("{0} ta qator qo'shildi", [n.qator_qoshildi || (n.yaratildi ? "yangi kartochka" : 0)]),
							indicator: "green",
						});
						frm.reload_doc();
					},
				});
			}, __("Kartochka"));
		}
	},
});

function hisobla_qator(frm, cdt, cdn) {
	const q = locals[cdt][cdn];
	const keyin = flt(q.sotuv_narxi) * (1 - flt(q.bonus_foiz) / 100);
	frappe.model.set_value(cdt, cdn, {
		bonus_keyin_narx: keyin,
		marja_som: keyin - flt(q.tannarx),
		marja_foiz: keyin ? ((keyin - flt(q.tannarx)) / keyin) * 100 : 0,
	});
}

function tannarx_yangila(frm, cdt, cdn) {
	const q = locals[cdt][cdn];
	if (!q.sku) return;
	frappe.call({
		method: "pokiza.api.kartochka.tannarx_hisobla",
		args: { sku: q.sku, norma: q.norma || null },
		callback(r) {
			if (!r.message) return;
			frappe.model.set_value(cdt, cdn, {
				tannarx: r.message.tannarx,
				tannarx_tafsilot: r.message.izoh,
			}).then(() => hisobla_qator(frm, cdt, cdn));
		},
	});
}

frappe.ui.form.on("Mijoz Kartochka Qatori", {
	sku(frm, cdt, cdn) {
		const q = locals[cdt][cdn];
		if (!q.sku) return;
		frappe.call({
			method: "pokiza.api.kartochka.sku_malumot",
			args: { sku: q.sku, mijoz: frm.doc.name || null },
			callback(r) {
				if (!r.message) return;
				const m = r.message;
				const yangilash = {};
				if (m.norma && !q.norma) yangilash.norma = m.norma;
				if (m.oxirgi_narx && !flt(q.sotuv_narxi)) yangilash.sotuv_narxi = m.oxirgi_narx;
				// Yangi qatorga default bonus — mijozning umumiy foizi
				const def_bonus = flt(frm.doc.custom_bonus_foiz) || m.bonus_foiz;
				if (def_bonus && !flt(q.bonus_foiz)) yangilash.bonus_foiz = def_bonus;
				if (!q.amal_sana) yangilash.amal_sana = frappe.datetime.get_today();
				frappe.model.set_value(cdt, cdn, yangilash).then(() =>
					tannarx_yangila(frm, cdt, cdn)
				);
			},
		});
	},
	norma: tannarx_yangila,
	sotuv_narxi: hisobla_qator,
	bonus_foiz: hisobla_qator,
});
