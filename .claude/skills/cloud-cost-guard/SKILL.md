---
name: cloud-cost-guard
description: Rules for any action that creates Google Cloud resources or spends money. Use before every gcloud command that is not read-only.
---
# Cloud cost guard

Background: in October a Dataproc cluster's idle auto-delete failed and it ran for 12 days. These rules exist so that cannot happen again.

1. **Serverless batches only.** `gcloud dataproc batches submit` via `cloud/run_batch.sh`. Never `clusters create`, never VMs, never GKE node pools.
2. **Hard time cap.** Every batch has `--ttl 2h`; don't raise it without the user's OK.
3. **Ask first.** State what will run, the expected time, and the rough cost (DCU-hours x price), then wait for a yes.
4. **Check after.** Run `cloud/status.sh` after every batch and say what is still running (should be nothing).
5. **Billing is off-limits.** Never upgrade an account, change a billing account or edit budgets. Report billing questions to the user.
6. **Storage.** One bucket, `gs://$BUCKET`. `cloud/teardown.sh` deletes it after grading (ask first).
7. **Read-only commands are always fine:** `describe`, `list`, `du`, `logs`.
