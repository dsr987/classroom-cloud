const $ = (id) => document.getElementById(id);
const loginPanel = $("login-panel");
const dashboard = $("dashboard");
const form = $("publish-form");
let computerCount = 6;

async function api(url, options = {}) {
  const response = await fetch(url, { credentials: "same-origin", ...options });
  if (response.status === 401) throw new Error("Сессия завершилась. Войдите снова.");
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Ошибка запроса");
  return data;
}

function renderTargets() {
  $("targets").innerHTML = Array.from({length: computerCount}, (_, i) => {
    const n = i + 1;
    return '<label class="target"><input type="checkbox" name="target" value="' + n + '" checked> Компьютер ' + n + '</label>';
  }).join("");
  $("computer-count-badge").textContent = computerCount + " рабочих мест";
  $("computer-count").value = computerCount;
}

async function loadClassroomSettings() {
  const settings = await api("/api/admin/settings");
  computerCount = settings.computer_count;
  renderTargets();
}

async function showDashboard() {
  loginPanel.classList.add("hidden");
  dashboard.classList.remove("hidden");
  $("logout").classList.remove("hidden");
  try { await loadClassroomSettings(); } catch (error) { $("settings-status").textContent = error.message; }
  await renderComputerLinks();
  loadHistory();
}

async function checkSession() {
  try { await api("/api/session"); await showDashboard(); }
  catch { loginPanel.classList.remove("hidden"); dashboard.classList.add("hidden"); }
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-error").textContent = "";
  try {
    await api("/api/login", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:$("password").value})});
    $("password").value = "";
    await showDashboard();
  } catch (error) { $("login-error").textContent = error.message; }
});

$("logout").addEventListener("click", async () => {
  try { await api("/api/logout", {method:"POST"}); } catch {}
  $("logout").classList.add("hidden");
  dashboard.classList.add("hidden");
  loginPanel.classList.remove("hidden");
});

$("classroom-settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = $("settings-status");
  const count = Number($("computer-count").value);
  if (!Number.isInteger(count) || count < 1 || count > 60) {
    status.textContent = "Введите целое число от 1 до 60.";
    return;
  }
  status.textContent = "Сохранение…";
  try {
    const result = await api("/api/admin/settings", {
      method:"PUT",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({computer_count:count})
    });
    computerCount = result.computer_count;
    renderTargets();
    await renderComputerLinks();
    status.textContent = "Сохранено. Активно рабочих мест: " + computerCount + ".";
  } catch (error) { status.textContent = error.message; }
});

async function renderComputerLinks() {
  const container = $("computer-links");
  try {
    const network = await api("/api/admin/network");
    const addresses = network.addresses || [];
    if (!addresses.length) {
      container.innerHTML = '<p class="muted">Не удалось автоматически определить LAN-IP. Откройте панель по адресу сетевого интерфейса учительского ПК.</p>';
      return;
    }
    container.innerHTML = Array.from({length:computerCount}, (_, i) => {
      const n = i + 1;
      const links = addresses.map(ip => {
        const url = "http://" + ip + ":" + network.port + "/pc/" + n;
        return '<a href="' + url + '" target="_blank" rel="noopener">' + url + '</a>';
      }).join("<br>");
      return '<div class="computer-card"><strong>Компьютер ' + n + '</strong>' + links + '</div>';
    }).join("");
  } catch (error) { container.textContent = error.message; }
}

$("kind").addEventListener("change", () => {
  const kind = $("kind").value;
  $("body-label").classList.toggle("hidden", kind === "file");
  $("file-label").classList.toggle("hidden", kind !== "file");
  $("body").required = kind !== "file";
  $("upload").required = kind === "file";
  $("body-label").firstChild.textContent = kind === "link" ? "Адрес ссылки" : "Текст задания";
  $("body").placeholder = kind === "link" ? "https://example.com" : "Введите условие или инструкции";
});

$("select-all").addEventListener("click", () => document.querySelectorAll('input[name="target"]').forEach(x => x.checked = true));
$("select-none").addEventListener("click", () => document.querySelectorAll('input[name="target"]').forEach(x => x.checked = false));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = $("form-status");
  const targets = [...document.querySelectorAll('input[name="target"]:checked')].map(x => x.value);
  if (!targets.length) { status.textContent = "Выберите хотя бы один компьютер."; return; }
  const data = new FormData(form);
  data.delete("target");
  targets.forEach(x => data.append("targets", x));
  status.textContent = "Публикация…";
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const result = await api("/api/admin/materials", {method:"POST",body:data});
    status.textContent = "Опубликовано для компьютеров: " + result.recipients.join(", ") + ".";
    form.querySelector('[name="title"]').value = "";
    $("body").value = "";
    $("upload").value = "";
    loadHistory();
  } catch (error) { status.textContent = error.message; }
  finally { submit.disabled = false; }
});

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}
function recipientLabel(ids) { return ids.length === computerCount ? "Все компьютеры" : ids.map(n => "ПК " + n).join(", "); }
function dateLabel(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("ru-RU");
}
async function loadHistory() {
  const history = $("history");
  try {
    const items = await api("/api/admin/materials");
    if (!items.length) { history.innerHTML = '<p class="muted">Публикаций пока нет.</p>'; return; }
    history.innerHTML = items.map(item => '<article class="history-item"><div><h3>' + escapeHtml(item.title) + '</h3><p>' + escapeHtml(recipientLabel(item.recipients)) + ' · ' + escapeHtml(item.kind === "file" ? item.original_name : item.kind === "link" ? item.body : "Текстовое задание") + '</p><div class="history-meta">' + escapeHtml(dateLabel(item.created_at)) + '</div></div><button class="delete-button" data-delete="' + escapeHtml(item.id) + '">Удалить</button></article>').join("");
    history.querySelectorAll("[data-delete]").forEach(button => button.addEventListener("click", async () => {
      if (!confirm("Удалить эту публикацию у всех получателей?")) return;
      try { await api("/api/admin/materials/" + encodeURIComponent(button.dataset.delete), {method:"DELETE"}); loadHistory(); }
      catch (error) { alert(error.message); }
    }));
  } catch (error) { history.textContent = error.message; }
}
$("refresh").addEventListener("click", async () => { await renderComputerLinks(); loadHistory(); });
checkSession();
