"""Inventory terminal outcomes in the 2023 Spring Boot recordings from raw logs."""

from bisect import bisect_right
from dataclasses import dataclass
import re


ANSI = re.compile(rb"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\-_])")
CONTROL = re.compile(r"\x1b(?:\[([0-?]*)([ -/]*)([@-~])|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\-_])|[\x00-\x1f\x7f]")
PROMPT = re.compile(r"[\w.-]+@instance-[\w-]+-java[^\n$#>]*[$#>]\s*(.*)$")
DEFAULT_BUILD = re.compile(r"\./gradlew\s+build")
GRADLE_COMMAND = re.compile(r"(?:sudo\s+)?(?:\./)?gradlew?\b")
BARE_BUILD_TAIL = re.compile(rb"\./gradlew[ \t]+build[ \t]*$")
TASK = re.compile(r"Execution failed for task '([^']+)'")
GRADLE_VERSION = re.compile(
    r"(?:Welcome to Gradle |https://docs\.gradle\.org/|/\.gradle/daemon/)(\d+\.\d+(?:\.\d+)?)"
)


@dataclass(frozen=True)
class Outcome:
    line: int
    status: str
    subtype: str
    command_kind: str
    start: int | None
    end: int | None


def plain(raw: bytes) -> str:
    return ANSI.sub(b"", raw).decode("utf-8", errors="replace").strip()


def terminal_row(raw: bytes) -> str:
    """Interpret the cursor/erase operations used by Bash's command-line echo."""
    source = raw.decode("utf-8", errors="replace")
    cells = []
    cursor = 0
    end = 0
    for token in CONTROL.finditer(source):
        text = source[end:token.start()]
        if text:
            cells.extend(" " * max(0, cursor - len(cells)))
            cells[cursor:cursor + len(text)] = text
            cursor += len(text)
        end = token.end()
        code = token[3]
        arg = token[1] or ""
        count = min(int(arg), len(source)) if arg.isdecimal() and len(arg) <= 7 else 1
        if token[0] == "\b" or code == "D":
            cursor = max(0, cursor - count)
        elif code == "C":
            cursor += count
        elif code == "G":
            cursor = max(0, count - 1)
        elif code == "K" and arg in ("", "0"):
            del cells[cursor:]
        elif code == "K" and arg == "2":
            cells.clear()
        elif code == "P":
            del cells[cursor:cursor + count]
        elif code == "@":
            cells[cursor:cursor] = " " * count
    text = source[end:]
    if text:
        cells.extend(" " * max(0, cursor - len(cells)))
        cells[cursor:cursor + len(text)] = text
    return "".join(cells).strip()


def command_kind(raw: bytes) -> str | None:
    if raw.startswith(b"Script started on "):
        return "recording_boundary"
    if b"@instance-" in raw:
        match = PROMPT.search(terminal_row(raw))
        if match:
            command = match[1].strip()
            if DEFAULT_BUILD.fullmatch(command):
                return "default"
            if GRADLE_COMMAND.match(command) or re.search(r"(?:^|\s)\./gradlew\s", command):
                return "gradle_variant_or_glued_output"
            return "other_command_or_prompt"
    if raw.startswith((b"./gradle", b"gradle")) or (
        b"build" in raw and b"\x08" in raw and len(raw) < 4096
    ):
        view = terminal_row(raw)
        if DEFAULT_BUILD.fullmatch(view) or BARE_BUILD_TAIL.search(raw):
            return "default"
        if GRADLE_COMMAND.match(view):
            return "gradle_variant_or_glued_output"
    return None


def raw_status(raw: bytes) -> tuple[str, str] | None:
    if not any(hint in raw for hint in (b"BUILD ", b"JAVA_HOME", b"daemon disappeared")):
        return None
    text = plain(raw)
    if re.search(r"\bBUILD FAILED(?: in\b|$)", text):
        return "build_failed", ""
    if re.search(r"\bBUILD SUCCESSFUL(?: in\b|$)", text):
        return "build_successful", ""
    if text.startswith("ERROR: JAVA_HOME is not set"):
        return "wrapper_error", "java_home_unset"
    if text.startswith("ERROR: JAVA_HOME is set to an invalid directory"):
        return "wrapper_error", "java_home_invalid"
    if text.startswith("Gradle build daemon disappeared unexpectedly"):
        return "daemon_crash", "daemon_disappeared"
    return None


def scan_outcomes(lines: list[bytes]) -> list[Outcome]:
    commands = [(n, kind) for n, raw in enumerate(lines, 1) if (kind := command_kind(raw))]
    starts = [n for n, _ in commands]
    outcomes = []
    for n, raw in enumerate(lines, 1):
        state = raw_status(raw)
        if state is None:
            continue
        slot = bisect_right(starts, n - 1)
        start, kind = commands[slot - 1] if slot else (None, "no_visible_command")
        end = starts[slot] - 1 if slot < len(starts) else len(lines)
        outcomes.append(Outcome(n, *state, kind, start, end))
    return outcomes


def failure_signature(lines: list[bytes], status: Outcome, start: int) -> str:
    if status.subtype:
        return status.subtype
    # Gradle's summary near the terminal marker identifies tasks and specific configuration failures.
    tail = "\n".join(plain(raw) for raw in lines[max(start - 1, status.line - 160):status.line])
    if "org.gradle.api.reporting.SingleFileReport.setDestination" in tail:
        return "nohttp_gradle_api"
    if "plugin cannot be applied together with" in tail and "java-platform" in tail:
        return "java_platform_conflict"
    if "already on the classpath with an unknown version" in tail:
        return "plugin_classpath_version_unknown"
    tasks = sorted({":javadoc" if name.endswith(":javadoc") else name for name in TASK.findall(tail)})
    test_exit = re.search(r"Gradle Test Executor \d+' finished with non-zero exit value (\d+)", tail)
    key = ";".join(tasks)
    if test_exit:
        return f"{key}:executor_exit_{test_exit[1]}"
    return key or "unresolved_failure_signature"


def gradle_evidence(lines: list[bytes], start: int, end: int) -> tuple[str, str]:
    hits = [(n, version) for n in range(start, end + 1) for version in GRADLE_VERSION.findall(plain(lines[n - 1]))]
    versions = sorted({version for _, version in hits})
    if len(versions) != 1:
        return ("conflicting" if versions else "unconfirmed"), ""
    return versions[0], str(hits[0][0])
