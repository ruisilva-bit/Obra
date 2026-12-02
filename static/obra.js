"use strict";

const board = document.querySelector("[data-board]");
if (board) enableBoard(board);

function enableBoard(board) {
  const feedback = document.querySelector("[data-feedback]");
  const lanes = Array.from(board.querySelectorAll("[data-lane]"));
  const laneFor = status => lanes.find(lane => lane.dataset.lane === status);
  const laneName = lane => lane.querySelector("[data-lane-name]").textContent;
  let drag = null;
  let highlighted = null;
  let scrollFrame = 0;

  function announce(message, error = false) {
    feedback.textContent = message;
    feedback.classList.toggle("error", error);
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

  async function move(card, target, grip) {
    const previous = card.closest("[data-lane]");
    if (!target || target === previous || card.hasAttribute("aria-busy")) return;
    const form = card.querySelector("[data-move]");
    const payload = new FormData(form);
    payload.set("status", target.dataset.lane);
    card.setAttribute("aria-busy", "true");
    announce("A mover empreiteiro…");
    try {
      const response = await fetch(form.action, {method: "POST", body: payload, headers: {Accept: "application/json"}});
      if (!response.ok) {
        const result = response.headers.get("Content-Type")?.includes("application/json") ? await response.json() : {};
        throw new Error(result.message || "Alteração não confirmada. Atualize o quadro antes de repetir.");
      }
      const result = await response.json();
      if (result.status !== target.dataset.lane) throw new Error("Alteração não confirmada. Atualize o quadro.");
      const focused = document.activeElement === grip;
      form.elements.version.value = result.version;
      card.dataset.status = result.status;
      target.querySelector(".cards").append(card);
      refreshLane(previous);
      refreshLane(target);
      if (focused) grip.focus();
      announce(`Empreiteiro movido para ${laneName(target)}.`);
    } catch (error) {
      announce(error instanceof TypeError ? "Ligação interrompida. Atualize o quadro antes de repetir." : error.message, true);
    } finally {
      card.removeAttribute("aria-busy");
    }
  }

  function finish(target) {
    const {card, grip, active, preview} = drag;
    drag = null;
    cancelAnimationFrame(scrollFrame);
    highlight(null);
    card.removeAttribute("data-dragging");
    preview?.remove();
    if (!active) return;
    if (target && target !== card.closest("[data-lane]")) move(card, target, grip);
    else announce("Arrasto cancelado. O cartão ficou na mesma coluna.");
  }

  function pointerLane() {
    const lane = document.elementFromPoint(drag.x, drag.y)?.closest("[data-lane]");
    return lane && board.contains(lane) ? lane : null;
  }

  function scrollDuringDrag() {
    const edge = 72;
    const delta = drag.y < edge ? drag.y - edge : Math.max(0, drag.y - (window.innerHeight - edge));
    if (delta) window.scrollBy(0, Math.sign(delta) * Math.min(20, Math.abs(delta) / 3));
    highlight(pointerLane());
    scrollFrame = requestAnimationFrame(scrollDuringDrag);
  }

  board.addEventListener("pointerdown", event => {
    const grip = event.target.closest("[data-grip]");
    const card = grip?.closest("[data-card]");
    if (!grip || drag || !event.isPrimary || event.button !== 0 || card.hasAttribute("aria-busy")) return;
    drag = {card, grip, pointer: event.pointerId, startX: event.clientX, startY: event.clientY};
    grip.setPointerCapture(event.pointerId);
  });
  board.addEventListener("pointermove", event => {
    if (drag?.pointer !== event.pointerId) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (!drag.active) {
      if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 7) return;
      drag.active = true;
      drag.card.setAttribute("data-dragging", "");
      drag.preview = document.createElement("div");
      drag.preview.className = "drag-preview";
      drag.preview.setAttribute("aria-hidden", "true");
      drag.preview.textContent = drag.card.querySelector("[data-open-ticket]").textContent;
      document.body.append(drag.preview);
      scrollDuringDrag();
    }
    drag.preview.style.left = `${Math.max(8, Math.min(drag.x + 12, window.innerWidth - 196))}px`;
    drag.preview.style.top = `${Math.max(8, drag.y - 56)}px`;
    highlight(pointerLane());
  });
  board.addEventListener("pointerup", event => {
    if (drag?.pointer !== event.pointerId) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    finish(pointerLane());
  });
  for (const type of ["pointercancel", "lostpointercapture"]) {
    board.addEventListener(type, event => {
      if (drag?.pointer === event.pointerId) finish(null);
    });
  }
  board.addEventListener("keydown", event => {
    const grip = event.target.closest("[data-grip]");
    if (!grip || event.repeat) return;
    const card = grip.closest("[data-card]");
    const pickup = event.key === " " || event.key === "Enter";
    if (pickup && !drag && !card.hasAttribute("aria-busy")) {
      event.preventDefault();
      drag = {card, grip, active: true, lane: card.closest("[data-lane]")};
      card.setAttribute("data-dragging", "");
      highlight(drag.lane);
      announce(`Cartão selecionado em ${laneName(drag.lane)}. Use as setas para escolher a coluna.`);
    } else if (drag?.grip === grip && drag.pointer === undefined) {
      if (pickup || event.key === "Escape") {
        event.preventDefault();
        finish(pickup ? drag.lane : null);
      } else if (["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        const step = ["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1;
        drag.lane = lanes[lanes.indexOf(drag.lane) + step] || drag.lane;
        highlight(drag.lane);
        drag.lane.scrollIntoView({block: "nearest", inline: "nearest"});
        announce(`Coluna de destino: ${laneName(drag.lane)}.`);
      }
    }
  });
  board.addEventListener("focusout", event => {
    if (drag?.grip === event.target && drag.pointer === undefined) finish(null);
  });
  window.addEventListener("keydown", event => {
    if (drag && event.key === "Escape") finish(null);
  });
  window.addEventListener("blur", () => { if (drag) finish(null); });

  const ticket = setupTicket((oldCard, newCard) => {
    const previous = oldCard.closest("[data-lane]");
    const target = laneFor(newCard.dataset.status);
    if (previous === target) oldCard.replaceWith(newCard);
    else {
      oldCard.remove();
      target.querySelector(".cards").append(newCard);
      refreshLane(previous);
      refreshLane(target);
    }
    return newCard;
  });
  board.addEventListener("click", event => {
    const card = event.target.closest("[data-card]");
    if (!card || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const control = event.target.closest("a, button, input, select, textarea, label");
    if (control && !control.matches("[data-open-ticket]")) return;
    if (!control && window.getSelection()?.toString()) return;
    event.preventDefault();
    if (!drag && !card.hasAttribute("aria-busy")) ticket(card);
  });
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
      if (!response.ok) throw new Error("Ficha indisponível");
      const result = await fragment(response);
      if (request.signal.aborted) return;
      render(result);
      announce("");
    } catch {
      if (request.signal.aborted) return;
      announce("Não foi possível carregar a ficha.", true);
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
        announce(response.ok ? "Ficha guardada." : "Ficha não guardada.", !response.ok);
        scroll.scrollTop = 0;
      }
    } catch {
      announce("Não foi possível confirmar a gravação. Reveja os dados antes de repetir.", true);
      scroll.scrollTop = 0;
    } finally {
      saving = false;
      content.inert = false;
      close.disabled = false;
      const focus = isComment ? content.querySelector("[data-comment] textarea") : close;
      focus.focus({preventScroll: true});
    }
  });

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
  importForm.addEventListener("submit", event => {
    if (button.disabled) event.preventDefault();
    button.disabled = true;
    feedback.hidden = false;
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    feedback.hidden = true;
  });
}
