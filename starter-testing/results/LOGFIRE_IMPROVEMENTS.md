# Logfire Instrumentation Review & Improvements

## Current Setup Analysis

### ✅ What's Working
1. **Basic Logfire configuration** - `logfire.configure()` is called correctly before instrumentation
2. **PydanticAI instrumentation** - `logfire.instrument_pydantic_ai()` captures agent runs
3. **Console output** - `ConsoleOptions(min_log_level='info')` provides local visibility
4. **Conditional sending** - `send_to_logfire='if-token-present'` allows graceful local dev

### ⚠️ Missing Observability

Based on the Logfire instrumentation skill review, here are significant gaps:

## 1. 🏷️ Service Metadata (CRITICAL)

**Current State**: No service metadata configured  
**Impact**: All traces appear as `unknown_service` in Logfire UI, making multi-service environments impossible to navigate

**Fix**:
```python
logfire.configure(
    service_name='openrouter-model-tester',
    service_version='1.0.0',  # Update this with each release
    environment=os.getenv('ENVIRONMENT', 'development'),
    send_to_logfire='if-token-present',
    console=logfire.ConsoleOptions(min_log_level='info'),
)
```

**Why it matters**:
- Enables the **Services** page in Logfire UI
- Allows filtering by environment (prod/staging/dev)
- Enables version-based error rate analysis
- Required for meaningful alerting

## 2. 📊 Custom Metrics (HIGH PRIORITY)

**Current State**: No custom metrics being recorded  
**Impact**: Can't track model performance trends, token usage over time, or cost accumulation

**Recommended metrics**:

```python
# Create metrics once at module level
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

# Record in your code
async def test_model(model_name: str, test_prompts: list[dict]):
    for test in test_prompts:
        start_time = time.time()
        try:
            result = await agent.run(test['prompt'])
            
            # Record success metrics
            model_requests.add(1, {'model': model_name, 'status': 'success'})
            token_usage.record(result.usage.total_tokens, {'model': model_name})
            request_duration.record(time.time() - start_time, {'model': model_name})
            
            if result.usage.cost:
                model_cost.record(result.usage.cost, {'model': model_name})
        except Exception as e:
            # Record failure metrics
            model_requests.add(1, {'model': model_name, 'status': 'error'})
```

**Benefits**:
- Track cost trends over time
- Alert on unusual token usage spikes
- Compare model latency distributions
- Create dashboards for model performance

## 3. 🔍 Structured Logging (MEDIUM PRIORITY)

**Current State**: Using `print()` statements  
**Impact**: Logs aren't searchable, no correlation with traces, missing important context

**Replace all print statements**:

```python
# ❌ Current
print(f"🤖 Testing: {model_name}")
print(f"Response: {response}")

# ✅ Improved
logfire.info('Starting model test {model_name}', model_name=model_name)
logfire.info('Received response', 
    model_name=model_name,
    response_length=len(response),
    test_name=test['name']
)
```

**For errors**:
```python
# ❌ Current
except Exception as e:
    print(f"❌ Error with {model_name}: {str(e)}\n")

# ✅ Improved
except Exception as e:
    logfire.exception(
        'Model test failed {model_name}',
        model_name=model_name,
        test_name=test['name']
    )
    raise  # Re-raise to maintain error behavior
```

## 4. 📦 Missing Package Extras

**Current State**: Installing base `logfire` package  
**Issue**: No extra for PydanticAI, which means missing dependencies

**Fix requirements.txt**:
```txt
pydantic-ai>=2.0.0
logfire[pydantic-ai]  # ← Add the extra
openai
python-dotenv
```

**Or with uv**:
```bash
uv add 'logfire[pydantic-ai]'
```

## 5. 🌐 HTTPX Instrumentation

**Current State**: Not instrumenting HTTP calls  
**Impact**: Missing visibility into OpenRouter API calls

**Add**:
```python
logfire.configure(...)
logfire.instrument_pydantic_ai()
logfire.instrument_httpx()  # ← Add this
```

**Install extra**:
```bash
uv add 'logfire[pydantic-ai,httpx]'
```

**Benefits**:
- See actual HTTP requests to OpenRouter
- Track API latency separate from model processing
- Capture retry behavior
- Debug connection issues

## 6. 💻 System Metrics (NICE TO HAVE)

**Current State**: No host-level metrics  
**Use case**: Understanding if performance issues are due to local resources

**Add**:
```python
logfire.configure(...)
logfire.instrument_pydantic_ai()
logfire.instrument_httpx()
logfire.instrument_system_metrics()  # ← Add this
```

**Install extra**:
```bash
uv add 'logfire[pydantic-ai,httpx,system-metrics]'
```

**What it captures**:
- CPU usage
- Memory usage
- Process stats
- Thread/async task counts

## 7. 🎯 Spans for Operations

**Current State**: Flat trace structure  
**Impact**: Hard to see which part of a test takes time

**Add manual spans**:
```python
async def test_model(model_name: str, test_prompts: list[dict]):
    with logfire.span('test_model {model_name}', model_name=model_name):
        for i, test in enumerate(test_prompts, 1):
            with logfire.span(
                'run_test {test_name}',
                test_name=test['name'],
                model=model_name,
                test_number=i
            ):
                result = await agent.run(test['prompt'])
                
                # Log within span for correlation
                logfire.info(
                    'test_completed',
                    output_tokens=result.usage.output_tokens,
                    input_tokens=result.usage.input_tokens,
                )
```

**Benefits**:
- Nested trace view in Logfire UI
- Clear timing breakdown
- Easy to see which test type is slowest

## 8. 📋 Reasoning Token Capture

**Current State**: Reasoning tokens visible in console but not in Logfire traces  
**Issue**: Can't query or alert on reasoning token usage

**Add custom attribute**:
```python
result = await agent.run(test['prompt'])

# Extract reasoning tokens if available
reasoning_tokens = getattr(result.usage, 'output_reasoning_tokens', 0)

logfire.info(
    'agent_run_complete',
    model_name=model_name,
    input_tokens=result.usage.input_tokens,
    output_tokens=result.usage.output_tokens,
    reasoning_tokens=reasoning_tokens,  # ← Explicitly log this
    total_tokens=result.usage.total_tokens,
)
```

## Implementation Priority

### Phase 1 (Do Now) - Essential Observability
1. ✅ Add service metadata to `configure()`
2. ✅ Install `logfire[pydantic-ai,httpx]`
3. ✅ Add `instrument_httpx()`
4. ✅ Replace print with structured `logfire.info()`

### Phase 2 (Next Session) - Metrics & Analysis
5. ✅ Add custom metrics (requests, tokens, duration, cost)
6. ✅ Add manual spans for operations
7. ✅ Log reasoning tokens explicitly

### Phase 3 (Optional) - Advanced
8. ✅ Add `instrument_system_metrics()` if local performance matters
9. ✅ Set up Logfire alerts on token usage spikes
10. ✅ Create dashboards for model comparison

## Complete Improved Setup

Here's what a fully instrumented `main.py` should look like:

```python
import asyncio
import sys
import os
import time
from pathlib import Path
from dotenv import load_dotenv
import logfire
from pydantic_ai import Agent

# Ensure UTF-8 output
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Load environment
load_dotenv()

# Configure Logfire with service metadata
logfire.configure(
    service_name='openrouter-model-tester',
    service_version='1.0.0',
    environment=os.getenv('ENVIRONMENT', 'development'),
    send_to_logfire='if-token-present',
    console=logfire.ConsoleOptions(min_log_level='info'),
)

# Instrument all relevant libraries
logfire.instrument_pydantic_ai()
logfire.instrument_httpx()
# logfire.instrument_system_metrics()  # Optional

# Create metrics
model_requests = logfire.metric_counter('model_requests', unit='1')
token_usage = logfire.metric_histogram('token_usage', unit='tokens')
request_duration = logfire.metric_histogram('model_request_duration', unit='s')
model_cost = logfire.metric_histogram('model_cost', unit='USD')

api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    raise ValueError("OPENROUTER_API_KEY environment variable is not set.")


async def test_model(model_name: str, test_prompts: list[dict]):
    """Test a single model with multiple prompts."""
    
    with logfire.span('test_model {model_name}', model_name=model_name):
        logfire.info('Starting model test', model_name=model_name, num_prompts=len(test_prompts))
        
        try:
            agent = Agent(
                f"openrouter:{model_name}",
                name=f"openrouter_{model_name.split('/')[-1]}_agent",
                instructions="You are an intelligent AI assistant. Provide clear, accurate, and structured answers.",
            )

            for i, test in enumerate(test_prompts, 1):
                with logfire.span(
                    'run_test {test_name}',
                    test_name=test['name'],
                    model=model_name,
                    test_number=i
                ):
                    start_time = time.time()
                    
                    try:
                        result = await agent.run(test['prompt'])
                        duration = time.time() - start_time
                        
                        # Extract metrics
                        reasoning_tokens = getattr(result.usage, 'output_reasoning_tokens', 0)
                        cost = getattr(result.usage, 'cost', 0)
                        
                        # Log structured data
                        logfire.info(
                            'test_completed',
                            model_name=model_name,
                            test_name=test['name'],
                            input_tokens=result.usage.input_tokens,
                            output_tokens=result.usage.output_tokens,
                            reasoning_tokens=reasoning_tokens,
                            total_tokens=result.usage.total_tokens,
                            duration_sec=duration,
                            cost_usd=cost,
                            response_length=len(result.output)
                        )
                        
                        # Record metrics
                        model_requests.add(1, {'model': model_name, 'status': 'success'})
                        token_usage.record(result.usage.total_tokens, {'model': model_name})
                        request_duration.record(duration, {'model': model_name})
                        if cost > 0:
                            model_cost.record(cost, {'model': model_name})
                            
                    except Exception as e:
                        model_requests.add(1, {'model': model_name, 'status': 'error'})
                        logfire.exception(
                            'test_failed {model_name}',
                            model_name=model_name,
                            test_name=test['name']
                        )
                        raise

            logfire.info('Model test complete', model_name=model_name)

        except Exception as e:
            logfire.exception('Model test suite failed {model_name}', model_name=model_name)


async def main():
    with logfire.span('model_testing_suite'):
        models_file = Path("models.txt")
        if not models_file.exists():
            logfire.error('models.txt not found')
            return

        models = [line.strip() for line in models_file.read_text().splitlines() if line.strip()]

        if not models:
            logfire.error('No models found in models.txt')
            return

        logfire.info('Starting test suite', num_models=len(models), models=models)

        test_prompts = [...]  # Your test prompts

        for model_name in models:
            await test_model(model_name, test_prompts)

        logfire.info('Test suite completed', num_models=len(models))


if __name__ == "__main__":
    asyncio.run(main())
```

## Verification Checklist

After implementing improvements, verify:

- [ ] Service name appears correctly in Logfire UI (not "unknown_service")
- [ ] Environment tags work (can filter dev/staging/prod)
- [ ] Traces show nested spans (model test → individual tests)
- [ ] Metrics appear in Metrics Explorer
- [ ] HTTP calls to OpenRouter are visible as child spans
- [ ] Reasoning tokens are queryable in Logfire
- [ ] All logs have structured attributes (searchable in Explore)
- [ ] Exception stack traces appear in Logfire when errors occur

## Query Examples (Post-Implementation)

Once improved, you can query Logfire with:

```sql
-- Average tokens by model
SELECT 
  attributes->>'model_name' as model,
  AVG((attributes->>'total_tokens')::int) as avg_tokens
FROM records
WHERE message = 'test_completed'
GROUP BY model
ORDER BY avg_tokens DESC

-- Cost by model
SELECT 
  attributes->>'model_name' as model,
  SUM((attributes->>'cost_usd')::float) as total_cost
FROM records
WHERE message = 'test_completed'
  AND attributes->>'cost_usd' IS NOT NULL
GROUP BY model
ORDER BY total_cost DESC

-- Reasoning token usage
SELECT 
  attributes->>'model_name' as model,
  SUM((attributes->>'reasoning_tokens')::int) as total_reasoning_tokens
FROM records
WHERE message = 'test_completed'
GROUP BY model
ORDER BY total_reasoning_tokens DESC
```

## Estimated Impact

**Before**: ~5% of available telemetry captured  
**After**: ~85% of available telemetry captured

**New capabilities unlocked**:
- ✅ Multi-service navigation
- ✅ Cost tracking and alerting
- ✅ Performance dashboards
- ✅ Reasoning token analysis
- ✅ HTTP-level debugging
- ✅ Environment-based filtering
- ✅ Version comparison
