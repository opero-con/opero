// Run with: node --test opero/tests/opero_site_publish_status_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

function loadPublishStatus(
	status,
	{ canDeploy = true, publisher = false, publicationWrite = true } = {}
) {
	const handlers = new Map();
	const singleValueCalls = [];
	const frappe = {
		db: {
			get_single_value: async (...args) => {
				singleValueCalls.push(args);
				return status;
			},
		},
		get_indicator() {},
		listview_settings: {},
		user_roles: publisher ? ["Blogger"] : [],
		model: {
			can_write: (doctype) =>
				(canDeploy && doctype === "Site Settings") ||
				(publisher && publicationWrite && doctype === "Publication"),
			can_read: () => canDeploy,
		},
		provide() {},
		ui: { form: { on: (doctype, events) => handlers.set(doctype, events) } },
		utils: {
			escape_html: (text) => String(text).replace(/</g, "&lt;").replace(/>/g, "&gt;"),
			get_form_link: () => '<a href="/app/deploy-center">Deploy Center</a>',
		},
	};
	const context = {
		cint: Number,
		document: {},
		frappe,
		window: {},
		$: () => ({ on() {} }),
		__: (text, values = []) =>
			values.reduce((result, value, index) => result.replace(`{${index}}`, value), text),
	};
	vm.createContext(context);
	vm.runInContext(
		fs.readFileSync(path.join(__dirname, "../public/js/opero_site_publish_status.js"), "utf8"),
		context
	);
	return { context, handlers, singleValueCalls };
}

function makeForm(doctype, doc = {}) {
	const messages = [];
	const buttons = [];
	return {
		frm: {
			doctype,
			doc,
			add_custom_button: (label) => buttons.push(label),
			is_dirty: () => false,
			is_new: () => false,
			layout: { show_message: (...args) => messages.push(args) },
		},
		buttons,
		messages,
	};
}

test("every homepage section displays the shared Home Page deploy ribbon", async () => {
	const { handlers, singleValueCalls } = loadPublishStatus("To update");
	const sections = ["Hero", "About", "Our Work", "Impact"];

	for (const doctype of sections) {
		const { frm, messages } = makeForm(doctype);
		await handlers.get(doctype).refresh(frm);

		assert.equal(messages.length, 2);
		assert.match(messages[1][0], /Deploy to publish this on the website/);
		assert.equal(messages[1][1], "blue");
		assert.doesNotMatch(messages[1][0], /Deploy Center|<a\b/);
	}
	assert.deepEqual(
		singleValueCalls,
		sections.map(() => ["Home Page", "status"])
	);
});

test("every site DocType displays its own pending ribbon", async () => {
	const { handlers } = loadPublishStatus("Published");
	const doctypes = [
		["Publication", { status: "To publish" }, /Deploy to publish this on the website/, "blue"],
		[
			"Employee",
			{ website_status: "To update" },
			/Deploy to publish this on the website/,
			"blue",
		],
		[
			"Stakeholder",
			{ website_listings: [{ section: "Enterprises", website_status: "To publish" }] },
			/Deploy to publish this on the website/,
			"blue",
		],
		[
			"Stakeholder",
			{
				website_listings: [
					{ section: "Enterprises", website_status: "Published" },
					{ section: "Partners", website_status: "To unpublish" },
				],
			},
			/Will be removed/,
			"orange",
		],
		["Home Page", { status: "To update" }, /Deploy to publish this on the website/, "blue"],
		[
			"Privacy policy",
			{ status: "To update" },
			/Deploy to publish this on the website/,
			"blue",
		],
		[
			"Site Settings",
			{ status: "To update" },
			/Deploy to publish this on the website/,
			"blue",
		],
	];

	for (const [doctype, doc, text, color] of doctypes) {
		const { frm, messages } = makeForm(doctype, doc);
		await handlers.get(doctype).refresh(frm);

		assert.equal(messages.length, 2);
		assert.match(messages[1][0], text);
		assert.equal(messages[1][1], color);
	}
});

test("Draft and Published show no ribbon", async () => {
	const { handlers } = loadPublishStatus("Published");
	for (const status of ["Draft", "Published"]) {
		const { frm, messages } = makeForm("Publication", { status });
		await handlers.get("Publication").refresh(frm);
		assert.equal(messages.length, 1);
	}
});

test("the Publish box follows the status rules", () => {
	const { context } = loadPublishStatus("Published");
	const cases = [
		[1, "Draft", "To publish"],
		[1, "To publish", "To publish"],
		[1, "Published", "To update"],
		[1, "To update", "To update"],
		[1, "To unpublish", "To update"],
		[0, "Draft", "Draft"],
		[0, "To publish", "Draft"],
		[0, "Published", "To unpublish"],
		[0, "To update", "To unpublish"],
		[0, "To unpublish", "To unpublish"],
	];
	for (const [publish, saved, expected] of cases) {
		assert.equal(context.statusFromCheckbox(publish, saved), expected, `${publish} ${saved}`);
	}
});

test("status pills use the agreed colors", () => {
	const { context } = loadPublishStatus("Published");
	const colors = {
		Draft: "gray",
		"To publish": "blue",
		"To update": "blue",
		Published: "green",
		"To unpublish": "orange",
	};
	for (const [status, color] of Object.entries(colors)) {
		const [label, indicator] = context.getPublishStatusIndicator(
			{ website_status: status },
			"Employee"
		);
		assert.equal(label, status);
		assert.equal(indicator, color);
	}
});

test("queued site records offer a Deploy button to deployers", async () => {
	const { handlers } = loadPublishStatus("Published");
	for (const [doctype, doc] of [
		["Publication", { status: "To publish" }],
		[
			"Stakeholder",
			{ website_listings: [{ section: "Partners", website_status: "To unpublish" }] },
		],
		["Privacy policy", { status: "To update" }],
	]) {
		const { frm, buttons } = makeForm(doctype, doc);
		await handlers.get(doctype).refresh(frm);
		assert.deepEqual(buttons, ["Deploy"], doctype);
	}
});

test("Deploy is hidden when nothing is queued or the user cannot deploy", async () => {
	for (const [status, canDeploy] of [
		["Draft", true],
		["Published", true],
		["To publish", false],
	]) {
		const { handlers } = loadPublishStatus("Published", { canDeploy });
		const { frm, buttons } = makeForm("Publication", { status });
		await handlers.get("Publication").refresh(frm);
		assert.deepEqual(buttons, [], `${status} ${canDeploy}`);
	}
});

test("the deploy review lists each change and escapes paths", () => {
	const { context } = loadPublishStatus("Published");
	const message = context.deployReviewMessage([
		{ path: "content/partners/practica.md", action: "delete" },
		{ path: "content/partners/<b>.md", action: "update" },
	]);
	assert.match(message, /Other pending changes stay queued/);
	assert.match(message, /<li>Remove: content\/partners\/practica.md<\/li>/);
	assert.match(message, /<li>Update: content\/partners\/&lt;b&gt;.md<\/li>/);
	assert.match(context.deployReviewMessage([]), /already matches/);
});

test("publication publisher sees only publication deployment and no Deploy Center link", async () => {
	const { handlers } = loadPublishStatus("Published", { canDeploy: false, publisher: true });
	for (const [doctype, doc] of [
		["Publication", { status: "To publish" }],
		[
			"Stakeholder",
			{ website_listings: [{ section: "Partners", website_status: "To publish" }] },
		],
		["Privacy policy", { status: "To update" }],
	]) {
		const { frm, buttons, messages } = makeForm(doctype, doc);
		await handlers.get(doctype).refresh(frm);
		assert.deepEqual(buttons, doctype === "Publication" ? ["Deploy"] : []);
		assert.ok(messages.every((args) => !String(args[0]).includes("deploy-center")));
	}
});

test("publication publishing also requires publication write permission", async () => {
	const { handlers } = loadPublishStatus("Published", {
		canDeploy: false,
		publisher: true,
		publicationWrite: false,
	});
	const { frm, buttons } = makeForm("Publication", { status: "To publish" });
	await handlers.get("Publication").refresh(frm);
	assert.deepEqual(buttons, []);
});

test("ticking Publish on a stakeholder listing queues that listing from its saved status", async () => {
	const { context, handlers } = loadPublishStatus("Published");
	const listings = [
		{ name: "row-1", section: "Enterprises", website_status: "Published", show_on_website: 1 },
		{ name: "row-2", section: "Partners", website_status: "Draft", show_on_website: 0 },
	];
	const { frm, messages } = makeForm("Stakeholder", { website_listings: listings });
	frm.refresh_field = () => {};
	await handlers.get("Stakeholder").refresh(frm);
	context.locals = {
		"Stakeholder Website Listing": { "row-1": listings[0], "row-2": listings[1] },
	};

	listings[1].show_on_website = 1;
	handlers
		.get("Stakeholder Website Listing")
		.show_on_website(frm, "Stakeholder Website Listing", "row-2");
	assert.equal(listings[1].website_status, "To publish");
	assert.match(messages.at(-1)[0], /Deploy to publish this on the website/);

	listings[1].show_on_website = 0;
	handlers
		.get("Stakeholder Website Listing")
		.show_on_website(frm, "Stakeholder Website Listing", "row-2");
	assert.equal(listings[1].website_status, "Draft");

	listings[0].show_on_website = 0;
	handlers
		.get("Stakeholder Website Listing")
		.show_on_website(frm, "Stakeholder Website Listing", "row-1");
	assert.equal(listings[0].website_status, "To unpublish");
});
