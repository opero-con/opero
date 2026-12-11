frappe.ui.form.on("Stakeholder", {
	setup(frm) {
		frm.set_query("wash_category", () => ({
			filters: {
				is_group: 0,
			},
		}));

		frm.set_query("stakeholder_primary_contact", (doc) => ({
			query: "opero.opero.doctype.stakeholder.stakeholder.get_stakeholder_primary",
			filters: {
				stakeholder: doc.name,
				type: "Contact",
			},
		}));

		frm.set_query("stakeholder_primary_address", (doc) => ({
			query: "opero.opero.doctype.stakeholder.stakeholder.get_stakeholder_primary",
			filters: {
				stakeholder: doc.name,
				type: "Address",
			},
		}));
	},

	refresh(frm) {
		// Saving adds and removes listings from the stakeholder's types.
		frm.set_df_property("website_listings", "cannot_add_rows", true);
		frm.set_df_property("website_listings", "cannot_delete_rows", true);
		if (frm.doc.__islocal) {
			hide_field(["address_html", "contact_html"]);
			frappe.contacts.clear_address_and_contact(frm);
		} else {
			unhide_field(["address_html", "contact_html"]);
			frappe.contacts.render_address_and_contact(frm);
		}
	},

	stakeholder_primary_address(frm) {
		if (!frm.doc.stakeholder_primary_address) {
			frm.set_value("primary_address", "");
			return;
		}

		frappe.call({
			method: "frappe.contacts.doctype.address.address.get_address_display",
			args: {
				address_dict: frm.doc.stakeholder_primary_address,
			},
			callback(r) {
				frm.set_value("primary_address", r.message);
			},
		});
	},

	stakeholder_primary_contact(frm) {
		if (!frm.doc.stakeholder_primary_contact) {
			frm.set_value("mobile_no", "");
			frm.set_value("email_id", "");
			return;
		}

		frappe.call({
			method: "frappe.contacts.doctype.contact.contact.get_contact_details",
			args: {
				contact: frm.doc.stakeholder_primary_contact,
			},
			callback(r) {
				if (!r.message) return;
				frm.set_value(
					"mobile_no",
					r.message.contact_mobile || r.message.contact_phone || ""
				);
				frm.set_value("email_id", r.message.contact_email || "");
			},
		});
	},
});
