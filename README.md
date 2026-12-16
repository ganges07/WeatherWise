# WeatherWise

WeatherWise is a weather-aware truck route planning application for comparing
truck journeys against forecast wind, rainfall, snowfall, and load-sensitive
travel risk. The React dashboard displays real Geoapify route geometries and
WeatherAPI forecast samples, then summarizes checkpoint and route-segment risk.
It is a planning aid, not a substitute for official road advisories or driver
judgment.

- **Live application:** [WeatherWise](https://weather-wise-azure-nine.vercel.app/)
- **Backend service:** [weatherwise-api-q19i.onrender.com](https://weatherwise-api-q19i.onrender.com)
- **Backend health:** [WeatherWise API](https://weatherwise-api-q19i.onrender.com/api/health/)
- **Source repository:** [ganges07/WeatherWise](https://github.com/ganges07/WeatherWise)

## Project overview

Truck operators need to compare more than distance and estimated travel time:
wind, precipitation, snowfall, and vehicle load can make a route segment
hazardous. WeatherWise combines provider-supplied truck routes with forecast
samples at route checkpoints so users can compare alternatives and inspect the
conditions behind the risk summary.

The application requests three distinct Geoapify route geometries. If the
provider cannot supply three distinct alternatives, the API reports that
limitation rather than duplicating a route or fabricating route data.

## Key features

- Route planning from origin, destination, local departure time, truck load,
  and a 10-, 25-, or 50-mile checkpoint interval.
- Three distinct Geoapify truck-route alternatives, with provider distance,
  duration, geometry, and turn instructions when available.
- WeatherAPI hourly forecasts sampled at route checkpoints, with duplicate
  coordinate reuse and 30-minute server-side caching.
- Load-sensitive wind risk plus rainfall and snowfall risk classifications.
- Separate React Leaflet route and "Weather Risk Heatmap" maps. Route
  alternatives, selected-route checkpoint markers and popups remain on the
  route map; the heatmap map displays the selected route with a toggleable
  gradient based on available checkpoint and segment weather risk.
- Route comparison, an ETA-relative 0–48-hour forecast slider, wind/rain/snow
  charts, and a checkpoint risk timeline.
- Explicit forecast-unavailable and provider-error states; missing weather is
  not substituted with fabricated values or Low risk.

## Technology stack

| Area | Technologies |
| --- | --- |
| Frontend | React, Vite, Axios |
| Mapping | React Leaflet, Leaflet, OpenStreetMap tiles |
| Forecast visualizations | Recharts |
| Backend API | Python, Django, Django REST Framework |
| Routing and geocoding | Geoapify Geocoding and Routing APIs |
| Weather forecasts | WeatherAPI.com Forecast API |
| Cache interface | Django cache framework |
| Deployment | Vercel (frontend), Render (backend) |

## System architecture

- `backend/`: Django and Django REST Framework API. The server calls Geoapify
  for geocoding and truck routing, and WeatherAPI.com for hourly checkpoint
  forecasts. Provider credentials stay on the backend.
- `frontend/`: React/Vite dashboard with React Leaflet and OpenStreetMap route
  maps. Axios communicates with the backend; the frontend never calls
  Geoapify directly.
- The route endpoint returns up to three distinct Geoapify truck routes,
  actual GeoJSON road geometry, provider-supplied turn instructions, checkpoint
  forecasts, risk miles, and a safety-first recommendation. If Geoapify cannot
  provide three distinct alternatives, the API reports that limitation rather
  than duplicating routes.
- Checkpoint distances use Geoapify's route mileage and are projected onto the
  returned road geometry. Checkpoint ETAs are estimated proportionally from
  the provider's route duration.

### Request and data flow

1. The route-planner form sends addresses, a timezone-naive local departure
   time, IANA timezone, load weight, and checkpoint interval to Django.
2. Django geocodes the addresses, then tries Geoapify route preferences until
   it has three distinct geometries or runs out of alternatives.
3. Checkpoints, including the route start and destination, are placed at the
   selected mileage interval along each actual provider geometry. Their ETAs
   are estimated proportionally from route progress and provider duration.
4. Django deduplicates normalized checkpoint coordinates across all three
   routes and requests weather forecasts for unique uncached coordinates.
5. The backend evaluates checkpoint and segment risk and returns the routes,
   forecast samples, risk summaries, and recommendation to the frontend.
6. The frontend displays route comparison, separate route and weather-risk
   maps, checkpoints, and charts. The heatmap uses only available backend
   checkpoint and segment risk classifications; unavailable weather remains
   uncolored. The shared slider selects forecast offsets from 0 to 48 hours
   after each checkpoint ETA and updates the heatmap and displayed forecast
   analysis, not the original ETA-based route recommendation.

## Screenshots

Screenshots are not included yet. These placeholders identify the recommended
captures; use real application output when adding them:

| View | Suggested file | Status |
| --- | --- | --- |
| Desktop route analysis | `docs/screenshots/route-analysis.png` | Not captured |
| Responsive mobile layout | `docs/screenshots/mobile-layout.png` | Not captured |

Do not include API credentials, environment-variable panels, or other private
information in screenshots. See
[`docs/screenshots/README.md`](docs/screenshots/README.md) for capture guidance.

## External services

- **Geoapify Geocoding and Routing APIs** require a Geoapify API key. The key
  is read only by Django from `GEOAPIFY_API_KEY` and must never be placed in a
  Vite `VITE_*` variable or committed to source control.
- **WeatherAPI.com Forecast API** uses
  `https://api.weatherapi.com/v1/forecast.json` and requires the backend-only
  `WEATHERAPI_KEY`. The backend requests a three-day forecast and reads hourly
  wind in mph, precipitation in inches, and snowfall in centimetres (converted
  to inches for risk calculations and display).
- **Forecast sampling and caching:** for each checkpoint ETA and each hourly
  offset from +0h through +48h, the backend selects the nearest provider hour
  when it is within 30 minutes. Otherwise that sample is unavailable. Django's
  cache stores provider forecasts for 30 minutes under a key derived from the
  normalized checkpoint coordinates. Repeated coordinates across route
  options and retries reuse the same cached forecast. This repository does
  not configure a shared cache backend, so Django's default local-memory cache
  is used unless the deployment configures another backend.
- WeatherAPI HTTP 429 responses and its quota error are returned to clients as
  a clear HTTP 503 service-unavailable response. Provider errors do not expose
  API keys.
- **OpenStreetMap** map tiles are loaded by the browser from the public tile
  service and require an internet connection. Follow the
  [OpenStreetMap tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
- **Google Fonts** are loaded by the browser for the dashboard typography.

## Local setup

Use Python 3.12+ and Node.js 20.19+ or 22.12+.

### Backend

In PowerShell:

```powershell
cd D:\Projects\WeatherWise\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If you already have a `.env`, keep it and add only any missing settings.
Set `GEOAPIFY_API_KEY` in `backend\.env`. Set a unique
`DJANGO_SECRET_KEY` before deploying, and add `WEATHERAPI_KEY` to
`backend\.env` using the placeholder in `backend/.env.example` as a reminder.
Replace it locally with your credential; never commit the value. Then run:

```powershell
python manage.py check
python manage.py test routing
python manage.py runserver
```

The API is available at `http://127.0.0.1:8000/api/`.

### Frontend

In a second PowerShell terminal:

```powershell
cd D:\Projects\WeatherWise\frontend
npm install
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm run dev
```

Open the Vite URL printed in the terminal (normally
`http://localhost:5173`). To verify the frontend:

```powershell
npm run lint
npm run build
```

## Environment variables

| Variable | Used by | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Backend | Django secret; provide a unique secret outside local development. |
| `DJANGO_DEBUG` | Backend | Set to `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | Backend | Comma-separated backend hostnames; Render's `RENDER_EXTERNAL_HOSTNAME` is also allowed automatically. |
| `CORS_ALLOWED_ORIGINS` | Backend | Comma-separated frontend origins, including `https://` and no trailing slash. |
| `GEOAPIFY_API_KEY` | Backend | Server-side key for Geoapify geocoding and routing. |
| `WEATHERAPI_KEY` | Backend | Server-side key for WeatherAPI.com forecast requests. |
| `VITE_API_BASE_URL` | Frontend | Backend API root, for example `http://127.0.0.1:8000/api`. |

`backend/.env.example` and `frontend/.env.example` document local values.
Set the `WEATHERAPI_KEY` value manually in `backend/.env`; never commit `.env`
files or put either provider key in frontend environment variables. For
production, set `DJANGO_DEBUG=False` and configure the exact frontend origin in
`CORS_ALLOWED_ORIGINS`. Debug mode allows the standard local Vite origins.

Example variable names and placeholder values (replace placeholders locally;
do not commit credentials):

```dotenv
DJANGO_SECRET_KEY=replace-with-a-unique-secret
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=
GEOAPIFY_API_KEY=your_geoapify_key
WEATHERAPI_KEY=your_weatherapi_key
```

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

## API endpoints

### `GET /api/health/`

Returns the WeatherWise API health and version.

### `POST /api/routes/`

Example request:

```json
{
  "origin": "Coimbatore, Tamil Nadu, India",
  "destination": "Chennai, Tamil Nadu, India",
  "departure_time": "2026-12-15T08:00",
  "departure_timezone": "Asia/Kolkata",
  "load_weight": 25000,
  "checkpoint_interval": 25
}
```

`departure_time` is local wall-clock time in `YYYY-MM-DDTHH:MM` format;
`departure_timezone` is its IANA timezone. `checkpoint_interval` must be 10,
25, or 50 miles. If `departure_time` is omitted, the backend also accepts
`departure_datetime` as an alias. `departure_timezone` defaults to the
configured Django timezone (`Asia/Kolkata` in this project); `checkpoint_interval`
defaults to 25 miles.

Successful responses include `origin`, `destination`, the normalized trip
settings, `route_count`, `routes`, `recommendation`, and a completion message.
Each route includes its GeoJSON geometry, distance, duration, optional
Geoapify directions, checkpoints, and `risk_analysis` summaries including
`risk_miles` and hourly forecast summaries. The recommendation contains a
recommended route ID, ranked routes, unsafe route IDs, or a message explaining
why no route was recommended.

The endpoint validates addresses, a timezone-naive local departure timestamp,
positive load weight, and checkpoint interval `10`, `25`, or `50`. Validation
errors return HTTP 400. Provider and routing failures, including fewer than
three distinct routes, return HTTP 502 with a user-facing explanation.
Weather-provider quota exhaustion returns HTTP 503. Successful requests return
HTTP 200.

## Risk and recommendation behavior

The backend assigns a risk category to each available checkpoint using these
thresholds:

| Metric | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind (mph) | `<25` | `25–<35` | `35–<45` | `45–<55` | `>=55` |
| Rain (inches/hour) | `<0.10` | `0.10–<0.25` | `0.25–<0.50` | `0.50–1.00` | `>1.00` |
| Snow (inches/hour) | `<0.5` | `0.5–<1.0` | `1.0–<2.0` | `2.0–3.0` | `>3.0` |

Truck load changes wind risk: for loads **over 30,000 lb**, wind from 45 to
under 55 mph becomes No Travel; for loads **over 40,000 lb**, wind from 35 to
under 45 mph is Severe. Wind at 55 mph or higher is No Travel for any load.
The checkpoint's overall category is its highest wind, rain, or snow risk;
the score scale is Low 1 through No Travel 5.

Route risk miles are estimates, not continuous road-level measurements. Each
segment between consecutive checkpoints is assigned the higher risk at its
two endpoint samples. If a required forecast is missing, its checkpoint or
segment is marked unavailable; no Low risk is substituted. A route with an
unavailable forecast has `FORECAST_UNAVAILABLE` status, so check the
availability fields before relying on a recommendation.

The recommendation is based on the planned checkpoint ETAs. Only routes with
available baseline forecasts, a confirmed non-No-Travel status, and finite
ranking values are eligible. Confirmed No Travel routes are excluded and
reported in `unsafe_routes`; unavailable routes are not labeled unsafe. Eligible
routes are ranked by fewest Severe miles, fewest High miles, lowest average
risk score, and shortest provider travel time. If no fully evaluable eligible
route exists, the API returns no recommended route with an explanatory message.
The 0–48-hour slider explores later forecast samples but does not recalculate
the original route recommendation. If every route is flagged No Travel, no
route is recommended.

## Deployment

### Backend on Render

1. Create a Render **Web Service** or deploy the included `render.yaml`
   Blueprint from the repository root.
2. For manual setup, set the service root directory to `backend` and use
   **Python** as the runtime. Set the build command to:

   ```text
   pip install -r requirements.txt
   ```

   Set the start command to:

   ```text
   gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
   ```

3. Set `DJANGO_SECRET_KEY` to a unique secret, `DJANGO_DEBUG=False`,
   `GEOAPIFY_API_KEY`, `WEATHERAPI_KEY`, and
   `CORS_ALLOWED_ORIGINS=https://<your-vercel-domain>` in Render's environment
   settings. Never commit these values. Set
   `DJANGO_ALLOWED_HOSTS` if you use a custom backend hostname. Render's
   `RENDER_EXTERNAL_HOSTNAME` is included automatically. `WEATHERAPI_KEY` must
   be added manually to the Render service environment; it is not currently
   declared in `render.yaml`.
4. Configure the Render health check path as `/api/health/`. After you
   explicitly deploy, verify `https://<your-render-domain>/api/health/`.

The current application does not persist route plans in its SQLite database.
Render's local filesystem is ephemeral; use a managed database before adding
persistent application data.

### Frontend on Vercel

1. Import the repository as a Vercel project and set the project root to
   `frontend`. The included `frontend/vercel.json` sets the Vite build and
   output directory.
2. Set `VITE_API_BASE_URL=https://<your-render-domain>/api` as a Vercel
   environment variable. This is a public API base URL, not a secret.
3. Add the exact deployed Vercel origin (for example
   `https://weatherwise.vercel.app`) to the backend's
   `CORS_ALLOWED_ORIGINS`. Include the scheme, omit the trailing slash, and
   include each preview origin only if you intend to allow it. Redeploy the
   backend after changing the value.
4. After you explicitly deploy, verify the frontend can reach the backend
   health endpoint and generate a route.

Production CORS is intentionally not wildcarded. The backend reads the exact
frontend origin(s) from `CORS_ALLOWED_ORIGINS`; local Vite origins are allowed
only while `DJANGO_DEBUG=True`. Ensure the Render setting is present before
expecting the deployed frontend to call the API.

## Published repository and deployments

- **GitHub:** [https://github.com/ganges07/WeatherWise](https://github.com/ganges07/WeatherWise)
- **Frontend:** [https://weather-wise-azure-nine.vercel.app/](https://weather-wise-azure-nine.vercel.app/)
- **Backend:** [https://weatherwise-api-q19i.onrender.com](https://weatherwise-api-q19i.onrender.com)
- **Backend health check:** [https://weatherwise-api-q19i.onrender.com/api/health/](https://weatherwise-api-q19i.onrender.com/api/health/)

The repository is published and both application services are deployed. The
backend is an API service; use `/api/health/` to check its health.

## Walkthrough

See the timed application walkthrough in
[`docs/loom-walkthrough.md`](docs/loom-walkthrough.md).

## Tests

```powershell
cd D:\Projects\WeatherWise\backend
python manage.py check
python manage.py test routing
```

The routing tests cover exact weather thresholds, load-based wind rules,
recommendation ordering and unsafe-route behavior, checkpoint geometry,
request validation, WeatherAPI parsing, coordinate deduplication and caching,
quota handling, unavailable forecasts, and API-key redaction.

From `frontend/`, run the frontend checks:

```powershell
npm run lint
npm run build
```

Latest pre-submission verification (2026-12-15):

- `python manage.py check` — passed with no issues.
- `python manage.py test routing` — 26 tests passed.
- `npm run lint` — passed.
- `npm run build` — passed.

The deployed application and health endpoint were reachable during this
review. Route generation still depends on valid provider credentials and
provider availability; automated tests mock external provider calls.
