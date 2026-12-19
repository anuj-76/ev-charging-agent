# EV Charging Agent

An AI agent that manages a simulated 20-slot EV charging station (GreenCharge Hub, Pune). Built with Google ADK and Gemini for a Kaggle competition.

The agent decides which tools to call: slot availability, grid load, dynamic pricing, charging schedule and session report. Slots, grid load and cars are simulated.

## What it does
- Picks the slowest free charger that still reaches 80% in the time the driver has, so fast chargers stay free
- Prices per kWh by time of day (off-peak, normal, peak) and by how full the station is
- Blocks new sessions when grid load is above 90%
- Books a slot, and frees it when the session report is generated
- Rate limiting and basic prompt-injection checks on user input

## Run
```
pip install -r requirements.txt
export GOOGLE_API_KEY=your_key
python agent.py
```
Set `EV_MODEL` to use a different Gemini model.

Example: `Car MH12-NEXON-2025, battery 25 percent, I can stay 90 minutes. Schedule charging.`

## Test
```
pip install pytest
python -m pytest
```
Tests cover the tools only and do not call Gemini.

## Files
- `charger.py` station data, tools, input checks
- `agent.py` agent and chat loop
- `test_charger.py` unit tests
