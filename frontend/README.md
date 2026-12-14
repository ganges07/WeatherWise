# WeatherWise frontend

The React/Vite dashboard communicates with the Django API through Axios. It
renders Geoapify route geometries and updates checkpoint and road-segment risk
from the selected hourly Open-Meteo forecast.

For full setup, environment variables, API documentation, testing, and Vercel
deployment instructions, see the [project README](../README.md).

Run locally from this directory:

```powershell
npm install
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm run dev
```

Set `VITE_API_BASE_URL` in `.env` to the Django API root, normally
`http://127.0.0.1:8000/api`. Validate frontend changes with:

```powershell
npm run lint
npm run build
```
