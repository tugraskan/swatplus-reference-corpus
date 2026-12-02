<!-- fortran-ifx-index -->
## Fortran Debug (ifx / gfortran)

This workspace has the **Fortran Debug (ifx / gfortran)** extension installed. For
anything involving running or debugging the compiled model, use its MCP
tools rather than editing `launch.json` or guessing symbol names. It selects
compiler-appropriate behavior for Intel ifx and GNU Fortran instead of
assuming one debugger's expression or symbol conventions apply to the other.

| Tool | Use it to |
|---|---|
| `start_fortran_debug` | Launch a debug session against the built executable |
| `set_fortran_breakpoint` / `plan_fortran_breakpoint` | Set, or preview, a breakpoint by source location or condition |
| `clear_fortran_breakpoints` | Remove breakpoints set this way |
| `debug_continue` / `debug_step` | Resume or step the running session |
| `debug_variables` / `debug_evaluate` | Inspect scope variables, or evaluate an expression, including derived-type fields and array sections |
| `debug_output` | Read what the program printed |
| `debug_crash_report` | Name the failing subroutine when a runtime error terminates the process before the debugger traps it |
| `stop_fortran_debug` | End the session |

Recorded or automated investigations use the ownership-aware tools instead
(contract `vsc-ifx-debug-owned-session/1`). They act only on the session and
breakpoints the caller owns:

| Tool | Use it to |
|---|---|
| `place_owned_fortran_breakpoint` / `remove_owned_fortran_breakpoint` | Add and remove only the breakpoint handle the caller owns |
| `start_owned_fortran_debug` | Launch a named configuration and verify its resolved workspace/program/cwd |
| `debug_owned_continue` / `debug_owned_step` | Resume or step only the expected session ID |
| `debug_owned_evaluate` | Read an expression at the expected stop sequence; assignments are always refused |
| `debug_session_state` | Recheck the active session and stop identity around observations |
| `stop_owned_fortran_debug` | End only the expected session |

A recorded investigation must not fall back to global breakpoint clearing,
unscoped session controls, or mutation-enabled evaluation when the owned tools
are unavailable.
<!-- fortran-ifx-index -->
