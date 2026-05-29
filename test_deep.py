import os
import requests
import json
api_key = os.environ.get("COMPANIES_HOUSE_API_KEY")
session = requests.Session()
session.auth = (api_key, "")

def get_pscs(company_number):
    url = f"https://api.company-information.service.gov.uk/company/{company_number}/persons-with-significant-control"
    r = session.get(url)
    if r.status_code == 200:
        return r.json().get("items", [])
    return []

# Monzo Bank Limited
pscs_monzo = get_pscs("09446231")
print("MONZO (09446231) PSCs:")
for p in pscs_monzo:
    print(f"- {p.get('name')} ({p.get('kind')}) Active: {not p.get('ceased')}")
    if p.get('identification'):
        print(f"  Reg No: {p.get('identification').get('registration_number')}")

# Parent
pscs_holding = get_pscs("14785367")
print("\nHOLDING (14785367) PSCs:")
for p in pscs_holding:
    print(f"- {p.get('name')} ({p.get('kind')}) Active: {not p.get('ceased')}")
    if p.get('identification'):
        print(f"  Reg No: {p.get('identification').get('registration_number')}")

