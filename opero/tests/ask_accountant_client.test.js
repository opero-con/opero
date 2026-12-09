// Run with: node --test opero/tests/ask_accountant_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

function load(xcall, { form = { doctype: "Timesheet", docname: "TS 1" }, rendered = 1 } = {}) {
	const events = [];
	let lookups = 0;
	let reloaded = false;
	let click;
	const data = {};
	const link = {
		data: (key, value) => (value === undefined ? data[key] : (data[key] = value)),
		attr: () => "#opero-ask-late-submission=TS%201",
	};
	const reload_doc = () => {
		events.push(["reload"]);
		reloaded = true;
		return Promise.resolve();
	};
	const context = {
		__: (text, args = []) => text.replace(/\{(\d+)\}/g, (match, index) => args[index]),
		opero: { ask_accountant: {} },
		cur_frm: form && { ...form, reload_doc },
		window: { location: {} },
		setTimeout: (fn) => setImmediate(fn),
		document: {
			addEventListener: (type, handler, capture) => (click = { handler, capture }),
			getElementById: (id) =>
				reloaded || ++lookups >= rendered
					? {
							scrollIntoView: (options) =>
								events.push(["scrolled", id, options.block]),
							classList: { add: (name) => events.push([name, id]) },
					  }
					: null,
		},
		$: (target) => (target === "dom-link" ? link : target),
		frappe: {
			provide: () => {},
			hide_msgprint: () => events.push(["closed message"]),
			show_alert: ({ message }) => events.push(["alert", message]),
			utils: {
				get_form_link: (doctype, name) => `/desk/${doctype.toLowerCase()}/${name}`,
			},
			xcall: (method, args) => {
				events.push(["xcall", method.split(".").pop(), args.timesheet]);
				return xcall();
			},
		},
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/custom/ask_accountant.js"), "utf8"),
		context
	);
	const press = () => {
		const stopped = [];
		click.handler({
			target: { closest: () => "dom-link" },
			preventDefault: () => stopped.push("default"),
			stopPropagation: () => stopped.push("propagation"),
		});
		return { capture: click.capture, stopped };
	};
	return { events, press, context };
}

const settle = async (times = 30) => {
	for (let i = 0; i < times; i++) await new Promise((resolve) => setImmediate(resolve));
};
const asked = () => Promise.resolve({ comment: "c1", asked: ["Demo Accountant", "Sam Example"] });

test("Ask the accountant posts the request, says who was asked and scrolls to the comment", async () => {
	const { events, press } = load(asked);
	const click = press();
	await settle();
	// Desk's router would otherwise take the link as a route, so the click stops before it.
	assert.deepEqual(JSON.parse(JSON.stringify(click)), {
		capture: true,
		stopped: ["default", "propagation"],
	});
	assert.deepEqual(JSON.parse(JSON.stringify(events)), [
		["xcall", "request_late_submission", "TS 1"],
		["closed message"],
		["alert", "Asked Demo Accountant, Sam Example in the comments"],
		["scrolled", "comment-c1", "center"],
		["highlight", "comment-c1"],
	]);
});

test("Ask the accountant reloads the form when the comment does not arrive over realtime", async () => {
	const { events, press } = load(asked, { rendered: Infinity });
	press();
	await settle(60);
	assert.deepEqual(JSON.parse(JSON.stringify(events.slice(-3))), [
		["reload"],
		["scrolled", "comment-c1", "center"],
		["highlight", "comment-c1"],
	]);
});

test("Ask the accountant opens the timesheet at the comment from another page", async () => {
	const { press, context } = load(asked, { form: null });
	press();
	await settle();
	assert.equal(context.window.location.href, "/desk/timesheet/TS 1#comment-c1");
});

test("Ask the accountant sends one request until it fails", async () => {
	let calls = 0;
	const { press } = load(() => {
		calls += 1;
		return calls === 1 ? Promise.reject(new Error("offline")) : new Promise(() => {});
	});
	press();
	await settle();
	press();
	press();
	await settle();
	assert.equal(calls, 2);
});

test("Asking again points to the earlier comment instead of posting another", async () => {
	const { events, press } = load(() =>
		Promise.resolve({ comment: "c0", asked: ["Sam Example"], existing: true })
	);
	press();
	await settle();
	assert.deepEqual(JSON.parse(JSON.stringify(events.slice(2))), [
		["alert", "Already asked Sam Example in this comment"],
		["scrolled", "comment-c0", "center"],
		["highlight", "comment-c0"],
	]);
});
