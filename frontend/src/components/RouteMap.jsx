import { useEffect } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";

const ROUTE_COLORS = ["#5b8cff", "#f0a94d", "#b58af5"];

const RISK_COLORS = {
  Low: "#35c99a",
  Moderate: "#e5b34f",
  High: "#ed874c",
  Severe: "#ef6478",
  "No Travel": "#b44de0",
};

function getRouteLines(geometry) {
  if (!geometry?.coordinates) return [];

  const lines =
    geometry.type === "LineString"
      ? [geometry.coordinates]
      : geometry.type === "MultiLineString"
        ? geometry.coordinates
        : [];

  return lines
    .filter((line) => Array.isArray(line) && line.length > 1)
    .map((line) => line.map(([longitude, latitude]) => [latitude, longitude]));
}

function getForecast(checkpoint, forecastHour) {
  const sample = checkpoint.forecast_hourly?.[forecastHour];
  if (sample) return sample;
  return forecastHour === 0 ? checkpoint : null;
}

function MapViewport({ routes }) {
  const map = useMap();

  useEffect(() => {
    const points = routes.flatMap((route) =>
      getRouteLines(route.geometry).flat()
    );
    if (points.length > 1) {
      map.fitBounds(points, { padding: [28, 28], maxZoom: 8 });
    }
  }, [map, routes]);

  return null;
}

function RouteMap({ routes, selectedRouteId, onSelectRoute, forecastHour }) {
  const selectedRoute = routes.find((route) => route.route_id === selectedRouteId);
  const orderedRoutes = [
    ...routes.filter((route) => route.route_id !== selectedRouteId),
    ...(selectedRoute ? [selectedRoute] : []),
  ];
  const selectedIndex = routes.findIndex(
    (route) => route.route_id === selectedRouteId
  );
  const selectedColor = ROUTE_COLORS[selectedIndex % ROUTE_COLORS.length];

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
          center={[20.5937, 78.9629]}
          zoom={5}
          scrollWheelZoom
          className="route-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapViewport routes={routes} />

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
            const positions = segment.coordinates.map(
              ([longitude, latitude]) => [latitude, longitude]
            );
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

export default RouteMap;
