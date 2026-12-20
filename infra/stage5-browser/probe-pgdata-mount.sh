#!/bin/sh
# Invoke only through docker exec on the host-selected immutable ID.
set -eu
export LC_ALL=C
[ "$#" = 1 ]
case "$1" in *[!0-9a-f]*|'') exit 1 ;; esac
[ "${#1}" = 64 ]
[ "$(cat /proc/1/comm)" = postgres ]
self_ns=$(readlink /proc/self/ns/mnt)
server_ns=$(readlink /proc/1/ns/mnt)
[ -n "$self_ns" ] && [ "$self_ns" = "$server_ns" ]
resolved=$(readlink -e -- /proc/1/cwd)
[ "$resolved" = /var/lib/postgresql/data/pgdata ]
[ "${PGDATA:-}" = "$resolved" ]
started=$(awk -v dir="$resolved" '
  NR==1 && $0=="1" { pid=1 }
  NR==2 && $0==dir { cwd=1 }
  NR==3 && $0~/^[0-9]+$/ { started=$0 }
  NR==4 && $0=="5432" { port=1 }
  NR==8 && $0~/^ready[[:space:]]*$/ { ready=1 }
  END { if (!pid || !cwd || !started || !port || !ready) exit 1; print started }
' "$resolved/postmaster.pid")
mount=$(awk -v target="$resolved" '
  index($5, "\\") { ambiguous=1 }
  {
    mount=$5; sep=0
    if (index(mount, target "/") == 1) nested=1
    for (i=7; i<=NF; i++) if ($i == "-") { sep=i; break }
    if (!sep || sep+3>NF) { malformed=1; next }
    if (target == mount || index(target, mount "/") == 1 || mount == "/") {
      if (length(mount)>longest) {
        longest=length(mount); path=mount; filesystem=$(sep+1); root=$4; ties=1
      } else if (length(mount)==longest) { ties++ }
    }
  }
  END {
    if (ambiguous || malformed || nested || !longest || ties != 1) exit 1
    print path " " filesystem " " root
  }
' /proc/1/mountinfo)
[ "$mount" = '/var/lib/postgresql/data tmpfs /' ]
links=$(find "$resolved" -xdev -type l -print -quit)
[ -z "$links" ]
control=$(pg_controldata "$resolved")
cluster=$(printf '%s\n' "$control" | awk '
  /^Database system identifier:[[:space:]]+[0-9]+$/ { hits++; id=$NF }
  END { if (hits != 1) exit 1; print id }
')
printf '%s %s %s\n' "$1" "$cluster" "$started"
