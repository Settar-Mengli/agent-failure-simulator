# Project security rules

These rules apply to the entire repository and every contributor or agent.

- Keep secrets only in a local, gitignored `.env` file. Use placeholders only
  in `.env.example`. Never copy real values into the example.
- Never expose tokens, credentials, or personal data in code, logs, reports,
  screenshots, or chat. Do not print secret values when checking for them.
- Use synthetic data for every calendar scenario, test, and example.
- Before each commit and each push, inspect the staged changes for secrets.
  Before pushing, also inspect all outgoing commits. Stop if you find a secret.
- Never upload `.env` files, local environment variants, or credentials to
  GitHub. Only a reviewed, placeholder-only `.env.example` may be shared.
- If a secret is exposed, stop and tell the user to revoke or rotate it
  immediately. Deleting the secret from a file or Git history is insufficient.
