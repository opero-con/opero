const OPTIONAL_SITE_DOCTYPES = ["Publication", "Employee"];
const ALWAYS_ON_SITE_DOCTYPES = ["Home Page", "Privacy policy", "Site Settings"];
const HOME_PAGE_SECTION_DOCTYPES = ["Hero", "About", "Our Work", "Impact"];
const INDICATOR_SITE_DOCTYPES = OPTIONAL_SITE_DOCTYPES.concat(ALWAYS_ON_SITE_DOCTYPES);
// A stakeholder publishes per website listing row; its lifecycle Status keeps the form indicator.
const SITE_CONTENT_DOCTYPES = INDICATOR_SITE_DOCTYPES.concat(["Stakeholder"]);
const LISTING_DOCTYPE = "Stakeholder Website Listing";
const PUBLISH_STATUS_FIELD = {
	Employee: "website_status",
	[LISTING_DOCTYPE]: "website_status",
};
const LIVE_STATUSES = ["To update", "Published", "To unpublish"];
const QUEUED_STATUSES = ["To publish", "To update", "To unpublish"];
const STATUS_COLORS = {
	Draft: "gray",
	"To publish": "blue",
	"To update": "blue",
	Published: "green",
	"To unpublish": "orange",
};

if (!window._opero_publish_status_bound) {
	window._opero_publish_status_bound = true;
	SITE_CONTENT_DOCTYPES.forEach(bindPublishStatus);
	HOME_PAGE_SECTION_DOCTYPES.forEach(bindHomePageStatus);
	bindListingPublish();
}

function setupStatusPills() {
	frappe.provide("frappe.listview_settings");
	INDICATOR_SITE_DOCTYPES.forEach(bindStatusPill);
	if (typeof frappe.get_indicator === "function" && !frappe.get_indicator._opero_wrapped) {
		wrapGetIndicator();
	}
}

setupStatusPills();
$(document).on("app_ready", setupStatusPills);

function publishStatusField(doctype) {
	return PUBLISH_STATUS_FIELD[doctype] || "status";
}

// A stakeholder is queued while any of its website listings is.
function recordPublishStatus(frm) {
	if (frm.doctype !== "Stakeholder") {
		return frm.doc[publishStatusField(frm.doctype)];
	}
	const queued = (frm.doc.website_listings || []).find((row) =>
		QUEUED_STATUSES.includes(row.website_status)
	);
	return queued ? queued.website_status : "";
}

function wrapGetIndicator() {
	const original = frappe.get_indicator;
	const wrapped = function (doc, doctype, show_workflow_state) {
		if (doc && doc.__unsaved) {
			return original.call(this, doc, doctype, show_workflow_state);
		}
		const name = doctype || (doc && doc.doctype);
		if (doc && INDICATOR_SITE_DOCTYPES.includes(name)) {
			const mapped = getPublishStatusIndicator(doc, name);
			if (mapped) {
				return mapped;
			}
		}
		return original.call(this, doc, doctype, show_workflow_state);
	};
	wrapped._opero_wrapped = true;
	frappe.get_indicator = wrapped;
}

function bindPublishStatus(doctype) {
	const field = publishStatusField(doctype);
	const handlers = {
		refresh(frm) {
			if (!frm.is_dirty()) {
				frm._saved_publish_status = frm.doc[field];
				frm._saved_listing_statuses = Object.fromEntries(
					(frm.doc.website_listings || []).map((row) => [
						row.section,
						row.website_status,
					])
				);
			}
			if (INDICATOR_SITE_DOCTYPES.includes(doctype)) {
				setPublishStatusPill(frm);
			}
			setDeployRibbon(frm);
			addDeployButton(frm);
		},
	};
	if (OPTIONAL_SITE_DOCTYPES.includes(doctype)) {
		handlers.show_on_website = function (frm) {
			if (frm._syncing_publish_status) {
				return;
			}
			frm._syncing_publish_status = true;
			const saved = frm._saved_publish_status || frm.doc[field];
			frm.doc[field] = statusFromCheckbox(frm.doc.show_on_website, saved);
			frm.refresh_field(field);
			frm._syncing_publish_status = false;
			if (INDICATOR_SITE_DOCTYPES.includes(doctype)) {
				setPublishStatusPill(frm);
			}
			setDeployRibbon(frm);
		};
	}
	frappe.ui.form.on(doctype, handlers);
}

function bindListingPublish() {
	frappe.ui.form.on(LISTING_DOCTYPE, {
		show_on_website(frm, cdt, cdn) {
			const row = locals[cdt][cdn];
			const saved = (frm._saved_listing_statuses || {})[row.section] || row.website_status;
			row.website_status = statusFromCheckbox(row.show_on_website, saved);
			frm.refresh_field("website_listings");
			setDeployRibbon(frm);
		},
	});
}

function bindHomePageStatus(doctype) {
	frappe.ui.form.on(doctype, {
		async refresh(frm) {
			const status = await frappe.db.get_single_value("Home Page", "status");
			setDeployRibbon(frm, status);
		},
	});
}

function statusFromCheckbox(publish, status) {
	const is_live = LIVE_STATUSES.includes(status);
	if (cint(publish)) {
		return is_live ? "To update" : "To publish";
	}
	return is_live ? "To unpublish" : "Draft";
}

function setPublishStatusPill(frm) {
	if (!frm.page) {
		return;
	}
	const indicator = getPublishStatusIndicator(frm.doc, frm.doctype);
	if (indicator) {
		frm.page.set_indicator(indicator[0], indicator[1]);
	}
}

function setDeployRibbon(frm, status = recordPublishStatus(frm)) {
	if (!frm.layout) {
		return;
	}
	frm.layout.show_message();
	if (!QUEUED_STATUSES.includes(status)) {
		return;
	}
	const text =
		status === "To unpublish"
			? __("Will be removed from the website when deployed.")
			: __("Deploy to publish this on the website.");
	frm.layout.show_message(`<span>${text}</span>`, STATUS_COLORS[status], true);
}

function canDeployDocument(frm) {
	return (
		frappe.model.can_write("Site Settings") ||
		(frm.doctype === "Publication" && frappe.model.can_write("Publication"))
	);
}

function addDeployButton(frm) {
	const status = recordPublishStatus(frm);
	if (frm.is_new() || !QUEUED_STATUSES.includes(status) || !canDeployDocument(frm)) {
		return;
	}
	frm.add_custom_button(__("Deploy"), () => reviewDocumentDeploy(frm));
}

function reviewDocumentDeploy(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save this record before deploying it."));
		return;
	}
	const args = { doctype: frm.doctype, name: frm.doc.name };
	frappe.call({
		method: "opero.opero_site.publish.preview_document_deploy",
		args,
		freeze: true,
		freeze_message: __("Checking the public site repository..."),
		callback(r) {
			const files = (r.message || {}).files || [];
			frappe.confirm(deployReviewMessage(files), () => deployDocument(frm, args));
		},
	});
}

function deployReviewMessage(files) {
	if (!files.length) {
		return __("The website already matches this record. Deploying marks it up to date.");
	}
	const rows = files
		.map((row) => {
			const action = row.action === "delete" ? __("Remove") : __("Update");
			return `<li>${action}: ${frappe.utils.escape_html(row.path)}</li>`;
		})
		.join("");
	return `${__(
		"Deploy only these changes to the website? Other pending changes stay queued."
	)}<ul>${rows}</ul>`;
}

function deployDocument(frm, args) {
	frappe.call({
		method: "opero.opero_site.publish.deploy_document",
		args,
		freeze: true,
		freeze_message: __("Deploying to the public site..."),
		callback(r) {
			const payload = r.message || {};
			frappe.show_alert({
				message: payload.commit_url
					? __("Sent to website. You will be notified if the build fails.")
					: payload.message,
				indicator: "green",
			});
			frm.reload_doc();
		},
	});
}

function bindStatusPill(doctype) {
	frappe.provide("frappe.listview_settings");
	const settings = frappe.listview_settings[doctype] || {};
	settings.get_indicator = (doc) => getPublishStatusIndicator(doc, doctype);
	frappe.listview_settings[doctype] = settings;
}

function getPublishStatusIndicator(doc, doctype) {
	const field = publishStatusField(doctype || doc.doctype);
	const status = doc[field];
	if (STATUS_COLORS[status]) {
		return [__(status), STATUS_COLORS[status], `${field},=,${status}`];
	}
}
