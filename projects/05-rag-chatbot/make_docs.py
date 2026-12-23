"""Writes the SYNTHETIC knowledge base (company SOPs, policies, ERP how-tos) used by the RAG demo.
Every rule, number and name below is invented for the demo - none is a real company policy."""
from pathlib import Path

DOCS = {
"dispatch-sop": """# Dispatch SOP
## When an order can be dispatched
An order may be dispatched only when it is approved in the ERP and the packing list is verified by the dispatch supervisor. Orders for parties with an overdue balance above 60 days are placed on hold until the collections team releases them.
## Packing and challan
Pack garments by design code and colour, one carton label per carton. Create the delivery challan in the ERP before the goods leave the warehouse. The challan number must be written on every carton. A challan without a bill must be billed within 2 working days.
## Partial dispatch
If stock is short, dispatch the available quantity and mark the order as part-dispatched. The balance is dispatched within 7 days or the order is closed with a note. Never close an order without informing the salesman.
## Transport and LR
Record the transporter name and LR number on the challan the same day. Email the LR photo to the party before 6 pm.""",
"billing-and-invoicing": """# Billing and invoicing
## Raising a bill
A sale bill is raised from the challan, never typed from scratch, so quantities match what was dispatched. Billing must happen on the dispatch day or the next working day.
## Rates and discounts
Use the party's rate level. Special discounts above 5 percent need written approval from the sales head. Trade discount is shown on the bill, cash discount is recorded only at receipt.
## Corrections
A wrong bill is never edited after posting to accounts. Issue a credit note and a fresh bill. Over-billing found after dispatch must be corrected within 3 days.
## Counter sales
Counter sales above 30,000 rupees need the customer name and phone recorded. Smaller counter sales may use the walk-in party.""",
"credit-and-collections-policy": """# Credit and collections policy
## Credit terms
New parties start with 15 days credit. After 6 months of clean payments the sales head may extend credit to 30, 45 or at most 60 days. The credit limit is reviewed every quarter.
## Reminder schedule
The collections team follows up in stages: a message 2 days before the due date, a second reminder on the due day, a phone call 5 days after the due date, a senior call at 15 days, and an escalation to the sales head at 30 days.
## Holds
Dispatch is placed on hold when a party has any bill overdue by more than 60 days or when the total outstanding crosses the credit limit.
## Settlement
Receipts are matched to the oldest bill first unless the party gives bill-wise instructions in writing. Early payment discount is allowed only if agreed on the order.""",
"sale-return-policy": """# Sale returns and credit notes
## What can be returned
Goods can be returned within 15 days of delivery only for stitching defects, wrong design or wrong size dispatched by us. Used or washed garments are not accepted.
## Process
The party informs the salesman, who raises a return request with photos. After approval by the quality head the goods are received on a return challan, inspected, and a credit note is issued within 5 working days.
## Accounting
The credit note reverses the original bill's value and tax. The return quantity is added back to stock only if the goods are resalable, otherwise it goes to the defective stock location.""",
"purchase-order-approval": """# Purchase order approval
## Who approves
Purchase orders up to 2 lakh rupees are approved by the purchase manager. Above 2 lakh and up to 10 lakh need the director. Above 10 lakh need both directors.
## Steps
A PO is created by the purchase executive, verified by the purchase manager for rate and quantity, then approved. An unapproved PO must not be sent to the supplier.
## Delivery promise
Every PO carries delivery days, normally 10 to 45. The purchase team reviews all open POs every Monday and calls suppliers whose PO is past the due date.
## Closing a PO
A PO is closed only when the full quantity is received or when the balance is cancelled in writing with the supplier.""",
"supplier-quality-and-penalty": """# Supplier quality and late delivery
## Inspection
Every lot is inspected on receipt using a 10 percent random sample. A lot with more than 3 percent defects is rejected or accepted only with a rate cut agreed by the quality head.
## Late delivery
A supplier is late when the last receipt comes more than 1 day after the PO due date. Three late POs in a quarter move the supplier to the watch list and the next orders are reduced.
## Scorecard
The scorecard tracks on-time rate, average delay and rejection percentage. It is reviewed every month by the purchase manager.""",
"howto-create-sale-order": """# How to create a sale order in the ERP
## Steps
Open Sales, then Sale Order, then New. Select the party, the salesman and the delivery days. Add each design with its quantity and the rate comes from the party's rate level. Enter the party's PO number and PO date if they sent one. Save and send for approval.
## After saving
The order shows as pending until the sales head approves it. Only approved orders appear in the dispatch list. To change an approved order, ask the sales head to unapprove it first.
## Common mistakes
Wrong delivery days make the order look late in reports. Duplicate PO numbers are flagged by the system but can be overridden, so check before saving.""",
"howto-challan-to-bill": """# How to convert a challan into a bill
## Steps
Open Sales, then Sale Bill, then From Challan. Pick the party and tick the challans to bill. The ERP copies the dispatched quantities and the order rates. Review sundries such as freight and packing, then save.
## Checks
The bill quantity must equal the challan quantity. If the system shows a higher quantity, stop and do not save. Raise the issue with the dispatch supervisor.
## Posting
After saving, the bill is pushed to the accounts book the same night. If the accounts voucher is missing the next day, report it to the accounts team with the bill number.""",
"accounts-voucher-fixes": """# Accounts voucher problems
## Missing voucher
If a sale bill has no matching voucher in the accounts book, ask accounts to re-post it. Do not create a manual voucher because it will double count when the sync runs.
## Amount mismatch
Differences of 1 rupee or less are rounding and are ignored. A larger difference usually means a sundry such as freight or round-off was changed after the bill was saved. Accounts corrects the voucher, not the bill.
## Month end
All vouchers must be reconciled by the 3rd working day of the following month.""",
"stock-audit-sop": """# Stock audit
## Frequency
A cycle count of fast moving designs happens every Saturday. A full physical stock verification happens twice a year, in March and September.
## Method
Count by design code and colour. Differences above 2 percent of the design's system quantity must be recounted by a second person before any adjustment.
## Adjustments
Stock adjustments are made through a stock journal and need approval from the director. Adjustments are never made to hide a shortage from the previous month.""",
"new-party-onboarding": """# Onboarding a new customer
## Documents
Collect GST registration, PAN, shop address proof and two trade references. Verify the GST number on the government portal before creating the party.
## Setup in the ERP
Create the party under the right city and salesman, set the rate level, credit days and the collector. New parties always start on 15 days credit and an advance for the first order if the sales head decides so.
## First order
The first order is dispatched only after the documents are complete and the sales head has approved the credit terms.""",
"transport-and-eway-bill": """# Transport and e-way bill
## E-way bill
An e-way bill is generated for every consignment above the statutory value limit before the vehicle leaves. The ERP creates it from the challan or the bill. The dispatch supervisor checks the vehicle number and the distance.
## Choosing transporters
Use approved transporters only. For parties outside the state, use the transporter on the party's master. Insurance is arranged for consignments above 5 lakh rupees.
## Delivery proof
Collect the signed LR or proof of delivery. Claims for damage must be raised within 3 days of delivery.""",
}

if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "docs"
    out.mkdir(exist_ok=True)
    for name, text in DOCS.items():
        (out / f"{name}.md").write_text(text.strip() + "\n", encoding="utf-8")
    print(f"wrote {len(DOCS)} synthetic documents to {out}")
