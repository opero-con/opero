// Opero: client scripts for Timesheet
// Migrated from Frappe Cloud Client Scripts (enabled Form scripts).

// Hide unused form-only fields without changing ERPNext-owned DocType metadata.
// Keep Personnel and Workflow State unhidden in meta so Report/List views can
// include them (column pickers skip df.hidden). Hide them only in the form body.
frappe.ui.form.on("Timesheet", {
	refresh: function (frm) {
		frm.toggle_display("employee_name", false);
		frm.toggle_display("workflow_state", false);
		frm.toggle_display("start_date", false);
		frm.toggle_display("end_date", false);
		frm.toggle_display("department", false);
		frm.toggle_display("custom_total_spent_hours", false);
		frm.toggle_display("custom_pm_name", false);
		frm.toggle_display("user", false);
		frm.toggle_display("sales_invoice", false);
		frm.toggle_display("salary_slip", false);
		frm.toggle_display("total_hours", false);
		frm.dashboard.links_area.hide();
	},
});

// --- Auto Height Note: TS ---
frappe.ui.form.on("Timesheet", {
	onload: function (frm) {
		// Inject dynamic CSS if not already present
		if (!document.getElementById("resize-note-css")) {
			const style = document.createElement("style");
			style.id = "resize-note-css";
			style.innerHTML = `
                .frappe-control[data-fieldname="note"] .ql-editor {
                    min-height: 0px !important;
                    padding: 6px 12px;
                    overflow-y: hidden;
                    white-space: pre-wrap;
                    word-wrap: break-word;
                    word-break: break-word;
                }
                .frappe-control[data-fieldname="note"] {
                    transition: height 0.2s ease;
                }
            `;
			document.head.appendChild(style);
		}

		// Resize logic with 2 extra lines (approx 44px)
		function resizeNoteEditor() {
			const editor = frm.fields_dict.note?.$wrapper.find(".ql-editor")[0];
			if (editor) {
				const lineHeight = 22; // Approx line height in pixels
				const extraPadding = lineHeight * 2;

				editor.style.height = "auto";
				editor.style.height = editor.scrollHeight + extraPadding + "px";
			}
		}

		setTimeout(resizeNoteEditor, 500); // Initial resize
		frm.fields_dict.note?.$wrapper.find(".ql-editor").on("input", resizeNoteEditor);
	},
});

// --- Total Spent Hrs ---
frappe.ui.form.on("Timesheet", {
	employee: function (frm) {
		update_total_spent_hours(frm);
	},
	parent_project: function (frm) {
		update_total_spent_hours(frm);
	},
});

async function update_total_spent_hours(frm) {
	const employee = frm.doc.employee;
	const project = frm.doc.parent_project;
	if (!employee || !project) {
		if (frm.doc.docstatus === 0) await frm.set_value("custom_total_spent_hours", 0);
		return;
	}
	const total = await frappe.xcall("opero.api.timesheet.get_total_spent_hours", {
		employee,
		project,
	});
	if (frm.doc.employee !== employee || frm.doc.parent_project !== project) return;
	if (frm.doc.docstatus === 0) await frm.set_value("custom_total_spent_hours", total);
	else frm.get_field?.("custom_total_spent_hours")?.set_input(total);
}

frappe.ui.form.on("Timesheet", {
	refresh(frm) {
		update_total_spent_hours(frm);
		const grid = frm.fields_dict?.time_logs?.grid;
		if (frm.doc.docstatus === 0 && grid?.update_docfield_property) {
			grid.update_docfield_property("from_time", "description", __("Choose the work date."));
			grid.update_docfield_property("to_time", "read_only", 1);
		}
		if (
			frm.doc.docstatus > 0 &&
			["Pending", "Failed", "Partial"].includes(frm.doc.custom_zoho_sync_status)
		) {
			frm.add_custom_button(__("Retry Zoho sync"), async () => {
				await frappe.xcall("opero.zoho_books.retry_timesheet_sync", {
					timesheet_name: frm.doc.name,
				});
				await frm.reload_doc();
			});
		}
	},
});

frappe.ui.form.on("Timesheet", {
	refresh(frm) {
		const uncertain = (frm.doc.time_logs || []).filter(
			(row) => row.custom_zoho_sync_uncertain
		);
		if (!["Failed", "Partial"].includes(frm.doc.custom_zoho_sync_status) || !uncertain.length)
			return;
		frm.add_custom_button(__("Resolve Zoho entry"), () => {
			frappe.prompt(
				[
					{
						fieldname: "row_number",
						label: __("Row number"),
						fieldtype: "Int",
						reqd: 1,
						default: uncertain[0].idx,
					},
					{
						fieldname: "remote_id",
						label: __("Existing Zoho time entry ID"),
						fieldtype: "Data",
					},
					{
						fieldname: "confirmed_absent",
						label: __("I checked Zoho and confirmed this entry is absent"),
						fieldtype: "Check",
					},
				],
				async (values) => {
					await frappe.xcall("opero.zoho_books.reconcile_timesheet_entry", {
						timesheet_name: frm.doc.name,
						...values,
					});
					await frm.reload_doc();
				},
				__("Check Zoho before resolving this entry"),
				__("Resolve")
			);
		});
	},
});

function allocation_snapshot(frm) {
	return JSON.stringify({
		name: frm.doc.name,
		employee: frm.doc.employee,
		project: frm.doc.parent_project,
		rows: (frm.doc.time_logs || []).map((row) => ({
			task: row.task,
			from_time: row.from_time,
			hours: row.hours,
			project: row.project,
		})),
	});
}

function show_allocation_section(frm, body) {
	frm.dashboard.parent.find(".opero-allocation").remove();
	frm.dashboard.show();
	frm.dashboard.add_section(body, __("Monthly allocation"), "custom opero-allocation");
}

function allocation_message(message, css_class = "text-muted") {
	return `<div class="${css_class} small">${frappe.utils.escape_html(message)}</div>`;
}

const refresh_allocation_balances = frappe.utils.debounce(async (frm) => {
	const request_id = (frm.__opero_allocation_request_id || 0) + 1;
	frm.__opero_allocation_request_id = request_id;
	if (frm.doc.docstatus === 2 || !frm.doc.employee) {
		frm.dashboard.parent.find(".opero-allocation").remove();
		return;
	}

	const snapshot = allocation_snapshot(frm);
	const request = JSON.parse(snapshot);
	show_allocation_section(frm, allocation_message(__("Loading allocations…")));

	let balances;
	try {
		balances = await frappe.xcall("opero.api.timesheet.get_allocation_balances", {
			employee: request.employee,
			project: request.project,
			time_logs: request.rows,
			timesheet_name: frm.is_new() ? null : frm.doc.name,
		});
	} catch (error) {
		if (frm.__opero_allocation_request_id !== request_id) return;
		show_allocation_section(
			frm,
			allocation_message(
				__("Could not load allocations. Change an entry or refresh the form to retry."),
				"text-danger"
			)
		);
		return;
	}

	if (
		frm.__opero_allocation_request_id !== request_id ||
		snapshot !== allocation_snapshot(frm) ||
		frm.doc.docstatus === 2
	)
		return;

	if (!Array.isArray(balances) || !balances.length) {
		show_allocation_section(
			frm,
			allocation_message(__("Add a task and date to see monthly allocation balances."))
		);
		return;
	}

	const escape = frappe.utils.escape_html;
	show_allocation_section(
		frm,
		`<div class="table-responsive"><table class="table table-bordered"><thead><tr>
        <th>${__("Task")}</th><th>${__("Month")}</th><th>${__("Allocated")}</th>
        <th>${__("Used")}</th><th>${__("Left")}</th>
        </tr></thead><tbody>
        ${balances.map((row) => allocation_row(row, escape)).join("")}
		</tbody></table></div>`
	);
}, 300);

// Used is the hours on submitted and approved sheets plus this sheet's, so Left = Allocated - Used.
function allocation_row(row, escape) {
	const cells = [row.allocated, row.submitted + row.current].map(
		(hours) => `<td>${format_hours(hours)}</td>`
	);
	return `<tr><td>${escape(row.task_name || row.task)}</td><td>${escape(row.month)}</td>
        ${cells.join("")}${allocation_left_cell(row.remaining)}</tr>`;
}

const format_hours = (hours) => __("{0} h", [round_hours(hours)]);

function allocation_left_cell(remaining) {
	const left = round_hours(remaining);
	if (left >= 0) return `<td>${format_hours(left)}</td>`;
	return `<td class="text-danger">${__("{0} over", [format_hours(-left)])}</td>`;
}

frappe.ui.form.on("Timesheet", {
	refresh: refresh_allocation_balances,
	employee: refresh_allocation_balances,
	parent_project: refresh_allocation_balances,
});
frappe.ui.form.on("Timesheet Detail", {
	task(frm, cdt, cdn) {
		refresh_allocation_balances(frm);
		return append_task_to_notes(frm, cdt, cdn);
	},
	from_time: refresh_allocation_balances,
	hours: refresh_allocation_balances,
	time_logs_remove: refresh_allocation_balances,
});

async function append_task_to_notes(frm, cdt, cdn) {
	if (frm.doc.docstatus !== 0 || has_note_text(frm)) return;
	const row = frappe.get_doc(cdt, cdn);
	const task = row?.task;
	if (!task) return;

	let label = row.custom_project_task;
	if (!label) {
		const result = await frappe.db.get_value("Task", task, "subject");
		if (frappe.get_doc(cdt, cdn)?.task !== task || has_note_text(frm)) return;
		label = result?.message?.subject || task;
	}

	await frm.set_value("note", `<p>${frappe.utils.escape_html(label)}: </p>`);
}

function has_note_text(frm) {
	return Boolean(strip_html(frm.doc.note || "").trim());
}

function update_row_week_of_month(frm, cdt, cdn) {
	if (frm.doc.docstatus !== 0) return;
	const row = frappe.get_doc(cdt, cdn);
	const date = row.from_time ? moment(row.from_time) : null;
	const week = date
		? "Week " +
		  (Math.floor((date.date() - 1 + date.clone().startOf("month").isoWeekday() - 1) / 7) + 1)
		: "";
	return frappe.model.set_value(cdt, cdn, "custom_week_of_month", week);
}

frappe.ui.form.on("Timesheet Detail", {
	from_time: update_row_week_of_month,
	time_logs_add: update_row_week_of_month,
});

function daily_times_input(frm) {
	return JSON.stringify({
		employee: frm.doc.employee,
		time_logs: (frm.doc.time_logs || []).map((row) => ({
			name: row.name,
			from_time: row.from_time,
			hours: row.hours,
		})),
	});
}

async function preview_daily_times(frm) {
	if (frm.doc.docstatus !== 0 || !frm.doc.employee || frm._updating_daily_times) return;
	const input = daily_times_input(frm);
	if (frm._daily_times_input === input) return;
	frm._daily_times_input = input;
	const request = (frm._daily_times_request || 0) + 1;
	frm._daily_times_request = request;
	let schedule;
	try {
		schedule = await frappe.xcall("opero.api.timesheet.preview_daily_times", {
			...JSON.parse(input),
			timesheet_name: frm.is_new?.() ? null : frm.doc.name,
		});
	} catch (error) {
		if (request === frm._daily_times_request) frm._daily_times_input = null;
		return; // Frappe displays the server validation message.
	}
	if (request !== frm._daily_times_request || daily_times_input(frm) !== input) return;
	frm._updating_daily_times = true;
	try {
		for (const generated of schedule) {
			const row = frm.doc.time_logs.find((entry) => entry.name === generated.name);
			if (!row) continue;
			await frappe.model.set_value(row.doctype, row.name, "from_time", generated.from_time);
			await frappe.model.set_value(row.doctype, row.name, "to_time", generated.to_time);
		}
		frm.refresh_field("time_logs");
		frm._daily_times_input = daily_times_input(frm);
	} finally {
		frm._updating_daily_times = false;
	}
}

const schedule_daily_times = frappe.utils.debounce(preview_daily_times, 250);
frappe.ui.form.on("Timesheet Detail", {
	from_time: (frm) => {
		if (!frm._updating_daily_times) schedule_daily_times(frm);
	},
	hours: (frm) => {
		if (!frm._updating_daily_times) schedule_daily_times(frm);
	},
	time_logs_remove: (frm) => schedule_daily_times(frm),
});
frappe.ui.form.on("Timesheet", {
	employee: (frm) => schedule_daily_times(frm),
});

function set_personnel_project_query(frm) {
	frm.set_query("parent_project", () => ({
		query: "opero.api.timesheet.get_personnel_projects",
		filters: { employee: frm.doc.employee, customer: frm.doc.customer },
	}));
}
frappe.ui.form.on("Timesheet", {
	setup: set_personnel_project_query,
	refresh: set_personnel_project_query,
	employee: set_personnel_project_query,
});

const round_hours = (hours) => Math.round((hours || 0) * 100) / 100;

async function get_other_hours_on_date(frm, work_date) {
	const key = [frm.doc.employee, work_date, frm.doc.name].join("|");
	if (frm._other_day_hours?.key !== key) {
		const hours = frappe
			.xcall("opero.api.timesheet.get_other_hours_on_date", {
				employee: frm.doc.employee,
				work_date,
				timesheet_name: frm.is_new() ? null : frm.doc.name,
			})
			.catch((error) => {
				frm._other_day_hours = null;
				throw error;
			});
		frm._other_day_hours = { key, hours };
	}
	return frm._other_day_hours.hours;
}

// Show this sheet's hours against everything the person logged that day, on this form only.
async function show_day_total(frm) {
	const work_date = (frm.doc.time_logs || [])
		.find((row) => row.from_time)
		?.from_time?.slice(0, 10);
	const total = round_hours(frm.doc.total_hours);
	let text = __("{0} h worked", [total]);
	if (work_date && frm.doc.employee) {
		const other_hours = await get_other_hours_on_date(frm, work_date);
		const day = moment(work_date).format("ddd D MMM");
		text = other_hours
			? __("{0} of {1} h worked · {2}", [total, round_hours(total + other_hours), day])
			: __("{0} h worked · {1}", [total, day]);
		if (total !== round_hours(frm.doc.total_hours)) return;
	}
	const display = day_total_area(frm);
	if (display) display.textContent = text;
}

// The total sits on the Add row line of the Time Logs table, or under the table when it has no footer.
function day_total_area(frm) {
	const wrapper = frm.fields_dict.time_logs?.grid?.wrapper;
	const footer = wrapper?.find(".grid-footer");
	if (!footer?.length) return null;
	let area = wrapper.find(".opero-day-total");
	if (!area.length) area = $('<div class="opero-day-total">');
	if (footer.hasClass("hidden")) area.insertAfter(footer);
	else area.prependTo(footer.find(".grid-bulk-actions"));
	return area.get(0);
}

frappe.ui.form.on("Timesheet", {
	refresh: show_day_total,
	employee: show_day_total,
	total_hours: show_day_total,
});
frappe.ui.form.on("Timesheet Detail", {
	from_time: show_day_total,
});
