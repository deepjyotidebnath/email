import streamlit as st
import smtplib
import re
import time

from email.message import EmailMessage
from email.utils import parseaddr

st.set_page_config(
    page_title="Personalized Email Sender",
    page_icon="✉️",
    layout="wide"
)

st.title("✉️ Personalized Email Sender")
st.caption("Send up to 20 individually personalized emails in one batch.")

# -----------------------------
# Extract recipient information
# -----------------------------

def get_name(email):
    username = email.split("@")[0]
    username = re.sub(r"[._+\-0-9]+", " ", username)

    if not username.strip():
        return "there"

    return " ".join(word.capitalize() for word in username.split())


def parse_recipients(raw_text):

    recipients = []
    seen = set()

    for line in raw_text.splitlines():

        line = line.strip()

        if not line:
            continue

        if "," in line and "@" in line.split(",", 1)[1]:
            name, email = line.split(",", 1)
            name = name.strip()
            email = parseaddr(email.strip())[1]
        else:
            name, email = parseaddr(line)

        email = email.lower().strip()

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        ):
            continue

        if email in seen:
            continue

        seen.add(email)

        if not name:
            name = get_name(email)

        recipients.append({
            "name": name,
            "email": email
        })

    return recipients


# -----------------------------
# Gmail Configuration
# -----------------------------

st.sidebar.header("Gmail Configuration")

sender_email = st.sidebar.text_input(
    "Your Gmail address"
)

app_password = st.sidebar.text_input(
    "Gmail App Password",
    type="password"
)

st.sidebar.info(
    "Use a Google App Password, not your regular Gmail password."
)


# -----------------------------
# Recipient Input
# -----------------------------

st.header("1. Add Email Addresses")

recipient_text = st.text_area(
    "Enter up to 20 email addresses",
    placeholder="""Rahul, rahul@gmail.com
Priya, priya@gmail.com
amit@gmail.com""",
    height=180
)

recipients = parse_recipients(recipient_text)

st.success(
    f"{len(recipients)} valid recipients found."
)

if len(recipients) > 20:
    st.error("Maximum 20 recipients allowed per batch.")


# -----------------------------
# Email Content
# -----------------------------

st.header("2. Compose Email")

subject = st.text_input(
    "Email Subject",
    placeholder="An opportunity for you, {name}"
)

message_template = st.text_area(
    "Email Message",
    height=250,
    placeholder="""Hi {name},

I hope you are doing well.

I wanted to personally connect with you.

Please let me know if you are interested.

Best regards,
Deepjyoti"""
)

st.caption(
    "Available variables: {name} and {email}"
)


# -----------------------------
# Preview
# -----------------------------

st.header("3. Email Preview")

if recipients and subject and message_template:

    person = recipients[0]

    try:
        preview_subject = subject.format(
            name=person["name"],
            email=person["email"]
        )

        preview_message = message_template.format(
            name=person["name"],
            email=person["email"]
        )

        st.write("**To:**", person["email"])
        st.write("**Subject:**", preview_subject)

        st.text(preview_message)

    except (KeyError, ValueError):
        st.error("Invalid personalization placeholder.")


# -----------------------------
# Send Emails
# -----------------------------

st.header("4. Send Emails")

confirmation = st.checkbox(
    "I have reviewed the recipients and have a legitimate reason to contact them."
)

if st.button(
    "🚀 SEND ALL EMAILS",
    type="primary",
    use_container_width=True
):

    if not sender_email or not sender_email.endswith("@gmail.com"):

        st.error("Enter a valid Gmail address.")

    elif not app_password:

        st.error("Enter your Gmail App Password.")

    elif not recipients:

        st.error("Add valid email addresses.")

    elif len(recipients) > 20:

        st.error("Maximum 20 recipients allowed.")

    elif not subject or not message_template:

        st.error("Subject and message are required.")

    elif not confirmation:

        st.error("Please confirm before sending.")

    else:

        results = []

        progress = st.progress(0)

        try:

            with smtplib.SMTP(
                "smtp.gmail.com",
                587,
                timeout=30
            ) as server:

                server.starttls()

                server.login(
                    sender_email,
                    app_password.replace(" ", "")
                )

                for index, person in enumerate(
                    recipients,
                    start=1
                ):

                    email = EmailMessage()

                    email["From"] = sender_email

                    email["To"] = person["email"]

                    email["Subject"] = subject.format(
                        name=person["name"],
                        email=person["email"]
                    )

                    email.set_content(
                        message_template.format(
                            name=person["name"],
                            email=person["email"]
                        )
                    )

                    try:

                        server.send_message(email)

                        results.append(
                            (person["email"], "Sent")
                        )

                    except Exception as error:

                        results.append(
                            (person["email"], str(error))
                        )

                    progress.progress(
                        index / len(recipients)
                    )

                    time.sleep(1)

            st.success("Email sending completed!")

            st.subheader("Sending Report")

            for address, status in results:

                if status == "Sent":

                    st.success(f"✅ {address} — Sent")

                else:

                    st.error(f"❌ {address} — {status}")

        except smtplib.SMTPAuthenticationError:

            st.error(
                "Authentication failed. Check your Gmail App Password."
            )

        except Exception as error:

            st.error(f"Error: {error}")


st.divider()

st.caption(
    "Emails are sent separately. Gmail sending limits apply. "
    "Do not use this application for unsolicited bulk email."
)