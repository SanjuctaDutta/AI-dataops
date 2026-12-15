import chainlit as cl

from graph.ask import ask


@cl.on_chat_start
async def start():

    await cl.Message(
        content=(
            "# 🤖 AI DataOps Copilot\n\n"
            "I can help you with:\n\n"
            "• Pipeline Analysis\n"
            "• Pipeline Monitoring\n"
            "• Pipeline Optimization\n"
            "• Data Engineering Documentation\n"
            "• Snowflake Loads and Data Quality\n\n"
            "Ask me anything about your ETL pipeline."
        )
    ).send()


@cl.on_message
async def main(message: cl.Message):

    # ask() blocks, so run it in a thread to keep the chat responsive.
    result = await cl.make_async(ask)(message.content)

    await cl.Message(
        content=result["answer"]
    ).send()
