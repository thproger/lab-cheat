const messagesEl = document.getElementById("messages");
const emptyStateEl = document.getElementById("empty-state");
const emptyUploadBtn = document.getElementById("empty-upload-btn");
const formEl = document.getElementById("chat-form");
const promptEl = document.getElementById("prompt-input");
const fileInputEl = document.getElementById("file-input");
const attachmentBarEl = document.getElementById("attachment-bar");
const attachmentBadgeEl = document.getElementById("attachment-badge");
const clearAttachmentBtn = document.getElementById("clear-attachment-btn");
const sendBtn = document.getElementById("send-btn");
const settingsPanel = document.getElementById("settings-panel");
const toggleSettingsBtn = document.getElementById("toggle-settings-btn");
const historyListEl = document.getElementById("history-list");
const newChatBtn = document.getElementById("new-chat-btn");
const modeEl = document.getElementById("mode");
const reportOnlyFields = document.getElementById("report-only-fields");
const dropZoneEl = document.getElementById("drop-zone");
const dropOverlayEl = document.getElementById("drop-overlay");
const lightboxEl = document.getElementById("lightbox");
const lightboxImgEl = document.getElementById("lightbox-img");

let selectedFile = null;
let reuseRunId = null;
let reuseFileLabel = null;
let dragCounter = 0;

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function scrollBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function hideEmptyState() {
  if (emptyStateEl) emptyStateEl.classList.add("hidden");
}

function updateAttachmentBar() {
  if (selectedFile) {
    attachmentBadgeEl.textContent = `Файл: ${selectedFile.name}`;
    attachmentBarEl.classList.remove("hidden");
  } else if (reuseRunId && reuseFileLabel) {
    attachmentBadgeEl.textContent = `Версія на основі: ${reuseFileLabel}`;
    attachmentBarEl.classList.remove("hidden");
  } else {
    attachmentBarEl.classList.add("hidden");
  }
}

function setSelectedFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".docx")) {
    const errCard = addBotCard(`<span class="badge err">Помилка</span><div class="error-box">Підтримуються лише файли формату .docx</div>`);
    return errCard;
  }
  selectedFile = file;
  reuseRunId = null;
  reuseFileLabel = null;
  updateAttachmentBar();
  promptEl.focus();
}

function setReuseRun(run) {
  selectedFile = null;
  fileInputEl.value = "";
  reuseRunId = run.run_id;
  reuseFileLabel = run.source_file_name || run.theme || run.run_id;
  updateAttachmentBar();
  promptEl.placeholder = "Напиши, що змінити або додати в новій версії...";
  promptEl.focus();
}

function addUserCard(text, fileLabel) {
  hideEmptyState();
  const wrap = document.createElement("div");
  wrap.className = "msg user";
  const card = document.createElement("div");
  card.className = "msg-card";
  const parts = [];
  if (fileLabel) parts.push(`<div class="user-file-tag">${escapeHtml(fileLabel)}</div>`);
  if (text) parts.push(`<div>${escapeHtml(text).replaceAll("\n", "<br>")}</div>`);
  card.innerHTML = parts.join("");
  wrap.appendChild(card);
  messagesEl.appendChild(wrap);
  scrollBottom();
}

function addBotCard(html) {
  hideEmptyState();
  const wrap = document.createElement("div");
  wrap.className = "msg bot";
  const card = document.createElement("div");
  card.className = "msg-card";
  card.innerHTML = html;
  wrap.appendChild(card);
  messagesEl.appendChild(wrap);
  scrollBottom();
  return card;
}

function renderRunCard(cardEl, data) {
  const ok = data.status === "completed";
  const badgeClass = ok ? "ok" : "err";
  const badgeText = ok ? "Готово" : "Помилка";
  const title = data.theme || data.run_id || "Результат";
  const metaParts = [];
  if (data.work_number) metaParts.push(`ЛР №${data.work_number}`);
  if (data.attempt) metaParts.push(`Спроб: ${data.attempt}`);
  if (data.run_id) metaParts.push(data.run_id);

  let html = `
    <div class="card-head">
      <div class="card-title-row">
        <span class="badge ${badgeClass}">${badgeText}</span>
        <span class="run-title">${escapeHtml(title)}</span>
      </div>
      <span class="run-meta">${escapeHtml(metaParts.join(" · "))}</span>
    </div>
  `;

  if (data.error) {
    html += `<div class="error-box">${escapeHtml(data.error)}</div>`;
  }

  if (data.image_urls && data.image_urls.length) {
    for (const url of data.image_urls) {
      html += `<img class="result-shot" src="${escapeHtml(url)}" alt="Результат виконання">`;
    }
  }

  if (data.generated_files && data.generated_files.length && data.run_id) {
    html += `<div class="file-chips">`;
    for (const file of data.generated_files) {
      html += `<button type="button" class="code-chip" data-run="${escapeHtml(data.run_id)}" data-file="${escapeHtml(file)}">${escapeHtml(file)}</button>`;
    }
    html += `</div><div class="code-slot"></div>`;
  }

  html += `<div class="actions-row">`;
  if (data.report_url) {
    html += `<a class="btn-download" href="${escapeHtml(data.report_url)}" download>Завантажити .docx</a>`;
  }
  if (data.can_reuse_file) {
    html += `<button type="button" class="btn-revision">Нова версія з уточненням</button>`;
  }
  html += `</div>`;

  cardEl.innerHTML = html;

  cardEl.querySelectorAll(".result-shot").forEach((img) => {
    img.addEventListener("click", () => {
      lightboxImgEl.src = img.src;
      lightboxEl.classList.remove("hidden");
    });
  });

  const revBtn = cardEl.querySelector(".btn-revision");
  if (revBtn) {
    revBtn.addEventListener("click", () => setReuseRun(data));
  }

  cardEl.querySelectorAll(".code-chip").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const slot = cardEl.querySelector(".code-slot");
      cardEl.querySelectorAll(".code-chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");

      const encodedPath = btn.dataset.file.split("/").map(encodeURIComponent).join("/");
      const res = await fetch(`/api/runs/${encodeURIComponent(btn.dataset.run)}/files/${encodedPath}`);
      if (!res.ok) {
        slot.innerHTML = `<div class="error-box">Не вдалося відкрити файл (${res.status}).</div>`;
        return;
      }
      const payload = await res.json();
      slot.innerHTML = `
        <div class="code-viewer">
          <div class="code-viewer-head">
            <span>${escapeHtml(payload.name)}</span>
            <button type="button" class="copy-btn">Копіювати</button>
          </div>
          <pre class="code-pre">${escapeHtml(payload.content)}</pre>
        </div>
      `;
      const copyBtn = slot.querySelector(".copy-btn");
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(payload.content);
          copyBtn.textContent = "Скопійовано";
          setTimeout(() => { copyBtn.textContent = "Копіювати"; }, 1200);
        } catch (_) {}
      });
      scrollBottom();
    });
  });

  scrollBottom();
}

async function loadDefaults() {
  try {
    const res = await fetch("/api/defaults");
    if (!res.ok) return;
    const d = await res.json();
    document.getElementById("discipline").value = d.discipline || "";
    document.getElementById("teacher").value = d.teacher || "";
    document.getElementById("reglaments").value = d.reglaments || "";
    document.getElementById("model").value = d.model || "";
    document.getElementById("variant").value = d.variant || 1;
    document.getElementById("max_retries").value = d.max_retries || 2;
  } catch (_) {}
}

async function loadHistory() {
  try {
    const res = await fetch("/api/runs");
    if (!res.ok) return;
    const { runs } = await res.json();
    historyListEl.innerHTML = "";
    if (!runs || !runs.length) {
      historyListEl.innerHTML = `<div class="history-meta">Ще немає запусків</div>`;
      return;
    }
    for (const run of runs) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "history-item";
      const dotClass = run.status === "completed" ? "ok" : "err";
      const title = (run.theme || run.run_id || "").replace(/\s+/g, " ").trim();
      const subtitle = [run.work_number ? `ЛР №${run.work_number}` : null, run.run_id].filter(Boolean).join(" · ");
      btn.innerHTML = `
        <span class="history-title"><span class="dot ${dotClass}"></span>${escapeHtml(title)}</span>
        <span class="history-meta">${escapeHtml(subtitle)}</span>
      `;
      btn.addEventListener("click", async () => {
        const freshRes = await fetch(`/api/runs/${encodeURIComponent(run.run_id)}`);
        const payload = freshRes.ok ? await freshRes.json() : run;
        const card = addBotCard("");
        renderRunCard(card, payload);
      });
      historyListEl.appendChild(btn);
    }
  } catch (_) {}
}

// Auto-resize textarea.
promptEl.addEventListener("input", () => {
  promptEl.style.height = "auto";
  promptEl.style.height = `${Math.min(180, promptEl.scrollHeight)}px`;
});

// Drag & Drop across the whole chat panel.
dropZoneEl.addEventListener("dragenter", (e) => {
  e.preventDefault();
  dragCounter += 1;
  dropOverlayEl.classList.remove("hidden");
});

dropZoneEl.addEventListener("dragover", (e) => {
  e.preventDefault();
});

dropZoneEl.addEventListener("dragleave", (e) => {
  e.preventDefault();
  dragCounter = Math.max(0, dragCounter - 1);
  if (dragCounter === 0) dropOverlayEl.classList.add("hidden");
});

dropZoneEl.addEventListener("drop", (e) => {
  e.preventDefault();
  dragCounter = 0;
  dropOverlayEl.classList.add("hidden");
  const files = e.dataTransfer ? e.dataTransfer.files : null;
  if (files && files.length) {
    setSelectedFile(files[0]);
  }
});

lightboxEl.addEventListener("click", () => {
  lightboxEl.classList.add("hidden");
  lightboxImgEl.src = "";
});

emptyUploadBtn.addEventListener("click", () => fileInputEl.click());
toggleSettingsBtn.addEventListener("click", () => settingsPanel.classList.toggle("hidden"));
modeEl.addEventListener("change", () => {
  reportOnlyFields.classList.toggle("hidden", modeEl.value !== "report_only");
});

fileInputEl.addEventListener("change", () => {
  if (fileInputEl.files && fileInputEl.files[0]) {
    setSelectedFile(fileInputEl.files[0]);
  }
});

clearAttachmentBtn.addEventListener("click", () => {
  selectedFile = null;
  reuseRunId = null;
  reuseFileLabel = null;
  fileInputEl.value = "";
  promptEl.placeholder = "Опиши завдання або додай уточнення до прикріпленого файлу...";
  updateAttachmentBar();
});

newChatBtn.addEventListener("click", () => {
  selectedFile = null;
  reuseRunId = null;
  reuseFileLabel = null;
  fileInputEl.value = "";
  updateAttachmentBar();
  messagesEl.innerHTML = "";
  if (emptyStateEl) {
    emptyStateEl.classList.remove("hidden");
    messagesEl.appendChild(emptyStateEl);
  }
});

promptEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    formEl.requestSubmit();
  }
});

formEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  const prompt = promptEl.value.trim();
  if (!prompt && !selectedFile && !reuseRunId) return;

  const fileLabel = selectedFile
    ? selectedFile.name
    : (reuseRunId && reuseFileLabel ? `${reuseFileLabel} (нова версія)` : null);

  addUserCard(prompt, fileLabel);
  const statusCard = addBotCard(
    `<div class="card-head"><div class="card-title-row"><span class="badge wait">Виконується...</span><span class="run-title">Обробка запиту</span></div></div>
     <div class="run-meta">Структурування умови → генерація коду → запуск і знімок → оформлення .docx</div>`
  );

  const formData = new FormData();
  formData.append("mode", modeEl.value);
  formData.append("prompt", prompt);
  if (selectedFile) {
    formData.append("file", selectedFile, selectedFile.name);
  } else if (reuseRunId) {
    formData.append("reuse_run_id", reuseRunId);
  }

  for (const field of ["work_number", "variant", "discipline", "teacher", "reglaments", "model", "max_retries", "stdin_inputs", "theme", "code_dir", "images_dir"]) {
    formData.append(field, document.getElementById(field).value || "");
  }
  formData.append("auto_screenshot", document.getElementById("auto_screenshot").checked ? "true" : "false");
  formData.append("use_llm_parser", document.getElementById("use_llm_parser").checked ? "true" : "false");

  sendBtn.disabled = true;
  promptEl.value = "";
  promptEl.style.height = "auto";
  selectedFile = null;
  reuseRunId = null;
  reuseFileLabel = null;
  fileInputEl.value = "";
  updateAttachmentBar();

  try {
    const res = await fetch("/api/run", { method: "POST", body: formData });
    const data = await res.json();
    renderRunCard(statusCard, data);
    await loadHistory();
  } catch (err) {
    renderRunCard(statusCard, { status: "failed", error: String(err) });
  } finally {
    sendBtn.disabled = false;
  }
});

loadDefaults();
loadHistory();
