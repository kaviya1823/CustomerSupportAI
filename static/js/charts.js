// MobileSupport AI Operational Analytics Charting Module

// Object container to track and recycle active Chart.js instances
const ChartInstances = {
  category: null,
  priority: null,
  sentiment: null,
  status: null,
  volume: null,

  /**
   * Recycles or destroys an existing chart instance.
   * @param {string} key - ChartInstances key name.
   */
  destroyIfExists(key) {
    if (this[key]) {
      this[key].destroy();
      this[key] = null;
    }
  }
};

/**
 * Initializes and draws the 5 operational reporting charts from data.
 * @param {object} analyticsData - JSON response from GET /api/analytics.
 */
function renderAnalyticsCharts(analyticsData) {
  if (!analyticsData) return;

  // 1. Issue Category Distribution (Doughnut Chart)
  const categoryKeys = Object.keys(analyticsData.category_distribution || {});
  const categoryVals = Object.values(analyticsData.category_distribution || {});
  
  ChartInstances.destroyIfExists('category');
  const ctxCategory = document.getElementById('categoryChart');
  if (ctxCategory && categoryKeys.length > 0) {
    ChartInstances.category = new Chart(ctxCategory, {
      type: 'doughnut',
      data: {
        labels: categoryKeys.map(k => k.charAt(0).toUpperCase() + k.slice(1)),
        datasets: [{
          data: categoryVals,
          backgroundColor: [
            'rgba(2, 132, 199, 0.75)',  /* Battery - Primary Support Blue */
            'rgba(59, 130, 246, 0.75)',  /* Charging - Core Blue */
            'rgba(16, 185, 129, 0.75)',  /* Camera - Success Green */
            'rgba(139, 92, 246, 0.75)',  /* Screen - Purple */
            'rgba(245, 158, 11, 0.75)',  /* Wi-Fi - Orange */
            'rgba(236, 72, 153, 0.75)',  /* Bluetooth - Pink */
            'rgba(100, 116, 139, 0.75)', /* Software - Slate */
            'rgba(239, 68, 68, 0.75)'    /* Network - Red */
          ],
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { boxWidth: 12, padding: 10 } }
        }
      }
    });
  }

  // 2. Ticket Priority Distribution (Bar Chart)
  const priorityKeys = ['Low', 'Medium', 'High'];
  const priorityVals = [
    analyticsData.priority_distribution?.Low || 0,
    analyticsData.priority_distribution?.Medium || 0,
    analyticsData.priority_distribution?.High || 0
  ];

  ChartInstances.destroyIfExists('priority');
  const ctxPriority = document.getElementById('priorityChart');
  if (ctxPriority) {
    ChartInstances.priority = new Chart(ctxPriority, {
      type: 'bar',
      data: {
        labels: priorityKeys,
        datasets: [{
          label: 'Priority Tickets Count',
          data: priorityVals,
          backgroundColor: [
            'rgba(16, 185, 129, 0.75)', // Low - Green
            'rgba(245, 158, 11, 0.75)',  // Medium - Orange
            'rgba(239, 68, 68, 0.75)'    // High - Red
          ],
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }

  // 3. Sentiment Distribution (Pie Chart)
  const sentimentKeys = ['Positive', 'Neutral', 'Frustrated', 'Angry'];
  const sentimentVals = [
    analyticsData.sentiment_distribution?.Positive || 0,
    analyticsData.sentiment_distribution?.Neutral || 0,
    analyticsData.sentiment_distribution?.Frustrated || 0,
    analyticsData.sentiment_distribution?.Angry || 0
  ];

  ChartInstances.destroyIfExists('sentiment');
  const ctxSentiment = document.getElementById('sentimentChart');
  if (ctxSentiment) {
    ChartInstances.sentiment = new Chart(ctxSentiment, {
      type: 'pie',
      data: {
        labels: sentimentKeys,
        datasets: [{
          data: sentimentVals,
          backgroundColor: [
            'rgba(16, 185, 129, 0.75)', // Positive - Green
            'rgba(148, 163, 184, 0.75)', // Neutral - Silver
            'rgba(245, 158, 11, 0.75)',  // Frustrated - Orange
            'rgba(239, 68, 68, 0.75)'    // Angry - Red
          ],
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { boxWidth: 12, padding: 10 } }
        }
      }
    });
  }

  // 4. Ticket Status Distribution (Doughnut Chart)
  const statusKeys = ['Pending', 'In Progress', 'Resolved', 'Closed'];
  const statusVals = [
    analyticsData.pending_tickets || 0,
    analyticsData.inprogress_tickets || 0,
    analyticsData.resolved_tickets || 0,
    analyticsData.closed_tickets || 0
  ];

  ChartInstances.destroyIfExists('status');
  const ctxStatus = document.getElementById('statusChart');
  if (ctxStatus) {
    ChartInstances.status = new Chart(ctxStatus, {
      type: 'doughnut',
      data: {
        labels: statusKeys,
        datasets: [{
          data: statusVals,
          backgroundColor: [
            'rgba(245, 158, 11, 0.75)',  // Pending - Orange
            'rgba(59, 130, 246, 0.75)',  // In Progress - Core Blue
            'rgba(16, 185, 129, 0.75)',  // Resolved - Green
            'rgba(100, 116, 139, 0.75)'  // Closed - Slate
          ],
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { boxWidth: 12, padding: 10 } }
        }
      }
    });
  }

  // 5. Daily Ticket Volume Spikes (Line Area Chart)
  const dailyVolume = analyticsData.daily_ticket_volume || {};
  
  // Sort date keys chronologically
  const volumeKeys = Object.keys(dailyVolume).sort();
  const volumeVals = volumeKeys.map(k => dailyVolume[k]);

  ChartInstances.destroyIfExists('volume');
  const ctxVolume = document.getElementById('volumeChart');
  if (ctxVolume && volumeKeys.length > 0) {
    ChartInstances.volume = new Chart(ctxVolume, {
      type: 'line',
      data: {
        labels: volumeKeys,
        datasets: [{
          label: 'Tickets Raised',
          data: volumeVals,
          borderColor: 'var(--primary-color)',
          backgroundColor: 'rgba(2, 132, 199, 0.08)',
          fill: true,
          tension: 0.35,
          borderWidth: 3,
          pointBackgroundColor: 'var(--primary-dark)',
          pointHoverRadius: 6
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
          x: { grid: { display: false } }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }
}
