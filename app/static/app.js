const $ = (id) => document.getElementById(id);

const state = {
  status: null,
  jobs: [],
  history: [],
  paused: false,
  probe: null,
  eventSource: null,
  browserMode: "input",
  browserPath: "",
  browserEntries: [],
  browserParent: null,
  browserTruncated: false,
  browserSort: { key: "name", dir: "asc" },
  durationRequestId: 0,
  durationInFlight: new Set(),
  durationProbeBusy: false,
  durationNeedsRefresh: false,
  outputTiedToInput: "",
  outputUserEdited: false,
  sourceSize: null,
};

const DURATION_OVERSCAN = 30;
const DURATION_BATCH_LIMIT = 64;
let durationScrollTimer = null;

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

function updateResMode() {
  const mode = selected("res_mode");
  $("res-pixels").classList.toggle("hidden", mode !== "pixels");
  $("res-factor").classList.toggle("hidden", mode !== "factor");
  updateScaleRatio();
}

function selectedCodecChoice() {
  const id = selected("codec");
  const codecs = (state.status && state.status.codecs) || [];
  return codecs.find((item) => item.id === id) || null;
}

function updateCodecDisclaimer() {
  const el = $("codec-disclaimer");
  if (!el) return;
  const choice = selectedCodecChoice();
  const text = (choice && choice.disclaimer) || "";
  el.textContent = text;
  el.classList.toggle("hidden", !text);
}

function updatePresetBlurb() {
  const defaults = (state.status && state.status.defaults) || {};
  const preset = selected("preset") || defaults.preset || "speed";
  const choice = selectedCodecChoice();
  const family = choice && choice.family;
  const familyPresets =
    state.status && state.status.presets_by_family && family
      ? state.status.presets_by_family[family]
      : null;
  const info =
    (familyPresets && familyPresets[preset] && familyPresets[preset].blurb) ||
    (state.status && state.status.presets && state.status.presets[preset]
      ? state.status.presets[preset].blurb
      : "");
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
    preset: selected("preset"),
    resolution,
  };
}

function isAbsolutePath(path) {
  if (!path) return false;
  if (path.startsWith("/")) return true;
  return /^[A-Za-z]:[\\/]/.test(path);
}

function pathSep(path) {
  if (path && (path.includes("\\") || /^[A-Za-z]:/.test(path))) return "\\";
  return "/";
}

function joinPath(folder, name) {
  if (!folder) return name;
  const sep = pathSep(folder);
  return `${folder.replace(/[\\/]+$/, "")}${sep}${name}`;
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

function renderCodecChoices(codecs, defaultId) {
  const row = $("codec-row");
  if (!row) return;
  const list = codecs && codecs.length ? codecs : [];
  if (!list.length) {
    row.innerHTML = `<span class="dim">No encoders available</span>`;
    updateCodecDisclaimer();
    return;
  }
  const preferred = defaultId && list.some((c) => c.id === defaultId) ? defaultId : list[0].id;
  row.innerHTML = list
    .map((choice) => {
      const checked = choice.id === preferred ? " checked" : "";
      const soft = choice.hardware ? "" : " soft";
      return `<label class="seg-opt${soft}">
        <input type="radio" name="codec" value="${escapeHtml(choice.id)}"${checked} />
        <span>${escapeHtml(choice.label)}</span>
      </label>`;
    })
    .join("");
  row.querySelectorAll('input[name="codec"]').forEach((el) =>
    el.addEventListener("change", () => {
      updateCodecDisclaimer();
      updatePresetBlurb();
      previewCommand();
    })
  );
  updateCodecDisclaimer();
}

function applyFormDefaults() {
  const defaults = (state.status && state.status.defaults) || { codec: "hevc", preset: "speed" };
  renderCodecChoices((state.status && state.status.codecs) || [], defaults.codec);
  const preset = document.querySelector(`input[name="preset"][value="${defaults.preset || "speed"}"]`);
  if (preset) preset.checked = true;
  updatePresetBlurb();
  updateCodecDisclaimer();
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
  if (!isAbsolutePath(path)) {
    state.probe = null;
    state.sourceSize = null;
    renderProbe(null);
    updateScaleRatio();
    return;
  }
  refreshOutputFromInput(path);
  try {
    const data = await api("/api/probe", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    state.probe = data.probe;
    if (data.probe && data.probe.width && data.probe.height) {
      state.sourceSize = { w: data.probe.width, h: data.probe.height };
    }
    renderProbe(data.probe);
    showError("");
    updateScaleRatio();
    previewCommand();
  } catch (err) {
    state.probe = null;
    renderProbe(null);
    updateScaleRatio();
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
  const brand = $("brand-sub");
  if (brand) {
    const backend = data.backend_label || "local";
    brand.textContent = `${backend} encode · MP4 · audio copy`;
  }
  const hint = $("host-hint");
  if (hint) {
    const host =
      data.platform === "windows"
        ? "this Windows PC"
        : data.platform === "macos"
          ? "this Mac"
          : "the host machine";
    hint.textContent = `On other computers use Browse or paste a path. Open… / Save… only work on ${host}.`;
  }
  const hasCodecs = Array.isArray(data.codecs) && data.codecs.length > 0;
  if (data.error || !hasCodecs) {
    pill.textContent = data.ffmpeg && data.ffmpeg.found ? "no encoders" : "ffmpeg missing";
    pill.className = "pill bad";
    setBanner(data.error || "No usable encoders found.", true);
    $("queue-btn").disabled = true;
  } else {
    const ver = (data.ffmpeg && data.ffmpeg.version) || "ffmpeg ready";
    const backend = data.backend_label ? ` · ${data.backend_label}` : "";
    pill.textContent = ver.replace(/^ffmpeg version /i, "ffmpeg ") + backend;
    pill.className = "pill ok";
    setBanner("", false);
    $("queue-btn").disabled = false;
  }
  applyFormDefaults();
  renderShortcuts(data.shortcuts || []);
  renderNetworkSettings(data);
}

function renderNetworkSettings(data) {
  const settings = (data && data.settings) || {};
  const lanEnabled = $("lan-enabled");
  const portInput = $("listen-port");
  if (lanEnabled) lanEnabled.checked = Boolean(settings.lan);
  if (portInput && settings.port != null) portInput.value = String(settings.port);

  const restart = $("net-restart");
  if (restart) {
    if (data.rebinding) {
      restart.textContent = "Applying network settings…";
      restart.classList.remove("hidden");
    } else if (data.restart_required) {
      restart.textContent = "Quit and reopen the app to apply network settings.";
      restart.classList.remove("hidden");
    } else {
      restart.textContent = "";
      restart.classList.add("hidden");
    }
  }

  const lan = $("lan-url");
  if (!lan) return;
  // API only populates urls.lan when LAN is enabled/active — show it whenever present.
  if (data.urls && data.urls.lan) {
    lan.href = data.urls.lan;
    lan.textContent = data.urls.lan;
    lan.classList.remove("hidden");
    lan.title = "Open this on other computers on your network";
  } else {
    lan.classList.add("hidden");
  }
}

async function saveNetworkSettings() {
  const lanEnabled = $("lan-enabled");
  const portInput = $("listen-port");
  const saveBtn = $("save-net");
  const port = Number(portInput && portInput.value);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    showError("Port must be an integer between 1 and 65535.");
    return;
  }
  if (saveBtn) saveBtn.disabled = true;
  try {
    const data = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({
        lan: Boolean(lanEnabled && lanEnabled.checked),
        port,
      }),
    });
    showError("");
    if (state.status) {
      state.status.settings = data.settings;
      state.status.restart_required = data.restart_required;
      state.status.rebind_supported = data.rebind_supported;
      state.status.rebinding = data.rebinding;
      state.status.bind = data.bind;
    }
    if (data.rebinding) {
      renderNetworkSettings({
        settings: data.settings,
        restart_required: data.restart_required,
        rebinding: true,
        urls: state.status && state.status.urls,
        lan_active: state.status && state.status.lan_active,
      });
      // Close SSE so the old uvicorn can shut down without waiting on it.
      if (state.eventSource) {
        try {
          state.eventSource.close();
        } catch (_) {
          /* ignore */
        }
        state.eventSource = null;
      }
      // Desktop reloads the window after rebind; if that fails, recover.
      window.setTimeout(async () => {
        try {
          await loadStatus();
          if (saveBtn) saveBtn.disabled = false;
        } catch (_) {
          try {
            location.reload();
          } catch (_) {
            /* ignore */
          }
        }
      }, 8000);
      return;
    }
    await loadStatus();
  } catch (err) {
    showError(err.message);
  } finally {
    if (saveBtn && !(state.status && state.status.rebinding)) saveBtn.disabled = false;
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
  const parts = String(path || "")
    .replace(/[\\/]+$/, "")
    .split(/[\\/]/);
  return parts[parts.length - 1] || path;
}

function resolutionLabel(spec) {
  if (!spec || spec.mode === "original") return "original";
  if (spec.mode === "factor") return `×${spec.scale_factor}`;
  const w = spec.max_width ? `${spec.max_width}w` : "";
  const h = spec.max_height ? `${spec.max_height}h` : "";
  return ["max", w, h].filter(Boolean).join(" ");
}

function historyCreatedLabel(item) {
  if (item && item.output_created_ts != null && item.output_created_ts !== "") {
    const formatted = formatDate(item.output_created_ts);
    if (formatted && formatted !== "—") return formatted;
  }
  if (item && item.created_label) return item.created_label;
  if (item && item.finished_at) return item.finished_at.replace("T", " ").slice(0, 16);
  return "—";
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
            <div class="job-meta">${escapeHtml(item.codec_label || item.codec || "")} · ${escapeHtml(item.preset || "")} · ${escapeHtml(resolutionLabel(item.resolution))}</div>
          </div>
          <span class="badge ${item.status}">${item.status}</span>
        </div>
        <div class="history-stats">
          <div><span class="label">Created</span><span class="value">${escapeHtml(historyCreatedLabel(item))}</span></div>
          <div><span class="label">Length</span><span class="value">${escapeHtml(item.length_label || "—")}</span></div>
          <div><span class="label">Resolution</span><span class="value">${escapeHtml(item.output_resolution_label || "—")}</span></div>
          <div><span class="label">Bitrate</span><span class="value">${escapeHtml(item.output_bitrate_label || "—")}</span></div>
          <div><span class="label">Original</span><span class="value">${escapeHtml(item.input_size_label || formatBytes(item.input_size_bytes) || "—")}</span></div>
          <div><span class="label">Output</span><span class="value">${escapeHtml(item.output_size_label || formatBytes(item.output_size_bytes) || "0 B")}</span></div>
          <div><span class="label">Convert time</span><span class="value">${escapeHtml(item.elapsed_label || "—")}</span></div>
        </div>
        ${err}
        <div class="job-foot">
          <span></span>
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
            <div class="job-meta">${escapeHtml(job.codec_label || job.codec || "")} · ${escapeHtml(job.profile || "")} · ${escapeHtml(job.preset)}${pos}</div>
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
  if (state.eventSource) {
    try {
      state.eventSource.close();
    } catch (_) {
      /* ignore */
    }
  }
  const es = new EventSource(withToken("/api/events"));
  state.eventSource = es;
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
  const clean = String(path).replace(/[\\/]+$/, "");
  const match = clean.match(/^(.*?)[\\/][^\\/]+$/);
  if (!match) return "";
  const parent = match[1];
  if (/^[A-Za-z]:$/.test(parent)) return `${parent}\\`;
  return parent;
}

function encodedBasename(inputPath) {
  const name = fileName(inputPath);
  const idx = name.lastIndexOf(".");
  const stem = idx > 0 ? name.slice(0, idx) : name;
  return `${stem}_encoded.mp4`;
}

function refreshOutputFromInput(inputPath) {
  if (!inputPath || !isAbsolutePath(inputPath)) return;
  if (inputPath === state.outputTiedToInput && state.outputUserEdited) return;
  const current = $("output-path").value.trim();
  const folder = parentPath(current) || parentPath(inputPath);
  if (!folder) return;
  $("output-path").value = joinPath(folder, encodedBasename(inputPath));
  state.outputTiedToInput = inputPath;
  state.outputUserEdited = false;
}

function markOutputUserEdited() {
  state.outputUserEdited = true;
  state.outputTiedToInput = $("input-path").value.trim();
}

function sourceDimensions() {
  if (state.probe && state.probe.width && state.probe.height) {
    return { w: Number(state.probe.width), h: Number(state.probe.height) };
  }
  if (state.sourceSize && state.sourceSize.w && state.sourceSize.h) {
    return { w: Number(state.sourceSize.w), h: Number(state.sourceSize.h) };
  }
  return null;
}

function formatScaleDivisor(original, max) {
  const o = Number(original);
  const m = Number(max);
  if (!Number.isFinite(o) || !Number.isFinite(m) || o <= 0 || m <= 0) return null;
  const ratio = o / m;
  if (!Number.isFinite(ratio)) return null;
  return String(ratio);
}

function updateScaleRatio() {
  const el = $("scale-ratio");
  if (!el) return;
  const mode = selected("res_mode") || "original";
  const src = sourceDimensions();
  if (mode !== "pixels" || !src) {
    el.textContent = "";
    el.classList.add("hidden");
    return;
  }
  const wRaw = $("max-width").value;
  const hRaw = $("max-height").value;
  const maxWidth = wRaw ? Number(wRaw) : null;
  const maxHeight = hRaw ? Number(hRaw) : null;
  const parts = [];
  if (maxWidth != null) {
    const ratio = formatScaleDivisor(src.w, maxWidth);
    if (ratio != null) parts.push(ratio);
  }
  if (maxHeight != null) {
    const ratio = formatScaleDivisor(src.h, maxHeight);
    if (ratio != null) parts.push(ratio);
  }
  if (!parts.length) {
    el.textContent = "";
    el.classList.add("hidden");
    return;
  }
  const unique = [...new Set(parts)];
  el.textContent = unique.length === 1 ? unique[0] : unique.join(" · ");
  el.classList.remove("hidden");
}

function formatDate(ts) {
  if (ts == null || ts === "") return "—";
  const date = new Date(Number(ts) * 1000);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function sortIndicator(key) {
  if (state.browserSort.key !== key) return "";
  return state.browserSort.dir === "asc" ? " ▲" : " ▼";
}

function compareEntries(a, b, key, dir) {
  const factor = dir === "asc" ? 1 : -1;
  const nameA = (a.name || "").replace(/\/$/, "").toLowerCase();
  const nameB = (b.name || "").replace(/\/$/, "").toLowerCase();
  if (key === "name") {
    return nameA.localeCompare(nameB) * factor;
  }
  if (key === "resolution") {
    const aMissing = a.width == null || a.height == null;
    const bMissing = b.width == null || b.height == null;
    if (aMissing && bMissing) return nameA.localeCompare(nameB);
    if (aMissing) return 1;
    if (bMissing) return -1;
    const pixelsA = Number(a.width) * Number(a.height);
    const pixelsB = Number(b.width) * Number(b.height);
    if (pixelsA !== pixelsB) return (pixelsA < pixelsB ? -1 : 1) * factor;
    if (a.width !== b.width) return (a.width < b.width ? -1 : 1) * factor;
    if (a.height !== b.height) return (a.height < b.height ? -1 : 1) * factor;
    return nameA.localeCompare(nameB);
  }
  const av = key === "bitrate" ? a.bit_rate : a[key];
  const bv = key === "bitrate" ? b.bit_rate : b[key];
  const aMissing = av == null;
  const bMissing = bv == null;
  if (aMissing && bMissing) return nameA.localeCompare(nameB);
  if (aMissing) return 1;
  if (bMissing) return -1;
  if (av === bv) return nameA.localeCompare(nameB);
  return (av < bv ? -1 : 1) * factor;
}

function sortedBrowserEntries(entries) {
  const { key, dir } = state.browserSort;
  const dirs = entries.filter((item) => item.type === "dir");
  const files = entries.filter((item) => item.type !== "dir");
  dirs.sort((a, b) => compareEntries(a, b, key, dir));
  files.sort((a, b) => compareEntries(a, b, key, dir));
  return dirs.concat(files);
}

function visibleProbeWindow(totalRows, firstVisible, lastVisible, overscan) {
  if (totalRows <= 0) return { start: 0, end: 0 };
  if (firstVisible < 0 || lastVisible < 0) {
    return { start: 0, end: Math.min(totalRows, overscan) };
  }
  if (lastVisible < firstVisible) {
    const swap = firstVisible;
    firstVisible = lastVisible;
    lastVisible = swap;
  }
  return {
    start: Math.max(0, firstVisible - overscan),
    end: Math.min(totalRows, lastVisible + 1 + overscan),
  };
}

function listingVisibleIndexRange() {
  const root = $("listing");
  const rows = root.querySelectorAll("tbody tr.listing-row");
  if (!rows.length) return { start: 0, end: 0 };
  const rootRect = root.getBoundingClientRect();
  let first = -1;
  let last = -1;
  for (let i = 0; i < rows.length; i += 1) {
    const rect = rows[i].getBoundingClientRect();
    if (rect.bottom > rootRect.top && rect.top < rootRect.bottom) {
      if (first < 0) first = i;
      last = i;
    } else if (first >= 0) {
      break;
    }
  }
  return visibleProbeWindow(rows.length, first, last, DURATION_OVERSCAN);
}

function mediaNeedingDuration(start, end, limit) {
  const rows = $("listing").querySelectorAll("tbody tr.listing-row");
  const byPath = {};
  state.browserEntries.forEach((entry) => {
    byPath[entry.path] = entry;
  });
  const needed = [];
  for (let i = start; i < end && i < rows.length && needed.length < limit; i += 1) {
    const path = rows[i].dataset.entryPath;
    const entry = byPath[path];
    if (!entry || !entry.is_media) continue;
    if (entry.durationProbed) continue;
    if (state.durationInFlight.has(path)) continue;
    needed.push(entry);
  }
  return needed;
}

function applyDurations(items) {
  const byPath = {};
  (items || []).forEach((item) => {
    if (item && item.path) byPath[item.path] = item;
  });
  let changed = false;
  for (const entry of state.browserEntries) {
    const hit = byPath[entry.path];
    if (!hit) continue;
    entry.duration = hit.duration;
    entry.duration_label = hit.duration_label || "—";
    entry.width = hit.width;
    entry.height = hit.height;
    entry.resolution_label = hit.resolution_label || "—";
    entry.bit_rate = hit.bit_rate;
    entry.bitrate_label = hit.bitrate_label || "—";
    entry.durationPending = false;
    entry.durationProbed = true;
    changed = true;
  }
  if (!changed) return;
  if (["duration", "resolution", "bitrate"].includes(state.browserSort.key)) {
    renderListing();
    scheduleVisibleDurations();
    return;
  }
  document.querySelectorAll("#listing .listing-row").forEach((row) => {
    const hit = byPath[row.dataset.entryPath];
    if (!hit) return;
    const lengthCell = row.querySelector(".col-length");
    if (lengthCell) lengthCell.textContent = hit.duration_label || "—";
    const resCell = row.querySelector(".col-resolution");
    if (resCell) resCell.textContent = hit.resolution_label || "—";
    const rateCell = row.querySelector(".col-bitrate");
    if (rateCell) rateCell.textContent = hit.bitrate_label || "—";
  });
}

function scheduleVisibleDurations() {
  clearTimeout(durationScrollTimer);
  durationScrollTimer = setTimeout(() => {
    fillVisibleDurations();
  }, 80);
}

async function fillVisibleDurations() {
  if (state.durationProbeBusy) {
    state.durationNeedsRefresh = true;
    return;
  }
  state.durationProbeBusy = true;
  try {
    do {
      const requestId = state.durationRequestId;
      state.durationNeedsRefresh = false;
      const { start, end } = listingVisibleIndexRange();
      const needed = mediaNeedingDuration(start, end, DURATION_BATCH_LIMIT);
      if (!needed.length) continue;
      needed.forEach((entry) => state.durationInFlight.add(entry.path));
      try {
        const data = await api("/api/browse/durations", {
          method: "POST",
          body: JSON.stringify({
            files: needed.map((entry) => ({
              path: entry.path,
              size: entry.size,
              mtime: entry.mtime,
            })),
          }),
        });
        if (requestId !== state.durationRequestId) {
          state.durationNeedsRefresh = true;
          continue;
        }
        applyDurations(data.items || []);
      } catch {
        if (requestId !== state.durationRequestId) {
          state.durationNeedsRefresh = true;
          continue;
        }
        applyDurations(
          needed.map((entry) => ({
            path: entry.path,
            duration: null,
            duration_label: "—",
            width: null,
            height: null,
            resolution_label: "—",
            bit_rate: null,
            bitrate_label: "—",
          }))
        );
      } finally {
        needed.forEach((entry) => state.durationInFlight.delete(entry.path));
      }
    } while (state.durationNeedsRefresh);
  } finally {
    state.durationProbeBusy = false;
  }
}

function mediaCell(entry, label) {
  if (label) return label;
  if (!entry.is_media) return "—";
  return entry.durationPending ? "…" : "—";
}

function listingRow(entry) {
  const kind = entry.type === "dir" ? "folder" : entry.is_video ? "video" : "file";
  const size =
    entry.type === "dir" || entry.size == null ? "—" : formatBytes(entry.size) || "—";
  return `<tr class="listing-row" data-entry-path="${escapeHtml(entry.path)}" data-entry-type="${entry.type}">
      <td class="col-name"><span class="dim">${kind}</span> ${escapeHtml(
        (entry.name || "").replace(/\/$/, "")
      )}</td>
      <td class="col-date col-created">${escapeHtml(formatDate(entry.birthtime))}</td>
      <td class="col-num">${escapeHtml(size)}</td>
      <td class="col-num col-length">${escapeHtml(mediaCell(entry, entry.duration_label))}</td>
      <td class="col-num col-resolution">${escapeHtml(mediaCell(entry, entry.resolution_label))}</td>
      <td class="col-num col-bitrate">${escapeHtml(mediaCell(entry, entry.bitrate_label))}</td>
    </tr>`;
}

function renderListing() {
  const listing = $("listing");
  const entries = state.browserEntries || [];
  if (!entries.length && !state.browserParent) {
    listing.innerHTML = `<div class="dim" style="padding:14px">Empty folder</div>`;
    return;
  }
  const note = state.browserTruncated
    ? `<div class="dim listing-note">Showing first ${entries.length} items. Paste a full path for a nested file.</div>`
    : "";
  const parentRow = state.browserParent
    ? `<tr class="listing-row" data-entry-path="${escapeHtml(
        state.browserParent
      )}" data-entry-type="dir">
        <td class="col-name"><span class="dim">folder</span> ..</td>
        <td class="col-date col-created">—</td>
        <td class="col-num">—</td>
        <td class="col-num col-length">—</td>
        <td class="col-num col-resolution">—</td>
        <td class="col-num col-bitrate">—</td>
      </tr>`
    : "";
  const rows = sortedBrowserEntries(entries).map(listingRow).join("");
  listing.innerHTML = `${note}
    <table class="listing-table">
      <thead>
        <tr>
          <th><button type="button" data-sort="name">Name${sortIndicator("name")}</button></th>
          <th class="col-created"><button type="button" data-sort="birthtime">Created${sortIndicator(
            "birthtime"
          )}</button></th>
          <th><button type="button" data-sort="size">Size${sortIndicator("size")}</button></th>
          <th><button type="button" data-sort="duration">Length${sortIndicator("duration")}</button></th>
          <th><button type="button" data-sort="resolution">Resolution${sortIndicator(
            "resolution"
          )}</button></th>
          <th><button type="button" data-sort="bitrate">Bitrate${sortIndicator("bitrate")}</button></th>
        </tr>
      </thead>
      <tbody>${parentRow}${rows}</tbody>
    </table>`;
}

async function loadListing(path) {
  const requestId = ++state.durationRequestId;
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
    state.browserParent = data.parent || null;
    state.browserTruncated = Boolean(data.truncated);
    state.browserEntries = (data.entries || []).map((entry) => ({
      ...entry,
      durationPending: Boolean(entry.is_media),
    }));
    if (requestId !== state.durationRequestId) return;
    state.durationInFlight = new Set();
    renderListing();
    fillVisibleDurations();
  } catch (err) {
    listing.innerHTML = `<div class="error" style="padding:14px">${escapeHtml(err.message)}</div>`;
  }
}

function rememberSourceSize(path) {
  const entry = (state.browserEntries || []).find((item) => item.path === path);
  if (entry && entry.width && entry.height) {
    state.sourceSize = { w: entry.width, h: entry.height };
  }
}

function choosePath(path, isDir) {
  if (state.browserMode === "input") {
    if (isDir) {
      loadListing(path);
      return;
    }
    $("input-path").value = path;
    rememberSourceSize(path);
    refreshOutputFromInput(path);
    updateScaleRatio();
    closeModal();
    probeInput();
    return;
  }
  if (isDir) {
    loadListing(path);
    return;
  }
  $("output-path").value = path;
  markOutputUserEdited();
  closeModal();
  previewCommand();
}

async function pickNative(kind) {
  try {
    if (kind === "input") {
      const data = await api("/api/pick-file", { method: "POST", body: "{}" });
      $("input-path").value = data.path;
      refreshOutputFromInput(data.path);
      await probeInput();
    } else {
      const fallback = fileName($("output-path").value) || "video_encoded.mp4";
      const data = await api("/api/pick-save", {
        method: "POST",
        body: JSON.stringify({ default_name: fallback }),
      });
      $("output-path").value = data.path;
      markOutputUserEdited();
      await previewCommand();
    }
  } catch (err) {
    if (err.status === 409) return;
    showError(err.message + " — use Browse or paste a path instead.");
  }
}

function bind() {
  const saveNet = $("save-net");
  if (saveNet) saveNet.addEventListener("click", () => saveNetworkSettings());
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
  ["max-width", "max-height", "scale-factor", "output-path"].forEach((id) => {
    $(id).addEventListener("change", previewCommand);
  });
  ["max-width", "max-height"].forEach((id) => {
    $(id).addEventListener("input", updateScaleRatio);
  });
  $("output-path").addEventListener("input", markOutputUserEdited);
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
  $("listing").addEventListener("scroll", () => scheduleVisibleDurations(), { passive: true });
  $("listing").addEventListener("click", (event) => {
    const sortBtn = event.target.closest("[data-sort]");
    if (sortBtn) {
      const key = sortBtn.dataset.sort;
      if (state.browserSort.key === key) {
        state.browserSort.dir = state.browserSort.dir === "asc" ? "desc" : "asc";
      } else {
        state.browserSort = { key, dir: key === "name" ? "asc" : "desc" };
      }
      renderListing();
      fillVisibleDurations();
      return;
    }
    const row = event.target.closest("[data-entry-path]");
    if (!row) return;
    choosePath(row.dataset.entryPath, row.dataset.entryType === "dir");
  });
  $("use-folder").addEventListener("click", () => {
    const folder = state.browserPath;
    const name = $("save-name").value.trim() || "video_encoded.mp4";
    if (!folder) {
      showError("Pick a folder first");
      return;
    }
    const file = name.toLowerCase().endsWith(".mp4") ? name : `${name}.mp4`;
    $("output-path").value = joinPath(folder, file);
    markOutputUserEdited();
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
