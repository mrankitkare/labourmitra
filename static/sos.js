(() => {
  const widget = document.getElementById('sosWidget');
  if (!widget) return;

  const sendButton = document.getElementById('sosSendButton');
  const result = document.getElementById('sosResult');
  const locationChoice = document.getElementById('sosShareLocation');
  const bookingChoice = document.getElementById('sosBookingId');
  let requestToken = null;
  let completed = false;

  function newRequestToken() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
      const bytes = new Uint8Array(16);
      window.crypto.getRandomValues(bytes);
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
        .replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5');
    }
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, char => {
      const random = Math.floor(Math.random() * 16);
      return (char === 'x' ? random : ((random & 3) | 8)).toString(16);
    });
  }

  function tr(key, fallback) {
    return typeof window.LMTranslate === 'function' ? window.LMTranslate(key) : fallback;
  }

  function showResult(message, success) {
    result.textContent = message;
    result.className = `alert mt-3 mb-0 ${success ? 'alert-success' : 'alert-warning'}`;
  }

  async function submitAlert(location) {
    const body = {
      request_token: requestToken || (requestToken = newRequestToken()),
      booking_id: bookingChoice.value || null
    };
    if (location) {
      body.latitude = location.latitude;
      body.longitude = location.longitude;
      body.accuracy = location.accuracy;
    }

    try {
      const response = await fetch(widget.dataset.createUrl, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': widget.dataset.csrfToken
        },
        body: JSON.stringify(body),
        cache: 'no-store'
      });
      const data = await response.json();
      if (!response.ok) {
        if (response.status === 409 && data.alert_id) {
          showResult(`${tr('sos_existing', 'There is already an active SOS alert.')} (#${data.alert_id}) Call 112 directly if you need immediate emergency assistance.`, false);
          completed = true;
          return;
        }
        throw new Error(data.error || 'The SOS alert could not be sent. Call 112 if immediate help is needed.');
      }
      showResult(`${tr('sos_sent', 'SOS alert sent to LabourMitra admins.')} (#${data.alert_id}) ${tr('sos_sent_disclaimer', 'This does not dispatch emergency services; call 112 for immediate assistance.')}`, true);
      completed = true;
    } catch (error) {
      showResult(error.message || 'The SOS alert could not be sent. Call 112 if immediate help is needed.', false);
    } finally {
      sendButton.disabled = completed;
      sendButton.textContent = completed ? tr('sos_submitted', 'SOS submitted') : tr('sos_retry', 'Retry sending SOS');
    }
  }

  sendButton.addEventListener('click', () => {
    if (sendButton.disabled) return;
    sendButton.disabled = true;
    sendButton.textContent = tr('sos_sending', 'Sending SOS…');
    result.textContent = '';
    result.className = 'alert d-none mt-3 mb-0';

    if (!locationChoice.checked) {
      submitAlert(null);
      return;
    }

    if (!navigator.geolocation) {
      showResult(tr('location_unavailable', 'GPS is unavailable. Sending the alert without location.'), false);
      submitAlert(null);
      return;
    }

    let settled = false;
    const submitWithoutLocation = () => {
      if (settled) return;
      settled = true;
      showResult(tr('location_not_shared', 'Location was not shared. Sending the alert without coordinates.'), false);
      submitAlert(null);
    };
    const locationTimeout = window.setTimeout(submitWithoutLocation, 6500);
    navigator.geolocation.getCurrentPosition(
      position => {
        if (settled) return;
        settled = true;
        window.clearTimeout(locationTimeout);
        submitAlert({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: Number.isFinite(position.coords.accuracy) ? position.coords.accuracy : null
        });
      },
      () => {
        if (settled) return;
        settled = true;
        window.clearTimeout(locationTimeout);
        showResult(tr('location_denied', 'Location permission was denied or GPS was unavailable. Sending the alert without coordinates.'), false);
        submitAlert(null);
      },
      { enableHighAccuracy: true, timeout: 5000, maximumAge: 0 }
    );
  });

  document.getElementById('sosConfirmModal').addEventListener('hidden.bs.modal', () => {
    if (completed) {
      requestToken = null;
      completed = false;
      sendButton.disabled = false;
      sendButton.textContent = tr('sos_confirm', 'Confirm and send SOS to LabourMitra');
      result.textContent = '';
      result.className = 'alert d-none mt-3 mb-0';
      locationChoice.checked = false;
      bookingChoice.value = '';
    }
  });
})();
