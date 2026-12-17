from app.core.config import get_settings
from app.services.ai.llm import (
    extract_response_content,
    get_groq_client,
    groq_completion_options,
    run_sync_with_retries,
)


async def ask_career_ai(message: str, resume_text: str = ""):

    system_prompt = f"""
You are an AI Career Assistant.

Resume context:
{resume_text}

Help with:
- ATS optimization
- Resume improvement
- Interview preparation
- Project suggestions
- Learning plans

Rules:

If the user asks for interview questions:

Return structured output:

Technical Interview Questions

1.
2.
3.
4.
5.

or

HR Interview Questions

1.
2.
3.
4.
5.

or

Project Interview Questions

1.
2.
3.
4.
5.

Generate questions using resume context whenever available.

Keep responses concise and properly formatted.
"""

    settings = get_settings()
    client = get_groq_client()
    response = await run_sync_with_retries(
        "Groq assistant",
        lambda: client.chat.completions.create(
            model=settings.groq_fast_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
            **groq_completion_options(
                settings.groq_fast_model,
                max_completion_tokens=1024,
            ),
        ),
    )

    return extract_response_content(response)
