from pathlib import Path
import zipfile, textwrap

root = Path("/mnt/data/whatsapp-personalized-sender")
files = {
"requirements.txt": """fastapi>=0.115.0
uvicorn[standard]>=0.30.0
python-multipart>=0.0.9
jinja2>=3.1.4
python-dotenv>=1.0.1
requests>=2.32.0
""",
".env.example": """# Meta WhatsApp Cloud API credentials
WHATSAPP_ACCESS_TOKEN=your_permanent_or_temporary_access_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
WHATSAPP_API_VERSION=vXX.X
# Use the API version currently supported by your Meta app.
# Optional: set true only while testing; no messages are sent.
DRY_RUN=true
""",
".gitignore": """.env
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/
.DS_Store
""",
"app/__init__.py": "",
"app/config.py": """import os
from dotenv import load_dotenv

load_dotenv()

ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
API_VERSION = os.getenv("WHATSAPP_API_VERSION", "")
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
""",
"app/whatsapp.py": """import re
import requests
from app.config import ACCESS_TOKEN, PHONE_NUMBER_ID, API_VERSION, DRY_RUN

def normalize_phone(value: str) -> str:
    # WhatsApp Cloud API expects country code + number, digits only.
    phone = re.sub(r"\\\\D", "", value or "")
    if not 8 <= len(phone) <= 15:
        raise ValueError("Phone must include country code (8–15 digits).")
    return phone

def render_message(template: str, contact: dict) -> str:
    allowed = {"name", "company", "service", "custom"}
    values = {k: str(contact.get(k, "")) for k in allowed}
    try:
        return template.format(**values)
    except KeyError as exc:
        raise ValueError(f"Unknown template field: {exc.args[0]}") from exc

def send_text_message(to: str, body: str) -> dict:
    if DRY_RUN:
        return {"dry_run": True, "to": to, "message_preview": body}
    if not all([ACCESS_TOKEN, PHONE_NUMBER_ID, API_VERSION]):
        raise RuntimeError("Set WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_API_VERSION.")
    url = f"https://graph.facebook.com/{API_VERSION}/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {ACCESS_TOKEN}", "Content-Type": "application/json"}
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": body}
    }
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    if not response.ok:
        raise RuntimeError(f"WhatsApp API error {response.status_code}: {response.text}")
    return response.json()
""",
"app/main.py": """import csv
import io
import time
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse
from app.whatsapp import normalize_phone, render_message, send_text_message

app = FastAPI(title="WhatsApp Personalized Sender", version="1.0.0")

PAGE = '''
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WhatsApp Personalized Sender</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0b1220;color:#e8eef9;font:15px system-ui}
main{max-width:900px;margin:40px auto;padding:24px}.panel{background:#121d31;border:1px solid #263750;border-radius:16px;padding:22px;margin:16px 0}
h1{font-size:30px;margin:0 0 8px}.muted{color:#a9b8ce}.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
label{display:block;font-weight:600;margin:12px 0 6px}input,textarea{width:100%;padding:12px;border-radius:9px;border:1px solid #354762;background:#0b1527;color:#fff}
textarea{min-height:130px}button{background:#25d366;color:#05210f;font-weight:800;border:0;padding:13px 18px;border-radius:9px;cursor:pointer;margin-top:14px}
.notice{padding:12px;background:#26334a;border-radius:9px;color:#d8e4f6}pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:650px){.grid{grid-template-columns:1fr}main{margin:10px;padding:14px}}
</style></head><body><main>
<h1>WhatsApp Personalized Sender</h1><p class="muted">Send individually personalized messages to opted-in contacts through the official WhatsApp Cloud API.</p>
<div class="panel"><div class="notice"><b>Consent & policy:</b> Upload only contacts who explicitly agreed to receive WhatsApp messages from you. Outside the customer-service window, use an approved message template. Do not use this tool for unsolicited bulk messaging.</div>
<form action="/send" method="post" enctype="multipart/form-data">
<label>Contacts CSV</label><input type="file" name="csv_file" accept=".csv" required>
<p class="muted">Required column: phone. Optional: name, company, service, custom. Include country code, e.g. 919876543210.</p>
<label>Personalized message</label><textarea name="message_template" required>Hello {name}, I’m reaching out from Intellexa. We can help {company} with {service}. Would you be interested in learning more?</textarea>
<p class="muted">Placeholders: {name}, {company}, {service}, {custom}. Messages are sent separately, not as a group.</p>
<label>Maximum recipients (up to 20)</label><input type="number" name="limit" min="1" max="20" value="20">
<label><input type="checkbox" name="confirm_consent" value="yes" required style="width:auto"> I confirm every recipient opted in to receive this message.</label>
<label><input type="checkbox" name="confirm_template" value="yes" required style="width:auto"> I confirm the message follows WhatsApp policies and uses an approved template when required.</label>
<button type="submit">Preview / Send Messages</button>
</form></div>
<div class="panel"><b>CSV example</b><pre>phone,name,company,service,custom
919876543210,Amit,ABC Store,website,interested in online orders
919812345678,Riya,Style Boutique,Instagram automation,asked for pricing</pre>
<p class="muted">Keep DRY_RUN=true in .env to preview without sending. Switch to false only after testing and configuring Meta credentials.</p></div>
</main></body></html>
'''

@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE

@app.post("/send", response_class=HTMLResponse)
async def send(
    csv_file: UploadFile = File(...),
    message_template: str = Form(...),
    limit: int = Form(20),
    confirm_consent: str = Form(...),
    confirm_template: str = Form(...)
):
    if confirm_consent != "yes" or confirm_template != "yes":
        raise HTTPException(400, "Required confirmations missing.")
    if not 1 <= limit <= 20:
        raise HTTPException(400, "Limit must be between 1 and 20.")
    if not csv_file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Please upload a CSV file.")
    raw = await csv_file.read()
    try:
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception as exc:
        raise HTTPException(400, f"Could not read CSV: {exc}")
    if not rows or "phone" not in rows[0]:
        raise HTTPException(400, "CSV must include a 'phone' column.")

    results = []
    for row in rows[:limit]:
        try:
            phone = normalize_phone(row.get("phone", ""))
            message = render_message(message_template, row)
            result = send_text_message(phone, message)
            results.append({"phone": phone, "status": "PREVIEW" if result.get("dry_run") else "SENT",
                            "message": message, "response": result})
            # Small pacing delay; this is not a bypass for platform limits.
            if not result.get("dry_run"):
                time.sleep(1.0)
        except Exception as exc:
            results.append({"phone": row.get("phone", ""), "status": "FAILED", "error": str(exc)})

    rows_html = "".join(
        f"<tr><td>{r['phone']}</td><td>{r['status']}</td><td><pre>{r.get('message', r.get('error',''))}</pre></td></tr>"
        for r in results
    )
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><title>Results</title>
    <style>body{{font:15px system-ui;background:#0b1220;color:#eee;padding:25px}}table{{width:100%;border-collapse:collapse}}td,th{{padding:10px;border:1px solid #344}}a{{color:#25d366}}</style></head>
    <body><h1>Message results</h1><p>Processed {len(results)} contact(s). Check each status below.</p>
    <table><tr><th>Phone</th><th>Status</th><th>Message / error</th></tr>{rows_html}</table><p><a href="/">Back</a></p></body></html>""")
""",
"README.md": """# WhatsApp Personalized Sender (up to 20 contacts)

A small FastAPI web app that reads a CSV and creates a separate personalized WhatsApp message for each opted-in contact using Meta's official WhatsApp Cloud API.

## Important policy and setup notes
- Only message people who have explicitly opted in to receive WhatsApp messages from your business.
- Do not use purchased, scraped, or otherwise unsolicited contact lists.
- Outside the 24-hour customer-service window, business-initiated messages generally require an approved WhatsApp message template. This demo sends text messages and is intended for the permitted customer-service window; adapt it to an approved template flow for outbound campaigns.
- Respect opt-outs immediately and maintain your own suppression list. This starter app does not yet persist opt-outs or delivery-status webhooks.
- Do not use unofficial WhatsApp Web automation, browser scripts, or personal-account bulk senders.
- Review Meta's current WhatsApp Business Messaging Policy, pricing, and rate limits before production use.

## Requirements
- Python 3.12
- Meta WhatsApp Business Platform / Cloud API access
- A registered WhatsApp Business phone number and access token

## Install (Windows PowerShell)
```powershell
py -3.12 -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill `.env` with your Meta Cloud API access token, Phone Number ID, and the Graph API version currently supported by your Meta app. Keep `DRY_RUN=true` first.

## Run
```powershell
uvicorn app.main:app --reload
```
Visit http://127.0.0.1:8000.

## CSV format
```csv
phone,name,company,service,custom
919876543210,Amit,ABC Store,website,interested in online orders
919812345678,Riya,Style Boutique,Instagram automation,asked for pricing
```
Phone numbers must include country code, digits only or with punctuation. Supported template fields: `{name}`, `{company}`, `{service}`, `{custom}`.

## Dry run then send
1. Keep `DRY_RUN=true` and upload a small test CSV. This previews messages without contacting anyone.
2. Verify the content and consent.
3. Set `DRY_RUN=false` only after configuring valid Meta credentials and ensuring each recipient is eligible to receive the message.
4. Restart the server and submit.

## Production hardening
Add authentication, encrypted secrets, persistent consent records, an opt-out/suppression list, approved-template support, webhook handling for delivery and inbound STOP requests, audit logs, per-recipient idempotency, and robust rate-limit/retry handling. Never treat a successful API response as proof that a message was delivered.
"""
}
for rel, content in files.items():
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")

zip_path = Path("/mnt/data/whatsapp-personalized-sender.zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    for p in root.rglob("*"):
        if p.is_file():
            z.write(p, p.relative_to(root.parent))
print(f"Created {zip_path}")
