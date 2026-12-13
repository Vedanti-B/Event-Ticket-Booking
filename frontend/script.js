"use strict";

// Change this symbol if your assignment uses a different currency.
const CURRENCY = "₹";
const VIEWS = ["auth", "events", "bookings", "admin"];

const $ = (selector) => document.querySelector(selector);

// ---------------------------------------------------------------------------
// Session. The token lives in localStorage (trade-offs explained in the README).
// ---------------------------------------------------------------------------
let token = null;
let currentUser = null;

function loadSession() {
  try {
    token = localStorage.getItem("token");
    currentUser = JSON.parse(localStorage.getItem("user") || "null");
  } catch (err) {
    token = null;
    currentUser = null;
  }
}

function saveSession() {
  try {
    localStorage.setItem("token", token);
    localStorage.setItem("user", JSON.stringify(currentUser));
  } catch (err) {
    /* storage unavailable: the session just won't survive a page refresh */
  }
}

function clearSession() {
  token = null;
  currentUser = null;
  try {
    localStorage.removeItem("token");
    localStorage.removeItem("user");
  } catch (err) {
    /* ignore */
  }
}

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

// Builds DOM nodes with textContent only (never innerHTML), so event names,
// venues etc. can never inject markup or scripts.
function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value !== null && value !== undefined) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function money(amount) {
  return `${CURRENCY}${Number(amount).toFixed(2)}`;
}

// The API returns UTC datetimes without a "Z"; add it so the browser converts
// to the viewer's local time zone.
function parseUtc(iso) {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
}

function formatDate(iso) {
  return parseUtc(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function toLocalInputValue(iso) {
  const d = parseUtc(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

let messageTimer = null;

function showMessage(text, type = "info") {
  const box = $("#message");
  box.textContent = text;
  box.className = `message ${type}`;
  clearTimeout(messageTimer);
  if (type === "success") messageTimer = setTimeout(clearMessage, 5000);
}

function clearMessage() {
  clearTimeout(messageTimer);
  const box = $("#message");
  box.textContent = "";
  box.className = "message hidden";
}

async function withBusy(button, task) {
  button.disabled = true;
  try {
    await task();
  } catch (err) {
    handleError(err);
  } finally {
    button.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// API client (Fetch API)
// ---------------------------------------------------------------------------
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function formatDetail(data) {
  if (data && typeof data.detail === "string") return data.detail;
  if (data && Array.isArray(data.detail)) {
    return data.detail
      .map((d) => `${(d.loc || []).slice(1).join(".")}: ${String(d.msg).replace(/^Value error, /, "")}`)
      .join("; ");
  }
  return "Something went wrong. Please try again.";
}

async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw new ApiError("Cannot reach the server. Check your connection and try again.", 0);
  }

  let data = null;
  try {
    data = await response.json();
  } catch (err) {
    /* empty or non-JSON body */
  }

  if (response.status === 401 && auth) {
    // Missing, invalid, or expired token.
    logout("Your session has expired. Please log in again.");
    throw new ApiError("Session expired", 401);
  }
  if (!response.ok) throw new ApiError(formatDetail(data), response.status);
  return data;
}

function handleError(err) {
  if (err instanceof ApiError && err.status === 401 && err.message === "Session expired") return; // already handled
  showMessage(err.message || "Unexpected error.", "error");
}

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------
function isAdmin() {
  return Boolean(currentUser && currentUser.role === "admin");
}

function showView(name) {
  if (name === "admin" && !isAdmin()) name = "events"; // UX only; the backend enforces access
  VIEWS.forEach((view) => $(`#view-${view}`).classList.toggle("hidden", view !== name));
  document
    .querySelectorAll("#nav button")
    .forEach((btn) => btn.classList.toggle("active", btn.dataset.view === name));
  clearMessage();

  if (name === "events") loadEvents();
  if (name === "bookings") loadBookings();
  if (name === "admin") loadAdminEvents();
}

function enterApp() {
  $("#nav").classList.remove("hidden");
  $("#userbox").classList.remove("hidden");
  $("#user-label").textContent = `${currentUser.email} (${currentUser.role})`;
  $("#nav-admin").classList.toggle("hidden", !isAdmin());
  showView("events");
}

function showAuthScreen() {
  $("#nav").classList.add("hidden");
  $("#userbox").classList.add("hidden");
  showView("auth");
}

function logout(message) {
  clearSession();
  showAuthScreen();
  if (message) showMessage(message, "info");
}

function switchAuthPanel(panel) {
  $("#login-panel").classList.toggle("hidden", panel !== "login");
  $("#register-panel").classList.toggle("hidden", panel !== "register");
}

// ---------------------------------------------------------------------------
// Auth forms
// ---------------------------------------------------------------------------
$("#show-register").addEventListener("click", (e) => { e.preventDefault(); clearMessage(); switchAuthPanel("register"); });
$("#show-login").addEventListener("click", (e) => { e.preventDefault(); clearMessage(); switchAuthPanel("login"); });
$("#logout-btn").addEventListener("click", () => logout("You have been logged out."));

document.querySelectorAll("#nav button").forEach((btn) =>
  btn.addEventListener("click", () => showView(btn.dataset.view))
);

$("#login-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const button = e.target.querySelector("button[type=submit]");
  withBusy(button, async () => {
    const data = await api("/api/auth/login", {
      method: "POST",
      auth: false,
      body: { email: $("#login-email").value.trim(), password: $("#login-password").value },
    });
    token = data.access_token;
    currentUser = data.user;
    saveSession();
    $("#login-form").reset();
    enterApp();
  });
});

$("#register-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const button = e.target.querySelector("button[type=submit]");
  withBusy(button, async () => {
    const email = $("#reg-email").value.trim();
    await api("/api/auth/register", {
      method: "POST",
      auth: false,
      body: { name: $("#reg-name").value.trim(), email, password: $("#reg-password").value },
    });
    $("#register-form").reset();
    switchAuthPanel("login");
    $("#login-email").value = email;
    showMessage("Registration successful. Please log in.", "success");
  });
});

// ---------------------------------------------------------------------------
// Events page
// ---------------------------------------------------------------------------
let eventsRequestId = 0;

function filterQuery() {
  const params = new URLSearchParams();
  const fields = {
    name: "#f-name",
    venue: "#f-venue",
    category: "#f-category",
    date_from: "#f-date-from",
    date_to: "#f-date-to",
    min_price: "#f-min-price",
    max_price: "#f-max-price",
  };
  for (const [param, selector] of Object.entries(fields)) {
    const value = $(selector).value.trim();
    if (value !== "") params.set(param, value);
  }
  return params.toString();
}

async function loadEvents() {
  const requestId = ++eventsRequestId;
  const list = $("#events-list");
  const status = $("#events-status");
  status.textContent = "Loading events…";
  list.replaceChildren();

  try {
    const query = filterQuery();
    const events = await api(`/api/events/search${query ? `?${query}` : ""}`);
    if (requestId !== eventsRequestId) return; // a newer search is already running
    status.textContent = events.length ? "" : "No upcoming events match your search.";
    list.replaceChildren(...events.map(eventCard));
  } catch (err) {
    if (requestId !== eventsRequestId) return;
    status.textContent = "";
    handleError(err);
  }
}

function eventCard(ev) {
  const soldOut = ev.available_seats === 0;
  const qty = h("input", {
    type: "number", min: 1, max: ev.available_seats, step: 1, value: 1,
    disabled: soldOut, "aria-label": `Tickets for ${ev.name}`,
  });
  const total = h("span", { class: "total" }, money(ev.ticket_price));
  qty.addEventListener("input", () => {
    const n = Number(qty.value);
    total.textContent = money(Number.isInteger(n) && n > 0 ? n * Number(ev.ticket_price) : 0);
  });

  const bookButton = h("button", { type: "button", class: "btn", disabled: soldOut }, soldOut ? "Sold out" : "Book");
  bookButton.addEventListener("click", () => {
    const tickets = Number(qty.value);
    if (!Number.isInteger(tickets) || tickets < 1) {
      showMessage("Enter a whole number of tickets (at least 1).", "error");
      return;
    }
    if (tickets > ev.available_seats) {
      showMessage(`Only ${ev.available_seats} seats are available.`, "error");
      return;
    }
    withBusy(bookButton, async () => {
      await api(`/api/events/${ev.id}/book`, { method: "POST", body: { tickets } });
      showMessage(`Booked ${tickets} ticket(s) for ${ev.name}.`, "success");
      await loadEvents(); // refresh seat availability
    });
  });

  return h("article", { class: "card item" },
    h("h3", {}, ev.name),
    h("p", {}, h("span", { class: "badge" }, ev.category)),
    h("p", {}, `Venue: ${ev.venue}`),
    h("p", {}, `When: ${formatDate(ev.event_datetime)}`),
    h("p", {}, "Price: ", h("span", { class: "price" }, money(ev.ticket_price)), " per ticket"),
    h("p", {}, `Seats available: ${ev.available_seats} of ${ev.total_seats}`),
    h("div", { class: "book-row" }, qty, total, bookButton)
  );
}

$("#filters").addEventListener("submit", (e) => { e.preventDefault(); loadEvents(); });
$("#filters-reset").addEventListener("click", () => { $("#filters").reset(); loadEvents(); });

// ---------------------------------------------------------------------------
// My bookings page
// ---------------------------------------------------------------------------
async function loadBookings() {
  const list = $("#bookings-list");
  const status = $("#bookings-status");
  status.textContent = "Loading your bookings…";
  list.replaceChildren();

  try {
    const bookings = await api("/api/bookings/me");
    status.textContent = bookings.length ? "" : "You have no bookings yet.";
    list.replaceChildren(...bookings.map(bookingCard));
  } catch (err) {
    status.textContent = "";
    handleError(err);
  }
}

function bookingCard(b) {
  const cancelled = b.status === "cancelled";
  const total = Number(b.event.ticket_price) * b.tickets;

  const children = [
    h("h3", {}, b.event.name),
    h("p", {}, h("span", { class: `badge ${b.status}` }, b.status)),
    h("p", {}, `Venue: ${b.event.venue}`),
    h("p", {}, `Event date: ${formatDate(b.event.event_datetime)}`),
    h("p", {}, `Tickets: ${b.tickets}`),
    h("p", {}, "Total: ", h("span", { class: "price" }, money(total))),
    h("p", { class: "muted" }, `Booked on ${formatDate(b.booking_date)}`),
  ];

  if (!cancelled) {
    const cancelButton = h("button", { type: "button", class: "btn btn-danger btn-small" }, "Cancel booking");
    cancelButton.addEventListener("click", () => {
      if (!confirm(`Cancel your booking of ${b.tickets} ticket(s) for ${b.event.name}?`)) return;
      withBusy(cancelButton, async () => {
        await api(`/api/bookings/${b.id}/cancel`, { method: "POST" });
        showMessage("Booking cancelled. Your seats were released.", "success");
        await loadBookings();
      });
    });
    children.push(h("div", { class: "book-row" }, cancelButton));
  }
  return h("article", { class: "card item" }, ...children);
}

// ---------------------------------------------------------------------------
// Admin dashboard (the backend rejects non-admins regardless of this UI)
// ---------------------------------------------------------------------------
async function loadAdminEvents() {
  const body = $("#admin-body");
  const table = $("#admin-table");
  const status = $("#admin-status");
  status.textContent = "Loading events…";
  table.classList.add("hidden");
  body.replaceChildren();

  try {
    const events = await api("/api/events");
    status.textContent = events.length ? "" : "No upcoming events yet. Create one above.";
    table.classList.toggle("hidden", events.length === 0);
    body.replaceChildren(...events.map(adminRow));
  } catch (err) {
    status.textContent = "";
    handleError(err);
  }
}

function adminRow(ev) {
  const seatsInput = h("input", { type: "number", min: 1, step: 1, value: 10, "aria-label": `Seats to add to ${ev.name}` });
  const addButton = h("button", { type: "button", class: "btn btn-small" }, "Add");
  addButton.addEventListener("click", () => {
    const seats = Number(seatsInput.value);
    if (!Number.isInteger(seats) || seats < 1) {
      showMessage("Enter a whole number of seats (at least 1).", "error");
      return;
    }
    withBusy(addButton, async () => {
      await api(`/api/events/${ev.id}/add-seats`, { method: "POST", body: { seats } });
      showMessage(`Added ${seats} seats to ${ev.name}.`, "success");
      await loadAdminEvents();
    });
  });

  const editButton = h("button", { type: "button", class: "btn btn-secondary btn-small" }, "Edit");
  editButton.addEventListener("click", () => startEdit(ev));

  const deleteButton = h("button", { type: "button", class: "btn btn-danger btn-small" }, "Delete");
  deleteButton.addEventListener("click", () => {
    if (!confirm(`Delete "${ev.name}"? This cannot be undone.`)) return;
    withBusy(deleteButton, async () => {
      await api(`/api/events/${ev.id}`, { method: "DELETE" });
      showMessage("Event deleted.", "success");
      if ($("#ev-id").value === String(ev.id)) resetEventForm();
      await loadAdminEvents();
    });
  });

  return h("tr", {},
    h("td", {}, ev.event_code),
    h("td", {}, ev.name),
    h("td", {}, formatDate(ev.event_datetime)),
    h("td", {}, money(ev.ticket_price)),
    h("td", {}, `${ev.available_seats} / ${ev.total_seats}`),
    h("td", {}, h("div", { class: "seats-cell" }, seatsInput, addButton)),
    h("td", {}, h("div", { class: "row-actions" }, editButton, deleteButton))
  );
}

function resetEventForm() {
  $("#event-form").reset();
  $("#ev-id").value = "";
  $("#ev-code").disabled = false;
  $("#event-form-title").textContent = "Create event";
  $("#ev-submit").textContent = "Create event";
  $("#ev-cancel-edit").classList.add("hidden");
}

function startEdit(ev) {
  $("#ev-id").value = ev.id;
  $("#ev-code").value = ev.event_code;
  $("#ev-code").disabled = true; // the event code cannot be changed
  $("#ev-name").value = ev.name;
  $("#ev-venue").value = ev.venue;
  $("#ev-category").value = ev.category;
  $("#ev-datetime").value = toLocalInputValue(ev.event_datetime);
  $("#ev-price").value = Number(ev.ticket_price).toFixed(2);
  $("#ev-seats").value = ev.total_seats;
  $("#event-form-title").textContent = `Edit event: ${ev.event_code}`;
  $("#ev-submit").textContent = "Save changes";
  $("#ev-cancel-edit").classList.remove("hidden");
  $("#event-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#ev-cancel-edit").addEventListener("click", resetEventForm);

$("#event-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const button = $("#ev-submit");
  withBusy(button, async () => {
    const editingId = $("#ev-id").value;
    const payload = {
      name: $("#ev-name").value.trim(),
      venue: $("#ev-venue").value.trim(),
      category: $("#ev-category").value,
      // datetime-local is the admin's local time; send it as an exact UTC instant
      event_datetime: new Date($("#ev-datetime").value).toISOString(),
      ticket_price: $("#ev-price").value,
      total_seats: Number($("#ev-seats").value),
    };

    if (editingId) {
      await api(`/api/events/${editingId}`, { method: "PUT", body: payload });
      showMessage("Event updated.", "success");
    } else {
      await api("/api/events", {
        method: "POST",
        body: { event_code: $("#ev-code").value.trim(), ...payload },
      });
      showMessage("Event created.", "success");
    }
    resetEventForm();
    await loadAdminEvents();
  });
});

// ---------------------------------------------------------------------------
// Start-up: validate any stored token with the server before trusting it
// ---------------------------------------------------------------------------
async function init() {
  loadSession();
  if (!token) {
    showAuthScreen();
    return;
  }
  try {
    const me = await api("/api/auth/me");
    currentUser = { id: me.id, email: me.email, role: me.role };
    saveSession();
    enterApp();
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 401)) {
      showAuthScreen();
      handleError(err);
    }
  }
}

init();