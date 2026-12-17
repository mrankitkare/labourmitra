(() => {
  const badge = document.getElementById('activeSosBadge');
  const notice = document.getElementById('adminSosNotice');
  const noticeText = document.getElementById('adminSosNoticeText');
  const csrfToken = document.querySelector('meta[name="admin-csrf-token"]')?.content || '';
  const panel = document.getElementById('adminEmergencyPanel');
  const rowHost = document.getElementById('emergencyAlertRows');
  const panelMessage = document.getElementById('emergencyPanelMessage');
  const activeCount = document.getElementById('emergencyActiveCount');
  if (!badge) return;

  let latestAlertId = null;
  let summaryInitialized = false;

  async function pollSummary() {
    try {
      const response = await fetch('/api/admin/emergency-alerts/summary', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'Accept': 'application/json' }
      });
      if (!response.ok) return;
      const summary = await response.json();
      const count = Number(summary.active_count || 0);
      badge.textContent = String(count);
      badge.classList.toggle('d-none', count === 0);

      const newest = summary.latest_alert_id === null ? null : Number(summary.latest_alert_id);
      if (summaryInitialized && newest && latestAlertId !== null && newest > latestAlertId) {
        noticeText.textContent = 'A new SOS alert has been received.';
        notice.classList.remove('d-none');
      }
      latestAlertId = newest;
      summaryInitialized = true;
    } catch (_) {
      // Keep the admin page usable during a brief polling/network failure.
    }
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }

  function renderHistory(history) {
    const details = element('details', null, 'small');
    details.appendChild(element('summary', `${history.length} event${history.length === 1 ? '' : 's'}`));
    const list = element('ul', null, 'mb-0 ps-3 pt-2');
    history.forEach(event => {
      const transition = event.from_status
        ? `${event.from_status} → ${event.to_status}`
        : `Alert created as ${event.to_status}`;
      const actor = event.changed_by_role ? ` · ${event.changed_by_role}` : '';
      list.appendChild(element('li', `${transition}${actor} · ${event.changed_at || ''}`));
    });
    details.appendChild(list);
    return details;
  }

  function renderAlert(alert) {
    const row = document.createElement('tr');
    row.appendChild(element('th', `#${alert.id}`, 'text-nowrap'));

    const userCell = document.createElement('td');
    userCell.appendChild(element('div', alert.user_name || `User #${alert.user_id}`, 'fw-semibold'));
    if (alert.user_mobile) {
      const phone = element('a', alert.user_mobile, 'small d-block');
      phone.href = `tel:${String(alert.user_mobile).replace(/[^+\d]/g, '')}`;
      userCell.appendChild(phone);
    } else {
      userCell.appendChild(element('span', 'No phone number on file', 'small text-muted'));
    }
    row.appendChild(userCell);

    const bookingCell = document.createElement('td');
    bookingCell.appendChild(element('div', alert.user_role));
    bookingCell.appendChild(element('div', alert.booking_id ? `Booking #${alert.booking_id}` : 'No booking linked', 'small text-muted'));
    if (alert.service_type || alert.category) {
      bookingCell.appendChild(element('div', alert.service_type || alert.category, 'small'));
    }
    row.appendChild(bookingCell);

    row.appendChild(element('td', alert.created_at || 'Unknown time', 'text-nowrap small'));

    const locationCell = document.createElement('td');
    if (alert.latitude !== null && alert.longitude !== null) {
      locationCell.appendChild(element('div', `${alert.latitude}, ${alert.longitude}`, 'font-monospace small'));
      if (alert.location_accuracy_m !== null) {
        locationCell.appendChild(element('div', `Accuracy ±${alert.location_accuracy_m} m`, 'small text-muted'));
      }
      if (alert.location_captured_at) {
        locationCell.appendChild(element('div', `Captured ${alert.location_captured_at}`, 'small text-muted'));
      }
    } else {
      locationCell.appendChild(element('span', 'Not shared', 'small text-muted'));
    }
    row.appendChild(locationCell);
    row.appendChild(renderHistory(alert.history || []));

    const statusCell = document.createElement('td');
    const statusBadge = element('span', alert.status, `badge ${alert.status === 'Resolved' ? 'text-bg-success' : alert.status === 'Acknowledged' ? 'text-bg-warning' : 'text-bg-danger'}`);
    statusCell.appendChild(statusBadge);
    const actionWrap = element('div', null, 'd-flex flex-column gap-1 mt-2');
    if (alert.status === 'Active') {
      actionWrap.appendChild(statusButton(alert.id, 'Acknowledged', 'btn btn-sm btn-outline-primary'));
    }
    if (alert.status === 'Active' || alert.status === 'Acknowledged') {
      actionWrap.appendChild(statusButton(alert.id, 'Resolved', 'btn btn-sm btn-outline-success'));
    } else {
      actionWrap.appendChild(element('span', 'No further updates', 'small text-muted'));
    }
    statusCell.appendChild(actionWrap);
    row.appendChild(statusCell);
    return row;
  }

  function statusButton(alertId, status, className) {
    const button = element('button', status === 'Acknowledged' ? 'Acknowledge' : 'Resolve', className);
    button.type = 'button';
    button.dataset.alertId = String(alertId);
    button.dataset.status = status;
    return button;
  }

  async function refreshPanel() {
    if (!panel || !rowHost) return;
    try {
      const response = await fetch(panel.dataset.listUrl, {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'Accept': 'application/json' }
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not load emergency alerts.');
      const fragment = document.createDocumentFragment();
      data.alerts.forEach(alert => fragment.appendChild(renderAlert(alert)));
      if (!data.alerts.length) {
        const emptyRow = document.createElement('tr');
        emptyRow.appendChild(element('td', 'No emergency alerts have been recorded.', 'text-center text-muted py-4'));
        emptyRow.firstElementChild.colSpan = 7;
        fragment.appendChild(emptyRow);
      }
      rowHost.replaceChildren(fragment);
      const openAlerts = data.alerts.filter(alert => alert.status === 'Active' || alert.status === 'Acknowledged').length;
      activeCount.textContent = `${openAlerts} active alert${openAlerts === 1 ? '' : 's'}`;
      panelMessage.classList.add('d-none');
    } catch (error) {
      panelMessage.textContent = error.message || 'Could not refresh emergency alerts.';
      panelMessage.className = 'alert alert-warning';
    }
  }

  if (panel) {
    rowHost.addEventListener('click', async event => {
      const button = event.target.closest('button[data-alert-id][data-status]');
      if (!button) return;
      button.disabled = true;
      try {
        const statusUrl = panel.dataset.statusUrlPrefix.replace(/0\/status$/, `${button.dataset.alertId}/status`);
        const response = await fetch(statusUrl, {
          method: 'POST',
          credentials: 'same-origin',
          cache: 'no-store',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': panel.dataset.csrfToken
          },
          body: JSON.stringify({ status: button.dataset.status })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Status update failed.');
        await refreshPanel();
        await pollSummary();
      } catch (error) {
        panelMessage.textContent = error.message || 'Status update failed.';
        panelMessage.className = 'alert alert-danger';
        button.disabled = false;
      }
    });
    refreshPanel();
    window.setInterval(refreshPanel, 5000);
  }

  pollSummary();
  window.setInterval(pollSummary, 5000);
})();
