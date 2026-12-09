// Opero: query-report client behaviour for Resource Planner reports
// Migrated from Frappe Cloud Client Scripts (enabled Report Form scripts).
// Loaded via app_include_js so handlers exist before query reports open.

frappe.provide("frappe.query_reports");

// --- Description on Resource Planner with Project Filter ---
frappe.query_reports["Resource Planner with Project Filter-Beta"] = {
	onload(report) {
		setTimeout(() => {
			$(".custom-info-box").remove();
			const infoBox =
				$(`<div class="custom-info-box alert alert-info" style="margin-top: 10px;">
				<strong>Note:</strong> This report shows personnel allocation per month relative to standard working hours.<br>
				<span style="color:red;">Red</span> = 0%, <span style="color:blue;">Blue</span> = current month. Click on values to drill down.
			</div>`);
			$(".layout-main-section").prepend(infoBox);
		}, 500);
	},
};
