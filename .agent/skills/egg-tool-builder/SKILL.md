---
name: egg-tool-builder
description: Create new tools for the Egg AI agent. Use when users want to add new capabilities like API integrations, file operations, or external services. Triggers on "add tool", "new capability", "integrate with", "connect to API", or "make Egg do X".
---

# Egg Tool Builder

Create new Python tools for the Egg agent that follow the established patterns.

## Tool Architecture

Egg tools live in `/agent/tools/` and follow this pattern:

```python
# tools/new_tool.py
"""
new_tool.py — Brief description

Dependencies: list any pip packages needed
"""

import os
from typing import Optional

def tool_function(param: str, optional_param: int = 5) -> str:
    """
    Clear docstring explaining what the tool does.

    Args:
        param: Description
        optional_param: Description with default

    Returns:
        Formatted string result for LLM consumption
    """
    try:
        # Implementation
        result = do_something(param)
        return f"## Result\n{result}"
    except Exception as e:
        return f"[TOOL ERROR: {e}]\nCould not complete the operation."
```

## Registration

After creating the tool, register it in `egg_agent.py`:

```python
# At the top with other imports
from tools.new_tool import tool_function

# In the TOOLS dict
TOOLS = {
    "read_file": read_file,
    "web_search": web_search,
    "tool_function": tool_function,  # ADD HERE
}
```

## Output Format Guidelines

Tool outputs are consumed by the LLM, so format them clearly:

1. **Use markdown headers** for structure
2. **Include source/attribution** when relevant
3. **Add error context** that helps the LLM recover
4. **Keep outputs under 4000 chars** to fit context window

### Good Output Example
```
## Weather for Denver, CO
**Current:** 72°F, Sunny
**High/Low:** 78°F / 55°F
**Humidity:** 23%

Source: OpenWeatherMap API
```

### Bad Output Example
```
{"temp": 72, "condition": "sunny", ...}  # Raw JSON - harder for LLM to interpret
```

## Tool Categories

### API Integrations
For external services (weather, stocks, calendar):
- Store API keys in `.env` as `SERVICENAME_API_KEY`
- Load with `os.environ.get("SERVICENAME_API_KEY")`
- Return clear "API not configured" message if key missing

### File Operations
For file manipulation beyond read:
- Respect `ALLOWED_ROOT` boundary from `file_tool.py`
- Never write to sensitive locations
- Always validate paths

### System Operations
For local system interaction:
- Whitelist allowed commands
- Never execute arbitrary shell commands
- Log operations for audit

## Creating a New Tool: Checklist

1. [ ] Create `tools/new_tool.py` with function(s)
2. [ ] Add any new dependencies to `requirements.txt`
3. [ ] Add API key to `.env` if needed
4. [ ] Register in `egg_agent.py` TOOLS dict
5. [ ] Update system prompt in `build_system_prompt()` with tool usage example
6. [ ] Test with direct Python call
7. [ ] Test via chat interface

## Example: Creating a Weather Tool

```python
# tools/weather_tool.py
"""
weather_tool.py — Get current weather using OpenWeatherMap API

Dependencies: requests (already installed)
"""

import os
import requests

def get_weather(city: str) -> str:
    """Get current weather for a city."""
    api_key = os.environ.get("OPENWEATHER_API_KEY")
    if not api_key:
        return "[WEATHER UNAVAILABLE: Set OPENWEATHER_API_KEY in .env]"

    try:
        url = f"https://api.openweathermap.org/data/2.5/weather"
        resp = requests.get(url, params={
            "q": city,
            "appid": api_key,
            "units": "imperial"
        }, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        return f"""## Weather for {data['name']}
**Current:** {data['main']['temp']:.0f}°F, {data['weather'][0]['description'].title()}
**Feels Like:** {data['main']['feels_like']:.0f}°F
**Humidity:** {data['main']['humidity']}%
**Wind:** {data['wind']['speed']:.0f} mph

Source: OpenWeatherMap
"""
    except Exception as e:
        return f"[WEATHER ERROR: {e}]"
```

Then add to `egg_agent.py`:
```python
from tools.weather_tool import get_weather
TOOLS["get_weather"] = get_weather
```

And update the system prompt to include:
```
<tool>
{"name": "get_weather", "args": {"city": "Denver, CO"}}
</tool>
```
