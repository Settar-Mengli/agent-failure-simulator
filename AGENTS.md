# Project rules

These rules apply to the entire repository and every contributor or agent.

## Security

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
- Never display, log, commit, or upload secrets or personal data. Use safe
  error codes and synthetic identifiers in traces instead of raw exceptions.

## Development and offline tests

- Keep each change focused on the requested milestone. Follow the existing
  layout in `src/agent_failure_simulator/` and `tests/offline/`. Keep the
  roadmap and planned behavior in the README.
- Use timezone-aware datetimes and the calendar's existing UTC normalization.
  Measure elapsed time with a monotonic clock. Never assert exact durations.
- Test behavior changes offline. Check the result, attempted calls in order,
  and final calendar state, including preservation of unrelated appointments.
- Bound recovery attempts and require evidence tied to the original request
  before claiming success. A busy slot alone proves nothing about ownership.
- After locked setup, run offline tests without extra dependencies, network
  access, credentials, or paid model calls. Keep provider runs separate
  and explicitly opt-in.

## Verification and Git

- Check Git status first. Preserve unrelated user changes and stage only
  intended project files. Review the final diff and the staged changes.
- Before committing and pushing, verify the relevant documented commands
  and run the full suite with `uv run --offline --locked pytest`. Apply the
  security checks above to the index and all outgoing commits.
- Record what ran, the results, and any limitations. Distinguish historical
  reports, local checks, and confirmed GitHub Actions results.
