/* US Snowfall Interactive MapLibre GL JS Frontend */
(function () {
  "use strict";

  const BASEMAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";

  const CONUS_BOUNDS = [
    [-126.0, 24.0],
    [-66.0, 50.0],
  ];

  const state = {
    metadata: null,
    resorts: [],
    contoursCache: new Map(),
    forecastCache: new Map(),
    forecastSteps: [],
    forecastIndex: 0, // 0 = observed timeframe, 1..N = NDFD forecast step
    lastObservedTimeframe: "1w",
    playTimer: null,
    refreshPollTimer: null,
    currentTimeframe: "1w",
    opacity: 0.65,
    showResorts: true,
    openOnly: true,
    showLines: true,
    showTopTables: true,
    pinnedResortId: null,
    map: null,
    hoverPopup: null,
    pinnedPopup: null,
  };

  // DOM Elements
  const elTimeframe = document.getElementById("timeframe-select");
  const elDates = document.getElementById("timeframe-dates");
  const elSearch = document.getElementById("resort-search");
  const elSearchResults = document.getElementById("search-results");
  const elOpacity = document.getElementById("opacity-slider");
  const elOpacityVal = document.getElementById("opacity-value");
  const elToggleResorts = document.getElementById("toggle-resorts");
  const elToggleOpenOnly = document.getElementById("toggle-open-only");
  const elToggleLines = document.getElementById("toggle-lines");
  const elToggleTopTables = document.getElementById("toggle-top-tables");
  const elRefreshBtn = document.getElementById("refresh-data-btn");
  const elRefreshLabel = elRefreshBtn?.querySelector(".refresh-label");
  const elResortSummary = document.getElementById("resort-summary");
  const elUpdatedAt = document.getElementById("updated-at");
  const elLegendHeading = document.getElementById("legend-heading");
  const elLegendMax = document.getElementById("legend-max");
  const elLegendItems = document.getElementById("legend-items");
  const elTopCards = Array.from(document.querySelectorAll(".top-card"));
  const elForecastBar = document.getElementById("forecast-bar");
  const elForecastPlayBtn = document.getElementById("forecast-play-btn");
  const elForecastSlider = document.getElementById("forecast-slider");
  const elForecastReadout = document.getElementById("forecast-readout");
  const elBandReadout = document.getElementById("band-readout");
  const elLoading = document.getElementById("loading-toast");
  const elError = document.getElementById("error-banner");
  const elControlsPanel = document.getElementById("controls-panel");
  const elCollapseBtn = document.getElementById("collapse-btn");

  function setLoading(msg) {
    if (!msg) {
      elLoading.classList.add("hidden");
    } else {
      elLoading.textContent = msg;
      elLoading.classList.remove("hidden");
    }
  }

  function showError(msg) {
    elError.textContent = msg;
    elError.classList.remove("hidden");
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtIn(val) {
    if (val === null || val === undefined || Number.isNaN(val)) return "—";
    const n = Number(val);
    return Number.isInteger(n) ? `${n}"` : `${n.toFixed(1)}"`;
  }

  function fmtShortDate(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  }

  function fmtDow(dateStr) {
    const parts = String(dateStr).split("-");
    if (parts.length !== 3) return dateStr;
    const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    return d.toLocaleDateString("en-US", { weekday: "short" });
  }

  function weatherEmoji(code) {
    const c = Number(code);
    if ([71, 73, 75, 77, 85, 86].includes(c)) return "❄️";
    if ([51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82].includes(c)) return "🌧️";
    if ([95, 96, 99].includes(c)) return "⛈️";
    if ([45, 48].includes(c)) return "🌫️";
    if ([2, 3].includes(c)) return "☁️";
    if (c === 1) return "🌤️";
    return "☀️";
  }

  function getTimeframeMeta(key) {
    return state.metadata?.timeframes?.find((t) => t.key === key) || null;
  }

  function buildResortFeatureCollection() {
    const filtered = state.resorts.filter((r) => (state.openOnly ? r.is_open : true));
    return {
      type: "FeatureCollection",
      features: filtered.map((r) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [r.lon, r.lat] },
        properties: {
          id: r.id,
          name: r.name,
          state: r.state,
          is_open: r.is_open ? 1 : 0,
          has_live: r.has_live_feed ? 1 : 0,
          status_kind: !r.is_open ? "closed" : r.has_live_feed ? "live" : "seasonal",
          fc5d: r.forecast_5d_snow_in ?? 0,
          label_text: r.name,
        },
      })),
    };
  }

  function renderLegend(tfKey) {
    const meta = getTimeframeMeta(tfKey);
    if (!meta) return;

    elLegendHeading.textContent = `${meta.label} Snowfall`;
    elLegendMax.textContent = meta.stats ? `Max ${fmtIn(meta.stats.max)}` : "";

    const startStr = fmtShortDate(meta.dates?.start);
    const endStr = fmtShortDate(meta.dates?.end);
    elDates.textContent =
      startStr && endStr ? `NOAA: ${startStr} – ${endStr}` : "NOAA NOHRSC Analysis";

    elLegendItems.innerHTML = meta.legend
      .map(
        (item) => `
      <div class="legend-entry">
        <span class="legend-chip" style="background:${item.color};border-color:${item.line_color};"></span>
        <span>${escapeHtml(item.label)}</span>
      </div>`
      )
      .join("");
  }

  function fmtForecastTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString("en-US", {
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "numeric",
    });
  }

  function renderForecastLegend(step) {
    const fcMeta = state.metadata?.forecast;
    if (!fcMeta || !step) return;
    elLegendHeading.textContent = `Forecast (${step.label})`;
    elLegendMax.textContent = "NWS NDFD";
    elDates.textContent = `NWS Forecast to ${fmtForecastTime(step.to)}`;
    elLegendItems.innerHTML = (fcMeta.legend || [])
      .map(
        (item) => `
      <div class="legend-entry">
        <span class="legend-chip" style="background:${item.color};border-color:${item.line_color};"></span>
        <span>${escapeHtml(item.label)}</span>
      </div>`
      )
      .join("");
  }

  function renderResortCard(resort, isPinned) {
    const isFc = state.forecastIndex > 0;
    const obsKey = isFc ? state.lastObservedTimeframe : state.currentTimeframe;
    const tfMeta = getTimeframeMeta(obsKey);
    const tfShort = tfMeta ? tfMeta.short_label : obsKey.toUpperCase();
    const noaaTfVal = resort.noaa_snow ? resort.noaa_snow[obsKey] : null;

    let badgeClass = "badge-seasonal";
    if (!resort.is_open) badgeClass = "badge-closed";
    else if (resort.has_live_feed && resort.status_label?.includes("Scheduled")) badgeClass = "badge-sched";
    else if (resort.has_live_feed) badgeClass = "badge-open";

    const rep = resort.reported_snow || {};
    const hasReported = [rep["24h"], rep["7d"], rep.base, rep.season].some(
      (v) => v !== null && v !== undefined
    );

    const snowCells = hasReported
      ? [
          { lbl: "24h", val: rep["24h"] },
          { lbl: "7-Day", val: rep["7d"] },
          { lbl: "Base", val: rep.base },
          { lbl: "Season", val: rep.season ?? resort.noaa_snow?.season },
        ]
      : [
          { lbl: "NOAA 1D", val: resort.noaa_snow?.["1d"] },
          { lbl: "NOAA 1W", val: resort.noaa_snow?.["1w"] },
          { lbl: "NOAA 1M", val: resort.noaa_snow?.["1m"] },
          { lbl: "Season", val: resort.noaa_snow?.season },
        ];

    const liftsOpen = resort.lifts_open;
    const liftsSched = resort.lifts_scheduled;
    const liftsTotal = resort.lifts_total;
    const liftsEff = (liftsOpen || 0) + (liftsOpen === 0 ? liftsSched || 0 : 0);
    const liftsPct = liftsTotal ? Math.min(100, Math.round((liftsEff / liftsTotal) * 100)) : 0;
    const liftsText =
      liftsTotal !== null && liftsTotal !== undefined
        ? `${liftsOpen ?? 0}/${liftsTotal}`
        : "See report";
    const liftsNote =
      liftsOpen === 0 && liftsSched > 0
        ? `${liftsSched} scheduled to open`
        : resort.lifts_hold > 0
        ? `${resort.lifts_hold} on hold`
        : liftsTotal
        ? `${liftsOpen ?? 0} currently open`
        : "Live feed unavailable";

    const trailsOpen = resort.trails_open;
    const trailsTotal = resort.trails_total;
    const trailsPct = trailsTotal
      ? Math.min(100, Math.round(((trailsOpen || 0) / trailsTotal) * 100))
      : 0;
    const trailsText =
      trailsTotal !== null && trailsTotal !== undefined
        ? `${trailsOpen ?? 0}/${trailsTotal}`
        : "See report";
    const trailsNote =
      resort.acres_open && resort.acres_total
        ? `${resort.acres_open.toLocaleString()} / ${resort.acres_total.toLocaleString()} ac`
        : trailsTotal
        ? `${trailsPct}% terrain open`
        : "Check resort link";

    const fcDays = (resort.forecast_daily || []).slice(0, 5);
    const fcHtml = fcDays.length
      ? `<div class="fc-strip">
          ${fcDays
            .map(
              (d) => `
            <div class="fc-day">
              <div class="fc-dow">${escapeHtml(fmtDow(d.date))}</div>
              <div class="fc-icon">${weatherEmoji(d.weather_code)}</div>
              <div class="fc-snow">${d.snowfall_in > 0 ? fmtIn(d.snowfall_in) : '0"'}</div>
              <div class="fc-temp">${d.temp_high_f ?? "—"}°/${d.temp_low_f ?? "—"}°</div>
            </div>`
            )
            .join("")}
         </div>`
      : `<div class="meta-line">Forecast unavailable</div>`;

    const snowSourceTag = hasReported ? "Resort reported" : "NOAA gridded est.";

    return `
      <div class="resort-card">
        <div class="rc-header">
          <div class="rc-title-row">
            <div class="rc-name">${escapeHtml(resort.name)}</div>
          </div>
          <div class="rc-sub">
            <span class="badge ${badgeClass}">${escapeHtml(resort.status_label || "Open")}</span>
            <span class="badge badge-pass">${escapeHtml(resort.pass || "Independent")}</span>
            <span>${escapeHtml(resort.state)} · ${Number(resort.elevation_ft || 0).toLocaleString()} ft</span>
          </div>
        </div>
        <div class="rc-body">
          <div>
            <div class="rc-section-title">
              <span>Snowfall</span>
              <span>${escapeHtml(snowSourceTag)}</span>
            </div>
            <div class="snow-grid">
              ${snowCells
                .map(
                  (c) => `
                <div class="snow-cell">
                  <div class="snow-val">${fmtIn(c.val)}</div>
                  <div class="snow-lbl">${escapeHtml(c.lbl)}</div>
                </div>`
                )
                .join("")}
            </div>
            <div class="noaa-strip" style="margin-top:6px;">
              <span>Map Grid (${escapeHtml(tfShort)}):</span>
              <strong>${fmtIn(noaaTfVal)}</strong>
            </div>
          </div>

          <div class="ops-row">
            <div class="ops-box">
              <div class="ops-header"><span>Lifts</span><span>${escapeHtml(liftsText)}</span></div>
              <div class="ops-bar"><div class="ops-bar-fill" style="width:${liftsPct}%;"></div></div>
              <div class="ops-note">${escapeHtml(liftsNote)}</div>
            </div>
            <div class="ops-box">
              <div class="ops-header"><span>Trails</span><span>${escapeHtml(trailsText)}</span></div>
              <div class="ops-bar"><div class="ops-bar-fill" style="width:${trailsPct}%;"></div></div>
              <div class="ops-note">${escapeHtml(trailsNote)}</div>
            </div>
          </div>

          <div>
            <div class="rc-section-title">
              <span>5-Day Forecast (Open-Meteo)</span>
              <span>${resort.forecast_5d_snow_in != null ? fmtIn(resort.forecast_5d_snow_in) + " total" : ""}</span>
            </div>
            ${fcHtml}
          </div>
        </div>
        <div class="rc-footer">
          <span>${isPinned ? "Pinned card" : "Click pin to keep open"}</span>
          <a class="rc-link" href="${escapeHtml(resort.url)}" target="_blank" rel="noopener">Official Snow Report ↗</a>
        </div>
      </div>
    `;
  }

  function findFirstSymbolLayerId(map) {
    const layers = map.getStyle().layers || [];
    for (const layer of layers) {
      if (layer.type === "symbol") return layer.id;
    }
    return undefined;
  }

  async function loadContours(tfKey) {
    if (state.contoursCache.has(tfKey)) {
      return state.contoursCache.get(tfKey);
    }
    const meta = getTimeframeMeta(tfKey);
    const url = meta ? meta.file : `data/contours_${tfKey}.geojson`;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Failed to load ${url} (HTTP ${res.status})`);
    const geo = await res.json();
    state.contoursCache.set(tfKey, geo);
    return geo;
  }

  function installDataLayers(map, contourGeo) {
    const beforeId = findFirstSymbolLayerId(map);

    // 1. Snowfall contour source + fill + lines (below place labels)
    map.addSource("snowfall", {
      type: "geojson",
      data: contourGeo,
    });

    map.addLayer(
      {
        id: "snowfall-fill",
        type: "fill",
        source: "snowfall",
        paint: {
          "fill-color": ["get", "color"],
          "fill-opacity": state.opacity,
          "fill-antialias": true,
        },
      },
      beforeId
    );

    map.addLayer(
      {
        id: "snowfall-lines",
        type: "line",
        source: "snowfall",
        layout: {
          visibility: state.showLines ? "visible" : "none",
        },
        paint: {
          "line-color": ["get", "line_color"],
          "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.55, 7, 1.1, 10, 1.6],
          "line-opacity": Math.min(1, state.opacity + 0.15),
        },
      },
      beforeId
    );

    // 2. Ski resorts source (clustered at low zoom, individual pins as you zoom in)
    map.addSource("resorts", {
      type: "geojson",
      data: buildResortFeatureCollection(),
      maxzoom: 14,
      cluster: true,
      clusterMaxZoom: 6,
      clusterRadius: 30,
    });

    const vis = state.showResorts ? "visible" : "none";

    map.addLayer({
      id: "resort-clusters",
      type: "circle",
      source: "resorts",
      filter: ["has", "point_count"],
      layout: { visibility: vis },
      paint: {
        "circle-color": "#0f172a",
        "circle-opacity": 0.86,
        "circle-radius": ["step", ["get", "point_count"], 13, 8, 17, 18, 21],
        "circle-stroke-width": 2,
        "circle-stroke-color": "#ffffff",
      },
    });

    map.addLayer({
      id: "resort-cluster-count",
      type: "symbol",
      source: "resorts",
      filter: ["has", "point_count"],
      layout: {
        visibility: vis,
        "text-field": ["get", "point_count_abbreviated"],
        "text-font": ["Open Sans Bold"],
        "text-size": 11.5,
      },
      paint: {
        "text-color": "#ffffff",
      },
    });

    map.addLayer({
      id: "resort-points",
      type: "circle",
      source: "resorts",
      filter: ["!", ["has", "point_count"]],
      layout: { visibility: vis },
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 5.5, 7, 7.5, 10, 10],
        "circle-color": [
          "match",
          ["get", "status_kind"],
          "live", "#10b981",
          "seasonal", "#0284c7",
          "#94a3b8",
        ],
        "circle-stroke-width": 2,
        "circle-stroke-color": "#ffffff",
      },
    });

    map.addLayer({
      id: "resort-selected",
      type: "circle",
      source: "resorts",
      filter: ["all", ["!", ["has", "point_count"]], ["==", ["get", "id"], state.pinnedResortId || ""]],
      layout: { visibility: vis },
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 10, 7, 13, 10, 16],
        "circle-color": "rgba(14, 165, 233, 0.22)",
        "circle-stroke-width": 2.5,
        "circle-stroke-color": "#0284c7",
      },
    });

    map.addLayer({
      id: "resort-labels",
      type: "symbol",
      source: "resorts",
      minzoom: 6.2,
      filter: ["!", ["has", "point_count"]],
      layout: {
        visibility: vis,
        "text-field": ["get", "name"],
        "text-font": ["Open Sans Bold"],
        "text-size": ["interpolate", ["linear"], ["zoom"], 6.2, 10.5, 9, 12.5],
        "text-offset": [0, 1.15],
        "text-anchor": "top",
        "text-allow-overlap": false,
        "text-padding": 3,
      },
      paint: {
        "text-color": "#0f172a",
        "text-halo-color": "#ffffff",
        "text-halo-width": 1.6,
      },
    });
  }

  function setSelectedResortHighlight(resortId) {
    if (state.map?.getLayer("resort-selected")) {
      state.map.setFilter("resort-selected", [
        "all",
        ["!", ["has", "point_count"]],
        ["==", ["get", "id"], resortId || ""],
      ]);
    }
  }

  function wireMapInteractions(map) {
    // Cluster click to zoom in (MapLibre v4 Promise API)
    map.on("click", "resort-clusters", async (e) => {
      const features = map.queryRenderedFeatures(e.point, { layers: ["resort-clusters"] });
      if (!features.length) return;
      const clusterId = features[0].properties.cluster_id;
      try {
        const expansionZoom = await map.getSource("resorts").getClusterExpansionZoom(clusterId);
        const targetZoom = Math.min(Math.max(expansionZoom + 0.6, map.getZoom() + 1.8), 10.5);
        map.easeTo({ center: features[0].geometry.coordinates, zoom: targetZoom });
      } catch (err) {
        console.warn("Could not expand cluster:", err);
      }
    });

    map.on("mouseenter", "resort-clusters", () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "resort-clusters", () => {
      map.getCanvas().style.cursor = "";
    });

    // Hover card on individual resort marker
    map.on("mouseenter", "resort-points", (e) => {
      map.getCanvas().style.cursor = "pointer";
      const feat = e.features?.[0];
      if (!feat) return;
      const resort = state.resorts.find((r) => r.id === feat.properties.id);
      if (!resort) return;
      if (state.pinnedResortId === resort.id) return;

      const coords = feat.geometry.coordinates.slice();
      state.hoverPopup
        .setLngLat(coords)
        .setHTML(renderResortCard(resort, false))
        .addTo(map);
    });

    map.on("mouseleave", "resort-points", () => {
      map.getCanvas().style.cursor = "";
      state.hoverPopup.remove();
    });

    // Click to pin card open (so user can click official snow report link)
    map.on("click", "resort-points", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const resort = state.resorts.find((r) => r.id === feat.properties.id);
      if (!resort) return;
      state.hoverPopup.remove();
      state.pinnedResortId = resort.id;
      setSelectedResortHighlight(resort.id);
      state.pinnedPopup
        .setLngLat(feat.geometry.coordinates.slice())
        .setHTML(renderResortCard(resort, true))
        .addTo(map);
    });

    // Live snowfall band readout under cursor
    map.on("mousemove", "snowfall-fill", (e) => {
      const feat = e.features?.[0];
      if (!feat || !feat.properties) return;
      const { label, color, line_color } = feat.properties;
      elBandReadout.innerHTML = `<span class="band-swatch" style="background:${color};border-color:${line_color};"></span><span>${escapeHtml(label)}</span>`;
      elBandReadout.classList.remove("hidden");
    });
    map.on("mouseleave", "snowfall-fill", () => {
      elBandReadout.classList.add("hidden");
    });
  }

  function refreshPinnedCard() {
    if (!state.pinnedResortId || !state.pinnedPopup?.isOpen()) return;
    const resort = state.resorts.find((r) => r.id === state.pinnedResortId);
    if (resort) {
      state.pinnedPopup.setHTML(renderResortCard(resort, true));
    }
  }

  function getBestSnowfall(resort, tfKey) {
    const rep = resort.reported_snow || {};
    const noaa = resort.noaa_snow || {};
    const repField = tfKey === "1d" ? "24h" : tfKey === "1w" ? "7d" : "season";
    const repVal = rep[repField];
    if (repVal !== null && repVal !== undefined && !Number.isNaN(Number(repVal))) {
      return Number(repVal);
    }
    const noaaVal = noaa[tfKey];
    if (noaaVal !== null && noaaVal !== undefined && !Number.isNaN(Number(noaaVal))) {
      return Number(noaaVal);
    }
    return null;
  }

  function updateTopCardHighlights() {
    elTopCards.forEach((card) => {
      card.classList.toggle("active", card.dataset.tf === state.currentTimeframe);
    });
  }

  function renderTopTables() {
    const pool = state.resorts.filter((r) => (state.openOnly ? r.is_open : true));
    ["1d", "1w", "season"].forEach((tfKey) => {
      const listEl = document.getElementById(`top-list-${tfKey}`);
      if (!listEl) return;
      const ranked = pool
        .map((r) => ({ resort: r, val: getBestSnowfall(r, tfKey) }))
        .filter((x) => x.val !== null)
        .sort((a, b) => b.val - a.val)
        .slice(0, 5);

      if (!ranked.length) {
        listEl.innerHTML = `<li class="top-empty">No data available</li>`;
        return;
      }

      listEl.innerHTML = ranked
        .map(
          ({ resort, val }, idx) => `
        <li class="top-row" data-id="${escapeHtml(resort.id)}" title="${escapeHtml(resort.name)} (${escapeHtml(resort.state)})">
          <span class="top-rank">${idx + 1}</span>
          <span class="top-name">${escapeHtml(resort.name)}</span>
          <span class="top-state">${escapeHtml(resort.state)}</span>
          <span class="top-val">${fmtIn(val)}</span>
        </li>`
        )
        .join("");
    });
    updateTopCardHighlights();
  }

  function focusResort(resort) {
    if (!resort || !state.map) return;
    if (!state.showResorts) {
      state.showResorts = true;
      elToggleResorts.checked = true;
    }
    if (!resort.is_open && state.openOnly) {
      state.openOnly = false;
      elToggleOpenOnly.checked = false;
      renderTopTables();
    }
    updateResortVisibility();

    state.map.flyTo({ center: [resort.lon, resort.lat], zoom: 9.2, speed: 1.4 });
    state.pinnedResortId = resort.id;
    setSelectedResortHighlight(resort.id);
    state.pinnedPopup
      .setLngLat([resort.lon, resort.lat])
      .setHTML(renderResortCard(resort, true))
      .addTo(state.map);
  }

  async function loadForecastStep(step) {
    if (state.forecastCache.has(step.key)) {
      return state.forecastCache.get(step.key);
    }
    const res = await fetch(step.file);
    if (!res.ok) throw new Error(`Failed to load ${step.file} (HTTP ${res.status})`);
    const geo = await res.json();
    state.forecastCache.set(step.key, geo);
    return geo;
  }

  function stopForecastPlay() {
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    if (elForecastPlayBtn) {
      elForecastPlayBtn.textContent = "▶";
      elForecastPlayBtn.title = "Animate 72-hour snowfall forecast";
      elForecastPlayBtn.setAttribute("aria-label", "Play forecast animation");
    }
  }

  async function applyForecastStep(sliderVal) {
    const idx = Number(sliderVal);
    if (!Number.isFinite(idx) || idx <= 0 || !state.forecastSteps.length) {
      stopForecastPlay();
      state.forecastIndex = 0;
      if (elForecastSlider) elForecastSlider.value = "0";
      elForecastBar?.classList.remove("forecast-active");
      if (elForecastReadout) elForecastReadout.textContent = "Observed (Drag →)";
      await switchTimeframe(state.lastObservedTimeframe || "1w");
      return;
    }

    const clamped = Math.min(idx, state.forecastSteps.length);
    const step = state.forecastSteps[clamped - 1];
    state.forecastIndex = clamped;
    state.currentTimeframe = "forecast";
    elTimeframe.value = "forecast";
    if (elForecastSlider) elForecastSlider.value = String(clamped);
    elForecastBar?.classList.add("forecast-active");
    if (elForecastReadout) {
      elForecastReadout.textContent = `${step.label} · ${fmtForecastTime(step.to)}`;
    }
    renderForecastLegend(step);
    updateTopCardHighlights();

    try {
      const geo = await loadForecastStep(step);
      // Only apply if user hasn't already scrubbed to a different frame while loading
      if (state.forecastIndex === clamped) {
        const src = state.map?.getSource("snowfall");
        if (src) src.setData(geo);
        refreshPinnedCard();
      }
    } catch (err) {
      showError(err.message);
    }
  }

  async function startForecastPlay() {
    if (!state.forecastSteps.length) return;
    stopForecastPlay();
    if (elForecastPlayBtn) {
      elForecastPlayBtn.textContent = "⏸";
      elForecastPlayBtn.title = "Pause forecast animation";
      elForecastPlayBtn.setAttribute("aria-label", "Pause forecast animation");
    }
    // Warm-load any missing frames quickly before stepping
    await Promise.all(state.forecastSteps.map((s) => loadForecastStep(s).catch(() => null)));
    let nextVal = state.forecastIndex >= state.forecastSteps.length || state.forecastIndex === 0
      ? 1
      : state.forecastIndex + 1;
    applyForecastStep(nextVal);
    state.playTimer = setInterval(() => {
      nextVal += 1;
      if (nextVal > state.forecastSteps.length) nextVal = 1;
      applyForecastStep(nextVal);
    }, 650);
  }

  async function switchTimeframe(tfKey) {
    if (tfKey === "forecast") {
      if (state.forecastSteps.length) {
        const target = state.forecastIndex > 0 ? state.forecastIndex : state.forecastSteps.length;
        await applyForecastStep(target);
      }
      return;
    }

    stopForecastPlay();
    state.forecastIndex = 0;
    state.lastObservedTimeframe = tfKey;
    state.currentTimeframe = tfKey;
    elTimeframe.value = tfKey;
    if (elForecastSlider) elForecastSlider.value = "0";
    elForecastBar?.classList.remove("forecast-active");
    if (elForecastReadout) elForecastReadout.textContent = "Observed (Drag →)";
    renderLegend(tfKey);
    updateTopCardHighlights();
    setLoading(`Loading ${getTimeframeMeta(tfKey)?.label || tfKey} contours…`);
    try {
      const geo = await loadContours(tfKey);
      const src = state.map?.getSource("snowfall");
      if (src) src.setData(geo);
      refreshPinnedCard();
    } catch (err) {
      showError(err.message);
    } finally {
      setLoading(null);
    }
  }

  function updateResortVisibility() {
    if (!state.map) return;
    const src = state.map.getSource("resorts");
    if (src) src.setData(buildResortFeatureCollection());
    const vis = state.showResorts ? "visible" : "none";
    ["resort-clusters", "resort-cluster-count", "resort-points", "resort-selected", "resort-labels"].forEach((id) => {
      if (state.map.getLayer(id)) state.map.setLayoutProperty(id, "visibility", vis);
    });
  }

  function wireControls() {
    elCollapseBtn.addEventListener("click", () => {
      const collapsed = elControlsPanel.classList.toggle("collapsed");
      elCollapseBtn.textContent = collapsed ? "+" : "−";
      elCollapseBtn.title = collapsed ? "Expand controls" : "Collapse controls";
    });

    elTimeframe.addEventListener("change", (e) => {
      switchTimeframe(e.target.value);
    });

    elOpacity.addEventListener("input", (e) => {
      state.opacity = Number(e.target.value) / 100;
      elOpacityVal.textContent = `${e.target.value}%`;
      if (state.map?.getLayer("snowfall-fill")) {
        state.map.setPaintProperty("snowfall-fill", "fill-opacity", state.opacity);
      }
      if (state.map?.getLayer("snowfall-lines")) {
        state.map.setPaintProperty("snowfall-lines", "line-opacity", Math.min(1, state.opacity + 0.15));
      }
    });

    elToggleResorts.addEventListener("change", (e) => {
      state.showResorts = e.target.checked;
      updateResortVisibility();
    });

    elToggleOpenOnly.addEventListener("change", (e) => {
      state.openOnly = e.target.checked;
      updateResortVisibility();
      renderTopTables();
    });

    elToggleTopTables?.addEventListener("change", (e) => {
      state.showTopTables = e.target.checked;
      elTopCards.forEach((card) => card.classList.toggle("hidden", !state.showTopTables));
    });

    // Clicking a Top 5 card header switches the map timeframe; clicking a row flies to that resort
    elTopCards.forEach((card) => {
      const headerBtn = card.querySelector(".top-card-header");
      if (headerBtn) {
        headerBtn.addEventListener("click", () => {
          const tf = headerBtn.dataset.tf;
          if (tf && tf !== state.currentTimeframe) switchTimeframe(tf);
        });
      }
      const listEl = card.querySelector(".top-list");
      if (listEl) {
        listEl.addEventListener("click", (e) => {
          const li = e.target.closest("li[data-id]");
          if (!li) return;
          const resort = state.resorts.find((r) => r.id === li.dataset.id);
          if (resort) focusResort(resort);
        });
      }
    });

    elToggleLines.addEventListener("change", (e) => {
      state.showLines = e.target.checked;
      if (state.map?.getLayer("snowfall-lines")) {
        state.map.setLayoutProperty(
          "snowfall-lines",
          "visibility",
          state.showLines ? "visible" : "none"
        );
      }
    });

    elForecastSlider?.addEventListener("input", (e) => {
      stopForecastPlay();
      applyForecastStep(Number(e.target.value));
    });

    elForecastPlayBtn?.addEventListener("click", () => {
      if (state.playTimer) stopForecastPlay();
      else startForecastPlay();
    });

    elRefreshBtn?.addEventListener("click", async () => {
      if (state.refreshPollTimer) return;
      elError.classList.add("hidden");
      setRefreshBtnState("refreshing");
      try {
        const res = await fetch("api/refresh", { method: "POST" });
        if (!res.ok) throw new Error(`Refresh request failed (HTTP ${res.status})`);
        startRefreshPolling();
      } catch (err) {
        setRefreshBtnState("idle");
        showError(err.message);
      }
    });

    // Resort search typeahead
    elSearch.addEventListener("input", () => {
      const q = elSearch.value.trim().toLowerCase();
      if (!q) {
        elSearchResults.classList.add("hidden");
        return;
      }
      const matches = state.resorts
        .filter(
          (r) =>
            r.name.toLowerCase().includes(q) ||
            r.state.toLowerCase().includes(q) ||
            (r.region || "").toLowerCase().includes(q)
        )
        .slice(0, 8);

      if (!matches.length) {
        elSearchResults.innerHTML = `<li style="cursor:default;color:var(--text-soft);">No matching resorts</li>`;
      } else {
        elSearchResults.innerHTML = matches
          .map(
            (r) =>
              `<li data-id="${escapeHtml(r.id)}"><span>${escapeHtml(r.name)}</span><span class="search-state">${escapeHtml(r.state)}</span></li>`
          )
          .join("");
      }
      elSearchResults.classList.remove("hidden");
    });

    elSearchResults.addEventListener("click", (e) => {
      const li = e.target.closest("li[data-id]");
      if (!li) return;
      const resort = state.resorts.find((r) => r.id === li.dataset.id);
      if (!resort) return;
      elSearch.value = resort.name;
      elSearchResults.classList.add("hidden");
      focusResort(resort);
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".search-group")) {
        elSearchResults.classList.add("hidden");
      }
    });
  }

  function updateSummaryFooter() {
    const rs = state.metadata?.resorts || {};
    elResortSummary.textContent = `${rs.open ?? 0} open (${rs.live_feed ?? 0} live)`;
    elUpdatedAt.textContent = state.metadata?.generated_at
      ? `Updated ${fmtShortDate(state.metadata.generated_at)}`
      : "";
  }

  function setRefreshBtnState(mode) {
    if (!elRefreshBtn || !elRefreshLabel) return;
    elRefreshBtn.classList.remove("is-refreshing", "is-done");
    if (mode === "refreshing") {
      elRefreshBtn.disabled = true;
      elRefreshBtn.classList.add("is-refreshing");
      elRefreshLabel.textContent = "Refreshing (~45s)…";
    } else if (mode === "done") {
      elRefreshBtn.disabled = false;
      elRefreshBtn.classList.add("is-done");
      elRefreshLabel.textContent = "Data Updated";
      setTimeout(() => {
        if (!state.refreshPollTimer) setRefreshBtnState("idle");
      }, 2800);
    } else {
      elRefreshBtn.disabled = false;
      elRefreshLabel.textContent = "Refresh Live Data";
    }
  }

  async function reloadAllDataInPlace() {
    const bust = `?t=${Date.now()}`;
    const [metaRes, resortsRes] = await Promise.all([
      fetch(`data/metadata.json${bust}`),
      fetch(`data/resorts.json${bust}`),
    ]);
    if (!metaRes.ok || !resortsRes.ok) {
      throw new Error("Could not reload refreshed data files.");
    }
    state.contoursCache.clear();
    state.forecastCache.clear();
    state.metadata = await metaRes.json();
    state.resorts = await resortsRes.json();
    state.forecastSteps = state.metadata.forecast?.steps || [];
    if (state.forecastSteps.length && elForecastBar && elForecastSlider) {
      elForecastSlider.max = String(state.forecastSteps.length);
      elForecastBar.classList.remove("hidden");
    }
    updateSummaryFooter();
    renderTopTables();
    updateResortVisibility();

    if (state.forecastIndex > 0 && state.forecastSteps.length) {
      await applyForecastStep(Math.min(state.forecastIndex, state.forecastSteps.length));
    } else {
      await switchTimeframe(state.lastObservedTimeframe || "1w");
    }

    const remaining = (state.metadata.timeframes || [])
      .map((t) => t.key)
      .filter((k) => k !== state.currentTimeframe);
    setTimeout(() => {
      remaining.forEach((k) => loadContours(k).catch(() => {}));
      state.forecastSteps.forEach((s) => loadForecastStep(s).catch(() => {}));
    }, 800);
  }

  function startRefreshPolling() {
    if (state.refreshPollTimer) clearInterval(state.refreshPollTimer);
    setRefreshBtnState("refreshing");
    state.refreshPollTimer = setInterval(async () => {
      try {
        const res = await fetch(`api/status?t=${Date.now()}`);
        if (!res.ok) return;
        const st = await res.json();
        if (!st.running) {
          clearInterval(state.refreshPollTimer);
          state.refreshPollTimer = null;
          if (st.last_error) {
            setRefreshBtnState("idle");
            showError(`Refresh failed: ${st.last_error}`);
          } else {
            elError.classList.add("hidden");
            await reloadAllDataInPlace();
            setRefreshBtnState("done");
          }
        }
      } catch (err) {
        // Transient network hiccup during poll; keep waiting
      }
    }, 1500);
  }

  async function checkRefreshSupport() {
    if (!elRefreshBtn) return;
    const host = window.location.hostname;
    if (host !== "127.0.0.1" && host !== "localhost") return;
    try {
      const res = await fetch(`api/status?t=${Date.now()}`);
      if (!res.ok) return;
      const st = await res.json();
      if (st.can_refresh) {
        elRefreshBtn.classList.remove("hidden");
        if (st.running) startRefreshPolling();
      }
    } catch (_) {
      // Static hosting (e.g., GitHub Pages) has no /api/status — keep button hidden silently
    }
  }

  async function init() {
    try {
      const [metaRes, resortsRes] = await Promise.all([
        fetch("data/metadata.json"),
        fetch("data/resorts.json"),
      ]);
      if (!metaRes.ok || !resortsRes.ok) {
        throw new Error(
          "Missing map data files. Run `py -3.11 build_data.py` to generate fresh snowfall data."
        );
      }

      state.metadata = await metaRes.json();
      state.resorts = await resortsRes.json();
      state.currentTimeframe = state.metadata.default_timeframe || "1w";
      state.lastObservedTimeframe = state.currentTimeframe;
      elTimeframe.value = state.currentTimeframe;

      state.forecastSteps = state.metadata.forecast?.steps || [];
      if (state.forecastSteps.length && elForecastBar && elForecastSlider) {
        elForecastSlider.max = String(state.forecastSteps.length);
        elForecastSlider.value = "0";
        elForecastBar.classList.remove("hidden");
      } else {
        const fcOpt = elTimeframe.querySelector('option[value="forecast"]');
        if (fcOpt) fcOpt.disabled = true;
      }

      updateSummaryFooter();

      renderLegend(state.currentTimeframe);
      renderTopTables();
      const initialGeo = await loadContours(state.currentTimeframe);

      const map = new maplibregl.Map({
        container: "map",
        style: BASEMAP_STYLE,
        bounds: CONUS_BOUNDS,
        fitBoundsOptions: { padding: { top: 40, bottom: 40, left: 60, right: 40 } },
        minZoom: 3,
        maxZoom: 13,
      });

      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

      state.map = map;
      state.hoverPopup = new maplibregl.Popup({
        closeButton: false,
        closeOnClick: false,
        offset: 12,
        maxWidth: "330px",
      });
      state.pinnedPopup = new maplibregl.Popup({
        closeButton: true,
        closeOnClick: true,
        offset: 12,
        maxWidth: "330px",
      });
      state.pinnedPopup.on("close", () => {
        state.pinnedResortId = null;
        setSelectedResortHighlight(null);
      });

      map.on("load", () => {
        installDataLayers(map, initialGeo);
        wireMapInteractions(map);
        setLoading(null);
      });

      wireControls();
      checkRefreshSupport();

      // Warm-cache remaining observed timeframes & forecast steps gently in the background
      const remaining = (state.metadata.timeframes || [])
        .map((t) => t.key)
        .filter((k) => k !== state.currentTimeframe);
      setTimeout(() => {
        remaining.forEach((k) => loadContours(k).catch(() => {}));
        state.forecastSteps.forEach((s) => loadForecastStep(s).catch(() => {}));
      }, 1500);
    } catch (err) {
      setLoading(null);
      showError(err.message);
      console.error(err);
    }
  }

  init();
})();
