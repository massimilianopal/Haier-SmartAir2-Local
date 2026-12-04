#!/bin/sh
# Passive capture and concise display; original PCAP and full summary retained.
# Usage: sh quick_test.sh IP TEST_NAME [seconds]
set -eu
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: sh quick_test.sh IP TEST_NAME [seconds]" >&2
    exit 2
fi
ip=$(python3 -c 'import ipaddress,sys; print(ipaddress.IPv4Address(sys.argv[1]))' "$1")
name=$2
seconds=${3:-25}
case "$name" in ''|*[!A-Za-z0-9_-]*) echo "Invalid test name" >&2; exit 2;; esac
case "$seconds" in ''|*[!0-9]*) echo "Invalid duration" >&2; exit 2;; esac
if [ "$seconds" -lt 10 ] || [ "$seconds" -gt 120 ]; then
    echo "Duration must be between 10 and 120 seconds" >&2
    exit 2
fi
dir=${HAIER_TEST_DIR:-/share/haier-tests}
summary="$dir/pcap_summary.py"
[ -f "$summary" ] || { echo "Missing $summary" >&2; exit 2; }
# mktemp creates a unique directory, so earlier evidence is never overwritten.
run=$(mktemp -d "$dir/$name-$(date +%Y%m%d-%H%M%S)-XXXXXX")
pcap="$run/capture.pcap"
log="$run/summary.txt"
echo "Capture: $seconds s. Perform one action after about 5 s."
rc=0
timeout -s INT "$seconds" tcpdump -i any -nn -s 0 -U -w "$pcap" "host $ip and tcp port 56800" || rc=$?
case "$rc" in 0|124|130) ;; *) echo "Capture failed (exit $rc); inspect $pcap" >&2; exit "$rc";; esac
python3 "$summary" "$pcap" "$ip" > "$log"
awk '
function flush() {
    if (header != "") {
        if (duplicate && !alert) omitted++
        else print header detail
    }
    header=detail=""; duplicate=alert=0
}
/^Acquisizione:|^Sessioni TCP:/ {print; next}
/^S[0-9]+ / {
    flush()
    header=$1 " " $2 " " $3 " " $4 " " $9 " " $10 " " $11
    if ($0 ~ /False/) {header=$0; alert=1}
    else header=header " valid"
    next
}
/^  session_MAC_match=/ {
    if ($0 ~ /False/) {detail=detail " | " substr($0,3); alert=1}
    next
}
/^  precedente_02:/ {
    if ($0 ~ /MAC_match=True data_equal=True diff_offsets=\[9\]$/) duplicate=1
    else detail=detail " | " substr($0,3)
    next
}
/^  / {detail=detail " | " substr($0,3); if ($0 ~ /False/) alert=1; next}
{print}
END {flush(); print "Push duplicates omitted:", omitted+0}
' "$log"
echo "Full report: $log"
echo "Raw PCAP: $pcap"
