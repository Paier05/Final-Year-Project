def check_group(row_start, col_start):
    """Check 3x3 grid of 6x6 blocks starting at (row_start, col_start)"""
    pattern = []
    for i in range(3):
        for j in range(3):
            r = row_start + i * 8
            c = col_start + j * 8
            val = grid()[r + 2, c + 2]
            pattern.append(val == 8)
    return pattern
