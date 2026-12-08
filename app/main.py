from fastapi import FastAPI
from config.database import init_db
from dotenv import load_dotenv

load_dotenv()

from routes.auth_routes import router as auth_router
from routes.analyse import router as analyze_router

app = FastAPI(
    title="Crop Vision API",
    description="AI-powered crop disease detection using Gemini Vision. Upload plant photos, get disease diagnosis and treatment plans.",
    version="1.0.0"
)

@app.on_event("startup")
def startup_event():
    init_db()

app.include_router(analyze_router)
app.include_router(auth_router)

@app.get("/")
async def root():
    return {
        "app": "crop-vision",
        "version": "1.0.0",
        "endpoints": {
            "POST /auth/signup": "Create an account with username, email, and password",
            "POST /auth/login": "Sign in with email and password",
            "POST /analyse": "Upload an image for disease detection",
            "POST /analyse/batch": "Upload multiple images for batch disease detection",
            "GET /analyses": "Retrieve a list of all analyses performed",
            "GET /analyses/{analysis_id}": "Retrieve the details of a specific analysis by ID"
        }
    }
