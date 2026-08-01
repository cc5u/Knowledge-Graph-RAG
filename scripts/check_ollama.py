from ollama import Client


MODEL_NAME = "qwen3.5-9b-32k"
OLLAMA_HOST = "http://localhost:11434"


def main() -> None:
    client = Client(host=OLLAMA_HOST)

    try:
        response = client.chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": "Reply with exactly: PYTHON_OLLAMA_OK",
                }
            ],
            options={
                "temperature": 0,
            },
        )
    except Exception as exc:
        raise SystemExit(
            "Could not contact Ollama. Make sure the Ollama application is running.\n"
            f"Original error: {exc}"
        ) from exc

    print(response.message.content)


if __name__ == "__main__":
    main()
