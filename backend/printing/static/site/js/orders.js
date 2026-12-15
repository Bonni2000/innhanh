(() => {
  const root = document.getElementById("orders");
  const cookie = () => document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] || "";
  const toast = (text) => {
    const box = document.getElementById("toast");
    box.textContent = text;
    box.hidden = false;
    setTimeout(() => { box.hidden = true; }, 6000);
  };

  async function reload() {
    const response = await fetch(location.href, { credentials: "same-origin" });
    if (!response.ok || response.redirected) return;
    const fresh = new DOMParser().parseFromString(await response.text(), "text/html").getElementById("orders");
    if (fresh && fresh.innerHTML !== root.dataset.last) {
      root.dataset.last = fresh.innerHTML;
      root.replaceChildren(...fresh.childNodes);
    }
  }
  root.dataset.last = root.innerHTML;
  let sendingProof = false;
  const tick = () => { if (!document.hidden && !sendingProof && !root.querySelector("[data-sure]")) reload().catch(() => {}); };
  setInterval(tick, 20000);
  document.addEventListener("visibilitychange", tick);

  // bấm lần đầu để hỏi lại, lần hai mới huỷ
  root.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-cancel]");
    if (!button) return;
    if (!("sure" in button.dataset)) {
      button.dataset.sure = "";
      button.textContent = "Bấm lần nữa để huỷ";
      setTimeout(() => { delete button.dataset.sure; button.textContent = "Huỷ đơn"; }, 4000);
      return;
    }
    button.disabled = true;
    try {
      const response = await fetch(button.dataset.cancel, { method: "POST", headers: { "X-CSRFToken": cookie() } });
      if (!response.ok) toast((await response.json()).error);
      await reload();
    } catch { toast("Mất kết nối mạng. Bạn thử lại nhé."); }
    button.disabled = false;
  });

  // chọn ảnh xong là gửi luôn, không cần bấm thêm nút
  root.addEventListener("change", async (event) => {
    const form = event.target.closest("[data-proof]");
    if (!form || !event.target.files?.length) return;
    const label = form.querySelector("label");
    const body = new FormData();
    body.append("file", event.target.files[0]);
    sendingProof = true;
    label.classList.add("busy");
    label.lastChild.textContent = "Đang gửi ảnh…";
    try {
      const response = await fetch(form.dataset.proof, { method: "POST", headers: { "X-CSRFToken": cookie() }, body });
      toast(response.ok ? "Đã gửi ảnh. Tiệm kiểm tra xong sẽ đánh dấu đã nhận tiền." : (await response.json()).error);
    } catch { toast("Mất kết nối mạng. Bạn thử lại nhé."); }
    sendingProof = false;
    root.dataset.last = "";  // vẽ lại cả khi lỗi, để nút về như cũ
    await reload().catch(() => {});
  });
})();
