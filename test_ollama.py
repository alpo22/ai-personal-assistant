import ollama

from assistant import MODEL

response = ollama.chat(
    model=MODEL,
    messages=[
        {
            "role": "user",
            "content": "Introduce yourself as my personal computer assistant in one sentence."
        }
    ]
)

print(response["message"]["content"])
