import base64
import os
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from models.analysis_model import AnalysisAssessment

CROP_ANALYSIS_PROMPT = """
    You are an expert agricultural scientist specializing in crop disease detection.
Analyze this image of a crop/plant and provide a detailed disease assessment.


Title requirements:
- Keep the title concise (approximately 5 words).
- Include the crop name and the primary disease or health condition when identifiable.
- Make the title meaningful and distinguishable from other analysis reports.
- Avoid generic titles such as "Crop Analysis" or "Plant Report".


Provide your analysis as a JSON object with exactly this structure:

{
"title": "Short descriptive title for this analysis",
"crop_detected": "Name of the crop or plant visible in the image",
"severity": "healthy" or "mild" or "moderate" or "severe" or "critical",
"diseases": [
        {
            "name": "Disease name",
            "confidence": 0.0 to 1.0,
            "description": "Brief description of the disease and visible symptoms"
        }
    ],
"treatments": [
        {
            "treatment_name": "Name of treatment",
            "treatment_type": "organic" or "chemical" or "preventive",
            "instructions": "Step by step treatment instructions",
            "urgency": "immediate" or "within_week" or "seasonal"
        }
    ],
    "overall_health": "One sentence summary of plant health",
    "additional_notes": "Any other observations or recommendations"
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
                temperature=0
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
    
    response = await model.ainvoke([message])
    return response.model_dump(mode="json") # pyright: ignore[reportAttributeAccessIssue]
