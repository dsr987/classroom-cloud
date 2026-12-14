const match = location.pathname.match(/^\/pc\/(\d+)$/);
const pcId = match ? Number(match[1]) : 0;
const host = document.getElementById("materials");
document.getElementById("pc-label").textContent = pcId ? "Компьютер " + pcId : "Рабочее место";
document.getElementById("page-title").textContent = pcId ? "Задания · компьютер " + pcId : "Задания";

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}
function dateText(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("ru-RU");
}
async function refreshMaterials() {
  try {
    const response = await fetch("/api/materials?pc_id=" + pcId, {cache:"no-store"});
    if (!response.ok) throw new Error("Не удалось загрузить задания");
    const items = await response.json();
    if (!items.length) {
      host.innerHTML = '<section class="panel empty"><strong>Пока нет заданий</strong>Когда учитель опубликует материал, он появится здесь.</section>';
      return;
    }
    host.innerHTML = items.map(item => {
      let content = "";
      if (item.kind === "text") content = '<div class="content">' + esc(item.body) + '</div>';
      if (item.kind === "link") content = '<a href="' + esc(item.body) + '" target="_blank" rel="noopener noreferrer">' + esc(item.body) + '</a>';
      if (item.kind === "file") content = '<a class="download" href="' + esc(item.download_url) + '?pc_id=' + pcId + '">Скачать файл: ' + esc(item.original_name) + '</a>';
      return '<article class="student-card"><h2>' + esc(item.title) + '</h2><div class="date">' + esc(dateText(item.created_at)) + '</div>' + content + '</article>';
    }).join("");
  } catch (error) {
    host.innerHTML = '<section class="panel empty"><strong>Нет соединения с сервером</strong>' + esc(error.message) + '. Обновите страницу или сообщите учителю.</section>';
  }
}
async function startStudentPage() {
  try {
    const response = await fetch("/api/classroom", {cache:"no-store"});
    const settings = await response.json();
    if (!response.ok || !Number.isInteger(settings.computer_count) || pcId < 1 || pcId > settings.computer_count) {
      host.textContent = "Неизвестный номер рабочего места.";
      return;
    }
    await refreshMaterials();
    const events = new EventSource("/api/events?pc_id=" + pcId);
    events.addEventListener("refresh", refreshMaterials);
    events.onerror = () => document.querySelector(".live").innerHTML = '<i style="background:#d49b37"></i> Переподключение…';
    events.onopen = () => document.querySelector(".live").innerHTML = '<i></i> Подключено';
  } catch (error) {
    host.textContent = "Не удалось получить настройки класса. Обновите страницу.";
  }
}
startStudentPage();
