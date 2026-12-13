/* Cách tính tiền, song sinh với OrderFile.reprice() trong models.py. Máy chủ luôn tính lại khi nhận đơn. */
window.Price = {
  vnd: (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "đ",
  sheets: (pages, sides) => (sides === 2 ? Math.ceil(pages / 2) : pages),
  unit: (paper, color, sides) => paper.prices[color + sides],
  line(file, paper, extras) {
    const sheets = this.sheets(file.pages, file.sides);
    const times = { copy: file.copies, sheet: sheets * file.copies, file: 1 };
    let total = sheets * file.copies * (this.unit(paper, file.color, file.sides) || 0);
    for (const extra of extras) if (file.extras.has(extra.id)) total += extra.price * times[extra.unit];
    return total;
  },
};
