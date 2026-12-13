/* Đếm trang và lấy ảnh trang đầu ngay trong trình duyệt, file chưa cần lên mạng. */
window.Pages = (() => {
  const BIG = 80 * 1024 * 1024;
  let pdfjs;

  async function pdf(file) {
    if (file.size > BIG) return {};
    pdfjs ||= import(window.ASSETS.pdf).then((lib) => {
      lib.GlobalWorkerOptions.workerSrc = window.ASSETS.worker;
      return lib;
    });
    const lib = await pdfjs;
    const task = lib.getDocument({ data: await file.arrayBuffer(), isEvalSupported: false });
    try {
      const doc = await task.promise;
      const result = { pages: doc.numPages, sure: true };
      try {
        const page = await doc.getPage(1);
        const base = page.getViewport({ scale: 1 });
        const viewport = page.getViewport({ scale: 300 / Math.max(base.width, base.height) });
        const canvas = document.createElement("canvas");
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
        result.thumb = canvas;
      } catch { /* không vẽ được trang đầu thì thôi */ }
      return result;
    } catch (error) {
      if (error?.name === "PasswordException") return { warn: "File có mật khẩu. Bạn gỡ mật khẩu rồi gửi lại, hoặc ghi mật khẩu ở ô dặn riêng." };
      return {};
    } finally {
      task.destroy();
    }
  }

  /* docx, pptx là file zip; số trang nằm trong docProps/app.xml */
  async function office(file, tag) {
    const tail = new DataView(await file.slice(Math.max(0, file.size - 66000)).arrayBuffer());
    let end = tail.byteLength - 22;
    while (end >= 0 && tail.getUint32(end, true) !== 0x06054b50) end--;
    if (end < 0) return {};
    const size = tail.getUint32(end + 12, true), start = tail.getUint32(end + 16, true);
    const list = new DataView(await file.slice(start, start + size).arrayBuffer());
    const text = new TextDecoder();
    for (let at = 0; at + 46 <= list.byteLength && list.getUint32(at, true) === 0x02014b50;) {
      const nameLength = list.getUint16(at + 28, true);
      if (text.decode(new Uint8Array(list.buffer, at + 46, nameLength)) === "docProps/app.xml") {
        const method = list.getUint16(at + 10, true), packed = list.getUint32(at + 20, true), offset = list.getUint32(at + 42, true);
        const head = new DataView(await file.slice(offset, offset + 30).arrayBuffer());
        const from = offset + 30 + head.getUint16(26, true) + head.getUint16(28, true);
        let stream = file.slice(from, from + packed).stream();
        if (method === 8) stream = stream.pipeThrough(new DecompressionStream("deflate-raw"));
        const found = (await new Response(stream).text()).match(new RegExp(`<${tag}>(\\d+)</${tag}>`));
        return found && +found[1] > 0 ? { pages: +found[1] } : {};
      }
      at += 46 + nameLength + list.getUint16(at + 30, true) + list.getUint16(at + 32, true);
    }
    return {};
  }

  async function image(file) {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.alt = "";
    img.src = url;
    try { await img.decode(); return { pages: 1, sure: true, thumb: img }; } catch { URL.revokeObjectURL(url); return { pages: 1, sure: true }; }
  }

  /* {pages, sure, thumb, warn}: thiếu pages nghĩa là khách phải tự nhập */
  return async function read(file, ext) {
    try {
      if (ext === "pdf") return await pdf(file);
      if (ext === "docx") return await office(file, "Pages");
      if (ext === "pptx") return await office(file, "Slides");
      if (/^(jpe?g|png|webp|gif|bmp)$/.test(ext)) return await image(file);
      if (ext === "heic") return { pages: 1, sure: true };
    } catch (error) { console.warn("Không đọc được số trang", error); }
    return {};
  };
})();
