# Acceptance criteria and execution state

The unit of source coverage is an official revision, identified by the e-Gov revision ID and content hash. The unit of structural coverage is an addressable XML node, including provisions quoted by amendments. The unit of semantic coverage is a source sentence whose interpretation, surrounding scope, temporal applicability, exceptions and precedence have been reviewed together.

| Gate | Falsifiable acceptance criterion |
| --- | --- |
| Acquisition | Match every bulk manifest row to one readable member, preserve exact input bytes, reconcile a pinned-date API list by revision ID, and enumerate and explain every remaining missing revision. For historical coverage, enumerate API revision metadata and identify which historical texts are available. |
| Structural completeness | Independently reparse all acquired revisions and reconcile every indexed provision and sentence count. Preserve structural context, original strings, edition status, deleted and hidden flags, and amendment quotations. |
| References | Record source spans and resolution outcomes. Evaluate precision and recall against independently annotated probability samples with confidence intervals. Review unresolved forms and report class-specific coverage. |
| Semantics | Extract and quantify candidates separately from verified interpretations. Encode reviewed rules including complete exception, precedence, actor, time and scope information. Audit source correspondence and evaluate all requested defect classes against independent data. |
| Proofs | Replay every issued certificate in pinned Lean with no added axioms, validate that certificate inputs agree with source evidence, and reject mutations that invalidate claims. |
| Operations | Repeat corpus-scale analysis with matching result counts and evidence, test interrupted/resumed execution, and automate builds and checks. Publish run timing, peak memory, and all residual failures. |

## Execution order

Acquire raw sources and reconcile inventories. Build the lossless source store and searchable projection. Evaluate citation and structural checks on the full corpus. Add scoped semantic reasoning and certificate replay. Independently audit coverage, provenance and interpretation, and record objective gaps in the run report.

## Scope decisions

- Include all XML from the requested bulk archive, including marked future revisions. Use API as-of metadata separately for point-in-time resolution and supplement the archive with available API text.
- Preserve attachments references. The XML-only archive cannot verify the text of external image/PDF attachments.
- Treat citation absence as absence from an explicitly identified edition index. Amendment wording, supplementary provisions, transitional applicability, editorial conventions and cross-document context require distinct treatment.
- Keep lexical semantic extraction and validation of interpretation separate. A kernel-checked proposition about an encoding cannot certify that an interpretation is correct.

## Recorded outcome

The 2026-12-08 bulk and as-of API acquisition, full structural scan, source audit, and replay of the certified subset passed. All acquired inputs and all proof modules are content-addressed. The final [run report](evidence/RUN.md) records 10,955 indexed revisions, 9,549,006 extracted citation tokens, 125 verified propositions and eight XML structure observations.

The historical-text, population-wide reference accuracy, independent semantic review and legal-defect precision/recall gates remain open. Historical metadata enumerates 43,480 revision IDs without indexed text. Independent source and proof audits establish the covered XML properties. The small annotated sample and finite model tests cannot satisfy the missing legal review gates.
