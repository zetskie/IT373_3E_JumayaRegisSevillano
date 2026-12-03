(function () {
  'use strict';

  // ---- Light / dark mode toggle -------------------------------------
  var root = document.documentElement;
  var toggle = document.getElementById('theme-toggle');
  if (toggle) {
    toggle.addEventListener('click', function () {
      var next = root.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-bs-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) {}
    });
  }

  // ---- Invoice form: add/remove lines and live totals ----------------
  var form = document.getElementById('invoice-form');
  if (!form) { return; }

  var body = document.getElementById('items-body');
  var totalForms = document.getElementById('id_items-TOTAL_FORMS');
  var template = document.getElementById('empty-form-template');
  var taxInput = document.getElementById('id_tax_rate');

  function money(value) {
    return value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function round2(value) {
    return Math.round((value + Number.EPSILON) * 100) / 100;
  }

  function recalc() {
    var subtotal = 0;
    var rows = body.querySelectorAll('tr.item-row');
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      var cell = row.querySelector('.line-total');
      if (row.style.display === 'none') { continue; }
      var qty = parseFloat(row.querySelector('input[name$="-quantity"]').value) || 0;
      var price = parseFloat(row.querySelector('input[name$="-unit_price"]').value) || 0;
      var line = round2(qty * price);
      cell.textContent = money(line);
      subtotal += line;
    }
    subtotal = round2(subtotal);
    var rate = parseFloat(taxInput.value) || 0;
    var tax = round2(subtotal * rate / 100);
    document.getElementById('js-subtotal').textContent = money(subtotal);
    document.getElementById('js-tax').textContent = money(tax);
    document.getElementById('js-total').textContent = money(round2(subtotal + tax));
  }

  document.getElementById('add-item').addEventListener('click', function () {
    var index = parseInt(totalForms.value, 10);
    body.insertAdjacentHTML('beforeend', template.innerHTML.replace(/__prefix__/g, index));
    totalForms.value = index + 1;
    recalc();
  });

  form.addEventListener('click', function (event) {
    var button = event.target.closest('.remove-row');
    if (!button) { return; }
    var row = button.closest('tr.item-row');
    // Tick Django's DELETE checkbox and hide the row so the formset stays in step.
    row.querySelector('input[type="checkbox"][name$="-DELETE"]').checked = true;
    row.style.display = 'none';
    recalc();
  });

  form.addEventListener('input', recalc);
  recalc();
})();
