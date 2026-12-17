/**
 * LabourMitra - All India Dynamic Location System
 * Shared location module for city search, GPS detection, and area lookup.
 * Google API keys are NEVER exposed here — all Google API calls go through
 * the Flask backend proxy endpoints.
 */

const LM_Location = (function () {
  'use strict';

  /* ───────── Cache ───────── */
  let _citiesCache = null;

  /* ───────── Helpers ───────── */
  function debounce(fn, ms) {
    let t;
    return function (...a) {
      clearTimeout(t);
      t = setTimeout(() => fn.apply(this, a), ms);
    };
  }

  /* ───────── Load city list (fallback JSON) ───────── */
  async function loadCities() {
    if (_citiesCache) return _citiesCache;
    try {
      const r = await fetch('/static/data/india_cities.json');
      _citiesCache = await r.json();
    } catch {
      _citiesCache = [];
    }
    return _citiesCache;
  }

  /* ───────── Search cities (local JSON match) ───────── */
  async function searchCities(query) {
    const cities = await loadCities();
    if (!query || query.length < 2) return [];
    const q = query.toLowerCase().trim();
    return cities
      .filter(c => c.city.toLowerCase().includes(q) || c.state.toLowerCase().includes(q))
      .slice(0, 20);
  }

  /* ───────── Reverse geocode via backend proxy ───────── */
  async function reverseGeocode(lat, lng) {
    try {
      const r = await fetch(`/api/location/reverse_geocode?lat=${lat}&lng=${lng}`);
      if (r.ok) return await r.json();
    } catch (e) {
      console.warn('Reverse geocode failed:', e);
    }
    // Fallback: find nearest city from local JSON
    return nearestCity(lat, lng);
  }

  /* ───────── Nearest city from local JSON ───────── */
  async function nearestCity(lat, lng) {
    const cities = await loadCities();
    let best = null, bestD = Infinity;
    for (const c of cities) {
      const d = Math.pow(c.lat - lat, 2) + Math.pow(c.lng - lng, 2);
      if (d < bestD) { bestD = d; best = c; }
    }
    if (best) {
      return {
        city: best.city,
        state: best.state,
        area: '',
        lat: lat,
        lng: lng,
        source: 'local_fallback'
      };
    }
    return null;
  }

  /* ───────── Fetch areas for a city via backend ───────── */
  async function fetchAreas(city) {
    try {
      const r = await fetch(`/api/location/areas?city=${encodeURIComponent(city)}`);
      if (r.ok) {
        const data = await r.json();
        return data.areas || [];
      }
    } catch (e) {
      console.warn('Area fetch failed:', e);
    }
    return [];
  }

  /* ───────── GPS detection ───────── */
  function detectGPS() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject({ code: 0, message: 'Geolocation not supported by this browser.' });
        return;
      }
      navigator.geolocation.getCurrentPosition(
        pos => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
        err => {
          if (err.code === 1) reject({ code: 1, message: 'Location permission denied. Please allow GPS or search your city manually.' });
          else if (err.code === 2) reject({ code: 2, message: 'Location unavailable. Please search your city manually.' });
          else reject({ code: 3, message: 'Location request timed out. Please try again or search your city manually.' });
        },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
      );
    });
  }

  /* ───────── Build city search UI component ───────── */
  /**
   * Attaches a searchable city dropdown to an input element.
   * @param {Object} opts
   *   inputEl    - the text input element
   *   listEl     - the dropdown UL/div to show results
   *   onSelect   - callback(city) when user picks a city
   *   cityField  - hidden input for city name (optional)
   *   stateField - hidden input for state name (optional)
   *   latField   - hidden input for lat (optional)
   *   lngField   - hidden input for lng (optional)
   */
  function attachCitySearch(opts) {
    const { inputEl, listEl, onSelect } = opts;
    if (!inputEl || !listEl) return;

    const doSearch = debounce(async function () {
      const q = inputEl.value.trim();
      listEl.replaceChildren();
      if (q.length < 2) { listEl.style.display = 'none'; return; }

      const results = await searchCities(q);
      if (results.length === 0) {
        const emptyItem = document.createElement('div');
        emptyItem.className = 'dropdown-item text-muted small py-2';
        emptyItem.textContent = 'No cities found';
        listEl.appendChild(emptyItem);
        listEl.style.display = 'block';
        return;
      }

      results.forEach(c => {
        const item = document.createElement('a');
        item.className = 'dropdown-item py-2';
        item.href = '#';
        const icon = document.createElement('i');
        icon.className = 'bi bi-geo-alt text-primary me-1';
        const city = document.createElement('strong');
        city.textContent = c.city;
        const state = document.createElement('span');
        state.className = 'text-muted small';
        state.textContent = c.state;
        item.append(icon, city, document.createTextNode(' '), state);
        item.addEventListener('click', e => {
          e.preventDefault();
          inputEl.value = c.city;
          listEl.style.display = 'none';

          if (opts.cityField) opts.cityField.value = c.city;
          if (opts.stateField) opts.stateField.value = c.state;
          if (opts.latField) opts.latField.value = c.lat;
          if (opts.lngField) opts.lngField.value = c.lng;

          if (onSelect) onSelect(c);
        });
        listEl.appendChild(item);
      });
      listEl.style.display = 'block';
    }, 250);

    inputEl.addEventListener('input', doSearch);
    inputEl.addEventListener('focus', doSearch);

    // Hide dropdown on outside click
    document.addEventListener('click', e => {
      if (!inputEl.contains(e.target) && !listEl.contains(e.target)) {
        listEl.style.display = 'none';
      }
    });
  }

  /* ───────── Build area dropdown ───────── */
  async function populateAreaDropdown(selectEl, city, currentArea) {
    if (!selectEl) return;
    const loadingOption = new Option('Loading areas...', '');
    loadingOption.disabled = true;
    loadingOption.selected = true;
    selectEl.replaceChildren(loadingOption);
    selectEl.disabled = true;

    const areas = await fetchAreas(city);

    selectEl.replaceChildren(new Option('Select Area / Locality', ''));
    if (areas.length > 0) {
      areas.forEach(a => {
        const opt = document.createElement('option');
        opt.value = a;
        opt.textContent = a;
        if (currentArea && a === currentArea) opt.selected = true;
        selectEl.appendChild(opt);
      });
    }
    // Always add "Other" option so user can type
    const otherOpt = document.createElement('option');
    otherOpt.value = '__other__';
    otherOpt.textContent = '— Type my own area —';
    selectEl.appendChild(otherOpt);

    selectEl.disabled = false;
  }

  /* ───────── Public API ───────── */
  return {
    searchCities,
    reverseGeocode,
    nearestCity,
    fetchAreas,
    detectGPS,
    attachCitySearch,
    populateAreaDropdown,
    loadCities
  };
})();
