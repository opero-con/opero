// Run with: node --test opero/tests/monthly_time_allocation_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

function loadForm(capacity) {
	let events;
	let html = "";
	let visible = false;
	let title = "";
	let sectionTitle = "";
	let query;
	const hidden = new Set();
	let sections = 0;
	let calls = 0;
	const pending = [];
	const content = {
		length: 0,
		html(value) {
			html = value;
			return this;
		},
		closest() {
			return {
				toggle(value) {
					visible = value;
				},
			};
		},
	};
	const context = {
		frappe: {
			ui: {
				form: {
					on(_, handlers) {
						events = handlers;
					},
				},
			},
			xcall() {
				calls++;
				if (capacity) return Promise.resolve(capacity);
				return new Promise((resolve) => pending.push(resolve));
			},
			utils: {
				escape_html: (value) =>
					String(value)
						.replaceAll("&", "&amp;")
						.replaceAll("<", "&lt;")
						.replaceAll(">", "&gt;"),
				get_form_link: (_, name, __, label) => `<a href="/app/task/${name}">${label}</a>`,
			},
		},
		flt: (value, digits) => Number(Number(value).toFixed(digits)),
		__: (text, values = []) =>
			values.reduce((result, value, i) => result.replace(`{${i}}`, value), text),
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(
			path.join(
				__dirname,
				"../opero/doctype/monthly_time_allocation/monthly_time_allocation.js"
			),
			"utf8"
		),
		context
	);
	const frm = {
		doc: {
			task: "TASK-1",
			employee: "EMP-1",
			personnel_name: "Mara Quinn",
			month: "Oct",
			year: "2026",
			hours: 4.9,
			docstatus: 0,
		},
		is_new: () => true,
		page: {
			set_title(value) {
				title = value;
			},
		},
		toggle_display(fieldname, show) {
			if (show) hidden.delete(fieldname);
			else hidden.add(fieldname);
		},
		set_query(fieldname, get_query) {
			query = { fieldname, get_query };
		},
		dashboard: {
			parent: { find: () => content },
			add_section(_, value) {
				sectionTitle = value;
				sections++;
				content.length = 1;
				return { find: () => content };
			},
			show() {},
		},
	};
	return {
		events,
		frm,
		context,
		pending,
		html: () => html,
		visible: () => visible,
		title: () => title,
		sectionTitle: () => sectionTitle,
		query: () => query,
		hidden,
		sections: () => sections,
		calls: () => calls,
	};
}
const capacity = {
	task_subject: "Sanitation market assessment",
	budget: { hours: 42.7 },
	task_allocated: 42.7,
	same_task: [{ hours: 2.1 }],
	allocated: 170.7,
	available: 203,
};

test("each row adds up: Budget, Allocated and Left", async () => {
	const form = loadForm(capacity);
	await form.events.employee(form.frm);
	const rows = form.html().match(/<tr><td>.*?<\/tr>/gs);
	assert.equal(rows.length, 2);
	assert.match(rows[0], /Sanitation market assessment.*42\.7 h.*47\.6 h.*4\.9 h over/s);
	assert.match(rows[1], /All Mara's tasks in Oct 2026.*203 h.*175\.6 h.*27\.4 h/s);
	assert.match(
		form.html(),
		/<th class="text-right">Budget<\/th><th class="text-right">Allocated<\/th><th class="text-right">Left<\/th><\/tr>/
	);
	assert.equal(form.sectionTitle(), "Monthly allocation");
	assert.equal((rows[0].match(/<td/g) || []).length, 4);
	assert.match(rows[0], /text-danger/);
	assert.doesNotMatch(rows[1], /text-danger/);
});

test("editing hours updates the existing table without another request", async () => {
	const form = loadForm(capacity);
	await form.events.employee(form.frm);
	form.frm.doc.hours = 1;
	form.events.hours(form.frm);
	assert.equal(form.sections(), 1);
	assert.equal(form.calls(), 1);
	assert.match(form.html(), /1 h over/);
	assert.match(form.html(), /31\.3 h/);
});

test("the heading names the person, task and month without another capacity request", async () => {
	const form = loadForm(capacity);
	form.frm.is_new = () => false;
	form.context.frappe.utils.get_link_title = (_, name) => (name === "TASK-1" ? "Design" : null);
	await form.events.employee(form.frm);
	form.frm.doc.personnel_name = "Patrick Willy";
	form.events.personnel_name(form.frm);
	assert.equal(form.title(), "Patrick Willy · Design · Oct 2026");
	assert.match(form.html(), /All Patrick's tasks in Oct 2026/);
	assert.equal(form.calls(), 1);
	assert.equal(form.sections(), 1);
});

test("the form hides Company", async () => {
	const form = loadForm(capacity);
	await form.events.refresh(form.frm);
	assert.equal(form.hidden.has("company"), true);
});

test("Task offers only tasks budgeted for the chosen person", () => {
	const form = loadForm(capacity);
	form.events.setup(form.frm);
	assert.equal(form.query().fieldname, "task");
	assert.equal(
		JSON.stringify(form.query().get_query().filters),
		JSON.stringify([["Task Time Budget", "personnel", "=", "EMP-1"]])
	);
	form.frm.doc.employee = null;
	assert.equal(JSON.stringify(form.query().get_query()), "{}");
});

test("an older response cannot overwrite a changed month", async () => {
	const form = loadForm();
	const first = form.events.employee(form.frm);
	form.frm.doc.month = "Nov";
	const second = form.events.month(form.frm);
	form.pending[1](capacity);
	await second;
	form.pending[0]({ ...capacity, available: 10 });
	await first;
	assert.match(form.html(), /All Mara's tasks in Nov 2026/);
	assert.match(form.html(), /203 h/);
	assert.equal(form.sections(), 1);
});

test("unknown capacity and missing budgets remain explicit without hiding monthly totals", async () => {
	const form = loadForm({
		...capacity,
		budget: null,
		available: null,
		task_subject: "<script>",
	});
	await form.events.employee(form.frm);
	assert.match(form.html(), /No Time Budget/);
	assert.doesNotMatch(form.html(), /Monthly capacity is unknown/);
	const monthly_row = form.html().match(/<tr><td>All Mara's tasks in Oct 2026.*?<\/tr>/s)[0];
	assert.equal((monthly_row.match(/>—<\/td>/g) || []).length, 2);
	assert.match(form.html(), /Oct 2026/);
	assert.match(form.html(), /&lt;script&gt;/);
	assert.doesNotMatch(form.html(), /<script>/);
});

test("clearing the employee hides the table and invalidates pending requests", async () => {
	const form = loadForm(capacity);
	await form.events.employee(form.frm);
	form.frm.doc.employee = null;
	form.events.employee(form.frm);
	assert.equal(form.visible(), false);
	assert.equal(form.html(), "");
	assert.equal(form.frm.allocation_capacity, null);
});

test("a pending response cannot restore the preview after submission", async () => {
	const form = loadForm();
	const pending = form.events.employee(form.frm);
	form.frm.doc.docstatus = 1;
	form.events.refresh(form.frm);
	form.pending[0](capacity);
	await pending;
	assert.equal(form.sections(), 0);
	assert.equal(form.visible(), false);
	assert.equal(form.frm.allocation_capacity, null);
});

test("unavailable capacity explains the expired calendar with personnel and calendar links", async () => {
	const form = loadForm({
		...capacity,
		available: null,
		capacity_issue: {
			reason: "holiday_list_out_of_range",
			holiday_list: "2024 Holiday Lists",
		},
	});
	form.frm.doc.personnel_name = "Mara Quinn";
	form.frm.doc.month = "Dec";
	await form.events.employee(form.frm);
	assert.match(form.html(), /Mara Quinn<\/a>'s Holiday List/);
	assert.match(form.html(), /2024 Holiday Lists<\/a> does not cover Dec 2026/);
	assert.match(form.html(), /Assign a calendar covering this month/);
	assert.equal((form.html().match(/>—<\/td>/g) || []).length, 2);
});

test("missing calendars and standard hours explain where to correct the configuration", async () => {
	for (const [reason, expected] of [
		["holiday_list_missing", /No Holiday List for .*Assign a calendar covering Oct 2026/s],
		["standard_hours_missing", /Set Standard Working Hours in .*HR Settings.*capacity/s],
		["part_time", /Employment Type is Part-time/],
		["employee_unavailable", /employment dates and status for Oct 2026/],
	]) {
		const form = loadForm({ ...capacity, available: null, capacity_issue: { reason } });
		await form.events.employee(form.frm);
		assert.match(form.html(), expected);
	}
});
