// Run with: node opero/tests/opero_site_deploy_center_client.test.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const SCRIPTS = [
	"../public/js/opero_site_deploy_history.js",
	"../public/js/opero_site_deploy_center.js",
];

// Chainable stand-in for the jQuery calls the scripts make on a wrapper.
const noop = new Proxy(function () {}, {
	get: (_target, key) => (key === "toArray" ? () => [] : noop),
	apply: () => noop,
});

function loadDeployCenter(frappeOverrides = {}) {
	const context = {};
	const frappe = {
		ui: { form: { on: (_doctype, handlers) => (context.events = handlers) } },
		utils: { escape_html: (value) => String(value || "") },
		datetime: { comment_when: (value) => `when:${value}` },
		user_info: () => ({ fullname: "Lena Hart" }),
		...frappeOverrides,
	};
	Object.assign(context, {
		frappe,
		$: () => noop,
		__: (text, values = []) =>
			values.reduce((result, value, index) => result.replace(`{${index}}`, value), text),
		setTimeout: (fn, ms) =>
			(context.timers = (context.timers || []).concat([{ fn, ms }])).length,
		clearTimeout: () => {},
	});
	vm.createContext(context);
	for (const script of SCRIPTS) {
		vm.runInContext(fs.readFileSync(path.join(__dirname, script), "utf8"), context);
	}
	return context;
}

function historyForm(rows, { write = true } = {}) {
	const out = { html: "", intro: [] };
	const frm = {
		doc: { deploy_log: rows },
		disable_save() {},
		has_perm: () => write,
		set_intro: (html, color) => out.intro.push([html, color]),
		get_field: () => ({ $wrapper: { html: (value) => (out.html = value), find: () => noop } }),
	};
	return { frm, out };
}

function pendingForm(files, selected = []) {
	let html = "";
	const frm = {
		page: {},
		_opero_selected: new Set(selected),
		get_field: () => ({ $wrapper: { html: (value) => (html = value), find: () => noop } }),
	};
	return { frm, files, html: () => html };
}

const DEPLOY = {
	deployed_on: "2026-09-18 14:00:00",
	deployed_by: "lena@example.com",
	file_count: 2,
	sha: "1234567890",
	commit_url: "https://example.com/commit/1234567890",
	build_url: "https://example.com/run/1",
};

test("recent deploys display a relative timestamp", () => {
	const context = loadDeployCenter();
	const { frm, out } = historyForm([{ ...DEPLOY, website_status: "Live" }], { write: false });

	context.events.refresh(frm);

	assert.match(out.html, /when:2026-09-18 14:00:00/);
	assert.match(out.html, /Lena Hart · 2 files/);
});

test("the intro shows what the website shows now, or that the last deploy failed", () => {
	const context = loadDeployCenter();
	const live = historyForm([
		{ ...DEPLOY, website_status: "Building", sha: "abc" },
		{ ...DEPLOY, website_status: "Live" },
	]);
	context.renderHistory(live.frm);
	assert.match(
		live.out.intro[0][0],
		/^Website now: .*commit 1234567.* · a newer deploy is building$/
	);
	assert.equal(live.out.intro[0][1], "green");

	const failed = historyForm([{ ...DEPLOY, website_status: "Failed" }]);
	context.renderHistory(failed.frm);
	assert.match(failed.out.intro[0][0], /did not reach the website/);
	assert.equal(failed.out.intro[0][1], "red");
});

test("only failed deploys offer Rebuild, and only to people who can deploy", () => {
	const context = loadDeployCenter();
	const rows = [
		{ ...DEPLOY, website_status: "Failed", sha: "bad" },
		{ ...DEPLOY, website_status: "Live", sha: "good" },
	];

	const writer = historyForm(rows);
	context.renderHistory(writer.frm);
	assert.equal((writer.out.html.match(/opero-history-rebuild/g) || []).length, 1);
	assert.match(writer.out.html, /data-sha="bad">Rebuild/);

	const reader = historyForm(rows, { write: false });
	context.renderHistory(reader.frm);
	assert.doesNotMatch(reader.out.html, /Rebuild/);
});

test("Rebuild asks first, then marks the deploy Building and checks again later", () => {
	const calls = [];
	const context = loadDeployCenter({
		confirm: (message, yes) => yes(),
		call: (options) => {
			calls.push(options);
			options.callback({
				message: { website_status: "Building", build_url: "https://example.com/run/2" },
			});
		},
	});
	const { frm, out } = historyForm([{ ...DEPLOY, website_status: "Failed", sha: "bad" }]);

	context.rebuildDeploy(frm, "bad");

	assert.equal(calls[0].method, "opero.opero_site.build_status.rebuild_deploy");
	assert.equal(calls[0].args.sha, "bad");
	assert.equal(frm.doc.deploy_log[0].website_status, "Building");
	assert.equal(frm.doc.deploy_log[0].build_url, "https://example.com/run/2");
	assert.match(out.html, /indicator-pill orange/);
	assert.equal(context.timers.at(-1).ms, 30000);
});

test("history is polled only while a deploy is building", () => {
	const context = loadDeployCenter();
	context.renderHistory(historyForm([{ ...DEPLOY, website_status: "Live" }]).frm);
	assert.equal(context.timers, undefined);
	context.renderHistory(historyForm([{ ...DEPLOY, website_status: "Building" }]).frm);
	assert.equal(context.timers.length, 1);
});

test("only website content files offer Load from website", () => {
	const { pendingRowHtml } = loadDeployCenter();

	assert.match(
		pendingRowHtml({
			action: "update",
			path: "content/privacy/privacy.md",
			title: "Privacy policy",
		}),
		/class="small opero-pending-load" data-path="content\/privacy\/privacy.md"/
	);
	assert.doesNotMatch(
		pendingRowHtml({ action: "update", path: "media/homepage/hero.jpg", title: "hero.jpg" }),
		/opero-pending-load/
	);
});

test("pending rows show their record's website status and a Show changes link", () => {
	const { pendingRowHtml } = loadDeployCenter();
	const html = pendingRowHtml({
		action: "update",
		path: "content/publications/guide.md",
		title: "Field guide",
		website_status: "To publish",
		doctype: "Publication",
		docname: "PUB-00001",
	});

	assert.match(
		html,
		/<span class="indicator-pill blue">To publish<\/span> <strong>Field guide<\/strong>/
	);
	assert.match(
		html,
		/class="opero-pending-diff" data-path="content\/publications\/guide.md">Show changes/
	);
	assert.match(html, /data-doctype="Publication" data-docname="PUB-00001">Open record/);
});

test("loading one file removes only that row", () => {
	const calls = [];
	const alerts = [];
	const context = loadDeployCenter({
		confirm: (message, yes) => yes(),
		call: (options) => {
			calls.push(options);
			options.callback({ message: { message: "Loaded Privacy policy from the website." } });
		},
		show_alert: (options) => alerts.push(options),
	});
	const form = pendingForm([]);
	form.frm._opero_pending_files = [
		{ action: "update", path: "content/privacy/privacy.md", title: "Privacy policy" },
		{ action: "update", path: "content/team/anita.md", title: "Anita", group: "Team" },
	];

	context.loadFileFromWebsite(form.frm, "content/privacy/privacy.md", "Privacy policy");

	assert.equal(calls[0].method, "opero.opero_site.load.load_file_from_website");
	assert.equal(calls[0].args.path, "content/privacy/privacy.md");
	assert.equal(
		form.frm._opero_pending_files.map((row) => row.path).join(),
		"content/team/anita.md"
	);
	assert.doesNotMatch(form.html(), /Privacy policy/);
	assert.match(form.html(), /Anita/);
	assert.equal(alerts[0].message, "Loaded Privacy policy from the website.");
});

test("pending rows start unchecked and keep a selection that is still pending", () => {
	const { renderPending } = loadDeployCenter();
	const rows = [
		{
			action: "update",
			path: "content/publications/finished.md",
			title: "Finished",
			group: "Publications",
		},
		{
			action: "update",
			path: "content/publications/trainee.md",
			title: "Trainee",
			group: "Publications",
		},
	];
	const form = pendingForm(rows, [
		"content/publications/finished.md",
		"content/publications/gone.md",
	]);

	renderPending(form.frm, form.frm.get_field().$wrapper, { files: rows });

	assert.match(form.html(), /data-path="content\/publications\/finished.md" checked>/);
	assert.match(
		form.html(),
		/class="opero-pending-select" data-path="content\/publications\/trainee.md">/
	);
	assert.deepEqual([...form.frm._opero_selected], ["content/publications/finished.md"]);
});

test("groups follow the page order and collapsed groups stay collapsed", () => {
	const { renderPending } = loadDeployCenter();
	const rows = [
		{ action: "update", path: "content/team/a.md", title: "A", group: "Team" },
		{ action: "update", path: "content/partners/p.md", title: "P", group: "Partners" },
		{
			action: "update",
			path: "content/homepage/home.md",
			title: "Home Page",
			group: "Site pages",
		},
	];
	const form = pendingForm(rows);
	form.frm._opero_collapsed = new Set(["Team"]);

	renderPending(form.frm, form.frm.get_field().$wrapper, { files: rows });

	const groups = [
		...form.html().matchAll(/opero-pending-group[^"]*" data-group="([^"]+)"/g),
	].map((match) => match[1]);
	assert.deepEqual(groups, ["Site pages", "Team", "Partners"]);
	assert.match(form.html(), /opero-pending-group is-collapsed" data-group="Team"/);
});

test("the filter matches status, and search matches title or file", () => {
	const { rowMatches } = loadDeployCenter();
	const row = {
		website_status: "To update",
		title: "Annual report",
		path: "content/publications/annual.md",
	};

	assert.equal(rowMatches(row, "", ""), true);
	assert.equal(rowMatches(row, "To update", "REPORT"), true);
	assert.equal(rowMatches(row, "To update", "annual.md"), true);
	assert.equal(rowMatches(row, "To publish", ""), false);
	assert.equal(rowMatches(row, "", "brochure"), false);
});

test("the deploy bar summarises the selection", () => {
	const { selectionSummary } = loadDeployCenter();
	const files = [
		{ action: "update", path: "a" },
		{ action: "update", path: "b" },
		{ action: "delete", path: "c" },
	];

	assert.equal(selectionSummary(files, new Set()), "");
	assert.equal(
		selectionSummary(files, new Set(["a", "b", "c"])),
		"3 selected · 2 updates, 1 removal"
	);
	assert.equal(selectionSummary(files, new Set(["c"])), "1 selected · 1 removal");
});

test("Deploy selected asks for a selection before calling the server", () => {
	const calls = [];
	const messages = [];
	const context = loadDeployCenter({
		call: (options) => calls.push(options),
		msgprint: (text) => messages.push(text),
	});

	context.reviewSelectedDeploy({ _opero_selected: new Set() });

	assert.equal(calls.length, 0);
	assert.match(messages[0], /Select the changes to deploy/);
});

test("Deploy selected confirms a short summary and deploys exactly the server's paths", () => {
	const calls = [];
	const confirms = [];
	const context = loadDeployCenter({
		call: (options) => {
			calls.push(options);
			if (options.method.endsWith("preview_selected_deploy")) {
				options.callback({
					message: {
						paths: ["content/partners/new.md", "content/partners/old.md"],
						files: [
							{
								action: "update",
								path: "content/partners/new.md",
								title: "New Name",
							},
							{
								action: "delete",
								path: "content/partners/old.md",
								title: "Old Name",
							},
						],
					},
				});
			}
		},
		confirm: (message, yes) => {
			confirms.push(message);
			yes();
		},
	});
	const form = pendingForm([], ["content/partners/new.md"]);

	context.reviewSelectedDeploy(form.frm);

	assert.deepEqual([...calls[0].args.paths], ["content/partners/new.md"]);
	assert.equal(
		confirms[0],
		"Deploy 1 update, 1 removal to the website? Unselected changes stay queued. This includes 1 file a rename left behind."
	);
	assert.equal(calls[1].method, "opero.opero_site.publish.deploy_selected");
	assert.deepEqual(calls[1].args.paths, ["content/partners/new.md", "content/partners/old.md"]);
});
