const tabs = document.querySelectorAll(".tab");
const panels = document.querySelectorAll(".panel");
const STATUS_LABELS = {
  pending: "na fila",
  searching: "buscando",
  processing: "processando",
  completed: "concluída",
  failed: "falhou",
  cancelled: "cancelada",
};

function activateTab(tabName) {
  const tab = document.querySelector(`.tab[data-tab="${tabName}"]`);
  if (!tab) return;
  tabs.forEach((item) => item.classList.remove("active"));
  panels.forEach((panel) => panel.classList.remove("active"));
  tab.classList.add("active");
  document.getElementById(`panel-${tabName}`)?.classList.add("active");
  sessionStorage.setItem("mediaos_tab", tabName);
  if (tabName === "jobs") loadJobs();
  if (tabName === "library") searchLibrary();
  if (tabName === "schedules") loadSchedules();
  if (tabName === "dashboard") loadDashboard();
}

tabs.forEach((tab) => {
  tab.addEventListener("click", () => activateTab(tab.dataset.tab));
});

async function fetchJSON(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  const apiKey = sessionStorage.getItem("mediaos_api_key");
  if (apiKey) {
    headers["X-Api-Key"] = apiKey;
  }
  const response = await fetch(url, { ...options, headers });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || "Erro na requisição");
  }
  return response.json();
}

const apiKeyInput = document.getElementById("api-key-input");
if (apiKeyInput) {
  apiKeyInput.value = sessionStorage.getItem("mediaos_api_key") || "";
  apiKeyInput.addEventListener("change", () => {
    const value = apiKeyInput.value.trim();
    if (value) {
      sessionStorage.setItem("mediaos_api_key", value);
    } else {
      sessionStorage.removeItem("mediaos_api_key");
    }
  });
}

function mediaUrl(path) {
  if (!path) return "";
  const normalized = path.replace(/\\/g, "/");
  const index = normalized.toLowerCase().indexOf("/media/");
  if (index >= 0) return normalized.slice(index);
  return `/media/${normalized.split("/").slice(-3).join("/")}`;
}

function formatDuration(seconds) {
  if (!seconds) return "—";
  return `${Math.round(seconds)}s`;
}

function formatNumber(value) {
  if (value == null) return "—";
  return new Intl.NumberFormat("pt-BR").format(value);
}

async function loadStats() {
  const stats = await fetchJSON("/api/stats");
  document.getElementById("stat-videos").textContent = stats.total_videos;
  document.getElementById("stat-collections").textContent = stats.total_collections;
  document.getElementById("stat-processed").textContent = stats.processed_videos || 0;
  document.getElementById("stat-scenes").textContent = stats.total_scenes || 0;
}

function renderVideos(videos) {
  const grid = document.getElementById("video-grid");
  const template = document.getElementById("video-card-template");
  grid.innerHTML = "";

  videos.forEach((video) => {
    const node = template.content.cloneNode(true);
    const img = node.querySelector("img");
    const title = node.querySelector("h3");
    const meta = node.querySelector(".meta");
    const tags = node.querySelector(".tags");
    const processing = node.querySelector(".processing");
    const badge = node.querySelector(".badge");
    const similarBtn = node.querySelector(".similar-btn");
    const graphBtn = node.querySelector(".graph-btn");
    const pluginsBtn = node.querySelector(".plugins-btn");

    const isScene = video.type === "scene";
    const videoId = video.video_id || video.id;
    const label = video.title || (isScene ? `Cena ${video.scene_id}` : "Sem título");
    title.textContent = label;
    meta.textContent = `${video.theme || "Sem tema"} · ${formatDuration(video.duration)} · ${video.content_type || video.source || "clip"}${video.media_score ? ` · score ${Math.round(video.media_score)}` : ""}${video.score ? ` · rank ${video.score}` : ""}`;
    tags.textContent = video.tags || video.description || "Sem tags";
    processing.textContent = `${isScene ? "Cena" : "Vídeo"} · ${video.emotion || "sem emoção"} · ${video.visual_labels || video.objects || "sem objetos"}`;
    badge.textContent = isScene ? "cena" : video.source;

    if (video.thumb_path) {
      img.src = mediaUrl(video.thumb_path);
    } else {
      img.removeAttribute("src");
      img.classList.add("missing");
      img.alt = "Sem miniatura";
    }

    if (similarBtn && videoId) {
      similarBtn.addEventListener("click", async () => {
        similarBtn.disabled = true;
        similarBtn.textContent = "Buscando...";
        try {
          const data = await fetchJSON(`/api/media/similar/${videoId}?limit=8`);
          document.getElementById("library-count").textContent =
            `${data.total} similares de "${data.title || videoId}"`;
          renderVideos(data.items.map((item) => ({
            ...item,
            id: item.video_id,
            type: "video",
            score: item.similarity,
          })));
        } catch (error) {
          alert(error.message);
          similarBtn.disabled = false;
          similarBtn.textContent = "Similares";
        }
      });
    } else if (similarBtn) {
      similarBtn.remove();
    }

    if (graphBtn && videoId) {
      graphBtn.addEventListener("click", async () => {
        graphBtn.disabled = true;
        try {
          const [graph, relations] = await Promise.all([
            fetchJSON(`/api/media/graph/${videoId}`),
            fetchJSON(`/api/media/relationships/${videoId}`),
          ]);
          const nodeTypes = {};
          (graph.nodes || []).forEach((item) => {
            nodeTypes[item.type] = (nodeTypes[item.type] || 0) + 1;
          });
          const relSummary = Object.entries(relations.by_type || {})
            .map(([key, value]) => `${key}: ${value}`)
            .join(" · ");
          document.getElementById("library-count").textContent =
            `Grafo #${videoId}: ${graph.stats?.node_count || 0} nós · ${graph.stats?.scene_count || 0} cenas · relações ${relSummary || "nenhuma"}`;
          alert(
            `Grafo do vídeo ${videoId}\n` +
            `Nós: ${JSON.stringify(nodeTypes)}\n` +
            `Cenas: ${graph.stats?.scene_count || 0}\n` +
            `Relações: ${relations.total}\n` +
            `${relSummary || "sem relações ainda"}`
          );
        } catch (error) {
          alert(error.message);
        } finally {
          graphBtn.disabled = false;
        }
      });
    } else if (graphBtn) {
      graphBtn.remove();
    }

    if (pluginsBtn && videoId && !isScene) {
      pluginsBtn.addEventListener("click", async () => {
        pluginsBtn.disabled = true;
        try {
          const data = await fetchJSON(`/api/media/plugins/${videoId}`);
          const names = Object.keys(data.plugins || {});
          document.getElementById("library-count").textContent =
            names.length
              ? `Plugins #${videoId}: ${names.join(", ")}`
              : `Plugins #${videoId}: nenhum (ative ENABLE_* e reanalise)`;
          alert(
            names.length
              ? names.map((name) => {
                  const item = data.plugins[name];
                  return `${name}: ${JSON.stringify(item.data || item)}`;
                }).join("\n\n")
              : "Sem resultados de plugins. Ative flags no .env e reanalise o vídeo."
          );
        } catch (error) {
          alert(error.message);
        } finally {
          pluginsBtn.disabled = false;
        }
      });
    } else if (pluginsBtn) {
      pluginsBtn.remove();
    }

    grid.appendChild(node);
  });
}

async function searchLibrary() {
  const query = document.getElementById("library-query").value.trim();
  const semantic = document.getElementById("semantic-mode").checked;
  const endpoint = semantic && query
    ? `/api/semantic-search?q=${encodeURIComponent(query)}`
    : `/api/search?q=${encodeURIComponent(query)}`;
  const data = await fetchJSON(endpoint);
  document.getElementById("library-count").textContent = `${data.total} resultados encontrados`;
  renderVideos(data.items);
}

document.getElementById("library-search").addEventListener("click", searchLibrary);
document.getElementById("library-query").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    searchLibrary();
  }
});

async function recommendLibrary() {
  const query = document.getElementById("library-query").value.trim();
  if (!query) {
    alert("Digite um tema ou consulta para recomendar.");
    return;
  }
  const data = await fetchJSON("/api/media/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, limit: 24 }),
  });
  const themes = (data.suggested_themes || []).slice(0, 5).join(", ");
  document.getElementById("library-count").textContent =
    `${data.total} recomendações` + (themes ? ` · temas: ${themes}` : "");
  renderVideos(data.items);
}

document.getElementById("library-recommend").addEventListener("click", recommendLibrary);

function renderJobs(jobs) {
  const container = document.getElementById("jobs-list");
  container.innerHTML = "";

  if (!jobs.length) {
    container.innerHTML = "<p class='result-count'>Nenhuma coleta iniciada ainda.</p>";
    return;
  }

  jobs.forEach((job) => {
    const card = document.createElement("article");
    card.className = "job-card";
    const total = job.progress_total || job.quantity_requested || 1;
    const current = job.progress_current || 0;
    const percent = Math.min(100, Math.round((current / total) * 100));
    const running = ["pending", "searching", "processing"].includes(job.status);
    const canRestart = ["failed", "cancelled", "completed"].includes(job.status);
    const label = STATUS_LABELS[job.status] || job.status;

    card.innerHTML = `
      <h3>${job.theme}</h3>
      <p class="job-meta">${current}/${total} salvos · pedido ${job.quantity_requested || total} · criado em ${new Date(job.created_at).toLocaleString("pt-BR")}</p>
      <div class="progress"><span style="width:${percent}%"></span></div>
      <span class="status-pill status-${job.status}">${label}</span>
      ${job.error_message ? `<p class="job-live">${job.error_message}</p>` : ""}
      <div class="schedule-actions">
        ${running ? `<button type="button" class="danger stop-job" data-id="${job.id}">Parar</button>` : ""}
        ${canRestart ? `<button type="button" class="restart-job" data-id="${job.id}">Reiniciar</button>` : ""}
        <button type="button" class="danger remove-job" data-id="${job.id}">Remover</button>
      </div>
    `;
    container.appendChild(card);
  });

  container.querySelectorAll(".stop-job").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      button.textContent = "Parando...";
      try {
        await fetchJSON(`/api/collections/${button.dataset.id}/stop`, { method: "POST" });
        await loadJobs();
        await loadStats();
      } catch (error) {
        alert(error.message);
        button.disabled = false;
        button.textContent = "Parar";
      }
    });
  });

  container.querySelectorAll(".restart-job").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      button.textContent = "Reiniciando...";
      try {
        await fetchJSON(`/api/collections/${button.dataset.id}/restart`, { method: "POST" });
        await loadJobs();
        await loadStats();
      } catch (error) {
        alert(error.message);
        button.disabled = false;
        button.textContent = "Reiniciar";
      }
    });
  });

  container.querySelectorAll(".remove-job").forEach((button) => {
    button.addEventListener("click", async () => {
      if (!confirm("Remover esta coleta da lista?")) return;
      button.disabled = true;
      try {
        await fetchJSON(`/api/collections/${button.dataset.id}`, { method: "DELETE" });
        await loadJobs();
        await loadStats();
      } catch (error) {
        alert(error.message);
        button.disabled = false;
      }
    });
  });
}

async function loadJobs() {
  const jobs = await fetchJSON("/api/collections");
  renderJobs(jobs);
}

function renderSchedules(items) {
  const container = document.getElementById("schedules-list");
  container.innerHTML = "";

  if (!items.length) {
    container.innerHTML = "<p class='result-count'>Nenhum agendamento criado.</p>";
    return;
  }

  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "job-card";
    card.innerHTML = `
      <h3>${item.name}</h3>
      <p class="job-meta">${item.theme} · ${item.quantity} vídeos · ${String(item.hour).padStart(2, "0")}:${String(item.minute).padStart(2, "0")} · ${item.days_of_week}</p>
      <span class="status-pill ${item.enabled ? "status-completed" : "status-failed"}">${item.enabled ? "ativo" : "pausado"}</span>
      <div class="schedule-actions">
        <button data-id="${item.id}" class="toggle-schedule">Alternar</button>
        <button data-id="${item.id}" class="delete-schedule danger">Excluir</button>
      </div>
    `;
    container.appendChild(card);
  });

  container.querySelectorAll(".toggle-schedule").forEach((button) => {
    button.addEventListener("click", async () => {
      await fetchJSON(`/api/schedules/${button.dataset.id}/toggle`, { method: "PATCH" });
      loadSchedules();
    });
  });

  container.querySelectorAll(".delete-schedule").forEach((button) => {
    button.addEventListener("click", async () => {
      await fetchJSON(`/api/schedules/${button.dataset.id}`, { method: "DELETE" });
      loadSchedules();
    });
  });
}

async function loadSchedules() {
  const items = await fetchJSON("/api/schedules");
  renderSchedules(items);
}

document.getElementById("preview-discovery").addEventListener("click", async () => {
  const form = document.getElementById("collect-form");
  const data = new FormData(form);
  const languages = [];
  if (data.get("lang_pt")) languages.push("pt");
  if (data.get("lang_en")) languages.push("en");
  if (data.get("lang_es")) languages.push("es");
  if (!languages.length) languages.push("pt");

  const sources = [];
  if (data.get("source_tiktok")) sources.push("tiktok");
  if (data.get("source_youtube")) sources.push("youtube_shorts");
  if (data.get("source_bilibili")) sources.push("bilibili");
  if (data.get("source_pexels")) sources.push("pexels");
  if (data.get("source_pixabay")) sources.push("pixabay");
  if (data.get("source_mixkit")) sources.push("mixkit");
  if (data.get("source_coverr")) sources.push("coverr");
  if (data.get("source_pinterest")) sources.push("pinterest");
  if (data.get("source_unsplash")) sources.push("unsplash");
  if (data.get("source_videvo")) sources.push("videvo");
  if (data.get("source_reddit")) sources.push("reddit");
  if (data.get("source_auto")) sources.push("auto");
  if (!sources.length) sources.push("auto");

  const button = document.getElementById("preview-discovery");
  button.disabled = true;
  button.textContent = "BUSCANDO...";

  try {
    const result = await fetchJSON("/api/discovery/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        theme: data.get("theme"),
        limit: Math.min(Number(data.get("quantity")) || 20, 30),
        sources,
        languages,
        media_filter: data.get("media_filter") || "all",
      }),
    });
    const queries = (result.expanded_queries || []).slice(0, 6).join(" · ");
    const preview = (result.items || []).slice(0, 5).map((item) => `${item.source}: ${item.url}`).join("\n");
    document.getElementById("preview-result").textContent =
      `${result.total} URLs · queries: ${queries}${preview ? `\n${preview}` : ""}`;
  } catch (error) {
    document.getElementById("preview-result").textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = "Pré-visualizar URLs";
  }
});

document.getElementById("collect-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);

  const languages = [];
  if (data.get("lang_pt")) languages.push("pt");
  if (data.get("lang_en")) languages.push("en");
  if (data.get("lang_es")) languages.push("es");
  if (!languages.length) languages.push("pt");

  const sources = [];
  if (data.get("source_tiktok")) sources.push("tiktok");
  if (data.get("source_youtube")) sources.push("youtube_shorts");
  if (data.get("source_bilibili")) sources.push("bilibili");
  if (data.get("source_pexels")) sources.push("pexels");
  if (data.get("source_pixabay")) sources.push("pixabay");
  if (data.get("source_mixkit")) sources.push("mixkit");
  if (data.get("source_coverr")) sources.push("coverr");
  if (data.get("source_pinterest")) sources.push("pinterest");
  if (data.get("source_unsplash")) sources.push("unsplash");
  if (data.get("source_videvo")) sources.push("videvo");
  if (data.get("source_reddit")) sources.push("reddit");
  if (data.get("source_auto")) sources.push("auto");
  if (!sources.length) sources.push("tiktok", "youtube_shorts");

  const payload = {
    theme: data.get("theme"),
    quantity: Number(data.get("quantity")),
    languages,
    min_duration: data.get("min_duration") ? Number(data.get("min_duration")) : null,
    max_duration: data.get("max_duration") ? Number(data.get("max_duration")) : null,
    min_resolution_w: Number(data.get("min_resolution_w")),
    min_resolution_h: Number(data.get("min_resolution_h")),
    skip_duplicates: Boolean(data.get("skip_duplicates")),
    download_subtitles: Boolean(data.get("download_subtitles")),
    only_without_subtitles: Boolean(data.get("only_without_subtitles")),
    skip_react_videos: Boolean(data.get("skip_react_videos")),
    require_theme_relevance: Boolean(data.get("require_theme_relevance")),
    download_music: Boolean(data.get("download_music")),
    save_thumbnail: Boolean(data.get("save_thumbnail")),
    save_comments: Boolean(data.get("save_comments")),
    save_stats: Boolean(data.get("save_stats")),
    remove_watermark: Boolean(data.get("remove_watermark")),
    strip_metadata: Boolean(data.get("strip_metadata")),
    strip_audio: Boolean(data.get("strip_audio")),
    media_filter: data.get("media_filter") || "all",
    sources,
  };

  const button = form.querySelector("button[type='submit']");
  button.disabled = true;
  button.textContent = "INICIANDO...";

  try {
    await fetchJSON("/api/collections", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    document.querySelector('.tab[data-tab="jobs"]').click();
    await loadStats();
  } catch (error) {
    alert(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "INICIAR";
  }
});

document.getElementById("ig-quantity-all")?.addEventListener("change", (event) => {
  const input = document.getElementById("ig-quantity");
  if (!input) return;
  const all = event.currentTarget.checked;
  if (all) {
    input.dataset.prevValue = input.value || "50";
    input.type = "text";
    input.value = "∞";
    input.disabled = true;
    input.removeAttribute("required");
  } else {
    input.type = "number";
    input.value = input.dataset.prevValue || "50";
    input.disabled = false;
    input.setAttribute("required", "required");
  }
});

document.getElementById("instagram-profile-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const resultEl = document.getElementById("instagram-profile-result");
  const button = form.querySelector("button[type='submit']");
  button.disabled = true;
  button.textContent = "INICIANDO...";
  if (resultEl) resultEl.textContent = "";

  const quantityAll = Boolean(data.get("quantity_all"));
  const payload = {
    profile_url: String(data.get("profile_url") || "").trim(),
    quantity: quantityAll ? 0 : Math.min(500, Math.max(1, Number(data.get("quantity")) || 50)),
    max_duration: data.get("max_duration") ? Number(data.get("max_duration")) : 600,
    download_avatar: Boolean(data.get("download_avatar")),
    download_reels: Boolean(data.get("download_reels")),
    download_posts: Boolean(data.get("download_posts")),
    skip_duplicates: Boolean(data.get("skip_duplicates")),
    save_thumbnail: Boolean(data.get("save_thumbnail")),
    save_stats: Boolean(data.get("save_stats")),
    strip_metadata: Boolean(data.get("strip_metadata")),
    remove_watermark: Boolean(data.get("remove_watermark")),
    save_comments: Boolean(data.get("save_comments")),
  };

  try {
    const job = await fetchJSON("/api/collections/instagram-profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (resultEl) {
      resultEl.textContent = `Coleta ${job.id} iniciada para ${job.theme}. Acompanhe em Coletas.`;
    }
    document.querySelector('.tab[data-tab="jobs"]').click();
    await loadStats();
  } catch (error) {
    if (resultEl) resultEl.textContent = error.message;
    else alert(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "BAIXAR PERFIL INSTAGRAM";
  }
});

document.getElementById("schedule-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const button = form.querySelector("button[type='submit']");
  button.disabled = true;

  try {
    await fetchJSON("/api/schedules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: data.get("name"),
        theme: data.get("theme"),
        quantity: Number(data.get("quantity")),
        hour: Number(data.get("hour")),
        minute: Number(data.get("minute")),
      }),
    });
    form.reset();
    loadSchedules();
  } catch (error) {
    alert(error.message);
  } finally {
    button.disabled = false;
  }
});

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(1)} ${units[unit]}`;
}

async function loadDashboard() {
  const data = await fetchJSON("/api/dashboard");
  const grid = document.getElementById("dashboard-grid");
  grid.innerHTML = `
    <div class="stat-card"><span>Clusters</span><strong>${data.clusters}</strong></div>
    <div class="stat-card"><span>Armazenamento</span><strong>${formatBytes(data.storage_bytes)}</strong></div>
    <div class="stat-card"><span>Espaço livre</span><strong>${formatBytes(data.storage?.free_bytes || 0)}</strong></div>
    <div class="stat-card"><span>Limite</span><strong>${data.storage?.limit_bytes ? formatBytes(data.storage.limit_bytes) : "sem limite"}</strong></div>
    <div class="stat-card"><span>Disco</span><strong>${data.storage?.ready ? "OK" : "ATENÇÃO"}</strong></div>
    <div class="stat-card"><span>Fila</span><strong>${data.queue_size}</strong></div>
    <div class="stat-card"><span>Jobs ativos</span><strong>${data.queue_active}</strong></div>
    <div class="stat-card"><span>Webhooks</span><strong>${data.webhooks_active}</strong></div>
  `;

  const sourcesHtml = (data.sources || []).map((item) => `<li>${item.source}: ${item.count}</li>`).join("");
  grid.innerHTML += `<article class="job-card span-all"><h3>Fontes</h3><ul class="source-list">${sourcesHtml || "<li>Sem dados</li>"}</ul></article>`;

  const hooks = await fetchJSON("/api/webhooks");
  const container = document.getElementById("webhooks-list");
  container.innerHTML = hooks.length
    ? hooks.map((hook) => `<article class="job-card"><h3>${hook.name}</h3><p class="job-meta">${hook.url}</p><span class="status-pill ${hook.enabled ? "status-completed" : "status-failed"}">${hook.enabled ? "ativo" : "pausado"}</span></article>`).join("")
    : "<p class='result-count'>Nenhum webhook configurado.</p>";
}

document.getElementById("webhook-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  await fetchJSON("/api/webhooks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: data.get("name"),
      url: data.get("url"),
      events: ["collection.completed", "video.indexed"],
    }),
  });
  form.reset();
  loadDashboard();
});

document.getElementById("run-cluster").addEventListener("click", async () => {
  await fetchJSON("/api/admin/cluster", { method: "POST" });
  alert("Clustering executado.");
  loadDashboard();
});

document.getElementById("load-duplicates").addEventListener("click", async () => {
  const data = await fetchJSON("/api/admin/duplicates");
  const container = document.getElementById("duplicates-list");
  if (!data.groups.length) {
    container.innerHTML = "<p class='result-count'>Nenhum grupo duplicado encontrado.</p>";
    return;
  }
  container.innerHTML = data.groups.map((group) => `
    <article class="job-card">
      <h3>${group.count} vídeos similares</h3>
      <p class="job-meta">${group.videos.map((video) => `${video.source || ""}: ${video.title || video.video_id}`).join(" · ")}</p>
    </article>
  `).join("");
});

document.getElementById("load-clusters").addEventListener("click", async () => {
  const data = await fetchJSON("/api/media/clusters");
  const container = document.getElementById("clusters-list");
  if (!data.clusters.length) {
    container.innerHTML = "<p class='result-count'>Nenhum cluster. Execute o clustering primeiro.</p>";
    return;
  }
  container.innerHTML = data.clusters.map((cluster) => `
    <article class="job-card">
      <h3>Cluster #${cluster.cluster_id} · ${cluster.count} itens</h3>
      <p class="job-meta">${cluster.theme || "sem tema"} · ${cluster.videos.map((video) => video.title || video.video_id).join(" · ")}</p>
    </article>
  `).join("");
});

document.getElementById("load-styles").addEventListener("click", async () => {
  const data = await fetchJSON("/api/media/styles");
  const container = document.getElementById("styles-list");
  const section = (title, items) => `
    <article class="job-card">
      <h3>${title}</h3>
      <p class="job-meta">${(items || []).slice(0, 12).map((item) => `${item.name}: ${item.count}`).join(" · ") || "sem dados"}</p>
    </article>`;
  container.innerHTML = [
    section("Tipos de conteúdo", data.content_types),
    section("Emoções", data.emotions),
    section("Ritmo", data.paces),
    section("Cores dominantes", data.dominant_colors),
  ].join("");
});

document.getElementById("load-objects").addEventListener("click", async () => {
  const data = await fetchJSON("/api/media/objects?limit=40");
  const container = document.getElementById("objects-list");
  if (!data.objects.length) {
    container.innerHTML = "<p class='result-count'>Nenhum objeto indexado ainda.</p>";
    return;
  }
  container.innerHTML = `
    <article class="job-card">
      <h3>${data.total_objects} objetos únicos</h3>
      <p class="job-meta">${data.objects.map((item) => `${item.object} (${item.count})`).join(" · ")}</p>
    </article>`;
});

document.getElementById("load-cache-stats").addEventListener("click", async () => {
  const data = await fetchJSON("/api/media/cache/stats");
  const container = document.getElementById("objects-list");
  container.innerHTML = `
    <article class="job-card">
      <h3>Cache semântico</h3>
      <p class="job-meta">${data.enabled ? "ativo" : "desligado"} · ${data.entries} entradas · ${data.total_hits} hits · TTL ${data.ttl_seconds}s</p>
    </article>`;
});

document.getElementById("load-plugins").addEventListener("click", async () => {
  const data = await fetchJSON("/api/media/plugins");
  const container = document.getElementById("plugins-list");
  if (!data.plugins.length) {
    container.innerHTML = "<p class='result-count'>Nenhum plugin registrado.</p>";
    return;
  }
  container.innerHTML = data.plugins.map((plugin) => `
    <article class="job-card">
      <h3>${plugin.label} <span class="status-pill ${plugin.enabled ? "status-completed" : "status-failed"}">${plugin.enabled ? "ON" : "OFF"}</span></h3>
      <p class="job-meta">${plugin.name} · ${plugin.priority} · ${plugin.description}</p>
      ${plugin.requires_deps.length ? `<p class="job-meta">deps: ${plugin.requires_deps.join(", ")}</p>` : ""}
    </article>
  `).join("") + `<p class="result-count">${data.enabled_count}/${data.total} ativos — ligue no .env e reanalise mídias</p>`;
});

document.getElementById("load-scale").addEventListener("click", async () => {
  const data = await fetchJSON("/health/scale");
  const container = document.getElementById("scale-list");
  container.innerHTML = `
    <article class="job-card">
      <h3>Infraestrutura</h3>
      <p class="job-meta">DB: ${data.database?.dialect} (${data.database?.url_scheme})</p>
      <p class="job-meta">Storage: ${data.storage?.backend} · ${data.storage?.ready ? "ok" : "pendente"}</p>
      <p class="job-meta">Fila: ${data.queue?.backend} · size ${data.queue?.size} · active ${data.queue?.active}</p>
      <p class="job-meta">API: ${data.api?.legacy} ≡ ${data.api?.versioned}</p>
    </article>`;
});

document.getElementById("preview-cleanup").addEventListener("click", async () => {
  const data = await fetchJSON("/api/admin/storage/cleanup?dry_run=true", { method: "POST" });
  document.getElementById("cleanup-list").innerHTML = `
    <article class="job-card">
      <h3>Limpeza segura de temporários</h3>
      <p class="job-meta">${data.files} arquivos antigos · ${formatBytes(data.bytes)} recuperáveis</p>
      <button id="confirm-cleanup" ${data.files ? "" : "disabled"}>Limpar agora</button>
    </article>`;
  document.getElementById("confirm-cleanup")?.addEventListener("click", async () => {
    if (!confirm("Remover somente os arquivos temporários antigos listados?")) return;
    const result = await fetchJSON("/api/admin/storage/cleanup?dry_run=false", { method: "POST" });
    alert(`${result.files} arquivos temporários removidos.`);
    loadDashboard();
  });
});

loadStats();
const savedTab = sessionStorage.getItem("mediaos_tab") || "collect";
activateTab(savedTab);
setInterval(() => {
  const jobsTab = document.querySelector('.tab[data-tab="jobs"]');
  if (jobsTab.classList.contains("active")) {
    loadJobs();
    loadStats();
  }
}, 2000);
