// Run with: node --test opero/tests/free_unused_hours_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

function load({ form, editor } = {}) {
	const events = [];
	let click;
	const link = {
		data: {},
		attr: () => "#opero-free-unused-hours=TAL1&limit=25",
		closest: () => ({ text: (value) => events.push(["line", value]) }),
	};
	const context = {
		__: (text, args = []) => text.replace(/\{(\d+)\}/g, (match, index) => args[index]),
		flt: (value) => Number(value) || 0,
		URLSearchParams,
		document: {
			addEventListener: (type, handler, capture) => (click = { handler, capture }),
		},
		cur_frm: form,
		opero: { task_allocation: { month_editor: editor }, free_unused_hours: {} },
		$: (target) =>
			target === link
				? {
						data: (key, value) =>
							value === undefined ? link.data[key] : (link.data[key] = value),
						attr: link.attr,
						closest: link.closest,
				  }
				: null,
		frappe: {
			provide: () => {},
			xcall: (method, args) => {
				events.push(["xcall", method.split(".").pop(), args.name]);
				return Promise.resolve({ month: "Nov 2026", hours: 0, freed: 15 });
			},
			hide_msgprint: () => events.push(["hide"]),
			show_alert: ({ message }) => events.push(["alert", message]),
		},
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/custom/free_unused_hours.js"), "utf8"),
		context
	);
	const press = () => {
		const stopped = [];
		click.handler({
			target: {
				closest: (selector) =>
					selector.includes("opero-free-unused-hours") ? link : null,
			},
			preventDefault: () => stopped.push("default"),
			stopPropagation: () => stopped.push("propagation"),
		});
		return { capture: click.capture, stopped };
	};
	return { context, events, press };
}

const settle = () => new Promise((resolve) => setImmediate(resolve));

test("Free fills the open allocation with the hours that now fit, then asks to save", async () => {
	const values = [];
	const form = {
		doctype: "Monthly Time Allocation",
		doc: { hours: 60 },
		set_value: (field, value) => values.push([field, value]),
	};
	const { events, press } = load({ form });
	const click = press();
	await settle();
	// Desk's router would otherwise take the link as a route, so the click stops before it.
	assert.deepEqual(JSON.parse(JSON.stringify(click)), {
		capture: true,
		stopped: ["default", "propagation"],
	});
	assert.deepEqual(values, [["hours", 40]]);
	assert.deepEqual(JSON.parse(JSON.stringify(events)), [
		["xcall", "free_unused_hours", "TAL1"],
		["hide"],
		["alert", "Freed 15h from Nov 2026. Hours set to 40h; save to keep it."],
	]);
});

test("Free keeps hours that already fit and fills the grid's month dialog first", async () => {
	const set = [];
	const editor = { get_hours: () => 30, set_hours: (hours) => set.push(hours) };
	const form = {
		doctype: "Monthly Time Allocation",
		doc: { hours: 99 },
		set_value: () => set.push("form"),
	};
	const { press } = load({ form, editor });
	press();
	await settle();
	assert.deepEqual(set, [30]);
});

test("Free without a limit only reports the freed month", async () => {
	const { context, events, press } = load();
	context.opero.free_unused_hours.parse = () => ({ name: "TAL1", limit: null });
	press();
	await settle();
	assert.deepEqual(JSON.parse(JSON.stringify(events.slice(1))), [
		["line", "Nov 2026 lowered to 0h."],
	]);
});
