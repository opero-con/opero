// Run with: node --test opero/tests/task_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

function loadTaskForm() {
	const handlers = [];
	const context = {
		frappe: {
			provide: (name) => {
				context[name.split(".")[0]] ??= {};
				context.opero.task_allocation ??= {};
			},
			ui: { form: { on: (doctype, events) => handlers.push({ doctype, events }) } },
		},
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/custom/task.js"), "utf8"),
		context
	);
	const replaced = [];
	const frm = {
		fields_dict: {
			exp_start_date: {
				df: { fieldname: "exp_start_date", fieldtype: "Datetime", label: "From" },
			},
			exp_end_date: {
				df: { fieldname: "exp_end_date", fieldtype: "Datetime", label: "To" },
			},
		},
		layout: {
			replace_field: (fieldname, df) => {
				replaced.push([fieldname, df.fieldtype, df.label]);
				frm.fields_dict[fieldname] = { df };
			},
		},
	};
	const setup = handlers.find(({ doctype, events }) => doctype === "Task" && events.setup);
	return { frm, replaced, setup: () => setup.events.setup(frm) };
}

test("Task expected dates are edited as dates, once", () => {
	const { replaced, setup } = loadTaskForm();
	setup();
	setup();
	assert.deepEqual(replaced, [
		["exp_start_date", "Date", "From"],
		["exp_end_date", "Date", "To"],
	]);
});

function loadBudgetTable(budget, { rows = [], write = true } = {}) {
	const toggles = [];
	const menus = [];
	const html = [];
	const saved = [];
	const head = { appended: [] };
	const task_fields = { expected_time: {}, actual_time: {} };
	const context = {
		__: (text, args = []) => text.replace(/\{(\d+)\}/g, (match, index) => args[index]),
		flt: (value, precision) => {
			const number = Number(value) || 0;
			return precision === undefined ? number : Number(number.toFixed(precision));
		},
		format_number: (value) => Number(value).toFixed(2),
		moment: (month) => ({ format: () => month.slice(0, 7) }),
		$: () => ({ length: 1 }),
		frappe: {
			provide: (name) => {
				context[name.split(".")[0]] ??= {};
				context.opero.task_allocation ??= {};
			},
			utils: {
				escape_html: (text) => text,
				icon: () => "+",
				make_query_string: (args) => "?" + new URLSearchParams(args).toString(),
			},
			meta: { docfield_map: { Task: task_fields } },
			form: { formatters: { Float: (value) => Number(value).toFixed(2) } },
			ui: {
				form: { on: () => {} },
				tab_buttons: (opts) => {
					toggles.push(opts);
					const element = {
						css: () => element,
						appendTo: (target) => target.appended.push(opts),
					};
					return element;
				},
				Dropdown: function (opts) {
					menus.push(opts);
				},
				alert: { html: (opts) => `<alert>${opts.title}|${opts.description}</alert>` },
			},
			prompt: (fields, callback) => context.prompts.push({ fields, callback }),
			model: {
				set_value: (doctype, name, fieldname, value) =>
					(rows.find((row) => row.name === name)[fieldname] = value),
			},
		},
		prompts: [],
	};
	vm.createContext(context);
	for (const file of ["task.js", "task_time_budget.js"]) {
		vm.runInContext(
			fs.readFileSync(path.join(__dirname, "../public/js/custom", file), "utf8"),
			context
		);
	}
	const buttons = [];
	const $wrapper = {
		html: (value) => html.push(value),
		find: (selector) =>
			selector === ".opero-allocation-head"
				? head
				: {
						on: () => {},
						each: (callback) =>
							selector === ".opero-row-actions" &&
							buttons.forEach((button) => callback.call(button)),
				  },
	};
	const frm = {
		doc: { name: "TASK-1", project: "PROJ-1", custom_budget: rows },
		perm: [{ write }],
		opero_budget: budget,
		is_new: () => false,
		is_dirty: () => false,
		refresh_field: () => {},
		save: () => saved.push(rows.map((row) => ({ ...row }))),
		add_child: (fieldname, values) => rows.push(values),
		get_field: (fieldname) => (fieldname === "custom_allocation_grid" ? { $wrapper } : null),
	};
	const show = () => context.opero.task_allocation.show_budget_unit(frm);
	const render = (data) => {
		buttons.length = 0;
		Object.keys(data.budgets).forEach((employee) => buttons.push({ dataset: { employee } }));
		context.opero.task_allocation.render(frm, data);
		return html[html.length - 1];
	};
	const total = (hours) =>
		task_fields.expected_time.formatter(hours, {}, null, { name: "TASK-1" });
	const used = (hours) => task_fields.actual_time.formatter(hours, {}, null, { name: "TASK-1" });
	return { context, frm, show, render, toggles, menus, head, saved, total, used };
}

const ALLOCATIONS = {
	months: ["2026-11-01", "2026-12-01"],
	employees: [{ employee: "EMP-1", employee_name: "Brian" }],
	budgets: { "EMP-1": { hours: 40, overrun: 0 } },
	allocated: [
		["EMP-1", "2026-11-01", 15],
		["EMP-1", "2026-12-01", 10],
	],
	used: [],
	can_create: true,
};
const BRIAN = () => ({
	name: "row1",
	doctype: "Task Time Budget",
	personnel: "EMP-1",
	hours: 40,
	committed: 25,
});

test("Time Budget reads in days, with the unit switch beside its title", () => {
	const { show, render, head } = loadBudgetTable({ unit: "Days", hours_per_day: 8 });
	show();
	const table = render(ALLOCATIONS);
	assert.match(table, /is-budget text-right">5</);
	assert.match(table, /is-allocated text-right">3\.13</);
	assert.match(table, /data-month="2026-11-01" title="Edit allocation">1\.88</);
	assert.equal(head.appended[0].value, "Days");
});

test("Total Budget and Used follow the unit switch", () => {
	const { show, total, used } = loadBudgetTable({ unit: "Days", hours_per_day: 8 });
	show();
	assert.equal(total(20), "2.5 days");
	assert.equal(used(22), "2.75 days");
});

test("Switching to hours re-renders the Time Budget for that project only", () => {
	const { show, render, toggles, frm, total, used } = loadBudgetTable({
		unit: "Days",
		hours_per_day: 8,
	});
	show();
	render(ALLOCATIONS);
	toggles[0].on_change("Hours");
	const table = render(ALLOCATIONS);
	assert.equal(total(20), "20 hours");
	assert.equal(used(22), "22 hours");
	assert.match(table, /is-budget text-right">40</);
	assert.match(table, /is-allocated text-right">25</);
	assert.equal(frm.opero_budget.unit, "Days");
});

test("Overrun shows only when someone is over their budget", () => {
	const { render } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 });
	assert.doesNotMatch(render(ALLOCATIONS), /is-overrun/);
	const over = { ...ALLOCATIONS, budgets: { "EMP-1": { hours: 20, overrun: 5 } } };
	assert.match(render(over), /is-overrun text-right" style="[^"]*">5</);
});

test("Each person with a budget gets a + menu, and editors can add people", () => {
	const { render, menus } = loadBudgetTable(
		{ unit: "Hours", hours_per_day: 8 },
		{ rows: [BRIAN()] }
	);
	const table = render(ALLOCATIONS);
	assert.match(table, /<span>Brian<\/span><button[^>]*opero-row-actions/);
	assert.match(table, /opero-add-person/);
	assert.match(
		table,
		/<div class="opero-total-label"><button[^>]*opero-add-person[^>]*title="Add person">\+<\/button><strong>Total<\/strong>/
	);
	const labels = JSON.parse(
		JSON.stringify(
			menus[0].options().map((item) => [item.label, item.disabled, item.description])
		)
	);
	assert.deepEqual(labels, [
		["Allocate a month", false, ""],
		["Distribute remaining", false, "15h left"],
		["Revise budget", false, ""],
		["Remove from budget", true, "Delete their allocations first"],
	]);
});

test("Readers see the Time Budget without editing controls", () => {
	const data = { ...ALLOCATIONS, can_create: false };
	const table = loadBudgetTable({ unit: "Hours", hours_per_day: 8 }, { write: false }).render(
		data
	);
	assert.doesNotMatch(table, /opero-add-person|opero-row-actions/);
	assert.match(table, /<div class="opero-total-label"><strong>Total<\/strong>/);
});

test("A budget typed in days is saved as hours", () => {
	const rows = [BRIAN()];
	const { context, frm, show, saved } = loadBudgetTable(
		{ unit: "Days", hours_per_day: 8 },
		{ rows }
	);
	show();
	context.opero.task_allocation.edit_budget(frm, rows[0]);
	const prompt = context.prompts[0];
	assert.equal(prompt.fields[0].label, "Budget (days)");
	assert.equal(prompt.fields[0].default, 5);
	prompt.callback({ budget: 6 });
	assert.equal(saved[0][0].hours, 48);
});

test("Adding a person adds their budget row and saves", () => {
	const rows = [BRIAN()];
	const { context, frm, saved } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 }, { rows });
	context.opero.task_allocation.add_person(frm);
	context.prompts[0].callback({ personnel: "EMP-2", budget: 12 });
	assert.deepEqual(saved[0][1], { personnel: "EMP-2", hours: 12 });
});

test("Without a standard working day there is no unit switch", () => {
	const { show, render, head } = loadBudgetTable({ unit: "Days", hours_per_day: 0 });
	show();
	render(ALLOCATIONS);
	assert.equal(head.appended.length, 0);
});

test("Row actions show what is left in days, and wait for unsaved changes", () => {
	const { context, frm, show, render } = loadBudgetTable({ unit: "Days", hours_per_day: 7.5 });
	show();
	render(ALLOCATIONS);
	const [, distribute] = context.opero.task_allocation.get_row_actions(frm, BRIAN());
	assert.equal(distribute.description, "2 days left");
	frm.is_dirty = () => true;
	const actions = context.opero.task_allocation.get_row_actions(frm, BRIAN());
	assert.ok(
		actions.every((item) => item.disabled && item.description === "Save the task first")
	);
});

const PLAN = {
	evenly: true,
	months: [
		{ month: "Dec", year: "2026", allocated: 4, hours: 0 },
		{ month: "Jan", year: "2027", allocated: 0, hours: 12 },
	],
};

test("Distribute explains how the hours left are split", () => {
	const { context } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 });
	const note = context.opero.task_allocation.distribution_note(PLAN);
	assert.match(
		note,
		/^The hours left are split evenly across the months with nothing allocated yet/
	);
	assert.doesNotMatch(note, /Allocate|Save as drafts/);
});

test("A month cell edits that month's hours in days and its Deliverables in place", async () => {
	const { context, frm, show, render } = loadBudgetTable({ unit: "Days", hours_per_day: 8 });
	show();
	render(ALLOCATIONS);
	const calls = [];
	context.frappe.xcall = (method, args) => {
		calls.push([method.split(".").pop(), { ...args }]);
		return Promise.resolve({ name: "TAL1", hours: 16, deliverables: "Draft report" });
	};
	context.frappe.ui.Dialog = function (opts) {
		Object.assign(this, opts, {
			show: () => calls.push(["show"]),
			hide: () => calls.push(["hide"]),
		});
	};
	frm.reload_doc = () => calls.push(["reload"]);
	const dialog = await context.opero.task_allocation.edit_month(frm, "EMP-1", "2026-12-01");
	assert.equal(dialog.title, "Brian in 2026-12");
	assert.deepEqual(
		JSON.parse(
			JSON.stringify(
				dialog.fields.map((field) => [field.fieldname, field.label, field.default])
			)
		),
		[
			["hours", "Allocated (days)", 2],
			["deliverables", "Deliverables", "Draft report"],
		]
	);
	await dialog.primary_action({ hours: 3, deliverables: "Final report" });
	assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
		["get_month_allocation", { task: "TASK-1", employee: "EMP-1", month_start: "2026-12-01" }],
		["show"],
		[
			"set_allocation",
			{
				task: "TASK-1",
				employee: "EMP-1",
				month_start: "2026-12-01",
				hours: 24,
				deliverables: "Final report",
			},
		],
		["hide"],
		["reload"],
	]);
});

test("A refused month keeps its dialog open", async () => {
	const { context, frm, show, render } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 });
	show();
	render(ALLOCATIONS);
	let hidden = false;
	context.frappe.xcall = (method) =>
		method.endsWith("set_allocation")
			? Promise.reject(new Error("Over the task budget"))
			: Promise.resolve({ hours: 0 });
	context.frappe.ui.Dialog = function (opts) {
		Object.assign(this, opts, { show: () => {}, hide: () => (hidden = true) });
	};
	const dialog = await context.opero.task_allocation.edit_month(frm, "EMP-1", "2026-12-01");
	await assert.rejects(dialog.primary_action({ hours: 50 }));
	assert.equal(hidden, false);
});

test("Distribute points to past months when the task has none left", () => {
	const { context } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 });
	const note = context.opero.task_allocation.distribution_note({ ...PLAN, months: [] });
	assert.match(note, /All of this task's months are past\. Tick Include past months/);
});

test("Include past months sits in the Months title and reloads the plan", () => {
	const { context } = loadBudgetTable({ unit: "Hours", hours_per_day: 8 });
	const label = { name: "Months label" };
	const placed = {};
	context.$ = (html) => {
		placed.html = html;
		return {
			appendTo: (target) => {
				placed.target = target;
				return { find: () => ({ on: (event, handler) => (placed.change = handler) }) };
			},
		};
	};
	const dialog = {
		fields_dict: {
			months: {
				grid: {
					wrapper: { children: (selector) => selector === ".control-label" && label },
				},
			},
		},
	};
	const reloads = [];
	context.opero.task_allocation.add_past_months_switch(dialog, (value) => reloads.push(value));
	assert.equal(placed.target, label);
	assert.match(placed.html, /type="checkbox"[^>]*> Include past months/);
	placed.change({ currentTarget: { checked: true } });
	assert.deepEqual(reloads, [true]);
});

function loadProjectForm(doc, status = "Write") {
	const toggles = [];
	const set = [];
	const handlers = {};
	const element = { insertAfter: () => element };
	const input = { hide: () => input, siblings: () => ({ remove: () => {} }) };
	const context = {
		__: (text) => text,
		frappe: {
			provide: (name) => {
				context[name.split(".")[0]] ??= {};
				context.opero.project ??= {};
			},
			ui: {
				form: { on: (doctype, events) => Object.assign(handlers, events) },
				tab_buttons: (opts) => toggles.push(opts) && element,
			},
		},
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/custom/project.js"), "utf8"),
		context
	);
	const frm = {
		doc,
		get_field: () => ({ $wrapper: { find: () => input }, get_status: () => status }),
		set_value: (fieldname, value) => set.push([fieldname, value]),
	};
	return { render: () => context.opero.project.render_budget_unit(frm), toggles, set, handlers };
}

test("Project Budget Unit is set with Hours | Days pills", () => {
	const { render, toggles, set } = loadProjectForm({ custom_budget_unit: "Days" });
	render();
	assert.equal(toggles[0].value, "Days");
	assert.equal(toggles[0].options[0].disabled, false);
	toggles[0].on_change("Hours");
	assert.deepEqual(set, [["custom_budget_unit", "Hours"]]);
});

test("Project Budget Unit pills are disabled for readers", () => {
	const { render, toggles } = loadProjectForm({}, "Read");
	render();
	assert.equal(toggles[0].value, "Hours");
	assert.ok(toggles[0].options.every((option) => option.disabled));
});

test("Project form only renders on refresh and leaves totals to the server", () => {
	const { handlers } = loadProjectForm({});
	assert.deepEqual(Object.keys(handlers), ["refresh", "custom_budget_unit"]);
	assert.doesNotMatch(handlers.refresh.toString(), /set_value/);
});
