"""
Image-to-Text & OCR engine supporting scanned notes, diagrams, and slide screenshots.
Includes PIL preprocessing, pytesseract local OCR, and LM Studio Vision API fallback.
"""
import base64
import logging
from io import BytesIO
from pathlib import Path
from typing import Union, Optional
from PIL import Image, ImageEnhance, ImageFilter

logger = logging.getLogger(__name__)


def preprocess_image_for_ocr(img: Image.Image) -> Image.Image:
    """
    Applies standard contrast enhancement and thresholding to improve OCR accuracy
    on photographed or scanned student notes.
    """
    # Convert to grayscale
    img_gray = img.convert("L")
    
    # Enhance contrast
    enhancer = ImageEnhance.Contrast(img_gray)
    img_enhanced = enhancer.enhance(1.8)
    
    # Mild sharpening
    img_sharp = img_enhanced.filter(ImageFilter.SHARPEN)
    
    return img_sharp


def extract_text_via_tesseract(img: Image.Image) -> str:
    """Extracts text using pytesseract if available."""
    try:
        import pytesseract
        processed = preprocess_image_for_ocr(img)
        text = pytesseract.image_to_string(processed)
        return text.strip()
    except ImportError:
        logger.debug("pytesseract is not installed.")
        return ""
    except Exception as e:
        logger.debug(f"Tesseract OCR failed: {e}")
        return ""


def extract_text_via_lm_studio_vision(
    img: Image.Image,
    lm_studio_url: Optional[str] = None,
    model_name: Optional[str] = None
) -> str:
    """
    Fallback method: Transcribes text using an active Vision LLM
    hosted in LM Studio if the user has one loaded.
    """
    if not lm_studio_url:
        return ""
    try:
        import httpx
        buffered = BytesIO()
        img.save(buffered, format="JPEG", quality=85)
        img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
        
        target_model = model_name or "default"
        payload = {
            "model": target_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract and transcribe all readable text, notes, equations, and diagrams from this image verbatim. Do not add conversational commentary."},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{img_b64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.0
        }
        
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(f"{lm_studio_url.rstrip('/')}/chat/completions", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.debug(f"LM Studio vision extraction failed or not configured: {e}")
    
    return ""


def extract_text_from_image(
    image_source: Union[str, Path, Image.Image],
    lm_studio_url: Optional[str] = None,
    vision_model_name: Optional[str] = None
) -> str:
    """
    Main image-to-text extraction function.
    Tries Tesseract OCR first; falls back to LM Studio Vision if configured.
    """
    if isinstance(image_source, (str, Path)):
        img_path = Path(image_source)
        if not img_path.exists():
            raise FileNotFoundError(f"Image not found at {img_path}")
        img = Image.open(str(img_path))
    else:
        img = image_source

    # 1. Try local Tesseract OCR
    text = extract_text_via_tesseract(img)
    if text and len(text) > 15:
        return text

    # 2. Try LM Studio Vision if URL provided
    if lm_studio_url:
        vision_text = extract_text_via_lm_studio_vision(img, lm_studio_url, vision_model_name)
        if vision_text:
            return vision_text

    # Return whatever tesseract got or empty string with fallback notice
    return text if text else ""

