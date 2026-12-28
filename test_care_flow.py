import urllib.request
import json

base = 'http://127.0.0.1:8000'

# 1. Doctors list
res = urllib.request.urlopen(f'{base}/doctors')
docs = json.loads(res.read().decode())
print(f'Doctors count: {len(docs)}')
for d in docs[:3]:
    print(f" - {d['name']}: {d.get('hospital_affiliation', 'N/A')}")

# 2. General guidance
res = urllib.request.urlopen(f'{base}/general-guidance')
guide = json.loads(res.read().decode())
print(f'Guidance categories: {list(guide.keys())}')

# 3. Create test user profile
req = urllib.request.Request(f'{base}/profile', data=json.dumps({
    'name': 'Ramesh Rao',
    'age': 58,
    'gender': 'Male',
    'known_conditions': 'Post-MI, Hypertension',
    'allergies': 'Penicillin',
    'city': 'Bengaluru'
}).encode(), headers={'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
user = json.loads(res.read().decode())
user_id = user['id']
print(f'Test User ID: {user_id}')

# 4. Create medication
req = urllib.request.Request(f'{base}/medication', data=json.dumps({
    'user_id': user_id,
    'name': 'Atorvastatin',
    'dosage': '20mg',
    'frequency': 'once daily',
    'scheduled_times': '21:00',
    'prescribed_by': 'Dr. C. N. Manjunath',
    'instructions': 'Take after dinner'
}).encode(), headers={'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
med = json.loads(res.read().decode())
print(f"Created Medication: {med['name']} (ID: {med['id']})")

# 5. Log dose
req = urllib.request.Request(f'{base}/medication-log', data=json.dumps({
    'user_id': user_id,
    'medication_id': med['id'],
    'status': 'taken',
    'notes': 'Taken with water'
}).encode(), headers={'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
log = json.loads(res.read().decode())
print(f"Logged Dose: {log['status']}")

# 6. Adherence rate
res = urllib.request.urlopen(f'{base}/medication-adherence/{user_id}')
adh = json.loads(res.read().decode())
print(f'Adherence summary: {adh}')

# 7. Create appointment
req = urllib.request.Request(f'{base}/appointment', data=json.dumps({
    'user_id': user_id,
    'doctor_name': 'Dr. Devi Prasad Shetty',
    'hospital_name': 'Narayana Health City',
    'appointment_date': '2026-10-01T10:30:00',
    'purpose': 'Post-discharge 2-week cardiac follow-up'
}).encode(), headers={'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
appt = json.loads(res.read().decode())
print(f"Created Appointment: {appt['doctor_name']} at {appt.get('hospital') or appt.get('hospital_name')}")

# 8. Create Care Instruction
req = urllib.request.Request(f'{base}/care-instruction', data=json.dumps({
    'user_id': user_id,
    'category': 'diet',
    'instruction': 'Limit daily sodium intake to under 1,500mg as advised by cardiologist',
    'source': 'Dr. C. N. Manjunath (Discharge Summary)'
}).encode(), headers={'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
care = json.loads(res.read().decode())
print(f"Created Care Instruction: {care['category']} - {care['instruction'][:40]}...")

print("\n--- ALL CONTINUOUS CARE ENDPOINTS VALIDATED SUCCESSFULLY ---")
