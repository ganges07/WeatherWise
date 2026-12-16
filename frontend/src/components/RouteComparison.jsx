import {
  CheckCircle2,
  ChevronDown,
  Clock3,
  Gauge,
  MapPin,
  Route,
} from "lucide-react";

function formatDuration(seconds) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

function formatTime(value) {
  if (!value) return "—";

  return new Date(value).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDateTime(value) {
  if (!value) return "Unavailable";

  return new Date(value).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function riskClass(risk) {
  const classes = {
    Low: "risk-low",
    Moderate: "risk-moderate",
    High: "risk-high",
    Severe: "risk-severe",
    "No Travel": "risk-no-travel",
  };

  return classes[risk] || "risk-unavailable";
}

function forecastOffsetLabel(forecastHour) {
  return forecastHour === 0
    ? "ETA baseline (+0h)"
    : `+${forecastHour}h after ETA`;
}

function RouteComparison({
  result,
  selectedRoute,
  onSelectRoute,
  forecastHour,
}) {
  return (
    <>
      <div className="route-comparison-heading">
        <div>
          <span className="eyebrow">03 / ALTERNATIVES</span>
          <h3>Compare available routes</h3>
        </div>
        <span className="comparison-note">
          Recommendation ranked by safety and travel time at ETA (+0h)
        </span>
      </div>

      <div className="route-results-grid">
        {result.routes.map((route) => {
          const analysis = route.risk_analysis;
          const selectedForecast =
            analysis.forecast_hourly?.[forecastHour] ||
            (forecastHour === 0 ? analysis : null);
          const forecastUnavailable =
            !selectedForecast || !selectedForecast.is_available;
          const isNoTravel =
            !forecastUnavailable && selectedForecast.is_no_travel;
          const isRecommended =
            route.route_id === result.recommendation.recommended_route_id;

          return (
            <article
              className={`route-result-card ${
                isRecommended ? "recommended-route" : ""
              } ${
                route.route_id === selectedRoute?.route_id
                  ? "selected-route"
                  : ""
              }`}
              key={route.route_id}
              role="button"
              tabIndex={0}
              aria-pressed={route.route_id === selectedRoute?.route_id}
              onClick={() => onSelectRoute(route.route_id)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelectRoute(route.route_id);
                }
              }}
            >
              <div className="route-card-top">
                <div>
                  <span className="route-number">
                    {isRecommended
                      ? "BEST MATCH"
                      : `OPTION ${route.route_id.split("_")[1]}`}
                  </span>
                  <h3>{route.label}</h3>
                </div>

                {isRecommended && !isNoTravel && !forecastUnavailable ? (
                  <span className="route-status recommended-status">
                    <CheckCircle2 size={13} />
                    Recommended
                  </span>
                ) : (
                  <span
                    className={`route-status ${
                      forecastUnavailable || isNoTravel ? "unsafe" : "safe"
                    }`}
                  >
                    {forecastUnavailable
                      ? "FORECAST UNAVAILABLE"
                      : isNoTravel
                        ? "NO TRAVEL"
                        : "SAFE TO EVALUATE"}
                  </span>
                )}
              </div>

              <div className="route-metrics">
                <div className="route-metric">
                  <MapPin size={16} />
                  <strong>
                    {Number(
                      route.distance_miles ?? analysis.total_distance_miles
                    ).toFixed(1)}
                  </strong>
                  <span>Distance (mi)</span>
                </div>

                <div className="route-metric">
                  <Clock3 size={16} />
                  <strong>{formatDuration(route.duration_seconds)}</strong>
                  <span>Est. duration</span>
                </div>

                <div className="route-metric">
                  <Gauge size={16} />
                  <strong>
                    {forecastUnavailable
                      ? "—"
                      : `${selectedForecast.average_risk_score}/5`}
                  </strong>
                  <span>Risk at {forecastOffsetLabel(forecastHour)}</span>
                </div>
              </div>

              <div className="risk-breakdown">
                <div className="risk-breakdown-heading">
                  <h4>Estimated risk distribution</h4>
                  <span>At {forecastOffsetLabel(forecastHour)}</span>
                </div>

                {forecastUnavailable ? (
                  <p className="risk-unavailable-note">
                    Complete route risk is unavailable for this forecast hour.
                  </p>
                ) : (
                  Object.entries(selectedForecast.risk_miles).map(
                    ([risk, miles]) => {
                      const percentage =
                        selectedForecast.total_distance_miles > 0
                          ? (miles / selectedForecast.total_distance_miles) *
                            100
                          : 0;

                      return (
                        <div className="risk-row" key={risk}>
                          <div className="risk-row-label">
                            <span
                              className={`risk-indicator ${riskClass(risk)}`}
                            />
                            <span>{risk}</span>
                          </div>

                          <div className="risk-bar-track">
                            <div
                              className={`risk-bar-fill ${riskClass(risk)}`}
                              style={{ width: `${percentage}%` }}
                            />
                          </div>

                          <strong>{miles} mi</strong>
                        </div>
                      );
                    }
                  )
                )}
              </div>

              <div className="route-card-footer">
                <span>
                  <MapPin size={14} />
                  {route.checkpoints.length} checkpoints
                </span>
                <span>
                  {forecastUnavailable
                    ? "Forecast unavailable"
                    : isNoTravel
                      ? "Unsafe conditions detected"
                      : "Analysis complete"}
                </span>
              </div>

              {route.legs?.some((leg) => leg.steps?.length > 0) && (
                <details
                  className="route-directions"
                  onClick={(event) => event.stopPropagation()}
                >
                  <summary>
                    Route directions (
                    {route.legs.reduce(
                      (total, leg) => total + (leg.steps?.length || 0),
                      0
                    )}{" "}
                    steps)
                  </summary>
                  <p className="route-directions-note">
                    {route.legs.some((leg) =>
                      leg.steps?.some((step) => step.road_name)
                    )
                      ? "Road names are shown where Geoapify provides them."
                      : "Geoapify returned turn instructions but no road-name fields for this route."}
                  </p>
                  <ol>
                    {route.legs.flatMap((leg) => leg.steps || []).map(
                      (step, index) => (
                        <li key={`${route.route_id}-step-${index}`}>
                          <span>
                            {step.instruction}
                            {step.road_name && ` · ${step.road_name}`}
                          </span>
                          {Number.isFinite(step.distance_miles) && (
                            <small>{step.distance_miles.toFixed(1)} mi</small>
                          )}
                        </li>
                      )
                    )}
                  </ol>
                </details>
              )}
            </article>
          );
        })}
      </div>

      <div className="checkpoint-section">
        <div className="checkpoint-heading">
          <div>
            <span className="eyebrow">04 / WEATHER MONITORING</span>
            <h3>Checkpoint observations</h3>
            <p>
              Weather at each planned ETA and selected offset (
              {forecastOffsetLabel(forecastHour)}).
            </p>
          </div>

          <span className="interval-tag">
            EVERY {result.checkpoint_interval_miles} MILES
          </span>
        </div>

        {result.routes.map((route) => {
          const selectedRisk = route.risk_analysis.forecast_hourly?.[forecastHour];
          const routeUnavailable =
            !selectedRisk || !selectedRisk.is_available;
          const routeUnsafe =
            !routeUnavailable && selectedRisk.is_no_travel;

          return (
            <details className="checkpoint-route" key={route.route_id}>
              <summary>
                <div className="checkpoint-route-name">
                  <div className="checkpoint-route-icon">
                    <Route size={16} />
                  </div>
                  <div>
                    <strong>{route.label}</strong>
                    <span>
                      {route.checkpoints.length} weather observations
                    </span>
                  </div>
                </div>

                <div className="checkpoint-summary-right">
                  <span
                    className={`route-status ${
                      routeUnavailable || routeUnsafe ? "unsafe" : "safe"
                    }`}
                  >
                    {routeUnavailable
                      ? "FORECAST UNAVAILABLE"
                      : routeUnsafe
                        ? "NO TRAVEL"
                        : "SAFE TO EVALUATE"}
                  </span>
                  <ChevronDown size={17} />
                </div>
              </summary>

              <div className="table-scroll">
                <table className="checkpoint-table">
                  <thead>
                    <tr>
                      <th>Checkpoint</th>
                      <th>Distance</th>
                      <th>ETA</th>
                      <th>Forecast time</th>
                      <th>Wind</th>
                      <th>Rain (in/hr)</th>
                      <th>Snow (in/hr)</th>
                      <th>Overall risk</th>
                    </tr>
                  </thead>

                  <tbody>
                    {route.checkpoints.map((checkpoint) => {
                      const forecast =
                        checkpoint.forecast_hourly?.[forecastHour] ||
                        (forecastHour === 0 ? checkpoint : null);
                      const hasForecast = Boolean(
                        forecast?.is_available ?? forecast
                      );

                      return (
                        <tr key={checkpoint.checkpoint_id}>
                          <td>
                            <strong>#{checkpoint.checkpoint_id}</strong>
                          </td>
                          <td>{checkpoint.distance_from_start_miles} mi</td>
                          <td>{formatTime(checkpoint.estimated_arrival)}</td>
                          <td>
                            {hasForecast
                              ? formatDateTime(forecast.forecast_time)
                              : "Unavailable"}
                          </td>
                          <td>
                            {hasForecast
                              ? `${forecast.wind_speed_mph} mph`
                              : "Unavailable"}
                          </td>
                          <td>
                            {hasForecast
                              ? `${forecast.precipitation_inches} in/hr`
                              : "Unavailable"}
                          </td>
                          <td>
                            {hasForecast
                              ? `${forecast.snowfall_inches} in/hr`
                              : "Unavailable"}
                          </td>
                          <td>
                            {hasForecast ? (
                              <span
                                className={`risk-pill ${riskClass(
                                  forecast.overall_risk
                                )}`}
                              >
                                {forecast.overall_risk}
                              </span>
                            ) : (
                              <span className="risk-pill risk-unavailable">
                                Unavailable
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </details>
          );
        })}

        <p className="risk-estimate-note">
          Risk miles are estimates between sampled checkpoints. Each segment
          uses the higher risk at its two endpoints; they are not continuous
          road-level weather measurements.
        </p>
      </div>
    </>
  );
}

export default RouteComparison;
