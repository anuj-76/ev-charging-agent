import asyncio
import os
import sys

from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.genai.types import Content, Part

import charger

MODEL = os.environ.get("EV_MODEL", "gemini-2.0-flash")
APP = "ev_charging_agent"
USER = "operator_01"

INSTRUCTION = """You are ChargeMaster, the assistant of GreenCharge Hub, Pune.
When a car arrives: check slot availability, check grid load, check the price for the current hour and demand, then schedule charging.
Never schedule if the grid is CRITICAL. The target charge is 80 percent. All prices are in INR.
When the driver says charging is finished, call generate_session_report.
Only use numbers returned by the tools. Keep answers short and clear."""

agent = Agent(
    name="ev_chargemaster",
    model=MODEL,
    instruction=INSTRUCTION,
    tools=[
        charger.check_slot_availability,
        charger.check_grid_load,
        charger.calculate_dynamic_price,
        charger.schedule_charging,
        charger.generate_session_report,
    ],
)


async def ask(runner, session_id, text):
    reply = ""
    message = Content(role="user", parts=[Part(text=text)])
    async for event in runner.run_async(user_id=USER, session_id=session_id, new_message=message):
        if not event.content:
            continue
        for part in event.content.parts:
            if part.function_call:
                print(f"  [tool] {part.function_call.name}")
            if part.text:
                reply += part.text
    return reply or "No response, try again."


async def main():
    if not os.environ.get("GOOGLE_API_KEY"):
        sys.exit("Set GOOGLE_API_KEY first.")
    runner = InMemoryRunner(agent=agent, app_name=APP)
    session = await runner.session_service.create_session(app_name=APP, user_id=USER)
    print("GreenCharge Hub assistant. Type 'quit' to exit.")
    while True:
        text = input("you> ").strip()
        if text.lower() in ("quit", "exit"):
            break
        error = charger.guard(text)
        if error:
            print(error)
            continue
        try:
            print(await ask(runner, session.id, text))
        except Exception as e:
            print(f"Error: {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
