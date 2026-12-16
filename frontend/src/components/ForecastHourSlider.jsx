function ForecastHourSlider({ value, onChange, unavailableCount }) {
  return (
    <section className="forecast-control" aria-label="Forecast hour control">
      <div className="forecast-control-heading">
        <div>
          <span className="eyebrow">HOURLY WEATHER</span>
          <h3>Checkpoint forecast window</h3>
          <p>
            Offsets are measured from each checkpoint&apos;s estimated arrival;
            ETA (+0h) is the baseline used for route ranking.
          </p>
        </div>
        <strong className="forecast-hour-badge">
          {value === 0 ? "ETA (+0h)" : `ETA +${value}h`}
        </strong>
      </div>

      <input
        className="forecast-range"
        type="range"
        min="0"
        max="48"
        step="1"
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-label="Forecast hour offset"
        aria-valuetext={`${value} hours after estimated checkpoint arrival`}
      />

      <div className="forecast-range-labels" aria-hidden="true">
        <span>ETA (+0h)</span>
        <span>+12h</span>
        <span>+24h</span>
        <span>+36h</span>
        <span>+48h</span>
      </div>

      {unavailableCount > 0 && (
        <p className="forecast-limitation" role="status">
          Forecast data is unavailable for {unavailableCount} checkpoint
          {unavailableCount === 1 ? "" : "s"} at this hour. Those map markers
          are shown as unavailable.
        </p>
      )}
    </section>
  );
}

export default ForecastHourSlider;
