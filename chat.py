"""Small terminal chat for demos: type a question, see the answer and its section.

Run:  python chat.py      (type 'exit' or press Enter on an empty line to stop)
"""
from assistant import answer


def main() -> None:
    print("HR Policy Assistant. Ask a question, or type 'exit' to stop.")
    while True:
        try:
            question = input("\nAsk> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question or question.lower() in {"exit", "quit"}:
            break
        result = answer(question)
        print("Answer :", result["answer"])
        print("Section:", result["section"])


if __name__ == "__main__":
    main()
