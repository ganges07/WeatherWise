import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const chartSeries = [
  {
    key: "wind_speed_mph",
    label: "Wind speed",
    unit: "mph",
    color: "#75a0ff",
  },
  {
    key: "precipitation_inches",
    label: "Rainfall",
    unit: "in/hr",
    color: "#45c8d8",
  },
  {
    key: "snowfall_inches",
    label: "Snowfall",
    unit: "in/hr",
    color: "#bd9aff",
  },
];

const riskClasses = {
  Low: "risk-low",
  Moderate: "risk-moderate",
  High: "risk-high",
  Severe: "risk-severe",
  "No Travel": "risk-no-travel",
};

function forecastOffsetLabel(forecastHour) {
  return forecastHour === 0
    ? "ETA baseline (+0h)"
    : `+${forecastHour}h after ETA`;
}

function averageAtHour(checkpoints, forecastHour, field) {
  const values = checkpoints
    .map((checkpoint) => checkpoint.forecast_hourly?.[forecastHour])
    .filter((sample) => sample?.is_available)
    .map((sample) => sample[field])
    .filter(Number.isFinite);

  if (values.length === 0) return null;

  return values.reduce((total, value) => total + value, 0) / values.length;
}

function WeatherLineChart({ checkpoints, series, forecastHour }) {
  const data = Array.from({ length: 49 }, (_, hour) => ({
    hour,
    value: averageAtHour(checkpoints, hour, series.key),
  }));
  const selectedSample = data[forecastHour]?.value;

  return (
    <article className="weather-chart-card">
      <div className="weather-chart-card-heading">
        <div>
          <span>{series.label}</span>
          <strong>
            {Number.isFinite(selectedSample)
              ? `${selectedSample.toFixed(2)} ${series.unit}`
              : "Unavailable"}
          </strong>
        </div>
        <i style={{ backgroundColor: series.color }} />
      </div>

      <ResponsiveContainer width="100%" height={174}>
        <LineChart
          data={data}
          margin={{ top: 8, right: 12, bottom: 0, left: -18 }}
        >
          <CartesianGrid
            stroke="rgba(148, 163, 184, .12)"
            strokeDasharray="3 5"
            vertical={false}
          />
          <XAxis
            dataKey="hour"
            type="number"
            domain={[0, 48]}
            ticks={[0, 12, 24, 36, 48]}
            tickFormatter={(hour) => `+${hour}h`}
            tick={{ fill: "#8290a7", fontSize: 9 }}
            axisLine={{ stroke: "rgba(148, 163, 184, .2)" }}
            tickLine={false}
          />
          <YAxis
            width={40}
            tick={{ fill: "#8290a7", fontSize: 9 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            labelFormatter={(hour) =>
              hour === 0
                ? "ETA baseline (+0h)"
                : `+${hour}h after checkpoint ETA`
            }
            formatter={(value) => [
              Number.isFinite(value)
                ? `${Number(value).toFixed(2)} ${series.unit}`
                : "Unavailable",
              series.label,
            ]}
            contentStyle={{
              background: "#101b2c",
              border: "1px solid rgba(148, 163, 184, .2)",
              borderRadius: 8,
              color: "#e5edf9",
              fontSize: 11,
            }}
          />
          <ReferenceLine
            x={forecastHour}
            stroke="#e5edf9"
            strokeDasharray="4 4"
            strokeOpacity={0.65}
          />
          <Line
            dataKey="value"
            type="monotone"
            stroke={series.color}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, strokeWidth: 0 }}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </article>
  );
}

function WeatherCharts({ route, forecastHour }) {
  const checkpoints = route?.checkpoints || [];
  const hasForecast = checkpoints.some((checkpoint) =>
    checkpoint.forecast_hourly?.some((sample) => sample?.is_available)
  );

  return (
    <section className="weather-analytics" aria-label="Weather analytics">
      <div className="weather-analytics-heading">
        <div>
          <span className="eyebrow">LIVE ROUTE DATA</span>
          <h3>Weather along {route?.label || "selected route"}</h3>
          <p>
            Averages use available checkpoint forecasts only. The marker
            follows the shared forecast-hour control.
          </p>
        </div>
        <span className="weather-analytics-hour">
          {forecastOffsetLabel(forecastHour)}
        </span>
      </div>

      {!hasForecast ? (
        <div className="weather-analytics-empty" role="status">
          Forecast observations are unavailable for this route and period.
          No weather values are estimated or substituted.
        </div>
      ) : (
        <>
          <div className="weather-chart-grid">
            {chartSeries.map((series) => (
              <WeatherLineChart
                key={series.key}
                checkpoints={checkpoints}
                series={series}
                forecastHour={forecastHour}
              />
            ))}
          </div>

          <div className="checkpoint-timeline">
            <div className="checkpoint-timeline-heading">
              <div>
                <strong>Checkpoint risk timeline</strong>
                <span>At {forecastOffsetLabel(forecastHour)}</span>
              </div>
              <span>{checkpoints.length} checkpoints</span>
            </div>

            <div className="checkpoint-timeline-track">
              {checkpoints.map((checkpoint) => {
                const sample = checkpoint.forecast_hourly?.[forecastHour];
                const risk = sample?.is_available
                  ? sample.overall_risk
                  : "Unavailable";

                return (
                  <div
                    className="checkpoint-timeline-item"
                    key={checkpoint.checkpoint_id}
                    title={`Checkpoint #${checkpoint.checkpoint_id} · ${checkpoint.distance_from_start_miles} mi · ${risk}`}
                    role="img"
                    aria-label={`Checkpoint ${checkpoint.checkpoint_id}, ${checkpoint.distance_from_start_miles} miles, ${risk} risk`}
                  >
                    <span>#{checkpoint.checkpoint_id}</span>
                    <i
                      className={
                        riskClasses[risk] || "risk-unavailable"
                      }
                    />
                    <small>{checkpoint.distance_from_start_miles} mi</small>
                  </div>
                );
              })}
            </div>

            <div className="checkpoint-timeline-legend">
              {Object.entries(riskClasses).map(([risk, riskClass]) => (
                <span key={risk}>
                  <i className={riskClass} />
                  {risk}
                </span>
              ))}
              <span>
                <i className="risk-unavailable" />
                Unavailable
              </span>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

export default WeatherCharts;
