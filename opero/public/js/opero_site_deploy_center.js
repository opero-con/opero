// Deploy Center: pending website changes, selection, and deploying the selected files.
// Deploy history and build status live in opero_site_deploy_history.js.
/* global renderHistory, commitLink */

frappe.ui.form.on("Deploy Center", {
	refresh(frm) {
		frm.disable_save();
		renderHistory(frm);
		bindPendingPush(frm);
		if (!frm.has_perm("write")) {
			return;
		}
		loadPending(frm);
		frm.page.set_primary_action(__("Deploy selected"), () => reviewSelectedDeploy(frm));
		frm.page.set_secondary_action(__("Refresh"), () => syncPending(frm), "refresh");
		frm.add_custom_button(__("Load all from website"), () => loadAllFromWebsite(frm));
	},
});

const PROGRESS_EVENT = "opero_site_progress";
const PENDING_EVENT = "opero_site_pending";
const GROUP_ORDER = ["Site pages", "Publications", "Team", "Enterprises", "Partners", "Other"];
const PUBLISH_STATUS_COLORS = {
	"To publish": "blue",
	"To update": "orange",
	"To unpublish": "red",
	Published: "green",
};
const STATUS_FILTERS = ["To publish", "To update", "To unpublish"];

function renderPending(frm, wrap, payload) {
	const files = (payload && payload.files) || [];
	const pending = new Set(files.map((row) => row.path));
	frm._opero_selected = new Set(
		[...(frm._opero_selected || [])].filter((path) => pending.has(path))
	);
	frm._opero_collapsed = frm._opero_collapsed || new Set();
	if (!files.length) {
		wrap.html(
			`<p class="text-muted">${frappe.utils.escape_html(
				payload.message || __("Nothing due.")
			)}</p>`
		);
		updateSelectionUi(frm, wrap, files);
		return;
	}
	wrap.html(
		`${pendingToolbarHtml(files.length)}${pendingGroupsHtml(frm, files)}${deployBarHtml()}`
	);
	bindPendingRowClicks(frm, wrap, files);
	updateSelectionUi(frm, wrap, files);
}

function pendingToolbarHtml(count) {
	const options = STATUS_FILTERS.map(
		(status) => `<option value="${status}">${__(status)}</option>`
	).join("");
	return `<div class="opero-pending-toolbar">
		<span class="opero-pending-toolbar__count">${
			count === 1 ? __("1 change") : __("{0} changes", [count])
		}</span>
		<select class="form-control input-xs opero-pending-filter"><option value="">${__(
			"All"
		)}</option>${options}</select>
		<input type="search" class="form-control input-xs opero-pending-search" placeholder="${__(
			"Search title or file"
		)}">
		<label class="opero-pending-toolbar__all"><input type="checkbox" class="opero-pending-select-all"> ${__(
			"Select all"
		)}</label>
	</div>`;
}

function pendingGroupsHtml(frm, files) {
	const groups = {};
	for (const row of files) {
		const group = row.group || "Other";
		(groups[group] = groups[group] || []).push(row);
	}
	const order = (name) =>
		GROUP_ORDER.includes(name) ? GROUP_ORDER.indexOf(name) : GROUP_ORDER.length;
	return Object.keys(groups)
		.sort((a, b) => order(a) - order(b))
		.map((name) => pendingGroupHtml(frm, name, groups[name]))
		.join("");
}

function pendingGroupHtml(frm, name, rows) {
	const group = frappe.utils.escape_html(name);
	const collapsed = frm._opero_collapsed.has(name) ? " is-collapsed" : "";
	const items = rows
		.slice()
		.sort((a, b) => (a.title || a.path).localeCompare(b.title || b.path))
		.map((row) => pendingRowHtml(row, frm._opero_selected.has(row.path)))
		.join("");
	return `<div class="opero-pending-group${collapsed}" data-group="${group}">
		<div class="opero-pending-group__head">
			<a href="#" class="opero-pending-toggle opero-pending-group__title">${frappe.utils.escape_html(
				__(name)
			)} (${rows.length})</a>
			<label class="small"><input type="checkbox" class="opero-pending-select-group" data-group="${group}"> ${__(
		"Select group"
	)}</label>
		</div>
		<ul>${items}</ul>
	</div>`;
}

function pendingRowHtml(row, isSelected = false) {
	const action = row.action === "delete" ? __("Remove") : __("Update");
	const title = frappe.utils.escape_html(row.title || row.path);
	const path = frappe.utils.escape_html(row.path);
	const status = frappe.utils.escape_html(row.website_status || "");
	const search = frappe.utils.escape_html(`${row.title || ""} ${row.path}`.toLowerCase());
	const checked = isSelected ? " checked" : "";
	const checkbox = `<input type="checkbox" class="opero-pending-select" data-path="${path}"${checked}>`;
	const links = [
		frappe.utils.escape_html(action),
		`<a href="#" class="opero-pending-diff" data-path="${path}">${__("Show changes")}</a>`,
	];
	const open = openRecordLink(row);
	if (open) {
		links.push(open);
	}
	if (row.path.startsWith("content/") && row.path.endsWith(".md")) {
		links.push(
			`<a href="#" class="small opero-pending-load" data-path="${path}" data-title="${title}">${__(
				"Load from website"
			)}</a>`
		);
	}
	return `<li class="opero-pending-row" data-status="${status}" data-search="${search}">
		<label class="opero-pending-row__main">${checkbox} ${publishStatusPill(
		row.website_status
	)} <strong>${title}</strong></label>
		<span class="opero-pending-row__path text-muted small">${path}</span>
		<div class="opero-pending-row__actions small text-muted">${links.join(" · ")}</div>
		<div class="opero-pending-row__diff" hidden></div>
	</li>`;
}

function publishStatusPill(status) {
	const color = PUBLISH_STATUS_COLORS[status];
	return color
		? `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(status))}</span>`
		: "";
}

function openRecordLink(row) {
	if (!row.doctype || (!row.is_single && !row.docname)) {
		return "";
	}
	const doctype = frappe.utils.escape_html(row.doctype);
	const docname = row.is_single
		? ""
		: ` data-docname="${frappe.utils.escape_html(row.docname)}"`;
	return `<a href="#" class="opero-pending-open" data-doctype="${doctype}"${docname}>${__(
		"Open record"
	)} ↗</a>`;
}

function deployBarHtml() {
	return `<div class="opero-deploy-bar" hidden>
		<span class="opero-deploy-bar__summary"></span>
		<button class="btn btn-xs btn-default opero-deploy-bar__clear">${__("Clear")}</button>
		<button class="btn btn-xs btn-primary opero-deploy-bar__deploy">${__("Review and deploy")}</button>
	</div>`;
}

function rowMatches(row, status, query) {
	if (status && row.website_status !== status) {
		return false;
	}
	const text = `${row.title || ""} ${row.path}`.toLowerCase();
	return !query || text.includes(query.toLowerCase());
}

function selectionSummary(files, selected) {
	const chosen = files.filter((row) => selected.has(row.path));
	if (!chosen.length) {
		return "";
	}
	const removals = chosen.filter((row) => row.action === "delete").length;
	return __("{0} selected · {1}", [
		chosen.length,
		changeCounts(chosen.length - removals, removals),
	]);
}

function changeCounts(updates, removals) {
	const parts = [];
	if (updates) {
		parts.push(updates === 1 ? __("1 update") : __("{0} updates", [updates]));
	}
	if (removals) {
		parts.push(removals === 1 ? __("1 removal") : __("{0} removals", [removals]));
	}
	return parts.join(", ");
}

function updateSelectionUi(frm, wrap, files) {
	const count = frm._opero_selected.size;
	if (frm.page && frm.page.set_primary_action && frm.has_perm && frm.has_perm("write")) {
		const label = count ? __("Deploy {0} selected", [count]) : __("Deploy selected");
		frm.page.set_primary_action(label, () => reviewSelectedDeploy(frm));
	}
	const bar = wrap.find(".opero-deploy-bar");
	bar.prop("hidden", !count);
	bar.find(".opero-deploy-bar__summary").text(selectionSummary(files, frm._opero_selected));
	wrap.find(".opero-pending-select").each((_index, el) => {
		el.checked = frm._opero_selected.has($(el).data("path"));
	});
	wrap.find(".opero-pending-select-group").each((_index, el) => {
		const boxes = $(el)
			.closest(".opero-pending-group")
			.find(".opero-pending-row:not(.is-hidden) .opero-pending-select");
		el.checked = boxes.length > 0 && boxes.toArray().every((box) => box.checked);
	});
}

function setSelected(frm, paths, selected) {
	for (const path of paths) {
		if (selected) {
			frm._opero_selected.add(path);
		} else {
			frm._opero_selected.delete(path);
		}
	}
}

function visiblePaths(scope) {
	return scope
		.find(".opero-pending-row:not(.is-hidden) .opero-pending-select")
		.toArray()
		.map((el) => $(el).data("path"));
}

function applyPendingFilter(wrap) {
	const status = wrap.find(".opero-pending-filter").val() || "";
	const query = (wrap.find(".opero-pending-search").val() || "").trim();
	wrap.find(".opero-pending-row").each((_index, el) => {
		const row = $(el);
		const matches = rowMatches(
			{ website_status: row.data("status"), title: row.data("search"), path: "" },
			status,
			query
		);
		row.toggleClass("is-hidden", !matches);
	});
	wrap.find(".opero-pending-group").each((_index, el) => {
		const group = $(el);
		group.toggleClass("is-hidden", !group.find(".opero-pending-row:not(.is-hidden)").length);
	});
}

function bindPendingRowClicks(frm, wrap, files) {
	const changed = () => updateSelectionUi(frm, wrap, files);
	wrap.find(".opero-pending-select").on("change", (e) => {
		setSelected(frm, [$(e.currentTarget).data("path")], e.currentTarget.checked);
		changed();
	});
	wrap.find(".opero-pending-select-group").on("change", (e) => {
		setSelected(
			frm,
			visiblePaths($(e.currentTarget).closest(".opero-pending-group")),
			e.currentTarget.checked
		);
		changed();
	});
	wrap.find(".opero-pending-select-all").on("change", (e) => {
		setSelected(frm, visiblePaths(wrap), e.currentTarget.checked);
		changed();
	});
	wrap.find(".opero-deploy-bar__clear").on("click", () => {
		frm._opero_selected = new Set();
		wrap.find(".opero-pending-select-all").prop("checked", false);
		changed();
	});
	wrap.find(".opero-deploy-bar__deploy").on("click", () => reviewSelectedDeploy(frm));
	wrap.find(".opero-pending-filter, .opero-pending-search").on("input change", () => {
		applyPendingFilter(wrap);
		changed();
	});
	wrap.find(".opero-pending-toggle").on("click", (e) => {
		e.preventDefault();
		const group = $(e.currentTarget).closest(".opero-pending-group");
		group.toggleClass("is-collapsed");
		setCollapsed(frm, group.data("group"), group.hasClass("is-collapsed"));
	});
	bindPendingLinks(frm, wrap);
}

function setCollapsed(frm, group, collapsed) {
	if (collapsed) {
		frm._opero_collapsed.add(group);
	} else {
		frm._opero_collapsed.delete(group);
	}
}

function bindPendingLinks(frm, wrap) {
	wrap.find(".opero-pending-diff").on("click", (e) => {
		e.preventDefault();
		const link = $(e.currentTarget);
		toggleInlineDiff(
			link.closest(".opero-pending-row").find(".opero-pending-row__diff"),
			link.data("path")
		);
	});
	wrap.find(".opero-pending-load").on("click", (e) => {
		e.preventDefault();
		const el = $(e.currentTarget);
		loadFileFromWebsite(frm, el.data("path"), el.data("title"));
	});
	wrap.find(".opero-pending-open").on("click", (e) => {
		e.preventDefault();
		const el = $(e.currentTarget);
		if (el.data("docname")) {
			frappe.set_route("Form", el.data("doctype"), el.data("docname"));
		} else {
			frappe.set_route("Form", el.data("doctype"));
		}
	});
}

function toggleInlineDiff(box, path) {
	if (!box.prop("hidden")) {
		box.prop("hidden", true);
		return;
	}
	box.prop("hidden", false).html(`<p class="text-muted">${__("Loading...")}</p>`);
	frappe.call({
		method: "opero.opero_site.publish.preview_content_diff",
		args: { path },
		callback(r) {
			box.html(renderDiffHtml(r.message || {}));
		},
		error() {
			box.html(`<p class="text-danger">${__("Could not load the diff.")}</p>`);
		},
	});
}

function setBusy(frm, busy) {
	frm._opero_busy = busy;
	if (frm.page.btn_primary) {
		frm.page.btn_primary.prop("disabled", busy);
	}
	if (frm.page.btn_secondary) {
		frm.page.btn_secondary.prop("disabled", busy);
	}
}

function showProgress(wrap, label) {
	wrap.html(`<div class="opero-deploy-progress">
		<div class="progress" style="height: 8px;">
			<div class="progress-bar progress-bar-striped progress-bar-animated" style="width: 100%;"></div>
		</div>
		<p class="text-muted opero-deploy-label" style="margin-top: 8px;">${frappe.utils.escape_html(
			label
		)}</p>
	</div>`);
}

function bindProgress(wrap) {
	if (!frappe.realtime || !frappe.realtime.on) {
		return () => {};
	}
	if (frappe.realtime.off) {
		frappe.realtime.off(PROGRESS_EVENT);
	}
	const handler = (data) => {
		const total = Number(data.total || 0);
		const done = Number(data.done || 0);
		const pct = total ? Math.max(4, Math.round((done / total) * 100)) : 100;
		const bar = wrap.find(".progress-bar");
		bar.removeClass("progress-bar-striped progress-bar-animated");
		bar.css("width", `${pct}%`);
		if (data.path) {
			wrap.find(".opero-deploy-label").text(data.path);
		}
	};
	frappe.realtime.on(PROGRESS_EVENT, handler);
	return () => {
		if (frappe.realtime.off) {
			frappe.realtime.off(PROGRESS_EVENT);
		}
	};
}

function diffLineClass(line) {
	if (line.startsWith("+")) {
		return "is-add";
	}
	if (line.startsWith("-")) {
		return "is-del";
	}
	if (line.startsWith("@@")) {
		return "is-hunk";
	}
	return "";
}

function renderDiffHtml(payload) {
	if (payload.is_binary) {
		return `<p class="text-muted">${__("Binary file changed; no text diff available.")}</p>`;
	}
	if (payload.is_new) {
		const lines = (payload.diff || [])
			.map(
				(line) =>
					`<div class="opero-diff__line is-add">+ ${frappe.utils.escape_html(
						line
					)}</div>`
			)
			.join("");
		return `<div class="opero-diff">${lines}</div>`;
	}
	if (payload.is_delete) {
		const lines = (payload.diff || [])
			.map(
				(line) =>
					`<div class="opero-diff__line is-del">- ${frappe.utils.escape_html(
						line
					)}</div>`
			)
			.join("");
		return `<div class="opero-diff">${lines}</div>`;
	}
	const lines = (payload.diff || []).filter(
		(line) => !line.startsWith("---") && !line.startsWith("+++")
	);
	if (!lines.length) {
		return `<p class="text-muted">${frappe.utils.escape_html(
			payload.message || __("No differences.")
		)}</p>`;
	}
	const rendered = lines
		.map(
			(line) =>
				`<div class="opero-diff__line ${diffLineClass(line)}">${frappe.utils.escape_html(
					line
				)}</div>`
		)
		.join("");
	return `<div class="opero-diff">${rendered}</div>`;
}

function bindPendingPush(frm) {
	if (!frappe.realtime || !frappe.realtime.on || frm._opero_pending_bound) {
		return;
	}
	frm._opero_pending_bound = true;
	frappe.realtime.on(PENDING_EVENT, (data) => {
		pushPending(frm, data);
	});
}

function pushPending(frm, data) {
	const incoming = (data && data.files) || [];
	if (!incoming.length) {
		return;
	}
	if (frm._opero_busy) {
		frm._opero_pending_queue = (frm._opero_pending_queue || []).concat(incoming);
		return;
	}
	applyPendingFiles(frm, incoming);
}

function applyPendingQueue(frm) {
	const queued = frm._opero_pending_queue || [];
	frm._opero_pending_queue = [];
	if (queued.length) {
		applyPendingFiles(frm, queued);
	}
}

function applyPendingFiles(frm, incoming) {
	const byPath = {};
	for (const row of frm._opero_pending_files || []) {
		byPath[row.path] = row;
	}
	for (const row of incoming) {
		if (row && row.path) {
			byPath[row.path] = row;
		}
	}
	const files = Object.keys(byPath)
		.sort()
		.map((path) => byPath[path]);
	frm._opero_pending_files = files;
	renderPending(frm, frm.get_field("pending_html").$wrapper, { files });
}

function loadPending(frm) {
	if (frm._opero_busy) {
		return;
	}
	const wrap = frm.get_field("pending_html").$wrapper;
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.preview_pending",
		callback(r) {
			setBusy(frm, false);
			const payload = r.message || {};
			frm._opero_pending_files = payload.files || [];
			renderPending(frm, wrap, payload);
			applyPendingQueue(frm);
		},
		error() {
			setBusy(frm, false);
			wrap.html(
				`<p class="text-danger">${__("Could not load pending website changes.")}</p>`
			);
			applyPendingQueue(frm);
		},
	});
}

function syncPending(frm) {
	if (frm._opero_busy) {
		return;
	}
	const wrap = frm.get_field("pending_html").$wrapper;
	showProgress(wrap, __("Checking the public site repository..."));
	const stop = bindProgress(wrap);
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.preview_deploy",
		callback(r) {
			stop();
			setBusy(frm, false);
			const payload = r.message || {};
			frm._opero_pending_files = payload.files || [];
			renderPending(frm, wrap, payload);
			applyPendingQueue(frm);
		},
		error() {
			stop();
			setBusy(frm, false);
			wrap.html(`<p class="text-danger">${__("Could not compare Desk with GitHub.")}</p>`);
			applyPendingQueue(frm);
		},
	});
}

function reviewSelectedDeploy(frm) {
	const paths = [...(frm._opero_selected || [])];
	if (frm._opero_busy) {
		return;
	}
	if (!paths.length) {
		frappe.msgprint(__("Select the changes to deploy."));
		return;
	}
	frappe.call({
		method: "opero.opero_site.publish.preview_selected_deploy",
		args: { paths },
		freeze: true,
		freeze_message: __("Checking the public site repository..."),
		callback(r) {
			const payload = r.message || {};
			frappe.confirm(selectedDeployMessage(payload.files || [], paths), () =>
				deploySelected(frm, payload.paths)
			);
		},
	});
}

function selectedDeployMessage(files, selectedPaths = []) {
	if (!files.length) {
		return __(
			"The website already matches the selected records. Deploying marks them up to date."
		);
	}
	const removals = files.filter((row) => row.action === "delete").length;
	const counts = changeCounts(files.length - removals, removals);
	let message = __("Deploy {0} to the website? Unselected changes stay queued.", [counts]);
	const selected = new Set(selectedPaths);
	const added = files.filter((row) => !selected.has(row.path)).length;
	if (selectedPaths.length && added) {
		message += ` ${
			added === 1
				? __("This includes 1 file a rename left behind.")
				: __("This includes {0} files a rename left behind.", [added])
		}`;
	}
	return message;
}

function deploySelected(frm, paths) {
	const wrap = frm.get_field("pending_html").$wrapper;
	showProgress(wrap, __("Deploying to the public site..."));
	const stop = bindProgress(wrap);
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.deploy_selected",
		args: { paths },
		callback(r) {
			stop();
			setBusy(frm, false);
			frm._opero_selected = new Set();
			const payload = r.message || {};
			if (payload.commit_url) {
				frappe.msgprint({
					title: __("Sent to website"),
					indicator: "green",
					message: `${commitLink(
						payload.commit_url,
						payload.sha
					)}<br>${frappe.utils.escape_html(
						__(
							"The website is building. Deploy Center shows when it is live, usually within a few minutes."
						)
					)}`,
				});
				frm.reload_doc();
				return;
			}
			frappe.msgprint(payload.message || __("No content changes."));
			loadPending(frm);
		},
		error() {
			stop();
			setBusy(frm, false);
			loadPending(frm);
		},
	});
}

function loadFileFromWebsite(frm, path, title) {
	if (frm._opero_busy) {
		return;
	}
	frappe.confirm(
		__(
			"Replace {0} in Desk with the version on the website? Desk changes to it that are not deployed are lost. Other pending changes stay.",
			[`<strong>${frappe.utils.escape_html(title || path)}</strong>`]
		),
		() => {
			setBusy(frm, true);
			frappe.call({
				method: "opero.opero_site.load.load_file_from_website",
				args: { path },
				freeze: true,
				freeze_message: __("Loading from the website..."),
				callback(r) {
					setBusy(frm, false);
					const files = (frm._opero_pending_files || []).filter(
						(row) => row.path !== path
					);
					frm._opero_pending_files = files;
					renderPending(frm, frm.get_field("pending_html").$wrapper, { files });
					frappe.show_alert({ message: (r.message || {}).message, indicator: "green" });
				},
				error() {
					setBusy(frm, false);
				},
			});
		}
	);
}

function loadAllFromWebsite(frm) {
	if (frm._opero_busy) {
		return;
	}
	frappe.confirm(
		__(
			"Load every changed file from the website? Desk changes that are not deployed are lost for each record the website changes. Extra personnel on this site are kept."
		),
		() => {
			setBusy(frm, true);
			frappe.call({
				method: "opero.opero_site.load.load_from_website",
				freeze: true,
				freeze_message: __("Loading from the website..."),
				callback(r) {
					setBusy(frm, false);
					frappe.msgprint((r.message || {}).message || __("Website content loaded."));
					loadPending(frm);
				},
				error() {
					setBusy(frm, false);
				},
			});
		}
	);
}
