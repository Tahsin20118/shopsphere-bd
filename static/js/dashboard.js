// Dashboard charts (Chart.js). Data comes from the database via json_script.
(function () {
  const data = JSON.parse(document.getElementById("chart-data").textContent);
  const taka = (v) => "৳ " + Number(v).toLocaleString("en-IN");
  const palette = ["#1f4fd8", "#12a594", "#f5a524", "#e5484d", "#8e4ec6", "#0091ff", "#5b6488", "#30a46c"];

  new Chart(document.getElementById("salesChart"), {
    type: "line",
    data: { labels: data.months, datasets: [{ label: "Sales (৳)", data: data.sales, borderColor: "#1f4fd8",
      backgroundColor: "rgba(31,79,216,.12)", fill: true, tension: .3 }] },
    options: { maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (c) => taka(c.parsed.y) } } },
      scales: { y: { beginAtZero: true } } },
  });

  new Chart(document.getElementById("purchaseSalesChart"), {
    type: "bar",
    data: { labels: data.months, datasets: [
      { label: "Purchases received (৳)", data: data.purchases, backgroundColor: "#f5a524" },
      { label: "Sales (৳)", data: data.sales, backgroundColor: "#1f4fd8" } ] },
    options: { maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (c) => c.dataset.label.split(" (")[0] + ": " + taka(c.parsed.y) } } },
      scales: { y: { beginAtZero: true } } },
  });

  new Chart(document.getElementById("topProductsChart"), {
    type: "bar",
    data: { labels: data.top_products.labels, datasets: [{ label: "Units sold", data: data.top_products.values, backgroundColor: palette }] },
    options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } } },
  });

  new Chart(document.getElementById("categoryChart"), {
    type: "doughnut",
    data: { labels: data.stock_by_category.labels, datasets: [{ data: data.stock_by_category.values, backgroundColor: palette }] },
    options: { maintainAspectRatio: false, plugins: { legend: { position: "right" } } },
  });
})();
