name: Check deployed route policy
description: Match a service-owned report to this release and the checked-out policy
inputs:
  report:
    description: Path to the report produced by this deployment
    required: true
  deployment-id:
    description: Expected ID from the release job
    required: true
runs:
  using: composite
  steps:
    - name: Check route observations for this deployment
      shell: bash
      env:
        ROUTE_REPORT: ${{ "{{" }} inputs.report {{ "}}" }}
        DEPLOYMENT_ID: ${{ "{{" }} inputs.deployment-id {{ "}}" }}
      run: |
        python3 -I -B "$GITHUB_ACTION_PATH/check.py" \
          --results="$ROUTE_REPORT" --deployment-id="$DEPLOYMENT_ID" \
          -- "$GITHUB_ACTION_PATH/../../route-policy.json"
