import os
import re
import smtplib
import sys
from email.message import EmailMessage

import requests
from bs4 import BeautifulSoup

DEFAULT_PRODUCT_URL = (
    "https://www.amazon.in/Mr-White-Detergent-Powder-Free/dp/B09Y3NXK9H/"
)


def get_env(name: str, required: bool = True, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is not None:
        value = value.strip()

    if required and (value is None or value == ""):
        raise ValueError(f"Missing required environment variable: {name}")

    # For optional variables, treat empty values like "unset" and use default.
    if not required and (value is None or value == ""):
        return default.strip() if isinstance(default, str) else ""

    return value if value is not None else ""


def env_to_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def fetch_product_page(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Connection": "keep-alive",
    }
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.text


def parse_price(page_html: str) -> tuple[str, float]:
    soup = BeautifulSoup(page_html, "lxml")

    title_node = soup.select_one("#productTitle")
    title = title_node.get_text(strip=True) if title_node else "Amazon Product"

    selectors = [
        "span.a-price.aok-align-center .a-offscreen",
        "span.a-price .a-offscreen",
        "span.a-price-whole",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
    ]

    raw_price = ""
    for selector in selectors:
        node = soup.select_one(selector)
        if node:
            raw_price = node.get_text(" ", strip=True)
            if raw_price:
                break

    if not raw_price:
        raise ValueError("Could not find product price on the page.")

    match = re.search(r"(\d[\d,]*\.?\d*)", raw_price.replace("\xa0", " "))
    if not match:
        raise ValueError(f"Failed to parse price value from: {raw_price}")

    price_text = match.group(1).replace(",", "")
    price = float(price_text)

    return title, price


def send_email(
    smtp_host: str,
    smtp_port: int,
    smtp_use_ssl: bool,
    smtp_use_tls: bool,
    smtp_user: str,
    smtp_password: str,
    sender_email: str,
    recipient: str,
    title: str,
    price: float,
    url: str,
) -> None:
    message = EmailMessage()
    message["From"] = sender_email
    message["To"] = recipient
    message["Subject"] = f"Price Drop Alert: Rs {price:.2f}"
    message.set_content(
        "The product price is below your threshold.\n\n"
        f"Product: {title}\n"
        f"Current Price: Rs {price:.2f}\n"
        f"Product URL: {url}\n"
    )

    if smtp_use_ssl:
        smtp_client = smtplib.SMTP_SSL(smtp_host, smtp_port)
    else:
        smtp_client = smtplib.SMTP(smtp_host, smtp_port)

    with smtp_client as smtp:
        smtp.ehlo()
        if smtp_use_tls and not smtp_use_ssl:
            smtp.starttls()
            smtp.ehlo()
        if smtp_user and smtp_password:
            smtp.login(smtp_user, smtp_password)
        smtp.send_message(message)


def main() -> int:
    try:
        product_url = get_env("PRODUCT_URL", required=False, default=DEFAULT_PRODUCT_URL)
        threshold = float(get_env("PRICE_THRESHOLD", required=False, default="600"))
        always_send = env_to_bool("ALWAYS_SEND", default=False)
        smtp_host = get_env("SMTP_HOST", required=False, default="smtp.gmail.com")
        smtp_port = int(get_env("SMTP_PORT", required=False, default="465"))
        smtp_use_ssl = env_to_bool("SMTP_USE_SSL", default=True)
        smtp_use_tls = env_to_bool("SMTP_USE_TLS", default=False)
        smtp_user = get_env("SMTP_USER", required=False, default="")
        smtp_password = get_env("SMTP_PASSWORD", required=False, default="")
        sender_email = get_env("SENDER_EMAIL", required=False, default=smtp_user)
        recipient_email = get_env("RECIPIENT_EMAIL")

        if not sender_email:
            raise ValueError("SENDER_EMAIL is required when SMTP_USER is empty.")

        print(f"Checking price for: {product_url}")
        page_html = fetch_product_page(product_url)
        title, price = parse_price(page_html)

        print(f"Product: {title}")
        print(f"Current Price: Rs {price:.2f}")
        print(f"Threshold: Rs {threshold:.2f}")

        if always_send or price < threshold:
            send_email(
                smtp_host=smtp_host,
                smtp_port=smtp_port,
                smtp_use_ssl=smtp_use_ssl,
                smtp_use_tls=smtp_use_tls,
                smtp_user=smtp_user,
                smtp_password=smtp_password,
                sender_email=sender_email,
                recipient=recipient_email,
                title=title,
                price=price,
                url=product_url,
            )
            if always_send:
                print("ALWAYS_SEND is enabled. Email sent.")
            else:
                print("Price is below threshold. Email sent.")
        else:
            print("Price is not below threshold. No email sent.")

        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
