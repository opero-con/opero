// Run with: node --test opero/tests/timesheet_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const moment = require(process.env.FRAPPE_MOMENT_PATH || "../../../frappe/node_modules/moment");

function loadForm(
	allocationBalances = [],
	allocationRequest = null,
	dailyRequest = async () => [],
	otherDayHours = async () => 0
) {
	const handlers = [];
	const rows = new Map();
	const dashboardSections = [];
	const alerts = [];
	const refreshedFields = [];
	const taskField = {};
	let linksAreaHidden = false;
	const frappe = {
		ui: { form: { on: (doctype, events) => handlers.push({ doctype, events }) } },
		meta: { get_docfield: (doctype, fieldname) => (fieldname === "task" ? taskField : null) },
		form: { formatters: { Link: (value) => `<a>${value}</a>` } },
		show_alert: (alert) => alerts.push(alert),
		utils: { debounce: (fn) => fn, escape_html: (value) => String(value || "") },
		db: {
			get_value: async (doctype, name, fieldname) => ({
				message: { [fieldname]: `Subject ${name}` },
			}),
			get_list: async () => [],
		},
		get_meta: () => ({
			fields: [
				"task",
				"project",
				"description",
				"is_billable",
				"activity_type",
				"zoho_entry_id",
				"custom_week_of_month",
				"custom_zoho_sync_uncertain",
			].map((fieldname) => ({ fieldname })),
		}),
		get_doc: (doctype, name) => rows.get(name),
		model: {
			set_value: async (doctype, name, values, value) =>
				Object.assign(
					rows.get(name),
					typeof values === "string" ? { [values]: value } : values
				),
		},
		xcall: async (method, args) =>
			method === "opero.api.timesheet.preview_daily_times"
				? dailyRequest(args)
				: method === "opero.api.timesheet.get_other_hours_on_date"
				? otherDayHours(args)
				: method === "opero.api.timesheet.get_allocation_balances"
				? allocationRequest
					? allocationRequest()
					: allocationBalances
				: 0,
	};
	const context = {
		frappe,
		moment,
		__: (value, args = []) => value.replace(/\{(\d+)\}/g, (_, index) => args[index]),
		strip_html: (value) => String(value).replace(/<[^>]*>/g, ""),
		document: {},
		setTimeout,
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/custom/timesheet.js"), "utf8"),
		context
	);
	const buttons = new Map();
	const hiddenFields = new Set();
	const displays = {};
	const descriptions = {};
	const frm = {
		doc: { name: "TS-1", docstatus: 0, time_logs: [] },
		dashboard: {
			links_area: { hide: () => (linksAreaHidden = true) },
			parent: { find: () => ({ remove() {} }) },
			show() {},
			add_section: (...args) => dashboardSections.push(args),
		},
		add_custom_button: (label, action) => buttons.set(label, action),
		add_child: (table, values) => {
			const row = { ...values, doctype: "Timesheet Detail", name: "new-" + rows.size };
			frm.doc.time_logs.push(row);
			rows.set(row.name, row);
			return row;
		},
		toggle_display: (fieldname, show) => {
			if (show) hiddenFields.delete(fieldname);
			else hiddenFields.add(fieldname);
		},
		get_field: (fieldname) => ({
			disp_area: (displays[fieldname] ??= { textContent: "" }),
			set_description: (text) => (descriptions[fieldname] = text),
		}),
		fields_dict: {
			time_logs: {
				grid: {
					wrapper: { find: gridFooter(displays) },
					grid_rows: [{ refresh_field: (fieldname) => refreshedFields.push(fieldname) }],
				},
			},
		},
		set_query() {},
		refresh_field() {},
		dirty() {},
		set_value: async (fieldname, value) => {
			frm.doc[fieldname] = value;
		},
		is_new: () => true,
	};
	return {
		handlers,
		rows,
		frm,
		buttons,
		hiddenFields,
		displays,
		descriptions,
		dashboardSections,
		frappe,
		alerts,
		refreshedFields,
		taskCell: (row) =>
			taskField.formatter(row.task, {}, null, { ...row, parent: frm.doc.name }),
		linksAreaHidden: () => linksAreaHidden,
	};
}

function gridFooter(displays) {
	const area = {
		length: 1,
		get: () => (displays.day_total ??= { textContent: "" }),
		insertAfter: () => area,
		prependTo: () => area,
	};
	const footer = { length: 1, hasClass: () => false, find: () => ({}) };
	return (selector) => (selector === ".grid-footer" ? footer : area);
}

test("Timesheet hides report-only and unused fields on the form", async () => {
	const { handlers, frm, hiddenFields, linksAreaHidden } = loadForm();
	for (const { doctype, events } of handlers)
		if (doctype === "Timesheet" && events.refresh) await events.refresh(frm);
	assert.equal(hiddenFields.has("employee_name"), true);
	assert.equal(hiddenFields.has("workflow_state"), true);
	assert.equal(hiddenFields.has("department"), true);
	assert.equal(hiddenFields.has("custom_total_spent_hours"), true);
	assert.equal(hiddenFields.has("custom_pm_name"), true);
	assert.equal(hiddenFields.has("user"), true);
	assert.equal(hiddenFields.has("sales_invoice"), true);
	assert.equal(hiddenFields.has("salary_slip"), true);
	assert.equal(hiddenFields.has("total_hours"), true);
	assert.equal(linksAreaHidden(), true);
});

test("the Project field names the project manager underneath", async () => {
	const { handlers, frm, descriptions } = loadForm();
	const trigger = async (event) => {
		for (const { doctype, events } of handlers)
			if (doctype === "Timesheet" && events[event]) await events[event](frm);
	};
	await trigger("refresh");
	assert.equal(descriptions.parent_project, "");

	frm.doc.parent_project = "PROJ-1";
	await trigger("parent_project");
	assert.equal(descriptions.parent_project, "", "the name is not fetched yet");

	frm.doc.custom_pm_name = "Jane Doe";
	await trigger("custom_pm_name");
	assert.equal(descriptions.parent_project, "PM: Jane Doe");

	frm.doc.custom_pm_name = "";
	await trigger("custom_pm_name");
	assert.equal(descriptions.parent_project, "No PM set");

	frm.doc.parent_project = "";
	await trigger("parent_project");
	assert.equal(descriptions.parent_project, "");
});

test("selecting a task starts empty Notes with its subject", async () => {
	const { handlers, rows, frm } = loadForm();
	frm.doc.note = '<div class="ql-editor read-mode"><p><br></p></div>';
	const row = {
		doctype: "Timesheet Detail",
		name: "task-note-row",
		task: "TASK-1",
		custom_project_task: "Design",
	};
	frm.doc.time_logs.push(row);
	rows.set(row.name, row);
	const taskHandler = handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet Detail" && String(events.task).includes("append_task_to_notes")
	);

	await taskHandler.events.task(frm, row.doctype, row.name);
	await taskHandler.events.task(frm, row.doctype, row.name);

	assert.equal(frm.doc.note, "<p>Design: </p>");
});

test("selecting a task leaves written Notes unchanged", async () => {
	const { handlers, rows, frm } = loadForm();
	const note = '<div class="ql-editor read-mode"><p>Meeting Michael</p></div>';
	frm.doc.note = note;
	const row = {
		doctype: "Timesheet Detail",
		name: "task-note-written",
		task: "TASK-1",
		custom_project_task: "Design",
	};
	frm.doc.time_logs.push(row);
	rows.set(row.name, row);
	const taskHandler = handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet Detail" && String(events.task).includes("append_task_to_notes")
	);

	await taskHandler.events.task(frm, row.doctype, row.name);

	assert.equal(frm.doc.note, note);
});

test("task Notes fallback uses the Task subject", async () => {
	const { handlers, rows, frm } = loadForm();
	const row = { doctype: "Timesheet Detail", name: "task-note-fallback", task: "TASK-2" };
	frm.doc.time_logs.push(row);
	rows.set(row.name, row);
	const taskHandler = handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet Detail" && String(events.task).includes("append_task_to_notes")
	);

	await taskHandler.events.task(frm, row.doctype, row.name);

	assert.equal(frm.doc.note, "<p>Subject TASK-2: </p>");
});
const balance = (overrides = {}) => ({
	task: "TASK-1",
	task_name: "Design",
	month: "Sep 2026",
	allocated: 10,
	submitted: 3,
	current: 2,
	remaining: 5,
	...overrides,
});

async function loadBalances(balances, doc = {}, request = null) {
	const form = loadForm(balances, request);
	Object.assign(form.frm.doc, {
		employee: "EMP-1",
		parent_project: "PROJ-1",
		time_logs: [{ task: "TASK-1", from_time: "2026-09-10 08:30:00", hours: 2 }],
		...doc,
	});
	const { events } = form.handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet" && String(events.setup).includes("format_task_with_balance")
	);
	events.setup(form.frm);
	return { ...form, refresh: () => events.refresh(form.frm) };
}

test("each task shows its month's Allocated, Used and Left on a second line", async () => {
	const form = await loadBalances([balance()]);
	await form.refresh();

	assert.equal(
		form.taskCell(form.frm.doc.time_logs[0]),
		'<a>TASK-1</a><div class="opero-task-balance">Left 5 h · Allocated 10 h · Used 5 h</div>'
	);
	assert.deepEqual(form.refreshedFields, ["task"]);
	assert.equal(form.dashboardSections.length, 0);
});

test("a task over its allocation shows 0 h left and the full allocation", async () => {
	const form = await loadBalances([balance({ allocated: 4, current: 3, remaining: -2 })]);
	await form.refresh();

	assert.match(
		form.taskCell(form.frm.doc.time_logs[0]),
		/^<a>TASK-1<\/a><div class="opero-task-balance">Left 0 h · Allocated 4 h · Used 6 h<\/div>$/
	);
});

test("balances show on submitted sheets without a parent project", async () => {
	const form = await loadBalances([balance()], { docstatus: 1, parent_project: null });
	await form.refresh();

	assert.match(form.taskCell(form.frm.doc.time_logs[0]), /Allocated 10 h/);
});

test("a row without a balance for its month shows only the task", async () => {
	const form = await loadBalances([balance()]);
	await form.refresh();

	assert.equal(
		form.taskCell({ task: "TASK-1", from_time: "2026-10-01 08:30:00" }),
		"<a>TASK-1</a>"
	);
	assert.equal(form.taskCell({ task: "TASK-1" }), "<a>TASK-1</a>");
});

test("a failed balance request alerts and clears the lines", async () => {
	const form = await loadBalances([], {}, async () => {
		throw new Error("offline");
	});
	await form.refresh();

	assert.match(form.alerts[0].message, /Could not load allocations/);
	assert.equal(form.alerts[0].indicator, "red");
	assert.equal(form.taskCell(form.frm.doc.time_logs[0]), "<a>TASK-1</a>");
});

test("a row keeps its line, dimmed, while new figures load after a date change", async () => {
	const pending = [];
	const form = await loadBalances([], {}, () => new Promise((resolve) => pending.push(resolve)));
	const row = Object.assign(form.frm.doc.time_logs[0], { name: "ROW-1" });
	const first = form.refresh();
	pending[0]([balance()]);
	await first;
	assert.match(form.taskCell(row), /Left 5 h/);

	row.from_time = "2026-10-01 08:30:00";
	const { events } = form.handlers.find(
		({ doctype, events }) => doctype === "Timesheet Detail" && events.from_time
	);
	const update = events.from_time(form.frm);
	assert.equal(
		form.taskCell(row),
		'<a>TASK-1</a><div class="opero-task-balance is-updating">Left 5 h · Allocated 10 h · Used 5 h</div>'
	);

	pending[1]([balance({ month: "Oct 2026", allocated: 20, submitted: 0, remaining: 18 })]);
	await update;
	assert.equal(
		form.taskCell(row),
		'<a>TASK-1</a><div class="opero-task-balance">Left 18 h · Allocated 20 h · Used 2 h</div>'
	);
});

test("the row being edited shows its line under the Task input", async () => {
	const form = await loadBalances([balance()]);
	const row = Object.assign(form.frm.doc.time_logs[0], { name: "ROW-1", parent: "TS-1" });
	const appended = [];
	form.frappe.ui.form.editable_row = {
		frm: form.frm,
		doc: row,
		columns: {
			task: {
				field_area: {
					find: () => ({ remove() {} }),
					append: (html) => appended.push(html),
				},
			},
		},
	};
	await form.refresh();

	assert.match(appended.at(-1), /^<div class="opero-task-balance">Left 5 h · Allocated 10 h/);
});

test("balances ignore an older response", async () => {
	const pending = [];
	const form = await loadBalances(
		[],
		{
			time_logs: [
				{ task: "NEW", from_time: "2026-09-10 08:30:00", hours: 2 },
				{ task: "OLD", from_time: "2026-09-10 10:30:00", hours: 2 },
			],
		},
		() => new Promise((resolve) => pending.push(resolve))
	);

	const first = form.refresh();
	const second = form.refresh();
	pending[1]([balance({ task: "NEW" })]);
	await second;
	pending[0]([balance({ task: "OLD" })]);
	await first;

	assert.match(form.taskCell(form.frm.doc.time_logs[0]), /opero-task-balance/);
	assert.equal(form.taskCell(form.frm.doc.time_logs[1]), "<a>OLD</a>");
});

test("draft forms do not offer midnight splitting", async () => {
	const { handlers, frm, buttons } = loadForm();
	for (const { doctype, events } of handlers)
		if (doctype === "Timesheet" && events.refresh) await events.refresh(frm);
	assert.equal(buttons.has("Split at midnight"), false);
});

test("submitted forms do not offer splitting", async () => {
	const { handlers, frm, buttons } = loadForm();
	frm.doc.docstatus = 1;
	for (const { doctype, events } of handlers)
		if (doctype === "Timesheet" && events.refresh) await events.refresh(frm);
	assert.equal(buttons.has("Split at midnight"), false);
});

test("pending syncs can be retried after an interrupted worker", async () => {
	const { handlers, frm, buttons } = loadForm();
	frm.doc.docstatus = 1;
	frm.doc.custom_zoho_sync_status = "Pending";
	for (const { doctype, events } of handlers)
		if (doctype === "Timesheet" && events.refresh) await events.refresh(frm);
	assert.equal(buttons.has("Retry Zoho sync"), true);
});

test("week updates from From Time and clears when the date is removed", async () => {
	const { handlers, rows, frm } = loadForm();
	const row = { doctype: "Timesheet Detail", name: "week-test", custom_week_of_month: "wrong" };
	rows.set(row.name, row);
	for (const [date, week] of [
		["2026-09-06 23:00:00", "Week 1"],
		["2026-09-07 00:00:00", "Week 2"],
		["2026-09-08 00:00:00", "Week 2"],
		["2026-09-14 00:00:00", "Week 3"],
		["2026-09-22 09:00:00", "Week 4"],
		["2024-02-29 09:00:00", "Week 5"],
		["2026-03-30 00:00:00", "Week 6"],
		[null, ""],
	]) {
		row.from_time = date;
		for (const { doctype, events } of handlers)
			if (doctype === "Timesheet Detail" && events.from_time) {
				await events.from_time(frm, row.doctype, row.name);
			}
		assert.equal(row.custom_week_of_month, week);
	}
});

test("seven-hour preview keeps one task row and its billing hours", async () => {
	let request;
	const { handlers, frm, rows } = loadForm([], null, async (args) => {
		request = args;
		return [
			{
				name: "late-entry",
				from_time: "2026-10-09 08:30:00",
				to_time: "2026-10-09 15:30:00",
			},
		];
	});
	frm.doc.employee = "EMP-1";
	frm.doc.name = "TS264001";
	frm.is_new = () => false;
	const row = {
		name: "late-entry",
		doctype: "Timesheet Detail",
		from_time: "2026-10-09 22:00:00",
		to_time: "2026-10-10 05:00:00",
		hours: 7,
		billing_hours: 7,
		task: "TASK-1",
	};
	frm.doc.time_logs.push(row);
	rows.set(row.name, row);
	const handler = handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet Detail" && String(events.hours).includes("schedule_daily_times")
	);
	handler.events.hours(frm);
	await new Promise((resolve) => setImmediate(resolve));
	assert.equal(row.from_time, "2026-10-09 08:30:00");
	assert.equal(row.to_time, "2026-10-09 15:30:00");
	assert.equal(row.hours, 7);
	assert.equal(row.billing_hours, 7);
	assert.equal(frm.doc.time_logs.length, 1);
	assert.equal(row.task, "TASK-1");
	assert.equal(request.timesheet_name, "TS264001");
});

test("scheduling preview ignores an older response after hours change", async () => {
	const pending = [];
	const { handlers, frm, rows } = loadForm(
		[],
		null,
		() => new Promise((resolve) => pending.push(resolve))
	);
	frm.doc.employee = "EMP-1";
	const row = {
		name: "entry",
		doctype: "Timesheet Detail",
		from_time: "2026-10-09 22:00:00",
		hours: 5,
	};
	frm.doc.time_logs.push(row);
	rows.set(row.name, row);
	const handler = handlers.find(
		({ doctype, events }) =>
			doctype === "Timesheet Detail" && String(events.hours).includes("schedule_daily_times")
	);
	handler.events.hours(frm);
	row.hours = 2;
	handler.events.hours(frm);
	pending[1]([
		{ name: "entry", from_time: "2026-10-09 08:00:00", to_time: "2026-10-09 10:00:00" },
	]);
	await new Promise((resolve) => setImmediate(resolve));
	pending[0]([
		{ name: "entry", from_time: "2026-10-09 08:00:00", to_time: "2026-10-09 13:00:00" },
	]);
	await new Promise((resolve) => setImmediate(resolve));
	assert.equal(row.to_time, "2026-10-09 10:00:00");
	assert.equal(row.hours, 2);
});

test("Project choices follow the selected personnel and customer", async () => {
	const { handlers, frm } = loadForm();
	let query;
	frm.set_query = (field, handler) => {
		if (field === "parent_project") query = handler;
	};
	for (const { doctype, events } of handlers)
		if (doctype === "Timesheet" && events.refresh) await events.refresh(frm);
	assert.equal(query().filters.employee, undefined);
	frm.doc.employee = "EMP-1";
	frm.doc.customer = "CUSTOMER-1";
	assert.equal(query().query, "opero.api.timesheet.get_personnel_projects");
	assert.equal(query().filters.employee, "EMP-1");
	assert.equal(query().filters.customer, "CUSTOMER-1");
	frm.doc.employee = "EMP-2";
	assert.equal(query().filters.employee, "EMP-2");
});

async function dayTotal(otherHours, doc) {
	const { handlers, frm, displays } = loadForm(
		[],
		null,
		async () => [],
		async () => otherHours
	);
	Object.assign(frm.doc, doc);
	const handler = handlers.find(
		({ doctype, events }) => doctype === "Timesheet" && events.total_hours
	);
	await handler.events.total_hours(frm);
	return displays.day_total.textContent;
}

const workedOn3Dec = {
	employee: "EMP-1",
	total_hours: 4.999999,
	time_logs: [{ from_time: "2026-12-03 09:00:00", hours: 5 }],
};

test("day total compares this sheet with all hours logged that day", async () => {
	assert.equal(await dayTotal(2, workedOn3Dec), "5 of 7 h worked · Thu 3 Dec");
});

test("day total names only the date when this is the day's only sheet", async () => {
	assert.equal(await dayTotal(0, workedOn3Dec), "5 h worked · Thu 3 Dec");
});

test("day total counts sheets saved since the form was last shown", async () => {
	let otherHours = 2;
	const { handlers, frm, displays } = loadForm(
		[],
		null,
		async () => [],
		async () => otherHours
	);
	Object.assign(frm.doc, workedOn3Dec);
	const { events } = handlers.find(
		({ doctype, events }) => doctype === "Timesheet" && events.total_hours
	);
	await events.refresh(frm);
	assert.equal(displays.day_total.textContent, "5 of 7 h worked · Thu 3 Dec");
	otherHours = 4;
	await events.refresh(frm);
	assert.equal(displays.day_total.textContent, "5 of 9 h worked · Thu 3 Dec");
});

test("day total shows the bare hours before a work date is picked", async () => {
	assert.equal(
		await dayTotal(2, { employee: "EMP-1", total_hours: 5, time_logs: [] }),
		"5 h worked"
	);
});
