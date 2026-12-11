frappe.pages["website-enterprises"].on_page_show = function () {
	frappe.set_route("List", "Stakeholder", { stakeholder_role: "Enterprise" }).then(() => {
		// Keep this page's filter from leaking into later Stakeholder navigation.
		frappe.route_options = null;
	});
};
