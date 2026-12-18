// The catchment maps: every catchment in the location, coloured by its
// ecological status as on the original dashboard, with its rivers, over an
// OpenStreetMap background. Clicking a catchment opens its page, where the map
// says where to (not on the Catchment Dashboard, where they can't be clicked).
//
// Each map's element (class "map", with data-geojson) says what to show. A page
// can have more than one (the EA Inspections tab has its operational
// catchment's too); they share one download of the outlines.
//   data-geojson   the file of outlines and rivers (catchments.geojson), with each catchment's status
//   data-links     what goes before a catchment ID to link to its page. Without
//                  it, the catchments can't be clicked: only their names show
//   data-selected  the catchment to highlight, if one is chosen: the others are faded
//   data-outlined  a catchment to outline, without fading the others (e.g. the
//                  chosen one, on the EA Inspections tab's map of its operational catchment)
//   data-focus     the catchments to zoom to, with the others faded (e.g. an
//                  operational catchment's on the Catchment Dashboard), if any
//   data-avoid     panels laid over the map (a CSS selector): the catchments
//                  are fitted into the space beside them, if there's room
//   data-keep-scroll  if present, a catchment's page opens where you'd scrolled
//                  to (keep-scroll.js), as it's laid out like this one
//
// The colours come from the --status-... colours in style.css.
(function () {
  "use strict";

  if (!window.L) return;
  const styles = getComputedStyle(document.documentElement);
  const RIVER = "#1f78b4";
  const downloads = {};  // each file's download, by its address, shared by the maps

  document.querySelectorAll(".map[data-geojson]").forEach(draw);

  function load(address) {
    if (!downloads[address]) {
      downloads[address] = fetch(address).then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      });
    }
    return downloads[address];
  }

  function draw(element) {
    const selected = element.dataset.selected;
    const outlined = element.dataset.outlined;
    const links = element.dataset.links;
    const focus = element.dataset.focus ? new Set(element.dataset.focus.split(",")) : null;

    const map = L.map(element, { scrollWheelZoom: false, zoomSnap: 0.25 });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    load(element.dataset.geojson)
      .then(function (data) {
        const outlines = L.geoJSON(data, {
          filter: function (feature) { return feature.properties.layer === "catchment"; },
          style: function (feature) { return outline(feature, false); },
          onEachFeature: function (feature, layer) {
            const status = feature.properties.status;
            const label = document.createElement("span");  // as plain text, as the small maps do
            label.textContent = feature.properties.name + (status ? " (" + status + ")" : "");
            layer.bindTooltip(label, { sticky: true });
            if (links === undefined || feature.properties.id === selected) return;
            layer.on("click", function () {
              const page = links + feature.properties.id + "/";
              if ("keepScroll" in element.dataset && window.keepScroll) window.keepScroll(page);
              window.location.href = page;
            });
            layer.on("mouseover", function () { layer.setStyle(outline(feature, true)); });
            layer.on("mouseout", function () { layer.setStyle(outline(feature, false)); });
          },
        }).addTo(map);

        outlines.eachLayer(function (layer) {
          const id = layer.feature.properties.id;
          if (id === selected || id === outlined) layer.bringToFront();
        });

        L.geoJSON(data, {
          filter: function (feature) { return feature.properties.layer === "river"; },
          style: function (feature) {
            const id = feature.properties.id;
            return { color: RIVER, weight: id === selected || id === outlined ? 2.5 : 1.5 };
          },
          interactive: false,
        }).addTo(map);

        let bounds = outlines.getBounds();
        if (focus) {
          const focused = L.featureGroup(outlines.getLayers().filter(function (layer) { return focus.has(layer.feature.properties.id); }));
          if (focused.getLayers().length) bounds = focused.getBounds();
        }
        map.fitBounds(bounds, padding());
      })
      .catch(function () {
        element.innerHTML = '<p class="map-message">Sorry, the map couldn\'t be loaded.</p>';
      });

    // Room around the catchments when fitting them in: beside any panels laid over the map.
    function padding() {
      const box = element.getBoundingClientRect();
      let left = 4, right = 4;
      document.querySelectorAll(element.dataset.avoid || ":not(*)").forEach(function (panel) {
        const r = panel.getBoundingClientRect();
        if (!r.width || r.bottom <= box.top || r.top >= box.bottom) return;  // not over the map
        if (r.left + r.width / 2 < box.left + box.width / 2) left = Math.max(left, r.right - box.left + 8);
        else right = Math.max(right, box.right - r.left + 8);
      });
      if (box.width - left - right < box.width * 0.3) left = right = 4;  // too little room left: use it all
      return { paddingTopLeft: [left, 4], paddingBottomRight: [right, 4] };
    }

    function outline(feature, isHovered) {
      const id = feature.properties.id;
      const isMarked = id === selected || id === outlined;
      // With a catchment chosen, the others are faded, as on the original (and
      // so are those outside the focus). The colours are partly see-through, so
      // the background map shows.
      const outside = focus && !focus.has(id);
      const faded = (selected && id !== selected) || outside;
      return {
        color: isMarked ? "#333333" : isHovered ? "#555555" : "#ffffff",
        weight: isMarked ? 2.5 : isHovered ? 2 : 1,
        fillColor: colour(feature.properties.status),
        fillOpacity: isHovered ? 0.8 : outside ? 0.15 : faded ? 0.3 : 0.65,
      };
    }
  }

  function colour(status) {
    const name = status ? "--status-" + status.toLowerCase().split(/\s+/).join("-") : "--status-none";
    return styles.getPropertyValue(name).trim() || styles.getPropertyValue("--status-none").trim();
  }
})();
