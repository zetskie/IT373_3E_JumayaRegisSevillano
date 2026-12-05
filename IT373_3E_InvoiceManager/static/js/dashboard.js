(function () {
  'use strict';
  var invoiceItems = document.querySelectorAll('[data-dashboard-invoice]');
  var snapshot = document.querySelector('[data-invoice-snapshot]');
  if (invoiceItems.length && snapshot) {
    var number = snapshot.querySelector('[data-snapshot-number]');
    var status = snapshot.querySelector('[data-snapshot-status]');
    var initials = snapshot.querySelector('[data-snapshot-initials]');
    var customer = snapshot.querySelector('[data-snapshot-customer]');
    var total = snapshot.querySelector('[data-snapshot-total]');
    var tax = snapshot.querySelector('[data-snapshot-tax]');
    var issueDate = snapshot.querySelector('[data-snapshot-issue-date]');
    var dueDate = snapshot.querySelector('[data-snapshot-due-date]');
    var balance = snapshot.querySelector('[data-snapshot-balance]');
    var openInvoice = snapshot.querySelector('[data-snapshot-open]');

    Array.prototype.forEach.call(invoiceItems, function (item) {
      item.addEventListener('click', function (event) {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
          return;
        }
        event.preventDefault();
        Array.prototype.forEach.call(invoiceItems, function (otherItem) {
          otherItem.setAttribute('aria-current', 'false');
        });
        item.setAttribute('aria-current', 'true');
        number.textContent = item.dataset.number;
        status.className = 'badge ' + item.dataset.badgeClass;
        status.textContent = item.dataset.statusLabel;
        initials.textContent = item.dataset.customerInitials;
        customer.textContent = item.dataset.customerName;
        total.textContent = item.dataset.total;
        tax.textContent = item.dataset.tax;
        issueDate.textContent = item.dataset.issueDate;
        dueDate.textContent = item.dataset.dueDate;
        balance.textContent = item.dataset.total;
        openInvoice.href = item.href;
      });
    });
  }

  var dataTag = document.getElementById('chart-data');
  var canvas = document.getElementById('statusChart');
  if (!dataTag || !canvas || typeof Chart === 'undefined') { return; }
  var data = JSON.parse(dataTag.textContent);
  var dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
  new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels: data.labels,
      datasets: [{
        data: data.counts,
        backgroundColor: ['#8b8b8b', '#e8b56a', '#7dcea0', '#e07a6a'],
        borderWidth: 0
      }]
    },
    options: {
      cutout: '68%',
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            color: dark ? '#f3eee8' : '#1c1c1c',
            boxWidth: 12,
            usePointStyle: true,
            padding: 16
          }
        }
      }
    }
  });
})();
