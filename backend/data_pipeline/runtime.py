import os

import pandas as pd
from themefinder.llm import OpenAILLM

from consultations.models import Question


def load_responses(question: Question) -> pd.DataFrame:
    """Build ThemeFinder response input directly from persisted response rows."""
    responses = []
    for response in question.response_set.select_related("respondent"):
        text = response.text if response.text is not None else response.free_text
        if not text or response.respondent.themefinder_id is None:
            continue
        responses.append({"response_id": response.respondent.themefinder_id, "response": text})
    return pd.DataFrame(responses, columns=["response_id", "response"])


def create_llm(model_name: str, request_kwargs: dict[str, object]) -> OpenAILLM:
    """Create the LLM shared by both pipeline stages."""
    return OpenAILLM(
        model=model_name,
        request_kwargs=request_kwargs,
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )
