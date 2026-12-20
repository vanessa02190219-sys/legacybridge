import sys, os
import requests
import pandas as pd

MONTH = sys.argv[1]
COMPANY = os.environ.get("COMPANY_ID", "A公司")
OUT = "C:/data/receipts/2024-06/回单汇总.xlsx"

url = "http://192.168.1.100:8080/api/receipts"
r = requests.get(url, params={"company": COMPANY, "month": MONTH})
df = pd.DataFrame(r.json())
df.to_excel(OUT, index=False)
print("done", len(df))
