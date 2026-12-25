# API test report

Phase 2. The happy path was already covered by the suite that grew with the
build; this phase is the negative path, executed as
`backend/tests/test_api_negative.py`: 42 tests, 0 failures, 0 errors.

## What was tested

### No credential

| Case | Endpoints | Expected | Result |
| --- | --- | --- | --- |
| Anonymous GET | datasets, decisions, reports, kpis, members, api-keys, webhooks, report-schedules, alerts, notifications | 401 | PASS for all ten |
| Anonymous POST | decisions, api-keys | 401 | PASS for both |
| Made-up bearer token | datasets | 401 | PASS |
| Token without the `Bearer ` prefix | datasets | 401 | PASS |

The anonymous tests clear the client's cookies first. The first version of this
file did not, and every one of them returned 200 because the test client still
carried the session cookie from an earlier test in the same file. That is worth
recording: a security test that inherits a session is not testing anonymity, and
it would have produced a false pass on the wrong side of the question.

### Unknown and malformed identifiers

| Case | Expected | Result |
| --- | --- | --- |
| A valid UUID that exists nowhere, on datasets, reports, decisions, kpis, webhook deliveries, schedule deliveries, member suspend | 400 or 404, never 500 | PASS |
| A string that is not a UUID | 422 | PASS |

### Bodies that are the wrong shape

| Case | Expected | Result |
| --- | --- | --- |
| Decision with no title | 422 | PASS |
| Decision with a number for a title | 422 | PASS |
| Body that is not JSON at all | 422 | PASS |
| API key with no name | 422 | PASS |
| API key with an invented scope | 400 | PASS |
| Webhook with no events | 400 | PASS |
| Schedule with an interval of zero | 422 | PASS |
| Upload with no file part | 422 | PASS |

### Methods and routes

| Case | Expected | Result |
| --- | --- | --- |
| DELETE on a collection that offers no DELETE | 405 | PASS |
| A path that does not exist | 404 | PASS |
| DELETE on a dataset | 405, because datasets have no delete route at all | PASS |

That last row started as an assumption and became a finding: an imported dataset
cannot be deleted through the API. It is not a security hole, and the
immutability is defensible, but it means a mistaken import stays in the list
until someone removes it at the database level. Recorded in the bug tracker as
a named limitation, not a defect.

### Another organisation's resources

Two organisations, A and B, each with its own owner. A creates the resource, B
tries to reach it.

| Resource | Attempt by B | Expected | Result |
| --- | --- | --- | --- |
| Dataset | read by id | 404, and the name never appears in the body | PASS |
| Dataset | read its profile | 404 | PASS |
| Decision | read by id | 404 | PASS |
| Decision | approve | 404 | PASS |
| API key | revoke | 404 | PASS |
| Member | suspend | 404 | PASS |
| Webhook | delete | 404 | PASS |
| Notifications | list | A's notification is invisible to B | PASS |
| Alerts | list | A's alert is invisible to B | PASS |

404 rather than 403 is the right answer here and is deliberate: a 403 would
confirm that the id exists in some other organisation.

## Findings from this phase

- **No cross-tenant access found** in the nine cases above. Every attempt
  answered 404, and the one case that could have leaked a name in an error body
  did not.
- **A test defect that would have hidden a real result**: the anonymous tests
  initially inherited a session cookie. Fixed before the results were recorded,
  and the reasoning is kept here rather than tidied away.
- **Datasets cannot be deleted through the API** (405). Named, not fixed: it is
  a product decision whether imports are immutable or removable.
- **No cursor or offset paging** on list endpoints; they accept a `limit` and
  cap the result. Named in the functional report.

## What this phase did not cover

- The full endpoint matrix: 42 cases against 112 operations is broad coverage of
  each group, not one case per operation. The happy path for each operation is
  covered by the build's own suite, which is 500+ tests.
- Every tenant isolation case: nine resource types were proven here, and the
  remaining ones (reports, saved queries, schedules, data sources, orders) are
  in Phase 5.
- Rate limiting beyond sign-in, because per-key limits do not exist.
