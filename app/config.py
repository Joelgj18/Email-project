import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SMTP_HOST = os.getenv("SMTP_HOST")
    SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "Mailer")
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:9500/0")

