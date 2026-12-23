#!/usr/bin/env bash
# scripts/common.sh — helpers the repository's scripts source.

# Run a search command (grep, git grep) where finding nothing is not a failure: exit 1 becomes 0,
# while a real error (exit 2: an unreadable file, a bad pattern) still fails, which ignoring every
# failure would hide.
allow_no_match() {
  local status=0
  "$@" || status=$?
  return $((status == 1 ? 0 : status))
}

# Show a failed check's output in short: what follows the test totals (the totals, node's list of the failing
# tests with their whole messages, and whatever ran after the tests), or all of it when the tests never ran.
# The whole output goes to FILE, so nothing is lost (practice 0012).
show_failure() {
  local log=$1 file=$2 cut
  printf '%s\n' "${log}" > "${file}"
  cut=$(printf '%s\n' "${log}" | awk '/^[[:space:]]*ℹ tests [0-9]/{t=1} t{print}')
  printf '%s\n' "${cut:-${log}}" | sed 's/^/    /'
}

# --- A long check with a progress line ---
#
# The hooks' checks run for minutes, so in a terminal one line shows that a check is alive. Use them together:
#   announce_check "→ Tests..."                        the line printed where there is no progress line
#   LOG=""; run_check LOG "Tests" npm test --silent    its output goes in LOG, its exit status in CHECK_STATUS
#   check_passed "Tests passed."                       the result, with the time it took in a terminal
# Everything here runs on bash 3.2, which macOS ships.

# The progress line is for a terminal that can redraw a line; anywhere else the hooks print plain lines.
has_progress_line() {
  [[ -t 1 && -n "${TERM:-}" && "${TERM}" != dumb ]]
}

announce_check() {
  if ! has_progress_line; then printf '%s\n' "$1"; fi
}

elapsed_time() {
  if (($1 < 60)); then printf '%ds' "$1"; else printf '%dm %02ds' $(($1 / 60)) $(($1 % 60)); fi
}

# How many characters fit on a line without wrapping. It is asked again for each drawing, since a window can be
# resized. The terminal is its input: { room=$(line_room <&3); } 3>&1, as $( ) takes the output's place. A terminal
# that doesn't know its size says 0: it gets the usual 80.
line_room() {
  local size
  size=$(stty size 2>/dev/null) || size=""
  size=${size##* }
  [[ "${size}" =~ ^[1-9][0-9]*$ ]] || size=80
  printf '%d' $((size - 1))
}

# The line is built from its parts, not cut as a whole: in a plain C locale bash cuts bytes, which would break
# the dots. The name gives way first, then the time. The cursor goes back to the line's start, so a typed ^C lands
# on the line and is cleared with it. The cursor is never hidden, so nothing can leave it hidden.
draw_progress() {
  local dots=$1 name=$2 took=$3 room=$4 line=""
  local left=$((room - 4 - ${#took}))
  if ((left >= 1)); then line="${dots} ${name:0:left}… ${took}"
  elif ((room >= 2 + ${#took})); then line="${dots} ${took}"
  elif ((room >= 1)); then line=${dots}
  fi
  printf '\r%s\033[K\r' "${line}"
}

CHECK_TOOK=0
check_passed() {
  local text=$1 took room
  if ! has_progress_line; then printf '✓ %s\n' "${text}"; return; fi
  took=$(elapsed_time "${CHECK_TOOK}")
  { room=$(line_room <&3); } 3>&1
  if ((room >= 5 + ${#text} + ${#took})); then text+=" (${took})"; fi
  if ((room < 3)); then room=3; fi
  printf '✓ %s\n' "${text:0:room-2}"
}

# Each ps column has its own -o: POSIX lets "pid=,ppid=" mean one column titled ",ppid=", and macOS reads it so.

# The processes in this hook's process group: what was there before the check started is not the check's.
group_members() {
  { ps -A -o pid= -o pgid= || true; } \
    | awk -v hook="$$" '{g[$1]=$2} END{for (p in g) if (g[p] == g[hook]) printf "%s ", p}'
}

# The check's live processes, given the ones known so far (KNOWN), the mark in its environment (MARK) and the group's
# members before it (BEFORE). A process whose parent has ended is no longer below the check: it is found by the mark,
# or, where its environment can't be read (macOS hides it for its own tools), as a new orphan in this group.
# Not found: an orphan that left the group and whose environment is cleared or can't be read, since nothing ties it
# to the check any more.
check_processes() {
  local known=$1 mark=$2 before=$3
  local with_environment=(ps axeww -o pid= -o command=)
  if [[ "${OSTYPE}" == darwin* ]]; then with_environment=(ps -A -E -ww -o pid= -o command=); fi
  # The mark is matched with its value, which awk's own command line doesn't hold.
  { ps -A -o pid= -o ppid= -o pgid= -o stat= || true
    echo "environments"
    "${with_environment[@]}" || true; } 2>/dev/null \
    | awk -v known="${known}" -v mark="${mark}" -v before="${before}" -v hook="$$" '
      $1 == "environments" {second = 1; next}
      !second {if ($4 !~ /^Z/) {parent[$1] = $2; group[$1] = $3}; next}
      index($0, " " mark "=1") {mine[$1] = 1}
      END {
        n = split(known, list, " "); for (i = 1; i <= n; i++) mine[list[i]] = 1
        n = split(before, list, " "); for (i = 1; i <= n; i++) old[list[i]] = 1
        for (p in parent) if (parent[p] == 1 && group[p] == group[hook] && !(p in old)) mine[p] = 1
        do {
          more = 0
          for (p in parent) if (!(p in mine) && (parent[p] in mine)) {mine[p] = 1; more = 1}
        } while (more)
        for (p in mine) if ((p in parent) && p != hook && p > 1) printf "%s ", p
      }'
}

# Stop the check and everything it started: each process is asked to end once, and after about two seconds the ones
# still there are killed. It looks again each time, since a process can start another while it is being stopped.
stop_check() {
  local alive=$1 mark=$2 before=$3 asked=" " round pid
  for ((round = 0; round < 50; round++)); do
    alive=$(check_processes "${alive}" "${mark}" "${before}") || true
    if [[ -z "${alive}" ]]; then return; fi
    for pid in ${alive}; do
      if ((round >= 15)); then kill -KILL "${pid}" 2>/dev/null || true
      elif [[ "${asked}" != *" ${pid} "* ]]; then kill -TERM "${pid}" 2>/dev/null || true; asked+="${pid} "
      fi
    done
    sleep 0.1 || true
  done
}

# run_check VARIABLE NAME COMMAND... — run COMMAND (a function works too), put its whole output in VARIABLE and
# its exit status in CHECK_STATUS. In a terminal the progress line shows while it runs and is cleared when it ends.
# Ctrl+C, or the terminal closing, stops the check and everything it started, then ends the hook with the signal's
# status. The command reads an empty input, as git gives the commit hook.
CHECK_SIGNAL=0
CHECK_STATUS=0
run_check() {
  local variable=$1 name=$2; shift 2
  local dots=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
  local mark="DOVESTAR_CHECK_$$_${RANDOM}" started=${SECONDS} turn=0 live=false
  local output before check took room
  if has_progress_line; then live=true; fi
  before=$(group_members) || before=""
  CHECK_STATUS=0
  output=$(mktemp 2>&1) || { printf -v "${variable}" '%s' "${output}"; CHECK_STATUS=1; return 0; }

  # The traps only take a note: the loop acts on it, so no signal is lost while the check is starting.
  CHECK_SIGNAL=0
  trap 'CHECK_SIGNAL=129' HUP
  trap 'CHECK_SIGNAL=130' INT
  trap 'CHECK_SIGNAL=131' QUIT
  trap 'CHECK_SIGNAL=143' TERM
  # The check stays in this process group: in a group of its own, one that touches the terminal would be stopped by
  # the system and wait for ever. $( ) keeps what it always kept: the output of all it started, until the last ends.
  (
    # bash's own notes on the output (a zero byte dropped) would land on the progress line.
    if [[ "${live}" = true ]]; then exec 2>/dev/null; fi
    trap - INT QUIT   # bash makes a background command ignore these; the check had them before
    export "${mark}=1"
    text=$("$@" 2>&1) || CHECK_STATUS=$?
    printf '%s' "${text}" > "${output}" || exit 1
    exit "${CHECK_STATUS}"
  ) < /dev/null &
  check=$!
  while ((CHECK_SIGNAL == 0)) && kill -0 "${check}" 2>/dev/null; do
    if [[ "${live}" = true ]]; then
      took=$(elapsed_time $((SECONDS - started)))
      { room=$(line_room <&3); } 3>&1
      draw_progress "${dots[turn++ % 10]}" "${name}" "${took}" "${room}" || true   # a closed terminal
    fi
    sleep 0.1 || true
  done
  if ((CHECK_SIGNAL == 0)); then wait "${check}" 2>/dev/null || CHECK_STATUS=$?; fi
  if [[ "${live}" = true ]]; then printf '\r\033[K' || true; fi
  if ((CHECK_SIGNAL != 0)); then
    trap '' HUP INT QUIT TERM   # a second Ctrl+C must not cut the stopping short
    stop_check "${check}" "${mark}" "${before}"
    wait "${check}" 2>/dev/null || true
    rm -f "${output}"
    exit "${CHECK_SIGNAL}"
  fi
  trap - HUP INT QUIT TERM
  CHECK_TOOK=$((SECONDS - started))
  printf -v "${variable}" '%s' "$(< "${output}")"
  rm -f "${output}"
}
