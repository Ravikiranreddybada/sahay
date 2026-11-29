# Clinical and language data sources

Research date: 2026-11-27. This note separates data that can be integrated now from material that still needs a licence, an agreement, or clinical validation. A public source is not automatically a clinically validated decision-support source.

## Recommended source stack

| Need | Source | Access and licence | Recommended use |
|---|---|---|---|
| Normalized drug ingredients and clinical-drug concepts | [US National Library of Medicine RxNorm](https://www.nlm.nih.gov/research/umls/rxnorm/overview.html) and the [RxNorm API](https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html) | NLM does not charge for RxNorm. The Current Prescribable Content subset does not need a licence; the full distribution requires a UTS account and some source vocabularies carry separate terms. RxNorm is explicitly US-centric. | Use RxCUI as the internal ingredient/clinical-drug identifier and cache monthly releases. Do not treat it as an Indian brand catalogue. Include NLM's requested attribution statement. |
| Indian brand-to-generic mapping | CDSCO/SUGAM National Drugs Database, described in the [63rd DCC minutes](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadCommitteeFiles/63rd%20DCC%20Minutes.pdf) | Manufacturers upload generic name, strength, brand name, dosage form and composition. The minutes report hundreds of thousands of records but only a subset had state-authority verification. No official bulk-download licence or stable public API was found. The [Drugs Rules Schedule H2](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/drug_rules/Drugs%20Rules%201945_2024%2009.pdf) exposes only the named top-300 list. | Build a versioned import adapter for a future CDSCO export. Seed only records obtained from an official export or individually verified product labels. Preserve `source`, `source_record_id`, verification status and retrieval date. Never infer a molecule from a similar brand spelling. |
| Drug-drug interactions | A licensed interaction provider, with RxNorm used only for normalization | NLM states in its [RxNav FAQ](https://www.lhncbc.nlm.nih.gov/RxNav/information/FAQs.html) that RxNav's interaction feature was discontinued on 2024-01-02. Its former inputs included DrugBank and a small high-priority list. | Keep the three-state result already planned: known interaction, known no-interaction, coverage unknown. Do not turn RxNorm absence into “safe.” A production interaction dataset must expose provenance, version, coverage and licence terms. |
| Lab observation identifiers | [LOINC](https://loinc.org/license) | Free for commercial and non-commercial use under the LOINC licence; some bundled third-party content has its own terms. | Store LOINC code, specimen, method and UCUM unit. LOINC identifies the observation; it does not supply a universally safe reference interval. |
| Lab reference intervals | The performing laboratory's reported interval, represented with [HL7 FHIR Observation.referenceRange](https://hl7.org/fhir/observation-definitions.html) | FHIR supports multiple ranges with age and population applicability. WHO laboratory guidance says ranges must be appropriate for the population and updated when methods change. [CALIPER](https://caliperproject.ca/caliper/database/) is a useful free paediatric reference database, but its web page does not grant a bulk redistribution licence. | Prefer the interval delivered with the result. Persist method, instrument/lab, age/sex applicability and provenance. If absent, show “reference range unavailable”; do not silently apply one global table. Use CALIPER only through an agreed access route and only for paediatric decision support. |
| Hindi and Indian-language speech | [AI4Bharat IndicVoices-R](https://github.com/AI4Bharat/IndicVoices-R) | More than 1,700 hours across 22 official Indian languages; its repository licence is [CC BY 4.0](https://github.com/AI4Bharat/IndicVoices-R/blob/master/LICENSE.md), requiring attribution. | ASR/TTS evaluation and acoustic robustness. Maintain a dataset manifest and attribution; do not assume general speech covers emergency phrasing. |
| Language identification and romanized/native-script routing | [AI4Bharat IndicLID](https://github.com/AI4Bharat/IndicLID) | Code/models are MIT licensed; the project publishes native-script and romanized test/train archives. | Detect Hindi/English/code-mixed routing before normalization. Keep a separate Sahay-owned emergency intent set so model upgrades cannot redefine safety behavior. |
| Prompt injection and jailbreak evaluation | [Meta Purple Llama Prompt Guard](https://github.com/meta-llama/PurpleLlama/blob/main/Prompt-Guard/MODEL_CARD.md) and [Llama Prompt Guard 2](https://github.com/meta-llama/PurpleLlama/blob/main/Llama-Prompt-Guard-2/22M/MODEL_CARD.md) | First-party model cards describe multilingual jailbreak and indirect-injection evaluation, including Hindi in Prompt Guard's multilingual set. Model/data terms must be checked at the selected release. | Import public evaluation cases into an immutable external corpus, then add Sahay-specific attacks involving tool calls, family records, retrieved documents and medical misinformation. Measure false positives on genuine emergency messages. |
| Broad safety benchmark | [MLCommons AILuminate](https://mlcommons.org/benchmarks/ailuminate/) | Public practice prompts and a governed assessment standard are available; official/private tests and result publication have additional programme rules. Hindi support is described as in development. | Use the public practice set for regression coverage. Do not wait for Hindi support: translate only for exploratory testing and keep translated cases labelled as synthetic. |

## Emergency phrase corpus

No authoritative, downloadable Hinglish/Devanagari emergency-phrase dataset with a production-suitable licence was found in the official sources reviewed. Language corpora can expand spelling, script and acoustic variation, but they cannot decide which symptoms constitute an emergency.

Use a reproducible two-layer corpus:

1. A small reviewed intent specification of emergency concepts, each with a stable ID and expected deterministic action. This remains the semantic authority.
2. Augment each concept with native Hindi, romanized Hindi and code-mixed variants using AI4Bharat language tools, then review the generated text and record `derived_from`, script, language mix, generator version and review state.

Keep generated or web-mined phrases out of the release gate until reviewed. Negative examples must include mild symptoms and negations so recall improvements do not create an unsafe false-alarm rate.

## Integration order

1. Add a source manifest schema: source URL, release/version, retrieval timestamp, licence identifier, checksum, attribution and allowed uses.
2. Normalize existing medicine ingredients to RxCUI while retaining original Indian brand text and an explicit mapping confidence/status.
3. Change all interaction responses to coverage-aware semantics before importing any larger dataset.
4. Represent laboratory results with LOINC, UCUM and the reporting laboratory's own reference range; make missing range an explicit state.
5. Add IndicLID and the reviewed emergency corpus to the deterministic emergency lane; use IndicVoices-R for speech robustness tests.
6. Add Purple Llama and MLCommons public cases to the red-team eval set, with a separately versioned Sahay medical/tool-injection corpus.
7. Connect a CDSCO export and a licensed interaction source only through versioned adapters. Run licence and clinical review on the exact pinned release, not on the provider name alone.

## Download policy

Automated downloads must pin a release or content checksum and retain the upstream licence beside the data manifest. Do not commit gated, proprietary, patient-level, or redistribution-restricted data to the repository. A build should fail closed when a required production dataset is missing or its checksum changes; local development may use the small curated fixture with `coverage_unknown` for everything outside it.
