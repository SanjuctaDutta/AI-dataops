from graph.ask import ask


def main():

    while True:

        question = input(
            "\nAsk your DataOps question (type 'exit' to quit): "
        ).strip()

        if question.lower() in ["exit", "quit"]:
            print("\nExiting AI DataOps Copilot...")
            break

        if not question:
            continue

        result = ask(question)

        print("\n==============================")
        print("Selected Agent :", result["agent"])
        print("==============================\n")

        print(result["answer"])


if __name__ == "__main__":
    main()
