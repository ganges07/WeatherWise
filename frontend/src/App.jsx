
import { lazy, Suspense, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownUp,
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  CheckCircle2,
  Cloud,
  CloudRain,
  LoaderCircle,
  MapPin,
  Navigation,
  Route,
  ShieldCheck,
  Sparkles,
  Truck,
  Weight,
  Wind,
  XCircle,
} from "lucide-react";

import ForecastHourSlider from "./components/ForecastHourSlider";
import RouteComparison from "./components/RouteComparison";
import RouteMap from "./components/RouteMap";
import {
  checkBackendHealth,
  generateRoutes,
} from "./services/api";

const WeatherCharts = lazy(() => import("./components/WeatherCharts"));

const features = [
  {
    icon: Route,
    title: "Intelligent routing",
    description: "Compare alternative truck routes and travel durations.",
  },
  {
    icon: CloudRain,
    title: "Weather intelligence",
    description: "Monitor forecast conditions along your journey.",
  },
  {
    icon: ShieldCheck,
    title: "Risk assessment",
    description: "Evaluate weather exposure and truck load restrictions.",
  },
  {
    icon: Activity,
    title: "Route monitoring",
    description: "Review checkpoint conditions and estimated arrival times.",
  },
];

const pipeline = [
  "Route generation",
  "Weather forecasting",
  "Checkpoint risk analysis",
  "Safest route recommendation",
];

const initialDepartureDate = new Date();
initialDepartureDate.setMinutes(
  initialDepartureDate.getMinutes() -
    initialDepartureDate.getTimezoneOffset()
);
const DEFAULT_DEPARTURE_TIME = initialDepartureDate
  .toISOString()
  .slice(0, 16);

function App() {
  const [activeSection, setActiveSection] = useState(() =>
    window.location.hash === "#weather-monitoring"
      ? "weather-monitoring"
      : "route-planner"
  );
  const [backend, setBackend] = useState({
    loading: true,
    connected: false,
    message: "",
  });

  const [form, setForm] = useState({
    origin: "Coimbatore, Tamil Nadu, India",
    destination: "Chennai, Tamil Nadu, India",
    departure_time: DEFAULT_DEPARTURE_TIME,
    load_weight: "25000",
    checkpoint_interval: "25",
  });

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [selectedRouteId, setSelectedRouteId] = useState("");
  const [forecastHour, setForecastHour] = useState(0);

  useEffect(() => {
    let active = true;

    const verifyBackend = async () => {
      try {
        const data = await checkBackendHealth();

        if (active) {
          setBackend({
            loading: false,
            connected: data.success,
            message: data.message,
          });
        }
      } catch {
        if (active) {
          setBackend({
            loading: false,
            connected: false,
            message: "Unable to connect to the backend server.",
          });
        }
      }
    };

    verifyBackend();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const updateActiveSection = () => {
      setActiveSection(
        window.location.hash === "#weather-monitoring"
          ? "weather-monitoring"
          : "route-planner"
      );
    };

    window.addEventListener("hashchange", updateActiveSection);
    return () => window.removeEventListener("hashchange", updateActiveSection);
  }, []);

  const updateField = (event) => {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  };

  const swapLocations = () => {
    setForm((previous) => ({
      ...previous,
      origin: previous.destination,
      destination: previous.origin,
    }));
  };

  const handleGenerateRoutes = async (event) => {
    event.preventDefault();

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await generateRoutes({
        origin: form.origin.trim(),
        destination: form.destination.trim(),
        departure_time: form.departure_time,
        departure_timezone:
          Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        load_weight: Number(form.load_weight),
        checkpoint_interval: Number(form.checkpoint_interval),
      });

      setResult(response);
      setSelectedRouteId(
        response.recommendation?.recommended_route_id ||
          response.routes?.[0]?.route_id ||
          ""
      );
      setForecastHour(0);
    } catch (err) {
      setError(
        err.response?.data?.message ||
          err.message ||
          "Unable to generate routes. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const recommendedRoute = result?.routes?.find(
    (route) =>
      route.route_id === result.recommendation.recommended_route_id
  );
  const selectedRoute =
    result?.routes?.find((route) => route.route_id === selectedRouteId) ||
    result?.routes?.[0];
  const unavailableForecastCount =
    selectedRoute?.checkpoints.filter(
      (checkpoint) =>
        !checkpoint.forecast_hourly?.[forecastHour]?.is_available
    ).length || 0;
  const enteredLoadWeight = Number(form.load_weight);
  const activeLoadRules = [
    ...(Number.isFinite(enteredLoadWeight) && enteredLoadWeight > 30000
      ? [">30,000 lb rule active: 45–54 mph = No Travel"]
      : []),
    ...(Number.isFinite(enteredLoadWeight) && enteredLoadWeight > 40000
      ? [">40,000 lb rule active: 35–44 mph = Severe"]
      : []),
  ];

  const totalCheckpoints =
    result?.routes?.reduce(
      (total, route) => total + route.checkpoints.length,
      0
    ) || 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Truck size={22} />
          </div>
          <div className="brand-copy">
            <h2>WeatherWise</h2>
            <span>INTELLIGENT LOGISTICS</span>
          </div>
        </div>

        <div className="sidebar-label">WORKSPACE</div>

        <nav className="sidebar-nav">
          <a
            className={`nav-item ${
              activeSection === "route-planner" ? "active" : ""
            }`}
            href="#route-planner"
            aria-current={activeSection === "route-planner" ? "page" : undefined}
          >
            <Route size={18} />
            <span>Route Planner</span>
            <span className="nav-active-indicator" />
          </a>

          <a
            className={`nav-item ${
              activeSection === "weather-monitoring" ? "active" : ""
            }`}
            href="#weather-monitoring"
            aria-current={
              activeSection === "weather-monitoring" ? "page" : undefined
            }
          >
            <Cloud size={18} />
            <span>Weather Insights</span>
          </a>
        </nav>

        <div className="sidebar-note">
          <div className="sidebar-note-icon">
            <ShieldCheck size={19} />
          </div>
          <strong>Safety comes first.</strong>
          <p>
            Make informed transportation decisions with weather-aware
            route analysis.
          </p>
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-system">
            <span
              className={`status-dot ${
                backend.connected ? "is-online" : "is-offline"
              }`}
            />
            <div>
              <strong>System status</strong>
              <span>
                {backend.loading
                  ? "Checking connection"
                  : backend.connected
                    ? "All services operational"
                    : "Backend unavailable"}
              </span>
            </div>
          </div>

          <div className="sidebar-version">
            <span>WeatherWise</span>
            <span>v1.0.0</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span>{" "}
            <strong>
              {activeSection === "weather-monitoring"
                ? "Weather Insights"
                : "Route Planner"}
            </strong>
          </div>

          <div className="topbar-right">
            <div className="environment-tag">
              <span className="environment-dot" />
              {import.meta.env.MODE === "development"
                ? "LOCAL DEVELOPMENT"
                : "PRODUCTION"}
            </div>
            <div className="avatar">GW</div>
          </div>
        </header>

        <nav className="mobile-nav" aria-label="Workspace sections">
          <a
            className={`nav-item ${
              activeSection === "route-planner" ? "active" : ""
            }`}
            href="#route-planner"
            aria-current={activeSection === "route-planner" ? "page" : undefined}
          >
            <Route size={16} />
            <span>Route Planner</span>
          </a>
          <a
            className={`nav-item ${
              activeSection === "weather-monitoring" ? "active" : ""
            }`}
            href="#weather-monitoring"
            aria-current={
              activeSection === "weather-monitoring" ? "page" : undefined
            }
          >
            <Cloud size={16} />
            <span>Weather Insights</span>
          </a>
        </nav>

        <div className="dashboard">
          <section className="page-heading">
            <div>
              <div className="eyebrow">WEATHER-AWARE TRANSPORTATION</div>
              <h1>Plan your next journey.</h1>
              <p>
                Analyze truck routes, anticipate weather conditions
                and make safer transportation decisions.
              </p>
            </div>

            <div className="heading-illustration">
              <div className="heading-illustration-glow" />
              <Truck size={58} strokeWidth={1.15} />
              <span>SMART ROUTE INTELLIGENCE</span>
            </div>
          </section>

          <section
            className={`service-banner ${
              backend.loading
                ? "service-checking"
                : backend.connected
                  ? "service-online"
                  : "service-offline"
            }`}
            aria-label="Backend connectivity"
            aria-live="polite"
          >
            <div className="service-banner-left">
              <div className="service-icon">
                {backend.loading ? (
                  <LoaderCircle className="spin" size={21} />
                ) : backend.connected ? (
                  <CheckCircle2 size={21} />
                ) : (
                  <XCircle size={21} />
                )}
              </div>

              <div>
                <span className="service-label">BACKEND CONNECTIVITY</span>
                <strong>
                  {backend.loading
                    ? "Connecting to WeatherWise services"
                    : backend.connected
                      ? "WeatherWise services operational"
                      : "Backend connection failed"}
                </strong>
                <p>{backend.message || "Checking API availability..."}</p>
              </div>
            </div>

            <div className="service-status">
              <span
                className={`status-dot ${
                  backend.loading
                    ? ""
                    : backend.connected
                      ? "is-online"
                      : "is-offline"
                }`}
              />
              {backend.loading
                ? "CHECKING"
                : backend.connected
                  ? "ONLINE"
                  : "OFFLINE"}
            </div>
          </section>

          <section className="planner-section" id="route-planner">
            <div className="section-title-row">
              <div>
                <span className="eyebrow">01 / JOURNEY SETUP</span>
                <h2>Configure your route</h2>
                <p>Enter your trip details to begin weather-aware analysis.</p>
              </div>
              <div className="section-icon">
                <Navigation size={19} />
              </div>
            </div>

            <div className="planner-layout">
              <form className="planner-card" onSubmit={handleGenerateRoutes}>
                <div className="card-heading">
                  <div className="card-heading-icon">
                    <MapPin size={18} />
                  </div>
                  <div>
                    <h3>Journey details</h3>
                    <p>Where is your truck travelling?</p>
                  </div>
                </div>

                <div className="location-fields">
                  <div className="field-group">
                    <label htmlFor="origin">Starting location</label>
                    <div className="field-with-icon">
                      <span className="location-marker origin-marker" />
                      <input
                        id="origin"
                        name="origin"
                        value={form.origin}
                        onChange={updateField}
                        placeholder="Enter starting location"
                        required
                      />
                    </div>
                  </div>

                  <div className="swap-row">
                    <span />
                    <button
                      type="button"
                      className="swap-button"
                      onClick={swapLocations}
                      aria-label="Swap origin and destination"
                      title="Swap locations"
                    >
                      <ArrowDownUp size={15} />
                    </button>
                  </div>

                  <div className="field-group">
                    <label htmlFor="destination">Destination</label>
                    <div className="field-with-icon">
                      <span className="location-marker destination-marker" />
                      <input
                        id="destination"
                        name="destination"
                        value={form.destination}
                        onChange={updateField}
                        placeholder="Enter destination"
                        required
                      />
                    </div>
                  </div>
                </div>

                <div className="form-divider" />

                <div className="card-heading compact-heading">
                  <div className="card-heading-icon">
                    <Truck size={18} />
                  </div>
                  <div>
                    <h3>Truck configuration</h3>
                    <p>Set load and weather sampling preferences.</p>
                  </div>
                </div>

                <div className="form-grid">
                  <div className="field-group">
                    <label htmlFor="load_weight">Load weight (lbs)</label>
                    <div className="field-with-icon">
                      <Weight size={16} />
                      <input
                        id="load_weight"
                        name="load_weight"
                        type="number"
                        min="1"
                        step="1"
                        value={form.load_weight}
                        onChange={updateField}
                        required
                      />
                    </div>
                  </div>

                  <div className="field-group">
                    <span
                      className="field-group-label"
                      id="checkpoint_interval_label"
                    >
                      Checkpoint interval
                    </span>
                    <div
                      className="checkpoint-interval-control"
                      role="group"
                      aria-labelledby="checkpoint_interval_label"
                    >
                      {["10", "25", "50"].map((interval) => (
                        <button
                          key={interval}
                          type="button"
                          className="checkpoint-interval-option"
                          aria-pressed={form.checkpoint_interval === interval}
                          onClick={() =>
                            setForm((previous) => ({
                              ...previous,
                              checkpoint_interval: interval,
                            }))
                          }
                        >
                          {interval} miles
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {activeLoadRules.length > 0 && (
                  <div
                    className="load-rule-indicators planner-load-rules"
                    role="status"
                    aria-label="Active load-based weather rules"
                  >
                    {activeLoadRules.map((rule) => (
                      <span className="load-rule-pill" key={rule}>
                        <ShieldCheck size={13} />
                        {rule}
                      </span>
                    ))}
                  </div>
                )}

                <div className="form-divider" />

                <div className="card-heading compact-heading">
                  <div className="card-heading-icon">
                    <CalendarDays size={18} />
                  </div>
                  <div>
                    <h3>Departure schedule</h3>
                    <p>Choose when the journey is expected to begin.</p>
                  </div>
                </div>

                <div className="field-group">
                  <label htmlFor="departure_time">Departure date and time</label>
                  <div className="field-with-icon">
                    <CalendarDays size={16} />
                    <input
                      id="departure_time"
                      name="departure_time"
                      type="datetime-local"
                      value={form.departure_time}
                      onChange={updateField}
                      required
                    />
                  </div>
                </div>

                {error && (
                  <div className="error-panel">
                    <AlertTriangle size={18} />
                    <div>
                      <strong>Route analysis failed</strong>
                      <p>{error}</p>
                    </div>
                  </div>
                )}

                <button
                  className="generate-button"
                  type="submit"
                  disabled={loading || !backend.connected}
                >
                  {loading ? (
                    <>
                      <LoaderCircle className="spin" size={18} />
                      Analyzing your journey...
                    </>
                  ) : (
                    <>
                      <Sparkles size={17} />
                      Generate weather-aware routes
                      <ArrowRight size={17} />
                    </>
                  )}
                </button>

                {!backend.connected && (
                  <p className="form-hint">
                    Backend connection is required before route analysis.
                  </p>
                )}
              </form>

              <aside className="planner-aside">
                <div className="safety-card">
                  <div className="safety-card-top">
                    <div className="safety-icon">
                      <ShieldCheck size={24} />
                    </div>
                    <span>SAFETY FIRST</span>
                  </div>

                  <h3>Every mile matters.</h3>
                  <p>
                    WeatherWise evaluates wind, rainfall, snowfall and
                    truck load restrictions along your journey.
                  </p>

                  <div className="safety-divider" />

                  <div className="safety-factor">
                    <Wind size={16} />
                    <span>Wind conditions</span>
                  </div>
                  <div className="safety-factor">
                    <CloudRain size={16} />
                    <span>Rainfall and snowfall</span>
                  </div>
                  <div className="safety-factor">
                    <Truck size={16} />
                    <span>Load-based restrictions</span>
                  </div>
                </div>

                <div className="pipeline-card">
                  <div className="pipeline-heading">
                    <div>
                      <span className="eyebrow">HOW IT WORKS</span>
                      <h3>Analysis pipeline</h3>
                    </div>
                    <Activity size={18} />
                  </div>

                  <div className="pipeline-list">
                    {pipeline.map((item, index) => (
                      <div className="pipeline-item" key={item}>
                        <span className="pipeline-number">
                          0{index + 1}
                        </span>
                        <strong>{item}</strong>
                        <CheckCircle2 size={15} />
                      </div>
                    ))}
                  </div>
                </div>
              </aside>
            </div>
          </section>

          {loading && (
            <div className="loading-panel" id="weather-monitoring">
              <div className="loading-spinner">
                <LoaderCircle className="spin" size={25} />
              </div>
              <div>
                <strong>Analyzing your journey</strong>
                <p>
                  Generating alternative routes and checking weather at
                  every checkpoint. This may take a little time.
                </p>
                <div className="loading-skeleton" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            </div>
          )}

          {result && (
            <section className="results-section" id="weather-monitoring">
              <div className="section-title-row results-title-row">
                <div>
                  <span className="eyebrow">02 / ANALYSIS COMPLETE</span>
                  <h2>Route intelligence report</h2>
                  <p>
                    {result.origin.formatted} <ArrowRight size={14} />{" "}
                    {result.destination.formatted}
                  </p>
                </div>

                <div className="report-count">
                  <strong>{result.route_count}</strong>
                  <span>ROUTES ANALYZED</span>
                </div>
              </div>

              <div className="summary-grid">
                <div className="summary-card summary-primary">
                  <div className="summary-card-icon">
                    <Route size={19} />
                  </div>
                  <span>ROUTES GENERATED</span>
                  <strong>{result.route_count}</strong>
                  <small>Alternative journeys</small>
                </div>

                <div className="summary-card">
                  <div className="summary-card-icon">
                    <MapPin size={19} />
                  </div>
                  <span>CHECKPOINTS</span>
                  <strong>{totalCheckpoints}</strong>
                  <small>Across all routes</small>
                </div>

                <div className="summary-card">
                  <div className="summary-card-icon">
                    <Weight size={19} />
                  </div>
                  <span>TRUCK LOAD</span>
                  <strong>{Number(result.load_weight).toLocaleString()}</strong>
                  <small>lbs configured</small>
                </div>

                <div
                  className={`summary-card summary-recommended ${
                    recommendedRoute ? "" : "summary-no-recommendation"
                  }`}
                >
                  <div className="summary-card-icon">
                    <ShieldCheck size={19} />
                  </div>
                  <span>RECOMMENDED ROUTE</span>
                  <strong className="summary-route-name">
                    {recommendedRoute?.label || "No safe route"}
                  </strong>
                  <small>Based on planned ETA forecast</small>
                </div>
              </div>

              {recommendedRoute ? (
                <div className="recommendation-panel">
                  <div className="recommendation-icon">
                    <ShieldCheck size={25} />
                  </div>

                  <div className="recommendation-copy">
                    <span>SAFEST AVAILABLE ROUTE</span>
                    <h3>{recommendedRoute.label}</h3>
                    <p>{result.recommendation.message}</p>
                    <small>
                      Recommendation and route ranking use planned ETA
                      forecasts (+0h). The slider explores later forecast
                      offsets.
                    </small>
                  </div>

                  <div className="recommendation-distance">
                    <strong>
                      {Number(
                        recommendedRoute.distance_miles ??
                          recommendedRoute.risk_analysis.total_distance_miles
                      ).toFixed(1)}
                    </strong>
                    <span>miles</span>
                  </div>

                  <div className="recommended-tag">
                    <CheckCircle2 size={14} />
                    RECOMMENDED
                  </div>
                </div>
              ) : (
                <div className="error-panel no-safe-route">
                  <AlertTriangle size={20} />
                  <div>
                    <strong>No safe route available</strong>
                    <p>{result.recommendation.message}</p>
                  </div>
                </div>
              )}

              {activeLoadRules.length > 0 && (
                <div
                  className="load-rule-indicators"
                  role="status"
                  aria-label="Active load-based weather rules"
                >
                  {activeLoadRules.map((rule) => (
                    <span className="load-rule-pill" key={rule}>
                      {rule}
                    </span>
                  ))}
                </div>
              )}

              <ForecastHourSlider
                value={forecastHour}
                onChange={setForecastHour}
                unavailableCount={unavailableForecastCount}
              />

              <RouteMap
                routes={result.routes}
                selectedRouteId={selectedRoute?.route_id || ""}
                onSelectRoute={setSelectedRouteId}
                forecastHour={forecastHour}
              />

              <Suspense
                fallback={
                  <div className="weather-analytics-empty" role="status">
                    <LoaderCircle className="spin" size={16} />
                    <span>Loading route forecast charts...</span>
                    <div className="chart-loading-skeleton" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </div>
                  </div>
                }
              >
                <WeatherCharts
                  route={selectedRoute}
                  forecastHour={forecastHour}
                />
              </Suspense>

              <RouteComparison
                result={result}
                selectedRoute={selectedRoute}
                onSelectRoute={setSelectedRouteId}
                forecastHour={forecastHour}
              />
            </section>
          )}

          {!result && !loading && (
            <section className="empty-results" id="weather-monitoring">
              <div className="empty-results-icon">
                <Navigation size={23} />
              </div>
              <div>
                <span className="eyebrow">YOUR NEXT JOURNEY</span>
                <h3>Your route intelligence starts here.</h3>
                <p>
                  Configure your trip above to compare routes, review
                  weather conditions and identify safer travel options.
                </p>
              </div>
              <ArrowUpRight size={19} className="empty-arrow" />
            </section>
          )}

          <section className="capabilities-section">
            <div className="section-title-row">
              <div>
                <span className="eyebrow">PLATFORM CAPABILITIES</span>
                <h2>Built for safer transportation</h2>
                <p>Intelligence at every stage of your journey.</p>
              </div>
            </div>

            <div className="feature-grid">
              {features.map((feature) => {
                const Icon = feature.icon;

                return (
                  <article className="feature-card" key={feature.title}>
                    <div className="feature-icon">
                      <Icon size={20} />
                    </div>
                    <h3>{feature.title}</h3>
                    <p>{feature.description}</p>
                    <span className="feature-status">
                      <CheckCircle2 size={13} />
                      Integrated
                    </span>
                  </article>
                );
              })}
            </div>
          </section>

          <footer className="dashboard-footer">
            <span>
              © 2026 WeatherWise. Intelligent routing for safer journeys.
            </span>
            <span>React · Django · Geoapify · WeatherAPI</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;
