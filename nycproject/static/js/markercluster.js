(function () {
  const BOROUGH_VIEWS = {
    "": { center: [40.7128, -73.96], zoom: 11 },
    Bronx: { center: [40.8448, -73.8648], zoom: 12 },
    Brooklyn: { center: [40.6602, -73.95], zoom: 12 },
    Manhattan: { center: [40.7731, -73.9712], zoom: 12 },
    Queens: { center: [40.7282, -73.82], zoom: 12 },
    "Staten Island": { center: [40.5795, -74.1502], zoom: 12 },
  };

  const lightTiles = L.layerGroup([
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

  const darkTiles = L.layerGroup([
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

  const streetTiles = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P",
      maxZoom: 19,
    }
  );

  const osmTiles = L.tileLayer(
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }
  );

  const myMap = L.map("map", {
    center: BOROUGH_VIEWS[""].center,
    zoom: BOROUGH_VIEWS[""].zoom,
    layers: [streetTiles],
  });

  L.control.layers({
    "Streets (Esri)": streetTiles,
    "Light Gray": lightTiles,
    "Dark Gray": darkTiles,
    "OpenStreetMap": osmTiles,
  }).addTo(myMap);

  const clusterPrecision = window.innerWidth < 768 ? 2 : 3;
  const markers = L.markerClusterGroup({
    chunkedLoading: true,
    showCoverageOnHover: false,
  });
  myMap.addLayer(markers);

  const monthSelect = document.getElementById("clusterMonth");
  const boroughSelect = document.getElementById("clusterBorough");
  const summaryEl = document.getElementById("clusterSummary");
  let activeController = null;

  function formatList(value, fallback) {
    if (!value) {
      return fallback;
    }
    const cleaned = value
      .split(",")
      .map(function (item) {
        return item.trim();
      })
      .filter(Boolean);
    return cleaned.length ? cleaned.join(", ") : fallback;
  }

  function buildPopupElement(props) {
    const wrapper = document.createElement("div");

    const title = document.createElement("h4");
    title.className = "popup-title";
    title.textContent = props.borough || "NYC";
    wrapper.appendChild(title);

    const list = document.createElement("dl");
    list.className = "popup-dl";

    const rows = [
      ["Crashes", (props.crash_count || 0).toLocaleString()],
      ["Injured", (props.number_of_persons_injured || 0).toLocaleString()],
      ["Fatalities", (props.number_of_persons_killed || 0).toLocaleString()],
      ["Sample Road", props.on_street_name || "Not listed"],
      ["Factors", formatList(props.contributing_factors, "Unspecified")],
      ["Vehicles", formatList(props.vehicle_types, "Not listed")],
    ];

    rows.forEach(function (entry) {
      const dt = document.createElement("dt");
      dt.textContent = entry[0];
      const dd = document.createElement("dd");
      dd.textContent = entry[1];
      list.appendChild(dt);
      list.appendChild(dd);
    });

    wrapper.appendChild(list);
    return wrapper;
  }

  function updateSummary(message) {
    if (summaryEl) {
      summaryEl.textContent = message;
    }
  }

  function selectedClusterUrl() {
    const params = new URLSearchParams({ decimals: String(clusterPrecision) });
    if (monthSelect && monthSelect.value) {
      params.set("month", monthSelect.value);
    }
    if (boroughSelect && boroughSelect.value) {
      params.set("borough", boroughSelect.value);
    }
    return "/map-crashes/?" + params.toString();
  }

  function focusSelectedBorough() {
    const selected = boroughSelect ? boroughSelect.value : "";
    const view = BOROUGH_VIEWS[selected] || BOROUGH_VIEWS[""];
    myMap.setView(view.center, view.zoom, { animate: true });
  }

  function loadClusters(shouldPan) {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    updateSummary("Loading crashes…");
    markers.clearLayers();

    if (shouldPan) {
      focusSelectedBorough();
    }

    fetch(selectedClusterUrl(), { signal: activeController.signal })
      .then(function (res) {
        if (!res.ok) {
          throw new Error("Failed to load cluster data");
        }
        return res.json();
      })
      .then(function (response) {
        const layerBatch = [];
        let crashTotal = 0;

        (response.features || []).forEach(function (feature) {
          if (!feature || !feature.geometry || !feature.properties || !feature.properties.borough) {
            return;
          }
          crashTotal += feature.properties.crash_count || 0;
          const coords = feature.geometry.coordinates;
          const marker = L.marker([coords[1], coords[0]]);
          marker.bindPopup(
            function () {
              return buildPopupElement(feature.properties);
            },
            {
              maxWidth: window.innerWidth < 640 ? 210 : 260,
              autoPanPaddingTopLeft: L.point(52, 24),
              autoPanPaddingBottomRight: L.point(24, 24),
            }
          );
          layerBatch.push(marker);
        });

        markers.addLayers(layerBatch);
        updateSummary(crashTotal.toLocaleString() + " crashes");
      })
      .catch(function (err) {
        if (err && err.name === "AbortError") {
          return;
        }
        updateSummary("Data unavailable");
      });
  }

  if (monthSelect) {
    monthSelect.addEventListener("change", function () {
      loadClusters(false);
    });
  }
  if (boroughSelect) {
    boroughSelect.addEventListener("change", function () {
      loadClusters(true);
    });
  }

  loadClusters(false);
})();
