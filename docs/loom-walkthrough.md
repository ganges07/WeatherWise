# WeatherWise application walkthrough (about 9 minutes)

## 0:00–0:45 — Problem and project goal

**Show:** The WeatherWise route-planner page and its service status.

**Say:** “WeatherWise helps compare truck routes using provider distance and
duration, checkpoint weather forecasts, and load-sensitive risk rules. It
surfaces estimated hazardous sections and a route recommendation; it does not
replace a driver's judgment or official road advisories.”

## 0:45–1:30 — Architecture and data flow

**Show:** The system architecture section in the README, then the running
dashboard.

**Say:** “The React and Vite frontend sends JSON requests through Axios to the
Django REST Framework API. Django geocodes and routes with Geoapify, samples
WeatherAPI forecast data, and returns route geometry and risk analysis. React
Leaflet renders the returned geometry over OpenStreetMap tiles, and Recharts
visualizes the selected route's available forecast samples. Provider keys stay
in the backend environment.”

## 1:30–2:15 — Enter trip details

**Show:** Origin, destination, departure date/time, load, and checkpoint
interval inputs.

**Say:** “The form sends `origin`, `destination`, `departure_time`,
`departure_timezone`, `load_weight`, and `checkpoint_interval`. The departure
is a local timezone-naive timestamp paired with an IANA timezone. The API also
accepts `departure_datetime` when `departure_time` is absent. Load must be
positive; the supported checkpoint intervals are 10, 25, and 50 miles. More
specific addresses help Geoapify resolve locations.”

## 2:15–3:00 — Generate three route alternatives

**Show:** Submit the route form and compare the three route cards.

**Say:** “The backend tries Geoapify truck-route preferences and keeps distinct
returned geometries. It stops after three alternatives; it does not duplicate
a route to fill the comparison. If Geoapify cannot provide three distinct
routes, the API reports that limitation. Cards show provider distance and
duration, calculated risk distribution, and turn instructions when supplied
by Geoapify.”

## 3:00–3:50 — Checkpoint placement and forecast requests

**Show:** The checkpoint count, interval label, and checkpoint observations.

**Say:** “Checkpoints include the start and destination and are placed at the
selected mileage interval along the actual GeoJSON route geometry. Their
arrival times are estimates based on progress along the provider's distance
and duration. The backend combines checkpoints from all three routes,
normalizes and deduplicates matching coordinates, then requests forecasts for
unique coordinates with up to five requests in flight.”

## 3:50–4:35 — WeatherAPI integration and cache

**Show:** A checkpoint row or map popup with wind, rain, snow, and forecast
time.

**Say:** “For each unique coordinate, the backend calls WeatherAPI's
`forecast.json` endpoint for a three-day forecast. It reads hourly wind in
miles per hour, precipitation in inches, and snowfall in centimetres, which is
converted to inches for risk calculations. For each checkpoint ETA and
hourly offset, the nearest forecast hour is used only when it is within
30 minutes; otherwise the sample is marked unavailable.”

**Continue:** “The forecast response is cached through Django's cache
framework for 30 minutes using a key derived from the normalized coordinate.
Duplicate route coordinates and retries can reuse cached data. The repository
does not configure a shared cache backend, so Django's local-memory cache is
the default.”

## 4:35–5:25 — Interactive Leaflet map

**Show:** The normal route map with all route geometries, route legend,
selected-route overlay, and a checkpoint popup; then the separate "Weather Risk
Heatmap" map with its toggle and legend.

**Say:** “The map draws the actual Geoapify GeoJSON geometries in distinct
colors. Selecting a route from the map legend or a comparison card synchronizes
the selected route. Checkpoint markers show ETA, selected forecast time,
available weather readings, and risk. The separate heatmap map follows the
selected route and uses actual backend checkpoint and segment risk data.
Green through dark red indicates increasing risk. Unavailable weather remains
uncolored rather than being treated as Low.”

## 5:25–6:20 — Forecast slider, charts, and risk timeline

**Show:** Move the shared slider from ETA to +12h or +24h; show the charts,
checkpoint timeline, and separate heatmap map updating; toggle the heatmap
overlay off and on.

**Say:** “The slider ranges from +0h to +48h after each checkpoint's estimated
arrival time. It updates displayed checkpoint and segment samples, the route
risk comparison, and the charts. The wind, rainfall, and snowfall charts
aggregate only available checkpoint samples for each offset; unavailable
observations are not filled with estimated weather. The checkpoint risk
timeline and geographical heatmap show available risk classifications at the
selected offset, leaving unavailable locations uncolored.”

**Continue:** “The recommendation remains based on the planned ETA samples;
the slider is for exploring later forecast hours and does not rerun route
ranking.”

## 6:20–7:30 — Risk thresholds and load rules

**Show:** Route risk distribution and, if useful, the threshold table in the
README.

**Say:** “Wind is Low below 25 mph, Moderate from 25 to under 35, High from 35
to under 45, Severe from 45 to under 55, and No Travel at 55 or higher. Rain
is Low below 0.10 inches per hour, Moderate from 0.10 to under 0.25, High from
0.25 to under 0.50, Severe from 0.50 through 1.00, and No Travel above 1.00.
Snow is Low below 0.5 inches per hour, Moderate from 0.5 to under 1.0, High
from 1.0 to under 2.0, Severe from 2.0 through 3.0, and No Travel above 3.0.
Loads over 30,000 pounds make 45-to-under-55 mph wind No Travel. Loads over
40,000 pounds make 35-to-under-45 mph wind Severe.”

## 7:30–8:15 — Recommendation and availability

**Show:** The recommendation panel or the no-safe-route message.

**Say:** “Only routes with available baseline forecasts and a confirmed
non-No-Travel status are eligible for recommendation. Confirmed No Travel
routes are excluded and listed as unsafe; unavailable routes remain
unavailable, not Low risk or confirmed safe. Eligible routes are ranked by
fewest Severe miles, fewest High miles, lowest average risk score, then
shortest provider duration. If no fully evaluable route remains, the API
returns no recommendation with an explanation. The slider explores later
forecast hours but does not rerun this ETA-based ranking.”

## 8:15–8:50 — Errors and limitations

**Show:** A forecast-unavailable indicator or describe the API error state.
Do not deliberately exhaust a live provider quota.

**Say:** “Invalid request data returns HTTP 400. Routing or provider failures
are reported with a user-facing message, and WeatherAPI quota exhaustion
returns HTTP 503. Checkpoint-based risk miles are estimates, not continuous
road-level measurements. Forecast availability depends on the provider's
coverage, and map tiles require an internet connection.”

## 8:50–9:45 — Tests and deployment

**Show:** Backend and frontend test commands or their successful output.

**Say:** “The routing tests cover weather thresholds, load rules, route
recommendation, request validation, checkpoint geometry, WeatherAPI response
handling, duplicate-coordinate caching, quota errors, and unavailable
forecasts. In the pre-submission verification on 2026-12-15, Django's system
check passed, all 26 routing tests passed, ESLint passed, and the production
frontend build passed.”

**Show:** The live application, backend health endpoint, and GitHub repository
links in the README.

**Say:** “The published repository is
[github.com/ganges07/WeatherWise](https://github.com/ganges07/WeatherWise).
The frontend is deployed at
[weather-wise-azure-nine.vercel.app](https://weather-wise-azure-nine.vercel.app/),
and the backend service is at
[weatherwise-api-q19i.onrender.com](https://weatherwise-api-q19i.onrender.com).
Its health endpoint is
[/api/health/](https://weatherwise-api-q19i.onrender.com/api/health/).
Production requires the provider keys, frontend API base URL, and exact CORS
origin to be configured privately. No credentials are shown in the walkthrough.”
