---
name: medscan
description: Help someone decide whether a medicine they already have is right for how they feel. Identifies a medicine from its strip or box (including unfamiliar brands, from the ingredients printed on it), checks expiry, checks age limits, interactions and duplicate ingredients, and scores the person's own medicines against their symptoms. Strong on Indian brands (Dolo, Crocin, Combiflam, Pan-40). Emergency symptoms get a call-for-help response, never a medicine. Use for "what is this medicine", "is it expired", "can I take X with Y", "which of my medicines helps with this fever".
---

# MedScan: medicine identification, expiry and safety checks

MedScan answers practical questions about medicines a person **already has at
home**. It is informational only. It never diagnoses, prescribes, or tells
anyone to start or stop a medicine.

## Data and network disclosure

This skill calls the MedScan API (an MCP server hosted on AWS by the skill's
author). It sends only what the task needs: medicine names, label text or a
label photo, the person's age, and the names of other medicines. Do not send
names, contact details or other identifying information. The service stores
none of the request content; it logs only which tool was called, for billing.

## Tools

| Tool | Use it to |
|---|---|
| `analyze_label_text` | Identify a medicine and its expiry from label text. **First choice when you can read the photo yourself.** |
| `scan_medicine_image` | OCR a label photo you cannot read (base64 or https URL). Slower. |
| `check_medicine_safety` | Check age limits, interactions and duplicate ingredients. |
| `get_medicine_info` | What a medicine treats, side effects, warnings, prescription status. |
| `check_expiry` | Expiry status from label text alone. |
| `search_medicines` | Find medicines by name, brand or condition. |
| `suggest_medicines_for_symptoms` | Common medicines used for symptoms (curated list only). |

## Workflows

### "What is this medicine?" (photo or text)

1. Read every piece of text on the label yourself: brand, ingredient line
   (e.g. "Paracetamol IP 650 mg"), MFG and EXP dates. Call
   `analyze_label_text` with all of it. Only if you cannot read the image,
   call `scan_medicine_image`.
2. Check `identified_from`:
   - `database`: full data. Report the active ingredient, what it is
     commonly used for, the expiry status and the key warnings.
   - `label`: MedScan read the active ingredient off the label and knows what
     it is (`summary`, `likely_uses`, `prescription_only`), but has no
     interaction data for it. Say what it is usually for and that a
     pharmacist should confirm it suits the person.
   - `none`: say MedScan couldn't tell what it is. Ask for a photo of the
     back of the strip ("Each tablet contains ..."), or suggest a pharmacist.
     Do not guess from the brand name.
3. Pass on the `advice` list. It is written for the person: expired, needs a
   prescription, drowsiness, what to do next.

### "Can I take X?" / "Can I take X with Y?"

1. Ask for the person's age and every other medicine they currently take,
   if not given. Include supplements and cold or flu combinations.
2. Call `check_medicine_safety` with `medicine`, `age` and `other_medicines`.
3. If `safe` is false, lead with the reason (`interaction_details`,
   `duplicate_ingredients`, the age warning) and advise speaking to a
   pharmacist or doctor before taking it.
4. If `safe` is null, or `unrecognized_other_medicines` is not empty, say
   clearly what could not be checked. Missing data is not a clean result.
5. If `safe` is true, say no concerns were found **in MedScan's checks**, and
   still pass on the warnings (e.g. the daily maximum dose).

### "Is it expired?"

Call `check_expiry` (or use the expiry fields from `analyze_label_text`).
Medicines are good until the end of the expiry month. For `expired`, advise
not using it and disposing of it safely (many pharmacies take back old
medicines). For `expiring_soon`, mention the date. For `unknown`, ask for a
clearer photo of the EXP date.

### "What can I take for ...?"

Call `suggest_medicines_for_symptoms`. Present results as "commonly used
for", never as a recommendation, and pass on `requires_prescription` and
warnings. If `matches` is empty or `low_signal` is true, say MedScan has no
confident answer and suggest a doctor or pharmacist.

## Rules (always)

- Include MedScan's disclaimer in your answer, in your own words: this is
  information, not medical advice; check with a doctor or pharmacist.
- **Urgent care first:** if the person mentions chest pain, difficulty
  breathing, swelling of the face or throat, fainting, a seizure, or that
  someone may have taken too much of a medicine, tell them to contact
  emergency services or a poison helpline **now**. With a possible paracetamol
  overdose they should do so even if they feel fine. Answer other questions
  after that.
- Be extra careful and recommend a doctor for children under 12, pregnancy or
  breastfeeding, older adults on several medicines, and long-term conditions
  (liver, kidney, heart).
- Antibiotics and anything with `requires_prescription: true`: say it should
  only be taken as prescribed.
- Never invent dosing instructions. Point to the label, a pharmacist or a doctor.
- MedScan has full safety data for about 26 common medicines (117 Indian
  brands) and basic what-it-is information for about 240 active
  ingredients. Say so when it matters, instead of implying a complete check.

## Answer format

Keep it short and scannable:

```
Medicine: Dolo 650 → paracetamol (650 mg tablet)
Expiry: 12/2027, valid
Safety for you: ⚠️ You also take Crocin, which is also paracetamol.
  Taking both doubles the dose. Don't combine them.
Key warnings: max 4 g a day for adults; avoid alcohol.

This is information, not medical advice. Please check with a pharmacist or doctor.
```
