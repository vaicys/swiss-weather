# swiss-weather-api

Async Python client for **MeteoSwiss** Open Government Data (SwissMetNet 10-minute observations), localized Swiss postal code (PLZ) forecasts, and `geo.admin.ch` PLZ lookup—no API key required.

## Installation

```bash
pip install swiss-weather-api
```

## Quick Start

```python
import asyncio
import aiohttp
from swiss_weather_api import SwissMeteoApiClient


async def main() -> None:
    async with aiohttp.ClientSession() as session:
        client = SwissMeteoApiClient(session)
        obs = await client.async_fetch_station_observation("SMA")
        forecast = await client.async_fetch_plz_forecast("8001")
        print(obs.temperature, forecast.current_condition)


asyncio.run(main())
```

## Data Attribution

Source: MeteoSwiss (Open Government Data, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Data is displayed unaltered and provided "as is" without warranty. This project is not affiliated with or endorsed by MeteoSwiss.
