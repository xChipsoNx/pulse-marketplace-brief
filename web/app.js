"use strict";
const $ = (id) => document.getElementById(id);
const paths = {
  settings:
    "M14 3l1 2 3 1 2 0 2 4-2 2v2l1 2-3 4-3-1-2 2h-4l-1-2-3-1-2 0-2-4 2-2v-2L2 8l3-4 3 1 2-2z M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  upload: "M4 15v5h16v-5M12 16V3m-6 6 6-6 6 6",
  download: "M4 15v5h16v-5M12 3v13m-5-5 5 5 5-5",
  spark:
    "M10 4Q10 13 2 14Q10 15 10 22Q11 15 18 14Q11 13 10 4ZM19 2v7m-3.5-3.5h7",
  send: "M2 11 22 3l-5 18-6-6-4 3 1-5zM8 13l9-6-6 8",
  date: "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4",
  file: "M5 3h10l4 4v14H5zM5 10h14m-14 5h14m-9-5v11",
  money: "M5 3h14v18l-3-2-4 2-4-2-3 2zM9 8h6m-6 5h4",
  bag: "M4 8h16l1 13H3zM9 10V6a3 3 0 0 1 6 0v4",
  ad: "M3 9h6l11-5v15L9 14H3zM6 14l2 6h3l-2-6m0-5v5",
  alert: "M12 3 2 21h20zM12 10v4m0 3v.2",
  arrow: "M9 6l6 6-6 6",
  mug: "M4 6h13v10a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM17 8h2a3 3 0 0 1 0 6h-2M7 10v5",
  rug: "M5 5h14v14H5zM8 8h8v8H8zM7 3v2m5-2v2m5-2v2M7 19v2m5-2v2m5-2v2",
  vase: "M9 3h6c-3 8 5 7 3 15q-1 4-6 3-5 1-6-3C4 10 12 11 9 3zM7 13h10",
  basket: "M3 10h18l-3 10H6zM7 10l4-7m6 7-4-7M9 13l1 4m5-4-1 4",
  box: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4m-9 4v10",
};
const svg = (k) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`;
const icon = (k) => "<i>" + svg(k) + "</i>";
document
  .querySelectorAll("[data-i]")
  .forEach((i) => (i.innerHTML = svg(i.dataset.i)));
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
const num = (n) => n.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
const money = (n) => num(n) + " ₽",
  last = (a) => a.at(-1);
let report,
  ready,
  showAll = false,
  filename = "sample.csv",
  timer,
  sent = false;
const modal = document.querySelector("dialog");
$("close").onclick = () => modal.close();
function dialog(title, html) {
  $("title").textContent = title;
  $("content").innerHTML = html;
  modal.showModal();
}
function toast(text) {
  clearTimeout(timer);
  $("toast").hidden = false;
  $("toast").textContent = text;
  timer = setTimeout(() => ($("toast").hidden = true), 5500);
}
async function call(path, body) {
  const res = await fetch(
    "/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          body: body instanceof File ? body : JSON.stringify(body),
        },
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.error || "Ошибка сервера");
  return data;
}
function error(e) {
  if (modal.open) modal.close();
  toast(
    e instanceof TypeError
      ? "Нет связи с сервером. Проверьте запуск server.py."
      : e.message,
  );
}
const colors = [
  ["#6950ed", "#f0edff"],
  ["#109d83", "#e0f7f0"],
  ["#3479d7", "#e7f2ff"],
  ["#db7240", "#fff0e4"],
];
function theme(i) {
  return `--color:${colors[i][0]};--tint:${colors[i][1]}`;
}
function plot(values, i) {
  const max = Math.max(...values),
    min = Math.min(...values);
  const pts = values.map((v, j) => [
    4 + (92 * j) / (values.length - 1),
    max === min ? 21 : 34 - (28 * (v - min)) / (max - min),
  ]);
  const d = "M" + pts.join(" L");
  return `<svg class="plot" viewBox="0 0 100 44"><title>${values.map(num).join(" → ")}</title><defs><linearGradient id="g${i}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".22"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><g color="var(--color)"><path d="${d} V44H4Z" fill="url(#g${i})"/><path d="${d}" stroke="currentColor" fill="none" stroke-width="2.6" stroke-linejoin="round"/>${pts.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.7" fill="currentColor"/>`).join("")}</g></svg>`;
}
function draw() {
  const r = report,
    t = r.totals;
  $("subtitle").innerHTML =
    icon("date") +
    new Date(
      r.date.split(".").reverse().join("-") + "T12:00:00",
    ).toLocaleDateString("ru-RU", {
      day: "numeric",
      month: "long",
      year: "numeric",
    }) +
    " · Сравнение со вчерашним днём";
  $("source").innerHTML =
    icon("file") + esc(filename) + " · " + t[0].day + " — " + last(t).day;
  $("metrics").innerHTML = [
    "Выручка",
    "Заказы",
    "Расходы на рекламу",
    "Требуют внимания",
  ]
    .map((name, i) => {
      const values = t.map((row) => row[["revenue", "orders", "ad"][i]]),
        v = last(values),
        prev = values.at(-2);
      const diff = prev ? ((v - prev) / prev) * 100 : null;
      const note =
        i === 3
          ? r.signals +
            " " +
            (r.signals === 1
              ? "сигнал"
              : r.signals > 1 && r.signals < 5
                ? "сигнала"
                : "сигналов") +
            " по правилам"
          : diff === null
            ? "Нет базы сравнения"
            : `<em style="color:${diff === 0 ? "#697288" : diff > 0 !== (i === 2) ? "#108068" : "#c84656"}">${diff > 0 ? "↑ " : diff < 0 ? "↓ " : ""}${num(+Math.abs(diff).toFixed(1))}%</em> за день`;
      return `<div class="metric" style="${theme(i)}"><label>${icon(["money", "bag", "ad", "alert"][i])}${name}</label><div class="number">${i === 3 ? r.affected + " из " + r.count : i === 1 ? num(v) : money(v)}</div><small>${note}</small>${i === 3 ? "" : plot(values, i)}</div>`;
    })
    .join("");
  $("issues").innerHTML = "С сигналами <span>" + r.affected + "</span>";
  $("all").innerHTML = "Все товары <span>" + r.count + "</span>";
  rows();
  $("status").textContent = {
    local: "По правилам",
    verified: "AI · проверено",
    fallback: "Резервный план",
  }[r.mode];
  $("plan").innerHTML =
    r.products
      .slice(0, 4)
      .filter((p) => p.facts.length)
      .map(
        (p, i) =>
          `<div class="step"><b>${i + 1}</b><div><span>${esc(p.sku)}</span><p>${esc(p.action)}</p></div></div>`,
      )
      .join("") || '<p class="box">По заданным правилам отклонений нет.</p>';
  if (r.affected > 4)
    $("plan").innerHTML +=
      "<small>Ещё в сводке: " + (r.affected - 4) + "</small>";
  $("notice").textContent =
    r.mode === "fallback"
      ? r.notice
      : r.mode === "verified"
        ? "Для каждого товара проверено допустимое действие. Все цифры рассчитаны в Python."
        : "";
  $("ai").disabled = !r.affected;
  $("ai").innerHTML =
    icon("spark") +
    (r.mode === "verified" ? "Как проверен AI" : "Подобрать действия с AI");
  $("preview").innerHTML =
    icon("send") + (sent ? "Отправлено · посмотреть" : "Сводка в Telegram");
  $("foot").textContent = "Локальный отчёт · out/brief.txt";
}
function rows() {
  $("issues").classList.toggle("active", !showAll);
  $("all").classList.toggle("active", showAll);
  $("rows").innerHTML =
    '<div class="row"><span>Товар</span><span>Сигналы</span><span>Заказы</span></div>' +
    report.products
      .map((p, i) => {
        if (!showAll && !p.facts.length) return "";
        const kind = p.sku.split("-")[0].toLowerCase(),
          thumb = ["mug", "rug", "basket", "vase"].includes(kind)
            ? kind
            : "box";
        const delta = last(p.orders) - p.orders.at(-2);
        const labels = p.facts.map((f, j) =>
          p.priorities[j] === 1
            ? "Запас " + f.split(" ")[2].replace(".", ",") + " дн."
            : p.priorities[j] === 2
              ? last(p.revenue)
                ? "ДРР " + f.split(" ")[2].replace(".", ",")
                : "Реклама без выручки"
              : "Заказы −" + f.split(" ")[3],
        );
        return `<button class="row" data-product="${i}"><span class="product"><i class="thumb" style="${theme([3, 0, 1, 2][i % 4])}">${svg(thumb)}</i>${esc(p.sku)}</span><span>${labels.map((l, j) => `<span class="tag t${p.priorities[j]}">${l}</span>`).join("") || '<span class="tag t0">В норме</span>'}</span><span><b>${num(last(p.orders))}</b><small>${delta > 0 ? "+" : ""}${delta} за день</small></span>${icon("arrow")}</button>`;
      })
      .join("");
  if (!showAll && !report.affected)
    $("rows").innerHTML =
      '<p class="box">Отклонений нет. Посмотрите все товары.</p>';
  document
    .querySelectorAll("[data-product]")
    .forEach(
      (b) => (b.onclick = () => details(report.products[b.dataset.product])),
    );
}
function details(p) {
  const avg = (a) => a.reduce((x, y) => x + y, 0) / a.length,
    mean = avg(p.orders),
    base = avg(p.orders.slice(0, -1)),
    rev = last(p.revenue);
  const formulas = [
    mean
      ? num(last(p.stock)) +
        " / " +
        num(mean) +
        " ≈ " +
        num(last(p.stock) / mean) +
        " дн."
      : "Нет заказов для оценки",
    rev
      ? money(last(p.ad)) +
        " / " +
        money(rev) +
        " ≈ " +
        num((last(p.ad) / rev) * 100) +
        "%"
      : "Нулевая выручка, ДРР не определена",
    base
      ? "(" +
        num(base) +
        " − " +
        num(last(p.orders)) +
        ") / " +
        num(base) +
        " ≈ " +
        num(((base - last(p.orders)) / base) * 100) +
        "%"
      : "Нет базы сравнения",
  ];
  dialog(
    p.sku,
    `<table><tr><th>Показатель</th>${report.totals.map((d) => "<th>" + d.day + "</th>").join("")}</tr>${["orders", "revenue", "ad", "stock"].map((k, j) => "<tr><td>" + ["Заказы", "Выручка, ₽", "Реклама, ₽", "Остаток"][j] + "</td>" + p[k].map((v) => "<td>" + num(v) + "</td>").join("") + "</tr>").join("")}</table><div class="box">${formulas.map((f, j) => "<b>" + ["Запас < 7 дней", "ДРР > 15% или расходы без выручки", "Падение заказов ≥ 30%"][j] + "</b>" + (p.priorities.includes(j + 1) ? " · сигнал" : "") + "<br>" + f).join("<br><br>")}</div>${esc(p.action || "По заданным правилам отклонений нет.")}`,
  );
  if (mean && p.priorities.includes(1)) {
    $("content").insertAdjacentHTML(
      "beforeend",
      '<div class="box"><b>Сколько довезти?</b><p>Целевой запас на <strong id="days">7</strong> дн.</p><input aria-label="Целевой запас в днях" type="range" min="1" max="21" value="7" id="horizon"><b id="quantity"></b><p>При текущем темпе, без учёта поставок в пути. Один заказ — одна штука.</p></div>',
    );
    $("horizon").oninput = () => {
      const days = +$("horizon").value;
      $("days").textContent = days;
      $("quantity").textContent =
        "К пополнению ≈ " +
        num(
          Math.max(
            0,
            Math.ceil(
              (p.orders.reduce((a, b) => a + b, 0) * days) / p.orders.length,
            ) - last(p.stock),
          ),
        ) +
        " шт.";
    };
    $("horizon").oninput();
  }
}
$("issues").onclick = () => {
  showAll = false;
  rows();
};
$("all").onclick = () => {
  showAll = true;
  rows();
};
function settings() {
  const code = "pulse-" + crypto.randomUUID().replaceAll("-", "").slice(0,12);
  dialog(
    "Подключения",
    `<p>${ready.storage_error ? "Ошибка чтения настроек Windows." : ready.persistent ? "Подключения сохраняются в Диспетчере учётных данных Windows для вашей учётной записи." : "Настройки действуют до остановки сервера."} Пустое поле оставляет прежнее значение.</p><form autocomplete="off"><label>Ключ Groq · ${ready.ai ? "задан" : "не задан"}<input type="password" id="groq" autocomplete="new-password"></label><label>Токен Telegram-бота<input type="password" id="token" autocomplete="new-password"></label><div class="box">Отправьте своему боту в личном чате этот код отдельным сообщением <b style="user-select:all">${code}</b><button type="button" id="findChat">Найти ID чата</button><div role="status" id="pairInfo"></div></div><label>ID чата · Telegram ${ready.tg ? "настроен" : "не настроен"}<input id="chat" type="password" autocomplete="new-password"></label><p>По запросу AI в Groq передаются сигналы, заказы и остаток без артикулов. Telegram получает текст только после подтверждения.</p><button class="primary">Сохранить</button></form>${ready.saved || ready.storage_error ? '<button id="forget" type="button">Забыть сохранённые подключения</button>' : ""}`,
  );
  if ($("forget")) $("forget").onclick = async () => {
    if (!window.confirm("Удалить сохранённые настройки Groq и Telegram на этом компьютере?")) return;
    try {
      ready = await call("forget", {});
      modal.close();
      toast("Настройки удалены. Переменные окружения сохраняют действие.");
    } catch (e) { error(e); }
  };
  const lookup = $("findChat"), info = $("pairInfo"), field = $("chat"), token = $("token");
  token.oninput = () => { field.value = ""; info.textContent = ""; };
  lookup.onclick = async () => {
    lookup.disabled = token.disabled = true;
    info.textContent = "Проверяем сообщения бота…";
    try {
      const result = await call("find-chat", {token: token.value, code});
      field.value = result.chat_id;
      info.textContent = "Личный чат найден. ID подставлен. Нажмите «Сохранить».";
    } catch (e) {
      info.textContent = e.message;
    } finally {
      lookup.disabled = token.disabled = false;
    }
  };
  document.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      ready = await call("config", {
        GROQ_API_KEY: $("groq").value,
        TELEGRAM_BOT_TOKEN: $("token").value,
        TELEGRAM_CHAT_ID: $("chat").value,
      });
      modal.close();
      toast(ready.persistent ? "Настройки сохранены в Windows" : "Настройки действуют до остановки сервера");
    } catch (e) {
      error(e);
    }
  };
}
modal.onclose = () => {
  $("content").replaceChildren();
};
$("settings").onclick = settings;
$("upload").onclick = () => $("file").click();
async function load(file) {
  try {
    const next = await call(file ? "upload" : "sample", file || {});
    filename = file ? file.name : "sample.csv";
    report = next;
    sent = showAll = false;
    draw();
  } catch (e) {
    error(e);
  }
}
$("file").onchange = (e) => {
  const f = e.target.files[0];
  if (f) load(f);
  e.target.value = "";
};
$("source").onclick = () => {
  dialog(
    "Источник данных",
    "<p>" +
      esc(filename) +
      " · " +
      report.count +
      ' SKU</p><p>CSV в UTF-8 или Windows-1251. Разделитель — запятая или точка с запятой. Нужны данные по каждому товару за два или три последовательных дня.</p><a download href="/sample.csv">Скачать пример CSV</a><button id="sample">Вернуться к примеру</button>',
  );
  $("sample").onclick = () => {
    modal.close();
    load();
  };
};
$("download").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([report.text], { type: "text/plain;charset=utf-8" }),
  );
  a.download = "brief.txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("ai").onclick = async () => {
  if (report.mode === "verified")
    return dialog(
      "Проверка AI",
      "<p>Groq выбрал следующее действие для каждого товара. Python сверил точное множество идентификаторов и проверил индекс каждого действия. Ответ с пропусками, повторами или лишними полями отклоняется целиком.</p><p>Факты, приоритеты и цифры берутся из расчётов. Проверка не гарантирует, что выбранный совет оптимален.</p>",
    );
  if (!ready.ai) return settings();
  dialog(
    "Подобрать действия с AI",
    '<p>Передать в Groq обезличенные сигналы, заказы и остатки по проблемным товарам? Исходный CSV и артикулы останутся на компьютере.</p><button class="primary" id="run">Подобрать действия</button>',
  );
  $("run").onclick = async () => {
    const b = $("run"),
      id = report.id;
    b.disabled = true;
    b.textContent = "Проверяем рекомендации…";
    try {
      const next = await call("ai", { id });
      if (report.id !== id) return;
      report = next;
      sent = false;
      modal.close();
      draw();
    } catch (e) {
      error(e);
    }
  };
};
$("preview").onclick = () => {
  dialog(
    "Сводка в Telegram",
    "<pre>" +
      esc(report.text) +
      '</pre><button id="send" class="primary">' +
      (sent
        ? "Уже отправлено"
        : ready.tg
          ? "Отправить в Telegram"
          : "Настроить Telegram") +
      "</button>",
  );
  $("send").disabled = sent;
  $("send").onclick = async () => {
    if (!ready.tg) return settings();
    const b = $("send"),
      id = report.id;
    b.disabled = true;
    b.textContent = "Отправляем…";
    try {
      const result = await call("send", { id });
      if (report.id === id) {
        sent = true;
        modal.close();
        draw();
      }
      toast("Telegram подтвердил отправку · № " + result.message_id);
    } catch (e) {
      error(e);
    }
  };
};
call("status")
  .then((x) => {
    ready = x;
    return load();
  })
  .catch(error);
