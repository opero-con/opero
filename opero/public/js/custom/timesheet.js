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

// --- PM under Project ---
frappe.ui.form.on("Timesheet", {
	refresh: show_project_manager,
	parent_project: show_project_manager,
	custom_pm_name: show_project_manager,
});

function show_project_manager(frm) {
	const { parent_project, custom_pm_name } = frm.doc;
	let line = "";
	if (parent_project && custom_pm_name) {
		line = __("PM: {0}", [frappe.utils.escape_html(custom_pm_name)]);
	} else if (parent_project && custom_pm_name !== undefined) {
		// Undefined until the name is fetched from the project; blank when the project has no PM.
		line = __("No PM set");
	}
	frm.get_field("parent_project").set_description(line);
}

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

// Each Task cell gets a second line with that task's month, e.g. "Left 5 h · Allocated 15 h · Used 10 h".
// Left comes first so narrow screens cut the other figures instead. Balances are kept per timesheet
// name, because the Task formatter only sees the row. While new figures load, each row keeps its last
// line, dimmed, so the line stays on as entries change.
const balances_by_sheet = {};

const balance_key = (task, from_time) => `${task}|${moment(from_time).format("MMM YYYY")}`;

function format_task_with_balance(value, df, options, doc) {
	return frappe.form.formatters.Link(value, df, options, doc) + task_balance_html(doc);
}

function task_balance_html(doc) {
	const sheet = balances_by_sheet[doc?.parent];
	if (!sheet || !doc.task || !doc.from_time) return "";
	const balance = sheet.balances[balance_key(doc.task, doc.from_time)];
	if (balance) sheet.last_lines[doc.name] = balance_line(balance);
	else if (!sheet.pending) delete sheet.last_lines[doc.name];
	const line = sheet.last_lines[doc.name];
	if (!line) return "";
	return `<div class="opero-task-balance${sheet.pending ? " is-updating" : ""}">${line}</div>`;
}

// Used is the hours on submitted and approved sheets plus this sheet's. Left stops at 0; the Task reports overruns.
function balance_line(balance) {
	return [
		__("Left {0}", [format_hours(Math.max(0, round_hours(balance.remaining)))]),
		__("Allocated {0}", [format_hours(balance.allocated)]),
		__("Used {0}", [format_hours(balance.submitted + balance.current)]),
	].join(" · ");
}

function show_task_balances(frm, balances) {
	if (balances) {
		balances_by_sheet[frm.doc.name] = {
			pending: false,
			last_lines: balances_by_sheet[frm.doc.name]?.last_lines || {},
			balances: Object.fromEntries(
				balances.map((balance) => [`${balance.task}|${balance.month}`, balance])
			),
		};
	} else {
		delete balances_by_sheet[frm.doc.name];
	}
	render_task_balances(frm);
}

function render_task_balances(frm) {
	for (const grid_row of frm.fields_dict.time_logs?.grid?.grid_rows || []) {
		grid_row.refresh_field("task");
	}
	show_editing_balance(frm);
}

// The row being edited shows an input instead of the static cell, so repeat the line under the input.
function show_editing_balance(frm) {
	const grid_row = frappe.ui.form.editable_row;
	const field_area = grid_row?.frm === frm && grid_row.columns?.task?.field_area;
	if (!field_area) return;
	field_area.find(".opero-task-balance").remove();
	field_area.append(task_balance_html(grid_row.doc));
}

function refresh_allocation_balances(frm) {
	const sheet = balances_by_sheet[frm.doc.name];
	if (sheet && !sheet.pending) {
		sheet.pending = true;
		render_task_balances(frm);
	}
	return fetch_allocation_balances(frm);
}

const fetch_allocation_balances = frappe.utils.debounce(async (frm) => {
	const request_id = (frm.__opero_allocation_request_id || 0) + 1;
	frm.__opero_allocation_request_id = request_id;
	if (frm.doc.docstatus === 2 || !frm.doc.employee) {
		show_task_balances(frm, null);
		return;
	}

	const snapshot = allocation_snapshot(frm);
	const request = JSON.parse(snapshot);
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
		show_task_balances(frm, null);
		frappe.show_alert({
			message: __(
				"Could not load allocations. Change an entry or refresh the form to retry."
			),
			indicator: "red",
		});
		return;
	}

	if (frm.__opero_allocation_request_id !== request_id || frm.doc.docstatus === 2) return;
	// Entries changed without a field event (the daily schedule preview moves From Time), so ask again.
	if (snapshot !== allocation_snapshot(frm)) return fetch_allocation_balances(frm);
	show_task_balances(frm, Array.isArray(balances) ? balances : []);
}, 300);

const format_hours = (hours) => __("{0} h", [round_hours(hours)]);

frappe.ui.form.on("Timesheet", {
	setup() {
		const task_field = frappe.meta.get_docfield("Timesheet Detail", "task");
		if (task_field) task_field.formatter = format_task_with_balance;
	},
	refresh(frm) {
		const wrapper = frm.fields_dict.time_logs?.grid?.wrapper;
		if (wrapper?.on && !frm.__opero_balance_on_edit) {
			frm.__opero_balance_on_edit = true;
			wrapper.on("focusin", ".grid-row", () => setTimeout(() => show_editing_balance(frm)));
		}
		return refresh_allocation_balances(frm);
	},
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
	// Other sheets may have been saved since the form was last shown, so opening or reloading asks again.
	refresh(frm) {
		frm._other_day_hours = null;
		return show_day_total(frm);
	},
	employee: show_day_total,
	total_hours: show_day_total,
});
frappe.ui.form.on("Timesheet Detail", {
	from_time: show_day_total,
});
