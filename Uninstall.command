#!/bin/bash
# Double-click to run uninstall.sh in Terminal.
cd "$(dirname "$0")" || exit 1
/bin/bash ./uninstall.sh
status=$?
echo
read -n 1 -s -r -p "Press any key to finish, then close this window."
echo
exit $status
