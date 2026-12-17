#!/bin/bash
# Double-click to run install.sh in Terminal.
cd "$(dirname "$0")" || exit 1
/bin/bash ./install.sh
status=$?
echo
read -n 1 -s -r -p "Press any key to finish, then close this window."
echo
exit $status
