# The standard report

Status date: 2026-12-25. Each organisation has one report type. The format is the same; the letterhead, colour and sections differ.

| Organisation | Report |
|---|---|
| Hospital | Visit summary |
| Clinic | Family visit summary |
| Diagnostic centre | Lab trend report |
| Insurer | Claim summary |

## Parts, in order

1. **Letterhead**: logo or initials, name, address, contacts, registration line, colour.
2. **Patient box**: name, ID, report number, date of birth, sex, date made (India time).
3. **What it is not**, for example "not a discharge summary or a prescription".
4. **Marked lines**: each result that a source record puts outside its range.
5. **Sections** as tables. A lab row has test, result, unit, reference range, status, sample date and laboratory.
6. **Sign-off**: an empty signature line, with the signer's name if the organisation gave one.
7. **Safety note and sources.**

On paper from Chrome or Edge, each page repeats the organisation, patient, ID, report number, date and page number. Only Chromium was tested; other browsers can leave this line out.

## Rules

- No model writes any part. The words are fixed (English, Hindi) and the facts come from the records.
- Text that comes from a record, such as "1 tablet after dinner", stays in its own language in a Hindi report. Sahay does not translate a dose.
- A missing fact prints "Not recorded". A failed read prints "Could not be read" and the report says that it is not complete.
- Sahay does not invent or check a registration number, a signer or an accreditation mark.
- A live report number is stored with the access record. A demo report prints SAMPLE.
- The patient ID is the number that the record marks as the medical record number (FHIR type `MR`). If there is none, it is the record ID. Another number can be a national one, so it is not printed.
- Only an owner or an admin changes the letterhead. A logo is PNG or JPEG, under 48 KB.

## References

The lab fields were compared with the [WHO list of report contents](https://extranet.who.int/lqsi/sites/default/files/attachedfiles/LQMS%2016-6%20Overview%20records.pdf)
(from ISO 15189) and [SADCAS F134(b)](https://www.sadcas.org/sites/default/files/2024-03/SADCAS_F134_%28b%29_-_Vertical_Assessment_ISO_15189_-_2022_for_Medical_Laboratories_%5BIssue_2%5D.pdf).
This is **not** a claim of compliance. Sample type, collection time, the requesting doctor and an electronic signature are not in the report,
because Sahay does not hold them. It is a summary and does not replace the signed report of a laboratory.
