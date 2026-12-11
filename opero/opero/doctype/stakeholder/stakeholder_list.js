frappe.listview_settings["Stakeholder"] = {
	// Custom filters sit first, after ID; Roles is a Table MultiSelect, so it filters its rows.
	custom_filter_configs: [
		{
			fieldtype: "Link",
			fieldname: "stakeholder_type",
			options: "Stakeholder Type",
			label: __("Type"),
			condition: "=",
		},
		{
			fieldtype: "Link",
			fieldname: "stakeholder_role",
			doctype: "Stakeholder Role Detail",
			options: "Stakeholder Role",
			label: __("Role"),
			condition: "=",
		},
	],
};
