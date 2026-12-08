import datetime
import os

import pandas as pd
from themefinder.llm import OpenAILLM

from consultations.models import Consultation, Question


def record_run_timestamp(consultation: Consultation) -> None:
    """Record the latest pipeline run while legacy recovery still reads this field."""
    consultation.timestamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d_%H-%M-%S-%f")
    consultation.save(update_fields=["timestamp"])


def load_responses(question: Question) -> pd.DataFrame:
    """Build ThemeFinder response input directly from persisted response rows."""
    responses = []
    for response in question.response_set.select_related("respondent"):
        text = response.text if response.text is not None else response.free_text
        if not text or response.respondent.themefinder_id is None:
            continue
        responses.append({"response_id": response.respondent.themefinder_id, "response": text})
    return pd.DataFrame(responses, columns=["response_id", "response"])


def create_llm(model_name: str) -> OpenAILLM:
    """Create the zero-temperature LLM shared by both pipeline stages."""
    return OpenAILLM(
        model=model_name,
        request_kwargs={"temperature": 0},
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )
