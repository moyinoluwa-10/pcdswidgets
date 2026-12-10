#!/bin/bash
# Start a local soft IOC with four test alarm PVs, open the demo, and stop the IOC when the demo closes.
# The IOC only listens on this machine (127.0.0.1). No environment to activate first:
#   ./run_demo.sh                          # test PVs only
#   PVS="PV:ONE,PV:TWO" ./run_demo.sh      # plus a group of real PVs
# It uses the shared ctrlenv-widgets environment (latest-released; pick another with
# CTRLENV_VERSION=v1.3.0), and the pcdswidgets in this checkout, which has AlarmSummaryLED.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "${here}/../.." && pwd)"

# Activate ctrlenv-widgets unless we're already in it
if ! command -v pydm >/dev/null || [ ! -x "${EPICS_BASE_HOST_BIN:-}/softIoc" ]; then
    case "$(uname -r)" in
        *el9*) arch=rhel9-x86_64 ;;
        *el7*) arch=rhel7-x86_64 ;;
        *) echo "Unsupported OS: run this on a RHEL7 or RHEL9 machine" >&2; exit 1 ;;
    esac
    activate="/reg/g/pcds/pyps/pixi/ctrlenv-widgets/${CTRLENV_VERSION:-latest-released}/src/${arch}/.pixi/ctrlenv_activate"
    if [ ! -f "${activate}" ]; then
        echo "Can't find the ctrlenv-widgets environment at ${activate}" >&2
        exit 1
    fi
    set +u  # the activation script reads unset variables
    # shellcheck disable=SC1090
    source "${activate}"
    set -u
fi
bin="${EPICS_BASE_HOST_BIN}"

# Use this checkout's pcdswidgets: the released one doesn't have AlarmSummaryLED yet
export PYTHONPATH="${repo}${PYTHONPATH:+:${PYTHONPATH}}"

prefix="ALMTEST:${USER}:"
pvs="${PVS:-}"

# Keep the test IOC on this machine
export EPICS_CAS_INTF_ADDR_LIST=127.0.0.1
export EPICS_CAS_AUTO_BEACON_ADDR_LIST=NO
export EPICS_CAS_BEACON_ADDR_LIST=127.0.0.1
if [ -z "${pvs}" ]; then
    # Test PVs only: search this machine and nothing else
    export EPICS_CA_AUTO_ADDR_LIST=NO
    export EPICS_CA_ADDR_LIST=127.0.0.1
else
    # Real PVs too: the usual search, plus this machine for the test IOC
    export EPICS_CA_ADDR_LIST="127.0.0.1 ${EPICS_CA_ADDR_LIST:-}"
fi

args=()
for name in A B C D; do
    args+=(-m "P=${prefix},N=${name}" -d "${here}/alarm_test.db")
done
"${bin}/softIoc" -S "${args[@]}" </dev/null >/dev/null 2>&1 &
ioc=$!
trap 'kill "${ioc}" 2>/dev/null || true' EXIT

"${bin}/caget" -w 5 "${prefix}A" >/dev/null
pydm --hide-nav-bar -m "P=${prefix},PVS=${pvs}" "${here}/alarm_demo.py"
