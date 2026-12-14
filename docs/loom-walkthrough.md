# WeatherWise Loom walkthrough (about 7 minutes)

## 0:00–0:40 — Problem and goal

**Show:** WeatherWise landing page.

**Say:** “WeatherWise helps truck operators compare route alternatives using
forecast weather, vehicle load, route distance, and travel time. The goal is
to surface risky segments and explain the safest available option—not to
replace a driver's judgment or live road advisories.”

## 0:40–1:20 — Architecture and external services

**Show:** The project overview in the README, then the running dashboard.

**Say:** “The frontend is React and Vite. It calls a Django REST API using
Axios. The backend uses Geoapify for geocoding and truck routing, and
Open-Meteo for hourly checkpoint forecasts. The Geoapify key remains on the
backend. React Leaflet displays provider route geometry over OpenStreetMap.”

## 1:20–2:00 — Enter a trip

**Show:** Route Planner inputs. Use Coimbatore to Chennai or another
successfully geocoded route; show departure, load, and checkpoint interval.

**Say:** “The user supplies origin, destination, local departure time, load
weight, and a 10-, 25-, or 50-mile sampling interval. City names should be
unambiguous; adding state and country helps the geocoder.”

## 2:00–2:50 — Generate and compare routes

**Show:** Generate the route analysis; point to all three comparison cards.

**Say:** “The backend requests distinct truck routes from Geoapify and does not
duplicate a route to reach three. Each card shows provider distance and
duration, route risk distribution, and provider turn instructions when
available. Selecting a card or route on the map changes the selected route.”

## 2:50–3:50 — Map and weather checkpoints

**Show:** Route geometries, route alternatives, checkpoint markers, legend,
and one checkpoint popup. Open the checkpoint table.

**Say:** “The map shows the actual route geometries and checkpoint locations.
Clicking a checkpoint shows its estimated arrival time, selected forecast
time, wind in miles per hour, and rain and snow in inches per hour. Directions
come from the routing provider; road names are not invented if the provider
does not return separate road-name fields.”

## 3:50–4:40 — Forecast slider and segment visualization

**Show:** Move the forecast slider from ETA to a later hour and point to
updated checkpoint readings and road-segment colors.

**Say:** “The slider covers offsets from zero through 48 hours after each
checkpoint's estimated arrival. Weather and risk are recalculated from stored
hourly Open-Meteo samples. Hours outside the provider's forecast window are
shown as unavailable. Segment risk is an estimate based on the higher risk
at the two endpoint checkpoints, not a continuous road-level weather field.”

## 4:40–5:40 — Risk engine and recommendation

**Show:** Risk distribution and the recommended-route panel. Optionally show
the risk-threshold table in the README.

**Say:** “Wind is Low below 25, Moderate from 25 to under 35, High from 35
to under 45, Severe from 45 to under 55, and No Travel at 55 miles per hour
or higher. Rain is Low below 0.10, Moderate from 0.10 to under 0.25, High
from 0.25 to under 0.50, Severe from 0.50 through 1.00, and No Travel above
1.00 inches per hour. Snow is Low below 0.5, Moderate from 0.5 to under 1.0,
High from 1.0 to under 2.0, Severe from 2.0 through 3.0, and No Travel above
3.0 inches per hour. A load over 30,000 pounds makes 45–54 mph wind No Travel;
a load over 40,000 pounds makes 35–44 mph wind Severe. The recommendation
excludes routes with No Travel segments, then ranks by fewest Severe miles,
fewest High miles, lowest average risk, and shortest travel time. If every
route is unsafe, the app says so rather than recommending one.”

## 5:40–6:30 — Errors and limitations

**Show:** Explain the visible error state or forecast-unavailable indication;
do not intentionally send an invalid request against a live deployment.

**Say:** “Provider and geocoding errors are reported in the interface. Use a
more specific address if a place name is ambiguous. Forecast availability
depends on Open-Meteo's coverage. Checkpoint-based risk miles are estimates,
and map tiles require network access.”

## 6:30–7:10 — Testing and close

**Show:** Terminal output for the checks, or the documented commands in the
README.

**Say:** “The backend has tests for weather and load thresholds, recommendation
priority and unsafe routes, input validation, forecast handling, and route
response behavior. Django system checks pass, and the frontend passes lint
and its production build. The README documents local setup and Render/Vercel
deployment. This concludes the WeatherWise walkthrough.”
