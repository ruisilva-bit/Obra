"use strict";

const board = document.querySelector("[data-board]");
if (board) {
  const feedback = document.querySelector("[data-feedback]");
  let dragged = null;
  let highlighted = null;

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

  async function move(form, focusControl) {
    if (form.dataset.pending) return;
    const card = form.closest("[data-card]");
    const previous = card.closest("[data-lane]");
    const select = form.elements.status;
    const target = Array.from(board.querySelectorAll("[data-lane]")).find(lane => lane.dataset.lane === select.value);
    if (!target || target === previous) return;
    const payload = new FormData(form);
    form.dataset.pending = "true";
    card.setAttribute("aria-busy", "true");
    card.draggable = false;
    select.disabled = true;
    form.querySelector("button").disabled = true;
    feedback.textContent = "A mover empreiteiro…";
    feedback.classList.remove("error");
    let focusUnclaimed = false;
    try {
      const response = await fetch(form.action, {method: "POST", body: payload, headers: {Accept: "application/json"}});
      if (!response.ok) {
        const result = response.headers.get("Content-Type")?.includes("application/json") ? await response.json() : {};
        throw new Error(result.message || "Alteração não confirmada. Atualize o quadro antes de repetir.");
      }
      const result = await response.json();
      if (result.status !== target.dataset.lane) throw new Error("Alteração não confirmada. Atualize o quadro.");
      focusUnclaimed = document.activeElement === document.body || form.contains(document.activeElement);
      form.elements.version.value = result.version;
      target.querySelector(".cards").append(card);
      refreshLane(previous);
      refreshLane(target);
      feedback.textContent = `Empreiteiro movido para ${select.selectedOptions[0].textContent}.`;
    } catch (error) {
      focusUnclaimed = document.activeElement === document.body || form.contains(document.activeElement);
      select.value = previous.dataset.lane;
      feedback.classList.add("error");
      feedback.textContent = error instanceof TypeError ? "Ligação interrompida. Atualize o quadro antes de repetir." : error.message;
    } finally {
      delete form.dataset.pending;
      card.removeAttribute("aria-busy");
      card.draggable = true;
      select.disabled = false;
      form.querySelector("button").disabled = false;
      if (focusUnclaimed && focusControl) focusControl.focus();
    }
  }

  board.addEventListener("submit", event => {
    if (!event.target.matches("[data-move]")) return;
    event.preventDefault();
    move(event.target, event.submitter || event.target.elements.status);
  });
  board.addEventListener("dragstart", event => {
    dragged = event.target.closest("[data-card]");
    if (dragged) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", "obra-card");
    }
  });
  board.addEventListener("dragover", event => {
    const lane = event.target.closest("[data-lane]");
    if (!dragged || !lane) return;
    highlight(lane);
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  });
  board.addEventListener("drop", event => {
    const lane = event.target.closest("[data-lane]");
    if (!lane || !dragged) return;
    event.preventDefault();
    const form = dragged.querySelector("[data-move]");
    form.elements.status.value = lane.dataset.lane;
    move(form, form.elements.status);
  });
  board.addEventListener("dragend", () => {
    dragged = null;
    highlight(null);
  });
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
