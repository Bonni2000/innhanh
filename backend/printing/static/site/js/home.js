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

  /* kiểu in chung cho mọi file; file nào bấm "Chỉnh riêng" (own) thì tách ra giữ kiểu của nó */
  const common = { key: "chung", paper: boot.papers[0]?.id, sides: 1, copies: 1, extras: new Set() };
  const followers = () => files.filter((f) => !f.own);

  function settle(t) {
    /* giấy này không in số mặt đang chọn thì chuyển sang số mặt còn lại */
    const paper = paperOf(t.paper);
    if (Price.unit(paper, t.sides) === null && Price.unit(paper, 3 - t.sides) !== null) t.sides = 3 - t.sides;
  }

  function follow(f) {
    if (f.own) return;
    Object.assign(f, { paper: common.paper, sides: common.sides, copies: common.copies, extras: new Set(common.extras) });
    /* file một trang thì không có gì để in ở mặt sau, đừng tính giá 2 mặt */
    f.oneSided = f.sides === 2 && f.pages === 1 && !f.ask && !f.reading && Price.unit(paperOf(f.paper), 1) !== null;
    if (f.oneSided) f.sides = 1;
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
      const f = { key: ++serial, file, ext, state: "wait", sent: 0, pages: 1, picture: /^(jpe?g|png|webp|gif|bmp|heic|heif)$/.test(ext), own: false, note: "" };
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
    frame();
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

  function number(t, label, name, max, changed) {
    const id = `${name}-${t.key}`;
    const input = el("input", { type: "number", id, min: 1, max, value: t[name], inputMode: "numeric" });
    input.addEventListener("input", () => {
      const value = Math.floor(+input.value);
      t.bad = { ...t.bad, [name]: !(value >= 1 && value <= max) };
      if (!t.bad[name]) t[name] = value;
      if (name === "pages") { t.touched = true; t.ask = false; }
      changed();
    });
    return el("div", { className: "opt" }, el("label", { htmlFor: id, textContent: label }), input);
  }
  function syncNumber(t, box, name) {
    const input = box.querySelector("input");
    if (document.activeElement === input) return;
    input.value = name === "pages" && t.ask ? "" : t[name];
    if (t.bad) t.bad[name] = false;
  }

  /* bộ nút giấy, mặt in, số bản, gia công: dùng cho bảng chung và cho file chỉnh riêng */
  function options(t, changed) {
    const paper = el("select", { id: `paper-${t.key}` }, ...boot.papers.map((p) => el("option", { value: p.id, textContent: p.name })));
    paper.addEventListener("change", () => { t.paper = +paper.value; settle(t); changed(); });
    const sides = [1, 2].map((n) => {
      const input = el("input", { type: "radio", name: `sides-${t.key}`, value: n });
      input.addEventListener("change", () => { t.sides = n; changed(); });
      return input;
    });
    const copies = number(t, "Số bản", "copies", 1000, changed);
    const checks = boot.extras.map((e) => {
      const input = el("input", { type: "checkbox", value: e.id });
      input.addEventListener("change", () => { t.extras[input.checked ? "add" : "delete"](e.id); changed(); });
      return input;
    });
    const root = el("div", {},
      el("div", { className: "opts" },
        el("div", { className: "opt" }, el("label", { htmlFor: paper.id, textContent: "Giấy" }), paper),
        el("fieldset", { className: "opt" }, el("legend", { textContent: "Mặt in" }),
          el("div", { className: "seg" }, ...sides.map((input, i) => el("label", {}, input, `${i + 1} mặt`)))),
        copies),
      el("div", { className: "checks" }, ...boot.extras.map((e, i) => el("label", {}, checks[i],
        el("span", {}, e.name + " ", el("small", { textContent: e.price ? `${vnd(e.price)} ${e.unitLabel}` : "miễn phí" }))))));
    const sync = () => {
      paper.value = t.paper;
      for (const input of sides) {
        input.checked = +input.value === t.sides;
        input.disabled = Price.unit(paperOf(t.paper), +input.value) === null;
      }
      for (const input of checks) input.checked = t.extras.has(+input.value);
      syncNumber(t, copies, "copies");
    };
    return { root, sync };
  }

  let shared;
  if (boot.papers.length) {
    settle(common);
    shared = options(common, () => { followers().forEach(refresh); frame(); });
    $("common-opts").append(shared.root);
  }

  /* bảng chung và các nút phụ thuộc vào số file đang có */
  function frame() {
    const mine = followers(), lone = mine.filter((f) => f.oneSided).length;
    $("common").hidden = !mine.length;
    $("common-title").textContent = files.length === 1 ? "Kiểu in" : mine.length === files.length ? `Kiểu in cho cả ${files.length} file` : `Kiểu in cho ${mine.length} file còn lại`;
    $("common-hint").hidden = !lone;
    $("common-hint").textContent = lone ? `${files.length === 1 ? "File" : `${lone} file`} chỉ có 1 trang nên in và tính giá 1 mặt. Muốn in hai ảnh lên hai mặt của một tờ, bạn ghi vào ô Dặn tiệm nhé.` : "";
    for (const f of files) f.ui.toggle.hidden = files.length === 1 && !f.own;
    shared.sync();
    summary();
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
      frame();
      pump();
    });
    ui.pages = number(f, "Số trang", "pages", 5000, () => refresh(f));
    ui.hint = el("p", { className: "hint" });
    ui.toggle = el("button", { type: "button", className: "link" });
    ui.toggle.addEventListener("click", () => {
      f.own = !f.own;
      f.bad = { ...f.bad, copies: false };
      refresh(f);
      frame();
    });
    const note = el("input", { className: "file-note", maxLength: 300, placeholder: "Dặn riêng, ví dụ: chỉ in trang 3 đến 10" });
    note.setAttribute("aria-label", `Dặn riêng cho ${f.file.name}`);
    note.addEventListener("input", () => { f.note = note.value; });
    follow(f);
    ui.options = options(f, () => refresh(f));
    ui.own = el("div", { className: "file-own" }, ui.options.root, note);
    ui.root = el("li", { className: "file" }, ui.thumb,
      el("div", { className: "file-head" },
        el("div", { className: "file-top" }, el("p", { className: "file-name", textContent: f.file.name }), remove),
        ui.state, ui.meter, ui.pages, ui.hint, ui.toggle),
      ui.own);
    ui.pages.classList.add("file-pages");
    $("files").append(ui.root);
    refresh(f);
  }

  function refresh(f) {
    const { ui } = f;
    follow(f);
    ui.options.sync();
    ui.own.hidden = !f.own;
    ui.toggle.textContent = f.own ? "Dùng lại kiểu in chung" : "Chỉnh riêng file này";
    ui.toggle.setAttribute("aria-expanded", f.own);
    /* ảnh luôn là một trang, khỏi hỏi */
    ui.pages.hidden = f.picture && !f.ask;
    syncNumber(f, ui.pages, "pages");
    ui.pages.classList.toggle("ask", !!f.ask);
    ui.hint.textContent = f.warn || (f.reading && !f.picture ? "Đang đếm số trang…" : f.ask ? "Tiệm chưa đếm được số trang của file này. Bạn nhập giúp nhé."
      : f.sides === 2 && f.pages > 1 ? `In 2 mặt hết ${Price.sheets(f.pages, 2)} tờ mỗi bản.` : "");
    ui.hint.hidden = !ui.hint.textContent;
    progress(f);
    frame();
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
    if (files.some((f) => f.bad?.pages || (f.own ? f : common).bad?.copies)) return "Có số trang hoặc số bản chưa đúng.";
    const ask = files.find((f) => f.ask);
    if (ask) return `Bạn nhập số trang cho “${ask.file.name}” nhé.`;
    if (files.some((f) => f.state === "error")) return "Có file chưa tải lên được. Bạn bấm Thử lại hoặc bỏ file đó ra.";
    return "";
  }
  function showProblem(text) { $("problem").textContent = text; $("problem").hidden = !text; }

  function summary() {
    let total = 0;
    const price = (list) => list.reduce((sum, f) => sum + Price.line(f, paperOf(f.paper), boot.extras), 0);
    const line = (title, list) => {
      const pages = list.reduce((sum, f) => sum + f.pages, 0), [f] = list;
      total += price(list);
      return el("li", {}, el("span", {}, title, el("small", { textContent: `${paperOf(f.paper).name}, ${f.sides} mặt, ${pages} trang × ${f.copies} bản` })), el("b", { textContent: vnd(price(list)) }));
    };
    /* các file cùng kiểu in chung gộp thành một dòng, phiếu không dài theo số ảnh */
    const groups = [1, 2].map((n) => followers().filter((f) => f.sides === n)).filter((list) => list.length);
    $("slip-lines").replaceChildren(...groups.map((list) => line(list.length > 1 ? `${list.length} file` : list[0].file.name, list)),
      ...files.filter((f) => f.own).map((f) => line(f.file.name, [f])));
    $("total").textContent = vnd(total);
    const uploading = signedIn && files.some((f) => f.state === "up" || f.state === "wait");
    $("send").textContent = sending ? "Đang gửi…" : !signedIn ? "Đăng ký để gửi đơn" : uploading ? "Đang tải file lên…" : "Gửi đơn in";
    $("send").disabled = sending || uploading;
    showProblem("");
  }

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
        payment: document.querySelector("[name=payment]:checked")?.value || "cash",
        files: files.map((f) => ({ id: f.id, paper: f.paper, sides: f.sides, pages: f.pages, copies: f.copies, extras: [...f.extras], note: f.own ? f.note : "" })),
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
  document.querySelectorAll("[name=payment]").forEach((radio) => radio.addEventListener("change", () => {
    $("pay-hint").hidden = radio.value !== "transfer";
  }));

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
    const calc = () => {
      const paper = paperOf(+$("calc-paper").value);
      const old = +$("calc-sides").value;
      const open = [1, 2].filter((n) => Price.unit(paper, n) !== null);
      $("calc-sides").replaceChildren(...open.map((n) => el("option", { value: n, textContent: `${n} mặt` })));
      if (open.includes(old)) $("calc-sides").value = old;
      const sides = +$("calc-sides").value;
      const pages = Math.floor(+$("calc-pages").value), copies = Math.floor(+$("calc-copies").value);
      if (!sides || !(pages >= 1) || !(copies >= 1)) return $("calc-out").replaceChildren("Bạn nhập số trang và số bản nhé.");
      const sheets = Price.sheets(pages, sides) * copies, unit = Price.unit(paper, sides);
      $("calc-out").replaceChildren(el("strong", { textContent: vnd(sheets * unit) }), `${sheets} tờ × ${vnd(unit)}`);
    };
    $("calc").addEventListener("input", calc);
    $("calc").addEventListener("submit", (event) => event.preventDefault());
    $("calc-sides").append(el("option", { value: 2 }));
    calc();
  }

  if (!signedIn && new URLSearchParams(location.search).get("vao")) openAuth("login");
})();
