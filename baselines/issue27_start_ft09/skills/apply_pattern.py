def apply_pattern(target):
    """Set the 8 interactive blocks to a target pattern.

    Args:
        target: A list of 8 booleans (True for cyan, False for maroon) in row-major order.
    """
    g = grid()
    rows = [38, 46, 54]
    cols = [38, 46, 54]
    for i in range(8):
        r = rows[i // 3]
        c = cols[i % 3]
        if i == 4:
            continue
        current = int(g[r, c]) == 8
        if current != target[i]:
            action(6, x=c, y=r)
