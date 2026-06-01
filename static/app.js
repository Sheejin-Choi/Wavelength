const socket = io({ transports: ["websocket", "polling"] });

const $ = (id) => document.getElementById(id);
const views = document.querySelectorAll(".view");
const phases = document.querySelectorAll(".phase");

let state = null;
let roomCode = null;
let setupMode = "rotating";   // host-setup view local state
let pendingGuess = 50;

// ---------- view routing ----------

function showView(name) {
  views.forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
}

function showPhase(name) {
  phases.forEach((p) => p.classList.toggle("hidden", p.id !== `phase-${name}`));
}

document.querySelectorAll("[data-go]").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.go));
});

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), 2600);
}

// ---------- host setup ----------

document.querySelectorAll("#view-host-setup .seg-control .seg").forEach((seg) => {
  seg.addEventListener("click", () => {
    document.querySelectorAll("#view-host-setup .seg-control .seg")
      .forEach((s) => s.classList.toggle("active", s === seg));
    setupMode = seg.dataset.mode;
    $("mode-hint").textContent = setupMode === "rotating"
      ? "Clue-giver rotates each round."
      : "One person stays the clue-giver. Everyone else guesses.";
  });
});

$("create-room-btn").addEventListener("click", () => {
  const name = $("host-name-input").value.trim();
  if (!name) {
    $("create-error").textContent = "Enter your name.";
    return;
  }
  $("create-error").textContent = "";
  const scoring = {};
  document.querySelectorAll(".scoring-input").forEach((inp) => {
    scoring[inp.dataset.key] = Number(inp.value);
  });
  socket.emit("create_room", {
    name,
    rounds: Number($("rounds-input").value),
    target_score: Number($("target-input").value),
    mode: setupMode,
    scoring,
  });
});

// ---------- join ----------

$("join-btn").addEventListener("click", () => {
  const name = $("join-name-input").value.trim();
  const code = $("join-code-input").value.trim().toUpperCase();
  if (!name || !code) {
    $("join-error").textContent = "Enter your name and a room code.";
    return;
  }
  $("join-error").textContent = "";
  socket.emit("join_room_code", { name, code });
});

// ---------- lobby ----------

document.querySelectorAll("#lobby-mode-control .seg").forEach((seg) => {
  seg.addEventListener("click", () => {
    if (!state || !state.you_are_host) return;
    socket.emit("update_settings", { code: roomCode, mode: seg.dataset.mode });
  });
});

$("fixed-picker").addEventListener("change", (e) => {
  if (!state || !state.you_are_host) return;
  socket.emit("update_settings", { code: roomCode, fixed_clue_giver_sid: e.target.value });
});

$("lobby-rounds-input").addEventListener("change", (e) => {
  socket.emit("update_settings", { code: roomCode, rounds: Number(e.target.value) });
});

$("lobby-target-input").addEventListener("change", (e) => {
  socket.emit("update_settings", { code: roomCode, target_score: Number(e.target.value) });
});

document.querySelectorAll(".lobby-scoring-input").forEach((inp) => {
  inp.addEventListener("change", () => {
    const scoring = {};
    document.querySelectorAll(".lobby-scoring-input").forEach((i) => {
      scoring[i.dataset.key] = Number(i.value);
    });
    socket.emit("update_settings", { code: roomCode, scoring });
  });
});

$("start-game-btn").addEventListener("click", () => {
  socket.emit("start_game", { code: roomCode });
});

// ---------- category pick ----------

$("random-cat-btn").addEventListener("click", () => {
  socket.emit("pick_random_category", { code: roomCode });
});

$("custom-cat-btn").addEventListener("click", () => {
  const low = $("cat-low").value.trim();
  const high = $("cat-high").value.trim();
  const subject = $("cat-subject").value.trim();
  if (!low || !high || !subject) {
    toast("Fill in all three fields.");
    return;
  }
  socket.emit("set_custom_category", { code: roomCode, low, high, subject });
});

$("confirm-cat-btn").addEventListener("click", () => {
  socket.emit("confirm_category", { code: roomCode });
});

$("reroll-cat-btn").addEventListener("click", () => {
  socket.emit("pick_random_category", { code: roomCode });
});

// ---------- clue ----------

$("submit-clue-btn").addEventListener("click", () => {
  const text = $("clue-input").value.trim();
  if (!text) {
    toast("Type a clue.");
    return;
  }
  socket.emit("submit_clue", { code: roomCode, text });
});

$("clue-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("submit-clue-btn").click();
});

// ---------- guess ----------

$("guess-slider").addEventListener("input", (e) => {
  pendingGuess = Number(e.target.value);
  $("guess-number").textContent = pendingGuess;
  $("guess-marker").style.left = `${pendingGuess}%`;
});

$("submit-guess-btn").addEventListener("click", () => {
  socket.emit("submit_guess", { code: roomCode, guess: pendingGuess });
});

// ---------- reveal / end ----------

$("next-round-btn").addEventListener("click", () => {
  socket.emit("next_round", { code: roomCode });
});

$("play-again-btn").addEventListener("click", () => {
  socket.emit("play_again", { code: roomCode });
});

// ---------- socket handlers ----------

socket.on("room_created", (data) => {
  roomCode = data.code;
});

socket.on("joined", (data) => {
  roomCode = data.code;
});

socket.on("error_msg", (data) => {
  toast(data.message);
});

socket.on("state", (s) => {
  state = s;
  render();
});

socket.on("connect_error", () => toast("Connection error."));

// ---------- render ----------

function categoryHTML(cat) {
  if (!cat) return "";
  return `
    <span class="endpoint-low">${escapeHTML(cat.low)} (1)</span>
    <span class="arrow">↔</span>
    <span class="endpoint-high">(100) ${escapeHTML(cat.high)}</span>
    <span class="subject">${escapeHTML(cat.subject)}</span>
  `;
}

function escapeHTML(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function renderLobby() {
  showView("lobby");
  $("lobby-code").textContent = state.code;
  const list = $("lobby-player-list");
  list.innerHTML = "";
  state.players.forEach((p) => {
    const li = document.createElement("li");
    const tags = [];
    if (p.is_host) tags.push('<span class="tag host">host</span>');
    if (p.is_you) tags.push('<span class="tag you">you</span>');
    if (!p.connected) tags.push('<span class="tag off">offline</span>');
    li.innerHTML = `<span>${escapeHTML(p.name)}</span><span class="player-tags">${tags.join("")}</span>`;
    list.appendChild(li);
  });

  if (state.you_are_host) {
    $("lobby-host-controls").classList.remove("hidden");
    $("lobby-guest-msg").classList.add("hidden");
    document.querySelectorAll("#lobby-mode-control .seg").forEach((seg) => {
      seg.classList.toggle("active", seg.dataset.mode === state.settings.mode);
    });
    const fixedWrap = $("fixed-picker-wrap");
    if (state.settings.mode === "fixed") {
      fixedWrap.classList.remove("hidden");
      const picker = $("fixed-picker");
      picker.innerHTML = "";
      state.players.forEach((p) => {
        const opt = document.createElement("option");
        opt.value = p.sid;
        opt.textContent = p.name + (p.is_host ? " (host)" : "");
        if (state.settings.fixed_clue_giver_sid === p.sid) opt.selected = true;
        picker.appendChild(opt);
      });
    } else {
      fixedWrap.classList.add("hidden");
    }
    if (document.activeElement !== $("lobby-rounds-input")) {
      $("lobby-rounds-input").value = state.settings.rounds;
    }
    if (document.activeElement !== $("lobby-target-input")) {
      $("lobby-target-input").value = state.settings.target_score;
    }
    document.querySelectorAll(".lobby-scoring-input").forEach((inp) => {
      if (document.activeElement !== inp) {
        inp.value = state.settings.scoring[inp.dataset.key];
      }
    });
  } else {
    $("lobby-host-controls").classList.add("hidden");
    $("lobby-guest-msg").classList.remove("hidden");
  }
}

function renderScoreboard() {
  const sb = $("scoreboard");
  sb.innerHTML = "";
  state.players.forEach((p) => {
    const li = document.createElement("li");
    if (p.is_clue_giver) li.classList.add("is-clue");
    if (p.is_you) li.classList.add("is-you");
    li.innerHTML = `<span>${escapeHTML(p.name)}${p.is_clue_giver ? " 🎯" : ""}</span><span class="score">${p.score}</span>`;
    sb.appendChild(li);
  });
  $("game-code").textContent = state.code;
  $("round-num").textContent = state.round_num;
  $("round-max").textContent = state.max_rounds;
  $("target-display").textContent = state.target_score;
}

function findClueGiverName() {
  const cg = state.players.find((p) => p.is_clue_giver);
  return cg ? cg.name : "?";
}

function renderCategoryPhase() {
  showPhase("category");
  const isCG = state.you_are_clue_giver;
  if (isCG) {
    $("phase-category").querySelector(".card").classList.remove("hidden");
    $("category-waiting").classList.add("hidden");
    if (state.category) {
      $("category-current").classList.remove("hidden");
      $("category-current").innerHTML = categoryHTML(state.category);
      $("category-confirm").classList.remove("hidden");
      $("category-pick-banner").textContent = "Lock in if you like this one, or reroll / type your own.";
    } else {
      $("category-current").classList.add("hidden");
      $("category-confirm").classList.add("hidden");
      $("category-pick-banner").textContent = "You're the clue-giver this round.";
    }
  } else {
    $("phase-category").querySelector(".card").classList.add("hidden");
    $("category-waiting").classList.remove("hidden");
    $("waiting-name").textContent = findClueGiverName();
  }
}

function renderCluePhase() {
  showPhase("clue");
  $("clue-category").innerHTML = categoryHTML(state.category);
  $("spec-low").textContent = state.category.low;
  $("spec-high").textContent = state.category.high;
  if (state.you_are_clue_giver) {
    $("clue-giver-view").classList.remove("hidden");
    $("clue-waiting").classList.add("hidden");
    $("secret-num").textContent = state.actual_number;
    $("spectrum-marker").style.left = `${state.actual_number}%`;
    $("clue-input").value = "";
    setTimeout(() => $("clue-input").focus(), 50);
  } else {
    $("clue-giver-view").classList.add("hidden");
    $("clue-waiting").classList.remove("hidden");
    $("clue-giver-name").textContent = findClueGiverName();
  }
}

function renderGuessPhase() {
  showPhase("guess");
  $("guess-category").innerHTML = categoryHTML(state.category);
  $("guess-spec-low").textContent = state.category.low;
  $("guess-spec-high").textContent = state.category.high;
  $("guess-clue-giver").textContent = findClueGiverName();
  $("guess-clue-text").textContent = state.clue;
  const progress = `${state.guess_count}/${state.guesser_count} guesses in`;
  $("guess-progress").textContent = progress;

  if (state.you_are_clue_giver) {
    $("guesser-view").classList.add("hidden");
    $("guesser-locked").classList.add("hidden");
    $("clue-giver-waiting").classList.remove("hidden");
  } else if (state.you_guessed) {
    $("guesser-view").classList.add("hidden");
    $("guesser-locked").classList.remove("hidden");
    $("clue-giver-waiting").classList.add("hidden");
  } else {
    $("guesser-view").classList.remove("hidden");
    $("guesser-locked").classList.add("hidden");
    $("clue-giver-waiting").classList.add("hidden");
    $("guess-marker").style.left = `${pendingGuess}%`;
    $("guess-slider").value = pendingGuess;
    $("guess-number").textContent = pendingGuess;
  }
}

function renderRevealPhase() {
  showPhase("reveal");
  const result = state.round_result;
  if (!result) return;
  $("reveal-category").innerHTML = categoryHTML(result.category);
  $("reveal-spec-low").textContent = result.category.low;
  $("reveal-spec-high").textContent = result.category.high;
  $("reveal-clue-giver").textContent = result.clue_giver_name;
  $("reveal-clue-text").textContent = result.clue || "(no clue)";
  $("reveal-actual").textContent = result.actual;
  $("reveal-actual-marker").style.left = `${result.actual}%`;

  const markers = $("reveal-guess-markers");
  markers.innerHTML = "";
  result.results.forEach((r) => {
    const pin = document.createElement("div");
    pin.className = "guess-pin";
    pin.style.left = `${r.guess}%`;
    const label = document.createElement("div");
    label.className = "guess-pin-label";
    label.style.left = `${r.guess}%`;
    label.textContent = r.name;
    markers.appendChild(pin);
    markers.appendChild(label);
  });

  const list = $("reveal-results");
  list.innerHTML = "";
  if (result.aborted) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="muted">Round aborted (clue-giver disconnected).</span>`;
    list.appendChild(li);
  } else {
    result.results.forEach((r) => {
      const li = document.createElement("li");
      const diff = Math.abs(result.actual - r.guess);
      const ptsClass = r.points === 0 ? "pts zero" : "pts";
      li.innerHTML = `
        <span class="name">${escapeHTML(r.name)}</span>
        <span class="guess">guessed ${r.guess} (off by ${diff})</span>
        <span class="${ptsClass}">+${r.points}</span>
      `;
      list.appendChild(li);
    });
  }

  if (state.you_are_host) {
    $("reveal-host-controls").classList.remove("hidden");
    $("reveal-guest-msg").classList.add("hidden");
  } else {
    $("reveal-host-controls").classList.add("hidden");
    $("reveal-guest-msg").classList.remove("hidden");
  }
}

function renderEndedPhase() {
  showPhase("ended");
  if (state.winners && state.winners.length === 1) {
    $("winner-headline").textContent = `${state.winners[0]} wins!`;
  } else if (state.winners && state.winners.length > 1) {
    $("winner-headline").textContent = `Tie: ${state.winners.join(", ")}`;
  } else {
    $("winner-headline").textContent = "Game over";
  }
  const list = $("final-scores");
  list.innerHTML = "";
  const sorted = [...state.players].sort((a, b) => b.score - a.score);
  sorted.forEach((p) => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="name">${escapeHTML(p.name)}</span><span class="pts">${p.score}</span>`;
    list.appendChild(li);
  });
  if (state.you_are_host) {
    $("ended-host-controls").classList.remove("hidden");
  } else {
    $("ended-host-controls").classList.add("hidden");
  }
}

function render() {
  if (!state) return;
  if (state.phase === "lobby") {
    renderLobby();
    return;
  }
  showView("game");
  renderScoreboard();
  switch (state.phase) {
    case "category": renderCategoryPhase(); break;
    case "clue":     renderCluePhase(); break;
    case "guess":    renderGuessPhase(); break;
    case "reveal":   renderRevealPhase(); break;
    case "ended":    renderEndedPhase(); break;
  }
}
