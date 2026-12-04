"""
Rivive voice agent entry point.

    python rivive_agent.py console   # talk to it in the terminal
    python rivive_agent.py dev       # join LiveKit Cloud (web demo + phone)
    python rivive_agent.py start     # production worker

The agent itself lives in the rivive/ package (rivive/agent.py).
"""

from livekit.agents import cli

from rivive.agent import server

if __name__ == "__main__":
    cli.run_app(server)
