from fastapi import APIRouter, Request, Form, UploadFile, File, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from io import BytesIO
import pandas as pd, os

from .email_service import send_email_smtp, validate_email_address
from .llm_generator import generate_email_content, export_html_file
from .tasks import send_email_task
from .tracking import get_all_emails
from datetime import datetime

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Main unified dashboard."""
    emails = get_all_emails()
    return templates.TemplateResponse("dashboard.html", {"request": request, "emails": emails})


@router.post("/generate-ai", response_class=HTMLResponse)
async def generate_ai(request: Request,
                      occasion: str = Form(...),
                      tone: str = Form("friendly"),
                      language: str = Form("english"),
                      content: str = Form(...)):
    result = generate_email_content(f"{occasion} | {content}", tone, language)
    filename = export_html_file(result["subject"], result["html_body"])
    return templates.TemplateResponse("ai_studio.html", {
        "request": request, "result": result, "filename": filename,
        "occasion": occasion, "tone": tone, "language": language, "content": content
    })


@router.post("/send-email", response_class=RedirectResponse)
async def send_email_ui(background_tasks: BackgroundTasks,
                        to: str = Form(...),
                        subject: str = Form(...),
                        body: str = Form(...)):
    background_tasks.add_task(send_email_task.delay, to, subject, body)
    return RedirectResponse(url="/", status_code=303)


@router.post("/send-bulk", response_class=RedirectResponse)
async def send_bulk_ui(background_tasks: BackgroundTasks,
                       file: UploadFile = File(...),
                       subject: str = Form(...),
                       html_body: str = Form(None)):
    content = await file.read()
    df = pd.read_excel(BytesIO(content)) if file.filename.endswith(".xlsx") else pd.read_csv(BytesIO(content))
    emails = [e.strip() for e in df[df.columns[0]].dropna().astype(str).tolist()]
    valid = [e for e in emails if validate_email_address(e) == "valid"]
    background_tasks.add_task(send_email_smtp, valid, subject, html_body)
    return RedirectResponse(url="/", status_code=303)
