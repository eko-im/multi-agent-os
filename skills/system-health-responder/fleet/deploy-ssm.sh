#!/usr/bin/env bash
# deploy-ssm.sh: install/upgrade res-guard on EC2 instances through SSM (idempotent).
# Usage: deploy-ssm.sh [--uninstall] <instance-id>...
#   env: AWS_PROFILE_FLEET (vek-aws-agi-admin) AWS_REGION_FLEET (us-east-1) RUN_CYCLE=1 TEST_ALERT=0
# Prints the SSM command id; read output with:
#   aws ssm list-command-invocations --command-id <id> --details
set -eu
cd "$(dirname "$0")"
P=${AWS_PROFILE_FLEET:-vek-aws-agi-admin}; R=${AWS_REGION_FLEET:-us-east-1}
if [ "${1:-}" = --uninstall ]; then shift
  BODY='systemctl disable --now res-guard.timer 2>/dev/null; rm -f /etc/systemd/system/res-guard.timer /etc/systemd/system/res-guard.service /usr/local/bin/res-guard; systemctl daemon-reload; echo "uninstalled (state kept in /var/lib/res-guard)"'
else
  b() { base64 < "$1" | tr -d '\n'; }
  BODY="set -e
echo '$(b res-guard)' | base64 -d > /usr/local/bin/res-guard.new && chmod 0755 /usr/local/bin/res-guard.new && mv -f /usr/local/bin/res-guard.new /usr/local/bin/res-guard
echo '$(b res-guard.service)' | base64 -d > /etc/systemd/system/res-guard.service
echo '$(b res-guard.timer)' | base64 -d > /etc/systemd/system/res-guard.timer
systemctl daemon-reload; systemctl enable --now res-guard.timer >/dev/null 2>&1
echo \"installed: \$(sha256sum /usr/local/bin/res-guard | cut -c1-12) timer=\$(systemctl is-active res-guard.timer)\"
if [ ${RUN_CYCLE:-1} = 1 ]; then systemctl start res-guard.service || true; journalctl -u res-guard.service --since -3min --no-pager -o cat | grep -vE 'COMMAND=|Consumed'; fi
if [ ${TEST_ALERT:-0} = 1 ]; then /usr/local/bin/res-guard --dry-run --test-alert | grep ALERT; fi"
fi
PARAMS=$(python3 -c 'import json,sys;print(json.dumps({"commands":[sys.argv[1]]}))' "$BODY")
aws ssm send-command --profile "$P" --region "$R" --document-name AWS-RunShellScript \
  --instance-ids "$@" --parameters "$PARAMS" --timeout-seconds 1800 --comment res-guard-deploy \
  --query Command.CommandId --output text
