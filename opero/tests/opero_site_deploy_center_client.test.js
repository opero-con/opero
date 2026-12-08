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
		datetime: {
			comment_when: (value) => `when:${value}`,
			str_to_user: (value) => `date:${value}`,
		},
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

function deployForm(rows, { write = true } = {}) {
	const html = {};
	const page = { menu: [], primary: [] };
	page.add_menu_item = (label) => page.menu.push(label);
	page.set_primary_action = (label) => page.primary.push(label);
	const frm = {
		doc: { deploy_log: rows },
		page,
		disable_save() {},
		has_perm: () => write,
		get_field: (name) => ({
			$wrapper: { html: (value) => (html[name] = value), find: () => noop },
		}),
	};
	return { frm, html, page };
}

const DEPLOY = {
	deployed_on: "2026-09-18 14:00:00",
	deployed_by: "lena@example.com",
	file_count: 2,
	sha: "1234567890",
	commit_url: "https://example.com/commit/1234567890",
	build_url: "https://example.com/run/1",
	website_status: "Live",
};

test("people who cannot deploy see status and history only", () => {
	const calls = [];
	const context = loadDeployCenter({ call: (options) => calls.push(options) });
	const { frm, html, page } = deployForm([DEPLOY], { write: false });

	context.events.refresh(frm);

	assert.match(html.status_html, /Website up to date/);
	assert.match(html.history_html, /when:2026-09-18 14:00:00/);
	assert.equal(calls.length, 0);
	assert.deepEqual(page.menu, []);
});

test("deployers get Deploy as the one button and the rare actions in the menu", () => {
	const context = loadDeployCenter({ call: () => {} });
	const { frm, page } = deployForm([DEPLOY]);

	context.events.refresh(frm);

	assert.deepEqual(page.primary, ["Deploy"]);
	assert.deepEqual(page.menu, ["Check GitHub again", "Load all from website"]);
});

test("a live website shows when and by whom it was deployed", () => {
	const { statusHtml } = loadDeployCenter();
	const html = statusHtml([DEPLOY], true);

	assert.match(html, /indicator green opero-status__title">Website up to date/);
	assert.match(html, /Deployed when:2026-09-18 14:00:00 by Lena Hart · 2 files/);
	assert.match(html, /href="https:\/\/example.com\/run\/1"[^>]*>Log ↗/);
	assert.doesNotMatch(html, /Rebuild/);
});

test("a failed build says why, what the website still shows, and offers Rebuild to deployers", () => {
	const { statusHtml } = loadDeployCenter();
	const rows = [
		{
			...DEPLOY,
			website_status: "Failed",
			sha: "bad",
			failure_reason: "API_TOKEN is not set for this repository.",
		},
		{ ...DEPLOY, deployed_on: "2026-11-04 10:26:00" },
	];

	const html = statusHtml(rows, true);
	assert.match(html, /Website build failed/);
	assert.match(html, /API_TOKEN is not set for this repository\./);
	assert.match(html, /The website still shows the deploy of date:2026-11-04 10:26:00\./);
	assert.match(
		html,
		/class="btn btn-sm btn-default opero-status-rebuild" data-sha="bad">Rebuild/
	);

	assert.doesNotMatch(statusHtml(rows, false), /Rebuild/);
	assert.match(
		statusHtml([{ ...rows[0], failure_reason: "" }], true),
		/The build log has the reason\./
	);
});

test("a running build says when it started and what the website shows meanwhile", () => {
	const { statusHtml } = loadDeployCenter();
	const html = statusHtml([{ ...DEPLOY, website_status: "Building" }], true);

	assert.match(html, /indicator orange opero-status__title">Building/);
	assert.match(
		html,
		/Started when:2026-09-18 14:00:00 by Lena Hart\. No deploy from Desk has reached the website yet\./
	);
});

test("history shows three deploys and offers the rest", () => {
	const context = loadDeployCenter();
	const rows = [1, 2, 3, 4, 5].map((day) => ({
		...DEPLOY,
		deployed_on: `2026-11-0${day} 10:00:00`,
	}));
	const { frm, html } = deployForm(rows);

	context.renderHistory(frm);

	assert.equal((html.history_html.match(/<tr>/g) || []).length, 3);
	assert.match(html.history_html, /Show 2 more/);
	frm._opero_history_all = true;
	context.renderHistory(frm);
	assert.equal((html.history_html.match(/<tr>/g) || []).length, 5);
	assert.doesNotMatch(html.history_html, /Show \d more/);
});

test("history is polled only while a deploy is building", () => {
	const context = loadDeployCenter();
	context.renderHistory(deployForm([DEPLOY]).frm);
	assert.equal(context.timers, undefined);
	context.renderHistory(deployForm([{ ...DEPLOY, website_status: "Building" }]).frm);
	assert.equal(context.timers[0].ms, 30000);
});

test("Rebuild asks first, then shows the deploy as Building", () => {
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
	const { frm, html } = deployForm([
		{ ...DEPLOY, website_status: "Failed", sha: "bad", failure_reason: "Broke." },
	]);

	context.rebuildDeploy(frm, "bad");

	assert.equal(calls[0].method, "opero.opero_site.build_status.rebuild_deploy");
	assert.equal(calls[0].args.sha, "bad");
	assert.equal(frm.doc.deploy_log[0].failure_reason, "");
	assert.match(html.status_html, /Building/);
	assert.match(html.status_html, /run\/2/);
});

test("each change reads as title, type and a plain verb", () => {
	const { changeRowHtml } = loadDeployCenter();
	const row = (fields) =>
		changeRowHtml({ action: "update", path: "content/publications/guide.md", ...fields });

	const publish = row({
		title: "Field guide",
		group: "Publications",
		website_status: "To publish",
		doctype: "Publication",
		docname: "PUB-00001",
	});
	assert.match(
		publish,
		/<td title="content\/publications\/guide.md"><a href="#" class="opero-pending-open" data-doctype="Publication" data-docname="PUB-00001">Field guide<\/a><\/td>/
	);
	assert.match(publish, /<td class="text-muted">Publication<\/td>\s*<td>Publish<\/td>/);
	assert.match(publish, /opero-pending-load/);

	assert.match(
		row({ group: "Team", website_status: "To unpublish" }),
		/Team member<\/td>\s*<td>Unpublish/
	);
	assert.match(
		row({ group: "Site pages", website_status: "To update" }),
		/Site page<\/td>\s*<td>Update/
	);
	const media = changeRowHtml({
		action: "delete",
		path: "media/team/old.jpg",
		title: "old.jpg",
		group: "Other",
	});
	assert.match(media, /File<\/td>\s*<td>Remove/);
	assert.doesNotMatch(media, /opero-pending-load/);
});

test("changes are listed by type, then title, and keep a selection that is still pending", () => {
	const { renderPending } = loadDeployCenter();
	const files = [
		{ action: "update", path: "content/team/b.md", title: "Bea", group: "Team" },
		{
			action: "update",
			path: "content/publications/z.md",
			title: "Zebra",
			group: "Publications",
		},
		{
			action: "update",
			path: "content/publications/a.md",
			title: "Aloe",
			group: "Publications",
		},
		{
			action: "update",
			path: "content/homepage/home.md",
			title: "Home Page",
			group: "Site pages",
		},
	];
	const { frm, html } = deployForm([]);
	frm._opero_selected = new Set(["content/team/b.md", "content/team/gone.md"]);

	renderPending(frm, frm.get_field("pending_html").$wrapper, { files });

	const titles = [...html.pending_html.matchAll(/<td title="[^"]+">([^<]+)</g)].map(
		(match) => match[1]
	);
	assert.deepEqual(titles, ["Home Page", "Aloe", "Zebra", "Bea"]);
	assert.match(html.pending_html, /data-path="content\/team\/b.md" checked>/);
	assert.deepEqual([...frm._opero_selected], ["content/team/b.md"]);
	assert.equal(frm.page.primary.at(-1), "Deploy 1");
	assert.doesNotMatch(html.pending_html, /opero-changes-search/);
});

test("search appears only for long lists", () => {
	const { renderPending } = loadDeployCenter();
	const files = Array.from({ length: 16 }, (_value, index) => ({
		action: "update",
		path: `content/publications/p${index}.md`,
		title: `P${index}`,
		group: "Publications",
	}));
	const { frm, html } = deployForm([]);

	renderPending(frm, frm.get_field("pending_html").$wrapper, { files });

	assert.match(html.pending_html, /opero-changes-search/);
});

test("an empty list says there is nothing to deploy", () => {
	const { renderPending } = loadDeployCenter();
	const { frm, html } = deployForm([]);

	renderPending(frm, frm.get_field("pending_html").$wrapper, { files: [] });

	assert.match(html.pending_html, /Nothing to deploy\./);
	assert.equal(frm.page.primary.at(-1), "Deploy");
});

test("Deploy asks for a ticked change before calling the server", () => {
	const calls = [];
	const messages = [];
	const context = loadDeployCenter({
		call: (options) => calls.push(options),
		msgprint: (text) => messages.push(text),
	});

	context.reviewSelectedDeploy({ _opero_selected: new Set() });

	assert.equal(calls.length, 0);
	assert.match(messages[0], /Tick the changes to deploy/);
});

test("the confirmation lists exactly what will happen and deploys the server's paths", () => {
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
								website_status: "To update",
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
	const { frm } = deployForm([]);
	frm._opero_selected = new Set(["content/partners/new.md"]);

	context.reviewSelectedDeploy(frm);

	assert.match(
		confirms[0],
		/<li>Update New Name<\/li><li>Remove Old Name <span class="text-muted">\(left by a rename\)<\/span><\/li>/
	);
	assert.match(confirms[0], /Unticked changes stay waiting\.$/);
	assert.equal(calls[1].method, "opero.opero_site.publish.deploy_selected");
	assert.deepEqual(calls[1].args.paths, ["content/partners/new.md", "content/partners/old.md"]);
});

test("long confirmations count each kind of change instead", () => {
	const { selectedDeployMessage } = loadDeployCenter();
	const files = Array.from({ length: 12 }, (_value, index) => ({
		action: index < 3 ? "delete" : "update",
		path: `content/team/p${index}.md`,
		website_status: index < 3 ? "" : "To publish",
	}));

	assert.match(selectedDeployMessage(files), /<li>Remove: 3<\/li><li>Publish: 9<\/li>/);
});

test("loading one file from the website removes only that row", () => {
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
	const { frm, html } = deployForm([]);
	frm._opero_pending_files = [
		{
			action: "update",
			path: "content/privacy/privacy.md",
			title: "Privacy policy",
			group: "Site pages",
		},
		{ action: "update", path: "content/team/anita.md", title: "Anita", group: "Team" },
	];

	context.loadFileFromWebsite(frm, "content/privacy/privacy.md", "Privacy policy");

	assert.equal(calls[0].method, "opero.opero_site.load.load_file_from_website");
	assert.equal(calls[0].args.path, "content/privacy/privacy.md");
	assert.equal(frm._opero_pending_files.map((row) => row.path).join(), "content/team/anita.md");
	assert.doesNotMatch(html.pending_html, /Privacy policy/);
	assert.match(html.pending_html, /Anita/);
	assert.equal(alerts[0].message, "Loaded Privacy policy from the website.");
});
