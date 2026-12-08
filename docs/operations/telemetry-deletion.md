# Delete CLI telemetry for one installation

Use this procedure in the dedicated `kickstart-cli` PostHog Cloud US project for a private request containing a kickstart UUIDv4. Ask the requester to disable telemetry first. Handle each rotated ID separately. Only events captured before the deletion request are covered.

1. In the project's SQL editor, count events for the exact ID. Use the same query after deletion. Check the project name and the supplied ID before proceeding.

   ```sql
   SELECT event, count() AS events
   FROM events
   WHERE distinct_id = '<supplied UUIDv4>'
   GROUP BY event
   ```

2. Use a project-restricted personal API key with `person:read` and `person:write` from a private operator environment. Keep the key out of the CLI, repository, command history, logs and issue tracker. The following snippets share one interactive Python session with Requests installed. Prompts hide both credentials. The capture token goes only to the US ingestion host.

   ```python
   from getpass import getpass
   from uuid import UUID
   import requests

   installation = UUID(input("Installation ID: ").strip())
   assert installation.version == 4
   distinct_id = str(installation)
   persons = "https://us.posthog.com/api/projects/513484/persons"
   auth = {"Authorization": "Bearer " + getpass("Personal API key: ")}
   def lookup():
       response = requests.get(persons + "/", params={"distinct_id": distinct_id},
                               headers=auth, timeout=15)
       response.raise_for_status()
       return response.json()["results"]

   matches = lookup()
   ```

3. CLI capture disables person processing. If events exist but the lookup is empty, PostHog requires a temporary person to resolve the existing events. Send this single operator event, then repeat `matches = lookup()` until the person appears. Omit all user attributes. If there are no matching events or profiles, record that result privately and stop.

   ```python
   capture = requests.post("https://us.i.posthog.com/i/v0/e/", json={
       "api_key": getpass("Public project capture token: "),
       "event": "$set", "distinct_id": distinct_id,
       "properties": {"$geoip_disable": True, "$process_person_profile": True, "$set": {}},
   }, timeout=15)
   capture.raise_for_status()
   ```

4. Confirm exactly one person with only the requested distinct ID. Stop on any mismatch or additional linked IDs. Record the person UUID privately for the status check. Submit the following bulk request once after confirming the scope.

   ```python
   def submit_deletion():
       matches = lookup()
       if len(matches) != 1 or set(matches[0]["distinct_ids"]) != {distinct_id}:
           raise ValueError("Expected exactly one person with only the requested ID")
       response = requests.post(persons + "/bulk_delete/", headers=auth, json={
           "distinct_ids": [distinct_id], "delete_events": True, "delete_recordings": True,
       }, timeout=15)
       response.raise_for_status()
       receipt = response.json()
       if (response.status_code != 202 or receipt["persons_found"] != 1
               or not receipt["events_queued_for_deletion"] or receipt["deletion_errors"]):
           raise RuntimeError("Check deletion status before retrying")
       return matches[0]["id"]

   person_uuid = submit_deletion()
   ```

5. Poll `GET /api/projects/513484/persons/deletion_status/?person_uuid=<person_uuid>` with the same authorization header. A 202 acknowledges the request. Completion requires a populated `delete_verified_at` and an empty result from the original event query. PostHog processes these requests asynchronously. If submission times out, check status before retrying. Report only the verification date and outcome in shared records.

[PostHog data deletion and status reference](https://posthog.com/docs/privacy/data-storage#deleting-events-without-a-person-profile)
