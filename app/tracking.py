from fastapi import APIRouter, Request, Response, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from datetime import datetime
from zoneinfo import ZoneInfo
import redis, os
from urllib.parse import unquote

router = APIRouter()
redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://redis9600:9600/0"))
IST = ZoneInfo("Asia/Kolkata")

# --- 1️⃣ Email Open Tracker (1x1 pixel) ---
@router.get("/track/{email_id}.png")
async def track_open(email_id: str, request: Request):
    """Triggered when recipient opens the email (tracking pixel)."""
    ip = request.client.host
    key = f"email:{email_id}"
    opened_time = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S %Z")

    data = redis_client.hgetall(key)
    mapping = {"status": "read", "opened_at": opened_time, "ip": ip}

    if data:
        for k, v in data.items():
            k_dec, v_dec = k.decode(), v.decode()
            if k_dec not in mapping:
                mapping[k_dec] = v_dec

    redis_client.hset(key, mapping=mapping)
    print(f"🟢 Open tracked for {email_id} from {ip}")

    # Transparent pixel (1x1 GIF)
    pixel = (
        b"\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00"
        b"\x80\x00\x00\x00\x00\x00\xff\xff\xff!"
        b"\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
        b"\x00\x00\x01\x00\x01\x00\x00\x02\x02"
        b"D\x01\x00;"
    )
    return Response(content=pixel, media_type="image/gif")

# --- 2️⃣ Click Tracker ---
@router.get("/redirect/{email_id}")
async def track_click(email_id: str, url: str = Query(...)):
    """Triggered when a tracked link is clicked."""
    decoded_url = unquote(url)
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S %Z")
    key = f"email:{email_id}"

    data = redis_client.hgetall(key)
    mapping = {"status": "clicked", "clicked_at": now_ist, "clicked_url": decoded_url}

    if data:
        for k, v in data.items():
            k_dec, v_dec = k.decode(), v.decode()
            if k_dec not in mapping:
                mapping[k_dec] = v_dec

    redis_client.hset(key, mapping=mapping)
    print(f"🔵 Click tracked for {email_id}: {decoded_url}")

    return RedirectResponse(url=decoded_url)

# --- 3️⃣ Get Individual Email Status ---
@router.get("/email-status/{email_id}")
async def email_status(email_id: str):
    data = redis_client.hgetall(f"email:{email_id}")
    return {k.decode(): v.decode() for k, v in data.items()} if data else {"error": "not found"}

# --- 4️⃣ List All Emails (JSON) ---
@router.get("/emails")
async def list_emails():
    all_emails = []
    for key in redis_client.scan_iter("email:*"):
        data = redis_client.hgetall(key)
        decoded = {k.decode(): v.decode() for k, v in data.items()}
        decoded["email_id"] = key.decode().split(":")[1]
        all_emails.append(decoded)

    all_emails.sort(key=lambda x: x.get("sent_at", ""), reverse=True)
    return {"count": len(all_emails), "emails": all_emails}

# --- 5️⃣ HTML Dashboard (Auto-refresh + Color-coded) ---
@router.get("/dashboard", response_class=HTMLResponse)
async def tracking_dashboard():
    """Auto-refreshing HTML dashboard with color-coded statuses."""
    all_emails = []
    for key in redis_client.scan_iter("email:*"):
        data = redis_client.hgetall(key)
        decoded = {k.decode(): v.decode() for k, v in data.items()}
        decoded["email_id"] = key.decode().split(":")[1]
        all_emails.append(decoded)

    all_emails.sort(key=lambda x: x.get("sent_at", ""), reverse=True)

    # Summary counters
    summary = {"sent": 0, "read": 0, "clicked": 0, "invalid": 0, "spam": 0, "other": 0}
    for e in all_emails:
        s = e.get("status", "").lower()
        if s in summary:
            summary[s] += 1
        else:
            summary["other"] += 1

    html = f"""
    <html>
    <head>
        <title>📊Email Dashboard</title>
        <meta http-equiv="refresh" content="5">
        <style>
            body {{ font-family: Arial, sans-serif; background:#f8f9fa; padding:20px; }}
            h2 {{ color:#c60800; }}
            .summary {{ margin-bottom:15px; font-weight:600; }}
            .badge {{ padding:6px 12px; border-radius:6px; color:white; font-weight:600; }}
            .sent {{ background:#6c757d; }}
            .clicked {{ background:#007bff; }}
            .invalid {{ background:#dc3545; }}
            .spam {{ background:#ff9800; }}
            table {{ width:100%; border-collapse:collapse; background:white; }}
            th, td {{ padding:10px; border:1px solid #ddd; text-align:left; }}
            th {{ background:#111; color:white; }}
            tr:nth-child(even) {{ background:#f2f2f2; }}
        </style>
    </head>
    <body>
        <h2>📧Email Tracking Dashboard (IST)</h2>
        <div class="summary">
            <span class="badge sent">Sent: {summary['sent']}</span>
            <span class="badge clicked">Clicked: {summary['clicked']}</span>
            <span class="badge invalid">Invalid: {summary['invalid']}</span>
            <span class="badge spam">Spam: {summary['spam']}</span>
            <span style="margin-left:10px;">Total: {len(all_emails)}</span>
        </div>
        <p>Auto-refreshes every 5 seconds. Times shown in IST.</p>
        <table>
            <tr>
                <th>Recipient</th>
                <th>Subject</th>
                <th>Status</th>
                <th>Sent At</th>
                <th>Clicked At</th>
                <th>Clicked URL</th>
                <th>IP</th>
            </tr>
    """

    for e in all_emails:
        status = e.get("status", "sent").lower()
        css = status if status in ["read", "sent", "clicked", "invalid", "spam"] else "sent"
        html += f"""
        <tr>
            <td>{e.get('to','-')}</td>
            <td>{e.get('subject','-')}</td>
            <td class="badge {css}">{status}</td>
            <td>{e.get('sent_at','-')}</td>
            <td>{e.get('clicked_at','-')}</td>
            <td>{e.get('clicked_url','-')}</td>
            <td>{e.get('ip','-')}</td>
        </tr>
        """

    html += """
        </table>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


