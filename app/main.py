from fastapi import FastAPI, Form, UploadFile, File, BackgroundTasks, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from typing import Optional
import os
import pandas as pd
from io import BytesIO
import redis

from .tasks import send_email_task
from .tracking import router as tracking_router
from .email_service import send_email_smtp, validate_email_address
from .llm_generator import generate_email_content

# ============================================================
# 📨 FASTAPI CONFIGURATION
# ============================================================
app = FastAPI(
    title="📧 Email Automation Suite",
    version="2.8.0",
)

# 👇 Mount static AFTER app is defined
app.mount("/static", StaticFiles(directory="app/static"), name="static")

templates = Jinja2Templates(directory="app/templates")
redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://redis9600:9600/0"))

# ============================================================
# 🏠 DASHBOARD
# ============================================================
@app.get("/", response_class=HTMLResponse)
async def show_dashboard(request: Request):
    """Unified dashboard with AI generator, email sending, and tracking."""
    all_emails = []
    for key in redis_client.scan_iter("email:*"):
        data = redis_client.hgetall(key)
        decoded = {k.decode(): v.decode() for k, v in data.items()}
        decoded["email_id"] = key.decode().split(":")[1]
        all_emails.append(decoded)
    all_emails.sort(key=lambda x: x.get("sent_at", ""), reverse=True)

    tracking_rows = "".join([
        f"""
        <tr class="{'sent' if e.get('status')=='sent' else 'pending' if e.get('status')=='pending' else 'failed'}">
            <td>{e.get('to','-')}</td>
            <td>{e.get('status','-')}</td>
            <td>{e.get('sent_at','-')}</td>
            <td>{e.get('clicked_at','-')}</td>
        </tr>
        """ for e in all_emails
    ]) or "<tr><td colspan='4'>No tracking data yet.</td></tr>"

    html = f"""
    <html>
    <head>
        <title>📧Email Automation Suite</title>
        <style>
            body {{
                font-family: 'Segoe UI', sans-serif;
                background: #f6f7fb;
                margin: 0; padding: 40px; color: #333;
            }}
            .container {{
                max-width: 1000px; margin: auto;
                background: #fff; padding: 25px 35px;
                border-radius: 10px;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }}
            h1 {{ color: #c60800; text-align: center; margin-bottom: 10px; }}
            .tabs {{ display: flex; justify-content: space-around; flex-wrap: wrap; margin-bottom: 25px; }}
            .tabs button {{
                background: #c60800; color: white; border: none;
                padding: 10px 18px; border-radius: 6px; cursor: pointer; font-weight: bold;
                margin: 5px; transition: 0.3s;
            }}
            .tabs button:hover {{ background: #a20600; }}
            .tab {{ display: none; }}
            .tab.active {{ display: block; animation: fadeIn 0.3s ease-in-out; }}
            @keyframes fadeIn {{ from {{opacity:0;transform:translateY(10px)}} to {{opacity:1;transform:translateY(0)}} }}
            input, textarea, select {{
                width: 100%; padding: 10px; margin-top: 6px;
                border: 1px solid #ccc; border-radius: 6px;
            }}
            form {{ margin-bottom: 20px; }}
            button[type=submit] {{
                background: #c60800; color: white; border: none;
                padding: 12px 20px; border-radius: 6px;
                font-weight: bold; cursor: pointer; width: 100%;
                transition: 0.3s;
            }}
            button[type=submit]:hover {{ background: #a20600; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
            th, td {{ padding: 10px 12px; border: 1px solid #ddd; text-align: left; }}
            th {{ background: #c60800; color: white; }}
            tr:nth-child(even) {{ background: #f9f9f9; }}
            tr.sent td {{ color: green; }}
            tr.pending td {{ color: #d3a100; }}
            tr.failed td {{ color: red; }}
            iframe {{ width: 100%; height: 450px; border-radius: 8px; border: 1px solid #ddd; margin-top: 15px; }}
            .msg {{ font-weight: bold; color: green; margin-top: 10px; }}
        </style>
        <script>
            function showTab(tabId) {{
                document.querySelectorAll('.tab').forEach(t => t.style.display = 'none');
                document.getElementById(tabId).style.display = 'block';
            }}
            window.onload = () => {{
                showTab('ai');
                setInterval(() => {{
                    if (document.getElementById('tracking').style.display !== 'none') {{
                        fetch(window.location.href)
                            .then(r => r.text())
                            .then(html => {{
                                const parser = new DOMParser();
                                const doc = parser.parseFromString(html, 'text/html');
                                const newTable = doc.querySelector('#tracking table');
                                document.querySelector('#tracking table').innerHTML = newTable.innerHTML;
                            }});
                    }}
                }}, 5000);
            }};
            async function submitForm(event, formId, endpoint) {{
                event.preventDefault();
                const form = document.getElementById(formId);
                const formData = new FormData(form);
                const res = await fetch(endpoint, {{ method: "POST", body: formData }});
                const data = await res.json();
                const msgEl = document.getElementById(formId + "-msg");
                msgEl.innerText = data.message || "✅ Sent successfully!";
                msgEl.style.color = "green";
                msgEl.style.opacity = 1;
                setTimeout(() => msgEl.style.opacity = 0, 4000);
            }}
        </script>
    </head>
    <body>
        <div class="container">
            <h1>📧Email Automation Suite</h1>
            <div class="tabs">
                <button onclick="showTab('ai')">✨ AI Generator</button>
                <button onclick="showTab('send')">📤 Send Email</button>
                <button onclick="showTab('bulk')">📊 Bulk Email</button>
                <button onclick="showTab('tracking')">📈 Tracking</button>
            </div>

            <!-- AI GENERATOR -->
            <div id="ai" class="tab active">
                <form action="/ai-generate-email/" method="post">
                    <h2>✨ Generate or Customize Email</h2>

                    <label>Occasion</label>
                    <input name="occasion" placeholder="e.g., Diwali Offer" required>

                    <label>Tone</label>
                    <select name="tone">
                        <option value="friendly">Friendly</option>
                        <option value="formal">Formal</option>
                        <option value="festive">Festive</option>
                        <option value="professional">Professional</option>
                    </select>

                    <label>Language</label>
                    <input name="language" placeholder="e.g., English, Tamil" value="english">

                    <label>Template Style</label>
                    <select name="template_style">
                        <option value="modern">Modern</option>
                        <option value="minimal">Minimal</option>
                        <option value="colorful">Colorful</option>
                        <option value="corporate">Corporate</option>
                        <option value="festive">Festive</option>
                    </select>

                    <label>Content Description</label>
                    <textarea name="content" rows="4" placeholder="Describe your offer or campaign..." required></textarea>

                    <hr style="margin:20px 0;">
                    <h3>🧩 Optional: Provide Your Own Template</h3>
                    <textarea name="custom_template" rows="6" placeholder="Paste your custom HTML or text (optional)..."></textarea>

                    <button type="submit">⚡ Generate Template</button>
                </form>
            </div>

            <!-- SEND EMAIL -->
            <div id="send" class="tab">
                <form id="sendForm" onsubmit="submitForm(event, 'sendForm', '/send-email/')">
                    <h2>📤 Send Quick Email</h2>
                    <label>Recipient(s)</label>
                    <input name="to" placeholder="Comma separated emails" required>
                    <label>Subject</label>
                    <input name="subject" required>
                    <label>Body</label>
                    <textarea name="body" rows="6" placeholder="Plain text or HTML" required></textarea>
                    <button type="submit">📨 Send</button>
                </form>
                <p id="sendForm-msg" class="msg"></p>
            </div>

            <!-- BULK EMAIL -->
            <div id="bulk" class="tab">
                <form id="bulkForm" onsubmit="submitForm(event, 'bulkForm', '/send-bulk-email/')" enctype="multipart/form-data">
                    <h2>📊 Send Bulk Emails</h2>
                    <label>Upload Excel/CSV</label>
                    <input type="file" name="file" accept=".csv,.xlsx" required>
                    <label>Subject</label>
                    <input name="subject" required>
                    <label>HTML Body</label>
                    <textarea name="html_body" rows="4"></textarea>
                    <label>PDF Attachment</label>
                    <input type="file" name="pdf_attachment" accept=".pdf">
                    <button type="submit">🚀 Send Bulk</button>
                </form>
                <p id="bulkForm-msg" class="msg"></p>
            </div>

            <!-- TRACKING -->
            <div id="tracking" class="tab">
                <h2>📈 Email Tracking</h2>
                <table>
                    <tr>
                        <th>Recipient Email</th>
                        <th>Status</th>
                        <th>Delivered Time</th>
                        <th>Clicked At</th>
                    </tr>
                    {tracking_rows}
                </table>
            </div>
        </div>
    </body></html>
    """
    return HTMLResponse(content=html)


# ============================================================
# ✨ AI EMAIL GENERATOR
# ============================================================
@app.post("/ai-generate-email/", response_class=HTMLResponse)
async def ai_generate_email_ui(
    occasion: str = Form(...),
    tone: str = Form("friendly"),
    language: str = Form("english"),
    format: str = Form("html"),
    template_style: str = Form("modern"),
    content: str = Form(...),
    custom_template: Optional[str] = Form(None)
):
    """Generate AI-powered responsive marketing email (HTML preview only)."""
    full_prompt = f"""
Occasion: {occasion}
Tone: {tone}
Language: {language}
Style: {template_style}
Format: {format}

{content}
"""
    if custom_template:
        full_prompt += f"\nUser Provided Template:\n{custom_template.strip()}"

    html_output = generate_email_content(full_prompt, tone, language)
    preview_html = f"""
    <html><body style="font-family:sans-serif;padding:40px;background:#f9f9f9;">
        <h2 style="color:#c60800;">🎨 Generated Email Preview</h2>
        <button onclick="copyHtml()" style="background:#c60800;color:white;padding:10px 20px;border:none;border-radius:6px;">📋 Copy HTML</button>
        <div id="email-content" style="margin-top:20px;padding:20px;border:1px solid #ccc;border-radius:8px;background:white;">
            {html_output['html_body']}
        </div>
        <script>
            function copyHtml() {{
                const content = document.getElementById('email-content').innerHTML;
                navigator.clipboard.writeText(content);
                alert('✅ HTML copied to clipboard!');
            }}
        </script>
    </body></html>
    """
    return HTMLResponse(content=preview_html)


# ============================================================
# ✉️ EMAIL ENDPOINTS
# ============================================================
@app.post("/send-email/")
async def send_email(background_tasks: BackgroundTasks, to: str = Form(...), subject: str = Form(...), body: str = Form(...)):
    background_tasks.add_task(send_email_task.delay, to, subject, body)
    return {"message": f"✅ Queued email to {to}"}


@app.post("/send-bulk-email/")
async def send_bulk_email(background_tasks: BackgroundTasks,
                          file: UploadFile = File(...),
                          subject: str = Form(...),
                          html_body: str = Form(None),
                          pdf_attachment: UploadFile = File(None)):
    content = await file.read()
    try:
        df = pd.read_excel(BytesIO(content)) if file.filename.endswith(".xlsx") else pd.read_csv(BytesIO(content))
    except Exception as e:
        return {"error": f"❌ Failed to read file: {e}"}
    email_col = next((c for c in df.columns if "email" in c.lower()), None)
    if not email_col:
        return {"error": "⚠️ No 'email' column found."}
    emails = df[email_col].dropna().astype(str).tolist()
    valid_emails = [e.strip() for e in emails if validate_email_address(e.strip()) == "valid"]

    attachment_paths = []
    if pdf_attachment and pdf_attachment.filename.endswith(".pdf"):
        upload_dir = "app/static/uploads"; os.makedirs(upload_dir, exist_ok=True)
        pdf_path = os.path.join(upload_dir, pdf_attachment.filename)
        with open(pdf_path, "wb") as f: f.write(await pdf_attachment.read())
        attachment_paths.append(pdf_path)

    background_tasks.add_task(send_email_smtp, valid_emails, subject, html_body, None, attachment_paths)
    return {"message": f"✅ Queued {len(valid_emails)} valid emails for sending."}


# ============================================================
# 6️⃣ TRACKING ROUTER
# ============================================================
app.include_router(tracking_router)
