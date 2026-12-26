from datetime import date

from strands import Agent, tool
from strands.models import BedrockModel

# keep current_time only if it still imports; otherwise drop it
try:
    from strands_tools import current_time
except ImportError:
    current_time = None


@tool
def calculator(expression: str) -> str:
    """Evaluate a simple arithmetic expression (e.g. 2026 - 1981).

    Args:
        expression: Math expression using numbers and + - * / ( ).
    """
    allowed = set("0123456789+-*/(). %")
    if not expression or any(c not in allowed for c in expression.replace(" ", "")):
        return "Only simple arithmetic is allowed."
    try:
        return str(eval(expression, {"__builtins__": {}}, {}))
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"


tools = [calculator]
if current_time is not None:
    tools.append(current_time)

agent = Agent(
    model=BedrockModel(model_id="eu.amazon.nova-micro-v1:0"),
    tools=tools,
)

response = agent("I was born in 1981, tell me my age in years")
print(response)