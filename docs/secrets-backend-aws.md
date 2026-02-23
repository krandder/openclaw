# AWS secrets backend bootstrap for OpenClaw

This host can render `/etc/openclaw/env` from AWS SSM Parameter Store and/or Secrets Manager, using the instance IAM role (no secrets committed to git).

## Script

- `scripts/bootstrap_secrets_env.sh`

## Prerequisites

- AWS CLI v2 installed
- `jq` installed
- IAM permissions for the instance role:
  - `ssm:GetParametersByPath` (if using SSM)
  - `secretsmanager:GetSecretValue` (if using Secrets Manager)

## Usage

```bash
# From SSM path only
sudo /home/ubuntu/.openclaw/workspace/scripts/bootstrap_secrets_env.sh \
  --ssm-path /openclaw/prod \
  --output /etc/openclaw/env

# From Secrets Manager only
sudo /home/ubuntu/.openclaw/workspace/scripts/bootstrap_secrets_env.sh \
  --secret-id openclaw/prod/env \
  --output /etc/openclaw/env

# Combine both (SSM + secret)
sudo /home/ubuntu/.openclaw/workspace/scripts/bootstrap_secrets_env.sh \
  --ssm-path /openclaw/prod \
  --secret-id openclaw/prod/env \
  --output /etc/openclaw/env
```

The output file is written with mode `0600`.

## Systemd integration example

```ini
# /etc/systemd/system/openclaw-secrets-sync.service
[Unit]
Description=Sync OpenClaw env from AWS secrets backends
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
ExecStart=/home/ubuntu/.openclaw/workspace/scripts/bootstrap_secrets_env.sh --ssm-path /openclaw/prod --secret-id openclaw/prod/env --output /etc/openclaw/env

[Install]
WantedBy=multi-user.target
```

Then make gateway unit depend on this file via `EnvironmentFile=/etc/openclaw/env`.

## Notes

- SSM parameter names are mapped to env keys by basename and normalized to upper snake case.
- Secrets Manager `SecretString` may be JSON object (`{"KEY":"VALUE"}`) or dotenv text (`KEY=VALUE`).
- No values are logged by the script.
