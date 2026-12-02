// Barcha filtrlar ko'p tanlovli (2 va undan ko'p qiymat). «Ҳолат»: Тасдиқланган / Қоралама.
(function () {
    function link(doctype) {
        return function (txt) { return frappe.db.get_link_options(doctype, txt); };
    }

    frappe.query_reports["Prixod Sheets"] = {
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
                "fieldname": "company",
                "label": __("Компания"),
                "fieldtype": "MultiSelectList",
                "get_data": link("Company"),
                "default": frappe.defaults.get_user_default("Company") ? [frappe.defaults.get_user_default("Company")] : []
            },
            {
                "fieldname": "supplier",
                "label": __("Етказиб берувчи"),
                "fieldtype": "MultiSelectList",
                "get_data": link("Supplier")
            },
            {
                "fieldname": "item_group",
                "label": __("Тип"),
                "fieldtype": "MultiSelectList",
                "get_data": link("Item Group")
            },
            {
                "fieldname": "holat",
                "label": __("Ҳолат"),
                "fieldtype": "MultiSelectList",
                "default": ["Тасдиқланган"],
                "get_data": function () {
                    return [
                        { value: "Тасдиқланган", description: "" },
                        { value: "Қоралама", description: "" }
                    ];
                }
            }
        ],

        "formatter": function (value, row, column, data, default_formatter) {
            value = default_formatter(value, row, column, data);
            if (data && data.is_total) {
                return `<b>${value}</b>`;
            }
            if (column.fieldname === "holat" && data && data.holat === "Қоралама") {
                return `<span style="color:#b45309; font-weight:600;">${value}</span>`;
            }
            if ((column.fieldname === "markup" || column.fieldname === "margin") && data) {
                const v = data[column.fieldname];
                if (v != null) {
                    const color = v < 0 ? "#b71c1c" : "#1b5e20";
                    value = `<span style="color:${color}; font-weight:600;">${value}</span>`;
                }
            }
            return value;
        }
    };
})();
