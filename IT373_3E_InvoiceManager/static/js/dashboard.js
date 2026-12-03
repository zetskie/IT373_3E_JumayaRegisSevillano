(function () {
  'use strict';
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
