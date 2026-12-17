(() => {
  const catalog = document.getElementById('lmTranslations');
  if (!catalog) return;
  let translations = {};
  try {
    translations = JSON.parse(catalog.textContent || '{}');
  } catch (_) {
    return;
  }
  let bookingStatuses = {};
  try {
    bookingStatuses = JSON.parse(document.getElementById('lmBookingStatuses')?.textContent || '{}');
  } catch (_) {
    bookingStatuses = {};
  }

  function translatePage(root = document) {
    root.querySelectorAll('[data-i18n]').forEach(node => {
      const value = translations[node.dataset.i18n];
      if (!value) return;
      const textNode = Array.from(node.childNodes).find(child =>
        child.nodeType === Node.TEXT_NODE && child.textContent.trim()
      );
      if (textNode) textNode.textContent = ` ${value} `;
      else node.textContent = value;
    });
    root.querySelectorAll('[data-i18n-placeholder]').forEach(node => {
      const value = translations[node.dataset.i18nPlaceholder];
      if (value) node.setAttribute('placeholder', value);
    });
    root.querySelectorAll('[data-i18n-title]').forEach(node => {
      const value = translations[node.dataset.i18nTitle];
      if (value) node.setAttribute('title', value);
    });
  }

  const html = document.documentElement;
  html.lang = document.getElementById('lmLanguageSelect')?.value || html.lang || 'en';
  translatePage();
  window.LMTranslate = key => translations[key] || key;
  window.LMTranslateStatus = status => bookingStatuses[status] || status;
  window.LMTranslatePage = translatePage;
})();
