// Deploy Center: what the website shows, the deploy history, and rebuilding a failed build.

const HISTORY_POLL_MS = 30000;
const HISTORY_SHOWN = 3;

function renderStatus(frm) {
	const wrap = frm.get_field("status_html").$wrapper;
	wrap.html(statusHtml(frm.doc.deploy_log || [], frm.has_perm("write")));
	wrap.find(".opero-status-rebuild").on("click", (e) => {
		e.preventDefault();
		rebuildDeploy(frm, $(e.currentTarget).data("sha"));
	});
}

function statusHtml(rows, canRebuild) {
	const latest = rows[0];
	if (!latest) {
		return statusBlock("gray", __("Nothing deployed from Desk yet"), [], "");
	}
	const when = frappe.datetime.comment_when(latest.deployed_on);
	if (latest.website_status === "Failed") {
		const sha = frappe.utils.escape_html(latest.sha || "");
		const rebuild =
			canRebuild && latest.sha
				? `<button class="btn btn-sm btn-default opero-status-rebuild" data-sha="${sha}">${__(
						"Rebuild"
				  )}</button>`
				: "";
		const reason = latest.failure_reason || __("The build log has the reason.");
		const lines = [frappe.utils.escape_html(reason), stillShowing(rows)];
		return statusBlock("red", __("Website build failed"), lines, rebuild + logLink(latest));
	}
	if (latest.website_status === "Building") {
		const lines = [`${__("Started {0}", [when])}${deployedBy(latest)}. ${stillShowing(rows)}`];
		return statusBlock("orange", __("Building"), lines, logLink(latest));
	}
	const lines = [
		`${__("Deployed {0}", [when])}${deployedBy(latest)} · ${fileCountLabel(
			latest.file_count
		)}`,
	];
	return statusBlock("green", __("Website up to date"), lines, logLink(latest));
}

function statusBlock(color, title, lines, actions) {
	const details = lines.map((line) => `<div class="opero-status__line">${line}</div>`).join("");
	return `<div class="opero-status">
		<div><span class="indicator ${color} opero-status__title">${title}</span>${details}</div>
		<div class="opero-status__actions">${actions}</div>
	</div>`;
}

function stillShowing(rows) {
	const live = rows.find((row) => row.website_status === "Live");
	if (!live) {
		return __("No deploy from Desk has reached the website yet.");
	}
	return __("The website still shows the deploy of {0}.", [
		frappe.datetime.str_to_user(live.deployed_on),
	]);
}

function renderHistory(frm) {
	const rows = frm.doc.deploy_log || [];
	const wrap = frm.get_field("history_html").$wrapper;
	scheduleHistoryPoll(frm, rows);
	if (!rows.length) {
		wrap.html("");
		return;
	}
	const shown = frm._opero_history_all ? rows : rows.slice(0, HISTORY_SHOWN);
	const hidden = rows.length - shown.length;
	const more = hidden
		? `<a href="#" class="opero-history-more">${__("Show {0} more", [hidden])}</a>`
		: "";
	wrap.html(
		`<table class="opero-history"><tbody>${shown
			.map(historyRowHtml)
			.join("")}</tbody></table>${more}`
	);
	wrap.find(".opero-history-more").on("click", (e) => {
		e.preventDefault();
		frm._opero_history_all = true;
		renderHistory(frm);
	});
}

function historyRowHtml(row) {
	const status = frappe.utils.escape_html(row.website_status || "");
	const who = frappe.utils.escape_html(deployedByLabel(row.deployed_by));
	return `<tr>
		<td class="opero-history__status is-${status.toLowerCase()}">${__(status)}</td>
		<td>${frappe.datetime.comment_when(row.deployed_on)}</td>
		<td>${who}</td>
		<td>${fileCountLabel(row.file_count)}</td>
		<td class="text-right">${logLink(row)}</td>
	</tr>`;
}

function fileCountLabel(count) {
	const total = Number(count || 0);
	return total === 1 ? __("1 file") : __("{0} files", [total]);
}

function deployedBy(row) {
	const who = deployedByLabel(row.deployed_by);
	return who ? ` ${__("by {0}", [frappe.utils.escape_html(who)])}` : "";
}

function deployedByLabel(user) {
	if (!user) {
		return "";
	}
	return (frappe.user_info(user) || {}).fullname || user;
}

function logLink(row) {
	const url = row.build_url || row.commit_url;
	if (!url) {
		return "";
	}
	const label = row.build_url ? __("Log") : __("Commit");
	return `<a href="${frappe.utils.escape_html(
		url
	)}" target="_blank" rel="noopener">${label} ↗</a>`;
}

function rebuildDeploy(frm, sha) {
	frappe.confirm(
		__(
			"Run the website build for this deploy again? The files are already on GitHub; only the build runs."
		),
		() =>
			frappe.call({
				method: "opero.opero_site.build_status.rebuild_deploy",
				args: { sha },
				freeze: true,
				freeze_message: __("Asking GitHub to rebuild the website..."),
				callback(r) {
					const result = r.message || {};
					for (const row of frm.doc.deploy_log || []) {
						if (row.sha === sha) {
							row.website_status = result.website_status;
							row.build_url = result.build_url || row.build_url;
							row.failure_reason = "";
						}
					}
					renderStatus(frm);
					renderHistory(frm);
				},
			})
	);
}

function scheduleHistoryPoll(frm, rows) {
	clearTimeout(frm._opero_history_timer);
	if (!rows.some((row) => row.website_status === "Building")) {
		return;
	}
	frm._opero_history_timer = setTimeout(() => refreshHistory(frm), HISTORY_POLL_MS);
}

function refreshHistory(frm) {
	if (frappe.get_route && frappe.get_route()[1] !== "Deploy Center") {
		return;
	}
	frappe.call({
		method: "frappe.client.get",
		args: { doctype: "Deploy Center", name: "Deploy Center" },
		callback(r) {
			frm.doc.deploy_log = (r.message || {}).deploy_log || [];
			renderStatus(frm);
			renderHistory(frm);
		},
	});
}
