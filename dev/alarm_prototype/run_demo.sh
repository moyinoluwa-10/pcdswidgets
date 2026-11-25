#!/bin/bash
# Start a local soft IOC with four test alarm PVs, open the demo, and stop the IOC when the demo closes.
# The IOC only listens on this machine (127.0.0.1). Run it in a ctrlenv-widgets shell:
#   ctrlenv-shell ctrlenv-widgets/<version>
#   ./run_demo.sh                          # test PVs only
#   PVS="PV:ONE,PV:TWO" ./run_demo.sh      # plus a summary of real PVs
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin="${EPICS_BASE_HOST_BIN:-}"
if ! command -v pydm >/dev/null || [ ! -x "${bin}/softIoc" ]; then
    echo "Run this in a ctrlenv-widgets shell (ctrlenv-shell ctrlenv-widgets/<version>)" >&2
    exit 1
fi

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
"${bin}/softIoc" -S "${args[@]}" >/dev/null &
ioc=$!
trap 'kill "${ioc}" 2>/dev/null || true' EXIT

"${bin}/caget" -w 5 "${prefix}A" >/dev/null
pydm --hide-nav-bar -m "P=${prefix},PVS=${pvs}" "${here}/alarm_demo.py"
