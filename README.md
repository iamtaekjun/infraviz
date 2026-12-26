# infraviz

[한국어](README.ko.md)

> **Alpha, partly verified against a real AWS account.** The collectors were built from the AWS API documentation and tested against a fake AWS and moto. In November 2026 they were also run in a sandbox account with VPC, EC2, NAT, ALB, RDS and S3 resources, where the read-only policy and the expected results held. Many AWS behaviours the analysis relies on are still unverified (see [`docs/VERIFY.md`](docs/VERIFY.md)), so treat results as a second opinion, not as a security audit.

infraviz collects an AWS account **read-only** and draws it as Account › Region › VPC › AZ › Subnet with the resources and connections inside. Every relationship records where it came from (the API field) and how certain it is (confirmed, derived, or unresolved). It also evaluates, hop by hop, which paths from the internet reach EC2 instances, load balancers and RDS databases.

- A Python CLI collects, normalizes, analyzes and diffs. A static web viewer shows the result.
- No server, no database, no upload. Credentials and snapshots stay on your machine.
- Only the read operations in [`allowlist.py`](cli/src/infraviz/allowlist.py) can be called; anything else is stopped before the request is signed.

Design: [`docs/SPEC.md`](docs/SPEC.md) (Korean). Performance: [`docs/PERF.md`](docs/PERF.md).

## What it looks like

![infraviz walkthrough: whole account, one VPC, a load balancer and its internet path](docs/images/walkthrough-en.gif)

A real AWS account, scanned read-only and masked with `--redact strict` (account ID, resource names, IDs and tag values are pseudonyms). Captured from the viewer; the GIF is only resized and reduced in colours.

1. **The whole account.** Account › Region › VPC › AZ › Subnet, with resources outside any VPC (here 36 Lambda functions and 9 buckets) packed by type below. Subnet colour shows where the default route goes; the pink ones send it to the network interface of a stopped instance, so the route is a blackhole.

   ![Whole account](docs/images/overview-en.png)

2. **One VPC.** Pick a VPC in the Explorer and choose *Draw* to lay out only that scope. Icon colour is the resource family (compute, data, traffic entry, network detail) and the shape is the type.

   ![One VPC drawn on its own](docs/images/vpc-en.png)

3. **A path from the internet.** Select the load balancer, open *Findings*, and pick a path. The canvas highlights every hop and the panel shows each check (public node, route, network ACL both ways, security group, listener) with the API fields behind it.

   ![Internet path to the load balancer, hop by hop](docs/images/path-en.png)

The viewer runs in English or Korean.

## Quick start

You need Python 3.11+, [pipx](https://pipx.pypa.io/) and an AWS CLI profile that can read the account.

```bash
pipx install infraviz      # after the first release; until then see "Install from source"
infraviz scan --profile PROFILE --regions ap-northeast-2 --out snapshot.json
infraviz analyze snapshot.json
infraviz serve snapshot.json     # opens the viewer at http://127.0.0.1:8765
```

Which profile to use:

- **Already have the AWS managed `SecurityAudit` policy?** It covers every action infraviz calls (checked against policy version v96 on 2026-12-25). `ViewOnlyAccess` does not: eight S3 and load balancer actions are missing, and the Coverage screen will show them as permission denied.
- **Trying it on your own account:** the profile you already use works. infraviz only calls the read actions in its allowlist and stops anything else before the request is signed.
- **Regular use or an account you share with others:** create a dedicated read-only role from the policy file (see [IAM permissions](#iam-permissions)). For an account you do not own, get the owner's approval first.

If the profile comes from `aws login` (console credentials), also run `pipx inject infraviz 'botocore[crt]'`; without it `scan` stops with that hint.

Redaction, trimming and diffs are optional; see the sections below.

## Install from source

Until the first release on PyPI, build the package (it includes the viewer). Besides Python and pipx this needs Node.js 24 and pnpm 11, the versions CI uses.

```bash
make setup        # Python .venv and pnpm dependencies
make package      # dist/infraviz-*.whl
pipx install dist/infraviz-*.whl
```

## More commands and options

```bash
infraviz validate snapshot.json         # schema and referential integrity
infraviz diff old.json new.json --out changes.json   # structural changes (open in the Diff tab)
```

- `scan` only collects and prints the next two commands. Run `analyze` before `serve`, or the Findings tab stays empty and says the snapshot has not been analysed.
- `--regions all` scans every enabled region. Regions that are not opted in are skipped and shown on the Coverage screen.
- `--services ec2,elbv2` limits what is collected; excluded services show as "Skipped".
- `--vpc-id` and `--tag KEY=VALUE` only set the viewer's default scope. No data is dropped.
- Exit codes: 0 success, 1 partial collection, 2 fatal (for example no credentials), 3 allowlist violation.
- `serve` binds to 127.0.0.1 only. There is no option to listen elsewhere.

The viewer never sends the file anywhere. Its interface is in English or Korean (switch in the top bar; it starts in Korean when the browser language is Korean). Text the CLI writes into the snapshot, such as finding titles, stays in English. You can also run it with `cd viewer && pnpm dev` and drop a snapshot on it. Diagrams export to SVG, PNG (whole or current view) and draw.io, following what is drawn at the time.

## Before using it on a real account

Try a **sandbox account** first. A minimal Terraform setup and comparison tests are in [`cli/tests/sandbox/`](cli/tests/sandbox/README.md) (you create and destroy the resources and pay for them). For any account you do not own, get the owner's and the security team's approval and scan with a read-only role.

## IAM permissions

Only the read-only actions in [`policy/infraviz-readonly-policy.json`](policy/infraviz-readonly-policy.json). The file is generated from the allowlist.

```bash
infraviz policy                                            # same as the committed file
infraviz policy --scope-mode verified --account 123456789012
infraviz policy --restrict-regions ap-northeast-2
```

- Resource scopes and region conditions are added **only for verified actions**; everything else stays `"*"` with a warning. Nothing is verified yet.
- EC2 Describe actions do not support resource-level permissions. The practical boundary is which account the role lives in.
- Left out on purpose: `secretsmanager:*`, `ssm:GetParameter*`, `ec2:DescribeInstanceAttribute` (UserData), `ecs:DescribeTaskDefinition`, `lambda:GetFunction`, `s3:GetBucketPolicy`, `s3:GetObject`, `kms:*`, `s3:ListBucket`.
- Lambda environment variable names and values, the RDS master user name and ALB authentication secrets are removed as soon as a response arrives. They never reach files or logs.

## Redaction (before you share)

```bash
infraviz salt init ~/infraviz.salt                 # mode 0600, never overwritten
infraviz scan ... --redact standard --redact-salt-file ~/infraviz.salt
```

| Value | basic | standard | strict |
|---|---|---|---|
| Account IDs | pseudonym | pseudonym | pseudonym |
| `0.0.0.0/0`, `::/0` | kept | kept | kept |
| Public IPs and ranges | `public-<hash>/<len>` | same | same |
| DNS names, S3 bucket names | kept | pseudonym | pseudonym |
| Tag values | kept | only `Name` and `Env` kept | all pseudonyms |
| Resource names | kept | kept | sequence such as `ec2-1` |
| Resource IDs | kept | kept | pseudonym |
| Private IPs and ranges inside VPCs | kept | kept | moved to synthetic ranges, containment kept |

- Pseudonyms are HMACs with the salt. The same salt file gives the same pseudonyms, so redacted snapshots can still be diffed. Without a salt file every run uses a new salt.
- The salt file must be yours, mode 0600 or 0400, not a symlink, in a directory others cannot write.
- The salt is never written anywhere; snapshots only carry a fingerprint that cannot be reversed.
- Strict hides the fact that two VPCs use the same range (`overlapping_vpc_cidrs_hidden` note).

To share less, `infraviz trim snapshot.json --vpc-id vpc-... --out shared.json` keeps only those VPCs plus stubs for what they refer to.

## Development

```bash
make ci          # generated-file drift, policy sync, botocore model check, lint, tests, build, E2E, perf, package install
make run ARGS="validate examples/sample-snapshot.json"
```

All default tests pass without an AWS account. See [`CONTRIBUTING.md`](CONTRIBUTING.md). Open design questions are in [`docs/QUESTIONS.md`](docs/QUESTIONS.md) (Korean).

## How it was built

infraviz was written with [Claude Code](https://claude.com/claude-code) from a design specification, with every phase checked against the spec's definition of done (see [`CHANGELOG.md`](CHANGELOG.md)). Commits carry a `Co-Authored-By` line.

## Known limitations

- **Configuration-based analysis.** Packet delivery, OS firewalls, listening processes and application authentication are not checked.
- Paths are judged for a "representative internet address". Ranges allowed or denied only for specific public addresses are reported as extra information, not as the verdict.
- NACL return traffic assumes a client ephemeral port range (default 1024–65535).
- Only structural relationships visible through the APIs are shown, not calls made by application code.
- When an RDS instance's exact subnet cannot be determined, every candidate subnet is evaluated; if they disagree the result is "cannot be determined". RDS IPv6 paths are not evaluated.
- ECS bridge/host mode and the mapping between Lambda Hyperplane ENIs and functions are not provided.
- Routing through appliances, gateway route tables, and paths beyond VPC peering or Transit Gateway are not evaluated.
- NLB cross-zone and client IP preservation attributes are not collected, so NLB backend evaluation is incomplete.
- ALB listener rule shadowing by priority is not analysed; every rule is evaluated on its own.
- Classic Load Balancer, Gateway Load Balancer paths and S3 directory buckets are not supported.
- S3 exposure covers bucket policy status, ACLs and Block Public Access only. Object ACLs, Access Points and KMS key policies are not evaluated. Buckets whose region cannot be determined get no bucket-level collection.
- Strict redaction hides overlapping VPC ranges.
- Most Describe APIs cannot be limited by resource in IAM.
- Public entry points outside VPCs (Lambda function URLs, API Gateway, CloudFront) are not evaluated.
- A snapshot is the state at collection time; regions may be collected at slightly different times.

## License

MIT. Third-party notices for the bundled viewer are generated into `THIRD_PARTY_NOTICES.txt` at build time.
