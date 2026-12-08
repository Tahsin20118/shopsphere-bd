// Confirmation dialogs for destructive actions: <form data-confirm="Are you sure?">
document.addEventListener("submit", function (event) {
  const message = event.target.dataset && event.target.dataset.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
});

// Show only the payment fields that apply to the chosen method.
document.querySelectorAll("[data-payment-form]").forEach(function (form) {
  const method = form.querySelector('[name="payment_method"]');
  const provider = form.querySelector('[data-field="provider"]');
  const reference = form.querySelector('[data-field="reference"]');
  function refresh() {
    provider.classList.toggle("d-none", method.value !== "mfs");
    reference.classList.toggle("d-none", method.value === "cash");
  }
  method.addEventListener("change", refresh);
  refresh();
});
