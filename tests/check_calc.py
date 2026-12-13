import sys, json
import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_costing.costing.calc import calculate, DEFAULT_SLABS, legalization_charge

settings = {"duty_percent": 6, "duty_incoterms": "DDP", "legalization_incoterms": "DDP",
            "legalization_slabs": [dict(from_amount=a, fixed_amount=b, percent=c) for a, b, c in DEFAULT_SLABS]}

def sheet(incoterm="DDP", mode="Multiply", extra_vendor=False):
    s = {"default_markup_percent": 20, "default_markup_mode": "Multiply",
         "vendors": [{"supplier": "Peroni", "currency": "EUR", "exchange_rate": 4.7, "incoterm": incoterm,
                      "freight": 1000, "other_charges": 1000, "markup_percent": 20, "markup_mode": mode}],
         "items": [{"idx": 1, "supplier": "Peroni", "qty": 1, "vendor_rate": 223.24},
                   {"idx": 2, "supplier": "Peroni", "qty": 50, "vendor_rate": 52.61},
                   {"idx": 3, "supplier": "Peroni", "qty": 2, "vendor_rate": 223.24}]}
    if extra_vendor:
        s["vendors"].append({"supplier": "OME", "currency": "USD", "exchange_rate": 3.64, "incoterm": "CIF",
                             "freight": 500, "other_charges": 0, "markup_percent": 25, "markup_mode": "Divide"})
        s["items"].append({"idx": 4, "supplier": "OME", "qty": 3, "vendor_rate": 1200})
    return calculate(s, settings)

s = sheet()
v = s["vendors"][0]
print(json.dumps(v, indent=1))
print([ (i["selling_rate"], i["selling_amount"], i["landed_rate"]) for i in s["items"]])
print({k: s[k] for k in s if k.startswith("total") or k == "margin_percent"})
print("divide", sheet(mode="Divide")["vendors"][0]["selling_total"])
print("cif", sheet(incoterm="CIF")["vendors"][0]["local_charges"])
m = sheet(extra_vendor=True)
print("multi", [ (x["supplier"], x["selling_total"]) for x in m["vendors"]], m["total_selling"], m["margin_percent"])
print("slabs", [ (x, legalization_charge(x, settings["legalization_slabs"])) for x in (1500, 1999.5, 2000, 15000, 100000.5, 100001, 999999, 1000001, 2000000)])
