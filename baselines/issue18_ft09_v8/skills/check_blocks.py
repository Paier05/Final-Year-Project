def check_blocks(g=None):
    """Check the state of the 9 interactive blocks.

    Returns a list of 9 booleans (True if cyan, False if maroon) for the blocks
    in row-major order (top-left to bottom-right).
    """
    g = grid() if g is None else np.asarray(g)
    # Interactive blocks are 6x6, starting at rows 36, 44, 52 and cols 36, 44, 52.
    # Centers are at (39,39), (39,47), (39,55), (47,39), (47,47), (47,55), (55,39), (55,47), (55,55).
    rows = [39, 47, 55]
    cols = [39, 47, 55]
    states = []
    for r in rows:
        for c in cols:
            states.append(int(g[r, c]) == 8) # 8 is cyan
    return states
