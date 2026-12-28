# MCP Weather Assistant

## About the Project

This project is an AI-powered weather assistant built with the Model Context Protocol (MCP).

The assistant uses Google Gemini as its language model and connects to independent MCP servers to retrieve weather information.

The project supports:

- Weather information and forecasts for the United States using the National Weather Service API.
- Weather information and forecasts for Israel using browser automation with Playwright and the Weather2day website.
- Retrieving current weather, hourly forecasts, and weekly forecasts from the available Israeli forecast sources.

## Technologies

- Python
- MCP (Model Context Protocol)
- Google Gemini API
- Playwright
- httpx
- uv

## Project Structure

- `host.py` – Main application that connects Gemini to the MCP tools.
- `client.py` – MCP client implementation.
- `weather_USA.py` – MCP server for US weather information.
- `weather_Israel.py` – MCP server for Israeli weather information.
- `pyproject.toml` – Project dependencies and configuration.
- `uv.lock` – Locked dependency versions.
- `.env.example` – Example environment configuration.

## Requirements

- Python 3.13 or higher
- uv
- A Google Gemini API key

## Setup

1. Clone the repository:

   ```bash
   git clone https://github.com/yehudit5700/2.-mcp-weather-assistant.git
   ```

2. Navigate to the project directory:

   ```bash
   cd 2.-mcp-weather-assistant
   ```

3. Install dependencies:

   ```bash
   uv sync
   ```

4. Install the Playwright Chromium browser:

   ```bash
   uv run playwright install chromium
   ```

5. Create a `.env` file in the project root and add your Gemini API key:

   ```env
   GEMINI_API_KEY=your_api_key_here
   ```

## Run the Project

Start the assistant:

```bash
uv run host.py
```

The application starts the MCP servers and connects them to Gemini.

Type a question in the terminal to interact with the assistant.

Type `quit` to exit.

## Example Questions

- Open the Israeli weather forecast website, select Jerusalem, and show the current weather.
- Show the hourly and weekly weather forecasts for Jerusalem.
- Compare the European model and the Israeli Meteorological Service forecasts for Jerusalem.
- Get the weather forecast for a city in the United States.

## Notes

- The Israeli weather tools use Playwright to interact with the Weather2day website.
- The US weather tools use the National Weather Service API.
- The Gemini API key must be kept private and should never be committed to GitHub.