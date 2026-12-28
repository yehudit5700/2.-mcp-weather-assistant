
from mcp.server.fastmcp import FastMCP
from playwright.async_api import async_playwright
from datetime import datetime, timezone


mcp = FastMCP("weather-Israel")

FORECAST_URL = "https://www.weather2day.co.il/forecast"

# Variables for keeping the browser and page open
playwright = None
browser = None
page = None


@mcp.tool()
async def open_weather_forecast_israel() -> str:
    """Open the Israeli weather forecast website."""

    global playwright, browser, page

    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(headless=False)
    page = await browser.new_page()

    await page.goto(FORECAST_URL)

    return "Weather forecast website opened successfully."


@mcp.tool()
async def enter_weather_forecast_city_israel(city: str) -> str:
    """Enter a city name into the Israeli weather search field."""

    global page

    if page is None:
        return "Please open the weather website first."

    search_box = page.locator("#city_search_forecast")
    await search_box.fill(city)

    return f"City name '{city}' entered successfully."


@mcp.tool()
async def select_weather_forecast_city_israel(city: str) -> str:
    """Select a city from the Israeli weather search suggestions."""

    global page

    if page is None:
        return "Please open the weather website first."

    city_result = page.locator("div").filter(
        has=page.locator("strong", has_text=city)
    ).filter(
        has=page.locator(
            'input[type="hidden"][value="' + city + '"]'
        )
    ).last

    await city_result.click()

    return f"City '{city}' selected successfully."


def format_forecast_date(value):
    """Convert a Highcharts x value into a readable date."""

    if value is None:
        return None

    if isinstance(value, str):
        return value

    if not isinstance(value, (int, float)):
        return str(value)

    try:
        # Highcharts usually stores timestamps in milliseconds.
        if value > 100_000_000_000:
            timestamp = value / 1000
        elif value > 1_000_000_000:
            timestamp = value
        else:
            return None

        return datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        ).strftime("%d/%m/%Y")

    except (ValueError, OverflowError, OSError):
        return None


def classify_series(name):
    """Identify the type of forecast data by its series name."""

    name = (name or "").lower()

    if "משק" in name or "precip" in name or "rain" in name:
        return "משקעים"

    if (
        "מינימ" in name
        or "minimum" in name
        or "min" in name
    ):
        return "מינימום"

    if (
        "מקסימ" in name
        or "maximum" in name
        or "max" in name
    ):
        return "מקסימום"

    return None


@mcp.tool()
async def get_current_weather_israel() -> str:
    """Extract current weather, hourly forecast and weekly forecast data."""

    global page

    if page is None:
        return "Please open the weather website and select a city first."

    await page.locator(".current-weather:visible").first.wait_for(
        state="visible",
        timeout=15000
    )

    forecast_parts = []

    # 1. Extract current weather
    current_weather = page.locator(".current-weather:visible").first
    current_data = await current_weather.inner_text()

    cleaned_current = "\n".join(
        line.strip()
        for line in current_data.splitlines()
        if line.strip()
    )

    forecast_parts.append(
        "מזג אוויר נוכחי:\n" + cleaned_current
    )

    # 2. Extract hourly forecasts from both forecast sources
    hourly_containers = await page.locator(
        ".hourly_forecast_container"
    ).all()

    for index, container in enumerate(hourly_containers, start=1):
        hourly_data = await container.inner_text()

        if not hourly_data.strip():
            continue

        source = await container.evaluate(
            """el => {
                const parent = el.closest('#ecmwf, #ims');
                return parent ? parent.id : 'unknown';
            }"""
        )

        source_name = {
            "ecmwf": "המודל האירופאי",
            "ims": "השירות המטאורולוגי"
        }.get(source, f"מקור תחזית {index}")

        cleaned_hourly = "\n".join(
            line.strip()
            for line in hourly_data.splitlines()
            if line.strip()
        )

        forecast_parts.append(
            f"תחזית שעתית - {source_name}:\n{cleaned_hourly}"
        )

    # 3. Extract weekly forecast from the original Highcharts data
    charts = await page.locator("figure.highcharts-figure").all()

    for index, chart in enumerate(charts, start=1):

        chart_data = await chart.evaluate(
            """el => {
                const allCharts = window.Highcharts?.charts || [];

                const chart = allCharts.find(c =>
                    c &&
                    c.renderTo &&
                    (
                        c.renderTo === el ||
                        el.contains(c.renderTo) ||
                        c.renderTo.closest('figure') === el
                    )
                );

                if (!chart) {
                    return null;
                }

                return {
                    categories: chart.xAxis?.[0]?.categories || [],
                    series: chart.series
                        .filter(s => s.visible !== false)
                        .map(s => ({
                            name: s.name,
                            xData: s.xData || [],
                            yData: s.yData || []
                        }))
                };
            }"""
        )

        source = await chart.evaluate(
            """el => {
                const parent = el.closest('#ecmwf, #ims');
                return parent ? parent.id : 'unknown';
            }"""
        )

        source_name = {
            "ecmwf": "המודל האירופאי",
            "ims": "השירות המטאורולוגי"
        }.get(source, f"גרף {index}")

        if not chart_data:
            forecast_parts.append(
                f"תחזית שבועית - {source_name}:\n"
                "לא ניתן היה לקרוא את הנתונים המקוריים של הגרף."
            )
            continue

        categories = chart_data.get("categories", [])
        daily_data = {}

        for series in chart_data.get("series", []):
            series_name = series.get("name", "")
            data_type = classify_series(series_name)

            if not data_type:
                continue

            x_values = series.get("xData", [])
            y_values = series.get("yData", [])

            for point_index, y_value in enumerate(y_values):

                if y_value is None:
                    continue

                x_value = (
                    x_values[point_index]
                    if point_index < len(x_values)
                    else None
                )

                forecast_date = format_forecast_date(x_value)

                # If xData does not contain a timestamp,
                # try the chart's category labels.
                if forecast_date is None and point_index < len(categories):
                    forecast_date = str(categories[point_index])

                # Do not invent dates when the chart does not provide them.
                if forecast_date is None:
                    forecast_date = f"נקודה {point_index + 1}"

                if forecast_date not in daily_data:
                    daily_data[forecast_date] = {}

                daily_data[forecast_date][data_type] = y_value

        if daily_data:
            weekly_lines = []

            for forecast_date, values in daily_data.items():
                parts = [forecast_date + ":"]

                if "מינימום" in values:
                    parts.append(
                        f"מינימום {values['מינימום']}°"
                    )

                if "מקסימום" in values:
                    parts.append(
                        f"מקסימום {values['מקסימום']}°"
                    )

                if "משקעים" in values:
                    parts.append(
                        f"משקעים {values['משקעים']} מ\"מ"
                    )

                weekly_lines.append(" | ".join(parts))

            forecast_parts.append(
                f"תחזית שבועית - {source_name}:\n"
                + "\n".join(weekly_lines)
            )

        else:
            forecast_parts.append(
                f"תחזית שבועית - {source_name}:\n"
                "לא נמצאו נתוני תחזית שבועית מתאימים בגרף."
            )

    return "\n\n".join(forecast_parts)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
