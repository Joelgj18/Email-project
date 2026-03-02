from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from .llm_generator import generate_email_content, export_html_file

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

@router.get("/ai-studio", response_class=HTMLResponse)
async def show_ai_studio(request: Request):
    return templates.TemplateResponse("ai_studio.html", {"request": request, "result": None})

@router.post("/ai-studio", response_class=HTMLResponse)
async def generate_email_ui(
    request: Request,
    occasion: str = Form(...),
    tone: str = Form("friendly"),
    language: str = Form("english"),
    content: str = Form(...)
):
    """Render beautiful UI for LLM-based email generation"""
    result = generate_email_content(f"{occasion} | {content}", tone, language)
    filename = export_html_file(result["subject"], result["html_body"])
    return templates.TemplateResponse(
        "ai_studio.html",
        {
            "request": request,
            "result": result,
            "filename": filename,
            "occasion": occasion,
            "tone": tone,
            "language": language,
            "content": content,
        },
    )
