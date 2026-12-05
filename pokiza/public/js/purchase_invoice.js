const PURCHASE_ITEM_GROUPS = ["Сырё", "Упаковка"];

frappe.ui.form.on("Purchase Invoice", {
    setup(frm) {
        setPurchaseItemQuery(frm);
    },

    onload(frm) {
        // Yangi hujjatda vaqt default 09:00 (qo'lda o'zgartirish mumkin)
        if (frm.is_new() && !frm.doc.amended_from) {
            frm.set_value("set_posting_time", 1);
            frm.set_value("posting_time", "09:00:00");
        }
    },

    refresh(frm) {
        setPurchaseItemQuery(frm);
    },
});

function setPurchaseItemQuery(frm) {
    frm.set_query("item_code", "items", () => {
        return {
            filters: {
                disabled: 0,
                is_purchase_item: 1,
                item_group: ["in", PURCHASE_ITEM_GROUPS],
            },
        };
    });
}

// ---------------------------------------------------------------------------------------------------------------
// Tovar qatori (qalamcha bilan ochilgan forma): shu tovarning oxirgi 5 ta xaridi — sana, postavshik, miqdor, narx.
// Maydon: custom_oxirgi_xaridlar (HTML, patch oxirgi_xarid_maydoni). Ma'lumot: pokiza.api.oxirgi_xarid.oxirgi_xaridlar
frappe.ui.form.on("Purchase Invoice Item", {
    form_render(frm, cdt, cdn) {
        pokizaOxirgiXaridlar(frm, cdt, cdn);
    },
    item_code(frm, cdt, cdn) {
        pokizaOxirgiXaridlar(frm, cdt, cdn);
    },
});

function pokizaOxirgiXaridlar(frm, cdt, cdn) {
    const row = locals[cdt] && locals[cdt][cdn];
    const grid_row = frm.fields_dict.items && frm.fields_dict.items.grid.grid_rows_by_docname[cdn];
    const field = grid_row && grid_row.grid_form && grid_row.grid_form.fields_dict.custom_oxirgi_xaridlar;
    if (!row || !field) return;  // qator formasi ochiq emas
    const $w = field.$wrapper;
    if (!row.item_code) {
        $w.html(`<div class="text-muted small">${__("Товар танланг")}</div>`);
        return;
    }
    $w.html(`<div class="text-muted small">${__("Юкланмоқда…")}</div>`);
    frappe.call({
        method: "pokiza.api.oxirgi_xarid.oxirgi_xaridlar",
        args: { item_code: row.item_code, joriy: frm.doc.__islocal ? "" : frm.doc.name },
        callback(r) {
            if (locals[cdt][cdn].item_code !== row.item_code) return;  // shu orada tovar o'zgargan
            const rows = r.message || [];
            if (!rows.length) {
                $w.html(`<div class="text-muted small">${__("Бу товар аввал харид қилинмаган")}</div>`);
                return;
            }
            const esc = frappe.utils.escape_html;
            // oxiridagi ortiqcha nollar ko'rsatilmaydi: 4 851 630,000 → 4 851 630; 642,600 → 642,6
            const son = (v) => {
                v = flt(v, 3);
                const kasr = (String(v).split(".")[1] || "").length;
                return format_number(v, null, kasr);
            };
            const som = son;
            const body = rows.map((x) => `
                <tr>
                    <td>${frappe.datetime.str_to_user(x.posting_date)}</td>
                    <td>${esc(x.supplier || "")}</td>
                    <td class="text-right">${son(x.qty)} ${esc(x.uom || "")}</td>
                    <td class="text-right">${x.currency !== frappe.defaults.get_default("currency") ? son(x.rate) + " " + esc(x.currency) : ""}</td>
                    <td class="text-right"><b>${som(x.base_rate)}</b></td>
                    <td class="text-right">${som(x.base_amount)}</td>
                    <td><a href="/app/purchase-invoice/${encodeURIComponent(x.name)}" target="_blank">${esc(x.name)}</a></td>
                </tr>`).join("");
            $w.html(`
                <div class="table-responsive">
                <table class="table table-bordered table-sm" style="margin:0; font-size:12px;">
                    <thead><tr>
                        <th>${__("Сана")}</th><th>${__("Етказиб берувчи")}</th>
                        <th class="text-right">${__("Миқдор")}</th><th class="text-right">${__("Нарх (валюта)")}</th>
                        <th class="text-right">${__("Нарх (сўм)")}</th><th class="text-right">${__("Сумма (сўм)")}</th>
                        <th>${__("Ҳужжат")}</th>
                    </tr></thead>
                    <tbody>${body}</tbody>
                </table></div>`);
        },
    });
}

// Hujjat vaqti: yangi nakladnoyda vaqt 09:00 (sana — kiritgan kun). Server ham har saqlash/submitda
// shu vaqtni qo'yadi (pokiza/events/vaqt.py) — bu faqat formada darhol ko'rinishi uchun
frappe.ui.form.on("Purchase Invoice", {
    onload(frm) {
        if (frm.is_new()) {
            frm.set_value("set_posting_time", 1);
            frm.set_value("posting_time", "09:00:00");
        }
    }
});
