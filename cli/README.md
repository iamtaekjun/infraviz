# infraviz

> **Alpha.** Results are a second opinion, not a security audit. Many AWS behaviours the analysis relies on are still unverified.

infraviz collects an AWS account **read-only**, draws it as Account › Region › VPC › AZ › Subnet, and evaluates hop by hop which paths from the internet reach EC2 instances, load balancers and RDS databases. Every relationship records the API field it came from. No server, no upload: credentials and snapshots stay on your machine.

![infraviz walkthrough](https://raw.githubusercontent.com/iamtaekjun/infraviz/main/docs/images/walkthrough-en.gif)

## Quick start

```bash
pipx install infraviz
infraviz scan --profile PROFILE --regions ap-northeast-2 --out snapshot.json
infraviz analyze snapshot.json
infraviz serve snapshot.json     # opens the viewer at http://127.0.0.1:8765
```

A profile with the AWS managed `SecurityAudit` policy covers every action infraviz calls. For a dedicated role, `infraviz policy` prints the read-only policy (36 Describe/List/Get actions). Only allowlisted read actions can be called; anything else is stopped before the request is signed.

The viewer runs in English or Korean.

Full documentation, the IAM policy, redaction levels and known limitations: <https://github.com/iamtaekjun/infraviz>
