const $ = (id) => document.getElementById(id);

const state = {
  status: null,
  jobs: [],
  history: [],
  paused: false,
  probe: null,
  browserMode: "input",
  browserPath: "",
};

const formError = $("form-error");
const banner = $("banner");
const pill = $("ffmpeg-pill");

function selected(name) {
  const el = document.querySelector(`input[name="${name}"]:checked`);
  return el ? el.value : null;
}

function showError(message) {
  if (!message) {
    formError.classList.add("hidden");
    formError.textContent = "";
    return;
  }
  formError.textContent = message;
  formError.classList.remove("hidden");
}

function setBanner(message, isError) {
  if (!message) {
    banner.classList.add("hidden");
    banner.textContent = "";
    return;
  }
  banner.textContent = message;
  banner.classList.toggle("hidden", false);
  banner.style.background = isError ? "#241614" : "#14201a";
  banner.style.borderColor = isError ? "#5a332c" : "#2e4a3c";
  banner.style.color = isError ? "#f0c2ba" : "#d6f3e4";
}

function accessToken() {
  return new URLSearchParams(window.location.search).get("token") || "";
}

function withToken(url) {
  const token = accessToken();
  if (!token) return url;
  const join = url.includes("?") ? "&" : "?";
  return `${url}${join}token=${encodeURIComponent(token)}`;
}

async function api(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = accessToken();
  if (token) headers["X-Vid-Encoder-Token"] = token;
  const res = await fetch(withToken(url), {
    headers,
    ...options,
  });
  const text = await res.text();
  let data = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }
  if (!res.ok) {
    const detail = data.detail || data.message || res.statusText;
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = res.status;
    throw err;
  }
  return data;
}

function profilesFor(codec) {
  const profiles = (state.status && state.status.profiles && state.status.profiles[codec]) ||
    (codec === "hevc" ? ["main", "main10"] : ["baseline", "main", "high"]);
  return profiles;
}

function fillProfiles() {
  const defaults = (state.status && state.status.defaults) || {};
  const codec = selected("codec") || defaults.codec || "hevc";
  const select = $("profile");
  const current = select.value;
  const profiles = profilesFor(codec);
  const preferred = codec === "hevc" ? "main" : "high";
  select.innerHTML = profiles
    .map((p) => `<option value="${p}">${p}</option>`)
    .join("");
  select.value = profiles.includes(current) ? current : preferred;
}

function updateResMode() {
  const mode = selected("res_mode");
  $("res-pixels").classList.toggle("hidden", mode !== "pixels");
  $("res-factor").classList.toggle("hidden", mode !== "factor");
}

function updatePresetBlurb() {
  const defaults = (state.status && state.status.defaults) || {};
  const preset = selected("preset") || defaults.preset || "speed";
  const info =
    state.status && state.status.presets && state.status.presets[preset]
      ? state.status.presets[preset].blurb
      : "";
  $("preset-blurb").textContent = info;
}

function jobPayload() {
  const mode = selected("res_mode") || "original";
  const resolution = { mode };
  if (mode === "pixels") {
    const w = $("max-width").value;
    const h = $("max-height").value;
    if (w) resolution.max_width = Number(w);
    if (h) resolution.max_height = Number(h);
  }
  if (mode === "factor") {
    resolution.scale_factor = Number($("scale-factor").value || 0.5);
  }
  return {
    input_path: $("input-path").value.trim(),
    output_path: $("output-path").value.trim(),
    codec: selected("codec"),
    profile: $("profile").value,
    preset: selected("preset"),
    resolution,
  };
}

function formatBytes(n) {
  if (n == null || n === "") return "";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = Number(n);
  if (!Number.isFinite(v) || v < 0) v = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
}

function applyFormDefaults() {
  const defaults = (state.status && state.status.defaults) || { codec: "hevc", preset: "speed" };
  const codec = document.querySelector(`input[name="codec"][value="${defaults.codec || "hevc"}"]`);
  if (codec) codec.checked = true;
  const preset = document.querySelector(`input[name="preset"][value="${defaults.preset || "speed"}"]`);
  if (preset) preset.checked = true;
  fillProfiles();
  updatePresetBlurb();
}

function renderProbe(info) {
  const el = $("probe");
  if (!info) {
    el.classList.add("hidden");
    el.textContent = "";
    return;
  }
  const bits = [
    `${info.width}×${info.height}`,
    info.aspect,
    info.duration_label,
    info.video_codec,
    info.fps ? `${info.fps} fps` : null,
    info.has_audio ? `${info.audio_codec || "audio"}` : "no audio",
    formatBytes(info.size_bytes),
  ].filter(Boolean);
  el.textContent = bits.join(" · ");
  el.classList.remove("hidden");
}

let probeTimer = null;
async function probeInput() {
  const path = $("input-path").value.trim();
  if (!path.startsWith("/")) {
    state.probe = null;
    renderProbe(null);
    return;
  }
  try {
    const data = await api("/api/probe", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    state.probe = data.probe;
    renderProbe(data.probe);
    if (!$("output-path").value.trim() && data.suggested_output) {
      $("output-path").value = data.suggested_output;
    }
    showError("");
    previewCommand();
  } catch (err) {
    state.probe = null;
    renderProbe(null);
    showError(err.message);
  }
}

async function previewCommand() {
  const payload = jobPayload();
  if (!payload.input_path || !payload.output_path) return;
  try {
    const data = await api("/api/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    $("cmd-preview").textContent = data.cmd_str;
    if (data.output_path) $("output-path").value = data.output_path;
  } catch (err) {
    $("cmd-preview").textContent = err.message;
  }
}

async function loadStatus() {
  const data = await api("/api/status");
  state.status = data;
  if (data.error) {
    pill.textContent = "ffmpeg missing";
    pill.className = "pill bad";
    setBanner(data.error, true);
    $("queue-btn").disabled = true;
  } else {
    const ver = (data.ffmpeg && data.ffmpeg.version) || "ffmpeg ready";
    pill.textContent = ver.replace(/^ffmpeg version /i, "ffmpeg ");
    pill.className = "pill ok";
    setBanner("", false);
    $("queue-btn").disabled = false;
  }
  applyFormDefaults();
  renderShortcuts(data.shortcuts || []);
  const lan = $("lan-url");
  if (data.urls && data.urls.lan) {
    lan.href = data.urls.lan;
    lan.textContent = data.urls.lan;
    lan.classList.remove("hidden");
    lan.title = "Open this on other computers on your network";
  } else {
    lan.classList.add("hidden");
  }
}

function renderShortcuts(items) {
  const row = $("shortcut-row");
  row.innerHTML = items
    .map(
      (item) =>
        `<button type="button" class="btn ghost" data-jump="${item.path}">${item.name}</button>`
    )
    .join("");
}

function fileName(path) {
  const parts = path.replace(/\/+$/, "").split("/");
  return parts[parts.length - 1] || path;
}

function resolutionLabel(spec) {
  if (!spec || spec.mode === "original") return "original";
  if (spec.mode === "factor") return `×${spec.scale_factor}`;
  const w = spec.max_width ? `${spec.max_width}w` : "";
  const h = spec.max_height ? `${spec.max_height}h` : "";
  return ["max", w, h].filter(Boolean).join(" ");
}

function renderHistory() {
  const list = $("history");
  const empty = $("history-empty");
  if (!state.history.length) {
    list.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  list.innerHTML = state.history
    .map((item) => {
      const err = item.error ? `<div class="error">${escapeHtml(item.error)}</div>` : "";
      return `<li class="job">
        <div class="job-top">
          <div>
            <div class="job-title">${escapeHtml(item.input_name || fileName(item.input_path))} → ${escapeHtml(item.output_name || fileName(item.output_path) || "—")}</div>
            <div class="job-meta">${escapeHtml((item.codec || "").toUpperCase())} · ${escapeHtml(item.preset || "")} · ${escapeHtml(resolutionLabel(item.resolution))}</div>
          </div>
          <span class="badge ${item.status}">${item.status}</span>
        </div>
        <div class="history-stats">
          <div><span class="label">Original</span><span class="value">${escapeHtml(item.input_size_label || formatBytes(item.input_size_bytes) || "—")}</span></div>
          <div><span class="label">Output</span><span class="value">${escapeHtml(item.output_size_label || formatBytes(item.output_size_bytes) || "0 B")}</span></div>
          <div><span class="label">Convert time</span><span class="value">${escapeHtml(item.elapsed_label || "—")}</span></div>
        </div>
        ${err}
        <div class="job-foot">
          <span class="dim">${escapeHtml(item.finished_at ? item.finished_at.replace("T", " ").slice(0, 19) : "")}</span>
          <button type="button" class="btn ghost" data-history="${item.id}">Remove</button>
        </div>
      </li>`;
    })
    .join("");
}

function renderQueue() {
  const list = $("queue");
  const empty = $("queue-empty");
  $("pause-btn").textContent = state.paused ? "Resume" : "Pause queue";
  if (!state.jobs.length) {
    list.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  list.innerHTML = state.jobs
    .map((job) => {
      const pct = job.progress && job.progress.percent != null ? job.progress.percent : 0;
      const speed = (job.progress && job.progress.speed) || "";
      const time = (job.progress && job.progress.out_time) || "";
      const pos = job.queue_position ? ` · #${job.queue_position}` : "";
      const action =
        job.status === "running"
          ? `<button type="button" class="btn danger" data-job="${job.id}">Cancel</button>`
          : `<button type="button" class="btn ghost" data-job="${job.id}">Remove</button>`;
      const err = job.error ? `<div class="error">${escapeHtml(job.error)}</div>` : "";
      const cmd = (job.ffmpeg_cmd || []).join(" ");
      return `<li class="job">
        <div class="job-top">
          <div>
            <div class="job-title">${escapeHtml(fileName(job.input_path))} → ${escapeHtml(fileName(job.output_path))}</div>
            <div class="job-meta">${escapeHtml(job.codec.toUpperCase())} · ${escapeHtml(job.profile)} · ${escapeHtml(job.preset)}${pos}</div>
          </div>
          <span class="badge ${job.status}">${job.status}</span>
        </div>
        <div class="bar" aria-hidden="true"><span style="width:${job.status === "done" ? 100 : pct}%"></span></div>
        <div class="job-foot">
          <span>${job.status === "running" ? `${pct}% · ${escapeHtml(time || "00:00:00")} · ${escapeHtml(speed || "—")}` : job.status === "queued" ? "Waiting" : job.status}</span>
          ${action}
        </div>
        ${err}
        <details><summary>Command</summary><pre>${escapeHtml(cmd)}</pre></details>
      </li>`;
    })
    .join("");
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function applySnapshot(data) {
  if (data.jobs) state.jobs = data.jobs;
  if (data.history) {
    state.history = data.history;
    renderHistory();
  }
  if (typeof data.paused === "boolean") state.paused = data.paused;
  renderQueue();
}

function connectEvents() {
  const es = new EventSource(withToken("/api/events"));
  es.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "progress") {
      const job = state.jobs.find((item) => item.id === data.job_id);
      if (job) {
        job.progress = data.progress;
        job.status = data.status || job.status;
        renderQueue();
      }
      return;
    }
    if (data.items && data.type === "history") {
      state.history = data.items;
      renderHistory();
      return;
    }
    applySnapshot(data);
  };
  es.onerror = () => {
    setTimeout(() => {
      if (es.readyState === EventSource.CLOSED) connectEvents();
    }, 1500);
  };
}

function openModal(mode) {
  state.browserMode = mode;
  $("modal-title").textContent = mode === "input" ? "Choose input video" : "Choose output location";
  $("save-bar").classList.toggle("hidden", mode !== "output");
  $("modal").classList.remove("hidden");
  const start =
    mode === "input"
      ? parentPath($("input-path").value) || ""
      : parentPath($("output-path").value) || "";
  loadListing(start);
}

function closeModal() {
  $("modal").classList.add("hidden");
}

function parentPath(path) {
  if (!path) return "";
  const clean = path.replace(/\/+$/, "");
  const idx = clean.lastIndexOf("/");
  if (idx <= 0) return "";
  return clean.slice(0, idx);
}

async function loadListing(path) {
  state.browserPath = path || "";
  $("modal-path").textContent = path || "Shortcuts";
  const listing = $("listing");
  listing.innerHTML = `<div class="dim" style="padding:14px">Loading…</div>`;
  try {
    const data = await api(
      `/api/browse?path=${encodeURIComponent(path || "")}&videos_only=${
        state.browserMode === "input"
      }`
    );
    renderShortcuts(data.shortcuts || []);
    if (data.parent) {
      data.entries.unshift({
        name: "..",
        path: data.parent,
        type: "dir",
        is_video: false,
      });
    }
    if (!data.entries.length) {
      listing.innerHTML = `<div class="dim" style="padding:14px">Empty folder</div>`;
      return;
    }
    const note = data.truncated
      ? `<div class="dim" style="padding:10px 14px">Showing first ${data.entries.length} items. Paste a full path for a nested file.</div>`
      : "";
    listing.innerHTML = note + data.entries
      .map((entry) => {
        const kind = entry.type === "dir" ? "folder" : entry.is_video ? "video" : "file";
        const size = entry.size ? formatBytes(entry.size) : "";
        return `<button type="button" data-entry-path="${escapeHtml(entry.path)}" data-entry-type="${entry.type}">
          <span class="name"><span class="dim">${kind}</span> ${escapeHtml(entry.name.replace(/\/$/, ""))}</span>
          <span class="dim">${size}</span>
        </button>`;
      })
      .join("");
  } catch (err) {
    listing.innerHTML = `<div class="error" style="padding:14px">${escapeHtml(err.message)}</div>`;
  }
}

function choosePath(path, isDir) {
  if (state.browserMode === "input") {
    if (isDir) {
      loadListing(path);
      return;
    }
    $("input-path").value = path;
    closeModal();
    probeInput();
    return;
  }
  if (isDir) {
    loadListing(path);
    return;
  }
  $("output-path").value = path;
  closeModal();
  previewCommand();
}

async function pickNative(kind) {
  try {
    if (kind === "input") {
      const data = await api("/api/pick-file", { method: "POST", body: "{}" });
      $("input-path").value = data.path;
      await probeInput();
    } else {
      const fallback = fileName($("output-path").value) || "video_encoded.mp4";
      const data = await api("/api/pick-save", {
        method: "POST",
        body: JSON.stringify({ default_name: fallback }),
      });
      $("output-path").value = data.path;
      await previewCommand();
    }
  } catch (err) {
    if (err.status === 409) return;
    showError(err.message + " — use Browse or paste a path instead.");
  }
}

function bind() {
  document.querySelectorAll("input[name=codec]").forEach((el) =>
    el.addEventListener("change", () => {
      fillProfiles();
      previewCommand();
    })
  );
  document.querySelectorAll("input[name=preset]").forEach((el) =>
    el.addEventListener("change", () => {
      updatePresetBlurb();
      previewCommand();
    })
  );
  document.querySelectorAll("input[name=res_mode]").forEach((el) =>
    el.addEventListener("change", () => {
      updateResMode();
      previewCommand();
    })
  );
  ["profile", "max-width", "max-height", "scale-factor", "output-path"].forEach((id) => {
    $(id).addEventListener("change", previewCommand);
  });
  $("input-path").addEventListener("input", () => {
    clearTimeout(probeTimer);
    probeTimer = setTimeout(probeInput, 450);
  });

  document.querySelectorAll("[data-browse]").forEach((btn) =>
    btn.addEventListener("click", () => openModal(btn.dataset.browse))
  );
  document.querySelectorAll("[data-pick]").forEach((btn) =>
    btn.addEventListener("click", () => pickNative(btn.dataset.pick))
  );
  $("modal-close").addEventListener("click", closeModal);
  $("modal").addEventListener("click", (event) => {
    if (event.target === $("modal")) closeModal();
  });
  $("shortcut-row").addEventListener("click", (event) => {
    const btn = event.target.closest("[data-jump]");
    if (btn) loadListing(btn.dataset.jump);
  });
  document.querySelector("[data-shortcut]").addEventListener("click", () => loadListing(""));
  $("listing").addEventListener("click", (event) => {
    const btn = event.target.closest("[data-entry-path]");
    if (!btn) return;
    choosePath(btn.dataset.entryPath, btn.dataset.entryType === "dir");
  });
  $("use-folder").addEventListener("click", () => {
    const folder = state.browserPath;
    const name = $("save-name").value.trim() || "video_encoded.mp4";
    if (!folder) {
      showError("Pick a folder first");
      return;
    }
    const file = name.toLowerCase().endsWith(".mp4") ? name : `${name}.mp4`;
    $("output-path").value = `${folder.replace(/\/$/, "")}/${file}`;
    closeModal();
    previewCommand();
  });

  $("job-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    showError("");
    const payload = jobPayload();
    if (!payload.input_path || !payload.output_path) {
      showError("Input and output paths are required.");
      return;
    }
    try {
      await api("/api/jobs", { method: "POST", body: JSON.stringify(payload) });
    } catch (err) {
      showError(err.message);
    }
  });

  $("pause-btn").addEventListener("click", async () => {
    await api(state.paused ? "/api/queue/resume" : "/api/queue/pause", {
      method: "POST",
      body: "{}",
    });
  });
  $("clear-btn").addEventListener("click", async () => {
    await api("/api/queue/clear-finished", { method: "POST", body: "{}" });
  });
  $("queue").addEventListener("click", async (event) => {
    const btn = event.target.closest("[data-job]");
    if (!btn) return;
    try {
      await api(`/api/jobs/${btn.dataset.job}`, { method: "DELETE" });
    } catch (err) {
      showError(err.message);
    }
  });
  $("history").addEventListener("click", async (event) => {
    const btn = event.target.closest("[data-history]");
    if (!btn) return;
    try {
      await api(`/api/history/${btn.dataset.history}`, { method: "DELETE" });
      state.history = state.history.filter((item) => item.id !== btn.dataset.history);
      renderHistory();
    } catch (err) {
      showError(err.message);
    }
  });
  $("clear-history-btn").addEventListener("click", async () => {
    if (!window.confirm("Clear all conversion history?")) return;
    try {
      await api("/api/history", { method: "DELETE" });
      state.history = [];
      renderHistory();
    } catch (err) {
      showError(err.message);
    }
  });
}

async function boot() {
  bind();
  fillProfiles();
  updateResMode();
  updatePresetBlurb();
  try {
    await loadStatus();
    const snap = await api("/api/jobs");
    applySnapshot(snap);
    if (!snap.history) {
      const hist = await api("/api/history");
      state.history = hist.items || [];
      renderHistory();
    }
  } catch (err) {
    setBanner(err.message, true);
  }
  connectEvents();
}

boot();
