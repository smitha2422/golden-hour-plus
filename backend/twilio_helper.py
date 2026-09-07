import os
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

account_sid = os.getenv("TWILIO_SID") or os.getenv("TWILIO_ACCOUNT_SID")
auth_token = os.getenv("TWILIO_AUTH_TOKEN")

client = Client(account_sid, auth_token)

print(f"Account SID: {account_sid}")

# 1. Check account details
try:
    acc = client.api.accounts(account_sid).fetch()
    print(f"Account Status: {acc.status} | Type: {acc.type}")
except Exception as e:
    print(f"Error fetching account: {e}")

# 2. Check incoming numbers
try:
    incoming = client.incoming_phone_numbers.list()
    print(f"Incoming Numbers count: {len(incoming)}")
    for n in incoming:
        print(f"  • {n.phone_number} ({n.friendly_name})")
except Exception as e:
    print(f"Error: {e}")

# 3. Check outgoing caller IDs via client.validation_requests if possible
print("\n--- Try placing a validation request for +917892204388 ---")
try:
    validation_request = client.validation_requests.create(
        friendly_name="Karna Mobile",
        phone_number="+917892204388"
    )
    print(f"Validation Request Success! Validation Code: {validation_request.validation_code}")
    print("Twilio will call +917892204388 and prompt to enter this code.")
except Exception as e:
    print(f"Validation request error: {e}")
