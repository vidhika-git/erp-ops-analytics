# 08 · WhatsApp Operations Assistant

One WhatsApp number that does three jobs for a wholesale business. This folder holds the data builder; the interactive demo is `site/demos/08-whatsapp.html`.

| Use case | What happens | In this demo |
|---|---|---|
| 1. Bill & payment messages | A daily scheduled script lists yesterday's bills and bills due in 2 and 5 days and writes one row per bill into a spreadsheet. A new row triggers a workflow that sends an approved WhatsApp **template** to the client. | The sheet, the template text and a phone preview are generated from the synthetic database. |
| 2. Team & supplier nudges | Late sale orders are grouped per salesperson and late purchase orders per supplier; each gets one short message. | Same grouping and message previews. |
| 3. Owner assistant | A morning digest, and free questions ("who owes the most?", "kal ki sale?") answered from the database. | A rules-first router (English and Hinglish keywords, plus party-name lookup). Questions no rule covers are refused and written to a "learning queue". |

## Run it
```powershell
python assistant.py     # reads ../../data/company_*.db, writes ../../site/data/whatsapp.json
```
Requires the synthetic databases from `shared/make_data.py` (see the top-level README). Standard library only.

## Honest scope
- The demo contains **only the rules layer**. Every number is a SQL result, never generated text. In the production setup a language model handles the questions the rules cannot, and those answers are checked against the same queries.
- Nothing is sent anywhere. Phone numbers are masked and fake, parties and amounts are generated, and "today" is fixed at 2026-12-23.
- Sending is done by a WhatsApp business platform with pre-approved templates; this repo does not contain that integration, credentials or any real contact.
