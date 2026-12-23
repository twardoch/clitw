// this_file: src/clitwy/gui/static/app.js
const preview = document.querySelector("dialog[data-preview]");
if (preview?.showModal) {
	preview.close();
	preview.showModal();
}
document.addEventListener("submit", (event) => {
	const prompt = event.target.dataset.confirm;
	if (prompt && !confirm(prompt)) event.preventDefault();
});

// htmx loads after the search box appears. Search for text typed before it was ready.
document.addEventListener(
	"htmx:load",
	() => {
		const search = document.querySelector('form[role="search"] [name="q"]');
		if (search && search.value !== search.defaultValue)
			search.form.requestSubmit();
	},
	{ once: true },
);

const copy = document.querySelector("#copy");
if (copy && navigator.clipboard) {
	copy.hidden = false;
	copy.addEventListener("click", async () => {
		const status = document.querySelector("#copy-status");
		try {
			await navigator.clipboard.writeText(
				document.querySelector("#command").textContent,
			);
			status.textContent = "Copied";
		} catch {
			status.textContent =
				"Clipboard unavailable. Select the command to copy it.";
		}
	});
}

const log = document.querySelector("#job-log[data-stream]");
if (log) {
	const stream = new EventSource(log.dataset.stream);
	const status = document.querySelector("#job-status");
	let seen = Number(log.dataset.count);
	stream.onmessage = (event) => {
		const data = JSON.parse(event.data);
		if (Number(event.lastEventId) > seen) {
			seen = Number(event.lastEventId);
			log.append(data.message + "\n");
			log.scrollTop = log.scrollHeight;
		}
		const done = data.kind === "result";
		status.textContent = done ? data.state : "running";
		const selected = document.querySelector("#selected-status");
		if (selected) selected.textContent = status.textContent;
		if (done) {
			stream.close();
			document.querySelector("#cancel").remove();
		}
	};
	stream.onerror = () => {
		status.textContent =
			stream.readyState === EventSource.CLOSED
				? "Connection lost. Reload to check status."
				: "Reconnecting…";
	};
}
