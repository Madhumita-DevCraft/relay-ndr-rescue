import os


def schedule():
    reminder = int(os.getenv("REMINDER_MINUTES", "30"))
    handoff = int(os.getenv("HANDOFF_MINUTES", "90"))
    if not 0 < reminder < handoff < 1440:
        raise ValueError("Invalid reminder settings")
    return (("reminder", reminder), ("handoff", handoff))


def due_action(
    kind: str, state: str, owner: str, revision: int, expected: int, blocked: bool
) -> str:
    if blocked or state != "open" or owner != "bot" or revision != expected:
        return "cancelled"
    return kind
