const roomMapEl = document.querySelector("#roomMap");
const inventoryEl = document.querySelector("#inventory");
const progressTextEl = document.querySelector("#progressText");
const roomAssetEl = document.querySelector("#roomAsset");
const roomBadgeEl = document.querySelector("#roomBadge");
const roomStatusEl = document.querySelector("#roomStatus");
const roomNameEl = document.querySelector("#roomName");
const roomMoodEl = document.querySelector("#roomMood");
const roomPuzzleEl = document.querySelector("#roomPuzzle");
const answerForm = document.querySelector("#answerForm");
const answerLabelEl = document.querySelector("#answerLabel");
const answerInput = document.querySelector("#answerInput");
const feedbackEl = document.querySelector("#feedback");
const hintButton = document.querySelector("#hintButton");
const hintListEl = document.querySelector("#hintList");
const logListEl = document.querySelector("#logList");
const resetButton = document.querySelector("#resetButton");
const sparkCanvas = document.querySelector("#sparkCanvas");
const sparkContext = sparkCanvas.getContext("2d");

let rooms = [];
let state = null;
let particles = [];

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "No se pudo completar la accion.");
  }
  return payload;
}

function roomById(id) {
  return rooms.find((room) => room.id === id);
}

function roomIndex(id) {
  return state.room_order.indexOf(id);
}

function currentRoom() {
  return roomById(state.current_room) || rooms[0];
}

function isUnlocked(id) {
  return state.unlocked.includes(id);
}

function isCompleted(id) {
  return state.completed.includes(id);
}

function render() {
  const room = currentRoom();
  document.body.dataset.room = room.id;
  renderRoomMap();
  renderInventory();
  renderStage(room);
  renderHints(room);
  renderLog();
  drawSparkBurst(state.escaped ? 60 : 18);
}

function renderRoomMap() {
  roomMapEl.innerHTML = "";
  progressTextEl.textContent = `${state.completed.length}/${rooms.length}`;

  rooms.forEach((room, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "room-node";
    button.dataset.active = state.current_room === room.id;
    button.dataset.locked = !isUnlocked(room.id);
    button.dataset.done = isCompleted(room.id);
    button.disabled = !isUnlocked(room.id);
    button.innerHTML = `
      <span class="node-number">${String(index + 1).padStart(2, "0")}</span>
      <span class="node-name">${room.short}</span>
      <span class="node-state">${nodeStateLabel(room.id)}</span>
    `;
    button.addEventListener("click", () => chooseRoom(room.id));
    roomMapEl.appendChild(button);
  });
}

function nodeStateLabel(id) {
  if (isCompleted(id)) return "resuelta";
  if (isUnlocked(id)) return "abierta";
  return "cerrada";
}

function renderInventory() {
  inventoryEl.innerHTML = "";
  if (state.inventory.length === 0) {
    inventoryEl.innerHTML = `<p class="muted">Sin objetos todavia.</p>`;
    return;
  }

  state.inventory.forEach((item) => {
    const chip = document.createElement("span");
    chip.className = "inventory-chip";
    chip.textContent = item;
    inventoryEl.appendChild(chip);
  });
}

function renderStage(room) {
  const solved = isCompleted(room.id);
  roomAssetEl.src = room.asset;
  roomAssetEl.alt = room.name;
  roomBadgeEl.textContent = solved ? "Resuelta" : `Sala ${roomIndex(room.id) + 1}`;
  roomStatusEl.textContent = state.escaped ? "Salida abierta" : "Sala actual";
  roomNameEl.textContent = room.name;
  roomMoodEl.textContent = room.mood;
  roomPuzzleEl.textContent = room.puzzle;
  answerLabelEl.textContent = room.prompt;
  answerInput.value = "";
  answerInput.disabled = solved || state.escaped;
  answerForm.querySelector("button").disabled = solved || state.escaped;

  if (state.escaped) {
    feedbackEl.textContent = "Escapaste de la Estacion de Medianoche.";
    feedbackEl.dataset.kind = "success";
  } else if (solved) {
    feedbackEl.textContent = "Esta sala ya esta resuelta.";
    feedbackEl.dataset.kind = "success";
  } else {
    feedbackEl.textContent = "";
    feedbackEl.dataset.kind = "";
  }
}

function renderHints(room) {
  hintListEl.innerHTML = "";
  const used = Number(state.hints[room.id] || 0);
  room.hints.slice(0, used).forEach((hint) => {
    const item = document.createElement("li");
    item.textContent = hint;
    hintListEl.appendChild(item);
  });

  hintButton.disabled = used >= room.hints.length || isCompleted(room.id) || state.escaped;
  hintButton.textContent = used >= room.hints.length ? "Sin pistas" : "Revelar";

  if (used === 0) {
    const empty = document.createElement("li");
    empty.className = "muted";
    empty.textContent = "Aun no has pedido pistas.";
    hintListEl.appendChild(empty);
  }
}

function renderLog() {
  logListEl.innerHTML = "";
  state.log.slice().reverse().forEach((entry) => {
    const item = document.createElement("p");
    item.textContent = entry;
    logListEl.appendChild(item);
  });
}

async function chooseRoom(roomId) {
  const payload = await api("/api/current", {
    method: "POST",
    body: JSON.stringify({ roomId }),
  });
  state = payload.state;
  feedbackEl.textContent = "";
  render();
}

answerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const room = currentRoom();
  const answer = answerInput.value.trim();
  if (!answer) {
    feedbackEl.textContent = "La cerradura espera una respuesta.";
    feedbackEl.dataset.kind = "warn";
    return;
  }

  try {
    const payload = await api("/api/answer", {
      method: "POST",
      body: JSON.stringify({ roomId: room.id, answer }),
    });
    state = payload.state;
    render();
    feedbackEl.textContent = payload.message;
    feedbackEl.dataset.kind = payload.correct ? "success" : "warn";
  } catch (error) {
    feedbackEl.textContent = error.message;
    feedbackEl.dataset.kind = "warn";
  }
});

hintButton.addEventListener("click", async () => {
  const room = currentRoom();
  try {
    const payload = await api("/api/hint", {
      method: "POST",
      body: JSON.stringify({ roomId: room.id }),
    });
    state = payload.state;
    render();
    feedbackEl.textContent = payload.hint;
    feedbackEl.dataset.kind = "hint";
  } catch (error) {
    feedbackEl.textContent = error.message;
    feedbackEl.dataset.kind = "warn";
  }
});

resetButton.addEventListener("click", async () => {
  const payload = await api("/api/reset", { method: "POST", body: "{}" });
  state = payload.state;
  render();
  feedbackEl.textContent = "La estacion vuelve a cerrarse.";
  feedbackEl.dataset.kind = "hint";
});

function resizeCanvas() {
  const rect = sparkCanvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  sparkCanvas.width = Math.floor(rect.width * ratio);
  sparkCanvas.height = Math.floor(rect.height * ratio);
  sparkContext.setTransform(ratio, 0, 0, ratio, 0, 0);
}

function drawSparkBurst(count) {
  const rect = sparkCanvas.getBoundingClientRect();
  particles = Array.from({ length: count }, () => ({
    x: rect.width * (0.35 + Math.random() * 0.3),
    y: rect.height * (0.32 + Math.random() * 0.28),
    vx: -0.7 + Math.random() * 1.4,
    vy: -0.9 + Math.random() * 1.1,
    life: 80 + Math.random() * 80,
    hue: 35 + Math.random() * 180,
  }));
}

function animateParticles() {
  const rect = sparkCanvas.getBoundingClientRect();
  sparkContext.clearRect(0, 0, rect.width, rect.height);
  particles.forEach((spark) => {
    spark.x += spark.vx;
    spark.y += spark.vy;
    spark.vy += 0.006;
    spark.life -= 1;
    const alpha = Math.max(spark.life / 130, 0);
    sparkContext.beginPath();
    sparkContext.fillStyle = `hsla(${spark.hue}, 90%, 66%, ${alpha})`;
    sparkContext.arc(spark.x, spark.y, 1.6 + alpha * 2.6, 0, Math.PI * 2);
    sparkContext.fill();
  });
  particles = particles.filter((spark) => spark.life > 0);
  requestAnimationFrame(animateParticles);
}

async function boot() {
  resizeCanvas();
  animateParticles();
  const payload = await api("/api/state");
  rooms = payload.rooms;
  state = payload.state;
  render();
}

window.addEventListener("resize", resizeCanvas);
boot().catch((error) => {
  feedbackEl.textContent = error.message;
  feedbackEl.dataset.kind = "warn";
});
