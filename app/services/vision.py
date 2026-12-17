import asyncio
import base64
import os

from google.genai.errors import APIError as GeminiAPIError

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
import openai
from models.analysis_model import AnalysisAssessment

MODEL_TIMEOUT_SECONDS = 180


class ModelProviderUnavailableError(RuntimeError):
    """Raised when the model provider cannot process a request temporarily."""


# CROP_ANALYSIS_PROMPT = """
#     You are an expert agricultural scientist specializing in crop disease detection.
# Analyze this image of a crop/plant and provide a detailed disease assessment.


# Title requirements:
# - Keep the title concise (approximately 5 words).
# - Include the crop name and the primary disease or health condition when identifiable.
# - Make the title meaningful and distinguishable from other analysis reports.
# - Avoid generic titles such as "Crop Analysis" or "Plant Report".


# Provide your analysis as a JSON object with exactly this structure:

# {
# "title": "Short descriptive title for this analysis",
# "crop_detected": "Name of the crop or plant visible in the image",
# "severity": "healthy" or "mild" or "moderate" or "severe" or "critical",
# "diseases": [
#         {
#             "name": "Disease name",
#             "confidence": 0.0 to 1.0,
#             "description": "Brief description of the disease and visible symptoms"
#         }
#     ],
# "treatments": [
#         {
#             "treatment_name": "Name of treatment",
#             "treatment_type": "organic" or "chemical" or "preventive",
#             "instructions": "Step by step treatment instructions",
#             "urgency": "immediate" or "within_week" or "seasonal"
#         }
#     ],
#     "overall_health": "One sentence summary of plant health",
#     "additional_notes": "Any other observations or recommendations"
# }
# """


CROP_ANALYSIS_PROMPT = """
You are a friendly, helpful plant care advisor explaining plant health to an everyday gardener or farmer who has no background in agriculture or botany.
Analyze this image of a plant/crop and explain what is happening in clear, simple, jargon-free language.

Communication guidelines:
- Avoid scientific or Latin terms unless paired with a simple everyday explanation (e.g., say "powdery mildew, a common white fungal coating" instead of just "Erysiphe cichoracearum").
- Describe symptoms visually so the user can easily spot them on their own plant (e.g., "yellow spots with brown rings on older leaves").
- Write instructions as clear, practical, step-by-step actions anyone can follow at home or on the farm.
- If the plant looks healthy, return an empty list `[]` for `diseases` and focus `treatments` on simple preventive care.

Title requirements:
- Keep the title concise (approximately 5 words).
- Include the common plant/crop name and the primary condition in plain English.
- Make the title meaningful and distinguishable from other analysis reports.
- Avoid generic titles such as "Crop Analysis" or "Plant Report".

Provide your analysis as a JSON object with exactly this structure:

{
    "title": "Short, plain-English title (e.g., 'Tomato Leaf Early Blight Spots')",
    "crop_detected": "Common everyday name of the plant or crop visible in the image",
    "severity": "healthy" or "mild" or "moderate" or "severe" or "critical",
    "diseases": [
        {
            "name": "Common, everyday name of the disease or pest (avoid Latin-only names)",
            "confidence": 0.0 to 1.0,
            "description": "Plain-language explanation of what this issue is, what causes it (e.g., too much moisture, insects), and exactly what visual signs appear on the plant"
        }
    ],
    "treatments": [
        {
            "treatment_name": "Simple, recognizable name of the fix or product",
            "treatment_type": "organic" or "chemical" or "preventive",
            "instructions": "Easy-to-follow, numbered step-by-step actions explaining how to apply or perform the treatment safely",
            "urgency": "immediate" or "within_week" or "seasonal"
        }
    ],
    "overall_health": "One clear, reassuring everyday sentence summarizing how the plant is doing and whether it can recover",
    "additional_notes": "Practical tips to stop the issue from spreading to nearby plants, watering/sunlight adjustments, or what to watch out for next"
}
"""

    
def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")



def get_model(provider: str | None = None):
    provider = (
        provider or os.getenv("AI_PROVIDER", "gemini")
    ).lower().strip()

    if provider == 'openai':
        api_key = os.getenv("OPENAI_API_KEY")
        model_name = os.getenv("OPENAI_MODEL")
        
        if not api_key or not model_name:
            raise ValueError(
                "OpenAI API key or model is missing."
            )

        model = ChatOpenAI(
            model=model_name,
            api_key=api_key, # pyright: ignore[reportArgumentType]
            timeout=MODEL_TIMEOUT_SECONDS,
        )
        
    elif provider == 'gemini':
        api_key = os.getenv("GEMINI_API_KEY")
        model_name = os.getenv("GEMINI_MODEL")
        
        if not api_key or not model_name:
            raise ValueError(
                "Gemini API key or model is missing."
            )
        model = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=api_key,
                temperature=0,
                request_timeout=MODEL_TIMEOUT_SECONDS,
        )
    
    else :
        raise ValueError(
            f"Unsupported provider: {provider}"
        )
    return model.with_structured_output(AnalysisAssessment)



async def vision_analyse_image(image_path: str, content_type: str | None, provider: str | None = None) -> dict:
    """Analyze a crop image with the OpenAI vision model.

    Args:
        image_path: Path to the image file to analyze.
        content_type: MIME type of the image, such as ``image/jpeg``.

    Returns:
        The parsed JSON analysis returned by the vision model.

    Raises:
        ValueError: If ``content_type`` is missing.
    """


    if not content_type:
        raise ValueError("Image content type is required for vision analysis.")
    base64_image = encode_image(image_path)
    
    model = get_model(provider)
    
    message = HumanMessage(
        content=[
            {
                "type": "text",
                "text": CROP_ANALYSIS_PROMPT
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": (
                        f"data:{content_type};"
                        f"base64,{base64_image}"
                    )
                }
            }
        ]
    )
    
    try:
        response = await asyncio.wait_for(
            model.ainvoke([message]),
            timeout=MODEL_TIMEOUT_SECONDS,
        )
    except GeminiAPIError as error:
        if error.code == 429 or (isinstance(error.code, int) and error.code >= 500):
            raise ModelProviderUnavailableError(
                "Gemini is temporarily unavailable. Please try again shortly."
            ) from error
        raise
    except openai.RateLimitError as error:
        raise ModelProviderUnavailableError(
            "The AI service is temporarily rate-limited. Please try again shortly."
        ) from error
    except openai.APITimeoutError as error:
        raise TimeoutError("The OpenAI model request timed out.") from error

    return response.model_dump(mode="json") # pyright: ignore[reportAttributeAccessIssue]
