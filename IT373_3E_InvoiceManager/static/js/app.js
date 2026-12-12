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

  // ---- Show / hide password ------------------------------------------
  document.querySelectorAll('.password-toggle').forEach(function (button) {
    button.addEventListener('click', function () {
      var input = document.getElementById(button.getAttribute('data-target'));
      if (!input) { return; }
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.setAttribute('aria-pressed', show ? 'true' : 'false');
      button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      button.querySelector('.eye-open').hidden = show;
      button.querySelector('.eye-shut').hidden = !show;
    });
  });

  // ---- Login and register checks (server checks these again) --------
  document.querySelectorAll('form[data-validate]').forEach(function (accountForm) {
    accountForm.addEventListener('submit', function (event) {
      var username = accountForm.querySelector('[name="username"]');
      var password = accountForm.querySelector('[name="password"]');
      var first = accountForm.querySelector('[name="password1"]');
      var second = accountForm.querySelector('[name="password2"]');
      var note = accountForm.querySelector('.form-check-note');
      if (!note) {
        note = document.createElement('div');
        note.className = 'alert alert-warning form-check-note';
        accountForm.insertBefore(note, accountForm.querySelector('button[type="submit"]'));
      }
      var problems = [];
      if (username && !/^[A-Za-z0-9@.+_-]+$/.test(username.value.trim())) {
        problems.push('Username can only contain letters, numbers, and @ . + - _.');
      }
      if (accountForm.getAttribute('data-validate') === 'register') {
        if (username && (username.value.trim().length < 3 || /^\d+$/.test(username.value.trim()))) {
          problems.push('Username must be at least 3 characters and cannot be only numbers.');
        }
        if (first && first.value.length < 8) {
          problems.push('Password must be at least 8 characters.');
        }
        if (first && /^\d+$/.test(first.value)) {
          problems.push('Password cannot be only numbers.');
        }
        if (first && second && first.value !== second.value) {
          problems.push('The two passwords do not match.');
        }
      } else if (password && !password.value.trim()) {
        problems.push('Enter your password.');
      }
      if (problems.length) {
        event.preventDefault();
        note.hidden = false;
        note.textContent = problems[0];
      } else {
        note.hidden = true;
      }
    });
  });

  // ---- Compact search: sort icons and the extra filter panel --------
  document.querySelectorAll('form.finder').forEach(function (finder) {
    var panel = finder.querySelector('.finder-extra');
    var opener = finder.querySelector('[data-finder-toggle]');
    var note = finder.querySelector('.finder-note');
    if (opener && panel) {
      opener.addEventListener('click', function () {
        var open = panel.hasAttribute('hidden');
        panel.hidden = !open;
        opener.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
    }
    finder.querySelectorAll('[data-order]').forEach(function (button) {
      button.addEventListener('click', function () {
        var hidden = finder.querySelector('[name="order"]');
        if (hidden) { hidden.value = button.getAttribute('data-order'); }
        if (typeof finder.requestSubmit === 'function') { finder.requestSubmit(); }
        else { finder.submit(); }
      });
    });
    finder.addEventListener('submit', function (event) {
      var pairs = [
        ['created_from', 'created_to', 'The added-date range starts after it ends.'],
        ['issued_from', 'issued_to', 'The issue-date range starts after it ends.'],
        ['due_from', 'due_to', 'The due-date range starts after it ends.']
      ];
      var message = '';
      pairs.forEach(function (pair) {
        var start = finder.querySelector('[name="' + pair[0] + '"]');
        var end = finder.querySelector('[name="' + pair[1] + '"]');
        if (start && end && start.value && end.value && start.value > end.value) {
          message = pair[2];
        }
      });
      var low = finder.querySelector('[name="min_total"]');
      var high = finder.querySelector('[name="max_total"]');
      if (low && high && low.value !== '' && high.value !== '' && Number(low.value) > Number(high.value)) {
        message = 'The total range starts after it ends.';
      }
      if (message) {
        event.preventDefault();
        if (panel) { panel.hidden = false; }
        if (opener) { opener.setAttribute('aria-expanded', 'true'); }
        if (note) {
          note.hidden = false;
          note.textContent = message;
        }
      } else if (note) {
        note.hidden = true;
      }
    });
  });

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

  function syncQuantityStep(row) {
    var unit = row.querySelector('select[name$="-unit"]');
    var quantity = row.querySelector('input[name$="-quantity"]');
    if (!unit || !quantity) { return; }
    var abbreviation = row.querySelector('.unit-selected-abbreviation');
    if (abbreviation) { abbreviation.textContent = unit.value || 'No unit'; }
    var allowsDecimals = unit.value && unit.value !== 'PCS';
    quantity.step = allowsDecimals ? '0.01' : '1';
    quantity.inputMode = allowsDecimals ? 'decimal' : 'numeric';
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
    syncQuantityStep(body.lastElementChild);
    recalc();
  });

  body.querySelectorAll('tr.item-row').forEach(syncQuantityStep);
  form.addEventListener('change', function (event) {
    if (event.target.matches('select[name$="-unit"]')) {
      syncQuantityStep(event.target.closest('tr.item-row'));
    }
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
