from datetime import datetime, timezone
import os
import uuid

from fastapi import APIRouter, Form, UploadFile, File, HTTPException, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from auth import get_current_user
from models.analysis_model import AnalysisResult
from models.image_model import ImageRecord
from models.user_model import UserRecord
from services.image import validate_image, resize_image_if_needed, save_image
from services.vision import (
    MODEL_TIMEOUT_SECONDS,
    ModelProviderUnavailableError,
    vision_analyse_image,
)
from config.database import analysis_collection, images_collection


router = APIRouter(
    prefix="/analyse",
    tags=["Analyse"]
)


async def process_single_image(
    file: UploadFile,
    current_user: UserRecord,
    batch_id: str | None = None,
    provider: str | None = None,
):
    """Validate, store, and analyze a single uploaded image.

    Args:
        file: The uploaded image to process.

    Raises:
        HTTPException: If the upload has no content type or fails validation.

    Returns:
        A tuple containing the image ID, analysis ID, and disease assessment.
    """

    content = await file.read()
    content_type = file.content_type

    if not content_type:
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload an image.")
    
    validation = validate_image(content, content_type)
    if not validation["is_valid"]:
        raise HTTPException(status_code=400, detail=validation["message"])
    
    processed = resize_image_if_needed(content)
    
    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1] if "." in filename else "jpg"
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    path = save_image(processed, "uploads", unique_name)
    try:
        result = await vision_analyse_image(path, content_type, provider)
    except TimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail=f"The model did not finish the analysis within {MODEL_TIMEOUT_SECONDS} seconds.",
        ) from error
    except ModelProviderUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    image_id = uuid.uuid4().hex
    analysis_id = uuid.uuid4().hex
    created_at = datetime.now(timezone.utc)
    image_record = ImageRecord(
        image_id=image_id,
        user_id=current_user.user_id,
        batch_id=batch_id,
        filename=filename or unique_name,
        stored_filename=unique_name,
        content_type=content_type,
        file_path=path,
        file_size_bytes=len(content),
        width=validation["width"],
        height=validation["height"],
        created_at=created_at,
    )
    analysis_record = AnalysisResult(
        analysis_id=analysis_id,
        user_id=current_user.user_id,
        image_id=image_id,
        batch_id=batch_id,
        analysis_date=created_at,
        **result,
    )

    await run_in_threadpool(
        images_collection.insert_one,
        image_record.model_dump(),
    )
    await run_in_threadpool(
        analysis_collection.insert_one,
        analysis_record.model_dump(mode="json"),
    )

    return result["title"], image_id, analysis_id, result

@router.post("/batch")
async def analyse_images(
    files: list[UploadFile] = File(...),
    current_user: UserRecord = Depends(get_current_user),
    provider: str | None = Form(None),
):
    """Analyze multiple uploaded images.

    Args:
        files: Images to validate and analyze.

    Raises:
        HTTPException: If an upload has an invalid content type or fails validation.

    Returns:
        A response containing a result and upload metadata for each image.
    """

    results = []
    batch_id = uuid.uuid4().hex
    for file in files:
        content_type = file.content_type
        if not content_type or not content_type.startswith("image/"):
            raise HTTPException(status_code=400, detail=f"Invalid file type for {file.filename}.Please upload an image.")
        
        title, image_id, analysis_id, result = await process_single_image(
            file,
            current_user,
            batch_id,
            provider=provider,
        )
        results.append({
            "title": title,
            "image_id": image_id,
            "analysis_id": analysis_id,
            "filename": file.filename,
            "result": result,
            "content_type": file.content_type
        })
    
    
    return {
        "message": "Batch image processing completed.",
        "results": results
    }

@router.post("/")
async def analyse_image(
    file: UploadFile = File(...),
    current_user: UserRecord = Depends(get_current_user),
    provider: str | None = Form(None),
):
    """Analyze a single uploaded image.

    Args:
        file: The image to validate and analyze.

    Raises:
        HTTPException: If the upload has an invalid content type or fails validation.

    Returns:
        A response containing the image filename, analysis, content type, and status message.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload an image.")
    

    title, image_id, analysis_id, result = await process_single_image(
        file,
        current_user,
        provider=provider,
    )
    
    return {
        "title": title,
        "image_id": image_id,
        "analysis_id": analysis_id,
        "filename": file.filename,
        "result": result,
        "content_type": file.content_type,
        "message": "Image recieved and processed for disease detection."
    }
    

@router.get("/analyses")
async def list_analyses(
    current_user: UserRecord = Depends(get_current_user),
):
    def _convert_obj(obj):
        # recursively convert ObjectId to str for JSON serialization
        if isinstance(obj, list):
                return [_convert_obj(v) for v in obj]
        if isinstance(obj, dict):
                new = {}
                for k, v in obj.items():
                    if k == '_id':
                        new['id'] = str(v)
                    else:
                        new[k] = _convert_obj(v)
                return new
        try:
                from bson import ObjectId
                if isinstance(obj, ObjectId):
                    return str(obj)
        except Exception:
                pass
        return obj

    analyses = [
        _convert_obj(doc)
        for doc in analysis_collection.find({"user_id": current_user.user_id})
    ]
    return {"analyses": analyses}


@router.get("/images/{image_id}")
async def get_analysis_image(
    image_id: str,
    current_user: UserRecord = Depends(get_current_user),
):
    image = images_collection.find_one(
        {"image_id": image_id, "user_id": current_user.user_id}
    )
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found.")

    file_path = image.get("file_path")
    if not isinstance(file_path, str) or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Image file not found.")

    return FileResponse(
        path=file_path,
        media_type=image.get("content_type") or "application/octet-stream",
    )


@router.get("/analyses/{analysis_id}")
async def get_analysis_by_id(
    analysis_id: str,
    current_user: UserRecord = Depends(get_current_user),
):
    analyses = []
    cursor = analysis_collection.find(
        {"analysis_id": analysis_id, "user_id": current_user.user_id}
    )
    
    for doc in cursor:
        doc["id"] = str(doc.pop("_id"))
        analyses.append(doc)
    
    return {"analyses": analyses}


