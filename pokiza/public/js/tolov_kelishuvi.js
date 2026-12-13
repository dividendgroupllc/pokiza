// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

// Mijoz kartasidagi «To'lov kelishuvlari» — muddatli kelishuvlar zanjiri.
// Kartadagi maydonlar (qoldiq turi, foiz, limit, davr) BUGUN amalda
// bo'lgan kelishuvdan avto to'ladi; o'zgartirish esa shu yerdan — yangi
// amal sanasi bilan yangi kelishuv ochiladi va o'tgan davrlar eski
// qoidada qoladi.

frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.trigger("tolov_kelishuvlari_korsat");
		frm.trigger("kelishuv_manbasini_korsat");
	},

	// Nazorat maydonlari read-only va kelishuvdan to'ladi. Foydalanuvchi
	// ularni tahrirlamoqchi bo'lib vaqt yo'qotmasin — qayerda
	// o'zgartirilishi to'g'ridan-to'g'ri aytiladi va havola beriladi.
	kelishuv_manbasini_korsat(frm) {
		frappe.db
			.get_list("Mijoz Tolov Kelishuvi", {
				filters: { mijoz: frm.doc.name, holat: ["!=", "Bekor"] },
				fields: ["name", "amal_boshlanishi"],
				order_by: "amal_boshlanishi desc",
				limit: 1,
			})
			.then((r) => {
				if (!r.length) return;
				const havola = `<a href="/app/mijoz-tolov-kelishuvi/${encodeURIComponent(r[0].name)}">${__("amaldagi kelishuv")}</a>`;
				["custom_qoldiq_turi", "custom_qoladigan_foiz", "custom_limit_summa",
				 "custom_tolov_foiz", "custom_tolov_kuni", "custom_tolov_sharti",
				 "custom_davr_turi", "custom_kredit_blok",
				].forEach((f) => {
					const maydon = frm.get_field(f);
					if (maydon) {
						maydon.set_new_description(
							__("Avto: {0} dan", [havola]));
					}
				});
			});
	},

	tolov_kelishuvlari_korsat(frm) {
		const maydon = frm.get_field("custom_kelishuv_tarixi_html");
		if (!maydon) return;

		frappe.db
			.get_list("Mijoz Tolov Kelishuvi", {
				filters: { mijoz: frm.doc.name },
				fields: ["name", "amal_boshlanishi", "amal_tugashi", "holat",
				         "qoldiq_turi", "qoladigan_foiz", "qoldiq_limiti",
				         "davr_turi", "davr_boshi_kuni", "sotuv_taqiq"],
				order_by: "amal_boshlanishi desc",
				limit: 50,
			})
			.then((rows) => maydon.$wrapper.html(_jadval(frm, rows)));
	},
});

function _shart(r) {
	if (r.qoldiq_turi === "Limit") {
		return __("Limit: {0} so'm", [format_number(r.qoldiq_limiti, null, 0)]);
	}
	const qoladi = flt(r.qoladigan_foiz);
	return `${100 - qoladi}/${qoladi}`;
}

function _davr(r) {
	return r.davr_turi === "Siljuvchi davr"
		? __("{0}-sanadan", [r.davr_boshi_kuni])
		: __("Kalendar oy");
}

function _jadval(frm, rows) {
	const tugma = `
		<button class="btn btn-xs btn-default" onclick="
			frappe.new_doc('Mijoz Tolov Kelishuvi', {mijoz: '${frappe.utils.escape_html(frm.doc.name)}'})
		">+ ${__("Yangi kelishuv")}</button>`;

	if (!rows.length) {
		return `<div class="text-muted" style="padding:8px 0">
			${__("Kelishuv yozuvi yo'q — pastdagi maydonlar bevosita ishlatiladi.")}
			<br><br>${tugma}</div>`;
	}

	const satrlar = rows
		.map((r) => {
			const joriy = !r.amal_tugashi && r.holat !== "Bekor";
			const rang = r.holat === "Bekor" ? "red" : joriy ? "green" : "gray";
			const belgi = r.sotuv_taqiq
				? ` <span class="indicator-pill red">${__("sotuv taqiqlangan")}</span>`
				: "";
			return `<tr${joriy ? ' style="font-weight:600"' : ""}>
				<td><a href="/app/mijoz-tolov-kelishuvi/${encodeURIComponent(r.name)}">
					${frappe.datetime.str_to_user(r.amal_boshlanishi)}</a></td>
				<td>${r.amal_tugashi ? frappe.datetime.str_to_user(r.amal_tugashi) : __("hozirgacha")}</td>
				<td>${_shart(r)}</td>
				<td>${_davr(r)}</td>
				<td><span class="indicator-pill ${rang}">${__(r.holat)}</span>${belgi}</td>
			</tr>`;
		})
		.join("");

	return `
		<div style="margin-bottom:8px">${tugma}</div>
		<table class="table table-bordered table-sm" style="margin:0">
			<thead><tr>
				<th>${__("Boshlanishi")}</th><th>${__("Tugashi")}</th>
				<th>${__("Shart")}</th><th>${__("Davr")}</th><th>${__("Holat")}</th>
			</tr></thead>
			<tbody>${satrlar}</tbody>
		</table>
		<div class="text-muted small" style="margin-top:6px">
			${__("Shartlar SHU YERDAN boshqariladi — pastdagi maydonlar amaldagi kelishuvning nusxasi va tahrirlanmaydi.")}
			<br>${__("Har davr O'SHA DAVR yopilgan kunda amalda bo'lgan kelishuv bilan hisoblanadi — o'tgan oylar o'zgarmaydi.")}
		</div>`;
}
