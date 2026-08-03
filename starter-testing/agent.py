import os
from dotenv import load_dotenv
import logfire
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

# Load environment variables (e.g. from .env file if present)
load_dotenv()

# Configure Logfire for agent observability (cloud + console output)
logfire.configure(
    service_name='openrouter-model-tester',
    service_version='1.0.0',
    environment=os.getenv('ENVIRONMENT', 'development'),
    send_to_logfire='if-token-present',
    console=logfire.ConsoleOptions(min_log_level='info'),
)
logfire.instrument_pydantic_ai()

# Fetch OpenRouter API Key
api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    raise ValueError("OPENROUTER_API_KEY environment variable is not set.")

# Configure OpenRouter Provider & Model
provider = OpenAIProvider(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
)

model = OpenAIChatModel(
    "~deepseek/deepseek-v4-flash-latest",
    provider=provider,
)


# Structured Output Schema Example
class AIResponse(BaseModel):
    summary: str = Field(description="Brief summary of the response")
    key_points: list[str] = Field(description="List of key points")
    confidence_score: float = Field(description="Confidence score from 0.0 to 1.0")


# Create Pydantic AI Agent
openrouter_agent = Agent(
    model,
    name="openrouter_deepseek_agent",
    instructions="You are an intelligent AI assistant powered by DeepSeek on OpenRouter. Provide clear, accurate, and structured answers.",
)


@openrouter_agent.tool_plain
def get_system_status() -> str:
    """Get current system status information."""
    return "All systems operational. OpenRouter connection active."
