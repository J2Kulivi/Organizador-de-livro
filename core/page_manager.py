def parse_blank_positions(text: str):
    """Parse comma-separated page insertion positions, e.g. 5, 12."""
    if not text.strip():
        return []
    try:
        return sorted(set(int(part.strip()) for part in text.split(",") if part.strip()))
    except ValueError as exc:
        raise ValueError("Use números separados por vírgulas. Ex.: 5,12") from exc
