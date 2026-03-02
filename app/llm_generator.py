import os
import re
from openai import OpenAI

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ✅ Constant Footer
FOOTER = """
<div style="background-color:#000000; text-align:center; padding:25px 10px;">
  
  <a href="https://www.linkedin.com/company/joes-solutions/" target="_blank" style="display:inline-block;">
    <img src="https://cdn-icons-png.flaticon.com/512/145/145807.png" 
         alt="LinkedIn" 
         width="26" 
         height="26" 
         style="display:block;">
  </a>

</div>
"""

# ✅ Default Hero Image (always on top)
DEFAULT_BANNER = """
<div style="text-align:center;margin:20px 0;">
  <img src="https://res.cloudinary.com/dmynjsfu9/image/upload/v1720190134/dessert_nbkgdo.jpg"
       alt="JOE'S SOLUTIONS"
       style="width:100%;max-width:600px;border-radius:10px;display:block;margin:auto;">
</div>
"""

def clean_html_output(raw_output: str) -> str:
    """Clean model output to ensure valid HTML."""
    cleaned = re.sub(r"```(?:html)?", "", raw_output, flags=re.IGNORECASE)
    cleaned = re.sub(r"```", "", cleaned)
    match = re.search(r"(<html[\s\S]*|<table[\s\S]*)", cleaned, re.IGNORECASE)
    if match:
        cleaned = match.group(1)
    if "<html" not in cleaned.lower():
        cleaned = f"<html><body>{cleaned}</body></html>"
    return cleaned.strip()

def fix_image_urls(html: str) -> str:
    """Ensure image links are absolute HTTPS URLs."""
    # Convert relative or empty URLs → Cloudinary absolute paths
    html = re.sub(
        r'src=[\'"](?:\/|static\/)?([^\'"]+)[\'"]',
        r'src="https://res.cloudinary.com/dmynjsfu9/image/upload/\1"',
        html
    )
    # Add inline style if missing
    html = re.sub(
        r'<img(?![^>]*style=)',
        '<img style="display:block;width:100%;max-width:600px;margin:auto;border-radius:8px;"',
        html
    )
    return html

def ensure_footer_and_banner(html: str) -> str:
    """Ensure banner at top and footer at bottom."""
    # Inject banner at top if not present
    if "<img" not in html.lower():
        html = DEFAULT_BANNER + html
    else:
        html = DEFAULT_BANNER + html  # Always keep banner for brand consistency
    # Add footer
    if "</body>" in html.lower():
        html = re.sub(r"</body>", FOOTER + "</body>", html, flags=re.IGNORECASE)
    else:
        html += FOOTER
    return html

def generate_email_content(prompt: str, tone: str = "friendly", language: str = "english"):
    """Generate clean, visual HTML email with image + footer."""
    system_prompt = (
        "You are a professional HTML email designer for Joe's. "
        "Generate full HTML email templates (no markdown, no code blocks). "
        "Include a clear header, main offer section, and call-to-action. "
        "Use tables and inline CSS suitable for Gmail and Outlook."
    )

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            temperature=0.85,
        )

        raw_output = response.choices[0].message.content.strip()
        html = clean_html_output(raw_output)
        html = fix_image_urls(html)
        html = ensure_footer_and_banner(html)

        # ⚠️ Do NOT use premailer for preview — keeps images safe
        return {"subject": "Generated Email Template", "html_body": html}

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"subject": "Error", "html_body": f"<h3 style='color:red;'>Error generating email: {e}</h3>"}
