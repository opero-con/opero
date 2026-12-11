// The title column already names the person, so the list shows Task, Month ("Dec 2026") and Hours.
frappe.listview_settings["Monthly Time Allocation"] = {
	hide_name_column: true,
	add_fields: ["year"],
	formatters: {
		month: (value, df, doc) => (value && doc.year ? `${value} ${doc.year}` : value),
	},
};
