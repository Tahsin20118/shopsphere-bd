// Dynamic product lines for purchase / sales order forms (Django formset "lines").
(function () {
  const body = document.getElementById("lines-body");
  if (!body) return;
  const total = document.getElementById("id_lines-TOTAL_FORMS");
  const template = document.getElementById("empty-row");
  const subtotalEl = document.getElementById("subtotal-display");
  const totalEl = document.getElementById("total-display");

  const money = (n) => "৳ " + n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function recalc() {
    let subtotal = 0;
    body.querySelectorAll(".line-row").forEach(function (row) {
      if (row.classList.contains("d-none")) return;
      const qty = parseFloat(row.querySelector('[name$="-quantity"]').value) || 0;
      const price = parseFloat(row.querySelector('[name$="-unit_price"]').value) || 0;
      const line = qty * price;
      row.querySelector(".line-total").textContent = line ? money(line) : "—";
      subtotal += line;
    });
    let total = subtotal;
    document.querySelectorAll("[data-total-effect]").forEach(function (input) {
      const v = parseFloat(input.value) || 0;
      total += input.dataset.totalEffect === "minus" ? -v : v;
    });
    subtotalEl.textContent = money(subtotal);
    totalEl.textContent = money(total);
  }

  function addRow() {
    const index = parseInt(total.value, 10);
    body.insertAdjacentHTML("beforeend", template.innerHTML.replace(/__prefix__/g, index));
    total.value = index + 1;
    recalc();
  }

  document.getElementById("add-line").addEventListener("click", addRow);

  body.addEventListener("click", function (event) {
    const button = event.target.closest(".remove-line");
    if (!button) return;
    const row = button.closest(".line-row");
    const flag = row.querySelector('[name$="-DELETE"]');
    if (flag) flag.checked = true;
    row.classList.add("d-none");
    recalc();
  });

  body.addEventListener("change", function (event) {
    if (event.target.matches('[name$="-product"]')) {
      const option = event.target.selectedOptions[0];
      const price = option && option.dataset.price;
      const row = event.target.closest(".line-row");
      if (price) row.querySelector('[name$="-unit_price"]').value = price;
    }
    recalc();
  });
  document.addEventListener("input", recalc);
  recalc();
})();
