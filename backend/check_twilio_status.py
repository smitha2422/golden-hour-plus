import os
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

account_sid = os.getenv("TWILIO_SID") or os.getenv("TWILIO_ACCOUNT_SID")
auth_token = os.getenv("TWILIO_AUTH_TOKEN")

print(f"Twilio Account SID: {account_sid}")

if not account_sid or not auth_token:
    print("Error: Missing Twilio credentials in .env")
    exit(1)

client = Client(account_sid, auth_token)

print("\n--- 1. INCOMING NUMBERS (Outbound From Candidates) ---")
try:
    incoming = client.incoming_phone_numbers.list()
    for num in incoming:
        print(f"  • {num.phone_number} (Friendly: {num.friendly_name}, SID: {num.sid})")
except Exception as e:
    print(f"  Error fetching incoming numbers: {e}")

print("\n--- 2. VERIFIED CALLER IDS (Destination Numbers) ---")
try:
    caller_ids = client.outgoing_caller_ids.list()
    for cid in caller_ids:
        print(f"  • Phone: {cid.phone_number} | Name: {cid.friendly_name} | SID: {cid.sid}")
except Exception as e:
    print(f"  Error fetching verified caller IDs: {e}")

# Check the numbers user mentioned
candidate_numbers = ["+91782204388", "+917892204388", "+917019844239", "+919353905332"]

print("\n--- 3. TEST DIRECT CALL ATTEMPTS ---")
from_number = "+14302373549"
print(f"Using Outbound Caller ID: {from_number}")

for target in candidate_numbers:
    print(f"\nTesting call to: {target} (Length: {len(target.replace('+91', ''))} digits)")
    try:
        call = client.calls.create(
            url="http://demo.twilio.com/docs/voice.xml",
            to=target,
            from_=from_number
        )
        print(f"  -> SUCCESS! Call SID: {call.sid} | Status: {call.status}")
    except Exception as e:
        print(f"  -> FAILED! Error: {e}")
