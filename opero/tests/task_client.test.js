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
