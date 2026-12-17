# AWS resource tags (governance standard, approved 2026-12-18)

| Key | SetuHaul value | Notes |
|---|---|---|
| Project | `setuhaul-logistics` | was `SetuHaul` until 2026-12-18 |
| Environment | `pilot` (from the `environment_name` argument) | |
| Owner | `amol` | |
| Company | `Personal` | SetuHaul began as an FDE Academy assignment; not an AARAX asset |
| CostCenter | `CC-SETUHAUL` | |
| ManagedBy | `cdk` | |
| DataClass | `synthetic` | unchanged |

Where they are set:

- `infra/setuhaul_stack.py` `standard_tags()` → `Tags.of(stack)` for every taggable resource.
- The same set is passed explicitly to `Custom::SetuHaulExpressAurora` (Tags.of never reaches a custom resource).
  The current handler applies them on **create only**; an Update does not re-tag the cluster or its instance.
  The live cluster and instance were tagged directly on 2026-12-18. See "Aurora" below.
- Tests: `tests/test_infra.py` (`test_every_taggable_resource_carries_the_approved_tag_set`, …).

## Aurora (custom resource)

- `express_cluster.create()` passes `Tags` to `CreateDBCluster`; the express-created instance gets no tags from the code.
- `update()` never reads or writes tags, and never calls `ModifyDBCluster` for a tag-only change. A tag-only stack
  update is therefore a no-op for the cluster: safe, but it does not repair missing tags.
- After a restore or recreate outside CloudFormation, re-apply the tags by hand:
  `aws rds add-tags-to-resource --resource-name <cluster or instance ARN> --tags Key=Project,Value=setuhaul-logistics ...`
- Planned for the next code release (changes the Lambda zip, so it is a full release): an add-only `apply_tags()`
  in `create()` and `update()` that tags the cluster and every member instance and never fails the event.

## CDK bootstrap (shared, not SetuHaul's)

The `CDKToolkit` stack serves every CDK app in the account and region. Re-bootstrap only with explicit tags:

```
cdk bootstrap aws://<ACCOUNT_ID>/ap-southeast-2 --tags Project=shared-platform --tags Environment=shared --tags Owner=amol --tags Company=Personal --tags CostCenter=CC-SHARED --tags ManagedBy=cdk-bootstrap
```

The stack itself still has the stack-level tags `Project=SetuHaul, DataClass=synthetic` from its first bootstrap;
its resources were re-tagged directly. The next bootstrap with the command above replaces the stack tags.

## Deploying this change

Tag-only. Deploy with the **identical** `build/lambda.zip` and the same context values as the running release
(`booking_approval`, `telegram_live_approval`, `release_commit`, …), and review the change set first:
only Tags modifications plus a `Custom::SetuHaulExpressAurora` Modify are acceptable. Note that the three
every-minute rules are `enabled=False` in the template; a deploy turns them off if they were woken with
`pilot_mode wake`. Decide that deliberately before deploying.
