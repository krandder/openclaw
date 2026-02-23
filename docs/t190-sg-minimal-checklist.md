# T190 SG-minimal checklist (lockout-safe)

Goal: verify and enforce minimal ingress without risking SSH lockout.

## Prereqs
- AWS CLI available on host or alternate operator workstation with IAM perms.
- Region: `sa-east-1`
- Instance: `i-0f08d468f6d220d79`
- Security group: `sg-04c9dbb873ed5750a`

## Read-only audit commands
```bash
aws ec2 describe-security-groups \
  --region sa-east-1 \
  --group-ids sg-04c9dbb873ed5750a \
  --output json

aws ec2 describe-instances \
  --region sa-east-1 \
  --instance-ids i-0f08d468f6d220d79 \
  --query 'Reservations[].Instances[].SecurityGroups'
```

## Minimal policy target
- Keep SSH 22 only from trusted admin CIDR(s).
- Keep only explicitly required app ports.
- Remove broad `0.0.0.0/0` ingress except where intentionally public.

## Lockout-safe apply pattern
1. Add/verify safe SSH allow rule first.
2. Validate SSH access from a second session.
3. Remove non-required ingress rules.
4. Re-validate SSH and app reachability.

## Rollback
- Re-add prior SSH ingress rule immediately from console/alternate session.
- Reattach previous SG if needed.
