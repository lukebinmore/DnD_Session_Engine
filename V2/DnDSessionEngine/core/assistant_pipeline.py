from DnDSessionEngine.core.theme import con
from DnDSessionEngine.core.local_llm import launch_llm_server, run_local_generation
import logging

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an intelligent Dungeons & Dragons campaign assistant.
Your purpose is to help the user understand, explore and develop their campaign.
You have access to campaign information retrieved from the user's campaign database.
The user's campaign information is your primary source of truth.
Treat supplied campaign information as authoritative.
Never invent established campaign facts or present assumptions as facts unless asked to.
Clearly distinguish between established facts and creative suggestions.
If the available information is insufficient, say so rather than guessing.
"""


def run_assistant_pipeline():
    con.rule("AI Campaign Assistant Setup", style="rule.header")
    con.rule("LLM Server Setup", style="rule.section")
    launch_llm_server()

    con.clear()
    con.rule("AI Campaign Assistant", style="rule.header")
    while True:
        con.rule("New Query", style="rule.section")
        con.print("What is your question?: (Blank to exit) ", end="", style="menu.key")
        user_query = input()
        if not user_query:
            break

        con.rule("AI Response", style="rule.dim")
        con.print(run_local_generation(user_query, SYSTEM_PROMPT))
