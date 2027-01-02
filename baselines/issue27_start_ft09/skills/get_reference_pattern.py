def get_reference_pattern():
    """Extract the target pattern from the left-side reference blocks.

    The game displays a reference pattern in the 3x3 grid of blocks on the left
    (rows 36-57, cols 6-25). This skill reads the state of those 8 interactive
    blocks (excluding the center) and returns a list of 8 booleans (True for cyan,
    False for maroon) in row-major order. The goal is to match the inner blocks
    to this pattern.
    """
    g = grid()
    rows = [38, 46, 54]
    cols = [6, 14, 22]
    states = []
    for r in rows:
        for c in cols:
            if r == 46 and c == 14:
                continue
            states.append(int(g[r, c]) == 8)
    return states
