import smtplib
import redis, os, uuid, mimetypes, dns.resolver, re
from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.mime.application import MIMEApplication
from email.utils import make_msgid
from email_validator import validate_email, EmailNotValidError
from urllib.parse import quote
from .config import Config

# --------------------------------------------------------------------
# Redis + Timezone Setup
# --------------------------------------------------------------------
redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://redis9600:9600/0"))
IST = ZoneInfo("Asia/Kolkata")

# --------------------------------------------------------------------
# Disposable / Spam Domains
# --------------------------------------------------------------------
DISPOSABLE_DOMAINS = {
    "tempmail", "mailinator", "yopmail", "10minutemail", "guerrillamail",
    "sharklasers", "dispostable", "spamgourmet", "trashmail", "fakeinbox"
}

# --------------------------------------------------------------------
# Email Validator
# --------------------------------------------------------------------
def validate_email_address(email: str) -> str:
    """Return 'valid', 'invalid', or 'spam'."""
    try:
        valid = validate_email(email, check_deliverability=False)
        domain = valid.domain.lower()

        if any(bad in domain for bad in DISPOSABLE_DOMAINS):
            print(f"🚫 Spam domain detected: {domain}")
            return "spam"

        try:
            resolver = dns.resolver.Resolver()
            resolver.timeout = 3
            resolver.lifetime = 3
            resolver.nameservers = ["8.8.8.8", "1.1.1.1"]
            answers = resolver.resolve(domain, "MX")
            if not answers:
                print(f"❌ No MX record for {domain}")
                return "invalid"
        except Exception as ex:
            print(f"❌ MX lookup failed for {domain}: {ex}")
            return "invalid"

        return "valid"

    except EmailNotValidError:
        print(f"❌ Invalid format: {email}")
        return "invalid"

# --------------------------------------------------------------------
# Add Click Tracking Links
# --------------------------------------------------------------------
def add_click_tracking(html: str, email_id: str) -> str:
    """Wraps all <a href> links with redirect endpoint for click tracking."""
    def replace_link(match):
        original = match.group(1)
        safe_url = quote(original, safe="")
        return f'href="http://localhost:8500/redirect/{email_id}?url={safe_url}"'
    return re.sub(r'href="([^"]+)"', replace_link, html)

# --------------------------------------------------------------------
# ✉️ SMTP Sender with Auto Pixel Tracking
# --------------------------------------------------------------------
def send_email_smtp(to_emails, subject, html_body, image_paths=None, attachment_paths=None):
    """Send HTML email with auto open-tracking + click-tracking."""
    if isinstance(to_emails, str):
        to_emails = [e.strip() for e in to_emails.split(",") if e.strip()]

    image_paths = image_paths or []
    attachment_paths = attachment_paths or []

    try:
        with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT) as server:
            if Config.SMTP_USE_TLS:
                server.starttls()
            server.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)

            for email in to_emails:
                email_id = str(uuid.uuid4())
                now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S %Z")

                validation_status = validate_email_address(email)
                redis_client.hset(
                    f"email:{email_id}",
                    mapping={
                        "to": email,
                        "subject": subject,
                        "status": validation_status,
                        "validated_at": now_ist,
                        "sent_at": now_ist,
                    },
                )

                if validation_status != "valid":
                    print(f"⚠️ Skipped sending to {email} ({validation_status})")
                    continue

                # --- Compose message ---
                msg = MIMEMultipart("mixed")
                msg["From"] = f"{Config.SMTP_FROM_NAME} <{Config.SMTP_FROM_EMAIL}>"
                msg["To"] = email
                msg["Subject"] = subject

                # Auto-inject tracking pixel + click-tracking
                html_with_links = add_click_tracking(html_body, email_id)
                tracking_pixel = f"<img src='http://localhost:8500/track/{email_id}.png' width='1' height='1' style='display:none;'>"
                html_final = f"{html_with_links}{tracking_pixel}"

                alt = MIMEMultipart("alternative")
                alt.attach(MIMEText(html_final, "html"))
                msg.attach(alt)

                # Inline images
                for path in image_paths:
                    if os.path.exists(path):
                        with open(path, "rb") as f:
                            mime_type, _ = mimetypes.guess_type(path)
                            maintype, subtype = (mime_type or "image/jpeg").split("/")
                            img = MIMEImage(f.read(), _subtype=subtype)
                            cid = make_msgid(domain="")[1:-1]
                            img.add_header("Content-ID", f"<{cid}>")
                            msg.attach(img)

                # File attachments
                for path in attachment_paths:
                    if os.path.exists(path):
                        with open(path, "rb") as f:
                            part = MIMEApplication(f.read(), Name=os.path.basename(path))
                        part["Content-Disposition"] = f'attachment; filename="{os.path.basename(path)}"'
                        msg.attach(part)

                # --- Send ---
                server.sendmail(Config.SMTP_FROM_EMAIL, email, msg.as_string())

                redis_client.hset(
                    f"email:{email_id}",
                    mapping={"status": "sent", "sent_at": now_ist},
                )
                print(f"✅ Sent to {email} | Tracking ID: {email_id}")

    except Exception as e:
        print(f"❌ SMTP Error: {e}")
