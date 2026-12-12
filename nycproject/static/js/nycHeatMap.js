(function () {
  const BOROUGH_COLORS = {
    Brooklyn: "#eab308",
    Bronx: "#ef4444",
    Manhattan: "#f97316",
    Queens: "#22c55e",
    "Staten Island": "#a855f7",
  };

  const BOROUGH_VIEWS = {
    "": { center: [40.7128, -73.95], zoom: 11 },
    Bronx: { center: [40.8448, -73.8648], zoom: 12 },
    Brooklyn: { center: [40.6602, -73.95], zoom: 12 },
    Manhattan: { center: [40.7731, -73.9712], zoom: 12 },
    Queens: { center: [40.7282, -73.82], zoom: 12 },
    "Staten Island": { center: [40.5795, -74.1502], zoom: 12 },
  };

  function makeBadgeIcon(label, bgColor) {
    return L.divIcon({
      className: "custom-pin-icon",
      html: '<span class="pin-badge" style="background:' + bgColor + ';">' + label + "</span>",
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      popupAnchor: [0, -14],
    });
  }

  function buildRoadPopup(item) {
    const wrapper = document.createElement("div");

    const title = document.createElement("h4");
    title.className = "popup-title";
    title.textContent = "#" + item.rank + " " + item.road;
    wrapper.appendChild(title);

    const list = document.createElement("dl");
    list.className = "popup-dl";
    [
      ["2025 Crashes", item.crashes.toLocaleString()],
      ["Injured", item.injured.toLocaleString()],
      ["Fatalities", item.killed.toLocaleString()],
    ].forEach(function (pair) {
      const dt = document.createElement("dt");
      dt.textContent = pair[0];
      const dd = document.createElement("dd");
      dd.textContent = pair[1];
      list.appendChild(dt);
      list.appendChild(dd);
    });
    wrapper.appendChild(list);
    return wrapper;
  }

  function buildBoroughPopup(name) {
    const wrapper = document.createElement("div");
    const title = document.createElement("h4");
    title.className = "popup-title";
    title.textContent = name;
    wrapper.appendChild(title);
    const note = document.createElement("p");
    note.style.margin = "0";
    note.textContent = "Use the borough filter above to focus heatmap density on " + name + ".";
    wrapper.appendChild(note);
    return wrapper;
  }

  // Watermark-free, zero-key basemaps
  const tileLayerDark = L.layerGroup([
    L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
        maxZoom: 16,
      }
    ),
    L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 16 }
    ),
  ]);

  const tileLayerLight = L.layerGroup([
    L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
        maxZoom: 16,
      }
    ),
    L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 16 }
    ),
  ]);

  const tileLayerStreets = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P",
      maxZoom: 19,
    }
  );

  const tileLayerSatellite = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
      maxZoom: 19,
    }
  );

  const tileLayerOsm = L.tileLayer(
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }
  );

  const baseMaps = {
    "Dark Gray": tileLayerDark,
    "Light Gray": tileLayerLight,
    "Streets (Esri)": tileLayerStreets,
    "Satellite (Esri)": tileLayerSatellite,
    "OpenStreetMap": tileLayerOsm,
  };

  const cityHeatMap = L.layerGroup();
  const cityBoundary = L.layerGroup();
  const topTenLayer = L.layerGroup();
  const boroughMarkers = L.layerGroup([
    L.marker([40.8448, -73.8648], { icon: makeBadgeIcon("BX", BOROUGH_COLORS.Bronx) }).bindPopup(buildBoroughPopup("Bronx")),
    L.marker([40.6602, -73.95], { icon: makeBadgeIcon("BK", BOROUGH_COLORS.Brooklyn) }).bindPopup(buildBoroughPopup("Brooklyn")),
    L.marker([40.7831, -73.9712], { icon: makeBadgeIcon("MN", BOROUGH_COLORS.Manhattan) }).bindPopup(buildBoroughPopup("Manhattan")),
    L.marker([40.7282, -73.7949], { icon: makeBadgeIcon("QN", BOROUGH_COLORS.Queens) }).bindPopup(buildBoroughPopup("Queens")),
    L.marker([40.5795, -74.1502], { icon: makeBadgeIcon("SI", BOROUGH_COLORS["Staten Island"]) }).bindPopup(buildBoroughPopup("Staten Island")),
  ]);

  const myMap = L.map("map", {
    center: BOROUGH_VIEWS[""].center,
    zoom: BOROUGH_VIEWS[""].zoom,
    layers: [tileLayerDark, cityHeatMap, cityBoundary],
  });

  const overlayMaps = {
    "Crash Heatmap": cityHeatMap,
    "Borough Boundaries": cityBoundary,
    "2025 Top 10 Roads": topTenLayer,
    "Borough Labels": boroughMarkers,
  };

  L.control.layers(baseMaps, overlayMaps).addTo(myMap);

  // Load neighborhood/borough boundaries with fixed myMap.fitBounds handler
  fetch("/bounds/")
    .then(function (res) {
      if (!res.ok) {
        throw new Error("Failed to load boundaries");
      }
      return res.json();
    })
    .then(function (data) {
      L.geoJSON(data, {
        style: function (feature) {
          const boro = feature && feature.properties ? feature.properties.borough : "";
          return {
            color: BOROUGH_COLORS[boro] || "#94a3b8",
            fillColor: BOROUGH_COLORS[boro] || "#94a3b8",
            fillOpacity: 0.03,
            opacity: 0.45,
            weight: 0.9,
          };
        },
        onEachFeature: function (feature, layer) {
          const props = (feature && feature.properties) || {};
          if (props.neighborhood || props.borough) {
            const label = [props.neighborhood, props.borough].filter(Boolean).join(" — ");
            layer.bindTooltip(label, { sticky: true });
          }

          layer.on({
            mouseover: function (event) {
              event.target.setStyle({ fillOpacity: 0.25, weight: 1.5 });
            },
            mouseout: function (event) {
              event.target.setStyle({ fillOpacity: 0.03, weight: 0.9 });
            },
            click: function (event) {
              myMap.fitBounds(event.target.getBounds(), { maxZoom: 14 });
            },
          });
        },
      }).addTo(cityBoundary);
    })
    .catch(function () {
      // Boundary overlay is optional if unavailable
    });

  // Load real 2025 Top 10 road markers dynamically from the database
  fetch("/top-roads-markers/")
    .then(function (res) {
      return res.ok ? res.json() : [];
    })
    .then(function (roads) {
      roads.forEach(function (item) {
        L.marker([item.latitude, item.longitude], {
          icon: makeBadgeIcon(String(item.rank), "#ea580c"),
        })
          .bindPopup(function () {
            return buildRoadPopup(item);
          })
          .addTo(topTenLayer);
      });
    })
    .catch(function () {
      // Top-road overlay is optional
    });

  const scopeSelect = document.getElementById("heatmapScope");
  const boroughSelect = document.getElementById("heatmapBorough");
  const monthSelect = document.getElementById("heatmapMonth");
  const summaryEl = document.getElementById("heatmapSummary");
  let heatLayer = null;
  let activeController = null;

  function updateSummary(message) {
    if (summaryEl) {
      summaryEl.textContent = message;
    }
  }

  function selectedHeatmapUrl() {
    const params = new URLSearchParams({
      scope: scopeSelect ? scopeSelect.value : "top10",
    });
    if (boroughSelect && boroughSelect.value) {
      params.set("borough", boroughSelect.value);
    }
    if (monthSelect && monthSelect.value) {
      params.set("month", monthSelect.value);
    }
    return "/heatmap-points/?" + params.toString();
  }

  function heatOptionsFor(pointCount, scope) {
    if (scope === "all" && pointCount > 15000) {
      return { radius: 14, blur: 16, max: 3.5, minOpacity: 0.28 };
    }
    if (pointCount > 4000) {
      return { radius: 20, blur: 18, max: 2.0, minOpacity: 0.32 };
    }
    return { radius: 26, blur: 18, max: 1.2, minOpacity: 0.38 };
  }

  function loadHeatmap(shouldPan) {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    updateSummary("Loading crashes…");

    if (shouldPan) {
      const selected = boroughSelect ? boroughSelect.value : "";
      const view = BOROUGH_VIEWS[selected] || BOROUGH_VIEWS[""];
      myMap.setView(view.center, view.zoom, { animate: true });
    }

    const scope = scopeSelect ? scopeSelect.value : "top10";

    fetch(selectedHeatmapUrl(), { signal: activeController.signal })
      .then(function (res) {
        if (!res.ok) {
          throw new Error("Failed to load heatmap points");
        }
        return res.json();
      })
      .then(function (heatArray) {
        if (heatLayer) {
          cityHeatMap.removeLayer(heatLayer);
        }
        heatLayer = L.heatLayer(heatArray, heatOptionsFor(heatArray.length, scope));
        cityHeatMap.addLayer(heatLayer);
        updateSummary(heatArray.length.toLocaleString() + " crashes");
      })
      .catch(function (err) {
        if (err && err.name === "AbortError") {
          return;
        }
        updateSummary("Data unavailable");
      });
  }

  if (scopeSelect) {
    scopeSelect.addEventListener("change", function () {
      loadHeatmap(false);
    });
  }
  if (monthSelect) {
    monthSelect.addEventListener("change", function () {
      loadHeatmap(false);
    });
  }
  if (boroughSelect) {
    boroughSelect.addEventListener("change", function () {
      loadHeatmap(true);
    });
  }

  // Borough color legend
  const legend = L.control({ position: "bottomleft" });
  legend.onAdd = function () {
    const div = L.DomUtil.create("div", "map-legend");
    const heading = document.createElement("h4");
    heading.textContent = "Borough Boundaries";
    div.appendChild(heading);

    const list = document.createElement("ul");
    list.className = "map-legend-list";
    Object.keys(BOROUGH_COLORS).forEach(function (borough) {
      const li = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "legend-swatch";
      swatch.style.backgroundColor = BOROUGH_COLORS[borough];
      const text = document.createElement("span");
      text.textContent = borough;
      li.appendChild(swatch);
      li.appendChild(text);
      list.appendChild(li);
    });
    div.appendChild(list);
    return div;
  };
  legend.addTo(myMap);

  loadHeatmap(false);
})();
