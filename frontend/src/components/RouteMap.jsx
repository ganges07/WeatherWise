import { useEffect, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const ROUTE_COLORS = ["#5b8cff", "#f0a94d", "#b58af5"];

const RISK_COLORS = {
  Low: "#35c99a",
  Moderate: "#f0d44f",
  High: "#f28b37",
  Severe: "#ed4b4b",
  "No Travel": "#70151c",
};

function isValidCoordinate(coordinate) {
  return (
    Array.isArray(coordinate) &&
    coordinate.length >= 2 &&
    Number.isFinite(coordinate[0]) &&
    Number.isFinite(coordinate[1]) &&
    coordinate[0] >= -180 &&
    coordinate[0] <= 180 &&
    coordinate[1] >= -90 &&
    coordinate[1] <= 90
  );
}

function getRouteLines(geometry) {
  if (!Array.isArray(geometry?.coordinates)) return [];

  const lines =
    geometry.type === "LineString"
      ? [geometry.coordinates]
      : geometry.type === "MultiLineString"
        ? geometry.coordinates
        : [];

  return lines
    .filter(Array.isArray)
    .map((line) =>
      line
        .filter(isValidCoordinate)
        .map(([longitude, latitude]) => [latitude, longitude])
    )
    .filter((line) => line.length > 1);
}

function getForecast(checkpoint, forecastHour) {
  const sample = checkpoint.forecast_hourly?.[forecastHour];
  if (sample) return sample;
  return forecastHour === 0 ? checkpoint : null;
}

function getForecastSegments(route, forecastHour) {
  const analysis = route.risk_analysis;
  return (
    analysis.forecast_hourly?.[forecastHour] ||
    (forecastHour === 0 ? analysis : null)
  )?.segments || [];
}

function toRgba(hex, alpha) {
  const value = Number.parseInt(hex.slice(1), 16);
  const red = (value >> 16) & 255;
  const green = (value >> 8) & 255;
  const blue = value & 255;
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}

function CheckpointHeatmap({ route, forecastHour, enabled }) {
  const map = useMap();

  useEffect(() => {
    if (!enabled) return undefined;

    const pane =
      map.getPane("weatherRiskHeatmapPane") ||
      map.createPane("weatherRiskHeatmapPane");
    pane.style.zIndex = "350";
    pane.style.pointerEvents = "none";

    const canvas = document.createElement("canvas");
    canvas.style.position = "absolute";
    canvas.style.pointerEvents = "none";
    pane.appendChild(canvas);

    const draw = () => {
      const size = map.getSize();
      const pixelRatio = window.devicePixelRatio || 1;
      const topLeft = map.containerPointToLayerPoint([0, 0]);
      const canvasWidth = Math.round(size.x * pixelRatio);
      const canvasHeight = Math.round(size.y * pixelRatio);

      if (canvas.width !== canvasWidth || canvas.height !== canvasHeight) {
        canvas.width = canvasWidth;
        canvas.height = canvasHeight;
      }
      canvas.style.width = `${size.x}px`;
      canvas.style.height = `${size.y}px`;
      L.DomUtil.setPosition(canvas, topLeft);

      const context = canvas.getContext("2d");
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
      context.clearRect(0, 0, size.x, size.y);

      const forecastSegments = getForecastSegments(route, forecastHour);
      route.risk_segments?.forEach((segment, index) => {
        const forecastSegment = forecastSegments[index];
        const color = forecastSegment?.is_available
          ? RISK_COLORS[forecastSegment.overall_risk]
          : null;
        if (!color || !Array.isArray(segment.coordinates)) return;

        const coordinates = Array.isArray(segment.coordinates)
          ? segment.coordinates
          : [];
        const points = coordinates
          .filter(isValidCoordinate)
          .map(([longitude, latitude]) =>
            map
              .latLngToLayerPoint([latitude, longitude])
              .subtract(topLeft)
          );
        if (points.length < 2) return;

        context.beginPath();
        context.moveTo(points[0].x, points[0].y);
        points.slice(1).forEach((point) => context.lineTo(point.x, point.y));
        context.lineCap = "round";
        context.lineJoin = "round";
        context.strokeStyle = color;
        context.shadowColor = color;
        context.shadowBlur = 20;
        context.globalAlpha = 0.42;
        context.lineWidth = 28;
        context.stroke();
        context.shadowBlur = 0;
        context.globalAlpha = 0.24;
        context.lineWidth = 15;
        context.stroke();
      });

      route.checkpoints.forEach((checkpoint) => {
        const forecast = getForecast(checkpoint, forecastHour);
        const color =
          forecast?.is_available === true
            ? RISK_COLORS[forecast.overall_risk]
            : null;
        if (!color) return;

        const point = map
          .latLngToLayerPoint([checkpoint.latitude, checkpoint.longitude])
          .subtract(topLeft);
        const radius = Math.max(22, Math.min(48, map.getZoom() * 4));
        const gradient = context.createRadialGradient(
          point.x,
          point.y,
          0,
          point.x,
          point.y,
          radius
        );
        gradient.addColorStop(0, toRgba(color, 0.78));
        gradient.addColorStop(0.35, toRgba(color, 0.42));
        gradient.addColorStop(1, toRgba(color, 0));
        context.globalAlpha = 1;
        context.fillStyle = gradient;
        context.fillRect(
          point.x - radius,
          point.y - radius,
          radius * 2,
          radius * 2
        );
      });

      context.globalAlpha = 1;
    };

    draw();
    map.on("move zoom resize viewreset", draw);

    return () => {
      map.off("move zoom resize viewreset", draw);
      pane.removeChild(canvas);
    };
  }, [enabled, forecastHour, map, route]);

  return null;
}

function MapViewport({ route }) {
  const map = useMap();

  useEffect(() => {
    const points = getRouteLines(route?.geometry).flat();
    if (points.length > 1) {
      const bounds = L.latLngBounds(points);
      if (bounds.isValid()) {
        map.flyToBounds(bounds, {
          padding: [28, 28],
          maxZoom: 8,
          duration: 1.2,
        });
      }
    }
  }, [map, route]);

  return null;
}

function RouteOverviewMap({
  routes,
  selectedRouteId,
  onSelectRoute,
  forecastHour,
}) {
  const selectedRoute = routes.find((route) => route.route_id === selectedRouteId);
  const orderedRoutes = [
    ...routes.filter((route) => route.route_id !== selectedRouteId),
    ...(selectedRoute ? [selectedRoute] : []),
  ];
  const selectedIndex = routes.findIndex(
    (route) => route.route_id === selectedRouteId
  );
  const selectedColor = ROUTE_COLORS[selectedIndex % ROUTE_COLORS.length];
  const initialCenter =
    getRouteLines(selectedRoute?.geometry).flat()[0] || [0, 0];

  return (
    <section className="map-section" aria-label="Route map">
      <div className="map-heading">
        <div>
          <span className="eyebrow">ROUTE OVERVIEW</span>
          <h3>Weather-risk route map</h3>
          <p>
            Click a route to select it. Road-segment risk uses the higher
            forecast risk at either adjacent checkpoint.
          </p>
        </div>
        {selectedRoute && (
          <span
            className="map-selected-route"
            style={{ "--route-color": selectedColor }}
          >
            {selectedRoute.label}
          </span>
        )}
      </div>

      <div className="map-frame">
        <MapContainer
          center={initialCenter}
          zoom={5}
          scrollWheelZoom
          className="route-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapViewport route={selectedRoute} />

          {orderedRoutes.map((route) => {
            const routeIndex = routes.findIndex(
              (item) => item.route_id === route.route_id
            );
            const isSelected = route.route_id === selectedRouteId;
            const color = ROUTE_COLORS[routeIndex % ROUTE_COLORS.length];

            return getRouteLines(route.geometry).map((positions, lineIndex) => (
              <Polyline
                key={`${route.route_id}-${lineIndex}`}
                positions={positions}
                pathOptions={{
                  color,
                  weight: isSelected ? 7 : 4,
                  opacity: isSelected ? 0.95 : 0.48,
                }}
                eventHandlers={{
                  click: () => onSelectRoute(route.route_id),
                }}
              />
            ));
          })}

          {selectedRoute?.risk_segments?.map((segment, index) => {
            const forecastSegment =
              selectedRoute.risk_analysis.forecast_hourly?.[forecastHour]
                ?.segments?.[index];
            const positions = (
              Array.isArray(segment.coordinates) ? segment.coordinates : []
            )
              .filter(isValidCoordinate)
              .map(([longitude, latitude]) => [latitude, longitude]);
            if (positions.length < 2) return null;
            const riskColor = forecastSegment?.is_available
              ? RISK_COLORS[forecastSegment.overall_risk] || "#93a0b2"
              : "#93a0b2";

            return (
              <Polyline
                key={`${selectedRoute.route_id}-risk-${index}`}
                positions={positions}
                pathOptions={{
                  color: riskColor,
                  weight: 9,
                  opacity: 0.88,
                  lineCap: "round",
                  lineJoin: "round",
                }}
                interactive={false}
              />
            );
          })}

          {selectedRoute?.checkpoints.map((checkpoint) => {
            const forecast = getForecast(checkpoint, forecastHour);
            const color = forecast?.is_available
              ? RISK_COLORS[forecast.overall_risk] || "#93a0b2"
              : "#93a0b2";

            return (
              <CircleMarker
                key={`${selectedRoute.route_id}-${checkpoint.checkpoint_id}`}
                center={[checkpoint.latitude, checkpoint.longitude]}
                radius={7}
                pathOptions={{
                  color: "#f8fafc",
                  weight: 2,
                  fillColor: color,
                  fillOpacity: 0.95,
                }}
              >
                <Popup>
                  <div className="checkpoint-popup">
                    <strong>Checkpoint #{checkpoint.checkpoint_id}</strong>
                    <span>
                      {checkpoint.distance_from_start_miles} mi from origin
                    </span>
                    <span>
                      ETA: {new Date(checkpoint.estimated_arrival).toLocaleString()}
                    </span>
                    {forecast?.is_available ? (
                      <>
                        <span>
                          Forecast:{" "}
                          {new Date(forecast.forecast_time).toLocaleString()}
                        </span>
                        <span>Wind: {forecast.wind_speed_mph} mph</span>
                        <span>Rain: {forecast.precipitation_inches} in/hr</span>
                        <span>Snow: {forecast.snowfall_inches} in/hr</span>
                        <strong className="checkpoint-popup-risk">
                          {forecast.overall_risk} risk
                        </strong>
                      </>
                    ) : (
                      <strong className="checkpoint-popup-unavailable">
                        Forecast data unavailable for this hour
                      </strong>
                    )}
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>

      <div className="map-legend map-route-legend" aria-label="Route alternatives">
        <span className="map-legend-title">Route alternatives</span>
        {routes.map((route, index) => (
          <button
            type="button"
            className="map-route-legend-item"
            key={route.route_id}
            onClick={() => onSelectRoute(route.route_id)}
            aria-pressed={route.route_id === selectedRouteId}
          >
            <i style={{ backgroundColor: ROUTE_COLORS[index % ROUTE_COLORS.length] }} />
            {route.label}
          </button>
        ))}
      </div>

      <div className="map-legend" aria-label="Checkpoint risk legend">
        <span className="map-legend-title">Checkpoint risk</span>
        {Object.entries(RISK_COLORS).map(([risk, color]) => (
          <span className="map-legend-item" key={risk}>
            <i style={{ backgroundColor: color }} />
            {risk}
          </span>
        ))}
        <span className="map-legend-item">
          <i className="legend-unavailable" />
          Unavailable
        </span>
      </div>

    </section>
  );
}

function WeatherRiskHeatmapMap({ routes, selectedRouteId, forecastHour }) {
  const [heatmapEnabled, setHeatmapEnabled] = useState(true);
  const selectedRoute = routes.find((route) => route.route_id === selectedRouteId);
  const initialCenter =
    getRouteLines(selectedRoute?.geometry).flat()[0] || [0, 0];
  const availableCheckpointCount =
    selectedRoute?.checkpoints.filter(
      (checkpoint) => getForecast(checkpoint, forecastHour)?.is_available
    ).length || 0;
  const forecastLabel =
    forecastHour === 0 ? "ETA baseline (+0h)" : `+${forecastHour}h after ETA`;
  const compactForecastLabel =
    forecastHour === 0 ? "ETA (+0h)" : `+${forecastHour}h`;

  return (
    <section className="map-section heatmap-section" aria-label="Weather Risk Heatmap">
      <div className="map-heading">
        <div>
          <span className="eyebrow">SELECTED ROUTE WEATHER</span>
          <h3>Weather Risk Heatmap</h3>
          <p>
            Backend checkpoint and segment risk at {forecastLabel}. Select a
            route or forecast hour to update this view.
          </p>
        </div>
        <div className="map-heading-actions">
          {selectedRoute && (
            <span className="map-selected-route">{selectedRoute.label}</span>
          )}
          <button
            type="button"
            className="heatmap-toggle"
            aria-pressed={heatmapEnabled}
            onClick={() => setHeatmapEnabled((enabled) => !enabled)}
          >
            {heatmapEnabled ? "Hide heatmap" : "Show heatmap"}
          </button>
        </div>
      </div>

      <div className="map-frame">
        <MapContainer
          center={initialCenter}
          zoom={5}
          scrollWheelZoom
          className="route-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapViewport route={selectedRoute} />
          {selectedRoute && (
            <>
              <CheckpointHeatmap
                route={selectedRoute}
                forecastHour={forecastHour}
                enabled={heatmapEnabled}
              />
              {getRouteLines(selectedRoute.geometry).map(
                (positions, lineIndex) => (
                  <Polyline
                    key={`${selectedRoute.route_id}-heatmap-route-${lineIndex}`}
                    positions={positions}
                    pathOptions={{
                      color: "#e5edf9",
                      weight: 3,
                      opacity: 0.72,
                    }}
                    interactive={false}
                  />
                )
              )}
            </>
          )}
        </MapContainer>
      </div>

      <div className="heatmap-legend" aria-label="Weather risk heatmap legend">
        <div className="heatmap-legend-heading">
          <span className="map-legend-title">Weather-risk heatmap</span>
          <span>
            {availableCheckpointCount > 0
              ? `${compactForecastLabel} · ${availableCheckpointCount} checkpoints with available weather`
              : `${compactForecastLabel} · No checkpoint weather available`}
          </span>
        </div>
        <div
          className="heatmap-gradient"
          role="img"
          aria-label="Risk gradient from green low to yellow moderate, orange high, red severe, and dark red no travel"
        />
        <div className="heatmap-gradient-labels" aria-hidden="true">
          <span>Low</span>
          <span>Moderate</span>
          <span>High</span>
          <span>Severe</span>
          <span>No Travel</span>
        </div>
        <span className="heatmap-unavailable-note">
          Unavailable weather is left uncolored, never shown as Low risk.
        </span>
      </div>
    </section>
  );
}

function RouteMap({ routes, selectedRouteId, onSelectRoute, forecastHour }) {
  return (
    <div className="route-maps-grid">
      <RouteOverviewMap
        routes={routes}
        selectedRouteId={selectedRouteId}
        onSelectRoute={onSelectRoute}
        forecastHour={forecastHour}
      />
      <WeatherRiskHeatmapMap
        routes={routes}
        selectedRouteId={selectedRouteId}
        forecastHour={forecastHour}
      />
    </div>
  );
}

export default RouteMap;
