# Security

- Accounts use Argon2id password hashes and short-lived JWT bearer access tokens. Refresh tokens are stored as hashes, rotate on use, and are deleted on logout. An issued access token expires within ten minutes.
- The web browser sends the refresh cookie through a same-origin Next.js proxy. Production requires HTTPS cookies, a deployment-specific signing key, and PostgreSQL. Auth mutations check the configured frontend origin.
- Workspace ownership is applied before document access, chat access, export, and search. Source bytes, vectors, and job records are deleted together. Saved assistant responses referencing a removed document are cleared.
- Uploads enforce type and size limits. Office files are checked for expanded size and expected entries. OCR and extraction have document and passage caps. The frontend renders extracted text as escaped text and limits model Markdown to display-only elements.
- The graph uses fixed retrieval and analysis capabilities. Document text is treated as untrusted evidence. Provider mode sends selected snippets to the configured provider, so deployment needs a suitable data-retention and privacy policy.
- Logs include processing stages, errors by class, and job identifiers. They omit provider credentials and prompt or document content.

Rate limits are per API process. Add an edge or shared-store limit for horizontally scaled production. A higher-risk public deployment should add malware scanning or stronger parser isolation, email verification, password recovery, centralized monitoring, and claim-level evidence evaluation. Application-level deletion cannot delete previously exported user files or copies retained by an external model provider.
