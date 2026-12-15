def calculate_adjustment(page_count: int) -> dict:
    """Return the smallest multiple of four >= page_count."""
    if isinstance(page_count, bool) or not isinstance(page_count, int) or page_count < 1:
        raise ValueError("O número de páginas deve ser um inteiro maior que zero.")
    blanks = (-page_count) % 4
    return {
        "original_pages": page_count,
        "blank_pages": blanks,
        "total_pages": page_count + blanks,
        "sheets": (page_count + blanks) // 4,
        "blank_page_numbers": list(range(page_count + 1, page_count + blanks + 1)),
    }
