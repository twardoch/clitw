---
this_file: src_docs/md/profiles.md
---

# Profiles, secrets and environment variables

A provider starts with a `default` profile. Use another profile to keep a second account's settings and OAuth state separate. This example creates a profile for Countries and exercises the environment editor with a harmless label.

```sh
clitwy profile add graphql:countries research
clitwy --profile research env set EXAMPLE_LABEL atlas --provider graphql:countries
clitwy --profile research env show --provider graphql:countries
clitwy profile show graphql:countries research
clitwy --profile research env unset EXAMPLE_LABEL --provider graphql:countries
clitwy profile rm graphql:countries research
```

Choose an unused profile name when following this example. Use `profile use` to select a persistent default or pass `--profile` for one invocation. A copied profile needs its own OAuth sign-in.

## Sign in

```sh
clitwy auth --help
clitwy auth status graphql:countries
clitwy secret set --help
clitwy env import --help
clitwy env export --help
```

Countries requires no account. For an authenticated provider, select the appropriate profile on the provider page before starting a login. The CLI's `auth` actions include `login`, `status`, `refresh` and `logout`. Support depends on the provider. Browser consent and an accepted API call are separate checks.

The older guided wizard still supports `keys` and `oauth`. For bulk setup, `--skip-through` resumes after the named provider. Google Drive and Gmail require a registered desktop OAuth client and separate consent.

## Keep values private

- Environment values are masked on display. Omitting the value from `env set` prompts privately, but the value remains a literal in local storage. Without `--provider` the variable applies globally.
- A dotenv import replaces matching variables in the selected scope. Export writes unmasked literals and skips secret references. Keep the output outside source control.
- The process environment takes precedence over an explicit environment file, profile settings, global settings and provider defaults, in that order. Check for an exported variable before diagnosing a login with the wrong account.
- Secret references use `clitwy/PROVIDER_ID/PROFILE/ENV_NAME`. The secret setter prompts without echo. Storing a secret alone does not attach it to a profile. Use **Profiles and secrets** to inspect saved references and only reveal a value in private. A missing keyring backend causes a warning and private file fallback.

See [migration](migration.md) to import recognised 2.x credentials into default profiles.
