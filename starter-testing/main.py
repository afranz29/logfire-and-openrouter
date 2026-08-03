import asyncio
import sys
import os
import time
from pathlib import Path
from dotenv import load_dotenv
import logfire
from pydantic_ai import Agent

# Ensure UTF-8 output formatting for terminal compatibility
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Load environment variables
load_dotenv()

# Configure Logfire with service metadata
logfire.configure(
    service_name='openrouter-model-tester',
    service_version='1.0.0',
    environment=os.getenv('ENVIRONMENT', 'development'),
    send_to_logfire='if-token-present',
    console=logfire.ConsoleOptions(min_log_level='info'),
)
logfire.instrument_pydantic_ai()

# Create custom metrics
model_requests = logfire.metric_counter(
    'model_requests',
    unit='1',
    description='Total model requests by model and status'
)

token_usage = logfire.metric_histogram(
    'token_usage',
    unit='tokens',
    description='Token usage distribution by model'
)

request_duration = logfire.metric_histogram(
    'model_request_duration',
    unit='s',
    description='Model request latency'
)

model_cost = logfire.metric_histogram(
    'model_cost',
    unit='USD',
    description='Cost per model request'
)

# Fetch OpenRouter API Key
api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    raise ValueError("OPENROUTER_API_KEY environment variable is not set.")


async def test_model(model_name: str, test_prompts: list[dict]):
    """Test a single model with multiple prompts."""
    print(f"\n{'='*80}")
    print(f"🤖 Testing: {model_name}")
    print(f"{'='*80}\n")

    try:
        # Create agent for this model with openrouter: prefix
        agent = Agent(
            f"openrouter:{model_name}",
            name=f"openrouter_{model_name.split('/')[-1]}_agent",
            instructions="You are an intelligent AI assistant. Provide clear, accurate, and structured answers.",
        )

        # Run multiple tests
        for i, test in enumerate(test_prompts, 1):
            print(f"\n--- Test {i}: {test['name']} ---")
            print(f"Prompt: {test['prompt'][:100]}{'...' if len(test['prompt']) > 100 else ''}\n")

            start_time = time.time()

            try:
                result = await agent.run(test['prompt'])
                duration = time.time() - start_time

                print(f"Response:")
                print(f"{result.output}")
                print(f"\n📊 Usage: {result.usage}")
                print(f"{'─'*80}")

                # Record success metrics
                model_requests.add(1, {'model': model_name, 'status': 'success', 'test': test['name']})
                token_usage.record(result.usage.total_tokens, {'model': model_name, 'test': test['name']})
                request_duration.record(duration, {'model': model_name, 'test': test['name']})

                # Record cost if available
                if hasattr(result.usage, 'cost') and result.usage.cost:
                    model_cost.record(result.usage.cost, {'model': model_name, 'test': test['name']})

            except Exception as e:
                # Record failure metrics
                model_requests.add(1, {'model': model_name, 'status': 'error', 'test': test['name']})
                print(f"❌ Error: {str(e)}")
                raise

        print(f"\n✅ Completed all tests for {model_name}\n")

    except Exception as e:
        model_requests.add(1, {'model': model_name, 'status': 'fatal_error'})
        print(f"❌ Error with {model_name}: {str(e)}\n")


async def main():
    # Read models from models.txt
    models_file = Path("models.txt")
    if not models_file.exists():
        print("❌ models.txt not found!")
        return

    models = [line.strip() for line in models_file.read_text().splitlines() if line.strip()]

    if not models:
        print("❌ No models found in models.txt!")
        return

    print(f"📋 Found {len(models)} models to test:")
    for model in models:
        print(f"  - {model}")

    # Define complex test prompts
    test_prompts = [
        {
            "name": "Code Analysis & Reasoning",
            "prompt": """Analyze this Python code and identify potential issues:

```python
def process_users(users):
    results = []
    for user in users:
        if user['age'] > 18:
            results.append(user['name'].upper())
    return results
```

Provide: 1) Security concerns, 2) Edge cases that could cause errors, 3) Performance improvements, 4) A refactored version."""
        },
        {
            "name": "Multi-Step Problem Solving",
            "prompt": """A startup has $100k budget for their first year. They need to:
- Hire 2 engineers ($80k/year each)
- Rent office space ($2k/month)
- Pay for cloud services ($500/month)
- Marketing budget (remaining amount)

Calculate if this is feasible, identify the shortfall or surplus, and suggest 3 concrete ways to optimize the budget."""
        },
        {
            "name": "Creative & Technical Writing",
            "prompt": """Write a technical blog post introduction (2-3 paragraphs) explaining "Why observability matters in AI applications" that:
- Opens with a relatable incident/problem
- Bridges to the solution naturally
- Ends with a hook for the rest of the article
Target audience: Senior engineers who haven't used observability tools yet."""
        },
    ]

    print(f"\n📝 Running {len(test_prompts)} test prompts per model\n")

    # Test each model sequentially
    for model_name in models:
        await test_model(model_name, test_prompts)

    print(f"\n{'='*80}")
    print(f"✨ Completed testing all {len(models)} models with {len(test_prompts)} prompts each!")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    asyncio.run(main())
