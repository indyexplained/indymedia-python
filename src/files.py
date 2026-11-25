from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import tempfile


@contextmanager
def atomic_output(path: Path, *, prefix: str | None = None, suffix: str = ".tmp") -> Iterator[Path]:
    """Replace a destination only after its temporary file has been written."""
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=prefix if prefix is not None else path.name + ".",
        suffix=suffix, delete=False,
    ) as file:
        temporary = Path(file.name)
    try:
        yield temporary
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
