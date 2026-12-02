frappe.query_reports["Kontragent Otchet"] = {
    "filters": [
        {
            "fieldname": "from_date",
            "label": __("Сана дан"),
            "fieldtype": "Date",
            "default": frappe.datetime.add_months(frappe.datetime.get_today(), -1),
            "reqd": 1
        },
        {
            "fieldname": "to_date",
            "label": __("Сана гача"),
            "fieldtype": "Date",
            "default": frappe.datetime.get_today(),
            "reqd": 1
        },
        {
            // ko'p tanlovli: 2 va undan ko'p tur
            "fieldname": "party_type",
            "label": __("Контрагент тури"),
            "fieldtype": "MultiSelectList",
            "get_data": function() {
                return ["Customer", "Supplier", "Employee", "Other"].map(function(t) {
                    return { value: t, description: "" };
                });
            }
        },
        {
            // ko'p tanlovli; tur tanlanmasa ham ishlaydi (tanlangan bo'lsa — shu turlar ichidan qidiradi)
            "fieldname": "party",
            "label": __("Контрагент"),
            "fieldtype": "MultiSelectList",
            "get_data": function(txt) {
                return frappe.xcall(
                    "pokiza.pokiza_for_business.report.kontragent_otchet.kontragent_otchet.kontragent_qidir",
                    { txt: txt, turlar: frappe.query_report.get_filter_value("party_type") || [] }
                );
            }
        },
        {
            "fieldname": "currency",
            "label": __("Валюта"),
            "fieldtype": "Select",
            "options": "\nUZS\nUSD",
            "default": ""
        }
    ],

    "onload": function(report) {
        report.page.add_inner_button(__("Excel юклаш"), function() {
            frappe.dom.freeze(__("Excel тайёрланмоқда..."));
            frappe.call({
                method: "pokiza.pokiza_for_business.report.kontragent_otchet.kontragent_otchet.excel_yukla",
                args: { filters: frappe.query_report.get_values() },
                timeout: 300,
                callback: function(r) {
                    frappe.dom.unfreeze();
                    if (!r.message) { return; }
                    var bin = atob(r.message), arr = new Uint8Array(bin.length);
                    for (var i = 0; i < bin.length; i++) { arr[i] = bin.charCodeAt(i); }
                    var a = document.createElement("a");
                    a.href = URL.createObjectURL(new Blob([arr], {
                        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    }));
                    var f = frappe.query_report.get_values();
                    a.download = "Kontragent_Otchet_" + f.from_date + "_" + f.to_date + ".xlsx";
                    document.body.appendChild(a); a.click(); a.remove();
                },
                error: function() { frappe.dom.unfreeze(); }
            });
        });
    },

    // Davr boshi ("дан олдин") va yakuniy ("Сўнгги") qoldiq ustunlari och yashil — bir qarashda ajralib tursin
    "after_datatable_render": function(datatable) {
        var idx = datatable.getColumns()
            .filter(function(c) { return c.id && /^(opening_|final_)/.test(c.id); })
            .map(function(c) { return c.colIndex; });
        var $r = frappe.query_report.$report;
        $r.addClass("kontragent-otchet-report");
        var css = idx.map(function(i) {
            // fon + to'qroq chiziq: och kulrang chiziq yashil fonda ko'rinmay qolardi
            return ".kontragent-otchet-report .dt-cell--col-" + i + ":not(.dt-cell--filter) { background-color: #E8F5E9; border-top-color: #A5D6A7; border-right-color: #A5D6A7; }"
                + ".kontragent-otchet-report .dt-cell--header-" + i + " .dt-cell__content { background-color: #C8E6C9 !important; }";  // desk uslubi ustidan
        }).join("\n");
        var el = document.getElementById("kontragent-otchet-yashil");
        if (!el) {
            el = document.createElement("style");
            el.id = "kontragent-otchet-yashil";
            document.head.appendChild(el);
        }
        el.textContent = css;

        // Frappe barcha hisobotlar uchun BITTA sahifa elementidan foydalanadi: boshqa hisobotga o'tilganda yashil
        // uslub o'sha hisobotning ustunlariga "o'tib" qolmasin — tozalanadi (qaytilganda qayta qo'yiladi)
        if (!window.__kontragent_otchet_tozalash) {
            window.__kontragent_otchet_tozalash = true;
            frappe.router.on("change", function() {
                var route = frappe.get_route() || [];
                if (route[0] === "query-report" && route[1] === "Kontragent Otchet") return;
                var st = document.getElementById("kontragent-otchet-yashil");
                if (st) st.textContent = "";
                $(".kontragent-otchet-report").removeClass("kontragent-otchet-report");
            });
        }
    },

    "formatter": function(value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);

        // Akt Sverka link yaratish
        if (column.fieldname === "akt_sverka_link" && value && data.party && !data.is_total_row) {
            var from_date = frappe.query_report.get_filter_value('from_date');
            var to_date = frappe.query_report.get_filter_value('to_date');
            var url = `/app/query-report/Akt Sverka?party_type=${encodeURIComponent(data.party_type)}&party=${encodeURIComponent(data.party)}&from_date=${from_date}&to_date=${to_date}`;
            value = `<a href="${url}" style="color: #2490EF; text-decoration: none;">📊 ${value}</a>`;
        }

        // Currency fieldlarida $ ni olib tashlash
        if (column.fieldtype == "Currency" && value) {
            value = value.replace(/\$/g, '');
        }

        // Total qatorini highlight qilish
        if (data && data.is_total_row) {
            value = `<span style="font-weight: bold; background-color: #e3f2fd;">${value}</span>`;
        }

        return value;
    }
}
