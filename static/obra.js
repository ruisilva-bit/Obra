"use strict";

const board = document.querySelector("[data-board]");
if (board) enableBoard(board);

function enableBoard(board) {
  const feedback = document.querySelector("[data-feedback]");
  const lanes = [...board.querySelectorAll("[data-lane]")];
  const laneFor = status => lanes.find(lane => lane.dataset.lane === status);
  const laneName = lane => lane.querySelector("[data-lane-name]").textContent;
  const openerFor = card => card.querySelector("[data-open-ticket]");
  const controlSelector = "a, button, input, select, textarea, label, [contenteditable]";
  const hasModifiers = event => event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
  let drag = null;
  let highlighted = null;
  let scrollFrame = 0;
  let feedbackTimer;
  let suppressMouseClick = false;

  function showLane(lane) {
    board.scrollLeft = lane.offsetLeft - lanes[0].offsetLeft;
  }

  function prepareCard(card) {
    openerFor(card).setAttribute("aria-describedby", "drag-help");
  }

  board.querySelectorAll("[data-card]").forEach(prepareCard);
  document.querySelector("[data-board-help]").hidden = false;
  setupBoardNavigation(board, lanes, showLane);
  board.addEventListener("focusin", event => {
    const lane = event.target.closest("[data-lane]");
    if (!lane || drag || board.scrollWidth <= board.clientWidth) return;
    showLane(lane);
  });

  function announce(message, {error = false, persistent = false} = {}) {
    clearTimeout(feedbackTimer);
    feedback.textContent = message;
    feedback.classList.toggle("error", error);
    if (!persistent) feedbackTimer = setTimeout(() => { feedback.textContent = ""; }, error ? 10000 : 4500);
  }

  function highlight(lane) {
    if (highlighted === lane) return;
    highlighted?.removeAttribute("data-drop");
    highlighted = lane;
    highlighted?.setAttribute("data-drop", "");
  }

  function refreshLane(lane) {
    const count = lane.querySelector(".cards").childElementCount;
    lane.querySelector(".count").textContent = count;
    lane.querySelector(".lane-empty").hidden = count !== 0;
  }

  function insertSorted(container, card) {
    const name = node => node.querySelector("[data-open-ticket]").textContent.trim();
    const mine = name(card);
    const before = [...container.children].find(other => {
      if (other === card) return false;
      const order = mine.localeCompare(name(other), "pt", {sensitivity: "base"});
      return order < 0 || (order === 0 && Number(card.dataset.card) < Number(other.dataset.card));
    });
    container.insertBefore(card, before || null);
  }

  async function move(card, target) {
    const previous = card.closest("[data-lane]");
    if (!target || target === previous || card.hasAttribute("aria-busy")) return;
    const form = card.querySelector("[data-move]");
    const payload = new FormData(form);
    payload.set("status", target.dataset.lane);
    card.setAttribute("aria-busy", "true");
    announce("A mover empreiteiro…", {persistent: true});
    try {
      const response = await fetch(form.action, {method: "POST", body: payload, headers: {Accept: "application/json"}});
      if (!response.ok) {
        const result = response.headers.get("Content-Type")?.includes("application/json") ? await response.json() : {};
        throw new Error(result.message || "Alteração não confirmada. Atualize o quadro antes de repetir.");
      }
      const result = await response.json();
      if (result.status !== target.dataset.lane) throw new Error("Alteração não confirmada. Atualize o quadro.");
      const opener = openerFor(card);
      const focused = document.activeElement === opener;
      form.elements.version.value = result.version;
      card.dataset.status = result.status;
      insertSorted(target.querySelector(".cards"), card);
      refreshLane(previous);
      refreshLane(target);
      if (focused) opener.focus();
      announce(`Empreiteiro movido para ${laneName(target)}.`);
    } catch (error) {
      showLane(previous);
      announce(error instanceof TypeError ? "Ligação interrompida. Atualize o quadro antes de repetir." : error.message, {error: true});
    } finally {
      card.removeAttribute("aria-busy");
    }
  }

  function finish(target) {
    const {card, mode, id, timer, active, preview} = drag;
    drag = null;
    clearTimeout(timer);
    cancelAnimationFrame(scrollFrame);
    scrollFrame = 0;
    highlight(null);
    card.removeAttribute("data-dragging");
    board.removeAttribute("data-pointer-drag");
    preview?.remove();
    if (!active) return;
    if (mode === "mouse") {
      suppressMouseClick = true;
      if (card.hasPointerCapture(id)) card.releasePointerCapture(id);
    }
    const source = card.closest("[data-lane]");
    if (target && target !== source) {
      showLane(target);
      move(card, target);
    } else {
      showLane(source);
      announce("Arrasto cancelado. O cartão ficou na mesma coluna.");
    }
  }

  function pointerLane() {
    const lane = document.elementFromPoint(drag.x, drag.y)?.closest("[data-lane]");
    return lane && board.contains(lane) ? lane : null;
  }

  function edgeSpeed(point, start, end, zone) {
    const delta = point < start + zone ? point - start - zone : Math.max(0, point - end + zone);
    return Math.max(-18, Math.min(18, delta / 2));
  }

  function scrollDuringDrag() {
    const bounds = board.getBoundingClientRect();
    if (drag.y >= bounds.top && drag.y <= bounds.bottom && board.scrollWidth > board.clientWidth) {
      board.scrollLeft += edgeSpeed(drag.x, bounds.left, bounds.right, 42);
    }
    const body = pointerLane()?.querySelector(".lane-body");
    if (body && body.scrollHeight > body.clientHeight && getComputedStyle(body).overflowY === "auto") {
      const viewport = body.getBoundingClientRect();
      body.scrollTop += edgeSpeed(drag.y, viewport.top, Math.min(viewport.bottom, innerHeight), 42);
    }
    window.scrollBy(0, edgeSpeed(drag.y, 0, innerHeight, 48));
    highlight(pointerLane());
    scrollFrame = requestAnimationFrame(scrollDuringDrag);
  }

  function begin(target, point, mode, id) {
    const card = target.closest("[data-card]");
    const control = target.closest(controlSelector);
    if (drag || !card || card.hasAttribute("aria-busy") || (control && control !== openerFor(card))) return false;
    drag = {card, mode, id, startX: point.clientX, startY: point.clientY, x: point.clientX, y: point.clientY};
    return true;
  }

  function distance(point) {
    return Math.hypot(point.clientX - drag.startX, point.clientY - drag.startY);
  }

  function positionPreview(point) {
    drag.x = point.clientX;
    drag.y = point.clientY;
    drag.preview.style.left = `${Math.max(8, Math.min(drag.x + 12, innerWidth - drag.preview.offsetWidth - 8))}px`;
    drag.preview.style.top = `${Math.max(8, drag.y - 52)}px`;
    highlight(pointerLane());
    if (!scrollFrame && distance(point) >= 7) scrollFrame = requestAnimationFrame(scrollDuringDrag);
  }

  function lift(point) {
    drag.active = true;
    drag.card.setAttribute("data-dragging", "");
    board.setAttribute("data-pointer-drag", "");
    const preview = document.createElement("div");
    preview.className = "drag-preview";
    preview.setAttribute("aria-hidden", "true");
    preview.textContent = openerFor(drag.card).textContent;
    document.body.append(preview);
    drag.preview = preview;
    positionPreview(point);
  }

  board.addEventListener("pointerdown", event => {
    if (event.pointerType === "touch" || !event.isPrimary || event.button !== 0) return;
    suppressMouseClick = false;
    if (!hasModifiers(event)) begin(event.target, event, "mouse", event.pointerId);
  });
  window.addEventListener("pointermove", event => {
    if (drag?.mode !== "mouse" || drag.id !== event.pointerId) return;
    if (!drag.active) {
      if (distance(event) < 7) return;
      drag.card.setPointerCapture(event.pointerId);
      lift(event);
    } else positionPreview(event);
  });
  window.addEventListener("pointerup", event => {
    if (drag?.mode !== "mouse" || drag.id !== event.pointerId) return;
    if (drag.active) positionPreview(event);
    finish(drag.active ? pointerLane() : null);
  });
  for (const type of ["pointercancel", "lostpointercapture"]) {
    window.addEventListener(type, event => {
      if (drag?.mode === "mouse" && drag.id === event.pointerId) finish(null);
    });
  }

  // Keep native scrolling until pickup. Changing touch-action mid-gesture cannot do this.
  board.addEventListener("touchstart", event => {
    if (event.touches.length !== 1) {
      if (drag?.mode === "touch") finish(null);
      return;
    }
    const point = event.changedTouches[0];
    if (begin(event.target, point, "touch", point.identifier)) {
      drag.timer = setTimeout(() => lift(point), 380);
    }
  }, {passive: true});
  board.addEventListener("touchmove", event => {
    if (drag?.mode !== "touch") return;
    const point = Array.from(event.changedTouches).find(touch => touch.identifier === drag.id);
    if (!point) return;
    if (!event.cancelable || (!drag.active && distance(point) >= 7)) finish(null);
    else if (drag.active) {
      event.preventDefault();
      positionPreview(point);
    }
  }, {passive: false});
  for (const type of ["touchend", "touchcancel"]) {
    board.addEventListener(type, event => {
      if (drag?.mode !== "touch") return;
      const point = Array.from(event.changedTouches).find(touch => touch.identifier === drag.id);
      if (!point) return;
      if (drag.active && type === "touchend" && event.cancelable) {
        event.preventDefault();
        positionPreview(point);
        finish(pointerLane());
      } else finish(null);
    }, {passive: false});
  }
  board.addEventListener("contextmenu", event => {
    if (drag?.mode === "touch") event.preventDefault();
  });

  board.addEventListener("keydown", event => {
    const opener = event.target.closest("[data-open-ticket]");
    if (!opener || hasModifiers(event)) return;
    const card = opener.closest("[data-card]");
    const pickup = event.key === " ";
    if (pickup && !drag && !card.hasAttribute("aria-busy")) {
      event.preventDefault();
      if (event.repeat) return;
      drag = {card, mode: "keyboard", active: true, lane: card.closest("[data-lane]")};
      card.setAttribute("data-dragging", "");
      highlight(drag.lane);
      announce(`Cartão selecionado em ${laneName(drag.lane)}. Use as setas para escolher a coluna.`, {persistent: true});
    } else if (drag?.card === card && drag.mode === "keyboard") {
      if (pickup || event.key === "Escape" || event.key === "Enter") {
        event.preventDefault();
        if (!event.repeat) finish(event.key === "Escape" ? null : drag.lane);
      } else if (["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        const step = ["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1;
        drag.lane = lanes[lanes.indexOf(drag.lane) + step] || drag.lane;
        highlight(drag.lane);
        showLane(drag.lane);
        announce(`Coluna de destino: ${laneName(drag.lane)}.`, {persistent: true});
      }
    }
  });
  board.addEventListener("focusout", event => {
    if (drag?.mode === "keyboard" && openerFor(drag.card) === event.target) finish(null);
  });
  window.addEventListener("keydown", event => {
    if (drag && event.key === "Escape") finish(null);
  });
  window.addEventListener("blur", () => { if (drag) finish(null); });

  const ticket = setupTicket((oldCard, newCard) => {
    prepareCard(newCard);
    const previous = oldCard.closest("[data-lane]");
    const target = laneFor(newCard.dataset.status);
    oldCard.remove();
    insertSorted(target.querySelector(".cards"), newCard);
    if (previous !== target) refreshLane(previous);
    refreshLane(target);
    return newCard;
  });
  board.addEventListener("click", event => {
    if (suppressMouseClick && event.detail && event.pointerType !== "touch") {
      event.preventDefault();
      suppressMouseClick = false;
      return;
    }
    const card = event.target.closest("[data-card]");
    if (!card || hasModifiers(event)) return;
    const control = event.target.closest(controlSelector);
    if (control && control !== openerFor(card)) return;
    event.preventDefault();
    if (!drag && !card.hasAttribute("aria-busy")) ticket(card);
  });
}

function setupBoardNavigation(board, lanes, showLane) {
  const navigation = document.querySelector("[data-board-navigation]");
  const position = navigation.querySelector("[data-board-position]");
  const marks = [...navigation.querySelector("[data-phase-progress]").children];
  const buttons = [...navigation.querySelectorAll("[data-lane-step]")];
  const currentIndex = () => {
    const start = lanes[0].offsetLeft;
    const distance = lane => Math.abs(lane.offsetLeft - start - board.scrollLeft);
    return lanes.indexOf(lanes.reduce((nearest, lane) => distance(lane) < distance(nearest) ? lane : nearest));
  };
  function update() {
    const index = currentIndex();
    position.textContent = `${index + 1} de ${lanes.length}`;
    marks.forEach((mark, i) => mark.toggleAttribute("data-current", i === index));
    buttons.forEach(button => button.setAttribute("aria-disabled", String(!lanes[index + Number(button.dataset.laneStep)])));
  }
  for (const button of buttons) {
    button.addEventListener("click", () => {
      const lane = lanes[currentIndex() + Number(button.dataset.laneStep)];
      if (lane) showLane(lane);
    });
  }
  board.addEventListener("scroll", update, {passive: true});
  window.addEventListener("resize", update);
  update();
  navigation.hidden = false;
}

function setupTicket(replaceCard) {
  const dialog = document.querySelector("[data-ticket]");
  const title = dialog.querySelector("[data-ticket-title]");
  const summary = dialog.querySelector("[data-ticket-summary]");
  const content = dialog.querySelector("[data-ticket-content]");
  const scroll = dialog.querySelector("[data-ticket-scroll]");
  const feedback = dialog.querySelector("[data-ticket-feedback]");
  const close = dialog.querySelector("[data-ticket-close]");
  const headers = {"X-Obra-Ticket": "1"};
  let card, url, loading, saving, drafts;
  const snapshot = form => new URLSearchParams(new FormData(form)).toString();
  const dirty = () => [...content.querySelectorAll("form")].some(form => drafts.get(form) !== snapshot(form));

  function announce(message, error = false) {
    feedback.textContent = message;
    feedback.classList.toggle("error", error);
  }

  async function busyText(response) {
    if (response.ok || !response.headers.get("Content-Type")?.includes("text/plain")) return "";
    return (await response.text()).trim();
  }

  async function fragment(response) {
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const result = page.querySelector("[data-ticket-fragment]");
    if (!result) throw new Error("Resposta inválida");
    return result;
  }

  function render(result) {
    title.textContent = result.querySelector("[data-name]").textContent;
    summary.textContent = result.querySelector("[data-summary]").textContent;
    content.replaceChildren(result.querySelector(".detail-grid"));
    drafts = new Map([...content.querySelectorAll("form")].map(form => [form, snapshot(form)]));
  }

  async function load() {
    const request = new AbortController();
    loading?.abort();
    loading = request;
    announce("A carregar ficha…");
    try {
      const response = await fetch(url, {headers, signal: request.signal});
      if (!response.ok) {
        const busy = await busyText(response);
        throw Object.assign(new Error(busy || "Ficha indisponível"), {busy: Boolean(busy)});
      }
      const result = await fragment(response);
      if (request.signal.aborted) return;
      render(result);
      announce("");
    } catch (error) {
      if (request.signal.aborted) return;
      announce(error.busy ? error.message : "Não foi possível carregar a ficha.", true);
      const retry = document.createElement("button");
      retry.textContent = "Tentar novamente";
      retry.addEventListener("click", load);
      content.replaceChildren(retry);
    }
  }

  function confirmDiscard() {
    return !dirty() || window.confirm("Tem alterações por guardar. Quer descartá-las?");
  }

  function dismiss() {
    if (saving || !confirmDiscard()) return;
    loading?.abort();
    dialog.close();
    card.querySelector("[data-open-ticket]").focus({preventScroll: true});
  }

  dialog.addEventListener("cancel", event => { event.preventDefault(); dismiss(); });
  close.addEventListener("click", dismiss);
  dialog.addEventListener("click", event => {
    if (event.target.closest("[data-saved-values-link]")) {
      event.preventDefault();
      const saved = content.querySelector("#saved-values");
      saved.focus({preventScroll: true});
      saved.scrollIntoView({block: "start"});
      return;
    }
    if (!event.target.closest("[data-ticket-reset]")) return;
    event.preventDefault();
    if (saving || !confirmDiscard()) return;
    content.replaceChildren();
    scroll.scrollTop = 0;
    close.focus();
    load();
  });
  dialog.addEventListener("submit", async event => {
    event.preventDefault();
    if (saving) return;
    const form = event.target;
    const isComment = form.matches("[data-comment]");
    const isEdit = form.matches("[data-edit]");
    if (!isEdit && !isComment) return;
    const body = new FormData(form);
    const comment = content.querySelector("[data-comment] textarea");
    const commentDraft = comment.value;
    saving = true;
    content.inert = true;
    close.disabled = true;
    announce("A guardar…");
    try {
      const response = await fetch(form.action, {method: "POST", headers, body});
      const busy = await busyText(response);
      if (busy) {
        announce(busy, true);
        scroll.scrollTop = 0;
        return;
      }
      const result = await fragment(response);
      if (isComment) {
        content.querySelector("[data-timeline]").replaceWith(result.querySelector("[data-timeline]"));
        const next = content.querySelector("[data-comment]");
        drafts.delete(form);
        if (response.ok) drafts.set(next, snapshot(next));
        announce(response.ok ? "Comentário adicionado." : "Comentário não guardado.", !response.ok);
      } else {
        render(result);
        content.querySelector("[data-comment] textarea").value = commentDraft;
        if (response.ok) card = replaceCard(card, result.querySelector("[data-card-update]").content.firstElementChild);
        else drafts.delete(content.querySelector("[data-edit]"));
        announce(response.ok ? "Ficha guardada." : "");
        if (response.ok) scroll.scrollTop = 0;
      }
    } catch {
      announce("Não foi possível confirmar a gravação. Reveja os dados antes de repetir.", true);
      scroll.scrollTop = 0;
    } finally {
      saving = false;
      content.inert = false;
      close.disabled = false;
      const failed = !isComment && (content.querySelector("[data-edit] [aria-invalid=true]") || content.querySelector(".notice.error[role=alert]"));
      const focus = isComment ? content.querySelector("[data-comment] textarea") : failed || content.querySelector("[role=alert][tabindex]") || close;
      focus.focus({preventScroll: true});
      if (failed && focus === failed) failed.scrollIntoView({block: "center"});
    }
  });

  // With interactive-widget=resizes-content the keyboard shrinks the viewport; keep the focused field visible.
  const keepFocusVisible = () => {
    const field = document.activeElement;
    if (dialog.open && field?.matches("input, select, textarea") && scroll.contains(field)) field.scrollIntoView({block: "center"});
  };
  window.addEventListener("resize", keepFocusVisible);
  window.visualViewport?.addEventListener("resize", keepFocusVisible);

  return selected => {
    card = selected;
    const opener = card.querySelector("[data-open-ticket]");
    url = opener.href;
    title.textContent = opener.textContent;
    summary.textContent = "";
    content.replaceChildren();
    drafts = new Map();
    dialog.showModal();
    scroll.scrollTop = 0;
    load();
  };
}

const comparison = document.querySelector("[data-compare]");
if (comparison) {
  const feedback = comparison.querySelector("[data-selection]");
  comparison.addEventListener("change", event => {
    if (event.target.name !== "selected") return;
    const count = new FormData(comparison).getAll("selected").length;
    feedback.textContent = `${count} na seleção · ${comparison.querySelectorAll("tbody tr").length} na grelha`;
  });
}

const comment = document.querySelector("[data-comment]");
if (comment) {
  const button = comment.querySelector("button");
  comment.addEventListener("submit", event => {
    if (button.disabled) event.preventDefault();
    button.disabled = true;
    button.textContent = "A guardar…";
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = "Adicionar comentário";
  });
}

const importForm = document.querySelector("[data-import]");
if (importForm) {
  const button = importForm.querySelector("button");
  const feedback = document.querySelector("[data-import-feedback]");
  const manualFields = ["name", "contact", "phone", "email", "locality", "nif", "address", "source_url", "price_cents", "follow_up_on", "notes"];
  importForm.addEventListener("submit", event => {
    if (button.disabled) event.preventDefault();
    importForm.querySelectorAll("[data-manual]").forEach(input => input.remove());
    const createForm = document.querySelector("[data-edit]");
    for (const name of manualFields) {
      const field = createForm?.elements[name];
      if (!field) continue;
      const copy = document.createElement("input");
      copy.type = "hidden";
      copy.name = `manual-${name}`;
      copy.value = field.value;
      copy.dataset.manual = "";
      importForm.append(copy);
    }
    button.disabled = true;
    feedback.hidden = false;
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    feedback.hidden = true;
  });
}

document.querySelector(".import-panel [role=alert][tabindex], .import-panel [role=status][tabindex]")?.focus();
document.querySelector("[data-edit] [aria-invalid=true]")?.focus();
