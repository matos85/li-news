const state = {
  profile: null,
  meta: null,
  selectedDay: isoDate(new Date()),
  calendarCursor: startOfMonth(new Date()),
  habits: [],
  entertainment: null,
  news: null,
  adaptation: null,
  loadingNews: false,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function isoDate(d) {
  const x = new Date(d);
  const y = x.getFullYear();
  const m = String(x.getMonth() + 1).padStart(2, "0");
  const day = String(x.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function startOfMonth(d) {
  return new Date(d.getFullYear(), d.getMonth(), 1);
}

function parseISO(s) {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function formatRu(dayIso) {
  return parseISO(dayIso).toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = "Ошибка запроса";
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
      if (Array.isArray(detail)) {
        detail = detail.map((e) => e.msg || JSON.stringify(e)).join("; ");
      }
    } catch (_) {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function renderProfileChip() {
  const chip = $("#profileChip");
  if (!state.profile) {
    chip.innerHTML = `<div><strong>Профиль не создан</strong><br><span>Укажите дату рождения и интересы</span></div>`;
    return;
  }
  const p = state.profile;
  chip.innerHTML = `
    <div>
      <strong>${escapeHtml(p.name)} · ${p.zodiac_emoji} ${escapeHtml(p.zodiac)}</strong><br>
      <span>${p.age} лет · интересы: ${p.interests.length ? p.interests.join(", ") : "не выбраны"}</span>
    </div>`;
}

function renderInterestChips(selected = []) {
  const box = $("#interestChips");
  const allowed = state.meta?.allowed_interests || [];
  box.innerHTML = allowed
    .map((tag) => {
      const on = selected.includes(tag) ? "is-on" : "";
      return `<button type="button" class="chip ${on}" data-interest="${escapeHtml(tag)}">${escapeHtml(tag)}</button>`;
    })
    .join("");
  $$(".chip", box).forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.classList.toggle("is-on");
    });
  });
}

function selectedInterests() {
  return $$("#interestChips .chip.is-on").map((b) => b.dataset.interest);
}

function renderCalendar() {
  const root = $("#calendarGrid");
  const label = $("#calendarMonth");
  const cursor = state.calendarCursor;
  label.textContent = cursor.toLocaleDateString("ru-RU", {
    month: "long",
    year: "numeric",
  });

  const firstDow = (new Date(cursor.getFullYear(), cursor.getMonth(), 1).getDay() + 6) % 7;
  const daysInMonth = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
  const today = isoDate(new Date());

  const cells = [];
  for (let i = 0; i < firstDow; i += 1) {
    cells.push(`<button class="day-cell is-muted" disabled></button>`);
  }
  for (let d = 1; d <= daysInMonth; d += 1) {
    const iso = isoDate(new Date(cursor.getFullYear(), cursor.getMonth(), d));
    const selected = iso === state.selectedDay ? "is-selected" : "";
    const isToday = iso === today ? "is-today" : "";
    cells.push(
      `<button class="day-cell ${selected} ${isToday}" data-day="${iso}">${d}</button>`
    );
  }
  root.innerHTML = `
    ${["пн", "вт", "ср", "чт", "пт", "сб", "вс"].map((x) => `<div class="calendar__dow">${x}</div>`).join("")}
    ${cells.join("")}
  `;
  $$(".day-cell[data-day]", root).forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.selectedDay = btn.dataset.day;
      renderCalendar();
      await loadDay();
    });
  });
  setText("selectedDayLabel", formatRu(state.selectedDay));
}

function renderHabits() {
  const box = $("#habitList");
  if (!state.habits.length) {
    box.innerHTML = `<div class="state">Пока нет привычек. Добавьте первую — она сохранится после перезагрузки.</div>`;
    return;
  }
  box.innerHTML = state.habits
    .map((h) => {
      const on = h.done_on_day ? "is-on" : "";
      const mark = h.done_on_day ? "✓" : "";
      return `
        <div class="habit" data-id="${h.id}">
          <button class="habit__check ${on}" title="Отметить за выбранный день">${mark}</button>
          <div>
            <div>${escapeHtml(h.title)}</div>
            <div class="habit__meta">серия ${h.streak} · всего отметок ${h.history_count}</div>
          </div>
          <button class="btn btn--danger" data-del="${h.id}">удалить</button>
        </div>`;
    })
    .join("");

  $$(".habit__check", box).forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.closest(".habit").dataset.id);
      const habit = state.habits.find((h) => h.id === id);
      try {
        const updated = await api(`/api/habits/${id}/toggle`, {
          method: "POST",
          body: JSON.stringify({ day: state.selectedDay, done: !habit.done_on_day }),
        });
        state.habits = state.habits.map((h) => (h.id === id ? updated : h));
        renderHabits();
      } catch (err) {
        alert(err.message);
      }
    });
  });

  $$("[data-del]", box).forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.del);
      try {
        await api(`/api/habits/${id}`, { method: "DELETE" });
        state.habits = state.habits.filter((h) => h.id !== id);
        renderHabits();
      } catch (err) {
        alert(err.message);
      }
    });
  });
}

function renderEntertainment() {
  const e = state.entertainment;
  const box = $("#funContent");
  if (!e) {
    box.innerHTML = `<div class="state">Загрузка развлечений…</div>`;
    return;
  }
  const tarot = e.tarot
    ? `<div class="fun-card"><h4>${escapeHtml(e.tarot.card)}</h4><p>${escapeHtml(e.tarot.meaning)}${e.tarot.cached ? " · уже вытянута сегодня" : ""}</p></div>`
    : `<div class="state">Карта появится после действия «Вытянуть карту».</div>`;
  const dice = e.dice
    ? `<div class="dice" title="${e.dice.cached ? "сохранённый бросок дня" : "новый бросок"}">${e.dice.value}</div>`
    : `<div class="state">Результат кубика появится после броска.</div>`;

  box.innerHTML = `
    <p class="muted">${escapeHtml(e.disclaimer)}</p>
    <div class="fun-card">
      <h4>${escapeHtml(e.affirmation.label)} <span class="badge badge--fun">развлечение</span></h4>
      <p class="quote">${escapeHtml(e.affirmation.text)}</p>
    </div>
    <div class="fun-card">
      <h4>${escapeHtml(e.horoscope.label)} <span class="badge badge--fun">развлечение</span></h4>
      <p>${escapeHtml(e.horoscope.text)}</p>
    </div>
    <div>
      <div class="tile__head" style="margin-bottom:8px">
        <h4 style="margin:0">Таро <span class="badge badge--fun">развлечение</span></h4>
        <button class="btn btn--amber" id="btnTarot">Вытянуть карту</button>
      </div>
      ${tarot}
    </div>
    <div>
      <div class="tile__head" style="margin-bottom:8px">
        <h4 style="margin:0">Кубик <span class="badge badge--fun">развлечение</span></h4>
        <button class="btn btn--amber" id="btnDice">Бросить</button>
      </div>
      ${dice}
    </div>
  `;

  $("#btnTarot").addEventListener("click", async () => {
    try {
      state.entertainment = await api(
        `/api/entertainment/tarot?day=${state.selectedDay}`,
        { method: "POST" }
      );
      renderEntertainment();
    } catch (err) {
      alert(err.message);
    }
  });
  $("#btnDice").addEventListener("click", async () => {
    try {
      state.entertainment = await api(
        `/api/entertainment/dice?day=${state.selectedDay}`,
        { method: "POST" }
      );
      renderEntertainment();
    } catch (err) {
      alert(err.message);
    }
  });
}

function renderAdaptation() {
  const a = state.adaptation;
  const box = $("#adaptationPanel");
  if (!a) {
    box.innerHTML = `<div class="state">Нет данных адаптации</div>`;
    return;
  }
  const weights = Object.entries(a.weights)
    .map(([tag, w]) => {
      const pos = a.positive_votes[tag] || 0;
      const neg = a.negative_votes[tag] || 0;
      return `<div class="weight"><strong>${w.toFixed(2)}</strong>${escapeHtml(tag)}<div class="muted">+${pos} / −${neg}</div></div>`;
    })
    .join("");
  box.innerHTML = `
    <p class="muted">Отметок в истории: ${a.feedback_count}. Начальный вес: ${a.initial_weight}.</p>
    <div class="weights">${weights}</div>
    <ul class="rules">${a.rules.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
  `;
}

function renderNews() {
  const box = $("#newsList");
  const status = $("#newsStatus");
  if (state.loadingNews) {
    status.className = "news-status";
    status.textContent = "Загрузка реальных новостей…";
    box.innerHTML = `<div class="state"><div class="skeleton"></div><br><div class="skeleton"></div><br><div class="skeleton"></div></div>`;
    return;
  }
  const feed = state.news;
  if (!feed) {
    status.className = "news-status";
    status.textContent = "Новости ещё не загружались";
    box.innerHTML = "";
    return;
  }
  status.className = `news-status ${feed.source_status === "error" ? "is-error" : ""}`;
  status.textContent = feed.source_message;

  if (!feed.items.length) {
    box.innerHTML = `<div class="state state--error">Нет новостей для показа. Вымышленные материалы намеренно не подставляются.</div>`;
    return;
  }

  box.innerHTML = feed.items
    .map((item) => {
      const tags = item.tags.map((t) => `<span class="badge">${escapeHtml(t)}</span>`).join(" ");
      const reasons = item.reasons
        .map((r) => `<li>${escapeHtml(r)}</li>`)
        .join("");
      const fb =
        item.feedback === "interested"
          ? "уже отмечено: интересно"
          : item.feedback === "not_interested"
            ? "уже отмечено: не интересно"
            : "";
      return `
        <article class="news-item" data-id="${item.id}">
          <a href="${escapeAttr(item.link)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>
          <div class="news-meta">
            <span class="badge badge--ok">реальная новость</span>
            <span>${escapeHtml(item.source)}</span>
            <span>score ${item.score}</span>
            ${tags}
          </div>
          ${item.summary ? `<p class="muted">${escapeHtml(item.summary)}</p>` : ""}
          <details>
            <summary>Почему в этой позиции</summary>
            <ul class="reasons">${reasons}</ul>
          </details>
          <div class="btn-row">
            <button class="btn" data-fb="interested">Интересно</button>
            <button class="btn btn--ghost" data-fb="not_interested">Не интересно</button>
            <span class="muted">${escapeHtml(fb)}</span>
          </div>
        </article>`;
    })
    .join("");

  $$(".news-item", box).forEach((card) => {
    const id = card.dataset.id;
    const item = feed.items.find((x) => x.id === id);
    $$("[data-fb]", card).forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          state.adaptation = await api("/api/news/feedback", {
            method: "POST",
            body: JSON.stringify({
              article_id: item.id,
              title: item.title,
              tags: item.tags,
              verdict: btn.dataset.fb,
            }),
          });
          renderAdaptation();
          await loadNews();
        } catch (err) {
          alert(err.message);
        }
      });
    });
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function escapeAttr(str) {
  return escapeHtml(str).replaceAll("'", "&#39;");
}

async function loadDay() {
  const data = await api(`/api/day?day=${state.selectedDay}`);
  state.habits = data.habits;
  state.entertainment = data.entertainment;
  renderHabits();
  renderEntertainment();
  setText("selectedDayLabel", formatRu(state.selectedDay));
}

async function loadNews() {
  state.loadingNews = true;
  renderNews();
  try {
    state.news = await api("/api/news");
    state.adaptation = state.news.adaptation_snapshot;
    renderAdaptation();
  } catch (err) {
    state.news = {
      items: [],
      source_status: "error",
      source_message: err.message,
      adaptation_snapshot: state.adaptation,
    };
  } finally {
    state.loadingNews = false;
    renderNews();
  }
}

async function bootstrap() {
  try {
    state.meta = await api("/api/meta");
    $("#rulesList").innerHTML = state.meta.adaptation_rules
      .map((r) => `<li>${escapeHtml(r)}</li>`)
      .join("");
    $("#entRules").innerHTML = Object.entries(state.meta.entertainment_rules)
      .map(([k, v]) => `<li><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}</li>`)
      .join("");
    setText("storageHint", state.meta.storage);

    state.profile = await api("/api/profile");
    renderProfileChip();
    renderInterestChips(state.profile?.interests || ["технологии", "наука"]);

    if (state.profile) {
      $("#nameInput").value = state.profile.name;
      $("#birthInput").value = state.profile.birth_date;
    }

    renderCalendar();
    await loadDay();
    state.adaptation = await api("/api/adaptation");
    renderAdaptation();
    await loadNews();
  } catch (err) {
    alert(`Не удалось инициализировать приложение: ${err.message}`);
  }
}

$("#profileForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const payload = {
    name: $("#nameInput").value.trim() || "Гость",
    birth_date: $("#birthInput").value,
    interests: selectedInterests(),
  };
  const errBox = $("#profileError");
  errBox.textContent = "";
  try {
    state.profile = await api("/api/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    renderProfileChip();
    await loadDay();
    await loadNews();
  } catch (err) {
    errBox.textContent = err.message;
  }
});

$("#habitForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const title = $("#habitTitle").value.trim();
  if (!title) return;
  try {
    const habit = await api("/api/habits", {
      method: "POST",
      body: JSON.stringify({ title }),
    });
    $("#habitTitle").value = "";
    const refreshed = await api(`/api/habits?day=${state.selectedDay}`);
    state.habits = refreshed;
    renderHabits();
    void habit;
  } catch (err) {
    alert(err.message);
  }
});

$("#prevMonth").addEventListener("click", () => {
  const c = state.calendarCursor;
  state.calendarCursor = new Date(c.getFullYear(), c.getMonth() - 1, 1);
  renderCalendar();
});

$("#nextMonth").addEventListener("click", () => {
  const c = state.calendarCursor;
  state.calendarCursor = new Date(c.getFullYear(), c.getMonth() + 1, 1);
  renderCalendar();
});

$("#btnReloadNews").addEventListener("click", () => loadNews());
$("#btnResetAdaptation").addEventListener("click", async () => {
  if (!confirm("Сбросить веса адаптации и историю отметок?")) return;
  state.adaptation = await api("/api/adaptation/reset", { method: "POST" });
  renderAdaptation();
  await loadNews();
});

bootstrap();
