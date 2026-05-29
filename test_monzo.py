import os
import requests
import json
api_key = os.environ.get("COMPANIES_HOUSE_API_KEY")
session = requests.Session()
session.auth = (api_key, "")
r = session.get("https://api.company-information.service.gov.uk/company/09446231/persons-with-significant-control")
print(json.dumps(r.json(), indent=2))
