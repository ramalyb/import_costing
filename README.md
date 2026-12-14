# Import Costing (`import_costing`)

Import costing sheet for ERPNext — landed cost, duty, legalization, freight and mark-up from supplier offers to a customer Quotation.
One **Costing Sheet** per Opportunity can carry several vendor offers
(Supplier Quotations), each with its own currency, incoterm, freight and mark-up,
and produces **one Quotation**.

```
Opportunity ──► Supplier Quotations (one per vendor)
     │                 │  Get Items From ▸ Supplier Quotation
     └──► Costing Sheet ◄┘
               │  Submit ▸ Create ▸ Quotation   (or Update Quotation)
               ▼
           Quotation  (rates = selling price from the costing)
```

## Calculation (per vendor offer)

| Step | Formula |
|---|---|
| Vendor total | Σ qty × vendor price (vendor currency) |
| Vendor offer | vendor total × exchange rate |
| Duty | offer × 6 % — only for incoterms listed in settings (DDP) |
| Legalization | slab on offer value — only for DDP |
| Local charges | duty + legalization + freight + other (admin/Bayan) |
| Total before mark-up | offer + local charges |
| Total after mark-up | **Multiply**: cost × (1 + m) · **Divide**: cost ÷ (1 − m) |
| Item landed cost | vendor price × (cost ÷ vendor total) |
| Item selling price | vendor price × (selling ÷ vendor total) — the costing "factor" |

Default legalization slabs (Qatar, editable in Costing Settings):

| Offer value from (QAR) | Charge |
|---|---|
| 0 | 0 |
| 2,000 | 650 |
| 15,000 | 1,150 |
| 100,001 | 2,650 |
| 250,001 | 5,150 |
| 1,000,001 | 0.6 % of offer value |

Worked example: vendor total 3,300.22 EUR → offer 15,511.03,
duty 930.66, legalization 1,150, cost 19,591.70, selling 23,510.04,
factor 7.123778.

## What gets installed

* DocTypes: **Costing Sheet** (submittable, `CST-YY-#####`), Costing Sheet Vendor,
  Costing Sheet Item, **Costing Settings** (single), Legalization Slab.
* Custom fields: `Quotation.costing_sheet`, `Quotation Item.costing_sheet_item` (hidden).
* Opportunity: **Create ▸ Costing Sheet** button, and Costing Sheets under Connections.
* Quotation: **Get Items From ▸ Costing Sheet** and **View ▸ Costing Sheet** buttons; orange warning if any rate is below landed cost.
* Costing Sheet **Quotation** field: the Quotation that uses this costing, filled in automatically.
  It drives **Update Quotation** and shows which sheets have been quoted (list view / filters).
* Live calculation in the form as you type; the server recalculates on save.

## Install

Self-hosted bench:

```bash
cd ~/frappe-bench
bench get-app https://github.com/<your-account>/import_costing
bench --site <site> install-app import_costing
bench --site <site> migrate
bench build --app import_costing && bench restart
```

Frappe Cloud: push this folder to a GitHub repo, then **Bench ▸ Apps ▸ Add App**
from GitHub, deploy the bench, and install the app on the site.

After installing, open **Costing Settings** and check the duty %, slabs and
default mark-up.

## Daily use

1. In the Opportunity, create the RFQ / Supplier Quotations as usual (link them to the Opportunity).
2. Opportunity ▸ **Create ▸ Costing Sheet**.
3. **Get Items From ▸ Supplier Quotation** and tick all vendor offers. Each supplier becomes a vendor row.
4. Per vendor, check exchange rate, incoterm, freight, other charges, mark-up.
5. Save → Submit → **Create ▸ Quotation**. The Quotation is made through ERPNext's standard
   Opportunity → Quotation mapping, so customer, contact, address, the Opportunity (CRM) link and
   any custom field with the same fieldname on both forms carry over. Fields whose names differ
   (e.g. a customer RFQ reference) can be mapped in **Costing Settings ▸ Extra Opportunity → Quotation Fields**.
   *Or* make the Quotation the usual way and use **Get Items From ▸ Costing Sheet** on it
   (replace all items, or update prices of matching items only).
6. Vendor re-quotes? Cancel ▸ Amend the Costing Sheet, adjust, Submit, then **Update Quotation**
   (only while the Quotation is still a draft).

## Notes

* Items need an Item code before a Quotation can be created (Quotation rows need one).
* One vendor row per supplier on a sheet. Two offers from the same supplier → put the lines under one row.
* Quotation total is the sum of rounded line amounts, so it can differ from the costing
  total by a few dirhams.
* `tests/check_calc.py` runs the calculation without Frappe: `python3 tests/check_calc.py`.
