from openai import OpenAI

client = OpenAI(base_url="http://localhost:8765/v1", api_key="not-needed-yet")
stream = client.chat.completions.create(
    model="qwen3:4b-instruct", stream=True,
    messages=[{"role": "user", "content": "What laptop do I use?"}],
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)
print()
