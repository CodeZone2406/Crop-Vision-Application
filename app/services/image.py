import io
import os

from PIL import Image

ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png"]
MAX_IMAGE_DIMENSION = 2048


def validate_image(content: bytes, content_type: str | None) -> dict:
    """Validate an uploaded image's MIME type, size, and readability.

    Args:
        content: The image file contents.
        content_type: The image MIME type supplied with the upload.

    Returns:
        A dictionary containing ``is_valid`` and ``message``. For valid images,
        it also includes the image ``width``, ``height``, and ``size_mb``.

    Raises:
        OSError: If the image data cannot be opened or read by Pillow.
    """
    
    if not content_type or not content_type.startswith("image/"):
        return {"is_valid": False, "message": "Invalid image type"}
    
    if content_type not in ALLOWED_IMAGE_TYPES:
        return {"is_valid": False, "message": "Image type not allowed"}
    
    size_mb = len(content)/(1024 * 1024)
    if size_mb > 15:
        return {"is_valid": False, "message": "Image size exceed 15mb limit"}
    
    image = Image.open(io.BytesIO(content))
    width, height = image.size

    return {
        "is_valid": True,
        "message": "Image is valid",
        "width": width,
        "height": height,
        "size_mb": size_mb
    }

def resize_image_if_needed(content: bytes) -> bytes:
    """Resize an image so neither dimension exceeds the configured maximum.

    Args:
        content: The image file contents.

    Returns:
        The original bytes if the image is within the dimension limit;
        otherwise, the resized image encoded in its original format.

    Raises:
        OSError: If the image data cannot be opened, resized, or encoded.
    """
    image = Image.open(io.BytesIO(content))

    width, height = image.size
    
    if width <= MAX_IMAGE_DIMENSION and height <= MAX_IMAGE_DIMENSION:
        return content
    
    if width > height:
        new_width = MAX_IMAGE_DIMENSION
        new_height = int((MAX_IMAGE_DIMENSION / width) * height)
    else :
        new_height = MAX_IMAGE_DIMENSION
        new_width = int((MAX_IMAGE_DIMENSION / height) * width)
        
    resized_image = image.resize((new_width, new_height))
    output = io.BytesIO()
    resized_image.save(output, format=image.format)
    return output.getvalue()

def save_image(content: bytes, upload_path: str, filename: str) -> str:
    """Save image bytes in the upload directory and return the file path.

    Args:
        content: The image file contents to save.
        upload_path: Directory where the image will be stored. Created if needed.
        filename: Name to use for the saved image file.

    Returns:
        The path to the saved image file.

    Raises:
        OSError: If the directory cannot be created or the file cannot be written.
    """
    os.makedirs(upload_path, exist_ok=True)
    file_path = os.path.join(upload_path, filename)

    with open(file_path, "wb") as f:
        f.write(content)
    return file_path