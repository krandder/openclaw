# Reproducible provisioning skeleton (Terraform + cloud-init)

This skeleton provisions an Ubuntu host, bootstraps OpenClaw, clones an external config repo, exports `OPENCLAW_CONFIG_PATH` and `OPENCLAW_STATE_DIR`, and runs OpenClaw as a systemd service.

## 1) Terraform skeleton (`main.tf`)

```hcl
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_instance" "openclaw" {
  ami                    = var.ami_id
  instance_type          = var.instance_type
  key_name               = var.key_name
  vpc_security_group_ids = var.security_group_ids
  subnet_id              = var.subnet_id

  iam_instance_profile = var.iam_instance_profile

  root_block_device {
    volume_size = 40
    volume_type = "gp3"
  }

  user_data = templatefile("${path.module}/cloud-init.yaml", {
    openclaw_user      = var.openclaw_user
    config_repo_url    = var.config_repo_url
    config_repo_ref    = var.config_repo_ref
    config_repo_path   = var.config_repo_path
    openclaw_state_dir = var.openclaw_state_dir
  })

  tags = {
    Name = "openclaw-main"
    Role = "assistant"
  }
}
```

## 2) Terraform variables (`variables.tf`)

```hcl
variable "aws_region"            { type = string }
variable "ami_id"                { type = string }
variable "instance_type"         { type = string  default = "t3.small" }
variable "key_name"              { type = string }
variable "security_group_ids"    { type = list(string) }
variable "subnet_id"             { type = string }
variable "iam_instance_profile"  { type = string }

variable "openclaw_user"         { type = string default = "ubuntu" }
variable "config_repo_url"       { type = string }
variable "config_repo_ref"       { type = string default = "main" }
variable "config_repo_path"      { type = string default = "/opt/openclaw-config" }
variable "openclaw_state_dir"    { type = string default = "/var/lib/openclaw" }
```

## 3) cloud-init skeleton (`cloud-init.yaml`)

```yaml
#cloud-config
package_update: true
package_upgrade: true
packages:
  - git
  - curl
  - ca-certificates
  - jq

write_files:
  - path: /etc/systemd/system/openclaw.service
    permissions: '0644'
    content: |
      [Unit]
      Description=OpenClaw Gateway
      After=network-online.target
      Wants=network-online.target

      [Service]
      Type=simple
      User=${openclaw_user}
      WorkingDirectory=/home/${openclaw_user}/.openclaw/workspace
      Environment=OPENCLAW_CONFIG_PATH=${config_repo_path}/openclaw.json
      Environment=OPENCLAW_STATE_DIR=${openclaw_state_dir}
      ExecStart=/usr/bin/env bash -lc 'openclaw gateway start --foreground'
      Restart=always
      RestartSec=5

      [Install]
      WantedBy=multi-user.target

runcmd:
  - mkdir -p ${openclaw_state_dir}
  - chown -R ${openclaw_user}:${openclaw_user} ${openclaw_state_dir}
  - su - ${openclaw_user} -c 'mkdir -p ~/.openclaw'

  # Install OpenClaw (adjust install method/version pinning as needed)
  - su - ${openclaw_user} -c 'npm i -g openclaw'

  # Clone and pin config repo
  - su - ${openclaw_user} -c 'if [ ! -d ${config_repo_path} ]; then git clone ${config_repo_url} ${config_repo_path}; fi'
  - su - ${openclaw_user} -c 'cd ${config_repo_path} && git fetch --all && git checkout ${config_repo_ref} && git pull --ff-only'

  # Ensure workspace exists
  - su - ${openclaw_user} -c 'mkdir -p ~/.openclaw/workspace'

  # Enable and start service
  - systemctl daemon-reload
  - systemctl enable openclaw
  - systemctl restart openclaw
```

## 4) Minimal `terraform.tfvars` example

```hcl
aws_region           = "us-east-1"
ami_id               = "ami-xxxxxxxxxxxxxxxxx"
instance_type        = "t3.small"
key_name             = "my-key"
security_group_ids   = ["sg-xxxxxxxx"]
subnet_id            = "subnet-xxxxxxxx"
iam_instance_profile = "openclaw-instance-profile"

config_repo_url      = "git@github.com:your-org/openclaw-config.git"
config_repo_ref      = "main"
config_repo_path     = "/opt/openclaw-config"
openclaw_state_dir   = "/var/lib/openclaw"
```

## 5) Verification checklist

Run on host after provisioning:

```bash
systemctl status openclaw --no-pager
openclaw gateway status
printenv | grep -E 'OPENCLAW_CONFIG_PATH|OPENCLAW_STATE_DIR'
ls -la /opt/openclaw-config
```

Expected:
- `openclaw.service` is active (`running`).
- Gateway status reports healthy.
- Config path points to repo-managed `openclaw.json`.
- State dir exists and is writable by service user.

## Notes
- Prefer version pinning for both AMI and OpenClaw package for repeatability.
- Use instance profile/secret manager for credentials (avoid plaintext secrets in tfvars).
- Add security-group restrictions and backup policy as environment hardening step.
