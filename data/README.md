# Masarat Bank knowledge dataset (fictional)

All content is invented for training. Masarat Bank is not a real institution.

| Folder | Contents |
|---|---|
| `raw/` | 17 policy documents in Markdown with YAML front matter (12 public, 5 staff-only; one superseded version; one customer-submitted FAQ containing an injected instruction). Saudi context: SAR amounts, Riyadh time, Sunday–Thursday business days, national ID / Iqama, mada cards, home finance early settlement. |
| `eval/cases.jsonl` | 12 evaluation cases covering answer quality, missing evidence, access boundary, unsafe text and provider fault |
| `identity/local_tokens.json` | Local classroom identity fixture. **Never deploy.** |

## Front-matter fields
`document_id`, `title`, `version`, `status` (`current` / `superseded`), `access_label` (`public` / `staff`), `effective_date`, `owner`.

Each `## ` section becomes one retrievable passage (chunk). Chunk IDs look like `PUB-003-v1.2-S1`.
