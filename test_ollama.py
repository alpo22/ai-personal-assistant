import ollama

response = ollama.chat(
    model="qwen2.5:3b",
    messages=[
        {
            "role": "user",
            "content": "Introduce yourself as my personal computer assistant in one sentence."
        }
    ]
)

print(response["message"]["content"])
