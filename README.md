# WeatherWise

WeatherWise is a weather-aware truck route planning dashboard. It compares
Geoapify truck routes, samples forecast conditions along their road geometries,
applies load-sensitive risk rules, and identifies the safest route that does
not contain a No Travel segment.

## Architecture

- `backend/`: Django and Django REST Framework API. The server calls Geoapify
  for geocoding and truck routing, and Open-Meteo for hourly checkpoint
  forecasts. API credentials stay on the backend.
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
- Each checkpoint retains hourly Open-Meteo wind, precipitation, and snowfall
  samples at its estimated arrival time and for offsets from 0 to 48 hours.
  The slider recalculates checkpoint and route-segment risk from the selected
  sample. A sample outside Open-Meteo's available forecast window is marked
  unavailable; no weather values are fabricated.

## Screenshots

Screenshots are not included yet. Before publishing, capture the running
application's desktop route analysis and responsive mobile layout, then add
the image files under `docs/screenshots/` and link them here. Do not include
API credentials, environment-variable panels, or other private information
in screenshots. See [`docs/screenshots/README.md`](docs/screenshots/README.md)
for the requested captures and suggested filenames.

## Architecture and data flow

1. The React form sends the trip inputs to Django through the Axios API service.
2. Django geocodes both locations and requests up to three distinct truck
   routes from Geoapify.
3. Route mileage and provider duration determine checkpoint locations and
   estimated arrival times.
4. Django fetches Open-Meteo hourly weather at each checkpoint and evaluates
   wind, precipitation, snowfall, and load restrictions.
5. The frontend displays route geometries, checkpoints, provider directions,
   risk estimates, and the backend recommendation. Changing the slider selects
   a stored forecast hour and updates checkpoint and road-segment risk.

## External services

- **Geoapify Geocoding and Routing APIs** require a Geoapify API key. The key
  is read only by Django from `GEOAPIFY_API_KEY` and must never be placed in a
  Vite `VITE_*` variable or committed to source control.
- **Open-Meteo Forecast API** provides hourly wind speed, precipitation, and
  snowfall. This project does not require an Open-Meteo API key. Forecast
  availability depends on the selected departure and the provider's forecast
  horizon.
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
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If you already have a `.env`, keep it and add only any missing settings.
Set `GEOAPIFY_API_KEY` in `backend\.env`. Set a unique
`DJANGO_SECRET_KEY` before deploying. Then run:

```powershell
python manage.py check
python manage.py test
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
| `VITE_API_BASE_URL` | Frontend | Backend API root, for example `http://127.0.0.1:8000/api`. |

`backend/.env.example` and `frontend/.env.example` document local values.
Never commit `.env` files or put the Geoapify key in frontend environment
variables.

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
25, or 50 miles. Successful responses include route geometries, directions
when supplied by Geoapify, checkpoint forecasts and risk analysis, plus the
recommended route ID (or an explicit all-routes-unsafe message).

The endpoint validates addresses, a timezone-naive local departure timestamp,
positive load weight, and checkpoint interval `10`, `25`, or `50`. Validation
errors return HTTP 400. Provider or routing failures return HTTP 502 with a
user-facing explanation. A successful response contains:

- `routes`: GeoJSON geometry, distance, duration, available directions,
  checkpoints, route risk summaries, and hourly forecast summaries.
- `recommendation`: the recommended route ID, ranked routes, unsafe route IDs,
  or a clear message when none is safe.
- `departure_timezone`, `load_weight`, and `checkpoint_interval_miles`:
  normalized trip settings used for the analysis.

## Risk and recommendation behavior

Wind, rainfall, and snowfall thresholds are evaluated at every checkpoint;
truck load restrictions are applied to wind risk. Route recommendations
exclude any route with No Travel miles and are ordered by fewest Severe miles,
fewest High miles, lowest average risk score, then shortest provider travel
time. If every route is unsafe, no route is recommended.

Risk miles are sampled estimates, not continuous road-level measurements.
Each road segment between consecutive checkpoints is assigned the higher risk
of its two endpoint weather samples. When either endpoint forecast is
unavailable, that segment's risk is unavailable and the route summary is
marked unavailable rather than being presented as safe. Rain and snowfall are
shown as inches per hour; wind is shown in miles per hour.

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
   `GEOAPIFY_API_KEY`, and
   `CORS_ALLOWED_ORIGINS=https://<your-vercel-domain>` in Render's environment
   settings. Never commit these values. Set
   `DJANGO_ALLOWED_HOSTS` if you use a custom backend hostname. Render's
   `RENDER_EXTERNAL_HOSTNAME` is included automatically.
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

## GitHub publishing checklist

- Review `git status` and confirm only intended source, documentation, and
  deployment configuration files are staged.
- Keep `.env` files, API keys, local databases, virtual environments,
  `node_modules`, and build output out of commits; the root `.gitignore`
  excludes them.
- Create an empty GitHub repository (do not initialize it with another README
  or license when pushing this workspace's initial commit).
- Add the GitHub remote only after confirming the repository URL and visibility.
- Do not push until the owner has reviewed and approved the staged files.

No repository has been published and no deployment has been triggered as part
of this preparation.

## Walkthrough

See the timed 5–10 minute presentation script in
[`docs/loom-walkthrough.md`](docs/loom-walkthrough.md).

## Tests

```powershell
cd D:\Projects\WeatherWise\backend
python manage.py check
python manage.py test
```

The backend tests cover threshold boundaries, load-based wind rules,
recommendation ordering and unsafe-route handling, route request validation,
and the Coimbatore-to-Chennai endpoint flow with external providers mocked.
