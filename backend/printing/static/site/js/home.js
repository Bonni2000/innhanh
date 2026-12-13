(() => {
  const boot = JSON.parse(document.getElementById("boot").textContent);
  const $ = (id) => document.getElementById(id);
  const { vnd } = Price;
  const el = (tag, props = {}, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids.filter((k) => k !== null && k !== undefined));
    return node;
  };
  const paperOf = (id) => boot.papers.find((p) => p.id === id);
  const cookie = () => document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] || "";
  let csrf = cookie();
  let signedIn = boot.signedIn;
  let files = [];
  let serial = 0;
  let sending = false;
  let sent = false;

  async function post(url, body) {
    let response;
    try {
      response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(body) });
    } catch { throw { message: "Mất kết nối mạng. Bạn kiểm tra rồi thử lại nhé." }; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw { message: data.error || "Máy chủ đang bận, bạn thử lại nhé.", field: data.field, status: response.status };
    return data;
  }

  let toastTimer;
  function toast(text) {
    $("toast").textContent = text;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").hidden = true; }, 7000);
  }

  /* ── đăng ký, đăng nhập ── */
  const auth = $("auth");
  let mode = "register";
  function setMode(next) {
    mode = next;
    const login = mode === "login";
    $("auth-title").textContent = login ? "Đăng nhập" : "Đăng ký để gửi file";
    $("auth-lead").hidden = login;
    document.querySelector('[data-field="name"]').hidden = login;
    $("a-pass").autocomplete = login ? "current-password" : "new-password";
    $("auth-go").textContent = login ? "Đăng nhập" : "Đăng ký";
    $("swap-q").textContent = login ? "Chưa có tài khoản?" : "Đã có tài khoản?";
    $("swap").textContent = login ? "Đăng ký" : "Đăng nhập";
    showError();
  }
  function showError(field, message = "") {
    for (const name of ["name", "phone", "password"]) {
      const on = field === name;
      $("e-" + name).textContent = on ? message : "";
      const input = document.querySelector(`[data-field="${name}"] input`);
      input.setAttribute("aria-describedby", "e-" + name);
      input.toggleAttribute("aria-invalid", on);
      if (on) { input.setAttribute("aria-invalid", "true"); input.focus(); }
    }
  }
  function openAuth(next) {
    setMode(next);
    if (!auth.open) auth.showModal();
    (mode === "login" ? $("a-phone") : $("a-name")).focus();
  }
  document.querySelectorAll("[data-auth]").forEach((b) => b.addEventListener("click", () => openAuth(b.dataset.auth)));
  $("swap").addEventListener("click", () => openAuth(mode === "login" ? "register" : "login"));
  auth.querySelector("[data-close]").addEventListener("click", () => auth.close());
  auth.addEventListener("click", (event) => { if (event.target === auth) auth.close(); });
  $("auth-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const go = $("auth-go");
    if (go.disabled) return;
    go.disabled = true;
    try {
      const data = await post(`/api/${mode}/`, { name: $("a-name").value, phone: $("a-phone").value, password: $("a-pass").value });
      csrf = data.csrf;
      signedIn = true;
      const next = new URLSearchParams(location.search).get("next");
      if (!files.length) {
        // chỉ đi tới trang trong web này
        location.href = next && /^\/(?![/\\])/.test(next) ? next : data.staff ? "/admin/" : mode === "login" ? ASSETS.orders : "/";
        return;
      }
      auth.close();
      document.querySelector("[data-auth]")?.replaceWith(el("a", { href: ASSETS.orders, textContent: "Đơn của tôi" }));
      summary();
      pump();
    } catch (error) {
      showError(error.field || "password", error.message);
    } finally { go.disabled = false; }
  });

  /* ── thêm file ── */
  const picker = $("picker");
  document.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => picker.click()));
  picker.addEventListener("change", () => { add([...picker.files]); picker.value = ""; });

  function settle(f) {
    /* giấy này không in kiểu đang chọn thì chuyển sang kiểu gần nhất có giá */
    const paper = paperOf(f.paper);
    const order = [[f.color, f.sides], [f.color, 3 - f.sides], [f.color === "bw" ? "color" : "bw", f.sides], [f.color === "bw" ? "color" : "bw", 3 - f.sides]];
    const found = order.find(([color, sides]) => Price.unit(paper, color, sides) !== null);
    if (found) [f.color, f.sides] = found;
  }

  function add(list) {
    if (!boot.accepting || !list.length) return;
    if (!boot.papers.length) return toast("Tiệm đang cập nhật bảng giá, bạn quay lại sau nhé.");
    const skipped = [];
    for (const file of list) {
      const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
      if (files.length >= boot.maxFiles) { skipped.push(`Mỗi đơn tối đa ${boot.maxFiles} file.`); break; }
      if (!boot.types.includes(ext)) { skipped.push(`“${file.name}”: tiệm chưa nhận loại file này, bạn lưu thành PDF nhé.`); continue; }
      if (!file.size) { skipped.push(`“${file.name}” là file trống.`); continue; }
      if (file.size > boot.maxMb * 1048576) { skipped.push(`“${file.name}” lớn hơn ${boot.maxMb} MB.`); continue; }
      const picture = /^(jpe?g|png|webp|gif|bmp|tiff?|heic)$/.test(ext);
      const f = { key: ++serial, file, ext, state: "wait", sent: 0, pages: 1, copies: 1, sides: 1, color: picture ? "color" : "bw", paper: boot.papers[0].id, extras: new Set(), note: "" };
      settle(f);
      files.push(f);
      card(f);
      f.reading = true;
      Pages(file, ext).then((info) => {
        f.reading = false;
        if (f.touched) delete info.pages;
        if (info.pages) f.pages = Math.min(info.pages, 5000);
        f.ask = !info.pages && !f.touched;
        f.sure = info.sure;
        f.warn = info.warn;
        if (info.thumb) f.ui.thumb.replaceChildren(info.thumb);
        refresh(f);
      });
    }
    if (skipped.length) toast(skipped.join("\n"));
    if (!files.length) return;
    showDesk();
    summary();
    if (signedIn) pump(); else openAuth("register");
  }

  function showDesk() {
    const on = files.length > 0;
    if ($("desk").hidden === !on) return;
    $("desk").hidden = !on;
    $("hero").hidden = on;
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  /* ── một thẻ file ── */
  const size = (n) => (n < 1048576 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 1048576).toFixed(1).replace(".", ",") + " MB");

  function segment(f, legend, name, choices) {
    const box = el("div", { className: "seg" });
    for (const [value, label] of choices) {
      const input = el("input", { type: "radio", name: `${name}-${f.key}`, value });
      input.addEventListener("change", () => { f[name] = name === "sides" ? +value : value; settle(f); refresh(f); });
      box.append(el("label", {}, input, label));
    }
    return el("fieldset", { className: "opt" }, el("legend", { textContent: legend }), box);
  }
  function number(f, label, name, max) {
    const id = `${name}-${f.key}`;
    const input = el("input", { type: "number", id, min: 1, max, value: f[name], inputMode: "numeric" });
    input.addEventListener("input", () => {
      const value = Math.floor(+input.value);
      f.bad = { ...f.bad, [name]: !(value >= 1 && value <= max) };
      if (!f.bad[name]) f[name] = value;
      if (name === "pages") { f.touched = true; f.ask = false; }
      refresh(f);
    });
    return el("div", { className: "opt" }, el("label", { htmlFor: id, textContent: label }), input);
  }

  function card(f) {
    const ui = (f.ui = {});
    ui.thumb = el("div", { className: "thumb" }, el("b", { textContent: f.ext }));
    ui.state = el("p", { className: "file-state" });
    ui.fill = el("i");
    ui.meter = el("div", { className: "meter" }, ui.fill);
    const remove = el("button", { type: "button", className: "x", innerHTML: "&times;" });
    remove.setAttribute("aria-label", `Bỏ file ${f.file.name}`);
    remove.addEventListener("click", () => {
      f.gone = true;
      f.xhr?.abort();
      files = files.filter((other) => other !== f);
      ui.root.remove();
      showDesk();
      summary();
      pump();
    });
    ui.paper = el("select", { id: `paper-${f.key}` }, ...boot.papers.map((p) => el("option", { value: p.id, textContent: p.name })));
    ui.paper.addEventListener("change", () => { f.paper = +ui.paper.value; settle(f); refresh(f); });
    ui.pages = number(f, "Số trang", "pages", 5000);
    ui.copies = number(f, "Số bản", "copies", 1000);
    ui.hint = el("p", { className: "hint" });
    ui.checks = el("div", { className: "checks" }, ...boot.extras.map((e) => {
      const input = el("input", { type: "checkbox", value: e.id });
      input.addEventListener("change", () => { f.extras[input.checked ? "add" : "delete"](e.id); refresh(f); });
      return el("label", {}, input, el("span", {}, e.name + " ", el("small", { textContent: e.price ? `${vnd(e.price)} ${e.unitLabel}` : "miễn phí" })));
    }));
    const note = el("input", { className: "file-note", maxLength: 300, placeholder: "Dặn riêng file này, ví dụ: chỉ in trang 3 đến 10" });
    note.setAttribute("aria-label", `Dặn riêng cho ${f.file.name}`);
    note.addEventListener("input", () => { f.note = note.value; });
    ui.root = el("li", { className: "file" }, ui.thumb,
      el("div", { className: "file-body" },
        el("div", { className: "file-head" },
          el("div", { className: "file-top" }, el("p", { className: "file-name", textContent: f.file.name }), remove), ui.state, ui.meter),
        el("div", { className: "opts" },
          el("div", { className: "opt" }, el("label", { htmlFor: `paper-${f.key}`, textContent: "Giấy" }), ui.paper),
          segment(f, "Màu", "color", [["bw", "Đen trắng"], ["color", "In màu"]]),
          segment(f, "Mặt in", "sides", [["1", "1 mặt"], ["2", "2 mặt"]]),
          ui.pages, ui.copies, ui.hint),
        ui.checks, note));
    $("files").append(ui.root);
    refresh(f);
  }

  function refresh(f) {
    const { ui } = f;
    const paper = paperOf(f.paper);
    ui.paper.value = f.paper;
    ui.root.querySelectorAll("input[type=radio]").forEach((input) => {
      const isColor = input.name.startsWith("color");
      input.checked = input.value === String(isColor ? f.color : f.sides);
      input.disabled = isColor
        ? [1, 2].every((sides) => Price.unit(paper, input.value, sides) === null)
        : Price.unit(paper, f.color, +input.value) === null;
    });
    ui.checks.querySelectorAll("input").forEach((input) => { input.checked = f.extras.has(+input.value); });
    for (const name of ["pages", "copies"]) {
      const input = ui[name].querySelector("input");
      if (document.activeElement !== input) { input.value = name === "pages" && f.ask ? "" : f[name]; if (f.bad) f.bad[name] = false; }
    }
    ui.pages.classList.toggle("ask", !!f.ask);
    ui.hint.textContent = f.warn || (f.reading ? "Đang đếm số trang…" : f.ask ? "Tiệm chưa đếm được số trang của file này. Bạn nhập giúp nhé."
      : f.sides === 2 && f.pages > 1 ? `${f.pages} trang in 2 mặt hết ${Price.sheets(f.pages, 2)} tờ mỗi bản.` : "");
    ui.hint.hidden = !ui.hint.textContent;
    progress(f);
    summary();
  }

  function progress(f) {
    const { ui } = f;
    const part = f.sent / f.file.size;
    ui.state.className = "file-state" + (f.state === "error" ? " bad" : "");
    const text = { wait: signedIn ? "Chờ tải lên" : "Đăng ký xong sẽ tải lên", up: `Đang tải ${Math.floor(part * 100)}%`, done: "Đã tải lên" }[f.state];
    ui.state.textContent = f.state === "error" ? f.error + " " : `${size(f.file.size)} · ${text}`;
    if (f.state === "error") {
      const again = el("button", { type: "button", className: "link", textContent: "Thử lại" });
      again.addEventListener("click", () => { f.state = "wait"; f.sent = 0; refresh(f); signedIn ? pump() : openAuth("login"); });
      ui.state.append(again);
    }
    ui.meter.hidden = f.state !== "up";
    ui.fill.style.transform = `scaleX(${part})`;
  }

  /* ── tải thẳng lên R2, ba file một lúc ── */
  function pump() {
    if (!signedIn) return;
    for (const f of files) {
      if (files.filter((x) => x.state === "up").length >= 3) return;
      if (f.state === "wait") upload(f);
    }
  }

  async function upload(f) {
    f.state = "up";
    f.sent = 0;
    refresh(f);
    try {
      const ticket = await post("/api/uploads/", { name: f.file.name, size: f.file.size });
      if (f.gone) return;
      await new Promise((resolve, reject) => {
        const xhr = (f.xhr = new XMLHttpRequest());
        xhr.open("PUT", ticket.url);
        for (const [name, value] of Object.entries(ticket.headers)) xhr.setRequestHeader(name, value);
        xhr.upload.onprogress = (event) => { f.sent = event.loaded; progress(f); };
        xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : reject({ message: "Kho file từ chối, bạn thử lại nhé." }));
        xhr.onerror = () => reject({ message: "Đứt mạng giữa chừng." });
        xhr.onabort = () => reject({ message: "Đã dừng." });
        xhr.send(f.file);
      });
      f.id = ticket.id;
      f.state = "done";
    } catch (error) {
      if (f.gone) return;
      f.state = "error";
      f.error = error.message || "Không tải lên được.";
      if (error.status === 401) { signedIn = false; openAuth("login"); }
    }
    refresh(f);
    pump();
  }

  /* ── phiếu in ── */
  function problemOf() {
    if (files.some((f) => f.bad?.pages || f.bad?.copies)) return "Có số trang hoặc số bản chưa đúng.";
    const ask = files.find((f) => f.ask);
    if (ask) return `Bạn nhập số trang cho “${ask.file.name}” nhé.`;
    if (files.some((f) => f.state === "error")) return "Có file chưa tải lên được. Bạn bấm Thử lại hoặc bỏ file đó ra.";
    return "";
  }
  function showProblem(text) { $("problem").textContent = text; $("problem").hidden = !text; }

  function summary() {
    let total = 0;
    $("slip-lines").replaceChildren(...files.map((f) => {
      const price = Price.line(f, paperOf(f.paper), boot.extras);
      total += price;
      return el("li", {}, el("span", {}, f.file.name, el("small", { textContent: `${paperOf(f.paper).name}, ${f.color === "bw" ? "đen trắng" : "màu"}, ${f.sides} mặt, ${f.pages} trang × ${f.copies} bản` })), el("b", { textContent: vnd(price) }));
    }));
    $("total").textContent = vnd(total);
    $("same").hidden = files.length < 2;
    const uploading = signedIn && files.some((f) => f.state === "up" || f.state === "wait");
    $("send").textContent = sending ? "Đang gửi…" : !signedIn ? "Đăng ký để gửi đơn" : uploading ? "Đang tải file lên…" : "Gửi đơn in";
    $("send").disabled = sending || uploading;
    showProblem("");
  }

  $("same").addEventListener("click", () => {
    const [first, ...rest] = files;
    for (const f of rest) {
      Object.assign(f, { paper: first.paper, color: first.color, sides: first.sides, copies: first.copies, extras: new Set(first.extras) });
      refresh(f);
    }
    toast(`Đã áp dụng kiểu in của “${first.file.name}” cho tất cả.`);
  });

  $("slip").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!signedIn) return openAuth("register");
    if (sending) return;
    const problem = problemOf();
    if (problem) return showProblem(problem);
    sending = true;
    summary();
    try {
      const order = await post("/api/orders/", {
        note: $("note").value, pickupAt: $("pickup").value,
        files: files.map((f) => ({ id: f.id, paper: f.paper, color: f.color, sides: f.sides, pages: f.pages, copies: f.copies, extras: [...f.extras], note: f.note })),
      });
      sent = true;
      location.href = `${ASSETS.orders}?moi=${encodeURIComponent(order.reference)}`;
    } catch (error) {
      sending = false;
      summary();
      showProblem(error.message);
      if (error.status === 401) { signedIn = false; openAuth("login"); }
    }
  });
  window.addEventListener("beforeunload", (event) => { if (files.length && !sent) event.preventDefault(); });

  /* ── kéo thả vào bất kỳ đâu ── */
  let depth = 0;
  const carriesFiles = (event) => boot.accepting && !auth.open && [...(event.dataTransfer?.types || [])].includes("Files");
  addEventListener("dragenter", (event) => { if (carriesFiles(event)) { depth++; $("veil").hidden = false; } });
  addEventListener("dragleave", (event) => { if (carriesFiles(event) && --depth <= 0) { depth = 0; $("veil").hidden = true; } });
  addEventListener("dragover", (event) => { if (carriesFiles(event)) event.preventDefault(); });
  addEventListener("drop", (event) => {
    depth = 0;
    $("veil").hidden = true;
    if (carriesFiles(event)) { event.preventDefault(); add([...event.dataTransfer.files]); }
  });

  /* ── tính thử ── */
  if ($("calc")) {
    const kinds = [["bw", 1, "đen trắng 1 mặt"], ["bw", 2, "đen trắng 2 mặt"], ["color", 1, "màu 1 mặt"], ["color", 2, "màu 2 mặt"]];
    const calc = () => {
      const paper = paperOf(+$("calc-paper").value);
      const old = $("calc-kind").value;
      const open = kinds.filter(([color, sides]) => Price.unit(paper, color, sides) !== null);
      $("calc-kind").replaceChildren(...open.map(([color, sides, label]) => el("option", { value: color + sides, textContent: label })));
      if (open.some(([color, sides]) => color + sides === old)) $("calc-kind").value = old;
      const kind = open.find(([color, sides]) => color + sides === $("calc-kind").value);
      const pages = Math.floor(+$("calc-pages").value), copies = Math.floor(+$("calc-copies").value);
      if (!kind || !(pages >= 1) || !(copies >= 1)) return $("calc-out").replaceChildren("Bạn nhập số trang và số bản nhé.");
      const sheets = Price.sheets(pages, kind[1]) * copies, unit = Price.unit(paper, kind[0], kind[1]);
      $("calc-out").replaceChildren(el("strong", { textContent: vnd(sheets * unit) }), `${sheets} tờ × ${vnd(unit)}`);
    };
    $("calc").addEventListener("input", calc);
    $("calc").addEventListener("submit", (event) => event.preventDefault());
    $("calc-kind").append(el("option", { value: "bw2" }));
    $("calc-kind").value = "bw2";
    calc();
  }

  if (!signedIn && new URLSearchParams(location.search).get("vao")) openAuth("login");
})();
