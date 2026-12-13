/* Bàn in: tự cập nhật, báo số đơn chờ trên tab, hộp từ chối. */
(() => {
  const board = document.getElementById("board"), dialog = document.getElementById("reject");
  const title = document.title;
  let html = board.innerHTML, pending = +board.dataset.pending;
  // mỗi lần tải trang có một token CSRF mới, bỏ ra khi so sánh
  const plain = (text) => text.replace(/name="csrfmiddlewaretoken" value="[^"]*"/g, "");
  const label = () => { document.title = pending ? `(${pending}) ${title}` : title; };
  label();

  async function refresh() {
    if (dialog.open || board.contains(document.activeElement)) return;
    const response = await fetch(location.pathname, { credentials: "same-origin" });
    if (!response.ok) return;
    if (response.redirected) { location.reload(); return; }
    const fresh = new DOMParser().parseFromString(await response.text(), "text/html").getElementById("board");
    if (!fresh || plain(fresh.innerHTML) === plain(html)) return;
    const known = new Set([...board.querySelectorAll("[data-order]")].map((card) => card.dataset.order));
    html = fresh.innerHTML;
    pending = +fresh.dataset.pending;
    board.replaceChildren(...fresh.childNodes);
    board.querySelectorAll(".is-pending [data-order]").forEach((card) => { if (!known.has(card.dataset.order)) card.classList.add("is-new"); });
    label();
  }
  setInterval(() => refresh().catch(() => {}), 15000);

  board.addEventListener("click", (event) => {
    const button = event.target.closest("[data-reject]");
    if (!button) return;
    dialog.querySelector("form").action = button.dataset.action;
    dialog.querySelector("h2").textContent = `Từ chối đơn ${button.dataset.reject}`;
    dialog.querySelector("textarea").value = "";
    dialog.showModal();
  });
  // bấm đúp không gửi hai lần
  document.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    setTimeout(() => event.target.querySelectorAll("button").forEach((b) => { b.disabled = true; }));
  });
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.querySelector(".pn-quick").addEventListener("click", (event) => {
    if (event.target.type === "button") dialog.querySelector("textarea").value = event.target.textContent;
  });
})();
