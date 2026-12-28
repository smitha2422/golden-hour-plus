import os
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

client = Client(os.getenv("TWILIO_SID"), os.getenv("TWILIO_AUTH_TOKEN"))

candidate_from = ["+14302373549", "+17343367650"]
target_number = "+917892204388"

for from_number in candidate_from:
    print(f"\nCalling {target_number} from {from_number}...")
    try:
        call = client.calls.create(
            url="http://demo.twilio.com/docs/voice.xml",
            to=target_number,
            from_=from_number
        )
        print(f"  -> SUCCESS! Call SID: {call.sid} | Status: {call.status}")
    except Exception as e:
        print(f"  -> FAILED: {e}")
