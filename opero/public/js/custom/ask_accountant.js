// The timesheet cutoff message keeps links but not buttons, so "Ask the accountant" is a link whose
// fragment names the timesheet. Capture phase: Desk's router would otherwise take the fragment as a route.
frappe.provide("opero.ask_accountant");

opero.ask_accountant.ask = function ($link) {
	if ($link.data("asking")) return;
	$link.data("asking", true);
	const timesheet = decodeURIComponent($link.attr("href").split("=").slice(1).join("="));
	frappe
		.xcall("opero.api.timesheet.request_late_submission", { timesheet })
		.then(({ comment, asked, existing }) => {
			const names = asked.join(", ");
			frappe.hide_msgprint();
			frappe.show_alert(
				{
					message: existing
						? __("Already asked {0} in this comment", [names])
						: __("Asked {0} in the comments", [names]),
					indicator: "green",
				},
				7
			);
			opero.ask_accountant.show_comment(timesheet, comment);
		})
		.catch(() => $link.data("asking", false));
};

// Like a notification link: open the comment on the timesheet's timeline.
opero.ask_accountant.show_comment = function (timesheet, comment) {
	const anchor = `comment-${comment}`;
	if (!(cur_frm && cur_frm.doctype === "Timesheet" && cur_frm.docname === timesheet)) {
		window.location.href = `${frappe.utils.get_form_link("Timesheet", timesheet)}#${anchor}`;
		return;
	}
	// The timeline adds the comment over realtime; reload the form if that has not arrived.
	let tries = 0;
	const scroll = () => {
		const element = document.getElementById(anchor);
		if (element) {
			// The page scrolls, not .main-section, so frappe.utils.scroll_to would not move.
			element.scrollIntoView({ behavior: "smooth", block: "center" });
			element.classList.add("highlight");
			document.addEventListener("click", () => element.classList.remove("highlight"), {
				once: true,
			});
		} else if (++tries === 10) {
			cur_frm.reload_doc().then(scroll);
		} else if (tries < 20) {
			setTimeout(scroll, 300);
		}
	};
	scroll();
};

document.addEventListener(
	"click",
	(event) => {
		const link = event.target.closest('a[href^="#opero-ask-late-submission="]');
		if (!link) return;
		event.preventDefault();
		event.stopPropagation();
		opero.ask_accountant.ask($(link));
	},
	true
);
