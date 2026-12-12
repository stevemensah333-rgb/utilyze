"""Attempt names shared by runner and verifier, with no pilot dependencies."""


def attempt_names(task_id: str, attempt: int) -> tuple[str, str]:
    if attempt < 1:
        raise ValueError("attempt must be at least 1")
    dirname = task_id if attempt == 1 else f"{task_id}-a{attempt}"
    return f"run/{dirname}", dirname


def private_dirname(worktree_dirname: str) -> str:
    return worktree_dirname
