// Budget error messages keep links but not buttons, so Free is a link whose fragment names the allocation
// and, when a month was refused, the hours it could take. Freeing then fills in the hours that now fit.
frappe.provide("opero.free_unused_hours");

opero.free_unused_hours.parse = function (href) {
	const params = new URLSearchParams(href.replace(/^#/, ""));
	const limit = params.get("limit");
	return {
		name: params.get("opero-free-unused-hours"),
		limit: limit === null ? null : flt(limit),
	};
};

// The grid's month dialog registers itself while open; otherwise an open allocation form is filled.
opero.free_unused_hours.fill = function (max_hours) {
	const editor = opero.task_allocation && opero.task_allocation.month_editor;
	if (editor) {
		const hours = Math.min(editor.get_hours(), max_hours);
		editor.set_hours(hours);
		return hours;
	}
	if (cur_frm && cur_frm.doctype === "Monthly Time Allocation") {
		const hours = Math.min(flt(cur_frm.doc.hours), max_hours);
		cur_frm.set_value("hours", hours);
		return hours;
	}
	return null;
};

// Capture phase: Desk's router handles link clicks on body and would treat the fragment as a route.
document.addEventListener(
	"click",
	(event) => {
		const link = event.target.closest('a[href^="#opero-free-unused-hours="]');
		if (!link) return;
		event.preventDefault();
		event.stopPropagation();
		opero.free_unused_hours.free($(link));
	},
	true
);

opero.free_unused_hours.free = function ($link) {
	if ($link.data("freeing")) return;
	$link.data("freeing", true);
	const { name, limit } = opero.free_unused_hours.parse($link.attr("href"));
	frappe
		.xcall("opero.api.monthly_time_allocation.free_unused_hours", { name })
		.then(({ month, hours, freed }) => {
			const filled = limit === null ? null : opero.free_unused_hours.fill(limit + freed);
			if (filled === null) {
				$link.closest("li").text(__("{0} lowered to {1}h.", [month, hours]));
			} else {
				frappe.hide_msgprint();
				frappe.show_alert({
					message: __("Freed {0}h from {1}. Hours set to {2}h; save to keep it.", [
						freed,
						month,
						filled,
					]),
					indicator: "green",
				});
			}
			if (cur_frm && cur_frm.doctype === "Task" && !cur_frm.is_dirty()) {
				opero.task_allocation.load(cur_frm);
			}
		})
		.catch(() => $link.data("freeing", false));
};
