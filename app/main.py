import logging
import time

from config.database import init_db
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("crop_vision_logger")


from routes.analyse import router as analyze_router
from routes.auth_routes import router as auth_router

app = FastAPI(
    title="Crop Vision API",
    description="AI-powered crop disease detection using Gemini Vision. Upload plant photos, get disease diagnosis and treatment plans.",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8501",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
    ],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
  start_time = time.perf_counter()

  # Process the request
  response = await call_next(request)

  # Calculate processing time in milliseconds
  process_time = (time.perf_counter() - start_time) * 1000

  # Log in a Morgan-like format: METHOD /path STATUS - TIME ms
  logger.info(
      f"{request.method} {request.url.path} {response.status_code} -"
      f" {process_time:.2f} ms"
  )

  return response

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
            "GET /analyses/{analysis_id}": "Retrieve the details of a specific analysis by ID",
            "GET /analyse/images/{image_id}": "Retrieve an image belonging to the authenticated user",
            "DELETE /analyse/delete-analysis/{analysis_id}": "Deletes An image belonging to the authenticated user"
        }
    }
