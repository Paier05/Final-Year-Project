def impact_ranker(g=None):
    """Identify the high-impact maroon buttons that control the progress bar.

    The maroon buttons are at (25,61) and (33,61). Clicking them toggles large
    regions and fills the progress bar (row 0) from orange to yellow. Returns
    a list of (row, col, impact) tuples for these buttons.
    """
    g = grid() if g is None else np.asarray(g)
    # The maroon buttons are at (25,61) and (33,61)
    buttons = [(25, 61, 265), (33, 61, 265)]
    # Verify they are still maroon (colour 9)
    verified = []
    for r, c, impact in buttons:
        if 0 <= r < g.shape[0] and 0 <= c < g.shape[1] and g[r, c] == 9:
            verified.append((r, c, impact))
    return verified
